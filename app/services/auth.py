from pwdlib import PasswordHash
import jwt
from jwt.exceptions import InvalidTokenError
from fastapi import Depends,HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from datetime import datetime, timedelta, timezone
from sqlmodel import Session, select
from app.db import get_session
from app.models.user import User
from app.schemas.user import UserCreate
from pwdlib.hashers.bcrypt import BcryptHasher
from app.schemas.user import UserCreate,UserLogin



password_hash = PasswordHash([BcryptHasher()])

def hash_password(password: str) -> str:
    return password_hash.hash(password)

#the function below is checking if this email already exist
def create_user (session: Session,user_data: UserCreate) -> User:
    statement = select(User).where(User.email == user_data.email)
    existing_user = session.exec(statement).first()

    if existing_user:
        return None  #this simply now let our router convert this to an erro message
    
    hashed = hash_password(user_data.password)

    new_user = User(  #maps the incoming Schema data to our internal DB model
        email = user_data.email,
        full_name = user_data.full_name,
        phone = user_data.phone,
        hashed_password= hashed

    )

    #now saves to postgresql

    session.add(new_user)
    session.commit()
    session.refresh(new_user)

    return new_user


def authenticate_user(session: Session, username_or_email: str, password: str) -> User | None:
    # We take the value from the 'username' form field and use it to search our DB's email column!
    statement = select(User).where(User.email == username_or_email)
    user = session.exec(statement).first()

    if not user:
        return None

    if not password_hash.verify(password, user.hashed_password):
        return None

    return user



# Security configurations
SECRET_KEY = "SUPER_SECRET_COMPLEX_KEY_CHANGE_THIS_IN_PRODUCTION"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login") 


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    #THIS NOw sets expiration time for the token

    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire})

    encoded_jwt_token = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt_token


def get_current_user(session:Session = Depends(get_session), token: str = Depends(oauth2_scheme)) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")

        if user_id is None:
            raise credentials_exception

    except InvalidTokenError:
        raise credentials_exception
    
    if not user_id.isdigit():
        raise credentials_exception

    statement = select(User).where(User.id == int(user_id))
    user = session.exec(statement).first()

    if user is None:
        raise credentials_exception

    return user


async def get_current_admin(current_user: User = Depends(get_current_user)) -> User:
    """
    Security dependency that wraps get_current_user.
    Aborts execution immediately if the authenticated user lacks administrative roles.
    """
    # Adjust this attribute checking syntax to match whatever boolean column 
    # you use on your User model (e.g., current_user.is_admin or current_user.role == "admin")
    if not getattr(current_user, "is_admin", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Administrative privileges are required to perform this operation."
        )
    return current_user



