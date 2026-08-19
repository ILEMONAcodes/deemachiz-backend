from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session

from app.db import get_session
from app.schemas.product import (
    ProductCreate,
    ProductResponse,
    ProductUpdate,
)
from app.services.product import (
    create_product,
    get_all_products,
    get_product_by_id,
    update_product,
    delete_product,
)
from app.services.auth import get_current_admin
from app.models.user import User


router = APIRouter(
    prefix="/products",
    tags=["Product Catalog"]
)


@router.get(
    "/",
    response_model=List[ProductResponse]
)
def read_products(
    category: Optional[str] = None,
    session: Session = Depends(get_session)
):
    """
    Fetch all available products.

    Optional category filter:
    /products/?category=Duvets
    """

    return get_all_products(
        session,
        category=category
    )


@router.get(
    "/{product_id}",
    response_model=ProductResponse
)
def read_product(
    product_id: int,
    session: Session = Depends(get_session)
):

    product = get_product_by_id(
        session,
        product_id
    )

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The requested product does not exist."
        )

    return product


@router.post(
    "/",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED
)
def add_product(
    product_in: ProductCreate,
    session: Session = Depends(get_session),
    _current_admin: User = Depends(get_current_admin)
):

    return create_product(
        session,
        product_in
    )


@router.put(
    "/{product_id}",
    response_model=ProductResponse
)
def edit_product(
    product_id: int,
    product_in: ProductUpdate,
    session: Session = Depends(get_session),
    _current_admin: User = Depends(get_current_admin)
):

    return update_product(
        session,
        product_id,
        product_in
    )


@router.delete(
    "/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def remove_product(
    product_id: int,
    session: Session = Depends(get_session),
    _current_admin: User = Depends(get_current_admin)
):

    delete_product(
        session,
        product_id
    )

    return None