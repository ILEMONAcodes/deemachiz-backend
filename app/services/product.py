from typing import List, Optional

from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.models.product import Product
from app.schemas.product import ProductCreate, ProductUpdate


def create_product(
    session: Session,
    product_in: ProductCreate
) -> Product:

    db_product = Product.model_validate(product_in)

    session.add(db_product)
    session.commit()
    session.refresh(db_product)

    return db_product


def get_all_products(
    session: Session,
    category: Optional[str] = None
) -> List[Product]:

    statement = select(Product).where(
        Product.is_available == True
    )

    if category:
        statement = statement.where(
            Product.category == category
        )

    return session.exec(statement).all()


def get_product_by_id(
    session: Session,
    product_id: int
) -> Optional[Product]:

    return session.get(Product, product_id)


def update_product(
    session: Session,
    product_id: int,
    product_in: ProductUpdate
) -> Product:

    product = session.get(Product, product_id)

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found."
        )

    update_data = product_in.model_dump(
        exclude_unset=True
    )

    for field, value in update_data.items():
        setattr(product, field, value)

    session.add(product)
    session.commit()
    session.refresh(product)

    return product


def delete_product(
    session: Session,
    product_id: int
) -> None:

    product = session.get(Product, product_id)

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found."
        )

    try:
        session.delete(product)
        session.commit()

    except Exception:
        session.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This product cannot be deleted because it is "
                "currently being used by another record. "
                "Try marking it as unavailable instead."
            )
        )