import secrets
import string

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from mysite.db.schema import StudentUpdate
from mysite.services.accounts import change_email, new_parent_code, send_welcome_email
from mysite.services.school import ensure_can_view_student

from mysite.db.database import get_db
from mysite.db.models import (
    Users,
    Classes,
    StudentEnrollments
)
from mysite.db.schema import StudentCreate
from mysite.security.permissions import (
    get_current_user,
    require_roles
)
from mysite.security.hashing import hash_password
from mysite.services.passwords import encrypt_temp_password, set_temp_password

router = APIRouter(
    prefix="/students",
    tags=["Students"]
)


# 1. Мектептеги бардык окуучулар
@router.get("/")
def get_students(
    current_user: Users = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    students = db.query(Users).filter(
        Users.school_id == current_user.school_id,
        Users.role == "STUDENT"
    ).order_by(Users.full_name).all()

    result = []

    for student in students:
        enrollment = db.query(StudentEnrollments).filter(
            StudentEnrollments.student_id == student.id,
            StudentEnrollments.status == "ACTIVE"
        ).first()

        result.append({
            "id": student.id,
            "email": student.email,
            "full_name": student.full_name,
            "class_id": enrollment.class_id if enrollment else None,
            "is_active": student.is_active
        })

    return result


# 2. Белгилүү класстын окуучулары
@router.get("/class/{class_id}")
def get_class_students(
    class_id: int,
    # Тизмеде окуучулардын почталары бар — окуучуларга жана ата-энелерге жабык
    current_user: Users = Depends(require_roles("DIRECTOR", "DEPUTY", "TEACHER", "CLASS_TEACHER")),
    db: Session = Depends(get_db)
):
    school_class = db.query(Classes).filter(
        Classes.id == class_id,
        Classes.school_id == current_user.school_id
    ).first()

    if not school_class:
        raise HTTPException(
            status_code=404,
            detail="Класс табылган жок"
        )

    enrollments = db.query(StudentEnrollments).filter(
        StudentEnrollments.class_id == class_id,
        StudentEnrollments.academic_year == school_class.academic_year,
        StudentEnrollments.status == "ACTIVE"
    ).all()

    result = []

    for enrollment in enrollments:
        student = db.query(Users).filter(
            Users.id == enrollment.student_id,
            Users.school_id == current_user.school_id,
            Users.role == "STUDENT"
        ).first()

        if student and student.is_active:
            result.append({
                "id": student.id,
                "email": student.email,
                "full_name": student.full_name,
                "class_id": class_id,
                "academic_year": enrollment.academic_year
            })

    return result


# 3. Бир окуучунун маалыматы
@router.get("/{student_id}")
def get_student(
    student_id: int,
    current_user: Users = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    student = db.query(Users).filter(
        Users.id == student_id,
        Users.school_id == current_user.school_id,
        Users.role == "STUDENT"
    ).first()

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Окуучу табылган жок"
        )

    ensure_can_view_student(db, current_user, student)

    enrollments = db.query(StudentEnrollments).filter(
        StudentEnrollments.student_id == student.id
    ).order_by(StudentEnrollments.academic_year).all()

    return {
        "id": student.id,
        "email": student.email,
        "full_name": student.full_name,
        "is_active": student.is_active,
        "enrollments": [
            {
                "class_id": item.class_id,
                "academic_year": item.academic_year,
                "status": item.status
            }
            for item in enrollments
        ]
    }


# 4. Окуучуну активсиз кылуу
@router.delete("/{student_id}")
def deactivate_student(
    student_id: int,
    current_user: Users = Depends(
        require_roles("DIRECTOR", "DEPUTY")
    ),
    db: Session = Depends(get_db)
):
    student = db.query(Users).filter(
        Users.id == student_id,
        Users.school_id == current_user.school_id,
        Users.role == "STUDENT"
    ).first()

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Окуучу табылган жок"
        )

    student.is_active = False

    db.commit()

    return {
        "message": "Окуучу активсиз кылынды",
        "student_id": student.id
    }


# 5. Бир окуучуну каттоо
@router.post("/")
def create_student(
    data: StudentCreate,
    current_user: Users = Depends(
        require_roles("DIRECTOR", "DEPUTY")
    ),
    db: Session = Depends(get_db)
):
    # Почта мурда катталганбы?
    existing = db.query(Users).filter(
        Users.email == data.email
    ).first()

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Бул почта мурда катталган"
        )

    # Классты текшерүү
    school_class = db.query(Classes).filter(
        Classes.id == data.class_id,
        Classes.school_id == current_user.school_id
    ).first()

    if not school_class:
        raise HTTPException(
            status_code=404,
            detail="Класс табылган жок"
        )

    # Убактылуу сыр сөз
    alphabet = string.ascii_letters + string.digits
    password = ''.join(
        secrets.choice(alphabet)
        for _ in range(10)
    )

    try:
        student = Users(
            email=data.email,
            full_name=data.full_name.strip(),
            role="STUDENT",
            hashed_password=hash_password(password),
            temp_password_encrypted=encrypt_temp_password(password),
            is_temp_password=True,
            parent_code=new_parent_code(db),
            school_id=current_user.school_id,
            is_active=True
        )

        db.add(student)
        db.flush()

        enrollment = StudentEnrollments(
            student_id=student.id,
            class_id=school_class.id,
            academic_year=school_class.academic_year,
            status="ACTIVE"
        )

        db.add(enrollment)
        db.commit()
        db.refresh(student)
        send_welcome_email(student.email, student.full_name, password)

        return {
            "message": "Окуучу ийгиликтүү катталды",
            "id": student.id,
            "email": student.email,
            "full_name": student.full_name,
            "role": student.role,
            "class_id": school_class.id,
            "academic_year": school_class.academic_year,
            "temporary_password": password
        }

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Окуучуну каттоодо ката кетти"
        )


