from fastapi import APIRouter, HTTPException, Header, WebSocket, WebSocketDisconnect
from datetime import datetime
from uuid import uuid4
import asyncio

from app.db import get_db
from app.models import CartSessionStartIn, CartEventIn, CheckoutIn
from app.security import verify_firebase_token
from app.websocket_manager import ws_manager

router = APIRouter(prefix="/carts", tags=["carts"])


async def _require_user(authorization: str | None):
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authorization must be: Bearer <token>")

    token = authorization.split(" ", 1)[1].strip()

    # JWT must have 2 dots (3 segments)
    if token.count(".") != 2:
        raise HTTPException(status_code=401, detail="Invalid Firebase ID token format")

    claims = await verify_firebase_token(token)
    return claims


def _cart_id_ok(cart_id: str) -> bool:
    # cart_01 format
    return cart_id.startswith("cart_") and len(cart_id) == len("cart_00")


def _compute_cart_state(db, cart_id: str, session_id: str):
    items = list(db.cart_items.find({"cart_id": cart_id, "session_id": session_id}))
    out_items = []
    total = 0.0
    for it in items:
        line_total = float(it["unit_price"]) * int(it["qty"])
        total += line_total
        out_items.append({
            "barcode": it["barcode"],
            "name": it["name"],
            "unit_price": float(it["unit_price"]),
            "qty": int(it["qty"]),
            "line_total": line_total,
        })
    return {
        "type": "cart_state",
        "cart_id": cart_id,
        "session_id": session_id,
        "items": out_items,
        "total": total,
        "updated_at": datetime.utcnow().isoformat(),
    }


# ✅ RESTORED: Start Session (Mobile calls this)
@router.post("/session/start")
async def start_session(body: CartSessionStartIn, authorization: str = Header(default="")):
    claims = await _require_user(authorization)

    cart_id = body.cart_id.strip()
    if not _cart_id_ok(cart_id):
        raise HTTPException(status_code=400, detail="Invalid cart_id")

    db = get_db()
    session_id = str(uuid4())

    db.cart_sessions.insert_one({
        "session_id": session_id,
        "cart_id": cart_id,
        "user_uid": claims.get("user_id"),
        "user_email": claims.get("email"),
        "status": "active",
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    })

    # clean any leftover items for new session
    db.cart_items.delete_many({"cart_id": cart_id, "session_id": session_id})

    return {"cart_id": cart_id, "session_id": session_id}


# ✅ RESTORED: Mobile refreshes cart state
@router.get("/{cart_id}/session/{session_id}")
def get_cart_state(cart_id: str, session_id: str):
    db = get_db()
    s = db.cart_sessions.find_one({"cart_id": cart_id, "session_id": session_id})
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    return _compute_cart_state(db, cart_id, session_id)
@router.get("/{cart_id}/active")
def get_active_session(cart_id: str):
    db = get_db()

    s = db.cart_sessions.find_one(
        {"cart_id": cart_id, "status": "active"},
        sort=[("created_at", -1)]
    )

    if not s:
        raise HTTPException(status_code=404, detail="No active session")

    return {
        "cart_id": s["cart_id"],
        "session_id": s["session_id"],
        "status": s.get("status", "active"),
        "created_at": s.get("created_at"),
    }

