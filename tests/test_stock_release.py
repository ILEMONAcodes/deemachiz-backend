"""
Covers the four stock-release paths that release_pending_order_reservation()
must be wired into, plus the reconciliation expiry sweep and the
cart_id == user_id bug fix.

Run with: pytest tests/test_stock_release.py -v
"""
import asyncio
import hashlib
import hmac
import json

import pytest
from sqlmodel import Session

import app.services.reconciliation as reconciliation_module
from app.config import settings
from app.models.order import OrderStatus
from app.services.reconciliation import reconcile_pending_orders

from tests.conftest import (
    engine,
    make_user,
    make_product,
    make_pending_order,
    auth_headers,
)


# ---------------------------------------------------------------------------
# 1. Cancel order (user-facing endpoint)
# ---------------------------------------------------------------------------

def test_cancel_order_restores_stock(client, session):
    user = make_user(session)
    product = make_product(session, stock=10)
    order = make_pending_order(session, user_id=user.id, product=product, quantity=3)

    assert product.stock_quantity == 7  # sanity check on the fixture itself

    resp = client.post(f"/orders/{order.id}/cancel", headers=auth_headers(user))

    assert resp.status_code == 200
    assert resp.json()["status"] == OrderStatus.CANCELLED.value

    session.refresh(product)
    assert product.stock_quantity == 10  # fully restored


def test_cancel_order_twice_is_blocked_and_stock_not_double_restored(client, session):
    user = make_user(session)
    product = make_product(session, stock=10)
    order = make_pending_order(session, user_id=user.id, product=product, quantity=3)

    first = client.post(f"/orders/{order.id}/cancel", headers=auth_headers(user))
    assert first.status_code == 200

    second = client.post(f"/orders/{order.id}/cancel", headers=auth_headers(user))
    assert second.status_code == 400

    session.refresh(product)
    assert product.stock_quantity == 10  # not incremented a second time


def test_cancel_order_wrong_user_is_forbidden(client, session):
    owner = make_user(session, email="owner@example.com")
    intruder = make_user(session, email="intruder@example.com")
    product = make_product(session, stock=10)
    order = make_pending_order(session, user_id=owner.id, product=product, quantity=3)

    resp = client.post(f"/orders/{order.id}/cancel", headers=auth_headers(intruder))

    assert resp.status_code == 403
    session.refresh(product)
    assert product.stock_quantity == 7  # untouched


# ---------------------------------------------------------------------------
# 2. Admin PATCH /orders/{id}/status
# ---------------------------------------------------------------------------

def test_admin_marks_pending_order_failed_restores_stock(client, session):
    admin = make_user(session, email="admin@example.com", role="admin")
    buyer = make_user(session, email="buyer2@example.com")
    product = make_product(session, stock=10)
    order = make_pending_order(session, user_id=buyer.id, product=product, quantity=4)

    resp = client.patch(
        f"/orders/{order.id}/status",
        json={"status": "failed"},
        headers=auth_headers(admin),
    )

    assert resp.status_code == 200
    assert resp.json()["status"] == OrderStatus.FAILED.value

    session.refresh(product)
    assert product.stock_quantity == 10


def test_admin_cannot_release_a_non_pending_order(client, session):
    """Guard added alongside the fix: FAILED/CANCELLED/EXPIRED can only be
    reached from PENDING through this endpoint, since release logic assumes
    stock was reserved and not yet consumed/shipped."""
    admin = make_user(session, email="admin2@example.com", role="admin")
    buyer = make_user(session, email="buyer3@example.com")
    product = make_product(session, stock=10)
    order = make_pending_order(session, user_id=buyer.id, product=product, quantity=2)

    # Move it to PAID first (normal pipeline transition, not a release state)
    paid_resp = client.patch(
        f"/orders/{order.id}/status",
        json={"status": "paid"},
        headers=auth_headers(admin),
    )
    assert paid_resp.status_code == 200

    # Now try to "cancel" a PAID order via this endpoint -> should be rejected
    cancel_resp = client.patch(
        f"/orders/{order.id}/status",
        json={"status": "cancelled"},
        headers=auth_headers(admin),
    )
    assert cancel_resp.status_code == 400

    session.refresh(product)
    assert product.stock_quantity == 8  # unchanged by the rejected transition


