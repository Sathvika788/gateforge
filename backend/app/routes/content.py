from flask import Blueprint, request, jsonify, g
from app.middleware.auth import (require_auth, require_role,
                                  require_subscription, require_sme_subject,
                                  _check_student_access)
from app.models import content as cm
from app.utils.aws import presigned_upload, cdn_url

content_bp = Blueprint("content", __name__)

def _student_check():
    allowed, reason = _check_student_access()
    if not allowed:
        return jsonify({"error": reason, "upgrade_required": True}), 403
    return None

# ── Subjects ──────────────────────────────────────────────────────
@content_bp.get("/subjects")
@require_auth
def list_subjects():
    if g.role != "student":
        return jsonify(cm.get_all_subjects(published_only=False)), 200
    err = _student_check()
    if err: return err
    return jsonify(cm.get_all_subjects(published_only=False)), 200

@content_bp.post("/subjects")
@require_role("admin","central_admin")
def create_subject():
    d = request.get_json(silent=True) or {}
    if not d.get("name") or not d.get("sme_id"):
        return jsonify({"error":"name and sme_id required"}), 400
    return jsonify(cm.create_subject(d["name"], d["sme_id"], g.user_id)), 201

@content_bp.get("/subjects/<subject_id>")
@require_auth
def get_subject(subject_id):
    s = cm.get_subject(subject_id)
    return (jsonify(s), 200) if s else (jsonify({"error":"Not found"}), 404)

@content_bp.patch("/subjects/<subject_id>")
@require_role("admin","central_admin","sme")
def patch_subject(subject_id):
    d = request.get_json(silent=True) or {}
    from app.models.dynamo import update_item
    update_item("DYNAMO_TABLE_CONTENT", f"SUBJ#{subject_id}", "META",
                {k:v for k,v in d.items() if k in ("name","published")})
    return jsonify({"message":"Updated"}), 200

@content_bp.delete("/subjects/<subject_id>")
@require_role("admin","central_admin")
def delete_subject(subject_id):
    from app.models.dynamo import delete_item, query_pk
    items = query_pk("DYNAMO_TABLE_CONTENT", f"SUBJ#{subject_id}")
    for item in items:
        delete_item("DYNAMO_TABLE_CONTENT", f"SUBJ#{subject_id}", item["SK"])
    return jsonify({"message":"Subject and all content deleted"}), 200

# ── Chapters ──────────────────────────────────────────────────────
@content_bp.get("/subjects/<subject_id>/chapters")
@require_auth
def list_chapters(subject_id):
    if g.role != "student":
        return jsonify(cm.get_chapters(subject_id, published_only=False)), 200
    err = _student_check()
    if err: return err
    return jsonify(cm.get_chapters(subject_id, published_only=False)), 200

@content_bp.post("/subjects/<subject_id>/chapters")
@require_sme_subject
def create_chapter(subject_id):
    d = request.get_json(silent=True) or {}
    if not d.get("title"): return jsonify({"error":"title required"}), 400
    return jsonify(cm.create_chapter(subject_id, d["title"],
                                     d.get("order_index",0), g.user_id)), 201

@content_bp.patch("/subjects/<subject_id>/chapters/<chapter_id>")
@require_sme_subject
def update_chapter(subject_id, chapter_id):
    d = request.get_json(silent=True) or {}
    cm.update_chapter(subject_id, chapter_id,
                      {k:v for k,v in d.items()
                       if k in ("title","order_index","published")})
    return jsonify({"message":"Updated"}), 200

@content_bp.delete("/subjects/<subject_id>/chapters/<chapter_id>")
@require_sme_subject
def delete_chapter(subject_id, chapter_id):
    # Delete chapter + all its subchapters + topics
    from app.models.dynamo import delete_item, query_pk
    items = query_pk("DYNAMO_TABLE_CONTENT", f"SUBJ#{subject_id}")
    prefix = chapter_id
    for item in items:
        sk = item["SK"]
        if (sk == f"CHAPTER#{chapter_id}" or
            sk.startswith(f"SUBCHAPTER#{chapter_id}#") or
            sk.startswith(f"TOPIC#{chapter_id}#")):
            delete_item("DYNAMO_TABLE_CONTENT", f"SUBJ#{subject_id}", sk)
    return jsonify({"message":"Chapter and all subchapters/topics deleted"}), 200

# ── Subchapters ───────────────────────────────────────────────────
@content_bp.get("/subjects/<subject_id>/chapters/<chapter_id>/subchapters")
@require_auth
def list_subchapters(subject_id, chapter_id):
    if g.role != "student":
        return jsonify(cm.get_subchapters(subject_id, chapter_id, False)), 200
    err = _student_check()
    if err: return err
    return jsonify(cm.get_subchapters(subject_id, chapter_id, False)), 200

