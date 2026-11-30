import datetime
import hashlib
import hmac
import os
import sqlite3
import uuid
from typing import Optional

import jwt
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI()
DB = "store.db"
SECRET_KEY = os.environ.get("SECRET_KEY", "change-this-secret-before-deploying")
bearer = HTTPBearer()


def get_conn():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return salt.hex() + "$" + h.hex()


def verify_password(password: str, stored: str) -> bool:
    salt_hex, hash_hex = stored.split("$")
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 200_000)
    return hmac.compare_digest(h.hex(), hash_hex)


def init_db():
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price INTEGER NOT NULL,
            category TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_category ON products(category)")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS cart_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 1
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cart_session ON cart_items(session_id)")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
    """)
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            ("admin", hash_password("admin123")),
        )

    count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    if count == 0:
        conn.executemany(
            "INSERT INTO products (name, price, category) VALUES (?, ?, ?)",
            [
                ("Headphones", 1999, "Electronics"),
                ("T-shirt", 499, "Clothing"),
                ("Smart Watch", 2999, "Electronics"),
                ("Jeans", 1299, "Clothing"),
                ("Water Bottle", 349, "Home"),
                ("Backpack", 899, "Fashion"),
                ("Table Lamp", 649, "Home"),
            ],
        )
    conn.commit()
    conn.close()


init_db()


class Product(BaseModel):
    name: str
    price: int
    category: str


class LoginRequest(BaseModel):
    username: str
    password: str


def require_admin(creds: HTTPAuthorizationCredentials = Depends(bearer)):
    try:
        payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return payload["sub"]


@app.get("/")
def home():
    return {"message": "Welcome to my store"}


@app.post("/login")
def login(data: LoginRequest):
    conn = get_conn()
    user = conn.execute("SELECT * FROM users WHERE username = ?", (data.username,)).fetchone()
    conn.close()
    if user is None or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = jwt.encode(
        {
            "sub": user["username"],
            "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2),
        },
        SECRET_KEY,
        algorithm="HS256",
    )
    return {"access_token": token, "token_type": "bearer"}


@app.get("/products")
def get_products(
    search: Optional[str] = None,
    category: Optional[str] = None,
    min_price: Optional[int] = None,
    max_price: Optional[int] = None,
    page: int = 1,
    limit: int = 10,
):
    query = "SELECT * FROM products WHERE 1=1"
    params = []

    if search:
        query += " AND name LIKE ?"
        params.append(f"%{search}%")
    if category:
        query += " AND LOWER(category) = ?"
        params.append(category.lower())
    if min_price is not None:
        query += " AND price >= ?"
        params.append(min_price)
    if max_price is not None:
        query += " AND price <= ?"
        params.append(max_price)

    query += " ORDER BY id LIMIT ? OFFSET ?"
    params += [limit, (page - 1) * limit]

    conn = get_conn()
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/products/{product_id}")
def get_product(product_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return dict(row)


@app.post("/products")
def add_product(product: Product, admin: str = Depends(require_admin)):
    conn = get_conn()
    cur = conn.execute(
        "INSERT INTO products (name, price, category) VALUES (?, ?, ?)",
        (product.name, product.price, product.category),
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return {"id": new_id, **product.model_dump()}


@app.delete("/products/{product_id}")
def delete_product(product_id: int, admin: str = Depends(require_admin)):
    conn = get_conn()
    cur = conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Product not found")
    return {"message": "Deleted"}


def get_session_id(request: Request, response: Response):
    sid = request.cookies.get("session_id")
    if not sid:
        sid = str(uuid.uuid4())
        response.set_cookie("session_id", sid, httponly=True)
    return sid


@app.post("/cart/{product_id}")
def add_to_cart(product_id: int, request: Request, response: Response):
    sid = get_session_id(request, response)
    conn = get_conn()
    product = conn.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
    if product is None:
        conn.close()
        raise HTTPException(status_code=404, detail="Product not found")
    row = conn.execute(
        "SELECT id FROM cart_items WHERE session_id = ? AND product_id = ?",
        (sid, product_id),
    ).fetchone()
    if row:
        conn.execute("UPDATE cart_items SET quantity = quantity + 1 WHERE id = ?", (row["id"],))
    else:
        conn.execute(
            "INSERT INTO cart_items (session_id, product_id, quantity) VALUES (?, ?, 1)",
            (sid, product_id),
        )
    conn.commit()
    conn.close()
    return {"message": "Added to cart"}


@app.get("/cart")
def view_cart(request: Request, response: Response):
    sid = get_session_id(request, response)
    conn = get_conn()
    rows = conn.execute(
        """
        SELECT p.id, p.name, p.price, c.quantity, p.price * c.quantity AS subtotal
        FROM cart_items c JOIN products p ON p.id = c.product_id
        WHERE c.session_id = ?
        """,
        (sid,),
    ).fetchall()
    conn.close()
    items = [dict(r) for r in rows]
    return {"items": items, "total": sum(i["subtotal"] for i in items)}


@app.delete("/cart/{product_id}")
def remove_from_cart(product_id: int, request: Request, response: Response):
    sid = get_session_id(request, response)
    conn = get_conn()
    conn.execute("DELETE FROM cart_items WHERE session_id = ? AND product_id = ?", (sid, product_id))
    conn.commit()
    conn.close()
    return {"message": "Removed"}


app.mount("/shop", StaticFiles(directory="static", html=True), name="static")