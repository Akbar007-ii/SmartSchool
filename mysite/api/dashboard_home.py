"""Башкы бет бир суроо менен.

Мурда башкы бет бир нече суроо жөнөтчү (көрсөткүчтөр, рейтинг, жарыялар, окуялар,
окула элек билдирүүлөрдүн саны). Жай интернетте ар бир суроо өзүнчө убакыт алат,
ошондуктан алардын жалпы бөлүгү бул жерде бир жоопко чогултулат. Ар бир бөлүк
мурдагы endpoint'тердин так ошол функциясы менен эсептелет — жооптун түзүлүшү бирдей.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from mysite.api.announcements import list_announcements
from mysite.api.notifications import list_notifications, unread_count
from mysite.api.public import dashboard_stats
from mysite.api.ratings import school_rating
from mysite.db.database import get_db
from mysite.db.models import Users
from mysite.security.permissions import get_current_user

router = APIRouter(tags=["Portal"])


@router.get("/dashboard/home")
def dashboard_home(
    rating_limit: int = Query(default=5, ge=1, le=100),
    announcements_limit: int = Query(default=3, ge=1, le=20),
    events_limit: int = Query(default=5, ge=1, le=50),
    current_user: Users = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.school_id is None:
        raise HTTPException(status_code=400, detail="Бул бет мектептин колдонуучулары үчүн")
    return {
        "stats": dashboard_stats(current_user=current_user, db=db),
        "rating": school_rating(limit=rating_limit, current_user=current_user, db=db),
        "announcements": list_announcements(limit=announcements_limit, offset=0, current_user=current_user, db=db),
        "notifications": list_notifications(unread_only=False, limit=events_limit, current_user=current_user, db=db),
        "unread": unread_count(current_user=current_user, db=db),
    }
