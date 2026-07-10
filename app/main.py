from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.models.user import User
from app.api.auth import router as auth_router
from app.api.products import router as product_router
from app.api.cart import router as cart_router
from app.api.order import router as order_router

from app.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  
    yield  

app = FastAPI(
    title="DEEMACHIZ BEDDINGS API",
    description="API for DEEMACHIZ BEDDINGS",
    version="1.0.0",
    lifespan=lifespan

)

app.include_router(auth_router)
app.include_router(product_router)
app.include_router(cart_router)
app.include_router(order_router)


@app.get("/")
async def read_root():
    return {"message": "Welcome to DEEMACHIZ BEDDINGS API. Sleep in Style, Wake in Luxury!"}
