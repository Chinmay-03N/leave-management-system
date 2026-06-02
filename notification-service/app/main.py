import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from app.config import CONSUL_HOST, CONSUL_PORT, SERVICE_NAME, SERVICE_PORT
from app.consumer import start_consuming

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("notification-service")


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
    register_consul()
    consumer_thread = threading.Thread(target=start_consuming, daemon=True)
    consumer_thread.start()
    logger.info("Notification consumer thread started.")
    yield
    deregister_consul()


app = FastAPI(
    title="Notification Service",
    description="Consumes leave events from RabbitMQ and logs notifications",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health():
    return {"status": "UP", "service": SERVICE_NAME}


@app.get("/api/notifications/health")
async def notification_health():
    return {"status": "UP", "service": SERVICE_NAME, "queue": "notifications_queue"}
