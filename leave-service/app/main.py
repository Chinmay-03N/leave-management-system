import json
import logging
import threading
from contextlib import asynccontextmanager

import pika
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.database import engine, Base, SessionLocal
from app.routes import router
from app.config import (
    CONSUL_HOST, CONSUL_PORT, SERVICE_NAME, SERVICE_PORT,
    RABBITMQ_HOST, RABBITMQ_PORT, RABBITMQ_USER, RABBITMQ_PASS,
)
from app.services import initialise_leave_balances

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("leave-service")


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


def start_user_event_consumer():
    """Listen for user_created events and initialise leave balances."""
    import time
    max_retries = 10
    for attempt in range(max_retries):
        try:
            credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
            connection = pika.BlockingConnection(
                pika.ConnectionParameters(host=RABBITMQ_HOST, port=RABBITMQ_PORT, credentials=credentials)
            )
            channel = connection.channel()
            channel.exchange_declare(exchange="leave_events", exchange_type="topic", durable=True)
            channel.queue_declare(queue="leave_balance_init", durable=True)
            channel.queue_bind(exchange="leave_events", queue="leave_balance_init", routing_key="user.created")

            def callback(ch, method, properties, body):
                try:
                    data = json.loads(body)
                    if data.get("event") == "user_created":
                        db = SessionLocal()
                        try:
                            initialise_leave_balances(db, data["user_id"])
                        finally:
                            db.close()
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                except Exception as e:
                    logger.error(f"Error processing user_created event: {e}")
                    ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

            channel.basic_consume(queue="leave_balance_init", on_message_callback=callback)
            logger.info("Started consuming user_created events for leave balance init")
            channel.start_consuming()
        except Exception as e:
            logger.warning(f"RabbitMQ consumer connect attempt {attempt + 1}/{max_retries}: {e}")
            time.sleep(3)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created.")
    register_consul()
    # Start RabbitMQ consumer in background thread
    consumer_thread = threading.Thread(target=start_user_event_consumer, daemon=True)
    consumer_thread.start()
    yield
    deregister_consul()


app = FastAPI(
    title="Leave Service",
    description="Leave Management - Apply, Approve, Balance, History",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(router)


@app.get("/health")
async def health():
    return {"status": "UP", "service": SERVICE_NAME}


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})
