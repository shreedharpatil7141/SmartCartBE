from fastapi import APIRouter, Header, HTTPException
from app.security import verify_firebase_token

router = APIRouter(prefix="/auth", tags=["auth"])

@router.get("/whoami")
async def whoami(authorization: str = Header(default="")):
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = authorization.split(" ", 1)[1].strip()
    claims = await verify_firebase_token(token)
    return {
        "uid": claims.get("user_id"),
        "email": claims.get("email"),
        "name": claims.get("name"),
    }
