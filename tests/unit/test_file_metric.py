from unittest.mock import Mock

from botocore.exceptions import ClientError

from src.ingestion.batch_upload.file_metric import is_same_checksum


def test_is_same_checksum_matches_s3_metadata():
    s3_client = Mock()
    s3_client.head_object.return_value = {"Metadata": {"sha256": "local-checksum"}}

    assert is_same_checksum(s3_client, "bucket", "key", "local-checksum")


def test_is_same_checksum_returns_false_when_metadata_is_missing():
    s3_client = Mock()
    s3_client.head_object.return_value = {}

    assert not is_same_checksum(s3_client, "bucket", "key", "local-checksum")


def test_is_same_checksum_returns_false_when_object_is_missing():
    s3_client = Mock()
    s3_client.head_object.side_effect = ClientError(
        {"Error": {"Code": "404", "Message": "Not Found"}},
        "HeadObject",
    )

    assert not is_same_checksum(s3_client, "bucket", "key", "local-checksum")
