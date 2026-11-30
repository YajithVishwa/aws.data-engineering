import base64
import hashlib
from botocore.exceptions import ClientError

def get_local_sha256_b64(file_path: str) -> str:
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return base64.b64encode(sha256.digest()).decode("utf-8")

def is_same_checksum(s3_client, bucket: str, key: str, local_checksum: str) -> bool:
    try:
        response = s3_client.head_object(
            Bucket=bucket,
            Key=key,
        )
        remote_checksum = response.get("Metadata", {}).get("sha256")
        return remote_checksum == local_checksum
    except ClientError as e:
        if e.response["Error"]["Code"] == "404":
            return False
        raise