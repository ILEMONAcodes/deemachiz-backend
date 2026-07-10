from typing import List, Optional
from sqlmodel import Session, select
from app.models.product import Product
from app.schemas.product import ProductCreate


def create_product(session: Session, product_in: ProductCreate) -> Product:

    db_product = Product.model_validate(product_in)
    session.add(db_product)
    session.commit()
    session.refresh(db_product)
    return db_product


def get_all_products(session: Session, category: Optional[str] = None) -> List[Product]:
    """
    Retrieves all available products, with optional filtering by category.
    """
    statement = select(Product).where(Product.is_available == True)
    if category:
        statement = statement.where(Product.category == category)

    return session.exec (statement).all()


def get_product_by_id( session: Session, product_id: int)-> Optional[Product]:
    """
    Finds a single product record by its primary key ID.
    """

    return session.get(Product, product_id)
