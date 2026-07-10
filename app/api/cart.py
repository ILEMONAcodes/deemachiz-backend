from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session

from app.db import get_session
from app.models.user import User
from app.schemas.cart import CartItemCreate, CartResponse
from app.services.auth import get_current_user
from app.services.cart import get_or_create_cart, add_item_to_cart, calculate_cart_total, remove_item_from_cart




router =APIRouter(prefix="/cart", tags = ["Shopping Cart"])
# 1. Fetch current user's active cart details

@router.get("/", response_model = CartResponse)
def get_user_cart(
    session: Session = Depends(get_session),
    current_user: User=Depends(get_current_user)

):
    cart = get_or_create_cart(session, current_user.id)

    return CartResponse(
        id= cart.id,
        user_id=cart.user_id,
        items=cart.items,
        total_price= calculate_cart_total(cart)
    )



@router.post("/items", response_model=CartResponse, status_code=status.HTTP_201_CREATED)
def add_product_to_cart(
    item_in: CartItemCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user)
):
    cart = add_item_to_cart(
        session, 
        user_id=current_user.id, 
        product_id=item_in.product_id, 
        quantity=item_in.quantity
    )
    return CartResponse(
        id=cart.id,
        user_id=cart.user_id,
        items=cart.items,
        total_price=calculate_cart_total(cart)
    )

@router.delete("/items/{product_id}", response_model=CartResponse)
def delete_product_from_cart(
    product_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user)
):
    """
    Completely remove a specific item class from the authenticated user's cart session.
    """
    cart = remove_item_from_cart(session, user_id=current_user.id, product_id=product_id)
    
    return CartResponse(
        id=cart.id,
        user_id=cart.user_id,
        items=cart.items,
        total_price=calculate_cart_total(cart)
    )