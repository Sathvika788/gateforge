import os
from dotenv import load_dotenv
load_dotenv()

class Config:
    SECRET_KEY            = os.getenv("SECRET_KEY", "dev-secret")
    DEBUG                 = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    JWT_ACCESS_EXPIRES    = int(os.getenv("JWT_ACCESS_EXPIRES",  "900"))
    JWT_REFRESH_EXPIRES   = int(os.getenv("JWT_REFRESH_EXPIRES", "604800"))
    JWT_ALGORITHM         = "HS256"
    AWS_REGION            = os.getenv("AWS_REGION", "ap-south-1")
    AWS_ACCESS_KEY_ID     = os.getenv("AWS_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
    DYNAMO_ENDPOINT = os.getenv("DYNAMO_ENDPOINT") or None
    DYNAMO_TABLE_USERS    = os.getenv("DYNAMO_TABLE_USERS",    "gate_lms_users")
    DYNAMO_TABLE_CONTENT  = os.getenv("DYNAMO_TABLE_CONTENT",  "gate_lms_content")
    DYNAMO_TABLE_TESTS    = os.getenv("DYNAMO_TABLE_TESTS",    "gate_lms_tests")
    DYNAMO_TABLE_PAYMENTS = os.getenv("DYNAMO_TABLE_PAYMENTS", "gate_lms_payments")
    S3_BUCKET             = os.getenv("S3_BUCKET", "gate-lms-media")
    CLOUDFRONT_DOMAIN     = os.getenv("CLOUDFRONT_DOMAIN", "")
    SES_SENDER            = os.getenv("SES_SENDER", "noreply@gate-lms.in")
    RAZORPAY_KEY_ID       = os.getenv("RAZORPAY_KEY_ID", "")
    RAZORPAY_KEY_SECRET   = os.getenv("RAZORPAY_KEY_SECRET", "")
    PLANS = {
        "trial":  {"label": "Trial",    "price": 0,      "days": 7},
        "6month": {"label": "6 Month",  "price": 100000, "days": 183},
        "1year":  {"label": "1 Year",   "price": 200000, "days": 365},
    }

class DevelopmentConfig(Config):
    DEBUG = True
    DYNAMO_ENDPOINT = os.getenv("DYNAMO_ENDPOINT", "http://localhost:8000")

class ProductionConfig(Config):
    DEBUG = False
    DYNAMO_ENDPOINT = None

def get_config():
    env = os.getenv("FLASK_ENV", "development")
    return ProductionConfig if env == "production" else DevelopmentConfig
