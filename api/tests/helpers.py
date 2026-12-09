import json
import uuid

from app.services import payments


def fill_cart(client, headers, store_id, lines):
    assert client.put("/api/v1/cart", json={"store_id": store_id}, headers=headers).status_code == 200
    for pid, qty in lines:
        r = client.post("/api/v1/cart/items", json={"product_id": pid, "quantity": qty}, headers=headers)
        assert r.status_code == 200, r.text


def checkout(client, headers, promo=None):
    body = {"promo_code": promo} if promo else {}
    return client.post("/api/v1/checkout", json=body, headers=headers)


def webhook(client, order_id, amount, event_id=None, signed=True, event_type="checkout.session.completed"):
    event = json.loads(payments.simulated_event("cs_test_x", uuid.UUID(str(order_id)), amount, event_type))
    if event_id:
        event["id"] = event_id
    payload = json.dumps(event).encode()
    headers = {"Content-Type": "application/json"}
    if signed:
        headers["Stripe-Signature"] = payments.sign_payload(payload)
    return client.post("/api/v1/webhooks/stripe", content=payload, headers=headers)


def buy(client, headers, store_id, lines):
    fill_cart(client, headers, store_id, lines)
    r = checkout(client, headers)
    assert r.status_code == 201, r.text
    data = r.json()
    w = webhook(client, data["order_id"], data["total_cents"])
    assert w.status_code == 200, w.text
    return data["order_id"]
