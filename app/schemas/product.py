from decimal import Decimal
from typing import Optional
from pydantic import BaseModel


class ProductBase(BaseModel):
    name: str
    description: str
    price: Decimal
    stock_quantity: int
    category: str
    sizes: Optional[str] = None
    colors: Optional[str] = None
    image_url: Optional[str] = None


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    price: Optional[Decimal] = None
    stock_quantity: Optional[int] = None
    category: Optional[str] = None
    sizes: Optional[str] = None
    colors: Optional[str] = None
    image_url: Optional[str] = None
    is_available: Optional[bool] = None


class ProductResponse(ProductBase):
    id: int
    is_available: bool

    class Config:
        from_attributes = True