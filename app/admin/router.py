import os
from pathlib import Path
from datetime import datetime

from fastapi import APIRouter, Request, Form
from fastapi.responses import RedirectResponse, HTMLResponse, JSONResponse
from starlette.templating import Jinja2Templates
from starlette.staticfiles import StaticFiles
from bson import ObjectId

from app.db import get_db, products_col

router = APIRouter(prefix="/admin", tags=["admin"])  # ✅ admin only

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# ✅ /admin/static/style.css and /admin/static/admin.js
router.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "static")),
    name="admin_static",
)

ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASS = os.getenv("ADMIN_PASS", "admin123")


def _is_logged_in(request: Request) -> bool:
    return bool(request.session.get("admin_logged_in"))


def _require_login(request: Request):
    if not _is_logged_in(request):
        return RedirectResponse(url="/admin/login", status_code=302)
    return None


@router.get("/", include_in_schema=False)
def admin_root():
    return RedirectResponse(url="/admin/dashboard", status_code=302)


# -----------------------
# AUTH
# -----------------------
@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@router.post("/login")
def login_action(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    if username == ADMIN_USER and password == ADMIN_PASS:
        request.session["admin_logged_in"] = True
        return RedirectResponse(url="/admin/dashboard", status_code=302)

    return templates.TemplateResponse(
        "login.html",
        {"request": request, "error": "Invalid username or password"},
    )


@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/admin/login", status_code=302)


# -----------------------
# DASHBOARD
# -----------------------
@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request):
    gate = _require_login(request)
    if gate:
        return gate

    db = get_db()
    products = products_col()

    product_count = products.count_documents({})
    low_stock_count = products.count_documents({"stock_qty": {"$lte": 5}})

    orders_today = db.orders.count_documents({
        "created_at": {
            "$gte": datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        }
    })

    # ✅ low stock items (MUST use same products collection)
    low_stock_items = list(
        products.find({"stock_qty": {"$lte": 5}})
        .sort("stock_qty", 1)
        .limit(20)
    )
    for p in low_stock_items:
        p["_id"] = str(p["_id"])

    last_orders = list(db.orders.find({}).sort("created_at", -1).limit(10))
    for o in last_orders:
        o["_id"] = str(o["_id"])

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "total_products": product_count,       # ✅ FIX: template expects total_products
            "low_stock_count": low_stock_count,
            "orders_today": orders_today,
            "last_orders": last_orders,
            "low_stock_items": low_stock_items,
        },
    )


# -----------------------
# PRODUCTS
# -----------------------
@router.get("/products", response_class=HTMLResponse)
def products_page(request: Request, q: str = ""):
    gate = _require_login(request)
    if gate:
        return gate

    products = products_col()

    query = {}
    if q.strip():
        query = {
            "$or": [
                {"name": {"$regex": q.strip(), "$options": "i"}},
                {"barcode": {"$regex": q.strip(), "$options": "i"}},
            ]
        }

    items = list(products.find(query).sort("updated_at", -1))
    for it in items:
        it["_id"] = str(it["_id"])

    return templates.TemplateResponse(
        "products.html",
        {"request": request, "items": items, "q": q},
    )


@router.get("/products/new", response_class=HTMLResponse)
def add_product_page(request: Request):
    gate = _require_login(request)
    if gate:
        return gate
    return templates.TemplateResponse("add_product.html", {"request": request, "error": None})


@router.post("/products/new")
def add_product_action(
    request: Request,
    barcode: str = Form(...),
    name: str = Form(...),
    price: float = Form(...),
    stock_qty: int = Form(...),
):
    gate = _require_login(request)
    if gate:
        return gate

    products = products_col()
    barcode = barcode.strip()

    if products.find_one({"barcode": barcode}):
        return templates.TemplateResponse(
            "add_product.html",
            {"request": request, "error": "Barcode already exists!"},
        )

    products.insert_one(
        {
            "barcode": barcode,
            "name": name.strip(),
            "price": float(price),
            "stock_qty": int(stock_qty),
            "updated_at": datetime.utcnow(),
        }
    )

    return RedirectResponse(url="/admin/products", status_code=302)


@router.get("/products/{pid}/edit", response_class=HTMLResponse)
def edit_product_page(request: Request, pid: str):
    gate = _require_login(request)
    if gate:
        return gate

    products = products_col()
    doc = products.find_one({"_id": ObjectId(pid)})
    if not doc:
        return RedirectResponse(url="/admin/products", status_code=302)

    doc["_id"] = str(doc["_id"])
    return templates.TemplateResponse("edit_product.html", {"request": request, "p": doc, "error": None})


@router.post("/products/{pid}/edit")
def edit_product_action(
    request: Request,
    pid: str,
    name: str = Form(...),
    price: float = Form(...),
    stock_qty: int = Form(...),
):
    gate = _require_login(request)
    if gate:
        return gate

    products = products_col()
    products.update_one(
        {"_id": ObjectId(pid)},
        {"$set": {
            "name": name.strip(),
            "price": float(price),
            "stock_qty": int(stock_qty),
            "updated_at": datetime.utcnow(),
        }},
    )
    return RedirectResponse(url="/admin/products", status_code=302)


@router.post("/products/{pid}/delete")
def delete_product(request: Request, pid: str):
    gate = _require_login(request)
    if gate:
        return gate

    products = products_col()
    products.delete_one({"_id": ObjectId(pid)})
    return RedirectResponse(url="/admin/products", status_code=302)


@router.post("/products/{pid}/stock")
async def change_stock(request: Request, pid: str):
    gate = _require_login(request)
    if gate:
        return JSONResponse({"ok": False, "error": "not_logged_in"}, status_code=401)

    data = await request.json()
    mode = data.get("mode")
    value = int(data.get("value", 0))

    products = products_col()

    if mode == "inc":
        products.update_one(
            {"_id": ObjectId(pid)},
            {"$inc": {"stock_qty": value}, "$set": {"updated_at": datetime.utcnow()}},
        )

    elif mode == "dec":
        doc = products.find_one({"_id": ObjectId(pid)}, {"stock_qty": 1})
        if not doc:
            return JSONResponse({"ok": False, "error": "not_found"}, status_code=404)
        new_qty = max(0, int(doc.get("stock_qty", 0)) - value)
        products.update_one(
            {"_id": ObjectId(pid)},
            {"$set": {"stock_qty": new_qty, "updated_at": datetime.utcnow()}},
        )

    elif mode == "set":
        products.update_one(
            {"_id": ObjectId(pid)},
            {"$set": {"stock_qty": max(0, value), "updated_at": datetime.utcnow()}},
        )

    else:
        return JSONResponse({"ok": False, "error": "bad_mode"}, status_code=400)

    updated = products.find_one({"_id": ObjectId(pid)}, {"stock_qty": 1})
    return {"ok": True, "stock_qty": int(updated.get("stock_qty", 0))}


# -----------------------
# ORDERS
# -----------------------
@router.get("/orders", response_class=HTMLResponse)
def orders_page(request: Request):
    gate = _require_login(request)
    if gate:
        return gate

    db = get_db()
    orders = list(db.orders.find({}).sort("created_at", -1).limit(200))
    for o in orders:
        o["_id"] = str(o["_id"])

    # ✅ IMPORTANT: orders.html expects "items"
    return templates.TemplateResponse("orders.html", {"request": request, "items": orders})


# ✅ alias: /admin/payments -> /admin/orders
@router.get("/payments", include_in_schema=False)
def payments_alias():
    return RedirectResponse(url="/admin/orders", status_code=302)
