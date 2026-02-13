from fastapi import APIRouter, HTTPException, Header
from datetime import datetime
from bson import ObjectId

from app.db import get_db
from app.models import ProductIn
from app.routes.admin import require_admin

router = APIRouter(prefix="/products", tags=["products"])

def _oid(x: str) -> ObjectId:
    try:
        return ObjectId(x)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid id")

@router.get("")
def list_products():
    db = get_db()
    items = []
    for p in db.products.find({}, {"barcode":1, "name":1, "price":1, "stock_qty":1, "updated_at":1}):
        items.append({
            "id": str(p["_id"]),
            "barcode": p["barcode"],
            "name": p["name"],
            "price": float(p["price"]),
            "stock_qty": int(p.get("stock_qty", 0)),
            "updated_at": p.get("updated_at") or datetime.utcnow(),
        })
    return items

@router.get("/{barcode}")
def get_product_by_barcode(barcode: str):
    db = get_db()
    p = db.products.find_one({"barcode": barcode})
    if not p:
        raise HTTPException(status_code=404, detail="Not found")
    return {
        "id": str(p["_id"]),
        "barcode": p["barcode"],
        "name": p["name"],
        "price": float(p["price"]),
        "stock_qty": int(p.get("stock_qty", 0)),
        "updated_at": p.get("updated_at") or datetime.utcnow(),
    }

@router.post("")
async def admin_upsert_product(body: ProductIn, authorization: str = Header(default="")):
    await require_admin(authorization)
    db = get_db()
    now = datetime.utcnow()
    db.products.update_one(
        {"barcode": body.barcode},
        {"$set": {
            "barcode": body.barcode,
            "name": body.name,
            "price": float(body.price),
            "stock_qty": int(body.stock_qty),
            "updated_at": now,
        }},
        upsert=True
    )
    return {"ok": True}

@router.patch("/{barcode}")
async def admin_update_qty_price(
    barcode: str,
    stock_qty: int | None = None,
    price: float | None = None,
    name: str | None = None,
    authorization: str = Header(default="")
):
    await require_admin(authorization)
    db = get_db()
    updates = {}
    if stock_qty is not None: updates["stock_qty"] = int(stock_qty)
    if price is not None: updates["price"] = float(price)
    if name is not None: updates["name"] = name
    if not updates:
        raise HTTPException(status_code=400, detail="No updates")

    updates["updated_at"] = datetime.utcnow()
    r = db.products.update_one({"barcode": barcode}, {"$set": updates})
    if r.matched_count == 0:
        raise HTTPException(status_code=404, detail="Product not found")
    return {"ok": True}
