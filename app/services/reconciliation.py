import httpx
from sqlmodel import Session
from fastapi import logger
from app.models.order import Order, OrderStatus
from app.models.cart import CartItem
from app.config import settings
from app.core.events import order_event_manager

async def reconcile_pending_orders(session_factory):
    """
    Scans for stuck PENDING orders and verifies their actual state with Paystack.
    Forces database sync and releases abandoned carts if payments failed.
    """
    # Create a database session using the factory pattern passed by the caller
    with session_factory() as session:
        # Fetch all orders stuck in PENDING status
        stuck_orders = session.query(Order).filter(Order.status == OrderStatus.PENDING).all()
        
        if not stuck_orders:
            print("Reconciliation check: No stuck pending orders found.")
            return

        headers = {"Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}"}
        
        async with httpx.AsyncClient() as client:
            for order in stuck_orders:
                # If there's no payment reference generated yet, skip it
                if not order.paystack_reference:
                    continue
                    
                url = f"https://api.paystack.co/transaction/verify/{order.paystack_reference}"
                
                try:
                    response = await client.get(url, headers=headers, timeout=5.0)
                    if response.status_code == 200:
                        res_data = response.json()
                        paystack_status = res_data.get("data", {}).get("status")
                        
                        if paystack_status == "success":
                            # 1. Update order status to PAID
                            order.status = OrderStatus.PAID
                            session.add(order) 
                            
                            # 2. Clear the user's volatile cart items since checkout succeeded
                            session.query(CartItem).filter(CartItem.cart_id == order.user_id).delete()
                            print(f"Reconciliation: Recovered successful order #{order.id} and cleared cart.")

                            await order_event_manager.notify(order.id, "PAID")
                            
                        elif paystack_status in ["failed", "abandoned"]:
                            # If Paystack explicitly says it failed, mark it failed to free items
                            order.status = OrderStatus.FAILED
                            session.add(order)
                            print(f"Reconciliation: Closed failed transaction for order #{order.id}.")
                            await order_event_manager.notify(order.id, "FAILED")
                            
                except httpx.RequestError as exc:
                    print(f"Reconciliation link failed for order #{order.id}: {exc}")
                    
            session.commit()


    