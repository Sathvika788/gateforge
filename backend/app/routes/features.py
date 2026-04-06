"""
features.py — All feature API routes
Progress, Bookmarks, Notes, Streaks, Leaderboard,
Notifications, Forum, Exam Countdown, Certificates,
Bulk Import, Analytics, Video Progress
"""
from flask import Blueprint, request, jsonify, g
from app.middleware.auth import require_auth, require_role, require_subscription
from app.models.dynamo import (put_item, get_item, query_pk, query_gsi,
                                update_item, scan_filter, delete_item)
from app.models.user import get_all_users, get_user_by_id
from app.models import test as tm
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import uuid, json

features_bp = Blueprint("features", __name__)

def _now(): return datetime.now(timezone.utc).isoformat()
def _uid(): return str(uuid.uuid4())
U = "DYNAMO_TABLE_USERS"
C = "DYNAMO_TABLE_CONTENT"
T = "DYNAMO_TABLE_TESTS"

# ── PROGRESS ──────────────────────────────────────────────────────
@features_bp.post("/progress/complete")
@require_auth
@require_subscription
def mark_complete():
    d = request.get_json(silent=True) or {}
    topic_id = d.get("topic_id")
    if not topic_id: return jsonify({"error": "topic_id required"}), 400
    put_item(U, {
        "PK": g.user_id, "SK": f"PROGRESS#{topic_id}",
        "topic_id": topic_id, "completed_at": _now(),
        "subject_id": d.get("subject_id",""),
        "chapter_id": d.get("chapter_id",""),
    })
    return jsonify({"message": "Marked complete"}), 200

@features_bp.get("/progress/all")
@require_auth
def get_all_progress():
    items = query_pk(U, g.user_id, sk_prefix="PROGRESS#")
    return jsonify(items), 200

@features_bp.get("/progress/stats")
@require_auth
def progress_stats():
    items  = query_pk(U, g.user_id, sk_prefix="PROGRESS#")
    by_subj = {}
    for i in items:
        s = i.get("subject_id","unknown")
        by_subj[s] = by_subj.get(s, 0) + 1
    return jsonify({"total_completed": len(items), "by_subject": by_subj}), 200

# ── BOOKMARKS ─────────────────────────────────────────────────────
@features_bp.post("/bookmarks")
@require_auth
def add_bookmark():
    d = request.get_json(silent=True) or {}
    tid = d.get("topic_id")
    if not tid: return jsonify({"error": "topic_id required"}), 400
    put_item(U, {
        "PK": g.user_id, "SK": f"BOOKMARK#{tid}",
        "topic_id": tid, "title": d.get("title",""),
        "subject_id": d.get("subject_id",""),
        "bookmarked_at": _now(),
    })
    return jsonify({"message": "Bookmarked"}), 200

@features_bp.delete("/bookmarks/<topic_id>")
@require_auth
def remove_bookmark(topic_id):
    delete_item(U, g.user_id, f"BOOKMARK#{topic_id}")
    return jsonify({"message": "Removed"}), 200

@features_bp.get("/bookmarks")
@require_auth
def get_bookmarks():
    items = query_pk(U, g.user_id, sk_prefix="BOOKMARK#")
    return jsonify(items), 200

# ── NOTES ─────────────────────────────────────────────────────────
@features_bp.post("/notes")
@require_auth
def save_note():
    d = request.get_json(silent=True) or {}
    tid = d.get("topic_id")
    if not tid: return jsonify({"error": "topic_id required"}), 400
    put_item(U, {
        "PK": g.user_id, "SK": f"NOTE#{tid}",
        "topic_id": tid, "content": d.get("content",""),
        "title": d.get("title",""), "updated_at": _now(),
    })
    return jsonify({"message": "Saved"}), 200

@features_bp.get("/notes")
@require_auth
def get_notes():
    items = query_pk(U, g.user_id, sk_prefix="NOTE#")
    return jsonify(items), 200

@features_bp.delete("/notes/<topic_id>")
@require_auth
def delete_note(topic_id):
    delete_item(U, g.user_id, f"NOTE#{topic_id}")
    return jsonify({"message": "Deleted"}), 200

# ── STREAKS ───────────────────────────────────────────────────────
@features_bp.post("/streak/ping")
@require_auth
def ping_streak():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    streak = get_item(U, g.user_id, "STREAK") or {}
    last   = streak.get("last_date","")
    count  = int(streak.get("count", 0))
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    if last == today:
        return jsonify({"streak": count, "message": "Already pinged today"}), 200
    count = count + 1 if last == yesterday else 1
    put_item(U, {"PK": g.user_id, "SK": "STREAK",
                 "count": count, "last_date": today,
                 "longest": max(int(streak.get("longest",0)), count)})
    return jsonify({"streak": count, "last_date": today}), 200

