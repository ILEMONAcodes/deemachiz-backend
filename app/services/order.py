from fastapi import HTTPException, status
from sqlmodel import Session, select
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from app.models.product import Product


from app.models.order import Order, OrderItem, OrderStatus
from app.services.cart import get_or_create_cart

PAYMENT_RESERVATION_MINUTES = 30

def checkout_cart(session: Session, user_id: int) -> Order:
    """
    Transforms volatile cart items into an immutable, permanent historical order record.
    Uses atomic transaction logic to safeguard data integrity.
    """
    # 0. Guard against double-checkout: if this user already has a live
    #    PENDING order that hasn't expired yet, return it instead of
    #    creating a second one and double-reserving stock.
    now = datetime.now(timezone.utc)
    existing_order_statement = (
        select(Order)
        .where(Order.user_id == user_id)
        .where(Order.status == OrderStatus.PENDING)
        .where(Order.payment_expires_at > now)
    )
    existing_order = session.exec(existing_order_statement).first()
    if existing_order:
        return existing_order

    # 1. Fetch the user's cart session along with items
    cart = get_or_create_cart(session, user_id)
    if not cart.items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot complete checkout. Your shopping cart is empty."
        )
        
    # 2. Compute total cost and instantiate the parent Order record
    total_amount = Decimal("0.00")
    order_items_to_create = []
    
    for item in sorted(cart.items, key=lambda cart_item: cart_item.product_id):
        product_statement = (
            select(Product)
            .where(Product.id == item.product_id)
            .with_for_update()
        )
        product = session.exec(product_statement).one_or_none()
        if not product:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A product in your cart is no longer available.",
            )
            
        if not product.is_available:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"{product.name} is currently unavailable.",
        )

        if item.quantity > product.stock_quantity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Insufficient stock for {product.name}.",
            )

        item_subtotal = Decimal(str(product.price)) * item.quantity
        total_amount += item_subtotal

        order_item = OrderItem(
            product_id=product.id,
            product_name=product.name,
            price_at_purchase=Decimal(str(product.price)),
            quantity=item.quantity,
             )
        order_items_to_create.append(order_item)

        product.stock_quantity -= item.quantity
        session.add(product)
    # 4. Save the parent Order to DB
    new_order = Order(
        user_id=user_id,
        total_amount=total_amount,
        status=OrderStatus.PENDING,
        payment_expires_at=datetime.now(timezone.utc) + timedelta(
            minutes=PAYMENT_RESERVATION_MINUTES,
        ),
    )
    session.add(new_order)
    session.flush()  # Flushes to DB to generate new_order.id before saving items
    
    # 5. Attach parent order ID to snapshots and add them
    for order_item in order_items_to_create:
        order_item.order_id = new_order.id
        session.add(order_item)
        
        
    # Commit everything together atomically
    session.commit()
    session.refresh(new_order)
    
    return new_order


def release_pending_order_reservation(
    session: Session,
    order_id: int,
    next_status: OrderStatus,
) -> Order | None:
    """
    Return reserved inventory when a pending order ends without payment.
    """
    order_statement = (
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
    )
    order = session.exec(order_statement).one_or_none()

    if not order:
        return None

    if order.status != OrderStatus.PENDING:
        return order
    
    if next_status not in {
        OrderStatus.FAILED,
        OrderStatus.CANCELLED,
        OrderStatus.EXPIRED,
    }:
        raise ValueError(
            "A reservation can only be released for failed, cancelled, or expired orders."
        )

    for item in sorted(
    order.items,
    key=lambda order_item: order_item.product_id or 0,
    ):
        if item.product_id is None:
            continue

        product_statement = (
            select(Product)
            .where(Product.id == item.product_id)
            .with_for_update()
        )
        product = session.exec(product_statement).one_or_none()

        if product:
            product.stock_quantity += item.quantity
            session.add(product)

    # 4. Update the order status to the next state
    order.status = next_status
    session.add(order)
    session.commit()
    session.refresh(order)

    return order