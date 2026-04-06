import boto3
from flask import current_app
from boto3.dynamodb.conditions import Key, Attr

_tables = {}

def init_dynamo(app):
    endpoint = app.config.get("DYNAMO_ENDPOINT")
    region   = app.config.get("AWS_REGION", "ap-south-1")
    kwargs   = {"region_name": region}
    if endpoint:
        kwargs["endpoint_url"]        = endpoint
        kwargs["aws_access_key_id"]   = "local"
        kwargs["aws_secret_access_key"] = "local"
    elif app.config.get("AWS_ACCESS_KEY_ID"):
        kwargs["aws_access_key_id"]     = app.config["AWS_ACCESS_KEY_ID"]
        kwargs["aws_secret_access_key"] = app.config["AWS_SECRET_ACCESS_KEY"]

    res = boto3.resource("dynamodb", **kwargs)
    for k in ("DYNAMO_TABLE_USERS","DYNAMO_TABLE_CONTENT",
              "DYNAMO_TABLE_TESTS","DYNAMO_TABLE_PAYMENTS"):
        _tables[k] = res.Table(app.config[k])
    app.extensions["dynamo"] = _tables

def _tbl(key):
    return _tables[key]

def put_item(tbl_key, item):
    _tbl(tbl_key).put_item(Item=item); return item

def get_item(tbl_key, pk, sk):
    r = _tbl(tbl_key).get_item(Key={"PK": pk, "SK": sk})
    return r.get("Item")

def delete_item(tbl_key, pk, sk):
    _tbl(tbl_key).delete_item(Key={"PK": pk, "SK": sk})

def query_pk(tbl_key, pk, sk_prefix=None, index=None):
    t      = _tbl(tbl_key)
    expr   = Key("PK").eq(pk)
    if sk_prefix:
        expr = expr & Key("SK").begins_with(sk_prefix)
    kwargs = {"KeyConditionExpression": expr}
    if index:
        kwargs["IndexName"] = index
    return t.query(**kwargs).get("Items", [])

def query_gsi(tbl_key, index, key_name, key_val, sk_name=None, sk_prefix=None):
    t    = _tbl(tbl_key)
    expr = Key(key_name).eq(key_val)
    if sk_name and sk_prefix:
        expr = expr & Key(sk_name).begins_with(sk_prefix)
    return t.query(IndexName=index,
                   KeyConditionExpression=expr).get("Items", [])

def update_item(tbl_key, pk, sk, updates):
    t      = _tbl(tbl_key)
    parts, vals, names = [], {}, {}
    for i, (k, v) in enumerate(updates.items()):
        nk = f"#f{i}"; vk = f":v{i}"
        parts.append(f"{nk}={vk}")
        vals[vk] = v; names[nk] = k
    t.update_item(Key={"PK": pk, "SK": sk},
                  UpdateExpression="SET " + ",".join(parts),
                  ExpressionAttributeValues=vals,
                  ExpressionAttributeNames=names)

def scan_filter(tbl_key, filter_expr):
    return _tbl(tbl_key).scan(FilterExpression=filter_expr).get("Items", [])

def create_tables_local():
    """Run once to bootstrap DynamoDB Local for development."""
    import os, boto3
    ep  = os.getenv("DYNAMO_ENDPOINT", "http://localhost:8000")
    cli = boto3.client("dynamodb", region_name="ap-south-1",
                       endpoint_url=ep,
                       aws_access_key_id="local",
                       aws_secret_access_key="local")
    existing = cli.list_tables()["TableNames"]

    defs = [
        {
            "TableName": "gate_lms_users",
            "KeySchema": [{"AttributeName":"PK","KeyType":"HASH"},
                           {"AttributeName":"SK","KeyType":"RANGE"}],
            "AttributeDefinitions": [
                {"AttributeName":"PK","AttributeType":"S"},
                {"AttributeName":"SK","AttributeType":"S"},
                {"AttributeName":"email","AttributeType":"S"},
            ],
            "GlobalSecondaryIndexes": [{
                "IndexName": "email-index",
                "KeySchema": [{"AttributeName":"email","KeyType":"HASH"}],
                "Projection": {"ProjectionType":"ALL"},
                "BillingMode": "PAY_PER_REQUEST",
            }],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": "gate_lms_content",
            "KeySchema": [{"AttributeName":"PK","KeyType":"HASH"},
                           {"AttributeName":"SK","KeyType":"RANGE"}],
            "AttributeDefinitions": [
                {"AttributeName":"PK","AttributeType":"S"},
                {"AttributeName":"SK","AttributeType":"S"},
                {"AttributeName":"sme_id","AttributeType":"S"},
            ],
            "GlobalSecondaryIndexes": [{
                "IndexName": "sme_id-index",
                "KeySchema": [{"AttributeName":"sme_id","KeyType":"HASH"}],
                "Projection": {"ProjectionType":"ALL"},
                "BillingMode": "PAY_PER_REQUEST",
            }],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": "gate_lms_tests",
            "KeySchema": [{"AttributeName":"PK","KeyType":"HASH"},
                           {"AttributeName":"SK","KeyType":"RANGE"}],
            "AttributeDefinitions": [
                {"AttributeName":"PK","AttributeType":"S"},
                {"AttributeName":"SK","AttributeType":"S"},
                {"AttributeName":"user_id","AttributeType":"S"},
                {"AttributeName":"reference_id","AttributeType":"S"},
            ],
            "GlobalSecondaryIndexes": [
                {
                    "IndexName": "user_id-index",
                    "KeySchema": [{"AttributeName":"user_id","KeyType":"HASH"},
                                   {"AttributeName":"SK","KeyType":"RANGE"}],
                    "Projection": {"ProjectionType":"ALL"},
                    "BillingMode": "PAY_PER_REQUEST",
                },
                {
                    "IndexName": "reference_id-index",
                    "KeySchema": [{"AttributeName":"reference_id","KeyType":"HASH"}],
                    "Projection": {"ProjectionType":"ALL"},
                    "BillingMode": "PAY_PER_REQUEST",
                },
            ],
            "BillingMode": "PAY_PER_REQUEST",
        },
        {
            "TableName": "gate_lms_payments",
            "KeySchema": [{"AttributeName":"PK","KeyType":"HASH"},
                           {"AttributeName":"SK","KeyType":"RANGE"}],
            "AttributeDefinitions": [
                {"AttributeName":"PK","AttributeType":"S"},
                {"AttributeName":"SK","AttributeType":"S"},
                {"AttributeName":"user_id","AttributeType":"S"},
            ],
            "GlobalSecondaryIndexes": [{
                "IndexName": "user_id-index",
                "KeySchema": [{"AttributeName":"user_id","KeyType":"HASH"}],
                "Projection": {"ProjectionType":"ALL"},
                "BillingMode": "PAY_PER_REQUEST",
            }],
            "BillingMode": "PAY_PER_REQUEST",
        },
    ]
    for d in defs:
        if d["TableName"] in existing:
            print(f"  skip  {d['TableName']}")
            continue
        cli.create_table(**d)
        print(f"  ok    {d['TableName']}")