@features_bp.get("/streak")
@require_auth
def get_streak():
    s = get_item(U, g.user_id, "STREAK") or {"count":0,"longest":0,"last_date":""}
    today     = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    yesterday = (datetime.now(timezone.utc)-timedelta(days=1)).strftime("%Y-%m-%d")
    active    = s.get("last_date","") in [today, yesterday]
    return jsonify({**s, "active": active, "count": int(s.get("count",0)),
                    "longest": int(s.get("longest",0))}), 200

# ── LEADERBOARD ───────────────────────────────────────────────────
@features_bp.get("/leaderboard")
@require_auth
def leaderboard():
    students = get_all_users(role="student")
    board    = []
    for s in students:
        attempts = tm.get_user_attempts(s["user_id"])
        if not attempts: continue
        scores  = [float(a.get("score",0)) for a in attempts if a.get("status")=="submitted"]
        if not scores: continue
        board.append({
            "user_id":     s["user_id"],
            "name":        s.get("name",""),
            "tests_taken": len(scores),
            "avg_score":   round(sum(scores)/len(scores),1),
            "best_score":  round(max(scores),1),
            "total_score": round(sum(scores),1),
        })
    board.sort(key=lambda x: x["best_score"], reverse=True)
    for i, b in enumerate(board): b["rank"] = i+1
    return jsonify(board[:50]), 200

# ── NOTIFICATIONS ─────────────────────────────────────────────────
@features_bp.post("/notifications/send")
@require_role("admin","central_admin")
def send_notification():
    d = request.get_json(silent=True) or {}
    if not d.get("title"): return jsonify({"error":"title required"}),400
    target   = d.get("target","all")
    students = get_all_users(role="student") if target=="all" else [get_user_by_id(target)]
    nid      = _uid()
    for s in students:
        if not s: continue
        put_item(U, {
            "PK": s["user_id"], "SK": f"NOTIF#{nid}",
            "notif_id": nid, "title": d["title"],
            "body": d.get("body",""), "type": d.get("type","info"),
            "read": False, "created_at": _now(),
        })
    return jsonify({"message":f"Sent to {len(students)} students"}),200

@features_bp.get("/notifications")
@require_auth
def get_notifications():
    items = query_pk(U, g.user_id, sk_prefix="NOTIF#")
    items.sort(key=lambda x: x.get("created_at",""), reverse=True)
    return jsonify(items), 200

@features_bp.post("/notifications/<notif_id>/read")
@require_auth
def mark_read(notif_id):
    update_item(U, g.user_id, f"NOTIF#{notif_id}", {"read": True})
    return jsonify({"message":"Marked read"}), 200

@features_bp.post("/notifications/read-all")
@require_auth
def read_all():
    items = query_pk(U, g.user_id, sk_prefix="NOTIF#")
    for i in items:
        update_item(U, g.user_id, i["SK"], {"read": True})
    return jsonify({"message":"All read"}), 200

@features_bp.get("/notifications/unread-count")
@require_auth
def unread_count():
    items = query_pk(U, g.user_id, sk_prefix="NOTIF#")
    count = sum(1 for i in items if not i.get("read"))
    return jsonify({"count": count}), 200

# ── FORUM ─────────────────────────────────────────────────────────
@features_bp.post("/forum/posts")
@require_auth
def create_post():
    d = request.get_json(silent=True) or {}
    if not d.get("title"): return jsonify({"error":"title required"}),400
    pid  = _uid()
    user = get_user_by_id(g.user_id) or {}
    put_item(C, {
        "PK":"FORUM", "SK":f"POST#{pid}",
        "post_id":pid, "title":d["title"], "body":d.get("body",""),
        "author_id":g.user_id, "author_name":user.get("name",""),
        "subject_id":d.get("subject_id",""), "solved":False,
        "replies":0, "created_at":_now(),
    })
    return jsonify({"post_id":pid}), 201

@features_bp.get("/forum/posts")
@require_auth
def list_posts():
    items = query_pk(C, "FORUM", sk_prefix="POST#")
    items.sort(key=lambda x: x.get("created_at",""), reverse=True)
    return jsonify(items), 200

