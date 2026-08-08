import httpx
from datetime import datetime, timezone
from sqlmodel import Session
from fastapi import logger
from app.models.order import Order, OrderStatus
from app.models.cart import CartItem
from app.config import settings
from app.core.events import order_event_manager
from app.services.order import release_pending_order_reservation
from app.services.cart import get_or_create_cart


def _as_aware_utc(dt: datetime | None) -> datetime | None:
    """
    Postgres TIMESTAMP WITHOUT TIME ZONE columns strip tzinfo on read, even
    though we always write UTC-aware datetimes. This re-attaches UTC so
    naive values read back from the DB can be safely compared against
    timezone-aware datetimes like datetime.now(timezone.utc).
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


async def reconcile_pending_orders(session_factory):
    """
    Scans for stuck PENDING orders and verifies their actual state with Paystack.
    Forces database sync and releases abandoned carts if payments failed.
    Also expires orders that have blown past their payment window regardless
    of what Paystack reports (or if no reference was ever generated).
    """
    with session_factory() as session:
        stuck_orders = session.query(Order).filter(Order.status == OrderStatus.PENDING).all()

        if not stuck_orders:
            print("Reconciliation check: No stuck pending orders found.")
            return

        headers = {"Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}"}
        now = datetime.now(timezone.utc)

        async with httpx.AsyncClient() as client:
            for order in stuck_orders:

                # --- EXPIRY CHECK FIRST ---
                expires_at = _as_aware_utc(order.payment_expires_at)
                if expires_at and expires_at < now:
                    released_order = release_pending_order_reservation(
                        session, order_id=order.id, next_status=OrderStatus.EXPIRED
                    )
                    if released_order:
                        print(f"Reconciliation: Order #{order.id} expired (payment window elapsed). Stock released.")
                        await order_event_manager.notify(order.id, "EXPIRED")
                    continue

                if not order.paystack_reference:
                    continue

                url = f"https://api.paystack.co/transaction/verify/{order.paystack_reference}"

                try:
                    response = await client.get(url, headers=headers, timeout=5.0)
                    if response.status_code == 200:
                        res_data = response.json()
                        paystack_status = res_data.get("data", {}).get("status")

                        if paystack_status == "success":
                            order.status = OrderStatus.PAID
                            session.add(order)
                            session.commit()

                            cart = get_or_create_cart(session, order.user_id)
                            session.query(CartItem).filter(CartItem.cart_id == cart.id).delete()
                            session.commit()
                            print(f"Reconciliation: Recovered successful order #{order.id} and cleared cart.")

                            await order_event_manager.notify(order.id, "PAID")

                        elif paystack_status in ["failed", "abandoned"]:
                            released_order = release_pending_order_reservation(
                                session, order_id=order.id, next_status=OrderStatus.FAILED
                            )
                            if released_order:
                                print(f"Reconciliation: Closed failed transaction for order #{order.id}.")
                                await order_event_manager.notify(order.id, "FAILED")

                except httpx.RequestError as exc:
                    print(f"Reconciliation link failed for order #{order.id}: {exc}")