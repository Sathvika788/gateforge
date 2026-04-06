import boto3, ulid
from flask import current_app

def _s3():
    c = current_app.config
    k = {"region_name": c["AWS_REGION"]}
    if c.get("AWS_ACCESS_KEY_ID"):
        k["aws_access_key_id"]     = c["AWS_ACCESS_KEY_ID"]
        k["aws_secret_access_key"] = c["AWS_SECRET_ACCESS_KEY"]
    return boto3.client("s3", **k)

def _ses():
    c = current_app.config
    k = {"region_name": c["AWS_REGION"]}
    if c.get("AWS_ACCESS_KEY_ID"):
        k["aws_access_key_id"]     = c["AWS_ACCESS_KEY_ID"]
        k["aws_secret_access_key"] = c["AWS_SECRET_ACCESS_KEY"]
    return boto3.client("ses", **k)

def presigned_upload(filename, content_type, folder="media"):
    c      = current_app.config
    ext    = filename.rsplit(".", 1)[-1].lower()
    key    = f"{folder}/{ulid.new()}.{ext}"
    result = _s3().generate_presigned_post(
        Bucket=c["S3_BUCKET"], Key=key,
        Fields={"Content-Type": content_type},
        Conditions=[["content-length-range", 1, 500*1024*1024],
                    {"Content-Type": content_type}],
        ExpiresIn=3600)
    cdn = c.get("CLOUDFRONT_DOMAIN", "")
    return {"upload_url": result["url"], "fields": result["fields"],
            "s3_key": key, "cdn_url": f"{cdn}/{key}" if cdn else ""}

def cdn_url(s3_key):
    c   = current_app.config
    cdn = c.get("CLOUDFRONT_DOMAIN", "")
    return f"{cdn}/{s3_key}" if cdn else \
           f"https://{c['S3_BUCKET']}.s3.amazonaws.com/{s3_key}"

def send_email(to, subject, html):
    try:
        _ses().send_email(
            Source=current_app.config["SES_SENDER"],
            Destination={"ToAddresses": [to]},
            Message={"Subject": {"Data": subject},
                     "Body": {"Html": {"Data": html}}})
        return True
    except Exception as e:
        current_app.logger.warning(f"SES error: {e}")
        return False

def send_welcome(to, name, platform="GateForge"):
    html = f"""
    <div style="font-family:sans-serif;max-width:600px;margin:0 auto;background:#07090f;color:#e2e8f0;padding:40px;border-radius:12px;">
      <h1 style="color:#00e5a0;font-size:28px;margin-bottom:4px;">GateForge</h1>
      <p style="color:#4b5563;font-size:12px;margin-bottom:32px;">Engineering Excellence</p>
      <h2 style="font-size:20px;">Welcome, {name}! 🎉</h2>
      <p style="color:#9ca3af;line-height:1.7;">Your account is ready. Start your GATE preparation journey today.</p>
      <a href="https://gate-lms.in/dashboard" style="display:inline-block;margin-top:20px;padding:12px 24px;background:#00e5a0;color:#07090f;border-radius:8px;text-decoration:none;font-weight:700;">Go to Dashboard →</a>
      <hr style="border:none;border-top:1px solid #1f2937;margin:32px 0;">
      <p style="color:#6b7280;font-size:12px;">Developed by Zeta Solutions · GateForge</p>
    </div>"""
    send_email(to, f"Welcome to GateForge 🎓", html)

def send_subscription_activated(to, name, plan, end_date):
    html = f"""
    <div style="font-family:sans-serif;max-width:600px;margin:0 auto;background:#07090f;color:#e2e8f0;padding:40px;border-radius:12px;">
      <h1 style="color:#00e5a0;font-size:28px;">GateForge</h1>
      <h2>Subscription Activated! ✅</h2>
      <p style="color:#9ca3af;">Hi {name},</p>
      <p style="color:#9ca3af;line-height:1.7;">Your <strong style="color:#00e5a0;">{plan}</strong> plan is now active.</p>
      <div style="background:#0d1f1a;border:1px solid #1f4a36;border-radius:8px;padding:20px;margin:20px 0;">
        <div style="font-size:12px;color:#4b5563;">PLAN EXPIRES</div>
        <div style="font-size:24px;font-weight:700;color:#00e5a0;">{end_date}</div>
      </div>
      <a href="https://gate-lms.in/courses" style="display:inline-block;padding:12px 24px;background:#00e5a0;color:#07090f;border-radius:8px;text-decoration:none;font-weight:700;">Start Learning →</a>
      <hr style="border:none;border-top:1px solid #1f2937;margin:32px 0;">
      <p style="color:#6b7280;font-size:12px;">Developed by Zeta Solutions · GateForge</p>
    </div>"""
    send_email(to, "Subscription Activated — GateForge", html)

