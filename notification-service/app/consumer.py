import json
import logging
import time
import pika
from app.config import RABBITMQ_HOST, RABBITMQ_PORT, RABBITMQ_USER, RABBITMQ_PASS

logger = logging.getLogger("notification-service")

EXCHANGE = "leave_events"
QUEUE = "notifications_queue"

BINDING_KEYS = [
    "leave.applied",
    "leave.approved",
    "leave.rejected",
    "leave.cancelled",
    "user.created",
]


def format_notification(data: dict) -> str:
    event = data.get("event", "unknown")
    if event == "leave_applied":
        return (
            f"LEAVE APPLIED | Employee: {data.get('employee_id')} | "
            f"Type: {data.get('leave_type')} | {data.get('start_date')} to {data.get('end_date')} | "
            f"Days: {data.get('num_days')} | Manager: {data.get('manager_id')}"
        )
    elif event == "leave_approved":
        return (
            f"LEAVE APPROVED | Leave ID: {data.get('leave_id')} | "
            f"Employee: {data.get('employee_id')} | Type: {data.get('leave_type')} | "
            f"Days: {data.get('num_days')}"
        )
    elif event == "leave_rejected":
        return (
            f"LEAVE REJECTED | Leave ID: {data.get('leave_id')} | "
            f"Employee: {data.get('employee_id')} | Reason: {data.get('reason')}"
        )
    elif event == "leave_cancelled":
        return f"LEAVE CANCELLED | Leave ID: {data.get('leave_id')} | Employee: {data.get('employee_id')}"
    elif event == "user_created":
        return f"USER CREATED | User: {data.get('email')} ({data.get('full_name')}) | Role: {data.get('role')}"
    else:
        return f"NOTIFICATION | {json.dumps(data)}"


def start_consuming():
    max_retries = 15
    for attempt in range(max_retries):
        try:
            credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
            connection = pika.BlockingConnection(
                pika.ConnectionParameters(host=RABBITMQ_HOST, port=RABBITMQ_PORT, credentials=credentials)
            )
            channel = connection.channel()
            channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
            channel.queue_declare(queue=QUEUE, durable=True)

            for key in BINDING_KEYS:
                channel.queue_bind(exchange=EXCHANGE, queue=QUEUE, routing_key=key)

            def callback(ch, method, properties, body):
                try:
                    data = json.loads(body)
                    notification = format_notification(data)
                    logger.info(f"[NOTIFICATION] {notification}")
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                except Exception as e:
                    logger.error(f"Error processing notification: {e}")
                    ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

            channel.basic_consume(queue=QUEUE, on_message_callback=callback)
            logger.info(f"Notification consumer started - listening on queue '{QUEUE}'")
            channel.start_consuming()
        except Exception as e:
            logger.warning(f"RabbitMQ connect attempt {attempt + 1}/{max_retries}: {e}")
            time.sleep(3)
    logger.error("Failed to connect to RabbitMQ after maximum retries")
