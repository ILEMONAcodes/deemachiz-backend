import hashlib
import hmac
from fastapi import APIRouter, Depends, HTTPException, Request, Header, status
from sqlmodel import Session, select
from sqlalchemy.orm import selectinload
from app.db import get_session
from app.models.order import Order, OrderStatus
from app.config import settings
from app.services.cart import get_or_create_cart
from app.models.user import User
from app.schemas.order import OrderResponse, OrderStatusUpdate, DirectCheckoutRequest
from app.services.auth import get_current_user, get_current_admin
from app.services.order import checkout_cart, checkout_direct, release_pending_order_reservation
from app.services.payment import initialize_paystack_transaction
from app.services.notification import notification_manager
import json
import asyncio
from fastapi.responses import StreamingResponse
from sse_starlette import EventSourceResponse
from app.core.events import order_event_manager



router = APIRouter(prefix="/orders", tags=["Order Management"])


@router.post("/checkout", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def place_order(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user)
):
    """
    Finalize cart selection, snapshot pricing records, and generate a secure 
    live Paystack payment gateway authorization link.
    """
    # 1. Run our database transaction to freeze the order rows (or reuse an
    #    existing unexpired PENDING order to guard against double-checkout)
    new_order = checkout_cart(session, user_id=current_user.id)

    # 2. Only hit Paystack if this order doesn't already have a cached
    #    reference + URL. This covers two cases at once:
    #    - Double-checkout: reuse the SAME payment link instead of generating
    #      a second one that would silently invalidate the first.
    #    - Abandoned tab: a user who closed the Paystack tab without paying
    #      can re-request /checkout before expiry and get the same link back.
    if new_order.paystack_reference and new_order.payment_url:
        payment_url = new_order.payment_url
        payment_reference = new_order.paystack_reference
    else:
        payment_data = await initialize_paystack_transaction(
            email=current_user.email,
            amount_in_naira=float(new_order.total_amount),
            order_id=new_order.id
        )

        new_order.paystack_reference = payment_data["reference"]
        new_order.payment_url = payment_data["authorization_url"]
        session.add(new_order)
        session.commit()
        session.refresh(new_order)

        payment_url = new_order.payment_url
        payment_reference = new_order.paystack_reference

    # 3. Cast the order data directly into our expanded response format
    return OrderResponse(
        id=new_order.id,
        user_id=new_order.user_id,
        total_amount=new_order.total_amount,
        status=new_order.status,
        created_at=new_order.created_at,
        payment_expires_at=new_order.payment_expires_at,
        items=new_order.items,
        # Hand these vital tokens back to your mobile app frontend teammate:
        payment_url=payment_url,
        payment_reference=payment_reference
    )



@router.post(
    "/checkout-direct",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED
)
async def direct_checkout(
    checkout_data: DirectCheckoutRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """
    Buy Now endpoint.

    Creates an order for exactly one product without
    using or modifying the user's shopping cart.
    """

   
    # 1. Create the direct order
   

    new_order = checkout_direct(
        session=session,
        user_id=current_user.id,
        product_id=checkout_data.product_id,
        quantity=checkout_data.quantity,
    )

   
    # 2. Reuse existing Paystack payment if available
   

    if (
        new_order.paystack_reference
        and new_order.payment_url
    ):
        payment_url = new_order.payment_url
        payment_reference = new_order.paystack_reference

    else:

       
        # 3. Initialize Paystack
       

        payment_data = await initialize_paystack_transaction(
            email=current_user.email,
            amount_in_naira=float(new_order.total_amount),
            order_id=new_order.id,
        )

        new_order.paystack_reference = payment_data[
            "reference"
        ]

        new_order.payment_url = payment_data[
            "authorization_url"
        ]

        session.add(new_order)

        session.commit()

        session.refresh(new_order)

        payment_url = new_order.payment_url
        payment_reference = new_order.paystack_reference

   
    # 4. Return order + payment information
   

    return OrderResponse(
        id=new_order.id,
        user_id=new_order.user_id,
        total_amount=new_order.total_amount,
        status=new_order.status,
        created_at=new_order.created_at,
        payment_expires_at=new_order.payment_expires_at,
        items=new_order.items,
        payment_url=payment_url,
        payment_reference=payment_reference,
    )



@router.get("", response_model=list[OrderResponse])
async def get_order_history(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user)
):
    """Retrieve all past and active orders for the authenticated user."""
    statement = (
        select(Order)
        .where(Order.user_id == current_user.id)
        .options(selectinload(Order.items)) 
    )
    orders = session.exec(statement).all()
    return orders


