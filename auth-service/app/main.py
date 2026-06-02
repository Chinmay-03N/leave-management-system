import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.database import engine, Base, SessionLocal
from app.routes import router
from app.seed_data import seed_users
from app.config import CONSUL_HOST, CONSUL_PORT, SERVICE_NAME, SERVICE_PORT

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("auth-service")


def register_consul():
    try:
        import consul
        c = consul.Consul(host=CONSUL_HOST, port=CONSUL_PORT)
        c.agent.service.register(
            name=SERVICE_NAME,
            service_id=f"{SERVICE_NAME}-{SERVICE_PORT}",
            address=SERVICE_NAME,
            port=SERVICE_PORT,
            check=consul.Check.http(f"http://{SERVICE_NAME}:{SERVICE_PORT}/health", interval="10s"),
        )
        logger.info(f"Registered {SERVICE_NAME} with Consul")
    except Exception as e:
        logger.warning(f"Consul registration failed: {e}")


def deregister_consul():
    try:
        import consul
        c = consul.Consul(host=CONSUL_HOST, port=CONSUL_PORT)
        c.agent.service.deregister(f"{SERVICE_NAME}-{SERVICE_PORT}")
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created.")
    db = SessionLocal()
    try:
        seed_users(db)
        # Also publish seed user events for leave balance initialisation
        from app.services import publish_user_created_event
        from app.models import User
        users = db.query(User).all()
        for u in users:
            publish_user_created_event(u)
    finally:
        db.close()
    register_consul()
    yield
    deregister_consul()


app = FastAPI(
    title="Auth Service",
    description="Authentication & User Management",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(router)


@app.get("/health")
async def health():
    return {"status": "UP", "service": SERVICE_NAME}


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})
