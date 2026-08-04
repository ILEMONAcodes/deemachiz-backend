from sqlmodel import Session, select
from app.models.cart import Cart, CartItem
from app.models.product import Product
from fastapi import HTTPException, status

def get_or_create_cart(session: Session, user_id: int) -> Cart:
    """
    Finds an existing cart for a user, or provisions a fresh one if it's their first time.
    """
    statement = select(Cart).where(Cart.user_id==user_id)
    cart = session.exec(statement).first()

    if not cart:
        cart = Cart(user_id=user_id)
        session.add(cart)
        session.commit()
        session.refresh(cart)
    return cart

def add_item_to_cart(session: Session, user_id: int, product_id: int, quantity: int) -> Cart:
    """
    Adds a luxury product to the user's cart, or increments the quantity if it's already in there.
    """


    #  Ensure the product actually exists in inventory first
    product = session.get(Product, product_id)
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cannot add item to cart. The specified product does not exist."

        )
   

    if not product.is_available:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This product is currently unavailable.",
    )

    cart = get_or_create_cart(session, user_id)

    # Check if the exact product is already in this cart

    item_statement = select(CartItem).where(
        CartItem.cart_id == cart.id, 
        CartItem.product_id == product_id
    )
    existing_item = session.exec(item_statement).first()
    
    final_quantity = quantity

    if existing_item:
        final_quantity = existing_item.quantity + quantity

    if final_quantity > product.stock_quantity:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Requested quantity exceeds available stock.",
        )

    if existing_item:
        existing_item.quantity = final_quantity
        session.add(existing_item)
    else:
        new_item = CartItem(cart_id=cart.id, product_id=product_id, quantity= final_quantity)
        session.add(new_item)

    session.commit()
    session.refresh(cart)
    return cart

def calculate_cart_total(cart: Cart) -> float:
    """
    Iterates through the line items and computes the total price dynamically.
    """
    total = 0.0
    for item in cart.items:
        if item.product:
            total += float(item.product.price) * item.quantity
    return total


def remove_item_from_cart(session: Session, user_id: int, product_id: int) -> Cart:
    """
    Removes a product entirely from the user's cart. 
    Handles double-requests gracefully to maintain api stability.
    """
    cart = get_or_create_cart(session, user_id)
    
    # Locate the target item row inside the cart
    statement = select(CartItem).where(
        CartItem.cart_id == cart.id,
        CartItem.product_id == product_id
    )
    cart_item = session.exec(statement).first()
    
    if cart_item:
        session.delete(cart_item)
        session.commit()
        # Force SQLAlchemy to re-read the parent cart record from the DB 
        # so its internal items collection list refreshes accurately
        session.refresh(cart)
        
    return cart