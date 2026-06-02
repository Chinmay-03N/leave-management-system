import json
import logging
from sqlalchemy.orm import Session
import bcrypt
from app.models import User, RoleEnum
from app.schemas import UserRegister
import pika
from app.config import RABBITMQ_HOST, RABBITMQ_PORT, RABBITMQ_USER, RABBITMQ_PASS

logger = logging.getLogger("auth-service")



def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


def get_user_by_email(db: Session, email: str) -> User:
    return db.query(User).filter(User.email == email).first()


def get_user_by_id(db: Session, user_id: str) -> User:
    return db.query(User).filter(User.id == user_id).first()


def create_user(db: Session, data: UserRegister) -> User:
    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        role=RoleEnum(data.role),
        manager_id=data.manager_id,
        department=data.department,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Publish event so leave-service can initialise balances
    publish_user_created_event(user)
    return user


def get_team_members(db: Session, manager_id: str):
    return db.query(User).filter(User.manager_id == manager_id).all()


def publish_user_created_event(user: User):
    try:
        credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
        connection = pika.BlockingConnection(
            pika.ConnectionParameters(host=RABBITMQ_HOST, port=RABBITMQ_PORT, credentials=credentials)
        )
        channel = connection.channel()
        channel.exchange_declare(exchange="leave_events", exchange_type="topic", durable=True)

        message = json.dumps({
            "event": "user_created",
            "user_id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role.value,
        })
        channel.basic_publish(exchange="leave_events", routing_key="user.created", body=message)
        connection.close()
        logger.info(f"Published user_created event for {user.email}")
    except Exception as e:
        logger.error(f"Failed to publish user_created event: {e}")
