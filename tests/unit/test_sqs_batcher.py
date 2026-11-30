import json

import pytest

from src.streaming.lambdas.sqs_batcher import handler


class FakeS3:
    def __init__(self):
        self.calls = []

    def put_object(self, **kwargs):
        self.calls.append(kwargs)


def message(message_id, body):
    return {"messageId": message_id, "body": body if isinstance(body, str) else json.dumps(body)}


def order(order_id="O1", customer_id="C1"):
    return {"order_id": order_id, "customer_id": customer_id, "status": "PLACED", "event_ts": "2026-11-30T10:00:00Z"}


@pytest.fixture
def fake_s3(monkeypatch):
    fake = FakeS3()
    monkeypatch.setattr(handler, "s3", fake)
    monkeypatch.setenv("RAW_BUCKET", "raw-bucket")
    monkeypatch.setenv("PREFIX", "events/orders")
    return fake


def test_all_valid_messages_written_in_one_object(fake_s3):
    event = {"Records": [message("m1", order("O1")), message("m2", order("O2"))]}

    result = handler.handler(event, None)

    assert result == {"batchItemFailures": []}
    assert len(fake_s3.calls) == 1
    lines = fake_s3.calls[0]["Body"].decode("utf-8").splitlines()
    assert [json.loads(line)["order_id"] for line in lines] == ["O1", "O2"]


def test_poison_messages_reported_as_partial_failures(fake_s3):
    event = {"Records": [message("m1", order("O1")), message("m2", "not json"), message("m3", order(customer_id=""))]}

    result = handler.handler(event, None)

    assert result == {"batchItemFailures": [{"itemIdentifier": "m2"}, {"itemIdentifier": "m3"}]}
    lines = fake_s3.calls[0]["Body"].decode("utf-8").splitlines()
    assert len(lines) == 1


def test_all_invalid_writes_nothing(fake_s3):
    event = {"Records": [message("m1", "[1, 2]")]}

    result = handler.handler(event, None)

    assert result == {"batchItemFailures": [{"itemIdentifier": "m1"}]}
    assert fake_s3.calls == []


def test_object_key_is_deterministic_per_batch(fake_s3):
    event = {"Records": [message("first-id", order("O1")), message("m2", order("O2"))]}

    handler.handler(event, None)
    handler.handler(event, None)

    keys = {c["Key"] for c in fake_s3.calls}
    assert len(keys) == 1
    key = keys.pop()
    assert key.startswith("events/orders/dt=")
    assert key.endswith("/first-id.jsonl")
