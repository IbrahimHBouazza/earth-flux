import json
import boto3
from boto3.dynamodb.conditions import Attr
from decimal import Decimal

TABLE_NAME = "earthflix-content"
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME)


class DecimalEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)


def lambda_handler(event, _context):
    try:
        query_params = event.get("queryStringParameters") or {}
        genre = query_params.get("genre")

        if genre:
            response = table.scan(FilterExpression=Attr("genre").eq(genre))
        else:
            response = table.scan()

        items = response.get("Items", [])
        return {
            "statusCode": 200,
            "headers": cors_headers(),
            "body": json.dumps({"count": len(items), "items": items}, cls=DecimalEncoder),
        }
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
