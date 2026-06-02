import uuid
import enum
from sqlalchemy import Column, String, Integer, Date, Enum as SAEnum, DateTime, Text, func
from app.database import Base


class LeaveType(str, enum.Enum):
    CASUAL = "casual"
    SICK = "sick"
    PRIVILEGE = "privilege"


class LeaveStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class LeaveBalance(Base):
    __tablename__ = "leave_balances"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, index=True)
    leave_type = Column(SAEnum(LeaveType), nullable=False)
    total_allocated = Column(Integer, nullable=False, default=0)
    used = Column(Integer, nullable=False, default=0)
    remaining = Column(Integer, nullable=False, default=0)
    year = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class LeaveRequest(Base):
    __tablename__ = "leave_requests"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    employee_id = Column(String, nullable=False, index=True)
    leave_type = Column(SAEnum(LeaveType), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    num_days = Column(Integer, nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(SAEnum(LeaveStatus), nullable=False, default=LeaveStatus.PENDING)
    reporting_manager_id = Column(String, nullable=False)
    reviewer_comments = Column(Text, nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
