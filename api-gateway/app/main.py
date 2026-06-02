import logging
import time
import uuid
from contextlib import asynccontextmanager

import httpx
import jwt
import pybreaker
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.config import (
    AUTH_SERVICE_URL, LEAVE_SERVICE_URL, NOTIFICATION_SERVICE_URL,
    JWT_SECRET, JWT_ALGORITHM, CB_FAIL_MAX, CB_RESET_TIMEOUT,
    CONSUL_HOST, CONSUL_PORT
)

# --- Logging ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("api-gateway")

# --- Circuit Breakers (one per upstream service) ---
auth_breaker = pybreaker.CircuitBreaker(fail_max=CB_FAIL_MAX, reset_timeout=CB_RESET_TIMEOUT, name="auth-service")
leave_breaker = pybreaker.CircuitBreaker(fail_max=CB_FAIL_MAX, reset_timeout=CB_RESET_TIMEOUT, name="leave-service")
notification_breaker = pybreaker.CircuitBreaker(fail_max=CB_FAIL_MAX, reset_timeout=CB_RESET_TIMEOUT, name="notification-service")

# --- Route table ---
ROUTE_TABLE = {
    "/api/auth": {"url": AUTH_SERVICE_URL, "breaker": auth_breaker},
    "/api/leaves": {"url": LEAVE_SERVICE_URL, "breaker": leave_breaker},
    "/api/balance": {"url": LEAVE_SERVICE_URL, "breaker": leave_breaker},
    "/api/notifications": {"url": NOTIFICATION_SERVICE_URL, "breaker": notification_breaker},
}

# Public paths that do NOT require JWT
# NOT with startswith(), to avoid accidentally making all paths public.
PUBLIC_PATHS = ["/api/auth/login", "/api/auth/register", "/health", "/api/notifications/health"]
PUBLIC_EXACT_PATHS = ["/"]


# --- Consul registration ---
def register_with_consul():
    try:
        import consul
        c = consul.Consul(host=CONSUL_HOST, port=CONSUL_PORT)
        c.agent.service.register(
            name="api-gateway",
            service_id="api-gateway-8000",
            address="api-gateway",
            port=8000,
            check=consul.Check.http("http://api-gateway:8000/health", interval="10s", timeout="5s"),
        )
        logger.info("Registered api-gateway with Consul")
    except Exception as e:
        logger.warning(f"Could not register with Consul: {e}")


def deregister_from_consul():
    try:
        import consul
        c = consul.Consul(host=CONSUL_HOST, port=CONSUL_PORT)
        c.agent.service.deregister("api-gateway-8000")
        logger.info("Deregistered api-gateway from Consul")
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    register_with_consul()
    yield
    deregister_from_consul()


app = FastAPI(
    title="Leave Management System - API Gateway",
    description="Single entry point for all microservices",
    version="1.0.0",
    lifespan=lifespan,
)


