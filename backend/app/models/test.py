import ulid
from decimal import Decimal
from datetime import datetime, timezone
from app.models.dynamo import put_item, get_item, query_pk, query_gsi, update_item, scan_filter
from boto3.dynamodb.conditions import Attr

TABLE = "DYNAMO_TABLE_TESTS"
def _now(): return datetime.now(timezone.utc).isoformat()
def _uid(): return str(ulid.new())

# ── Tests ─────────────────────────────────────────────────────────
def create_test(test_type, reference_id, title, duration_minutes, created_by):
    tid  = _uid()
    item = {"PK": tid, "SK": "META", "test_id": tid, "test_type": test_type,
            "reference_id": reference_id, "title": title,
            "duration_minutes": duration_minutes, "published": False,
            "created_by": created_by, "created_at": _now()}
    return put_item(TABLE, item)

def get_test(test_id):
    return get_item(TABLE, test_id, "META")

def get_tests_by_reference(reference_id):
    return query_gsi(TABLE, "reference_id-index", "reference_id", reference_id)

def update_test(test_id, updates):
    updates["updated_at"] = _now()
    update_item(TABLE, test_id, "META", updates)

def get_all_tests():
    return scan_filter(TABLE, Attr("SK").eq("META"))

# ── Questions ─────────────────────────────────────────────────────
def add_question(test_id, question_text, q_type, options,
                 correct_indices, positive_marks, negative_marks):
    qid  = _uid()
    item = {"PK": test_id, "SK": f"QUESTION#{qid}", "q_id": qid,
            "test_id": test_id, "question_text": question_text,
            "q_type": q_type, "options": options,
            "correct_indices": correct_indices,
            "positive_marks": Decimal(str(positive_marks)),
            "negative_marks": Decimal(str(negative_marks)),
            "created_at": _now()}
    return put_item(TABLE, item)

def get_questions(test_id, include_answers=False):
    items = query_pk(TABLE, test_id, sk_prefix="QUESTION#")
    if not include_answers:
        for q in items: q.pop("correct_indices", None)
    return items

def get_question(test_id, q_id):
    return get_item(TABLE, test_id, f"QUESTION#{q_id}")

def update_question(test_id, q_id, updates):
    updates["updated_at"] = _now()
    update_item(TABLE, test_id, f"QUESTION#{q_id}", updates)

def delete_question(test_id, q_id):
    from app.models.dynamo import delete_item
    delete_item(TABLE, test_id, f"QUESTION#{q_id}")

# ── Attempts ──────────────────────────────────────────────────────
def start_attempt(test_id, user_id):
    aid  = _uid()
    item = {"PK": test_id, "SK": f"ATTEMPT#{user_id}#{aid}",
            "attempt_id": aid, "test_id": test_id, "user_id": user_id,
            "started_at": _now(), "submitted_at": None,
            "status": "in_progress", "score": None}
    return put_item(TABLE, item)

def get_attempt(test_id, user_id, attempt_id):
    item = get_item(TABLE, test_id, f"ATTEMPT#{user_id}#{attempt_id}")
    return _decimal_to_float(item)

def get_user_attempts(user_id):
    items = query_gsi(TABLE, "user_id-index", "user_id", user_id,
                      sk_name="SK", sk_prefix="ATTEMPT#")
    return [_decimal_to_float(i) for i in items]

def get_test_attempts(test_id):
    items = query_pk(TABLE, test_id, sk_prefix="ATTEMPT#")
    return [_decimal_to_float(i) for i in items]

def _decimal_to_float(item):
    """Convert all Decimal values in a dict to float for JSON serialization."""
    if not item:
        return item
    result = {}
    for k, v in item.items():
        if isinstance(v, Decimal):
            result[k] = float(v)
        else:
            result[k] = v
    return result

def submit_attempt(test_id, user_id, attempt_id, answers):
    questions = query_pk(TABLE, test_id, sk_prefix="QUESTION#")
    q_map     = {q["q_id"]: q for q in questions}
    total     = Decimal("0")
    max_m     = Decimal("0")
    correct = wrong = skipped = 0

    for ans in answers:
        q = q_map.get(ans.get("q_id"))
        if not q: continue
        sel  = set(int(i) for i in ans.get("selected_indices", []))
        cor  = set(int(i) for i in q["correct_indices"])
        pm   = Decimal(str(q["positive_marks"]))
        nm   = Decimal(str(q["negative_marks"]))
        max_m += pm
        if not sel:
            skipped += 1; earned = Decimal("0")
        elif sel == cor:
            correct += 1; earned = pm
        else:
            wrong   += 1; earned = -nm
        total += earned
        put_item(TABLE, {
            "PK":               test_id,
            "SK":               f"ANSWER#{attempt_id}#{q['q_id']}",
            "attempt_id":       attempt_id,
            "user_id":          user_id,
            "q_id":             q["q_id"],
            "selected_indices": [int(i) for i in sel],
            "is_correct":       sel == cor,
            "marks_awarded":    earned,          # Decimal — not float
        })

    pct = (total / max_m * 100) if max_m else Decimal("0")
    update_item(TABLE, test_id, f"ATTEMPT#{user_id}#{attempt_id}", {
        "submitted_at": _now(),
        "status":       "submitted",
        "score":        total,                   # Decimal
        "max_marks":    max_m,                   # Decimal
        "percentage":   round(pct, 2),
        "correct":      correct,
        "wrong":        wrong,
        "skipped":      skipped,
    })
    return {
        "attempt_id": attempt_id,
        "score":      float(total),
        "max_marks":  float(max_m),
        "percentage": float(round(pct, 2)),
        "correct":    correct,
        "wrong":      wrong,
        "skipped":    skipped,
    }

def get_attempt_answers(test_id, attempt_id):
    items = query_pk(TABLE, test_id, sk_prefix=f"ANSWER#{attempt_id}#")
    # Convert Decimal to float so Flask can JSON-serialize
    for item in items:
        if "marks_awarded" in item:
            item["marks_awarded"] = float(item["marks_awarded"])
    return items