def send_weekly_progress(to, name, tests_taken, avg_score, streak, days_left):
    color = "#00e5a0" if avg_score >= 60 else "#f59e0b" if avg_score >= 40 else "#ef4444"
    html = f"""
    <div style="font-family:sans-serif;max-width:600px;margin:0 auto;background:#07090f;color:#e2e8f0;padding:40px;border-radius:12px;">
      <h1 style="color:#00e5a0;font-size:28px;">GateForge</h1>
      <h2>Your Weekly Progress 📊</h2>
      <p style="color:#9ca3af;">Hi {name}, here's how you did this week:</p>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:16px;margin:24px 0;">
        <div style="background:#0d1a12;border-radius:8px;padding:16px;text-align:center;">
          <div style="font-size:28px;font-weight:700;color:{color};">{avg_score}%</div>
          <div style="font-size:12px;color:#6b7280;">Avg Score</div>
        </div>
        <div style="background:#0d1a12;border-radius:8px;padding:16px;text-align:center;">
          <div style="font-size:28px;font-weight:700;color:#00e5a0;">{tests_taken}</div>
          <div style="font-size:12px;color:#6b7280;">Tests Taken</div>
        </div>
        <div style="background:#0d1a12;border-radius:8px;padding:16px;text-align:center;">
          <div style="font-size:28px;font-weight:700;color:#f59e0b;">🔥{streak}</div>
          <div style="font-size:12px;color:#6b7280;">Day Streak</div>
        </div>
      </div>
      {f'<p style="color:#f59e0b;background:rgba(245,158,11,0.1);padding:12px;border-radius:8px;"><strong>⏳ {days_left} days until GATE!</strong> Keep pushing!</p>' if days_left else ''}
      <a href="https://gate-lms.in/dashboard" style="display:inline-block;margin-top:16px;padding:12px 24px;background:#00e5a0;color:#07090f;border-radius:8px;text-decoration:none;font-weight:700;">Continue Learning →</a>
      <hr style="border:none;border-top:1px solid #1f2937;margin:32px 0;">
      <p style="color:#6b7280;font-size:12px;">Developed by Zeta Solutions · GateForge · <a href="https://gate-lms.in/profile" style="color:#374151;">Unsubscribe</a></p>
    </div>"""
    send_email(to, "Your Weekly GateForge Progress 📊", html)

def send_expiry_reminder(to, name, days_left, plan):
    html = f"""
    <div style="font-family:sans-serif;max-width:600px;margin:0 auto;background:#07090f;color:#e2e8f0;padding:40px;border-radius:12px;">
      <h1 style="color:#00e5a0;font-size:28px;">GateForge</h1>
      <h2>⚠️ Subscription Expiring Soon</h2>
      <p style="color:#9ca3af;">Hi {name},</p>
      <div style="background:rgba(239,68,68,0.1);border:1px solid rgba(239,68,68,0.3);border-radius:8px;padding:20px;margin:20px 0;">
        <p style="color:#ef4444;font-size:18px;font-weight:700;margin:0;">Your {plan} plan expires in {days_left} days!</p>
      </div>
      <p style="color:#9ca3af;line-height:1.7;">Don't lose access to your courses, tests and progress. Contact your admin to renew.</p>
      <a href="https://gate-lms.in/profile" style="display:inline-block;padding:12px 24px;background:#ef4444;color:#fff;border-radius:8px;text-decoration:none;font-weight:700;">Renew Now →</a>
      <hr style="border:none;border-top:1px solid #1f2937;margin:32px 0;">
      <p style="color:#6b7280;font-size:12px;">Developed by Zeta Solutions · GateForge</p>
    </div>"""
    send_email(to, f"⚠️ Your GateForge subscription expires in {days_left} days", html)