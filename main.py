import time
import uuid
import collections
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

# ── YOUR ASSIGNED VALUES ──────────────────────────────────────────────────────
EMAIL = "25ds3000064@ds.study.iitm.ac.in"

# Allowed CORS origins — the assigned origin PLUS the exam page origin
# (The exam page browser must also reach /ping during verification)
ALLOWED_ORIGINS = {
    "https://app-ekwn7f.example.com",
    "https://exam.sanand.workers.dev",   # exam page origin (TDS grader)
}

# Rate-limit: 12 requests per 10-second sliding window per X-Client-Id
RATE_LIMIT = 12
RATE_WINDOW = 10  # seconds

# Per-client request timestamps for sliding-window rate limiting
client_hits: dict[str, collections.deque] = collections.defaultdict(collections.deque)

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(title="TDS Q10 Middleware Stack")


# ── Single middleware: all three layers ───────────────────────────────────────
@app.middleware("http")
async def middleware_stack(request: Request, call_next):
    now = time.time()

    # ── Layer 1: Request Context ──────────────────────────────────────────────
    # Reuse incoming X-Request-ID or generate a fresh UUID4
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    # Stash on request.state so route handlers can access it
    request.state.request_id = request_id

    # ── Layer 2: CORS ─────────────────────────────────────────────────────────
    origin = request.headers.get("origin", "")
    cors_headers: dict[str, str] = {}
    if origin in ALLOWED_ORIGINS:
        cors_headers["Access-Control-Allow-Origin"] = origin
        cors_headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        cors_headers["Access-Control-Allow-Headers"] = "X-Request-ID, X-Client-Id, Content-Type"
        cors_headers["Vary"] = "Origin"

    # CORS preflight (OPTIONS) — short-circuit here
    if request.method == "OPTIONS":
        if origin in ALLOWED_ORIGINS:
            return Response(status_code=200, headers={**cors_headers, "X-Request-ID": request_id})
        return Response(status_code=403, headers={"X-Request-ID": request_id})

    # ── Layer 3: Per-client Rate Limiting ─────────────────────────────────────
    client_id = request.headers.get("X-Client-Id", "_anonymous_")
    q = client_hits[client_id]

    # Evict timestamps outside the sliding window
    while q and now - q[0] > RATE_WINDOW:
        q.popleft()

    if len(q) >= RATE_LIMIT:
        return JSONResponse(
            status_code=429,
            content={"error": "rate limit exceeded", "client_id": client_id},
            headers={"X-Request-ID": request_id, "Retry-After": str(RATE_WINDOW), **cors_headers},
        )

    # Record this request in the window
    q.append(now)

    # ── Proceed to route handler ──────────────────────────────────────────────
    response = await call_next(request)

    # Always attach X-Request-ID to the response header
    response.headers["X-Request-ID"] = request_id
    for k, v in cors_headers.items():
        response.headers[k] = v

    return response


# ── GET /ping ─────────────────────────────────────────────────────────────────
@app.get("/ping")
async def ping(request: Request):
    return {
        "email": EMAIL,
        "request_id": request.state.request_id,
    }
