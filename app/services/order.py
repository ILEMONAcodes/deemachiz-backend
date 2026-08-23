from fastapi import HTTPException, status
from sqlmodel import Session, select
from decimal import Decimal
from datetime import datetime, timedelta, timezone

from app.models.product import Product
from app.models.order import Order, OrderItem, OrderStatus
from app.services.cart import get_or_create_cart


PAYMENT_RESERVATION_MINUTES = 30


def checkout_cart(
    session: Session,
    user_id: int
) -> Order:
    """
    Transforms cart items into a permanent order.

    Stock is reserved atomically while the order is pending.
    """

  
    # 1. Prevent duplicate active checkout
  

    now = datetime.now(timezone.utc)

    existing_order_statement = (
        select(Order)
        .where(Order.user_id == user_id)
        .where(Order.status == OrderStatus.PENDING)
        .where(Order.payment_expires_at > now)
    )

    existing_order = session.exec(
        existing_order_statement
    ).first()

    if existing_order:
        return existing_order

  
    # 2. Get user's cart
  

    cart = get_or_create_cart(
        session,
        user_id
    )

    if not cart.items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot complete checkout. Your shopping cart is empty."
        )

  
    # 3. Calculate total and reserve stock
  

    total_amount = Decimal("0.00")

    order_items_to_create = []

    for item in sorted(
        cart.items,
        key=lambda cart_item: cart_item.product_id
    ):

        product_statement = (
            select(Product)
            .where(Product.id == item.product_id)
            .with_for_update()
        )

        product = session.exec(
            product_statement
        ).one_or_none()

        if not product:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A product in your cart is no longer available."
            )

        if not product.is_available:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"{product.name} is currently unavailable."
            )

        if item.quantity > product.stock_quantity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Insufficient stock for {product.name}."
            )

        unit_price = Decimal(str(product.price))

        item_subtotal = unit_price * item.quantity

        total_amount += item_subtotal

        order_item = OrderItem(
            product_id=product.id,
            product_name=product.name,
            price_at_purchase=unit_price,
            quantity=item.quantity,
        )

        order_items_to_create.append(
            order_item
        )

        # Reserve stock
        product.stock_quantity -= item.quantity

        session.add(product)

  
    # 4. Create order
  

    new_order = Order(
        user_id=user_id,
        total_amount=total_amount,
        status=OrderStatus.PENDING,
        payment_expires_at=(
            datetime.now(timezone.utc)
            + timedelta(
                minutes=PAYMENT_RESERVATION_MINUTES
            )
        ),
    )

    session.add(new_order)

    session.flush()

  
    # 5. Attach order items
  

    for order_item in order_items_to_create:

        order_item.order_id = new_order.id

        session.add(order_item)

  
    # 6. Commit atomically
  

    session.commit()

    session.refresh(new_order)

    return new_order


def checkout_direct(
    session: Session,
    user_id: int,
    product_id: int,
    quantity: int,
) -> Order:
    """
    Create a single-product order directly.

    This is used by the Buy Now feature.

    It does NOT modify the user's cart.
    """

  
    # 1. Validate quantity
  

    if quantity < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Quantity must be at least 1."
        )

  
    # 2. IMPORTANT:
    #
    # Do NOT return an existing pending order here.
    #
    # Buy Now must create an order for the exact product
    # the customer selected.
    #
    # Returning an existing pending cart order could cause
    # Paystack to receive the wrong order amount.
  

  
    # 3. Lock product row
  

    product_statement = (
        select(Product)
        .where(Product.id == product_id)
        .with_for_update()
    )

    product = session.exec(
        product_statement
    ).one_or_none()

  
    # 4. Product must exist
  

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found."
        )

  
    # 5. Product must be available
  

    if not product.is_available:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"{product.name} is currently unavailable."
        )

  
    # 6. Check stock
  

    if quantity > product.stock_quantity:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Insufficient stock for {product.name}. "
                f"Only {product.stock_quantity} available."
            )
        )

  
    # 7. Calculate price
  

    unit_price = Decimal(
        str(product.price)
    )

    total_amount = (
        unit_price * quantity
    )

  
    # 8. Create order
  

    new_order = Order(
        user_id=user_id,
        total_amount=total_amount,
        status=OrderStatus.PENDING,
        payment_expires_at=(
            datetime.now(timezone.utc)
            + timedelta(
                minutes=PAYMENT_RESERVATION_MINUTES
            )
        ),
    )

    session.add(new_order)

    session.flush()

  
    # 9. Create order item
  

    order_item = OrderItem(
        order_id=new_order.id,
        product_id=product.id,
        product_name=product.name,
        price_at_purchase=unit_price,
        quantity=quantity,
    )

    session.add(order_item)

  
    # 10. Reserve stock
  

    product.stock_quantity -= quantity

    session.add(product)

  
    # 11. Commit
  

    session.commit()

    session.refresh(new_order)

    return new_order


def release_pending_order_reservation(
    session: Session,
    order_id: int,
    next_status: OrderStatus,
) -> Order | None:
    """
    Return reserved inventory when a pending order
    ends without payment.
    """

  
    # 1. Lock order
  

    order_statement = (
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
    )

    order = session.exec(
        order_statement
    ).one_or_none()

    if not order:
        return None

  
    # 2. Only pending orders can be transitioned
  

    if order.status != OrderStatus.PENDING:
        return order

  
    # 3. Only these statuses can release stock
  

    if next_status not in {
        OrderStatus.FAILED,
        OrderStatus.CANCELLED,
        OrderStatus.EXPIRED,
    }:
        raise ValueError(
            "A reservation can only be released for "
            "failed, cancelled, or expired orders."
        )

  
    # 4. Restore reserved stock
  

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

        product = session.exec(
            product_statement
        ).one_or_none()

        if product:
            product.stock_quantity += item.quantity

            session.add(product)

  
    # 5. Update order status
    #
    # IMPORTANT:
    # next_status must be an OrderStatus enum.
  

    order.status = next_status

    session.add(order)

  
    # 6. Commit
  

    session.commit()

    session.refresh(order)

    return order