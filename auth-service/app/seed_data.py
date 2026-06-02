import logging
from sqlalchemy.orm import Session
from app.models import User, RoleEnum
from app.services import hash_password

logger = logging.getLogger("auth-service")

SEED_USERS = [
    {
        "id": "mgr-001",
        "email": "manager1@company.com",
        "password_hash": hash_password("Manager@123"),
        "full_name": "Rajesh Kumar",
        "role": RoleEnum.MANAGER,
        "manager_id": None,
        "department": "Engineering",
    },
    {
        "id": "mgr-002",
        "email": "manager2@company.com",
        "password_hash": hash_password("Manager@123"),
        "full_name": "Priya Sharma",
        "role": RoleEnum.MANAGER,
        "manager_id": None,
        "department": "Product",
    },
    {
        "id": "emp-001",
        "email": "employee1@company.com",
        "password_hash": hash_password("Employee@123"),
        "full_name": "Amit Patel",
        "role": RoleEnum.EMPLOYEE,
        "manager_id": "mgr-001",
        "department": "Engineering",
    },
    {
        "id": "emp-002",
        "email": "employee2@company.com",
        "password_hash": hash_password("Employee@123"),
        "full_name": "Sneha Reddy",
        "role": RoleEnum.EMPLOYEE,
        "manager_id": "mgr-001",
        "department": "Engineering",
    },
    {
        "id": "emp-003",
        "email": "employee3@company.com",
        "password_hash": hash_password("Employee@123"),
        "full_name": "Vikram Singh",
        "role": RoleEnum.EMPLOYEE,
        "manager_id": "mgr-002",
        "department": "Product",
    },
]


def seed_users(db: Session):
    existing = db.query(User).count()
    if existing > 0:
        logger.info(f"Database already has {existing} users - skipping seed.")
        return

    for u in SEED_USERS:
        db.add(User(**u))
    db.commit()
    logger.info(f"Seeded {len(SEED_USERS)} users into the database.")
