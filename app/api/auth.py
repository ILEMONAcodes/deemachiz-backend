
from fastapi import APIRouter, Depends, HTTPException, status, Request  
from fastapi.security import OAuth2PasswordRequestForm, OAuth2PasswordBearer
from sqlmodel import Session
from datetime import timedelta
from typing import Optional, Any

from app.db import get_session
from app.services.auth import authenticate_user, create_access_token, create_user, get_current_user
from app.models.user import User
from app.schemas.user import Token, UserCreate, UserResponse
from app.core.rate_limiter import limiter

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")
router = APIRouter(prefix="/auth", tags=["Authentication"]) 

@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserResponse)
def register_user(user_data: UserCreate, session: Session = Depends(get_session)):
    new_user = create_user(session, user_data)
    
    if not new_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    return new_user

#  LOGIN ROUTE:
@router.post("/login", response_model=Token)
@limiter.limit("5/minute")
async def login_user(
    request: Request,  #  Required for slowapi to track the client's IP address
    form_data: OAuth2PasswordRequestForm = Depends(), 
    session: Session = Depends(get_session)
):
     # form_data.username holds the text '......@gmail.com'
    # hey this might sound funny but seems the oauth..
    #alllows for username in terms of validation,and my fronted dev did a thing
    # he just made an input for email no user name
    #so the codes below would be totake the email input on the frontend as username
    #at the backend, so for login the email and pw can be used for login instead of having to
    #create another sql column table for username which i think is actually possible so yhh it is still safe yhh
    """
    Secure login endpoint. Limited to 5 requests per minute per IP address 
    to mitigate brute-force credential stuffing. Takes frontend email input via form_data.username.
    """
    user = authenticate_user(
        session, 
        username_or_email=form_data.username, 
        password=form_data.password
    )
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
    access_token_expires = timedelta(minutes=30)
    access_token = create_access_token(
        data={"sub": str(user.id)}, expires_delta=access_token_expires
    )
    
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/me", response_model=UserResponse)
def read_users_me(current_user: User = Depends(get_current_user)):
    """
    Fetch the profile details of the currently authenticated user.
    """
    return current_user
