import ulid
from datetime import datetime, timezone
from app.models.dynamo import put_item, get_item, query_pk, update_item, delete_item, query_gsi, scan_filter
from boto3.dynamodb.conditions import Attr

TABLE = "DYNAMO_TABLE_CONTENT"
def _now(): return datetime.now(timezone.utc).isoformat()
def _uid(): return str(ulid.new())

# ── Subjects ──────────────────────────────────────────────────────
def create_subject(name, sme_id, created_by):
    sid  = _uid()
    item = {"PK": f"SUBJ#{sid}", "SK": "META", "subject_id": sid,
            "name": name, "sme_id": sme_id, "created_by": created_by,
            "published": False, "created_at": _now()}
    return put_item(TABLE, item)

def get_all_subjects(published_only=False):
    f = Attr("SK").eq("META")
    items = scan_filter(TABLE, f)
    if published_only:
        # Handle both Boolean True and string "true" stored in DynamoDB
        items = [i for i in items
                 if i.get("published") is True or i.get("published") == "true"]
    return items

def get_subject(sid):
    return get_item(TABLE, f"SUBJ#{sid}", "META")

# ── Chapters ─────────────────────────────────────────────────────
def create_chapter(subject_id, title, order_index, created_by):
    cid  = _uid()
    item = {"PK": f"SUBJ#{subject_id}", "SK": f"CHAPTER#{cid}",
            "chapter_id": cid, "subject_id": subject_id, "title": title,
            "order_index": order_index, "published": False,
            "sme_id": created_by, "created_by": created_by, "created_at": _now()}
    return put_item(TABLE, item)

def get_chapters(subject_id, published_only=False):
    items = query_pk(TABLE, f"SUBJ#{subject_id}", sk_prefix="CHAPTER#")
    if published_only:
        items = [i for i in items
                 if i.get("published") is True or i.get("published") == "true"]
    return sorted(items, key=lambda x: x.get("order_index", 0))

def get_chapter(subject_id, chapter_id):
    return get_item(TABLE, f"SUBJ#{subject_id}", f"CHAPTER#{chapter_id}")

def update_chapter(subject_id, chapter_id, updates):
    updates["updated_at"] = _now()
    update_item(TABLE, f"SUBJ#{subject_id}", f"CHAPTER#{chapter_id}", updates)

def delete_chapter(subject_id, chapter_id):
    delete_item(TABLE, f"SUBJ#{subject_id}", f"CHAPTER#{chapter_id}")

# ── Subchapters ───────────────────────────────────────────────────
def create_subchapter(subject_id, chapter_id, title, order_index, created_by):
    sid  = _uid()
    item = {"PK": f"SUBJ#{subject_id}",
            "SK": f"SUBCHAPTER#{chapter_id}#{sid}",
            "sub_id": sid, "chapter_id": chapter_id,
            "subject_id": subject_id, "title": title,
            "order_index": order_index, "published": False,
            "sme_id": created_by, "created_by": created_by, "created_at": _now()}
    return put_item(TABLE, item)

def get_subchapters(subject_id, chapter_id, published_only=False):
    items = query_pk(TABLE, f"SUBJ#{subject_id}",
                     sk_prefix=f"SUBCHAPTER#{chapter_id}#")
    if published_only:
        items = [i for i in items
                 if i.get("published") is True or i.get("published") == "true"]
    return sorted(items, key=lambda x: x.get("order_index", 0))

def get_subchapter(subject_id, chapter_id, sub_id):
    return get_item(TABLE, f"SUBJ#{subject_id}",
                    f"SUBCHAPTER#{chapter_id}#{sub_id}")

def update_subchapter(subject_id, chapter_id, sub_id, updates):
    updates["updated_at"] = _now()
    update_item(TABLE, f"SUBJ#{subject_id}",
                f"SUBCHAPTER#{chapter_id}#{sub_id}", updates)

# ── Topics ────────────────────────────────────────────────────────
def create_topic(subject_id, chapter_id, sub_id, title,
                 order_index, content_json, created_by):
    tid  = _uid()
    item = {"PK": f"SUBJ#{subject_id}",
            "SK": f"TOPIC#{chapter_id}#{sub_id}#{tid}",
            "topic_id": tid, "sub_id": sub_id, "chapter_id": chapter_id,
            "subject_id": subject_id, "title": title,
            "order_index": order_index, "content_json": content_json,
            "media": [], "published": False,
            "sme_id": created_by, "created_by": created_by, "created_at": _now()}
    return put_item(TABLE, item)

def get_topics(subject_id, chapter_id, sub_id, published_only=False):
    items = query_pk(TABLE, f"SUBJ#{subject_id}",
                     sk_prefix=f"TOPIC#{chapter_id}#{sub_id}#")
    if published_only:
        items = [i for i in items
                 if i.get("published") is True or i.get("published") == "true"]
    return sorted(items, key=lambda x: x.get("order_index", 0))

def get_topic(subject_id, chapter_id, sub_id, topic_id):
    return get_item(TABLE, f"SUBJ#{subject_id}",
                    f"TOPIC#{chapter_id}#{sub_id}#{topic_id}")

def update_topic(subject_id, chapter_id, sub_id, topic_id, updates):
    updates["updated_at"] = _now()
    update_item(TABLE, f"SUBJ#{subject_id}",
                f"TOPIC#{chapter_id}#{sub_id}#{topic_id}", updates)

def get_sme_content(sme_id):
    return query_gsi(TABLE, "sme_id-index", "sme_id", sme_id)