# --- Middleware: Distributed Tracing ---
@app.middleware("http")
async def tracing_middleware(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-Id", str(uuid.uuid4()))
    request.state.trace_id = trace_id
    start = time.time()
    response = await call_next(request)
    duration = round((time.time() - start) * 1000, 2)
    response.headers["X-Trace-Id"] = trace_id
    response.headers["X-Response-Time-ms"] = str(duration)
    logger.info(f"[{trace_id}] {request.method} {request.url.path} -> {response.status_code} ({duration}ms)")
    return response


# --- JWT validation helper ---
def validate_jwt(token: str) -> dict:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


# --- Health endpoint ---
@app.get("/health")
async def health():
    return {
        "status": "UP",
        "service": "api-gateway",
        "circuit_breakers": {
            "auth-service": auth_breaker.current_state,
            "leave-service": leave_breaker.current_state,
            "notification-service": notification_breaker.current_state,
        },
    }


@app.get("/")
async def root():
    return {"message": "Leave Management System API Gateway", "version": "1.0.0"}


# --- Catch-all proxy ---
@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def gateway_proxy(request: Request, path: str):
    trace_id = getattr(request.state, "trace_id", str(uuid.uuid4()))

    # 1. Resolve upstream
    target = None
    for prefix, cfg in ROUTE_TABLE.items():
        if f"/{path}".startswith(prefix):
            target = cfg
            break

    if target is None:
        return JSONResponse(status_code=404, content={"detail": "Route not found", "trace_id": trace_id})

    upstream_url = f"{target['url']}/{path}"
    breaker: pybreaker.CircuitBreaker = target["breaker"]

    # 2. JWT check (skip public paths)
    full_path = f"/{path}"
    # Exact match for single-char paths (e.g. "/") to avoid "/".startswith("/")
    # making every route public.
    is_public = (
        full_path in PUBLIC_EXACT_PATHS
        or any(full_path == p or full_path.startswith(p + "/") or full_path == p for p in PUBLIC_PATHS)
    )

    headers_to_forward = dict(request.headers)
    headers_to_forward["X-Trace-Id"] = trace_id

    if not is_public:
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return JSONResponse(
                status_code=401,
                content={"detail": "Missing or invalid Authorization header", "trace_id": trace_id},
            )
        token = auth_header.split(" ", 1)[1]
        payload = validate_jwt(token)
        if payload is None:
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid or expired JWT token", "trace_id": trace_id},
            )
        # Inject user info into headers for downstream services
        user_id = str(payload.get("user_id") or "")
        role = str(payload.get("role") or "")
        if not user_id or not role:
            return JSONResponse(
                status_code=401,
                content={"detail": "JWT payload missing required claims (user_id, role)", "trace_id": trace_id},
            )
        headers_to_forward["X-User-Id"] = user_id
        headers_to_forward["X-User-Role"] = role
        headers_to_forward["X-User-Email"] = str(payload.get("email") or "")

    # 3. Proxy with circuit breaker
    body = await request.body()

    try:
        # Check circuit state manually
        if breaker.current_state == "open":
            logger.warning(f"[{trace_id}] Circuit OPEN for {breaker.name}")
            return JSONResponse(
                status_code=503,
                content={
                    "detail": f"Service temporarily unavailable (circuit open: {breaker.name})",
                    "trace_id": trace_id,
                },
            )

        async with httpx.AsyncClient(timeout=10.0) as client:
            # Remove host header to avoid conflicts
            fwd = {k: v for k, v in headers_to_forward.items() if k.lower() not in ("host", "content-length")}
            resp = await client.request(
                method=request.method,
                url=upstream_url,
                headers=fwd,
                content=body,
                params=dict(request.query_params),
            )

        # Record success with breaker
        if resp.status_code >= 500:
            try:
                breaker.call(lambda: (_ for _ in ()).throw(Exception("upstream 5xx")))
            except Exception:
                pass
        else:
            try:
                breaker.call(lambda: None)
            except Exception:
                pass

        # Forward response
        excluded_headers = {"content-encoding", "content-length", "transfer-encoding"}
        resp_headers = {k: v for k, v in resp.headers.items() if k.lower() not in excluded_headers}
        resp_headers["X-Trace-Id"] = trace_id
        return Response(content=resp.content, status_code=resp.status_code, headers=resp_headers)

    except httpx.ConnectError:
        logger.error(f"[{trace_id}] Connection refused to {upstream_url}")
        try:
            breaker.call(lambda: (_ for _ in ()).throw(Exception("connection refused")))
        except Exception:
            pass
        return JSONResponse(status_code=503, content={"detail": "Upstream service unavailable", "trace_id": trace_id})
    except Exception as e:
        logger.error(f"[{trace_id}] Gateway error: {e}")
        return JSONResponse(status_code=502, content={"detail": f"Gateway error: {str(e)}", "trace_id": trace_id})
