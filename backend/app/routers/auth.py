from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import AuditLog, User
from ..schemas import LoginIn, UserOut
from ..security import COOKIE, check_login, create_token, current_user

router = APIRouter(prefix="/api/auth", tags=["Login"])


@router.post("/login", response_model=UserOut)
def login(data: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    user = check_login(db, data.email, data.password, request.client.host if request.client else "")
    settings = get_settings()
    response.set_cookie(COOKIE, create_token(user), max_age=settings.jwt_expire_minutes * 60,
                        httponly=True, samesite="strict", secure=settings.cookie_secure)
    db.add(AuditLog(user_id=user.id, action="login"))
    db.commit()
    return user


@router.post("/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(COOKIE, httponly=True, samesite="strict", secure=get_settings().cookie_secure)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
