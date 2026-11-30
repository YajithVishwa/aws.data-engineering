import importlib.util
import sys
from pathlib import Path
from unittest.mock import Mock

import boto3
import pytest


UPLOAD_SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "ingestion"
    / "batch_upload"
    / "upload.py"
)


@pytest.fixture
def upload_module(monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(UPLOAD_SCRIPT.parent))
    monkeypatch.setattr(sys, "argv", [str(UPLOAD_SCRIPT), "--dry-run"])
    s3_client = Mock()
    monkeypatch.setattr(boto3, "client", Mock(return_value=s3_client))

    spec = importlib.util.spec_from_file_location("batch_upload_under_test", UPLOAD_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    capsys.readouterr()

    module.s = s3_client
    module.bucket_name = "test-bucket"
    return module, s3_client


def test_upload_file_skips_unchanged_file(upload_module, monkeypatch, tmp_path):
    module, s3_client = upload_module
    file_path = tmp_path / "customers.csv"
    file_path.write_text("customer_id\n1\n", encoding="utf-8")
    monkeypatch.setattr(module, "get_local_sha256_b64", lambda _: "same-checksum")
    monkeypatch.setattr(module, "is_same_checksum", lambda **kwargs: True)

    result = module.upload_file(str(file_path), "customers/key.csv")

    assert result["status"] == "unchanged"
    s3_client.upload_file.assert_not_called()


def test_upload_file_stores_checksum_metadata(upload_module, monkeypatch, tmp_path):
    module, s3_client = upload_module
    file_path = tmp_path / "customers.csv"
    file_path.write_text("customer_id\n1\n", encoding="utf-8")
    monkeypatch.setattr(module, "get_local_sha256_b64", lambda _: "new-checksum")
    monkeypatch.setattr(module, "is_same_checksum", lambda **kwargs: False)

    result = module.upload_file(str(file_path), "customers/key.csv")

    assert result["status"] == "uploaded"
    s3_client.upload_file.assert_called_once()
    assert s3_client.upload_file.call_args.kwargs["ExtraArgs"]["Metadata"] == {
        "sha256": "new-checksum"
    }