def test_admin_normal_pipeline_transition_does_not_touch_stock(client, session):
    admin = make_user(session, email="admin3@example.com", role="admin")
    buyer = make_user(session, email="buyer4@example.com")
    product = make_product(session, stock=10)
    order = make_pending_order(session, user_id=buyer.id, product=product, quantity=2)

    client.patch(f"/orders/{order.id}/status", json={"status": "paid"}, headers=auth_headers(admin))
    resp = client.patch(f"/orders/{order.id}/status", json={"status": "processing"}, headers=auth_headers(admin))

    assert resp.status_code == 200
    session.refresh(product)
    assert product.stock_quantity == 8  # still reserved, not shipped/cancelled


# ---------------------------------------------------------------------------
# 3. Paystack webhook - charge.failed
# ---------------------------------------------------------------------------

def _signed_webhook_request(client, payload: dict):
    body_bytes = json.dumps(payload).encode("utf-8")
    signature = hmac.new(
        bytes(settings.PAYSTACK_SECRET_KEY, "utf-8"),
        msg=body_bytes,
        digestmod=hashlib.sha512,
    ).hexdigest()
    return client.post(
        "/orders/webhooks/paystack",
        content=body_bytes,
        headers={"x-paystack-signature": signature, "Content-Type": "application/json"},
    )


def test_webhook_charge_failed_restores_stock(client, session):
    user = make_user(session)
    product = make_product(session, stock=10)
    order = make_pending_order(session, user_id=user.id, product=product, quantity=5)

    payload = {
        "event": "charge.failed",
        "data": {"reference": order.paystack_reference, "metadata": {"order_id": order.id}},
    }
    resp = _signed_webhook_request(client, payload)

    assert resp.status_code == 200
    assert resp.json()["status"] == "success"

    session.refresh(order)
    session.refresh(product)
    assert order.status == OrderStatus.FAILED
    assert product.stock_quantity == 10


def test_webhook_rejects_bad_signature(client, session):
    user = make_user(session)
    product = make_product(session, stock=10)
    order = make_pending_order(session, user_id=user.id, product=product, quantity=5)

    resp = client.post(
        "/orders/webhooks/paystack",
        content=json.dumps({"event": "charge.failed", "data": {}}).encode(),
        headers={"x-paystack-signature": "not-a-real-signature"},
    )
    assert resp.status_code == 401

    session.refresh(product)
    assert product.stock_quantity == 5  # untouched, order never processed


def test_webhook_charge_success_marks_paid_and_does_not_restore_stock(client, session):
    user = make_user(session)
    product = make_product(session, stock=10)
    order = make_pending_order(session, user_id=user.id, product=product, quantity=5)

    payload = {
        "event": "charge.success",
        "data": {
            "reference": order.paystack_reference,
            "amount": int(order.total_amount * 100),  # must match for the amount-verification check to pass
            "metadata": {"order_id": order.id},
        },
    }
    resp = _signed_webhook_request(client, payload)

    assert resp.status_code == 200
    session.refresh(order)
    session.refresh(product)
    assert order.status == OrderStatus.PAID
    assert product.stock_quantity == 5  # correctly NOT restored on success


def test_webhook_charge_success_amount_mismatch_is_rejected(client, session):
    """
    If Paystack reports an amount that doesn't match the order's total,
    the order must NOT be marked PAID, even with a valid signature.
    """
    user = make_user(session)
    product = make_product(session, stock=10)
    order = make_pending_order(session, user_id=user.id, product=product, quantity=5)

    payload = {
        "event": "charge.success",
        "data": {
            "reference": order.paystack_reference,
            "amount": 100,  # deliberately wrong - way less than the real total
            "metadata": {"order_id": order.id},
        },
    }
    resp = _signed_webhook_request(client, payload)

    assert resp.status_code == 200  # Paystack still gets a 200 so it doesn't retry forever
    assert resp.json()["status"] == "error"

    session.refresh(order)
    session.refresh(product)
    assert order.status == OrderStatus.PENDING  # NOT marked paid
    assert product.stock_quantity == 5  


# ---------------------------------------------------------------------------
# 4. Reconciliation sweep (failed/abandoned + expiry + cart_id fix)
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_paystack_status(monkeypatch):
    """
    Patches httpx.AsyncClient inside app.services.reconciliation so tests
    never make a real network call. Configure per-test via the returned dict:
        mock_paystack_status["some_reference"] = "failed"
    """
    statuses: dict[str, str] = {}

    class _FakeResponse:
        def __init__(self, status_code, data):
            self.status_code = status_code
            self._data = data

        def json(self):
            return self._data

    class _FakeAsyncClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, headers=None, timeout=None):
            for ref, paystack_status in statuses.items():
                if ref in url:
                    return _FakeResponse(200, {"data": {"status": paystack_status}})
            return _FakeResponse(404, {"data": {}})

    monkeypatch.setattr(reconciliation_module.httpx, "AsyncClient", _FakeAsyncClient)
    return statuses