# ✅ FIXED: Pi sends barcode events here
# IMPORTANT: make it async so create_task has a running event loop
@router.post("/event")
async def cart_event_from_pi(body: CartEventIn):
    cart_id = body.cart_id.strip()
    session_id = body.session_id.strip()

    if not _cart_id_ok(cart_id):
        raise HTTPException(status_code=400, detail="Invalid cart_id")

    db = get_db()

    s = db.cart_sessions.find_one({"cart_id": cart_id, "session_id": session_id, "status": "active"})
    if not s:
        raise HTTPException(status_code=404, detail="Active session not found")

    p = db.products.find_one({"barcode": body.barcode})
    if not p:
        raise HTTPException(status_code=404, detail="Unknown barcode")

    qty = int(body.qty or 1)
    if qty <= 0:
        raise HTTPException(status_code=400, detail="qty must be > 0")

    key = {"cart_id": cart_id, "session_id": session_id, "barcode": body.barcode}
    existing = db.cart_items.find_one(key)

    if body.action == "ADD":
        new_qty = (int(existing["qty"]) if existing else 0) + qty
        db.cart_items.update_one(
            key,
            {"$set": {
                "name": p["name"],
                "unit_price": float(p["price"]),
                "qty": int(new_qty),
                "updated_at": datetime.utcnow(),
            }},
            upsert=True
        )

    elif body.action == "REMOVE":
        if not existing:
            return {"ok": True, "note": "nothing_to_remove"}
        new_qty = int(existing["qty"]) - qty
        if new_qty <= 0:
            db.cart_items.delete_one(key)
        else:
            db.cart_items.update_one(key, {"$set": {"qty": int(new_qty), "updated_at": datetime.utcnow()}})
    else:
        raise HTTPException(status_code=400, detail="Invalid action")

    db.cart_sessions.update_one(
        {"cart_id": cart_id, "session_id": session_id},
        {"$set": {"updated_at": datetime.utcnow()}}
    )

    # broadcast latest state (don’t crash if websocket has no clients)
    state = _compute_cart_state(db, cart_id, session_id)
    asyncio.create_task(ws_manager.broadcast_cart(cart_id, state))

    return {"ok": True}


@router.post("/checkout")
async def checkout(body: CheckoutIn, authorization: str = Header(default="")):
    claims = await _require_user(authorization)
    db = get_db()

    s = db.cart_sessions.find_one({"cart_id": body.cart_id, "session_id": body.session_id, "status": "active"})
    if not s:
        raise HTTPException(status_code=404, detail="Active session not found")

    if s.get("user_uid") != claims.get("user_id"):
        raise HTTPException(status_code=403, detail="Not your session")

    state = _compute_cart_state(db, body.cart_id, body.session_id)
    items = state["items"]
    if not items:
        raise HTTPException(status_code=400, detail="Cart empty")

    # ✅ stock reduce
    for it in items:
        r = db.products.update_one(
            {"barcode": it["barcode"], "stock_qty": {"$gte": it["qty"]}},
            {"$inc": {"stock_qty": -int(it["qty"])}, "$set": {"updated_at": datetime.utcnow()}}
        )
        if r.matched_count == 0:
            raise HTTPException(status_code=400, detail=f"Insufficient stock for {it['barcode']}")

    order_id = str(uuid4())
    transaction_id = f"TXN-{uuid4().hex[:10].upper()}"

    db.orders.insert_one({
        "order_id": order_id,
        "transaction_id": transaction_id,          # ✅ NEW
        "payment_status": "PAID",                  # ✅ NEW
        "cart_id": body.cart_id,
        "session_id": body.session_id,
        "user_uid": claims.get("user_id"),
        "user_email": claims.get("email"),
        "items": items,
        "total": float(state["total"]),
        "payment_mode": body.payment_mode,
        "created_at": datetime.utcnow(),
    })

    db.cart_sessions.update_one(
        {"cart_id": body.cart_id, "session_id": body.session_id},
        {"$set": {"status": "closed", "updated_at": datetime.utcnow()}}
    )

    await ws_manager.broadcast_cart(body.cart_id, {
        "type": "session_closed",
        "cart_id": body.cart_id,
        "session_id": body.session_id
    })

    # ✅ return transaction_id so app can show it
    return {
        "ok": True,
        "order_id": order_id,
        "transaction_id": transaction_id,
        "amount": float(state["total"]),
    }


@router.websocket("/ws/{cart_id}")
async def ws_cart(cart_id: str, ws: WebSocket):
    await ws_manager.connect(cart_id, ws)
    try:
        while True:
            _ = await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(cart_id, ws)
    except Exception:
        ws_manager.disconnect(cart_id, ws)
