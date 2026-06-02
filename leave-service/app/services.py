import logging
from datetime import date, datetime, timezone
from sqlalchemy.orm import Session
from sqlalchemy import and_
from app.models import LeaveBalance, LeaveRequest, LeaveType, LeaveStatus
from app.config import DEFAULT_LEAVE_ALLOCATION
from app.rabbitmq_publisher import publish_notification

logger = logging.getLogger("leave-service")


# --- Leave Balance ---
def initialise_leave_balances(db: Session, user_id: str, year: int = None):
    if year is None:
        year = date.today().year

    existing = db.query(LeaveBalance).filter(
        LeaveBalance.user_id == user_id, LeaveBalance.year == year
    ).first()
    if existing:
        logger.info(f"Leave balances already exist for user {user_id} year {year}")
        return

    for lt, days in DEFAULT_LEAVE_ALLOCATION.items():
        bal = LeaveBalance(
            user_id=user_id,
            leave_type=LeaveType(lt),
            total_allocated=days,
            used=0,
            remaining=days,
            year=year,
        )
        db.add(bal)
    db.commit()
    logger.info(f"Initialised leave balances for user {user_id}: {DEFAULT_LEAVE_ALLOCATION}")


def get_leave_balances(db: Session, user_id: str, year: int = None):
    if year is None:
        year = date.today().year
    return db.query(LeaveBalance).filter(
        LeaveBalance.user_id == user_id, LeaveBalance.year == year
    ).all()


# --- Leave Application ---
def apply_leave(db: Session, employee_id: str, data: dict) -> LeaveRequest:
    leave_type = LeaveType(data["leave_type"])
    start_date = data["start_date"]
    end_date = data["end_date"]
    year = date.today().year

    # Validation: no past dates
    if start_date < date.today():
        raise ValueError("Start date cannot be in the past")

    # Calculate days
    num_days = (end_date - start_date).days + 1
    if num_days <= 0:
        raise ValueError("Invalid date range")

    # Check sufficient balance
    balance = db.query(LeaveBalance).filter(
        and_(
            LeaveBalance.user_id == employee_id,
            LeaveBalance.leave_type == leave_type,
            LeaveBalance.year == year,
        )
    ).first()

    if not balance:
        raise ValueError(f"No leave balance found for type '{leave_type.value}'")
    if balance.remaining < num_days:
        raise ValueError(
            f"Insufficient {leave_type.value} leave balance. "
            f"Available: {balance.remaining}, Requested: {num_days}"
        )

    # Check overlapping leaves
    overlap = db.query(LeaveRequest).filter(
        and_(
            LeaveRequest.employee_id == employee_id,
            LeaveRequest.status.in_([LeaveStatus.PENDING, LeaveStatus.APPROVED]),
            LeaveRequest.start_date <= end_date,
            LeaveRequest.end_date >= start_date,
        )
    ).first()
    if overlap:
        raise ValueError(
            f"Overlapping leave request exists (ID: {overlap.id}, "
            f"{overlap.start_date} to {overlap.end_date})"
        )

    leave_req = LeaveRequest(
        employee_id=employee_id,
        leave_type=leave_type,
        start_date=start_date,
        end_date=end_date,
        num_days=num_days,
        reason=data["reason"],
        status=LeaveStatus.PENDING,
        reporting_manager_id=data["reporting_manager_id"],
    )
    db.add(leave_req)
    db.commit()
    db.refresh(leave_req)

    # Publish notification
    publish_notification("leave.applied", {
        "event": "leave_applied",
        "leave_id": leave_req.id,
        "employee_id": employee_id,
        "manager_id": data["reporting_manager_id"],
        "leave_type": leave_type.value,
        "start_date": str(start_date),
        "end_date": str(end_date),
        "num_days": num_days,
    })

    return leave_req


# --- Manager: View Team Requests ---
def get_team_leave_requests(
    db: Session, manager_id: str, status: str = None,
    employee_id: str = None, start_date: date = None, end_date: date = None,
):
    query = db.query(LeaveRequest).filter(LeaveRequest.reporting_manager_id == manager_id)
    if status:
        query = query.filter(LeaveRequest.status == LeaveStatus(status))
    if employee_id:
        query = query.filter(LeaveRequest.employee_id == employee_id)
    if start_date:
        query = query.filter(LeaveRequest.start_date >= start_date)
    if end_date:
        query = query.filter(LeaveRequest.end_date <= end_date)
    return query.order_by(LeaveRequest.created_at.desc()).all()


# --- Manager: Approve/Reject ---
def review_leave(db: Session, leave_id: str, manager_id: str, action: str, comments: str = None):
    leave_req = db.query(LeaveRequest).filter(LeaveRequest.id == leave_id).first()
    if not leave_req:
        raise ValueError("Leave request not found")
    if leave_req.reporting_manager_id != manager_id:
        raise PermissionError("You are not the reporting manager for this request")
    if leave_req.status != LeaveStatus.PENDING:
        raise ValueError(f"Cannot review a leave that is already '{leave_req.status.value}'")

    year = leave_req.start_date.year

    if action == "approve":
        # Deduct balance
        balance = db.query(LeaveBalance).filter(
            and_(
                LeaveBalance.user_id == leave_req.employee_id,
                LeaveBalance.leave_type == leave_req.leave_type,
                LeaveBalance.year == year,
            )
        ).first()
        if not balance or balance.remaining < leave_req.num_days:
            raise ValueError("Insufficient leave balance to approve")
        balance.used += leave_req.num_days
        balance.remaining -= leave_req.num_days
        leave_req.status = LeaveStatus.APPROVED

        publish_notification("leave.approved", {
            "event": "leave_approved",
            "leave_id": leave_req.id,
            "employee_id": leave_req.employee_id,
            "manager_id": manager_id,
            "leave_type": leave_req.leave_type.value,
            "num_days": leave_req.num_days,
        })
    else:
        leave_req.status = LeaveStatus.REJECTED
        publish_notification("leave.rejected", {
            "event": "leave_rejected",
            "leave_id": leave_req.id,
            "employee_id": leave_req.employee_id,
            "manager_id": manager_id,
            "reason": comments or "No reason provided",
        })

    leave_req.reviewer_comments = comments
    leave_req.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(leave_req)
    return leave_req


# --- Leave History ---
def get_leave_history(
    db: Session, employee_id: str, status: str = None,
    page: int = 1, page_size: int = 10,
):
    query = db.query(LeaveRequest).filter(LeaveRequest.employee_id == employee_id)
    if status:
        query = query.filter(LeaveRequest.status == LeaveStatus(status))
    total = query.count()
    items = query.order_by(LeaveRequest.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    total_pages = (total + page_size - 1) // page_size
    return items, total, page, page_size, total_pages
