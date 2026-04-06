"""
seed.py — Create DynamoDB tables and seed default accounts.
Run this once before starting Flask.

Usage:
    python seed.py

Put your AWS keys directly in this file or set them as environment variables.
"""

import boto3
import bcrypt
import uuid
from datetime import datetime, timezone

# ── CONFIG — put your real keys here ─────────────────────────────
AWS_REGION            = "ap-south-1"
AWS_ACCESS_KEY_ID     = "AKIAZWG7MA66OMIEKH5J"       # ← paste your key
AWS_SECRET_ACCESS_KEY = "5hYVDsoiJ10oCIykubdD4SgLad5rO9j7kLokxGi2"        # ← paste your secret
DYNAMO_ENDPOINT       = None                      # None = real AWS
                                                  # "http://localhost:8000" = local
# ─────────────────────────────────────────────────────────────────

def get_client():
    kwargs = {
        "region_name":            AWS_REGION,
        "aws_access_key_id":      AWS_ACCESS_KEY_ID,
        "aws_secret_access_key":  AWS_SECRET_ACCESS_KEY,
    }
    if DYNAMO_ENDPOINT:
        kwargs["endpoint_url"] = DYNAMO_ENDPOINT
    return boto3.client("dynamodb", **kwargs)

def get_resource():
    kwargs = {
        "region_name":            AWS_REGION,
        "aws_access_key_id":      AWS_ACCESS_KEY_ID,
        "aws_secret_access_key":  AWS_SECRET_ACCESS_KEY,
    }
    if DYNAMO_ENDPOINT:
        kwargs["endpoint_url"] = DYNAMO_ENDPOINT
    return boto3.resource("dynamodb", **kwargs)

def create_tables(client):
    print("\n[1/2] Creating DynamoDB tables...")

    tables = [
        {
            "TableName": "gate_lms_users",
            "KeySchema": [
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            "AttributeDefinitions": [
                {"AttributeName": "PK",    "AttributeType": "S"},
                {"AttributeName": "SK",    "AttributeType": "S"},
                {"AttributeName": "email", "AttributeType": "S"},
            ],
            "GlobalSecondaryIndexes": [{
                "IndexName": "email-index",
                "KeySchema": [{"AttributeName": "email", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "ALL"},
            }],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": "gate_lms_content",
            "KeySchema": [
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            "AttributeDefinitions": [
                {"AttributeName": "PK",     "AttributeType": "S"},
                {"AttributeName": "SK",     "AttributeType": "S"},
                {"AttributeName": "sme_id", "AttributeType": "S"},
            ],
            "GlobalSecondaryIndexes": [{
                "IndexName": "sme_id-index",
                "KeySchema": [{"AttributeName": "sme_id", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "ALL"},
            }],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": "gate_lms_tests",
            "KeySchema": [
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            "AttributeDefinitions": [
                {"AttributeName": "PK",           "AttributeType": "S"},
                {"AttributeName": "SK",           "AttributeType": "S"},
                {"AttributeName": "user_id",      "AttributeType": "S"},
                {"AttributeName": "reference_id", "AttributeType": "S"},
            ],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "user_id-index",
                    "KeySchema": [
                        {"AttributeName": "user_id", "KeyType": "HASH"},
                        {"AttributeName": "SK",      "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "reference_id-index",
                    "KeySchema": [{"AttributeName": "reference_id", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": "gate_lms_payments",
            "KeySchema": [
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            "AttributeDefinitions": [
                {"AttributeName": "PK",      "AttributeType": "S"},
                {"AttributeName": "SK",      "AttributeType": "S"},
                {"AttributeName": "user_id", "AttributeType": "S"},
            ],
            "GlobalSecondaryIndexes": [{
                "IndexName": "user_id-index",
                "KeySchema": [{"AttributeName": "user_id", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "ALL"},
            }],
            "BillingMode": "PAY_PER_REQUEST",
        },
    ]

    existing = client.list_tables()["TableNames"]

    for t in tables:
        name = t["TableName"]
        if name in existing:
            print(f"  skip   {name} (already exists)")
        else:
            client.create_table(**t)
            print(f"  ok     {name} created")

    print("  Tables ready.")


def seed_users(resource):
    print("\n[2/2] Seeding default accounts...")

    table = resource.Table("gate_lms_users")
    now   = datetime.now(timezone.utc).isoformat()

    accounts = [
        {
            "name":     "Central Admin",
            "email":    "central@gate-lms.in",
            "password": "central1234",
            "role":     "central_admin",
        },
        {
            "name":     "Platform Admin",
            "email":    "admin@gate-lms.in",
            "password": "admin1234",
            "role":     "admin",
        },
        {
            "name":     "Demo SME",
            "email":    "sme@gate-lms.in",
            "password": "sme12345",
            "role":     "sme",
        },
        {
            "name":     "Demo Student",
            "email":    "student@gate-lms.in",
            "password": "student1234",
            "role":     "student",
        },
    ]

    for acc in accounts:
        # Check if email already exists
        resp = table.query(
            IndexName="email-index",
            KeyConditionExpression=boto3.dynamodb.conditions.Key("email").eq(acc["email"])
        )
        if resp["Items"]:
            print(f"  skip   {acc['email']} (already exists)")
            continue

        uid    = str(uuid.uuid4())
        hashed = bcrypt.hashpw(acc["password"].encode(), bcrypt.gensalt()).decode()

        table.put_item(Item={
            "PK":                uid,
            "SK":                "PROFILE",
            "email":             acc["email"],
            "name":              acc["name"],
            "role":              acc["role"],
            "hashed_password":   hashed,
            "subscription_plan": "none",
            "subscription_end":  None,
            "subject_id":        None,
            "is_active":         True,
            "created_at":        now,
            "updated_at":        now,
        })
        print(f"  ok     {acc['email']}  (role: {acc['role']})")


def main():
    print("=" * 50)
    print("  GATE LMS — Database Setup")
    print("=" * 50)

    client   = get_client()
    resource = get_resource()

    create_tables(client)
    seed_users(resource)

    print("""
================================================
  Done! Default login credentials:

  central@gate-lms.in  /  central1234  (Central Admin)
  admin@gate-lms.in    /  admin1234    (Admin)
  sme@gate-lms.in      /  sme12345    (SME)
  student@gate-lms.in  /  student1234 (Student)

  Next: update your .env file with your AWS keys,
  then run:  python run.py
  Open:      http://localhost:5000
================================================
""")


if __name__ == "__main__":
    main()