@router.get("/stream")
async def stream_order_updates(
    current_user: User = Depends(get_current_user)
):
    """
    Maintains a persistent Server-Sent Events (SSE) HTTP connection channel 
    to push instantaneous execution events back to the active user's device interface.

    NOTE: This route MUST be registered before GET /{order_id} below.
    Both are single-segment paths under /orders/, so if /{order_id} were
    registered first, a request to /orders/stream would be captured by the
    {order_id}: int path converter instead (and rejected with a 422, since
    "stream" isn't a valid int).
    """
    async def event_generator():
        user_queue = await notification_manager.subscribe(current_user.id)
        try:
            while True:
                try:
                    update_payload = await asyncio.wait_for(user_queue.get(), timeout=20.0)
                    yield f"event: order_update\ndata: {json.dumps(update_payload)}\n\n"
                
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
                    
        except asyncio.CancelledError:
            await notification_manager.unsubscribe(current_user.id, user_queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order_by_id(
    order_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user)
):
    """
    Fetch a single order by ID, scoped to the authenticated user.
    Useful for a payment-return page or for resuming an existing
    PENDING order's cached payment link.
    """
    statement = (
        select(Order)
        .where(Order.id == order_id)
        .options(selectinload(Order.items))
    )
    order = session.exec(statement).first()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.user_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Not authorized to view this order",
        )

    return OrderResponse(
        id=order.id,
        user_id=order.user_id,
        total_amount=order.total_amount,
        status=order.status,
        created_at=order.created_at,
        payment_expires_at=order.payment_expires_at,
        items=order.items,
        payment_url=order.payment_url,
        payment_reference=order.paystack_reference,
    )


@router.post("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user)
):
    """
    Allows a user or an admin to cancel an order, but ONLY if it is still in PENDING status.
    """
    order = session.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
        
    # Security check: Ensure users can only cancel their own orders
    if order.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to update this order")
        
    # State machine guard: Cannot cancel an order that has already been paid for or processed
    if order.status != OrderStatus.PENDING:
        raise HTTPException(
            status_code=400, 
            detail=f"Cannot cancel order in {order.status} state. Only PENDING orders can be cancelled."
        )

    # Restores reserved stock AND transitions the order to CANCELLED
    order = release_pending_order_reservation(
        session, order_id=order_id, next_status=OrderStatus.CANCELLED
    )
    
    print(f"INFO: Order {order.id} was manually cancelled by user {current_user.id}.")
    
    # Broadcast the status update in real-time down the active SSE stream connection
    await notification_manager.broadcast_to_user(
        user_id=order.user_id,
        data={"order_id": order.id, "status": "CANCELLED"}
    )

    await order_event_manager.notify(order.id, "CANCELLED")
    
    return order


@router.patch("/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    session: Session = Depends(get_session),
    current_admin: User = Depends(get_current_admin)
):
    """
    Internal administrative route allowing authorized staff to transition orders 
    sequentially through the warehouse fulfillment pipeline.
    """
    order = session.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
        
    old_status = order.status
    new_status = payload.status
    
    # Strict Business Logic Finite State Machine guards:
    if old_status in (OrderStatus.CANCELLED, OrderStatus.FAILED, OrderStatus.EXPIRED):
        raise HTTPException(
            status_code=400, 
            detail=f"Terminal state mutation error. Cannot modify an order that is already {old_status}."
        )
        
    if new_status == OrderStatus.PAID and old_status != OrderStatus.PENDING:
        raise HTTPException(
            status_code=400, 
            detail="Order can only transition to PAID from a PENDING state."
        )

    # Release states: these must go through the reservation-release path so
    # reserved stock is actually returned to inventory, not just marked terminal.
    RELEASE_STATES = {OrderStatus.FAILED, OrderStatus.CANCELLED, OrderStatus.EXPIRED}

    if new_status in RELEASE_STATES:
        if old_status != OrderStatus.PENDING:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot move order from {old_status} to {new_status}. "
                       f"Only PENDING orders can be released to {new_status}."
            )
        order = release_pending_order_reservation(
            session, order_id=order_id, next_status=new_status
        )
    else:
        # Normal fulfillment pipeline transition, no stock impact
        order.status = new_status
        session.add(order)
        session.commit()
        session.refresh(order)
    
    print(f"INFO: Status change for order {order.id} executed by admin user {current_admin.id}: {old_status} -> {new_status}.")
    
    # Broadcast the tracking pipeline change down the active SSE stream connection instantly
    await notification_manager.broadcast_to_user(
        user_id=order.user_id,
        data={"order_id": order.id, "status": new_status}
    )

    # Also notify the per-order SSE stream if this was a terminal release state,
    # so any client watching stream_order_status() closes out correctly.
    if new_status in RELEASE_STATES:
        await order_event_manager.notify(order.id, new_status.value)
    
    return order


