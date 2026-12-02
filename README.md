# Order Management API — FastAPI + SQLite + MCP

A production-style reference project: a small **order management system** built with
**FastAPI**, **SQLAlchemy 2.0**, **SQLite**, **Alembic** migrations, **JWT auth with roles**,
a hardened **middleware** stack, and an **MCP server** so any AI client (Claude Desktop, Claude Code,
Cursor, MCP Inspector…) can browse products and manage orders through the same secured API.

It is intentionally small enough to read in an afternoon, but it shows the patterns you need in a real service.

## Features

| Area | What you get |
|---|---|
| **Architecture** | Layered: `routes → services → models`. Routes are thin; business rules and transactions live in services. |
| **Models** | `User`, `Product`, `Order`, `OrderItem` with FK constraints, `CHECK` constraints, indexes, timestamps, money stored as integer cents. |
| **Schemas** | Separate Pydantic v2 schemas for create / update / read. Passwords and hashes never appear in responses. |
| **Migrations** | Alembic with SQLite batch mode and a naming convention, so future `ALTER`s work on SQLite. |
| **Auth** | bcrypt password hashing (SHA-256 pre-hash), JWT access + refresh tokens with token-type checks, role-based access (`customer`, `admin`). |
| **Middleware** | Request-ID + access logging, security headers, CORS allow-list, trusted hosts, rate limiting (stricter on auth routes), body-size limit. |
| **Business rules** | Atomic stock reservation (no overselling), order state machine, stock returned on cancel, price/name snapshots on order lines. |
| **MCP** | Tool server (stdio or HTTP) that wraps the API; admin tools are opt-in. |
| **Quality** | pytest suite, ruff, GitHub Actions CI, Dockerfile (non-root), docker-compose. |

## Project layout

```
app/
  main.py                 app factory, middleware order, error handlers
  core/                   config (pydantic-settings), security (JWT/bcrypt), exceptions, logging
  db/                     declarative Base (naming convention), engine + session (SQLite pragmas)
  models/                 SQLAlchemy models
  schemas/                Pydantic request/response models
  services/               business logic + transactions
  api/                    dependencies (auth, RBAC) and routers
  middleware/             request context, security headers, rate limit, body limit
alembic/                  migration environment + versions/
mcp_server/server.py      MCP tools
scripts/seed.py           admin user + sample products
tests/                    pytest suite
```

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

cp .env.example .env
# put a real secret in .env:
python -c "import secrets; print(secrets.token_urlsafe(48))"

alembic upgrade head                                   # create the SQLite schema
SEED_ADMIN_PASSWORD='Str0ng-passw0rd!' python -m scripts.seed   # admin + sample products
uvicorn app.main:app --reload
```

Open **http://localhost:8000/docs** for the interactive Swagger UI.

### Try it with curl

```bash
# 1) register a customer, then log in (form-encoded; "username" is the email)
curl -X POST localhost:8000/api/v1/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","full_name":"Alice","password":"Passw0rd-long"}'

TOKEN=$(curl -s -X POST localhost:8000/api/v1/auth/login \
  -d 'username=alice@example.com&password=Passw0rd-long' | python -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# 2) browse the catalogue (public)
curl 'localhost:8000/api/v1/products?q=keyboard'

# 3) place an order
curl -X POST localhost:8000/api/v1/orders -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"items":[{"product_id":1,"quantity":2}],"shipping_address":"1 Main St"}'

