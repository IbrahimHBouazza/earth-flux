import json
import boto3
from botocore.exceptions import ClientError

TABLE_NAME = "earthflix-content"
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME)


def lambda_handler(event, _context):
    try:
        content_id = (event.get("pathParameters") or {}).get("id")
        if not content_id:
            return error_response(400, "Missing path parameter: id")

        response = table.get_item(Key={"content_id": content_id})
        item = response.get("Item")

        if not item:
            return error_response(404, f"Content '{content_id}' not found")

        return {
            "statusCode": 200,
            "headers": cors_headers(),
            "body": json.dumps(item),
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
