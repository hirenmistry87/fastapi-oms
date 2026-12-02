from tests.conftest import API


def _order(client, headers, product_id, qty):
    return client.post(
        f"{API}/orders",
        headers=headers,
        json={"items": [{"product_id": product_id, "quantity": qty}], "shipping_address": "1 Main St"},
    )


def _stock(client, product_id):
    return client.get(f"{API}/products/{product_id}").json()["stock"]


def test_place_order_reserves_stock_and_snapshots_price(client, customer_headers, admin_headers, product):
    r = _order(client, customer_headers, product["id"], 3)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "pending"
    assert body["total_cents"] == 3000
    assert body["items"][0]["unit_price_cents"] == 1000
    assert _stock(client, product["id"]) == 7

    # Later price change must not alter the existing order.
    client.patch(f"{API}/products/{product['id']}", headers=admin_headers, json={"price_cents": 9999})
    again = client.get(f"{API}/orders/{body['id']}", headers=customer_headers).json()
    assert again["total_cents"] == 3000


def test_cannot_oversell_and_stock_is_untouched(client, customer_headers, product):
    r = _order(client, customer_headers, product["id"], 11)
    assert r.status_code == 409
    assert r.json()["code"] == "insufficient_stock"
    assert _stock(client, product["id"]) == 10


def test_duplicate_lines_are_merged(client, customer_headers, product):
    r = client.post(
        f"{API}/orders",
        headers=customer_headers,
        json={"items": [{"product_id": product["id"], "quantity": 2}, {"product_id": product["id"], "quantity": 3}]},
    )
    assert r.status_code == 201
    assert len(r.json()["items"]) == 1 and r.json()["items"][0]["quantity"] == 5
    assert _stock(client, product["id"]) == 5


def test_unknown_product_rolls_back_whole_order(client, customer_headers, product):
    r = client.post(
        f"{API}/orders",
        headers=customer_headers,
        json={"items": [{"product_id": product["id"], "quantity": 2}, {"product_id": 9999, "quantity": 1}]},
    )
    assert r.status_code == 404
    assert _stock(client, product["id"]) == 10  # nothing was reserved


def test_orders_are_private_to_their_owner(client, customer_headers, other_customer_headers, admin_headers, product):
    order_id = _order(client, customer_headers, product["id"], 1).json()["id"]
    assert client.get(f"{API}/orders/{order_id}", headers=other_customer_headers).status_code == 404
    assert client.get(f"{API}/orders", headers=other_customer_headers).json()["total"] == 0
    assert client.get(f"{API}/orders/{order_id}", headers=admin_headers).status_code == 200  # admin sees all


def test_cancel_restores_stock_once(client, customer_headers, product):
    order_id = _order(client, customer_headers, product["id"], 4).json()["id"]
    assert _stock(client, product["id"]) == 6

    r = client.post(f"{API}/orders/{order_id}/cancel", headers=customer_headers)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert _stock(client, product["id"]) == 10

    again = client.post(f"{API}/orders/{order_id}/cancel", headers=customer_headers)
    assert again.status_code == 409
    assert _stock(client, product["id"]) == 10  # not double-restocked


def test_status_machine_and_admin_only(client, customer_headers, admin_headers, product):
    order_id = _order(client, customer_headers, product["id"], 1).json()["id"]
    url = f"{API}/orders/{order_id}/status"

    assert client.patch(url, headers=customer_headers, json={"status": "paid"}).status_code == 403
    assert client.patch(url, headers=admin_headers, json={"status": "shipped"}).status_code == 409  # skips 'paid'
    assert client.patch(url, headers=admin_headers, json={"status": "paid"}).status_code == 200
    assert client.patch(url, headers=admin_headers, json={"status": "shipped"}).status_code == 200
    # shipped orders can no longer be cancelled by the customer
    assert client.post(f"{API}/orders/{order_id}/cancel", headers=customer_headers).status_code == 409
