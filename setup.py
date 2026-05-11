import boto3
import json
import zipfile
import io
import os
import time
from botocore.exceptions import ClientError

REGION = "us-east-1"
TABLE_NAME = "earthflix-content"
BUCKET_NAME = "earthflix-videos-bucket"
ROLE_NAME = "earthflix-lambda-role"
API_NAME = "earthflix-api"
STAGE = "prod"

dynamodb = boto3.client("dynamodb", region_name=REGION)
dynamodb_res = boto3.resource("dynamodb", region_name=REGION)
s3 = boto3.client("s3", region_name=REGION)
iam = boto3.client("iam")
lmb = boto3.client("lambda", region_name=REGION)
apigw = boto3.client("apigateway", region_name=REGION)
sts = boto3.client("sts")


def create_table():
    print("Creating DynamoDB table ...")
    try:
        dynamodb.create_table(
            TableName=TABLE_NAME,
            KeySchema=[{"AttributeName": "content_id", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "content_id", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        dynamodb.get_waiter("table_exists").wait(TableName=TABLE_NAME)
        print(f"  Created '{TABLE_NAME}'.")
    except ClientError as e:
        if e.response["Error"]["Code"] == "ResourceInUseException":
            print(f"  '{TABLE_NAME}' already exists, skipping.")
        else:
            raise


def create_bucket():
    print("Creating S3 bucket ...")
    try:
        s3.create_bucket(Bucket=BUCKET_NAME)
        s3.put_public_access_block(
            Bucket=BUCKET_NAME,
            PublicAccessBlockConfiguration={
                "BlockPublicAcls": True,
                "IgnorePublicAcls": True,
                "BlockPublicPolicy": True,
                "RestrictPublicBuckets": True,
            },
        )
        print(f"  Created '{BUCKET_NAME}'.")
    except ClientError as e:
        if e.response["Error"]["Code"] in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
            print(f"  '{BUCKET_NAME}' already exists, skipping.")
        else:
            raise


def seed_data():
    print("Seeding content catalogue ...")
    table = dynamodb_res.Table(TABLE_NAME)
    movies = [
        {
            "content_id": "c001",
            "title": "Interstellar Dreams",
            "genre": "Sci-Fi",
            "year": "2023",
            "rating": "8.7",
            "description": "A crew of astronauts ventures beyond the solar system searching for a new home for humanity.",
            "s3_key": "videos/c001.mp4",
        },
        {
            "content_id": "c002",
            "title": "The Last Kingdom",
            "genre": "Drama",
            "year": "2022",
            "rating": "8.2",
            "description": "A nobleman navigates betrayal and war to reclaim his ancestral lands in medieval England.",
            "s3_key": "videos/c002.mp4",
        },
        {
            "content_id": "c003",
            "title": "Nomad",
            "genre": "Adventure",
            "year": "2023",
            "rating": "7.9",
            "description": "One man's solo journey across four continents with nothing but a backpack and a camera.",
            "s3_key": "videos/c003.mp4",
        },
        {
            "content_id": "c004",
            "title": "Crimson Tides",
            "genre": "Thriller",
            "year": "2021",
            "rating": "8.4",
            "description": "A detective unravels a conspiracy that reaches all the way to the highest levels of government.",
            "s3_key": "videos/c004.mp4",
        },
        {
            "content_id": "c005",
            "title": "Seoul Stories",
            "genre": "Romance",
            "year": "2024",
            "rating": "7.6",
            "description": "Two strangers meet by chance in Seoul and realise their lives have been intertwined for years.",
            "s3_key": "videos/c005.mp4",
        },
    ]
    for m in movies:
        table.put_item(Item=m)
    print(f"  Seeded {len(movies)} titles.")


def create_iam_role():
    print("Creating IAM role for Lambda ...")
    trust = json.dumps({
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "lambda.amazonaws.com"},
            "Action": "sts:AssumeRole",
        }],
    })
    try:
        res = iam.create_role(RoleName=ROLE_NAME, AssumeRolePolicyDocument=trust)
        arn = res["Role"]["Arn"]
        print(f"  Role created: {arn}")
    except ClientError as e:
        if e.response["Error"]["Code"] == "EntityAlreadyExists":
            arn = iam.get_role(RoleName=ROLE_NAME)["Role"]["Arn"]
            print(f"  Role already exists: {arn}")
        else:
            raise

    for policy in [
        "arn:aws:iam::aws:policy/AmazonDynamoDBFullAccess",
        "arn:aws:iam::aws:policy/AmazonS3FullAccess",
        "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
    ]:
        try:
            iam.attach_role_policy(RoleName=ROLE_NAME, PolicyArn=policy)
        except ClientError:
            pass

    print("  Waiting 12s for IAM role to propagate ...")
    time.sleep(12)
    return arn


def package_lambda(filepath):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(filepath, os.path.basename(filepath))
    return buf.getvalue()