@content_bp.post("/subjects/<subject_id>/chapters/<chapter_id>/subchapters")
@require_sme_subject
def create_subchapter(subject_id, chapter_id):
    d = request.get_json(silent=True) or {}
    if not d.get("title"): return jsonify({"error":"title required"}), 400
    return jsonify(cm.create_subchapter(subject_id, chapter_id, d["title"],
                                        d.get("order_index",0), g.user_id)), 201

@content_bp.patch("/subjects/<subject_id>/chapters/<chapter_id>/subchapters/<sub_id>")
@require_sme_subject
def update_subchapter(subject_id, chapter_id, sub_id):
    d = request.get_json(silent=True) or {}
    cm.update_subchapter(subject_id, chapter_id, sub_id,
                         {k:v for k,v in d.items()
                          if k in ("title","order_index","published")})
    return jsonify({"message":"Updated"}), 200

@content_bp.delete("/subjects/<subject_id>/chapters/<chapter_id>/subchapters/<sub_id>")
@require_sme_subject
def delete_subchapter(subject_id, chapter_id, sub_id):
    # Delete subchapter + all its topics
    from app.models.dynamo import delete_item, query_pk
    items = query_pk("DYNAMO_TABLE_CONTENT", f"SUBJ#{subject_id}")
    for item in items:
        sk = item["SK"]
        if (sk == f"SUBCHAPTER#{chapter_id}#{sub_id}" or
            sk.startswith(f"TOPIC#{chapter_id}#{sub_id}#")):
            delete_item("DYNAMO_TABLE_CONTENT", f"SUBJ#{subject_id}", sk)
    return jsonify({"message":"Subchapter and all topics deleted"}), 200

# ── Topics ────────────────────────────────────────────────────────
@content_bp.get("/subjects/<subject_id>/chapters/<chapter_id>/subchapters/<sub_id>/topics")
@require_auth
def list_topics(subject_id, chapter_id, sub_id):
    if g.role != "student":
        return jsonify(cm.get_topics(subject_id, chapter_id, sub_id, False)), 200
    err = _student_check()
    if err: return err
    return jsonify(cm.get_topics(subject_id, chapter_id, sub_id, False)), 200

@content_bp.get("/subjects/<subject_id>/chapters/<chapter_id>/subchapters/<sub_id>/topics/<topic_id>")
@require_auth
@require_subscription
def get_topic(subject_id, chapter_id, sub_id, topic_id):
    t = cm.get_topic(subject_id, chapter_id, sub_id, topic_id)
    if not t: return jsonify({"error":"Not found"}), 404
    for m in t.get("media", []):
        if m.get("s3_key"): m["url"] = cdn_url(m["s3_key"])
    return jsonify(t), 200

@content_bp.post("/subjects/<subject_id>/chapters/<chapter_id>/subchapters/<sub_id>/topics")
@require_sme_subject
def create_topic(subject_id, chapter_id, sub_id):
    d = request.get_json(silent=True) or {}
    if not d.get("title"): return jsonify({"error":"title required"}), 400
    return jsonify(cm.create_topic(subject_id, chapter_id, sub_id, d["title"],
                                   d.get("order_index",0),
                                   d.get("content_json",{}), g.user_id)), 201

@content_bp.patch("/subjects/<subject_id>/chapters/<chapter_id>/subchapters/<sub_id>/topics/<topic_id>")
@require_sme_subject
def update_topic(subject_id, chapter_id, sub_id, topic_id):
    d = request.get_json(silent=True) or {}
    cm.update_topic(subject_id, chapter_id, sub_id, topic_id,
                    {k:v for k,v in d.items()
                     if k in ("title","order_index","content_json","published","media")})
    return jsonify({"message":"Updated"}), 200

@content_bp.delete("/subjects/<subject_id>/chapters/<chapter_id>/subchapters/<sub_id>/topics/<topic_id>")
@require_sme_subject
def delete_topic(subject_id, chapter_id, sub_id, topic_id):
    from app.models.dynamo import delete_item
    delete_item("DYNAMO_TABLE_CONTENT", f"SUBJ#{subject_id}",
                f"TOPIC#{chapter_id}#{sub_id}#{topic_id}")
    return jsonify({"message":"Topic deleted"}), 200

# ── Upload URL ────────────────────────────────────────────────────
@content_bp.post("/upload-url")
@require_auth
def upload_url():
    d = request.get_json(silent=True) or {}
    if not d.get("filename") or not d.get("content_type"):
        return jsonify({"error":"filename and content_type required"}), 400
    folder = "videos" if "video" in d["content_type"] else "images"
    return jsonify(presigned_upload(d["filename"], d["content_type"], folder)), 200