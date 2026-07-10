from decimal import Decimal
from typing import Optional
from pydantic import BaseModel


class ProductBase(BaseModel):
    name: str
    description:str
    price:Decimal
    stock_quantity:int
    category:str
    sizes:Optional[str] =None
    colors:Optional[str]=None
    image_url:Optional[str] =None


class ProductCreate(ProductBase):
    pass


class ProductResponse(ProductBase):
    id:int
    is_available:bool

    class Config:
        from_attributes =True