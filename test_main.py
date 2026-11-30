import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", str(tmp_path / "test.db"))
    main.init_db()
    return TestClient(main.app)


@pytest.fixture
def admin_headers(client):
    res = client.post("/login", json={"username": "admin", "password": "admin123"})
    return {"Authorization": "Bearer " + res.json()["access_token"]}


def test_home(client):
    res = client.get("/")
    assert res.status_code == 200


def test_list_products(client):
    res = client.get("/products")
    assert res.status_code == 200
    assert len(res.json()) == 7


def test_search(client):
    res = client.get("/products?search=watch")
    names = [p["name"] for p in res.json()]
    assert names == ["Smart Watch"]


def test_category_filter(client):
    res = client.get("/products?category=Home")
    assert len(res.json()) == 2
    assert all(p["category"] == "Home" for p in res.json())


def test_price_filter(client):
    res = client.get("/products?min_price=500&max_price=2000")
    assert all(500 <= p["price"] <= 2000 for p in res.json())


def test_pagination(client):
    assert len(client.get("/products?page=1&limit=3").json()) == 3
    assert len(client.get("/products?page=3&limit=3").json()) == 1


def test_product_not_found(client):
    assert client.get("/products/999").status_code == 404


def test_login_wrong_password(client):
    res = client.post("/login", json={"username": "admin", "password": "wrong"})
    assert res.status_code == 401


def test_add_product_needs_login(client):
    body = {"name": "Keyboard", "price": 1499, "category": "Electronics"}
    res = client.post("/products", json=body)
    assert res.status_code in (401, 403)


def test_admin_can_add_and_delete(client, admin_headers):
    body = {"name": "Keyboard", "price": 1499, "category": "Electronics"}
    res = client.post("/products", json=body, headers=admin_headers)
    assert res.status_code == 200
    new_id = res.json()["id"]

    assert client.get(f"/products/{new_id}").status_code == 200

    res = client.delete(f"/products/{new_id}", headers=admin_headers)
    assert res.status_code == 200
    assert client.get(f"/products/{new_id}").status_code == 404


def test_delete_needs_login(client):
    res = client.delete("/products/1")
    assert res.status_code in (401, 403)


def test_cart_total(client):
    client.post("/cart/1")
    client.post("/cart/1")
    client.post("/cart/3")
    data = client.get("/cart").json()
    assert len(data["items"]) == 2
    assert data["total"] == 1999 * 2 + 2999


def test_cart_remove(client):
    client.post("/cart/1")
    client.delete("/cart/1")
    assert client.get("/cart").json()["items"] == []


def test_carts_are_separate_per_session(client):
    other = TestClient(main.app)
    client.post("/cart/1")
    assert other.get("/cart").json()["items"] == []
    