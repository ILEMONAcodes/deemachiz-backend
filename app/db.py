import os
from dotenv import load_dotenv
from sqlmodel import SQLModel, create_engine, Session
from app.models import User,Product, Cart, CartItem, Order, OrderItem 

load_dotenv() #this loads environmnent variables from the .env file

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL environment variable is missing")

engine = create_engine(
    DATABASE_URL,
    echo=True,
    connect_args={"options": "-c timezone=utc"},
)

def get_session():
    with Session(engine) as session:
        yield session

def init_db():
    SQLModel.metadata.create_all(engine)