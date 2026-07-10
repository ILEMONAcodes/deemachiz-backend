from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session

from app.db import get_session
from app.schemas.product import ProductCreate, ProductResponse
from app.services.product import create_product, get_all_products, get_product_by_id
from app.services.auth import get_current_user
from app.models.user import User

router = APIRouter(prefix="/products", tags=["Product Catalog"])

@router.get("/", response_model=List[ProductResponse])
def read_products(
    category: Optional[str] = None, 
    session: Session = Depends(get_session)
):
    """
    Fetch all available products or filter them by category (e.g., /products?category=Duvets).
    """
    return get_all_products(session, category=category)

@router.get("/{product_id}", response_model=ProductResponse)
def read_product(product_id: int, session: Session = Depends(get_session)):
    """
    Get the detailed breakdown of a specific bedding item using its ID.
    """
    product = get_product_by_id(session, product_id)
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The requested luxury item does not exist in our inventory."
        )
    return product


@router.post("/", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def add_product(
    product_in: ProductCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user)
):
    """
    Restricted endpoint allowing Admins to stock the shelves with new bedding options.
    """
    # Role-Based Access Control Gate
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access Denied. Only administration staff can alter product catalog details."
        )
    
    return create_product(session, product_in)
