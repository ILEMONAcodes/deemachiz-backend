"""
Shared fixtures for the order/inventory test suite.

SETUP REQUIRED BEFORE RUNNING:
1. Create a dedicated Postgres test database (do NOT point this at your dev DB,
   since _clean_tables() wipes every relevant table before each test):

       createdb deemachiz_test_db

2. Set env vars (or rely on the defaults below), e.g. in a .env.test or exported
   in your shell:

       export DATABASE_URL=postgresql://localhost:5432/deemachiz_test_db
       export PAYSTACK_SECRET_KEY=sk_test_dummy_key_for_tests
       export JWT_SECRET_KEY=test_only_secret_do_not_use_in_prod

3. Install test deps:

       pip install pytest httpx --break-system-packages

4. Run:

       pytest tests/ -v
"""
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlmodel import SQLModel, Session, create_engine, delete
from fastapi.testclient import TestClient

# Set safe test defaults BEFORE importing app.config/app.main, since Settings()
# is instantiated at import time and will raise if these are missing.
os.environ.setdefault("DATABASE_URL", "postgresql://localhost:5432/deemachiz_test_db")
os.environ.setdefault("PAYSTACK_SECRET_KEY", "sk_test_dummy_key_for_tests")
os.environ.setdefault("JWT_SECRET_KEY", "test_only_secret_do_not_use_in_prod")

from app.main import app
from app.db import get_session
from app.models.user import User
from app.models.product import Product
from app.models.cart import Cart, CartItem
from app.models.order import Order, OrderItem, OrderStatus
from app.services.auth import create_access_token, hash_password

TEST_DATABASE_URL = os.environ["DATABASE_URL"]
engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"options": "-c timezone=utc"},
)

@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    """
    Drop and recreate all tables at the start of every test session.
    This means the test DB schema always matches your current SQLModel
    definitions exactly — no manual dropdb/createdb needed when you add
    or change a model field, and no drift between dev (Alembic-migrated)
    and test (rebuilt-from-models) schemas.
    """
    SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)
    yield

@pytest.fixture(autouse=True)
def _clean_tables():
    """Wipe all app tables before every single test so tests never leak state."""
    with Session(engine) as session:
        session.exec(delete(OrderItem))
        session.exec(delete(Order))
        session.exec(delete(CartItem))
        session.exec(delete(Cart))
        session.exec(delete(Product))
        session.exec(delete(User))
        session.commit()
    yield


@pytest.fixture
def session():
    with Session(engine) as s:
        yield s


@pytest.fixture
def client(session):
    """A TestClient wired to use the SAME db session as the test itself,
    so assertions made in the test see writes made by the API call and
    vice versa."""
    def _get_session_override():
        yield session

    app.dependency_overrides[get_session] = _get_session_override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Seed data helpers
# ---------------------------------------------------------------------------

def make_user(session, *, email="buyer@example.com", role="customer") -> User:
    user = User(
        email=email,
        full_name="Test Buyer",
        phone="08000000000",
        hashed_password=hash_password("testpass123"),
        role=role,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def make_product(session, *, name="Duvet", stock=10, price="5000.00") -> Product:
    product = Product(
        name=name,
        description="Cozy",
        price=Decimal(price),
        stock_quantity=stock,
        category="Bedding",
    )
    session.add(product)
    session.commit()
    session.refresh(product)
    return product


def make_pending_order(
    session,
    *,
    user_id,
    product,
    quantity=2,
    expired=False,
    paystack_reference="test_ref_001",
) -> Order:
    """
    Seeds a PENDING order AND decrements the product's stock to simulate
    what checkout_cart() already did at order-creation time. This lets us
    test the release path in isolation without needing a live Paystack call.
    """
    order = Order(
        user_id=user_id,
        total_amount=Decimal(product.price) * quantity,
        status=OrderStatus.PENDING,
        paystack_reference=paystack_reference,
        payment_expires_at=(
            datetime.now(timezone.utc) - timedelta(minutes=5)
            if expired
            else datetime.now(timezone.utc) + timedelta(minutes=30)
        ),
    )
    session.add(order)
    session.flush()

    item = OrderItem(
        order_id=order.id,
        product_id=product.id,
        product_name=product.name,
        price_at_purchase=product.price,
        quantity=quantity,
    )
    session.add(item)

    # Simulate the stock reservation that checkout_cart() performs
    product.stock_quantity -= quantity
    session.add(product)

    session.commit()
    session.refresh(order)
    session.refresh(product)
    return order


def auth_headers(user: User) -> dict:
    token = create_access_token(data={"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}