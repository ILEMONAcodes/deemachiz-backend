import asyncio
import logging
from sqlmodel import Session
from app.services.reconciliation import reconcile_pending_orders
from app.db import engine  

logger = logging.getLogger(__name__)

async def start_reconciliation_scheduler(interval_seconds: int = 300):
    """
    Infinite loop running the reconciliation sweep on a timer.
    """
    logger.info("Starting Order Reconciliation Scheduler...")
    
    # This lambda acts as our session_factory. 
    # When reconcile_pending_orders calls session_factory(), 
    # it executes Session(engine) and returns a clean SQLModel Session.
    session_factory = lambda: Session(engine)

    while True:
        try:
            logger.info("Executing background order reconciliation sweep...")
            
            # Pass our factory to the reconciliation service!
            await reconcile_pending_orders(session_factory=session_factory)
            
        except Exception as e:
            logger.error(f"Error during scheduled reconciliation: {e}")
        
        await asyncio.sleep(interval_seconds)