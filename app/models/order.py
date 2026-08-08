from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional
from decimal import Decimal
from sqlmodel import Field, Relationship, SQLModel

# Enforcing strict string-based states for transaction status tracking
class OrderStatus(str, Enum):
    PENDING = "pending"
    PAID = "paid"
    SHIPPED = "shipped"
    PROCESSING = "processing"
    DELIVERED = "delivered"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"

class Order(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    

    paystack_reference: Optional[str] = Field(default=None, index=True)
    payment_url: Optional[str] = Field(default=None)
    payment_expires_at: Optional[datetime] = Field(default=None, index=True)
    
    total_amount: Decimal = Field(max_digits=10, decimal_places=2)
    status: OrderStatus = Field(default=OrderStatus.PENDING)
    
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    items: List["OrderItem"] = Relationship(back_populates="order", cascade_delete=True)


class OrderItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: int = Field(foreign_key="order.id", index=True)
    product_id: Optional[int] = Field(default=None, foreign_key="product.id", ondelete="SET NULL")
    
    # CRITICAL SECURITY SNAPSHOTS:
    # We copy these details straight from the Product table at purchase time.
    # Even if the product is deleted or its price changes later, this row remains intact!
    product_name: str 
    price_at_purchase: Decimal = Field(max_digits=10, decimal_places=2)
    quantity: int = Field(default=1)

    order: Order = Relationship(back_populates="items")