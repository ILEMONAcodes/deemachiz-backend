import asyncio
from datetime import datetime, timedelta, timezone
from sqlmodel import Session, SQLModel, create_engine, select,delete
from app.db import get_session
from app.models.order import Order, OrderStatus, OrderItem
from app.services.reconciliation import reconcile_pending_orders
from app.models.cart import Cart, CartItem
from app.models.user import User

TEST_DATABASE_URL = "postgresql://localhost:5432/deemachiz_db"
engine = create_engine(TEST_DATABASE_URL)

def setup_mock_data():
    """Seeds a stuck order and an active cart into the database."""
    SQLModel.metadata.create_all(engine)
    
    with Session(engine) as session:
        print("Cleaning up old test data...")
        # 1. Delete child rows first to avoid foreign key errors
        session.exec(delete(OrderItem))
        session.exec(delete(CartItem))
        session.exec(delete(Order))
        session.exec(delete(Cart))
        session.exec(delete(User).where(User.id == 101)) # Clear our test user if they exist
        session.commit()

        # 2. Seed the Parent User first!
        print("Seeding parent User...")
        mock_user = User(
            id=101,
            email="testuser@example.com",
            full_name="Test User",         
            phone="08012345678",
            hashed_password="hashed_test_password"  # Adjust if your model requires different fields
        )
        session.add(mock_user)
        session.commit() # Commit the user so they exist in Postgres

        # 3. Seed Parent Cart (references User ID 101)
        print("Seeding parent Cart...")
        mock_cart = Cart(
            id=101,
            user_id=101
        )
        session.add(mock_cart)
        session.commit()  # Commit the cart so it exists in Postgres

        # 4. Seed the Order and CartItem (both reference User/Cart ID 101)
        print("Seeding Order and CartItem...")
        stuck_time = datetime.now(timezone.utc) - timedelta(minutes=25)
        
        mock_order = Order(
            id=999,
            user_id=101,
            total_amount=15000.0,
            status=OrderStatus.PENDING,
            paystack_reference="tywzu08knl", 
            created_at=stuck_time
        )
        
        mock_cart_item = CartItem(
            id=55,
            cart_id=101, 
            product_id=1,
            quantity=2
        )
        
        session.add(mock_order)
        session.add(mock_cart_item)
        session.commit()
        print("Database seeded successfully with all relationships intact!")

async def run_test():
    # Setup our database environment state
    setup_mock_data()
    
    # Define a simple session factory wrapper that the worker expects
    def mock_session_factory():
        return Session(engine)
        
    print("\nExecuting the Reconciliation Worker fallback sweep...")
    # Fire the worker execution logic once manually
    await reconcile_pending_orders(session_factory=mock_session_factory)
    
    # 3. Verify the final database states
    with Session(engine) as session:
        updated_order = session.get(Order, 999)
        remaining_cart_items = session.exec(select(CartItem).where(CartItem.cart_id == 101)).all()
        
        print("\n--- VERIFICATION RESULTS ---")
        print(f"Final Order Status: {updated_order.status}")
        print(f"Remaining Items in Cart: {len(remaining_cart_items)}")
        
        if updated_order.status == OrderStatus.PAID and len(remaining_cart_items) == 0:
            print("\nSUCCESS: The reconciliation safety net caught the dropped order and cleared the cart!")
        else:
            print("\nFAILED: The order wasn't transitioned. (Check if your Paystack Reference is valid/mocked)")

if __name__ == "__main__":
    asyncio.run(run_test())