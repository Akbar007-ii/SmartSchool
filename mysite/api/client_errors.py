"""Сайттагы каталардын журналы.

Frontend браузерде болгон катаны (JavaScript катасы, бузулган бет) бул жерге жөнөтөт.
Системалык администратор аларды «Каталар» бетинен көрөт. Тышкы сервис колдонулбайт:
окуучулардын маалыматы мектептин серверинен чыкпайт.
"""
import time
from collections import defaultdict, deque
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from mysite.db.database import get_db
from mysite.db.models import ClientErrors, Users
from mysite.security.login_limit import client_ip
from mysite.security.permissions import get_current_user, require_roles

router = APIRouter(tags=["Client errors"])

optional_token = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)

# Бир IP дарегинен 10 мүнөттө 30 катадан ашпайт: бузулган бет базаны толтуруп салбашы үчүн.
REPORT_LIMIT = 30
REPORT_WINDOW_SECONDS = 600
_reports: dict[str, deque] = defaultdict(deque)


class ClientErrorReport(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    stack: Optional[str] = Field(default=None, max_length=4000)
    url: Optional[str] = Field(default=None, max_length=500)


def _too_many_reports(ip: str) -> bool:
    now = time.monotonic()
    recent = _reports[ip]
    while recent and now - recent[0] > REPORT_WINDOW_SECONDS:
        recent.popleft()
    if len(recent) >= REPORT_LIMIT:
        return True
    recent.append(now)
    return False


def _optional_user(token: Optional[str], db: Session) -> Optional[Users]:
    """Кирген колдонуучу болсо — аны, болбосо None (ката кирүү бетинде да болушу мүмкүн)."""
    if not token:
        return None
    try:
        return get_current_user(token=token, db=db)
    except HTTPException:
        return None


@router.post("/client-errors", status_code=204)
def report_client_error(
    data: ClientErrorReport,
    request: Request,
    token: Optional[str] = Depends(optional_token),
    db: Session = Depends(get_db),
):
    if _too_many_reports(client_ip(request)):
        return
    user = _optional_user(token, db)
    db.add(
        ClientErrors(
            user_id=user.id if user else None,
            message=data.message.strip()[:500],
            stack=data.stack,
            url=data.url,
            user_agent=(request.headers.get("user-agent") or "")[:300],
        )
    )
    db.commit()


@router.get("/system/client-errors")
def list_client_errors(
    limit: int = 100,
    _: Users = Depends(require_roles("SYSTEM_ADMIN")),
    db: Session = Depends(get_db),
):
    limit = max(1, min(limit, 500))
    rows = (
        db.query(ClientErrors, Users.full_name, Users.role)
        .outerjoin(Users, Users.id == ClientErrors.user_id)
        .order_by(ClientErrors.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": error.id,
            "message": error.message,
            "stack": error.stack,
            "url": error.url,
            "user_agent": error.user_agent,
            "user_name": full_name,
            "user_role": role,
            "created_at": error.created_at,
        }
        for error, full_name, role in rows
    ]
