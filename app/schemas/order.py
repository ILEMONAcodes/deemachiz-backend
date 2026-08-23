from pydantic import BaseModel
from datetime import datetime
from typing import List, Optional
from decimal import Decimal

from app.models.order import OrderStatus


class OrderItemResponse(BaseModel):
    id: int
    product_id: Optional[int]
    product_name: str
    price_at_purchase: Decimal
    quantity: int

    class Config:
        from_attributes = True


class OrderResponse(BaseModel):
    id: int
    user_id: int
    total_amount: Decimal
    status: OrderStatus
    created_at: datetime
    payment_expires_at: Optional[datetime] = None
    items: List[OrderItemResponse]

    payment_url: Optional[str] = None
    payment_reference: Optional[str] = None

    class Config:
        from_attributes = True


class OrderStatusUpdate(BaseModel):
    status: OrderStatus


class DirectCheckoutRequest(BaseModel):
    product_id: int
    quantity: int = 1