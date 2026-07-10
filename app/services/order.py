from fastapi import HTTPException, status
from sqlmodel import Session
from decimal import Decimal

from app.models.order import Order, OrderItem, OrderStatus
from app.services.cart import get_or_create_cart

def checkout_cart(session: Session, user_id: int) -> Order:
    """
    Transforms volatile cart items into an immutable, permanent historical order record.
    Uses atomic transaction logic to safeguard data integrity.
    """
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
    
    for item in cart.items:
        if not item.product:
            continue  # Safety check if a product record went missing
            
        # Calculate subtotal using precise Decimal types to avoid float rounding errors
        item_subtotal = Decimal(str(item.product.price)) * item.quantity
        total_amount += item_subtotal
        
        # 3. Create historical snapshots of product attributes
        order_item = OrderItem(
            product_id=item.product_id,
            product_name=item.product.name,  # Permanent Snapshot
            price_at_purchase=Decimal(str(item.product.price)),  # Permanent Snapshot
            quantity=item.quantity
        )
        order_items_to_create.append(order_item)
        
    # 4. Save the parent Order to DB
    new_order = Order(
        user_id=user_id,
        total_amount=total_amount,
        status=OrderStatus.PENDING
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