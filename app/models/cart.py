from datetime import datetime, timezone
from typing import List, Optional
from sqlmodel import Field, Relationship,SQLModel,CheckConstraint

from app.models.product import Product #i would return to look into this

class Cart(SQLModel, table=True):
    id: Optional[int] = Field(default= None, primary_key=True)

    #here each user has exactly one unique active cart session

    user_id: int= Field(foreign_key="user.id", unique=True, index =True)
    created_at: datetime= Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    items: List["CartItem"]= Relationship(back_populates="cart",cascade_delete=True)

class CartItem(SQLModel,table =True):
    # Enforce at the PostgreSQL database engine level that quantity must be 1 or higher
    __table_args__ = (CheckConstraint("quantity > 0", name="chk_cartitem_quantity_positive"),)


    id: Optional[int]= Field(default= None, primary_key=True)

# Foreign key link chains
    cart_id: int= Field(foreign_key="cart.id", index=True, ondelete="CASCADE")

    product_id: int = Field(foreign_key= "product.id", ondelete="RESTRICT" )

    # Quantity tracking
    quantity: int= Field(default=1)
    added_at: datetime=Field(default_factory=lambda:datetime.now (timezone.utc))

    # Relationships (Allows us to pull product details like name/price straight from the item)
    cart: Cart = Relationship(back_populates="items")
    product: "Product" = Relationship()