@features_bp.get("/forum/posts/<post_id>")
@require_auth
def get_post(post_id):
    post    = get_item(C, "FORUM", f"POST#{post_id}")
    replies = query_pk(C, "FORUM", sk_prefix=f"REPLY#{post_id}#")
    replies.sort(key=lambda x: x.get("created_at",""))
    return jsonify({"post": post, "replies": replies}), 200

@features_bp.post("/forum/posts/<post_id>/replies")
@require_auth
def add_reply(post_id):
    d = request.get_json(silent=True) or {}
    if not d.get("body"): return jsonify({"error":"body required"}),400
    rid  = _uid()
    user = get_user_by_id(g.user_id) or {}
    put_item(C, {
        "PK":"FORUM", "SK":f"REPLY#{post_id}#{rid}",
        "reply_id":rid, "post_id":post_id, "body":d["body"],
        "author_id":g.user_id, "author_name":user.get("name",""),
        "is_sme": g.role in ("sme","admin","central_admin"),
        "created_at":_now(),
    })
    post = get_item(C, "FORUM", f"POST#{post_id}") or {}
    update_item(C, "FORUM", f"POST#{post_id}",
                {"replies": int(post.get("replies",0))+1})
    return jsonify({"reply_id":rid}), 201

@features_bp.post("/forum/posts/<post_id>/solve")
@require_auth
def mark_solved(post_id):
    update_item(C, "FORUM", f"POST#{post_id}", {"solved": True})
    return jsonify({"message":"Marked solved"}), 200

# ── EXAM COUNTDOWN ────────────────────────────────────────────────
@features_bp.get("/exam-date")
@require_auth
def get_exam_date():
    item = get_item(C, "CONFIG", "EXAM_DATE")
    return jsonify(item or {}), 200

@features_bp.post("/exam-date")
@require_role("admin","central_admin")
def set_exam_date():
    d = request.get_json(silent=True) or {}
    if not d.get("exam_date"): return jsonify({"error":"exam_date required"}),400
    put_item(C, {"PK":"CONFIG","SK":"EXAM_DATE",
                 "exam_date":d["exam_date"], "label":d.get("label","GATE 2027"),
                 "updated_at":_now()})
    return jsonify({"message":"Exam date set"}), 200

# ── CERTIFICATES ──────────────────────────────────────────────────
@features_bp.post("/certificates/generate")
@require_auth
def generate_cert():
    d = request.get_json(silent=True) or {}
    subject_id = d.get("subject_id")
    if not subject_id: return jsonify({"error":"subject_id required"}),400
    user  = get_user_by_id(g.user_id) or {}
    cid   = _uid()
    put_item(U, {
        "PK": g.user_id, "SK": f"CERT#{cid}",
        "cert_id": cid, "subject_id": subject_id,
        "subject_name": d.get("subject_name",""),
        "student_name": user.get("name",""),
        "issued_at": _now(),
    })
    return jsonify({"cert_id":cid, "issued_at":_now()}), 201

@features_bp.get("/certificates")
@require_auth
def get_certs():
    items = query_pk(U, g.user_id, sk_prefix="CERT#")
    return jsonify(items), 200

# ── BULK IMPORT ───────────────────────────────────────────────────
@features_bp.post("/bulk-import/questions/<test_id>")
@require_role("admin","central_admin","sme")
def bulk_import(test_id):
    d  = request.get_json(silent=True) or {}
    qs = d.get("questions", [])
    if not qs: return jsonify({"error":"questions array required"}),400
    added = 0
    for q in qs:
        try:
            tm.add_question(
                test_id,
                q["question_text"], q.get("q_type","single"),
                q["options"], q["correct_indices"],
                float(q.get("positive_marks",3)),
                float(q.get("negative_marks",1)),
            )
            added += 1
        except Exception:
            continue
    return jsonify({"added":added, "total":len(qs)}), 200

# ── ANALYTICS ─────────────────────────────────────────────────────
@features_bp.get("/analytics/student/<uid>")
@require_auth
def student_analytics(uid):
    if g.user_id != uid and g.role not in ("admin","central_admin"):
        return jsonify({"error":"Access denied"}),403
    attempts  = tm.get_user_attempts(uid)
    submitted = [a for a in attempts if a.get("status")=="submitted"]
    scores    = [float(a.get("score",0))  for a in submitted]
    pcts      = [float(a.get("percentage",0)) for a in submitted]
    progress  = query_pk(U, uid, sk_prefix="PROGRESS#")
    streak    = get_item(U, uid, "STREAK") or {}
    return jsonify({
        "tests_taken":     len(submitted),
        "avg_score":       round(sum(scores)/len(scores),1) if scores else 0,
        "best_score":      round(max(scores),1) if scores else 0,
        "avg_percentage":  round(sum(pcts)/len(pcts),1) if pcts else 0,
        "topics_completed":len(progress),
        "streak":          int(streak.get("count",0)),
        "longest_streak":  int(streak.get("longest",0)),
        "recent_attempts": sorted(submitted, key=lambda x:x.get("submitted_at",""), reverse=True)[:5],
    }), 200

