import json
import uuid
import boto3

TABLE_NAME = "earthflix-content"
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME)


def lambda_handler(event, _context):
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return error_response(400, "Invalid JSON in request body")

    missing = [f for f in ["title", "genre", "description"] if not body.get(f)]
    if missing:
        return error_response(400, f"Missing required fields: {', '.join(missing)}")

    content_id = body.get("content_id") or str(uuid.uuid4())[:8]
    item = {
        "content_id": content_id,
        "title": body["title"],
        "genre": body["genre"],
        "description": body["description"],
        "year": str(body.get("year", "")),
        "rating": str(body.get("rating", "")),
        "s3_key": f"videos/{content_id}.mp4",
    }

    table.put_item(Item=item)
    return {
        "statusCode": 201,
        "headers": cors_headers(),
        "body": json.dumps(item),
    }


def cors_headers():
    return {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": "*",
    }


def error_response(status_code, message):
    return {
        "statusCode": status_code,
        "headers": cors_headers(),
        "body": json.dumps({"error": message}),
    }