# 6. Окуучунун маалыматтарын өзгөртүү
@router.put("/{student_id}")
def update_student(
    student_id: int,
    data: StudentUpdate,
    current_user: Users = Depends(
        require_roles("DIRECTOR", "DEPUTY")
    ),
    db: Session = Depends(get_db)
):
    student = db.query(Users).filter(
        Users.id == student_id,
        Users.school_id == current_user.school_id,
        Users.role == "STUDENT"
    ).first()

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Окуучу табылган жок"
        )

    update_data = data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="Өзгөртүү үчүн маалымат берилген жок"
        )

    if "full_name" in update_data:
        if update_data["full_name"] is None:
            raise HTTPException(
                status_code=400,
                detail="Аты-жөнү бош болбошу керек"
            )

        student.full_name = update_data["full_name"].strip()

    if update_data.get("email"):
        change_email(db, student, update_data["email"])


    try:
        db.commit()
        db.refresh(student)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Маалыматты өзгөртүүдө ката кетти"
        )

    return {
        "message": "Окуучунун маалыматы жаңыртылды",
        "id": student.id,
        "email": student.email,
        "full_name": student.full_name,
    }


# 7. Окуучунун толук окуу тарыхын көрүү
@router.get("/{student_id}/history")
def get_student_history(
    student_id: int,
    current_user: Users = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    student = db.query(Users).filter(
        Users.id == student_id,
        Users.school_id == current_user.school_id,
        Users.role == "STUDENT"
    ).first()

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Окуучу табылган жок"
        )

    ensure_can_view_student(db, current_user, student)

    enrollments = db.query(
        StudentEnrollments
    ).join(
        Classes,
        Classes.id == StudentEnrollments.class_id
    ).filter(
        StudentEnrollments.student_id == student.id,
        Classes.school_id == current_user.school_id
    ).order_by(
        StudentEnrollments.academic_year
    ).all()

    history = []

    for enrollment in enrollments:
        school_class = db.query(Classes).filter(
            Classes.id == enrollment.class_id
        ).first()

        history.append({
            "academic_year": enrollment.academic_year,
            "class_id": enrollment.class_id,
            "class_name": (
                f"{school_class.grade_number}-"
                f"{school_class.letter}"
            ),
            "status": enrollment.status
        })

    return {
        "student_id": student.id,
        "full_name": student.full_name,
        "history": history
    }




# =====================================================
# Бир нече окуучу менен бир аракет (тизмеден белгилеп)
# =====================================================

class BulkStudents(BaseModel):
    student_ids: list[int] = Field(min_length=1, max_length=500)


class BulkMove(BulkStudents):
    class_id: int


def _school_students(db: Session, school_id: int, student_ids: list[int]) -> list[Users]:
    students = db.query(Users).filter(
        Users.id.in_(set(student_ids)),
        Users.school_id == school_id,
        Users.role == "STUDENT",
    ).all()
    if len(students) != len(set(student_ids)):
        raise HTTPException(status_code=404, detail="Айрым окуучулар табылган жок")
    return students


@router.post("/bulk/move")
def bulk_move_students(
    data: BulkMove,
    current_user: Users = Depends(require_roles("DIRECTOR", "DEPUTY")),
    db: Session = Depends(get_db),
):
    """Белгиленген окуучуларды ошол эле окуу жылынын башка классына которуу."""
    target = db.query(Classes).filter(
        Classes.id == data.class_id,
        Classes.school_id == current_user.school_id,
    ).first()
    if target is None:
        raise HTTPException(status_code=404, detail="Класс табылган жок")

    students = _school_students(db, current_user.school_id, data.student_ids)
    moved = 0
    for student in students:
        enrollment = db.query(StudentEnrollments).filter(
            StudentEnrollments.student_id == student.id,
            StudentEnrollments.academic_year == target.academic_year,
            StudentEnrollments.status == "ACTIVE",
        ).first()
        if enrollment is None:
            raise HTTPException(
                status_code=400,
                detail=f"{student.full_name} {target.academic_year} окуу жылында окубайт",
            )
        if enrollment.class_id != target.id:
            enrollment.class_id = target.id
            moved += 1

    db.commit()
    return {"message": "Окуучулар которулду", "moved": moved}


@router.post("/bulk/deactivate")
def bulk_deactivate_students(
    data: BulkStudents,
    current_user: Users = Depends(require_roles("DIRECTOR", "DEPUTY")),
    db: Session = Depends(get_db),
):
    """Белгиленген окуучуларды активсиз кылуу (мисалы, мектептен кеткендер)."""
    students = _school_students(db, current_user.school_id, data.student_ids)
    for student in students:
        student.is_active = False
    db.commit()
    return {"message": "Окуучулар активсиз кылынды", "count": len(students)}