def _session_factory():
    return Session(engine)


def test_reconciliation_marks_failed_orders_and_restores_stock(session, mock_paystack_status):
    user = make_user(session)
    product = make_product(session, stock=10)
    order = make_pending_order(
        session, user_id=user.id, product=product, quantity=3, paystack_reference="ref_failed_1"
    )
    mock_paystack_status["ref_failed_1"] = "failed"

    asyncio.run(reconcile_pending_orders(session_factory=_session_factory))

    with Session(engine) as verify_session:
        refreshed_order = verify_session.get(type(order), order.id)
        refreshed_product = verify_session.get(type(product), product.id)
        assert refreshed_order.status == OrderStatus.FAILED
        assert refreshed_product.stock_quantity == 10


def test_reconciliation_expires_past_due_orders_without_hitting_paystack(session, mock_paystack_status):
    """Orders past payment_expires_at should be expired directly, even if
    Paystack would otherwise report 'pending' or isn't reachable at all."""
    user = make_user(session)
    product = make_product(session, stock=10)
    order = make_pending_order(
        session,
        user_id=user.id,
        product=product,
        quantity=4,
        expired=True,
        paystack_reference="ref_expired_1",
    )
    # Deliberately do NOT configure mock_paystack_status for this reference -
    # if the expiry check didn't short-circuit, the fake client would 404,
    # and the order should have expired anyway rather than being skipped.

    asyncio.run(reconcile_pending_orders(session_factory=_session_factory))

    with Session(engine) as verify_session:
        refreshed_order = verify_session.get(type(order), order.id)
        refreshed_product = verify_session.get(type(product), product.id)
        assert refreshed_order.status == OrderStatus.EXPIRED
        assert refreshed_product.stock_quantity == 10


def test_reconciliation_expires_orders_with_no_paystack_reference(session, mock_paystack_status):
    """Covers checkout_cart succeeding but the Paystack init call failing
    right after, leaving an order with no reference at all."""
    user = make_user(session)
    product = make_product(session, stock=10)
    order = make_pending_order(
        session,
        user_id=user.id,
        product=product,
        quantity=2,
        expired=True,
        paystack_reference=None,
    )

    asyncio.run(reconcile_pending_orders(session_factory=_session_factory))

    with Session(engine) as verify_session:
        refreshed_order = verify_session.get(type(order), order.id)
        refreshed_product = verify_session.get(type(product), product.id)
        assert refreshed_order.status == OrderStatus.EXPIRED
        assert refreshed_product.stock_quantity == 10


def test_reconciliation_clears_cart_when_cart_id_differs_from_user_id(session, mock_paystack_status):
    """
    Regression test for the `cart_id == user_id` bug. Deliberately creates a
    Cart whose id does NOT match the user's id, which is what real Postgres
    auto-increment ids will produce (the original test only passed because it
    coincidentally seeded cart.id == user.id == 101).
    """
    from app.models.cart import Cart, CartItem

    user = make_user(session)  # user.id is whatever Postgres assigns, e.g. 1
    # Force a cart id gap so cart.id != user.id
    filler_user = make_user(session, email="filler@example.com")
    cart = Cart(user_id=user.id)
    session.add(cart)
    session.commit()
    session.refresh(cart)

    product = make_product(session, stock=10)
    cart_item = CartItem(cart_id=cart.id, product_id=product.id, quantity=1)
    session.add(cart_item)
    session.commit()

    order = make_pending_order(
        session, user_id=user.id, product=product, quantity=2, paystack_reference="ref_paid_cartfix"
    )
    mock_paystack_status["ref_paid_cartfix"] = "success"

    asyncio.run(reconcile_pending_orders(session_factory=_session_factory))

    with Session(engine) as verify_session:
        from sqlmodel import select

        refreshed_order = verify_session.get(type(order), order.id)
        assert refreshed_order.status == OrderStatus.PAID

        remaining_items = verify_session.exec(
            select(CartItem).where(CartItem.cart_id == cart.id)
        ).all()
        assert len(remaining_items) == 0  # cart correctly cleared despite cart.id != user.id