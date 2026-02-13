import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.staticfiles import StaticFiles

from app.routes.products import router as products_router
from app.routes.carts import router as carts_router
from app.routes.auth import router as auth_router
from app.admin.router import router as admin_router


def create_app() -> FastAPI:
    app = FastAPI(title="SmartCart Backend", version="1.0.0")

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Sessions (admin login cookies)
    session_secret = os.getenv("SESSION_SECRET", "dev-secret-change-me")
    app.add_middleware(SessionMiddleware, secret_key=session_secret)

    # Static mount
    BASE_DIR = Path(__file__).resolve().parent  # .../app
    ADMIN_STATIC_DIR = BASE_DIR / "admin" / "static"
    app.mount("/admin/static", StaticFiles(directory=str(ADMIN_STATIC_DIR)), name="admin_static")

    # Routers
    app.include_router(auth_router)
    app.include_router(products_router)
    app.include_router(carts_router)
    app.include_router(admin_router)  # admin router already has prefix="/admin"

    @app.get("/health")
    def health():
        return {"ok": True, "service": "smartcart-backend"}

    return app


app = create_app()
