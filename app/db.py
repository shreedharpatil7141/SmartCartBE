import os
from functools import lru_cache

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.server_api import ServerApi

# Load .env from project root (smartcart_backend/.env)
load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI", "").strip()
MONGODB_DB = os.getenv("MONGODB_DB", "smartcart").strip()

# Optional collections (you can change names later)
COL_PRODUCTS = os.getenv("COL_PRODUCTS", "products").strip()
COL_CARTS = os.getenv("COL_CARTS", "carts").strip()
COL_ADMINS = os.getenv("COL_ADMINS", "admins").strip()

def _default_uri_if_missing() -> str:
    # If user didn’t set MONGODB_URI, fall back to local MongoDB
    # (If you are NOT using local MongoDB, set MONGODB_URI in .env)
    return "mongodb://127.0.0.1:27017"

@lru_cache(maxsize=1)
def get_client() -> MongoClient:
    """
    Cached MongoClient.
    - Atlas uses mongodb+srv://... (TLS handled by driver)
    - Local uses mongodb://127.0.0.1:27017
    """
    uri = MONGODB_URI or _default_uri_if_missing()

    # ServerApi helps with Atlas stability (recommended by MongoDB)
    client = MongoClient(
        uri,
        server_api=ServerApi("1"),
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=5000,
        socketTimeoutMS=5000,
    )
    return client

def get_db():
    return get_client()[MONGODB_DB]

# Convenience helpers
def products_col():
    return get_db()[COL_PRODUCTS]

def carts_col():
    return get_db()[COL_CARTS]

def admins_col():
    return get_db()[COL_ADMINS]
