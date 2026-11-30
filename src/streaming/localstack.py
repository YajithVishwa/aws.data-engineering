"""boto3 clients pointed at LocalStack (Kinesis and Firehose are blocked on the Free plan)."""
import boto3

ENDPOINT = "http://localhost:4566"
REGION = "ap-southeast-2"


def client(service):
    return boto3.client(
        service,
        endpoint_url=ENDPOINT,
        region_name=REGION,
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )
