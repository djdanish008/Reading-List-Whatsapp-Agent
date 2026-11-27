import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

import main

SECRET = "test-app-secret"
PAYLOAD = json.dumps({"entry": [{"changes": [{"value": {"messages": [
    {"id": "wamid.1", "from": "919", "type": "text", "text": {"body": "hi"}}]}}]}]}).encode()


def sign(body, key=SECRET):
    return "sha256=" + hmac.new(key.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture()
def client(monkeypatch):
    handled = []
    monkeypatch.setattr(main, "handle", lambda phone, text: handled.append((phone, text)))
    main.seen.clear()
    c = TestClient(main.app)
    c.handled = handled
    return c


def post(client, body, signature=None):
    headers = {"content-type": "application/json"}
    if signature is not None:
        headers["X-Hub-Signature-256"] = signature
    return client.post("/webhook", content=body, headers=headers)


def test_valid_signature_is_accepted_and_handled(client):
    assert post(client, PAYLOAD, sign(PAYLOAD)).status_code == 200
    assert client.handled == [("919", "hi")]


@pytest.mark.parametrize("signature", [None, "", "sha256=zzz", "garbage", sign(PAYLOAD, "wrong-secret")])
def test_bad_or_missing_signature_is_rejected(client, signature):
    assert post(client, PAYLOAD, signature).status_code == 403
    assert client.handled == []


def test_signature_of_a_different_body_is_rejected(client):
    tampered = PAYLOAD.replace(b"hi", b"yo")
    assert post(client, tampered, sign(PAYLOAD)).status_code == 403
    assert client.handled == []


def test_verification_handshake_still_works_without_a_signature(client):
    r = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "abc"})
    assert r.text == "abc"
    r = client.get("/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "abc"})
    assert r.status_code == 403