# 4) cancel it (stock is returned)
curl -X POST localhost:8000/api/v1/orders/1/cancel -H "Authorization: Bearer $TOKEN"
```

## API overview

| Method & path | Who | Purpose |
|---|---|---|
| `POST /api/v1/auth/register` | public | Create a customer account |
| `POST /api/v1/auth/login` | public | Email + password → access & refresh tokens |
| `POST /api/v1/auth/refresh` | public | Refresh token → new token pair |
| `GET  /api/v1/auth/me` | user | Current profile |
| `GET  /api/v1/products` · `GET /{id}` | public | Browse (search, pagination) |
| `POST/PATCH/DELETE /api/v1/products…` | admin | Manage catalogue (delete = deactivate) |
| `POST /api/v1/orders` | user | Place an order (reserves stock atomically) |
| `GET  /api/v1/orders` · `GET /{id}` | user / admin | Own orders (admins: all) |
| `POST /api/v1/orders/{id}/cancel` | owner / admin | Cancel pending or paid order |
| `PATCH /api/v1/orders/{id}/status` | admin | Advance the lifecycle |
| `GET  /health` | public | Liveness probe |

**Order lifecycle:** `pending → paid → shipped → delivered`; `pending|paid → cancelled`. Anything else returns `409 invalid_transition`.

Errors share one shape: `{"detail": "...", "code": "insufficient_stock", "request_id": "..."}`.

## Migrations (Alembic)

```bash
alembic upgrade head                                   # apply
alembic downgrade -1                                   # roll back one step
alembic revision --autogenerate -m "add coupons table" # after editing a model
alembic history
```

Always review autogenerated migrations. `render_as_batch=True` is enabled because SQLite cannot alter most
constraints in place; Alembic rebuilds the table instead.

## Security design

| Concern | Measure |
|---|---|
| Password storage | bcrypt with per-password salt; SHA-256 pre-hash avoids bcrypt's 72-byte limit |
| Credential stuffing / brute force | Per-IP rate limit, much lower on `/auth/*`; identical error for unknown email and wrong password; dummy hash keeps timing similar |
| Token misuse | Signed, expiring JWTs with `type` claim: refresh tokens can't call the API and access tokens can't refresh |
| Privilege escalation | Registration always creates `customer`; admin only via seed script/DB. Role checked on every admin route |
| Data exposure | Separate read schemas; other users' orders return `404` (not `403`) so ids can't be probed |
| Injection | SQLAlchemy parameterised queries only; Pydantic validation (SKU regex, numeric bounds, list sizes) |
| Browser attacks | CORS allow-list, `nosniff`, `X-Frame-Options`, CSP `default-src 'none'`, HSTS in prod |
| Abuse | Request body size cap, pagination limits (max 100), max 50 lines per order |
| Misconfiguration | App refuses to start in `prod` with the default/weak `SECRET_KEY` |
| Traceability | `X-Request-ID` on every response and log line |

### Known limits (read before production)

- The rate limiter is **in-process memory**. Use Redis or your gateway/CDN with multiple workers or instances.
- JWTs are stateless: there is **no revocation list** yet (logout / "sign out everywhere"). Add a `jti` denylist or
  rotate refresh tokens if you need it.
- SQLite allows one writer at a time. Fine for demos and small apps; use PostgreSQL for write-heavy production
  (just change `DATABASE_URL`; the code is portable).
- Behind a reverse proxy run uvicorn with `--proxy-headers` and trust only your proxy, otherwise every client
  looks like the proxy's IP to the rate limiter.
- No payment integration: `paid` is set manually by an admin.

## MCP server (use the API from AI clients)

The MCP server is a thin client of the REST API. It logs in with a dedicated account and calls the same endpoints,
so authentication, RBAC, validation and business rules are enforced in one place only.

Tools: `list_products`, `get_product`, `place_order`, `list_orders`, `get_order`, `cancel_order`.
With `OMS_ENABLE_ADMIN_TOOLS=true` (and an admin account): `update_order_status`, `create_product`.

**Use a dedicated low-privilege account for the MCP server.** Only enable admin tools if you really need them.

### Claude Desktop (stdio)

Add to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "order-management": {
      "command": "/absolute/path/to/.venv/bin/python",
      "args": ["-m", "mcp_server.server"],
      "cwd": "/absolute/path/to/fastapi-oms",
      "env": {
        "OMS_API_URL": "http://localhost:8000/api/v1",
        "OMS_EMAIL": "mcp-user@example.com",
        "OMS_PASSWORD": "••••••••"
      }
    }
  }
}
```

### Claude Code

```bash
claude mcp add order-management \
  -e OMS_EMAIL=mcp-user@example.com -e OMS_PASSWORD='…' \
  -- /absolute/path/to/.venv/bin/python -m mcp_server.server
```

### Inspect / debug, or run over HTTP

```bash
npx @modelcontextprotocol/inspector python -m mcp_server.server
MCP_TRANSPORT=streamable-http python -m mcp_server.server   # for remote MCP clients
```

Then ask your assistant things like: *"What keyboards do you have in stock?"* or
*"Order 2 of product 1 and ship to 1 Main St."*

## Tests & quality

```bash
pytest          # auth, RBAC, stock rules, state machine, headers, rate limit, CORS
ruff check .
```

## Docker

```bash
export SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(48))")
docker compose up --build        # migrations run on start; SQLite lives in a named volume
```

## Ideas to extend

- Alembic migration + model for `payments`, coupons, addresses, product categories
- Refresh-token rotation and a revocation table
- Redis-backed rate limiting; Prometheus metrics middleware
- Async SQLAlchemy (`aiosqlite` / `asyncpg`)
- Webhook/event publishing when order status changes

## License

MIT
