import logging
from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.jwt_validator import get_current_user
from app.schemas import (
    LeaveBalanceResponse, LeaveApplyRequest, LeaveRequestResponse,
    LeaveReviewRequest, PaginatedLeaveResponse,
)
from app import services

logger = logging.getLogger("leave-service")

router = APIRouter(tags=["Leave Management"])


# --- Leave Balance ---
@router.get("/api/balance", response_model=list[LeaveBalanceResponse])
def get_my_balance(request: Request, year: Optional[int] = None, db: Session = Depends(get_db)):
    user = get_current_user(request)
    return services.get_leave_balances(db, user["user_id"], year)


@router.get("/api/balance/{employee_id}", response_model=list[LeaveBalanceResponse])
def get_employee_balance(employee_id: str, request: Request, year: Optional[int] = None, db: Session = Depends(get_db)):
    user = get_current_user(request)
    if user["role"] != "manager" and user["user_id"] != employee_id:
        raise HTTPException(status_code=403, detail="Access denied")
    return services.get_leave_balances(db, employee_id, year)


# --- Apply Leave ---
@router.post("/api/leaves/apply", response_model=LeaveRequestResponse, status_code=201)
def apply_leave(data: LeaveApplyRequest, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request)
    if user["role"] != "employee":
        raise HTTPException(status_code=403, detail="Only employees can apply for leave")
    try:
        leave = services.apply_leave(db, user["user_id"], data.model_dump())
        logger.info(f"Leave applied by {user['user_id']}: {leave.id}")
        return leave
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# --- Manager: View Team Requests ---
@router.get("/api/leaves/team", response_model=list[LeaveRequestResponse])
def get_team_requests(
    request: Request,
    status: Optional[str] = None,
    employee_id: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    user = get_current_user(request)
    if user["role"] != "manager":
        raise HTTPException(status_code=403, detail="Only managers can view team requests")
    return services.get_team_leave_requests(db, user["user_id"], status, employee_id, start_date, end_date)


# --- Manager: Approve/Reject ---
@router.put("/api/leaves/{leave_id}/review", response_model=LeaveRequestResponse)
def review_leave(leave_id: str, data: LeaveReviewRequest, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request)
    if user["role"] != "manager":
        raise HTTPException(status_code=403, detail="Only managers can review leave requests")
    try:
        leave = services.review_leave(db, leave_id, user["user_id"], data.action, data.comments)
        logger.info(f"Leave {leave_id} {data.action}d by manager {user['user_id']}")
        return leave
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


# --- Employee: Leave History ---
@router.get("/api/leaves/history", response_model=PaginatedLeaveResponse)
def get_leave_history(
    request: Request,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    user = get_current_user(request)
    items, total, pg, ps, tp = services.get_leave_history(db, user["user_id"], status, page, page_size)
    return PaginatedLeaveResponse(items=items, total=total, page=pg, page_size=ps, total_pages=tp)


# --- Cancel Leave (Employee) ---
@router.put("/api/leaves/{leave_id}/cancel", response_model=LeaveRequestResponse)
def cancel_leave(leave_id: str, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request)
    from app.models import LeaveRequest as LR, LeaveStatus, LeaveBalance
    from sqlalchemy import and_

    leave = db.query(LR).filter(LR.id == leave_id).first()
    if not leave:
        raise HTTPException(status_code=404, detail="Leave request not found")
    if leave.employee_id != user["user_id"]:
        raise HTTPException(status_code=403, detail="You can only cancel your own leave requests")
    if leave.status not in (LeaveStatus.PENDING, LeaveStatus.APPROVED):
        raise HTTPException(status_code=400, detail=f"Cannot cancel a leave that is '{leave.status.value}'")

    # If was approved, restore balance
    if leave.status == LeaveStatus.APPROVED:
        balance = db.query(LeaveBalance).filter(
            and_(
                LeaveBalance.user_id == leave.employee_id,
                LeaveBalance.leave_type == leave.leave_type,
                LeaveBalance.year == leave.start_date.year,
            )
        ).first()
        if balance:
            balance.used -= leave.num_days
            balance.remaining += leave.num_days

    leave.status = LeaveStatus.CANCELLED
    db.commit()
    db.refresh(leave)

    from app.rabbitmq_publisher import publish_notification
    publish_notification("leave.cancelled", {
        "event": "leave_cancelled",
        "leave_id": leave.id,
        "employee_id": leave.employee_id,
    })

    return leave
