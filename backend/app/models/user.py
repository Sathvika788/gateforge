import bcrypt, ulid
from datetime import datetime, timezone
from app.models.dynamo import put_item, get_item, update_item, scan_filter, query_gsi
from boto3.dynamodb.conditions import Attr

TABLE = "DYNAMO_TABLE_USERS"

def _now(): return datetime.now(timezone.utc).isoformat()

def create_user(name, email, password, role="student"):
    uid    = str(ulid.new())
    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    item   = {
        "PK": uid, "SK": "PROFILE",
        "email": email.lower().strip(), "name": name,
        "role": role, "hashed_password": hashed,
        "subscription_plan": "none", "subscription_end": None,
        "subject_id": None, "is_active": True,
        "created_at": _now(), "updated_at": _now(),
    }
    put_item(TABLE, item)
    return _safe(item)

def get_user_by_id(uid):
    item = get_item(TABLE, uid, "PROFILE")
    return _safe(item) if item else None

def get_user_by_email(email):
    items = query_gsi(TABLE, "email-index", "email", email.lower().strip())
    return _safe(items[0]) if items else None

def get_all_users(role=None):
    f = Attr("SK").eq("PROFILE")
    if role: f = f & Attr("role").eq(role)
    items = scan_filter(TABLE, f)
    return [_safe(i) for i in items]

def update_subscription(uid, plan, end_date):
    update_item(TABLE, uid, "PROFILE",
                {"subscription_plan": plan, "subscription_end": end_date,
                 "updated_at": _now()})

def update_user(uid, fields):
    fields["updated_at"] = _now()
    update_item(TABLE, uid, "PROFILE", fields)

def set_active(uid, active):
    update_item(TABLE, uid, "PROFILE",
                {"is_active": active, "updated_at": _now()})

def verify_password(user, password):
    raw = get_item(TABLE, user["user_id"], "PROFILE")
    if not raw: return False
    return bcrypt.checkpw(password.encode(), raw["hashed_password"].encode())

def _safe(item):
    if not item: return None
    out = {k: v for k, v in item.items() if k not in ("hashed_password","SK")}
    out["user_id"] = item["PK"]
    return out