def deploy_lambda(name, filepath, role_arn):
    handler = os.path.basename(filepath).replace(".py", "") + ".lambda_handler"
    code = package_lambda(filepath)
    try:
        lmb.create_function(
            FunctionName=name,
            Runtime="python3.9",
            Role=role_arn,
            Handler=handler,
            Code={"ZipFile": code},
            Timeout=15,
            MemorySize=128,
        )
        print(f"    {name}: created")
    except ClientError as e:
        if e.response["Error"]["Code"] == "ResourceConflictException":
            lmb.update_function_code(FunctionName=name, ZipFile=code)
            print(f"    {name}: updated")
        else:
            raise
    return lmb.get_function(FunctionName=name)["Configuration"]["FunctionArn"]


def deploy_lambdas(role_arn):
    print("\nDeploying Lambda functions ...")
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lambdas")
    fns = [
        ("earthflix-get-content", "get_content.py"),
        ("earthflix-get-content-by-id", "get_content_by_id.py"),
        ("earthflix-post-content", "post_content.py"),
        ("earthflix-get-stream", "get_stream.py"),
    ]
    arns = {}
    for name, filename in fns:
        arns[name] = deploy_lambda(name, os.path.join(base, filename), role_arn)
    return arns


def setup_api_gateway(fn_arns, account_id):
    print("\nSetting up API Gateway ...")

    existing = [a for a in apigw.get_rest_apis()["items"] if a["name"] == API_NAME]
    if existing:
        api_id = existing[0]["id"]
        print(f"  Reusing existing API: {api_id}")
    else:
        api_id = apigw.create_rest_api(
            name=API_NAME,
            endpointConfiguration={"types": ["REGIONAL"]},
        )["id"]
        print(f"  Created API: {api_id}")

    res_map = {r.get("path", ""): r for r in apigw.get_resources(restApiId=api_id)["items"]}
    root_id = res_map["/"]["id"]

    def ensure_resource(parent_id, path_part, full_path):
        if full_path in res_map:
            return res_map[full_path]["id"]
        r = apigw.create_resource(restApiId=api_id, parentId=parent_id, pathPart=path_part)
        res_map[full_path] = r
        return r["id"]

    def wire(resource_id, method, fn_name):
        fn_arn = fn_arns[fn_name]
        uri = f"arn:aws:apigateway:{REGION}:lambda:path/2015-03-31/functions/{fn_arn}/invocations"
        try:
            apigw.put_method(
                restApiId=api_id, resourceId=resource_id,
                httpMethod=method, authorizationType="NONE",
            )
        except ClientError as e:
            if "ConflictException" not in str(e):
                raise
        try:
            apigw.put_integration(
                restApiId=api_id, resourceId=resource_id, httpMethod=method,
                type="AWS_PROXY", integrationHttpMethod="POST", uri=uri,
            )
        except ClientError as e:
            if "ConflictException" not in str(e):
                raise
        try:
            lmb.add_permission(
                FunctionName=fn_name,
                StatementId=f"apigw-{api_id}-{method}-{resource_id}",
                Action="lambda:InvokeFunction",
                Principal="apigateway.amazonaws.com",
                SourceArn=f"arn:aws:execute-api:{REGION}:{account_id}:{api_id}/*/*",
            )
        except ClientError as e:
            if "ResourceConflictException" not in str(e):
                raise

    content_rid = ensure_resource(root_id, "content", "/content")
    wire(content_rid, "GET", "earthflix-get-content")
    wire(content_rid, "POST", "earthflix-post-content")

    content_item_rid = ensure_resource(content_rid, "{id}", "/content/{id}")
    wire(content_item_rid, "GET", "earthflix-get-content-by-id")

    stream_rid = ensure_resource(root_id, "stream", "/stream")
    stream_item_rid = ensure_resource(stream_rid, "{id}", "/stream/{id}")
    wire(stream_item_rid, "GET", "earthflix-get-stream")

    apigw.create_deployment(restApiId=api_id, stageName=STAGE)

    url = f"https://{api_id}.execute-api.{REGION}.amazonaws.com/{STAGE}"
    print(f"  Deployed to: {url}")
    return url


if __name__ == "__main__":
    print("=== EarthFlix Setup & Deploy ===\n")

    create_table()
    create_bucket()
    seed_data()

    role_arn = create_iam_role()
    fn_arns = deploy_lambdas(role_arn)

    account_id = sts.get_caller_identity()["Account"]
    api_url = setup_api_gateway(fn_arns, account_id)

    print("\n=== All done! ===")
    print(f"\nBase URL: {api_url}")
    print(f"  GET  {api_url}/content")
    print(f"  GET  {api_url}/content/{{id}}")
    print(f"  POST {api_url}/content")
    print(f"  GET  {api_url}/stream/{{id}}")
