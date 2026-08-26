from contextlib import asynccontextmanager
import asyncio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.models.user import User
from app.api.auth import router as auth_router
from app.api.products import router as product_router
from app.api.cart import router as cart_router
from app.api.order import router as order_router
from app.core.tasks import start_reconciliation_scheduler
from app.db import init_db

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from app.core.rate_limiter import limiter


background_tasks = set()

@asynccontextmanager
async def lifespan(app: FastAPI):

    # print ("initialing database tables")
    # init_db()

    task = asyncio.create_task(start_reconciliation_scheduler(interval_seconds=60))
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)
  
    yield  

    task.cancel()

app = FastAPI(
    title="DEEMACHIZ BEDDINGS API",
    description="API for DEEMACHIZ BEDDINGS",
    version="1.0.0",
    lifespan=lifespan

)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://deemachiz-frontend.vercel.app",
        "https://deemachiz-frontend-git-main-ilemonas-projects.vercel.app", 
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(product_router)
app.include_router(cart_router)
app.include_router(order_router)


@app.get("/")
async def read_root():
    return {"message": "Welcome to DEEMACHIZ BEDDINGS API. Sleep in Style, Wake in Luxury!"}