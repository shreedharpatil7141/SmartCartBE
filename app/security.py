import time
import httpx
from jose import jwt
from jose.exceptions import JWTError, JWSError
from fastapi import HTTPException
from app.config import settings

GOOGLE_CERTS_URL = (
    "https://www.googleapis.com/robot/v1/metadata/x509/"
    "securetoken@system.gserviceaccount.com"
)

_cached_keys: dict[str, str] = {}
_cached_exp: int = 0


async def _get_google_keys() -> dict[str, str]:
    """
    Returns dict: {kid: x509_cert_pem_string}
    Cached for ~1 hour.
    """
    global _cached_keys, _cached_exp
    now = int(time.time())
    if _cached_keys and now < _cached_exp:
        return _cached_keys

    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(GOOGLE_CERTS_URL)
        r.raise_for_status()
        _cached_keys = r.json()

    _cached_exp = now + 3600
    return _cached_keys


async def verify_firebase_token(id_token: str) -> dict:
    """
    Verifies Firebase ID token (RS256) using Google public certs.

    Requirements:
    - settings.firebase_project_id must be set correctly (your Firebase project id)
    """
    if not id_token or id_token.count(".") != 2:
        raise HTTPException(status_code=401, detail="Invalid Firebase token (not JWT)")

    # 1) Read header safely
    try:
        header = jwt.get_unverified_header(id_token)
    except (JWTError, JWSError, ValueError) as e:
        raise HTTPException(status_code=401, detail=f"Invalid token header: {str(e)}")

    kid = header.get("kid")
    if not kid:
        raise HTTPException(status_code=401, detail="Invalid token header: missing kid")

    # 2) Load google certs and pick cert by kid
    keys = await _get_google_keys()
    cert = keys.get(kid)
    if not cert:
        # refresh once (sometimes kid rotates)
        global _cached_keys, _cached_exp
        _cached_keys = {}
        _cached_exp = 0
        keys = await _get_google_keys()
        cert = keys.get(kid)
        if not cert:
            raise HTTPException(status_code=401, detail="Unknown token kid (key rotated?)")

    project_id = getattr(settings, "firebase_project_id", None) or getattr(settings, "FIREBASE_PROJECT_ID", None)
    if not project_id:
        raise HTTPException(status_code=500, detail="Server misconfigured: firebase_project_id missing in settings")

    issuer = f"https://securetoken.google.com/{project_id}"

    # 3) Verify signature + audience + issuer
    try:
        claims = jwt.decode(
            id_token,
            key=cert,                 # ✅ x509 cert PEM from Google
            algorithms=["RS256"],
            audience=project_id,      # ✅ aud must be your Firebase project id
            issuer=issuer,            # ✅ issuer must match project
            options={
                "verify_signature": True,
                "verify_aud": True,
                "verify_iss": True,
                "verify_exp": True,
            },
        )
        return claims

    except Exception as e:
        # ✅ never crash -> always 401
        raise HTTPException(status_code=401, detail=f"Token verify failed: {str(e)}")
