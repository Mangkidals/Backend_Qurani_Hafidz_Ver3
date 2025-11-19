"""JWT Token Validation for Supabase Auth"""
import os
from typing import Optional, Dict

def decode_supabase_token(token: str) -> Optional[Dict]:
    """Decode Supabase JWT token"""
    try:
        import jwt
        jwt_secret = os.getenv("SUPABASE_JWT_SECRET")
        if not jwt_secret:
            print("⚠️ SUPABASE_JWT_SECRET not set")
            return None
        
        decoded = jwt.decode(token, jwt_secret, algorithms=["HS256"], options={"verify_exp": True, "verify_aud": False})
        return {"user_uuid": decoded.get("sub"), "email": decoded.get("email"), "role": decoded.get("role", "authenticated")}
    except Exception as e:
        print(f"❌ Token decode error: {e}")
        return None

def extract_user_from_query_params(query_params: dict) -> Optional[Dict]:
    """Extract user from WebSocket query params"""
    token = query_params.get("token")
    return decode_supabase_token(token) if token else None

def extract_user_from_message(message: dict) -> Optional[Dict]:
    """Extract user from WebSocket message (fallback)"""
    user_uuid = message.get("user_uuid")
    user_email = message.get("user_email")
    if user_uuid:
        return {"user_uuid": user_uuid, "email": user_email, "role": "authenticated"}
    return None
