import json
import boto3
from decimal import Decimal
from botocore.exceptions import ClientError

TABLE_NAME = "earthflix-content"
BUCKET_NAME = "earthflix-videos-bucket"
PRESIGN_EXPIRY = 3600

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME)
s3 = boto3.client("s3")


def lambda_handler(event, _context):
    try:
        content_id = (event.get("pathParameters") or {}).get("id")
        if not content_id:
            return error_response(400, "Missing path parameter: id")

        res = table.get_item(Key={"content_id": content_id})
        item = res.get("Item")
        if not item:
            return error_response(404, f"Content '{content_id}' not found")

        s3_key = item.get("s3_key", f"videos/{content_id}.mp4")
        stream_url = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": BUCKET_NAME, "Key": s3_key},
            ExpiresIn=PRESIGN_EXPIRY,
        )

        return {
            "statusCode": 200,
            "headers": cors_headers(),
            "body": json.dumps({
                "content_id": content_id,
                "title": item.get("title"),
                "stream_url": stream_url,
                "expires_in": PRESIGN_EXPIRY,
            }),
        }
    except ClientError as e:
        return error_response(500, e.response["Error"]["Message"])
    except Exception as e:
        return error_response(500, str(e))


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
