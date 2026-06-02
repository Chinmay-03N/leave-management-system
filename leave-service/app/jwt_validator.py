from fastapi import Request, HTTPException


def get_current_user(request: Request) -> dict:
    """Extract user info injected by API Gateway."""
    user_id = request.headers.get("X-User-Id")
    role = request.headers.get("X-User-Role")
    email = request.headers.get("X-User-Email")
    if not user_id or not role:
        raise HTTPException(status_code=401, detail="Authentication required")
    return {"user_id": user_id, "role": role, "email": email}