@features_bp.get("/analytics/platform")
@require_role("admin","central_admin")
def platform_analytics():
    students  = get_all_users(role="student")
    smes      = get_all_users(role="sme")
    now       = datetime.now(timezone.utc)
    active    = sum(1 for s in students
                    if s.get("subscription_end") and
                    datetime.fromisoformat(s["subscription_end"]) > now)
    return jsonify({
        "total_students":  len(students),
        "total_smes":      len(smes),
        "active_subs":     active,
        "plans": {
            "trial":  sum(1 for s in students if s.get("subscription_plan")=="trial"),
            "6month": sum(1 for s in students if s.get("subscription_plan")=="6month"),
            "1year":  sum(1 for s in students if s.get("subscription_plan")=="1year"),
            "none":   sum(1 for s in students if not s.get("subscription_plan") or s.get("subscription_plan")=="none"),
        }
    }), 200

# ── VIDEO PROGRESS ────────────────────────────────────────────────
@features_bp.post("/video-progress")
@require_auth
def save_video_progress():
    d = request.get_json(silent=True) or {}
    tid = d.get("topic_id")
    if not tid: return jsonify({"error":"topic_id required"}),400
    put_item(U, {
        "PK": g.user_id, "SK": f"VIDPROG#{tid}",
        "topic_id": tid,
        "progress_pct": Decimal(str(d.get("progress_pct",0))),
        "current_time": Decimal(str(d.get("current_time",0))),
        "updated_at": _now(),
    })
    return jsonify({"message":"Saved"}), 200

@features_bp.get("/video-progress/<topic_id>")
@require_auth
def get_video_progress(topic_id):
    item = get_item(U, g.user_id, f"VIDPROG#{topic_id}")
    if item:
        item["progress_pct"] = float(item.get("progress_pct",0))
        item["current_time"] = float(item.get("current_time",0))
    return jsonify(item or {"progress_pct":0,"current_time":0}), 200

# ── LIVE CLASSES ──────────────────────────────────────────────────
@features_bp.post("/live-classes")
@require_role("admin","central_admin","sme")
def create_live_class():
    d = request.get_json(silent=True) or {}
    if not d.get("title") or not d.get("scheduled_at"):
        return jsonify({"error":"title and scheduled_at required"}),400
    cid = _uid()
    put_item(C, {
        "PK":"LIVE", "SK":f"CLASS#{cid}",
        "class_id":cid, "title":d["title"],
        "description":d.get("description",""),
        "meet_link":d.get("meet_link",""),
        "scheduled_at":d["scheduled_at"],
        "duration_minutes":int(d.get("duration_minutes",60)),
        "subject_id":d.get("subject_id",""),
        "created_by":g.user_id, "created_at":_now(),
    })
    return jsonify({"class_id":cid}), 201

@features_bp.get("/live-classes")
@require_auth
def list_live_classes():
    items = query_pk(C, "LIVE", sk_prefix="CLASS#")
    items.sort(key=lambda x: x.get("scheduled_at",""))
    return jsonify(items), 200

@features_bp.patch("/live-classes/<class_id>")
@require_role("admin","central_admin","sme")
def update_live_class(class_id):
    d = request.get_json(silent=True) or {}
    allowed = ("title","description","meet_link","scheduled_at","duration_minutes")
    update_item(C, "LIVE", f"CLASS#{class_id}",
                {k:v for k,v in d.items() if k in allowed})
    return jsonify({"message":"Updated"}), 200

@features_bp.delete("/live-classes/<class_id>")
@require_role("admin","central_admin","sme")
def delete_live_class(class_id):
    delete_item(C, "LIVE", f"CLASS#{class_id}")
    return jsonify({"message":"Deleted"}), 200

# ═══════════════════════════════════════════════════════════════════
# EMAIL REMINDERS
# ═══════════════════════════════════════════════════════════════════