@router.post("/webhooks/paystack")
async def paystack_webhook(
    request: Request,
    x_paystack_signature: str = Header(None),
    session: Session = Depends(get_session)
):
    # 1. Read the raw request body payload
    payload = await request.body()
    
    # 2. Verify the security signature to ensure this actually came from Paystack
    if not x_paystack_signature:
        raise HTTPException(status_code=401, detail="Missing Paystack signature")
        
    computed_signature = hmac.new(
        bytes(settings.PAYSTACK_SECRET_KEY, 'utf-8'),
        msg=payload,
        digestmod=hashlib.sha512
    ).hexdigest()
    
    if not hmac.compare_digest(computed_signature, x_paystack_signature):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
        
    # 3. Parse the data event if verified
    event_data = await request.json()
    event_type = event_data.get("event")
    
    # 4. Handle successful payment events
    if event_type == "charge.success":
        data = event_data.get("data", {})
        reference = data.get("reference")
        amount_paid_kobo = data.get("amount")
        
        # Look up by the Order ID if you embedded it in Paystack's metadata
        metadata = data.get("metadata") or {}
        order_id = metadata.get("order_id")
        
        order = None
        if order_id:
            order = session.get(Order, int(order_id))
            
        # Fallback query if metadata wasn't passed but you have the DB column
        if not order:
            statement = select(Order).where(getattr(Order, "paystack_reference") == reference)
            order = session.exec(statement).first()
        
        if order:
            # Idempotency safety check
            if order.status == OrderStatus.PAID:
                print(f"INFO: Order {order.id} was already marked as PAID. Ignoring duplicate webhook.")
                return {"status": "success", "message": f"Order {order.id} already processed."}
            

            # AMOUNT VERIFICATION: confirm what Paystack says was charged
            # actually matches what this order is worth, before trusting the
            # event enough to mark it PAID and release the cart.
            expected_amount_kobo = int(order.total_amount * 100)
            if amount_paid_kobo is None or amount_paid_kobo != expected_amount_kobo:
                print(
                    f"ERROR: Amount mismatch for order {order.id}. "
                    f"Expected {expected_amount_kobo} kobo, got {amount_paid_kobo} kobo. "
                    f"Refusing to mark as PAID."
                )
                return {
                    "status": "error",
                    "message": "Amount mismatch, order not updated.",
                }
            
            # Update order status to PAID
            order.status = OrderStatus.PAID

            if hasattr(order, "paystack_reference"):
                setattr(order, "paystack_reference", reference)

            session.add(order)
            session.commit()
            print(f"INFO: Order {order.id} successfully updated to PAID.")

            # DEFERRED WIPE: Wiping the cart now that payment is confirmed
            user_cart = get_or_create_cart(session, user_id=order.user_id)
            for item in user_cart.items:
                session.delete(item)
            session.commit()
            print(f"INFO: Active cart items wiped for user {order.user_id}.")

            # REAL-TIME BROADCAST: Tell the mobile screen the payment cleared!
            await notification_manager.broadcast_to_user(
                user_id=order.user_id,
                data={"order_id": order.id, "status": "PAID"}
            )


            await order_event_manager.notify(order.id, "PAID")
            
            return {"status": "success", "message": "Order updated to PAID and cart cleared"}
        
        else:
            print("WARNING: Webhook received but corresponding Order could not be found.")

    # 5. Handle failed payment events
    elif event_type == "charge.failed":
        data = event_data.get("data", {})
        metadata = data.get("metadata") or {}
        order_id = metadata.get("order_id")

        if order_id:
            order = release_pending_order_reservation(
                session, order_id=int(order_id), next_status=OrderStatus.FAILED
            )
            if order and order.status == OrderStatus.FAILED:
                print(f"ERROR: Order {order.id} marked as FAILED due to failed payment.")
                await notification_manager.broadcast_to_user(
                    user_id=order.user_id,
                    data={"order_id": order.id, "status": "FAILED"}
                )

                await order_event_manager.notify(order.id, "FAILED")

                return {"status": "success", "message": "Order updated to FAILED"}

    return {"status": "ignored"}


@router.get("/{order_id}/stream")
async def stream_order_status(
    order_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """
    Server-Sent Events endpoint that streams payment status updates for a specific order.
    """
    order = session.get(Order, order_id)

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.user_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Not authorized to view this order's updates",
        )

    async def event_generator():
        # 1. Subscribe to updates for this specific order
        queue = order_event_manager.subscribe(order_id)
        
        try:
            while True:
                # 2. Wait until someone calls order_event_manager.notify(order_id, status)
                status_update = await queue.get()
                
                # 3. Yield the SSE formatted payload
                yield {
                    "event": "payment_update",
                    "data": status_update
                }
                
                # If the status is final (PAID, FAILED, or EXPIRED), break the loop and close stream
                if status_update in ["PAID", "FAILED", "EXPIRED"]:
                    break
                    
        except asyncio.CancelledError:
            # Clean up if the client disconnects or navigates away
            pass
        finally:
            order_event_manager.unsubscribe(order_id, queue)

    return EventSourceResponse(event_generator())