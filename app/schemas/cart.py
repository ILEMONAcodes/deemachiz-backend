from pydantic import BaseModel,Field
from typing import List
from app.schemas.product import ProductResponse

# What the frontend sends to add an item to the cart
class CartItemCreate(BaseModel):
    product_id: int=Field(...,description = "The uniquie ID of the bedding product")
    quantity: int = Field(...,gt=0, le = 100, description="Quantity must be between 1 and 100")


class CartItemResponse(BaseModel):
    id:int
    product_id: int
    quantity : int
    product:ProductResponse

    class Config:
        from_attributes=True


class CartResponse(BaseModel):
    id: int
    user_id: int
    items: List[CartItemResponse]
    total_price: float  # Computed dynamically by the service layer

    class Config:
        from_attributes = True