@features_bp.post("/email/weekly-progress")
@require_role("admin", "central_admin")
def send_weekly_emails():
    """Send weekly progress emails to all active students."""
    from app.utils.aws import send_weekly_progress
    from app.models.user import get_all_users
    students = get_all_users(role="student")
    sent = 0
    exam_info = get_item("DYNAMO_TABLE_CONTENT", "CONFIG", "EXAM_DATE")
    days_left  = exam_info.get("days_left") if exam_info else None

    for s in students:
        try:
            attempts  = tm.get_user_attempts(s["user_id"])
            submitted = [a for a in attempts if a.get("status") == "submitted"]
            streak    = get_item("DYNAMO_TABLE_USERS", s["user_id"], "STREAK")
            avg       = round(sum(float(a.get("percentage",0)) for a in submitted) /
                              len(submitted), 1) if submitted else 0
            send_weekly_progress(
                to=s["email"], name=s.get("name","Student"),
                tests_taken=len(submitted), avg_score=avg,
                streak=int(streak.get("current_streak",0)) if streak else 0,
                days_left=days_left
            )
            sent += 1
        except Exception as e:
            current_app.logger.warning(f"Email failed for {s.get('email')}: {e}")

    return jsonify({"message": f"Sent {sent} emails", "sent": sent}), 200

@features_bp.post("/email/expiry-reminders")
@require_role("admin", "central_admin")
def send_expiry_emails():
    """Send expiry reminder to students whose subscription expires in 7 days."""
    from app.utils.aws import send_expiry_reminder
    from app.models.user import get_all_users
    students = get_all_users(role="student")
    sent = 0
    now  = datetime.now(timezone.utc)

    for s in students:
        end = s.get("subscription_end")
        if not end: continue
        try:
            end_dt    = datetime.fromisoformat(end)
            days_left = (end_dt - now).days
            if 0 < days_left <= 7:
                send_expiry_reminder(
                    to=s["email"], name=s.get("name","Student"),
                    days_left=days_left,
                    plan=s.get("subscription_plan","subscription")
                )
                sent += 1
        except Exception as e:
            current_app.logger.warning(f"Expiry email failed for {s.get('email')}: {e}")

    return jsonify({"message": f"Sent {sent} expiry reminders", "sent": sent}), 200

@features_bp.post("/email/test-reminder")
@require_role("admin", "central_admin")
def send_test_email():
    """Send a test email to yourself to verify SES is working."""
    from app.utils.aws import send_email
    d    = request.get_json(silent=True) or {}
    to   = d.get("to") or current_app.config.get("SES_SENDER","")
    if not to:
        return jsonify({"error": "to email required"}), 400
    ok = send_email(to, "GateForge — Test Email ✅",
                    "<h2 style='color:#00e5a0;'>GateForge email is working!</h2><p>Developed by Zeta Solutions</p>")
    return jsonify({"message": "Test email sent" if ok else "Failed — check SES config", "ok": ok}), 200

# ═══════════════════════════════════════════════════════════════════
# REVENUE DASHBOARD DATA
# ═══════════════════════════════════════════════════════════════════

@features_bp.get("/revenue/summary")
@require_role("admin", "central_admin")
def revenue_summary():
    """Summary of active subscriptions and estimated revenue."""
    from app.models.user import get_all_users
    PRICES = {"trial": 0, "6month": 1000, "1year": 2000}
    students = get_all_users(role="student")
    now      = datetime.now(timezone.utc)

    total_revenue    = 0
    active_count     = 0
    plan_breakdown   = {"trial": 0, "6month": 0, "1year": 0, "none": 0}
    monthly_revenue  = {}

    for s in students:
        plan = s.get("subscription_plan", "none")
        end  = s.get("subscription_end")
        plan_breakdown[plan] = plan_breakdown.get(plan, 0) + 1

        if end:
            try:
                end_dt = datetime.fromisoformat(end)
                if end_dt > now:
                    active_count  += 1
                    total_revenue += PRICES.get(plan, 0)
                # Monthly grouping by activation month
                month_key = end_dt.strftime("%Y-%m")
                if plan in ("6month", "1year"):
                    monthly_revenue[month_key] = monthly_revenue.get(month_key, 0) + PRICES.get(plan, 0)
            except:
                pass

    months_sorted = sorted(monthly_revenue.items())[-12:]  # last 12 months
    return jsonify({
        "total_students":       len(students),
        "active_subscriptions": active_count,
        "estimated_revenue":    total_revenue,
        "plan_breakdown":       plan_breakdown,
        "monthly_revenue":      [{"month": m, "revenue": v} for m, v in months_sorted],
    }), 200