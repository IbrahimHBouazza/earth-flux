# EarthFlix API

A serverless REST API for a fictional global media streaming platform, built with AWS Lambda, DynamoDB, S3, and API Gateway.

## Project Structure

```
earthflix/
├── setup.py                  # Creates all AWS resources and deploys everything
├── lambdas/
│   ├── get_content.py        # GET /content
│   ├── get_content_by_id.py  # GET /content/{id}
│   ├── post_content.py       # POST /content
│   └── get_stream.py         # GET /stream/{id}
└── README.md
```

## Prerequisites

- Python 3.9+
- AWS CLI configured (`aws configure`)
- `boto3` installed (`pip install boto3`)

## How to Run

```bash
pip install boto3
python setup.py
```

The script will:
1. Create a DynamoDB table (`earthflix-content`) and seed it with 5 sample titles
2. Create an S3 bucket (`earthflix-videos-bucket`) for simulated video storage
3. Create an IAM execution role for the Lambda functions
4. Package and deploy all four Lambda functions
5. Create an API Gateway REST API and wire up all endpoints
6. Print the live base URL

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/content` | Returns all titles. Optional `?genre=` filter. |
| GET | `/content/{id}` | Returns a single title by ID |
| POST | `/content` | Adds a new title |
| GET | `/stream/{id}` | Returns a presigned S3 URL for streaming |

## Example Requests

```bash
BASE=https://<api-id>.execute-api.us-east-1.amazonaws.com/prod

# Get all content
curl $BASE/content

# Filter by genre
curl "$BASE/content?genre=Thriller"

# Get one title
curl $BASE/content/c001

# Add a new title
curl -X POST $BASE/content \
  -H "Content-Type: application/json" \
  -d '{"title": "Dark Matter", "genre": "Sci-Fi", "description": "A physicist discovers parallel universes."}'

# Get a stream link
curl $BASE/stream/c001
```

## Notes

- Presigned stream URLs expire after 1 hour
- The S3 bucket name must be globally unique — if `earthflix-videos-bucket` is already taken, update `BUCKET_NAME` in `setup.py`
- All resources are provisioned in `us-east-1`
- Running `setup.py` a second time is safe — it skips resources that already exist
