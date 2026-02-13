from fastapi import APIRouter, Header, HTTPException
from app.security import verify_firebase_token
from app.config import settings

router = APIRouter(prefix="/admin", tags=["admin"])

async def require_admin(authorization: str):
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = authorization.split(" ", 1)[1].strip()
    claims = await verify_firebase_token(token)
    email = (claims.get("email") or "").lower()
    if email not in settings.admin_emails_list:
        raise HTTPException(status_code=403, detail="Admin only")
    return claims

@router.get("/me")
async def admin_me(authorization: str = Header(default="")):
    claims = await require_admin(authorization)
    return {"email": claims.get("email"), "uid": claims.get("user_id")}
