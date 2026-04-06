"""
Bootstrap script — run once to create DynamoDB tables and a seed Central Admin.

Usage:
  python bootstrap.py

Requires DYNAMO_ENDPOINT set for local dev, or real AWS credentials for production.
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv()

from app.models.dynamo import create_tables_local

def bootstrap():
    print("\n── Creating DynamoDB tables ──────────────────────────")
    create_tables_local()

    print("\n── Creating seed Central Admin ───────────────────────")
    # We need the Flask app context for the model layer
    from app import create_app
    app = create_app()
    with app.app_context():
        from app.models.user import get_user_by_email, create_user, update_user

        email    = os.getenv("SEED_ADMIN_EMAIL",    "admin@gate-lms.in")
        password = os.getenv("SEED_ADMIN_PASSWORD", "Admin@1234!")
        name     = os.getenv("SEED_ADMIN_NAME",     "Central Admin")

        existing = get_user_by_email(email)
        if existing:
            print(f"  skip  central_admin already exists: {email}")
        else:
            user = create_user(name, email, password, role="central_admin")
            print(f"  ok    central_admin created: {email}")
            print(f"        password: {password}")
            print(f"        user_id:  {user['user_id']}")

    print("\n✓ Bootstrap complete. Run: python run.py\n")

if __name__ == "__main__":
    bootstrap()
