from tests.conftest import API


def test_customer_cannot_create_product(client, customer_headers):
    r = client.post(
        f"{API}/products",
        headers=customer_headers,
        json={"sku": "AA-1", "name": "X", "price_cents": 1},
    )
    assert r.status_code == 403


def test_admin_crud_and_public_listing(client, admin_headers, product):
    # public read, no token
    listing = client.get(f"{API}/products", params={"q": "key"})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    upd = client.patch(f"{API}/products/{product['id']}", headers=admin_headers, json={"price_cents": 1500})
    assert upd.json()["price_cents"] == 1500

    dup = client.post(
        f"{API}/products",
        headers=admin_headers,
        json={"sku": "KB-001", "name": "Dup", "price_cents": 1},
    )
    assert dup.status_code == 409

    assert client.delete(f"{API}/products/{product['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"{API}/products/{product['id']}").status_code == 404  # soft-deleted


def test_validation_rejects_negative_price_and_bad_sku(client, admin_headers):
    bad_price = client.post(
        f"{API}/products", headers=admin_headers, json={"sku": "OK-1", "name": "X", "price_cents": -5}
    )
    bad_sku = client.post(
        f"{API}/products", headers=admin_headers, json={"sku": "bad sku!", "name": "X", "price_cents": 5}
    )
    assert bad_price.status_code == bad_sku.status_code == 422
