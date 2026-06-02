from pydantic import BaseModel, field_validator
from typing import Optional, List
from datetime import date, datetime


class LeaveBalanceResponse(BaseModel):
    id: str
    user_id: str
    leave_type: str
    total_allocated: int
    used: int
    remaining: int
    year: int

    class Config:
        from_attributes = True


class LeaveApplyRequest(BaseModel):
    leave_type: str
    start_date: date
    end_date: date
    reason: str
    reporting_manager_id: str

    @field_validator("leave_type")
    @classmethod
    def validate_leave_type(cls, v):
        if v not in ("casual", "sick", "privilege"):
            raise ValueError("leave_type must be one of: casual, sick, privilege")
        return v

    @field_validator("end_date")
    @classmethod
    def validate_end_date(cls, v, info):
        start = info.data.get("start_date")
        if start and v < start:
            raise ValueError("end_date must be >= start_date")
        return v


class LeaveRequestResponse(BaseModel):
    id: str
    employee_id: str
    leave_type: str
    start_date: date
    end_date: date
    num_days: int
    reason: str
    status: str
    reporting_manager_id: str
    reviewer_comments: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class LeaveReviewRequest(BaseModel):
    action: str
    comments: Optional[str] = None

    @field_validator("action")
    @classmethod
    def validate_action(cls, v):
        if v not in ("approve", "reject"):
            raise ValueError("action must be 'approve' or 'reject'")
        return v


class PaginatedLeaveResponse(BaseModel):
    items: List[LeaveRequestResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
