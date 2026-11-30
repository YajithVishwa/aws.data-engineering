"""Delete every object version and delete marker, so CloudFormation can delete a versioned bucket.

Usage:  .venv\\Scripts\\python.exe scripts\\utils\\empty_bucket.py <bucket> [...] [--prefix p/]
"""
import argparse
import sys

import boto3


def empty_bucket(bucket, prefix=""):
    s3 = boto3.client("s3")
    paginator = s3.get_paginator("list_object_versions")
    deleted = 0
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        objects = [
            {"Key": item["Key"], "VersionId": item["VersionId"]}
            for item in page.get("Versions", []) + page.get("DeleteMarkers", [])
        ]
        for start in range(0, len(objects), 1000):
            chunk = objects[start:start + 1000]
            response = s3.delete_objects(Bucket=bucket, Delete={"Objects": chunk, "Quiet": True})
            errors = response.get("Errors", [])
            if errors:
                raise RuntimeError(f"{len(errors)} objects failed to delete, first: {errors[0]}")
            deleted += len(chunk)
    return deleted


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("buckets", nargs="+")
    parser.add_argument("--prefix", default="")
    args = parser.parse_args()
    s3 = boto3.client("s3")
    for bucket in args.buckets:
        try:
            s3.head_bucket(Bucket=bucket)
        except s3.exceptions.ClientError:
            print(f"{bucket}: not found, skipped")
            continue
        print(f"{bucket}: deleted {empty_bucket(bucket, args.prefix)} object versions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
