from pydantic import BaseModel, Field
from typing import Optional, List, Literal
from datetime import datetime

class User(BaseModel):
    uid: str
    email: str
    name: Optional[str] = None

class ProductIn(BaseModel):
    barcode: str
    name: str
    price: float
    stock_qty: int = 0

class ProductOut(BaseModel):
    id: str
    barcode: str
    name: str
    price: float
    stock_qty: int
    updated_at: datetime

class CartSessionStartIn(BaseModel):
    cart_id: str  # cart_01..cart_10

class CartEventIn(BaseModel):
    cart_id: str
    session_id: str
    action: Literal["ADD", "REMOVE"]
    barcode: str
    qty: int = 1

class CartItemOut(BaseModel):
    barcode: str
    name: str
    unit_price: float
    qty: int
    line_total: float

class CartStateOut(BaseModel):
    cart_id: str
    session_id: str
    items: List[CartItemOut]
    total: float
    updated_at: datetime

class CheckoutIn(BaseModel):
    cart_id: str
    session_id: str
    payment_mode: Literal["DEMO"] = "DEMO"
