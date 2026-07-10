from datetime import datetime,timezone
from decimal import Decimal
from typing import Optional
from sqlmodel import Field, SQLModel

#well since i need to put a comment on my code i guess i should
#lol, what i am doing here is simply to get the product model ready
# this means a place wheere price, stock quantity,sizes, image url etc is initiated from and established

class Product(SQLModel, table=True):
    id: Optional[int]= Field(default=None,primary_key=True)
    name: str = Field(index = True, max_length=150)
    description:str = Field(default="")

    price:Decimal= Field(default=0.0, decimal_places=2,max_digits=10) #i used a decimal not flaot here it is advisable i do so here , you shd know why though

    stock_quantity:int= Field(default=0)
    category:str =Field(index=True, max_length=50)

    sizes: Optional[str] =Field(default=None)
    colors: Optional[str]= Field(default=None)

    image_url: Optional[str]=   Field(default=None)
    is_available:bool= Field(default=True)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )







