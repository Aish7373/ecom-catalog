# E-commerce Product Catalog

A backend-focused e-commerce store built with Python and FastAPI. Browse products with search, filters and pagination, manage a session-based shopping cart, and use an admin login (JWT) to add or delete products.

## Features
- Product catalog with search, category filter, price range and pagination
- SQLite database with indexes on the filter columns
- Session-based shopping cart (cookie + database) with quantities and totals
- Admin login with salted password hashing (PBKDF2) and JWT tokens
- Admin-only endpoints for adding and deleting products
- Simple HTML frontend served by FastAPI
- 14 automated tests with pytest

## Tech stack
- Python, FastAPI, Uvicorn
- SQLite
- PyJWT
- HTML + JavaScript (fetch API)
- pytest, httpx

## Setup
```bash
git clone https://github.com/Aish7373/ecom-catalog.git
cd ecom-catalog
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

- Store page: http://127.0.0.1:8000/shop/
- API docs: http://127.0.0.1:8000/docs

Demo admin login: `admin` / `admin123` (change this and set a `SECRET_KEY` environment variable before deploying).

## API endpoints
| Method | Endpoint | Description | Auth |
|---|---|---|---|
| GET | /products | List products (search, category, min_price, max_price, page, limit) | No |
| GET | /products/{id} | Get one product | No |
| POST | /products | Add a product | Admin |
| DELETE | /products/{id} | Delete a product | Admin |
| POST | /login | Get a JWT token | No |
| GET | /cart | View cart and total | No (session) |
| POST | /cart/{id} | Add item to cart | No (session) |
| DELETE | /cart/{id} | Remove item from cart | No (session) |

## Run tests
```bash
pytest
```

## Project structure
```
ecom/
├── main.py          # API, database and auth
├── test_main.py     # pytest tests
├── static/
│   └── index.html   # frontend
└── requirements.txt
```

## Design notes
- Filtering and pagination run as SQL queries (WHERE, LIMIT, OFFSET) with an index on category.
- The cart is stored per session ID in a cookie, so each browser gets its own cart.
- Tests use a temporary database so they never touch real data.

## Future improvements
- Mock payment checkout (Stripe test mode)
- Deploy on AWS
- Redis caching for popular searches