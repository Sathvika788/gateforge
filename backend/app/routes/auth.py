from flask import Blueprint, request, jsonify, g
from app.models.user import create_user, get_user_by_email, get_user_by_id, verify_password, update_user
from app.middleware.auth import generate_tokens, decode_token, require_auth
from app.utils.aws import send_welcome
import jwt

auth_bp = Blueprint("auth", __name__)

@auth_bp.post("/signup")
def signup():
    d = request.get_json(silent=True) or {}
    for f in ("name","email","password"):
        if not d.get(f):
            return jsonify({"error": f"{f} is required"}), 400
    if len(d["password"]) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400
    if get_user_by_email(d["email"]):
        return jsonify({"error": "Email already registered"}), 409
    user = create_user(d["name"], d["email"], d["password"], role="student")
    try: send_welcome(d["email"], d["name"])
    except: pass
    return jsonify({"user": user, **generate_tokens(user["user_id"], user["role"])}), 201

@auth_bp.post("/login")
def login():
    d = request.get_json(silent=True) or {}
    if not d.get("email") or not d.get("password"):
        return jsonify({"error": "Email and password required"}), 400
    user = get_user_by_email(d["email"])
    if not user or not verify_password(user, d["password"]):
        return jsonify({"error": "Invalid credentials"}), 401
    if not user.get("is_active", True):
        return jsonify({"error": "Account deactivated"}), 403
    return jsonify({"user": user, **generate_tokens(user["user_id"], user["role"])}), 200

@auth_bp.post("/refresh")
def refresh():
    d = request.get_json(silent=True) or {}
    tok = d.get("refresh_token")
    if not tok: return jsonify({"error": "refresh_token required"}), 400
    try:
        p = decode_token(tok)
        if p.get("type") != "refresh": raise jwt.InvalidTokenError
    except jwt.ExpiredSignatureError:
        return jsonify({"error": "Refresh token expired"}), 401
    except jwt.InvalidTokenError:
        return jsonify({"error": "Invalid token"}), 401
    return jsonify(generate_tokens(p["sub"], p["role"])), 200

@auth_bp.get("/me")
@require_auth
def me():
    user = get_user_by_id(g.user_id)
    if not user: return jsonify({"error": "Not found"}), 404
    return jsonify(user), 200

@auth_bp.post("/logout")
@require_auth
def logout():
    return jsonify({"message": "Logged out"}), 200

@auth_bp.post("/change-password")
@require_auth
def change_password():
    d = request.get_json(silent=True) or {}
    if not d.get("current_password") or not d.get("new_password"):
        return jsonify({"error": "Both passwords required"}), 400
    user = get_user_by_id(g.user_id)
    if not verify_password(user, d["current_password"]):
        return jsonify({"error": "Incorrect current password"}), 401
    import bcrypt
    from app.models.dynamo import update_item
    h = bcrypt.hashpw(d["new_password"].encode(), bcrypt.gensalt()).decode()
    update_item("DYNAMO_TABLE_USERS", g.user_id, "PROFILE",
                {"hashed_password": h})
    return jsonify({"message": "Password updated"}), 200
