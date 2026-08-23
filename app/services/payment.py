import httpx

from fastapi import HTTPException, status

from app.config import settings


PAYSTACK_BASE_URL = "https://api.paystack.co"


async def initialize_paystack_transaction(
    email: str,
    amount_in_naira: float,
    order_id: int,
) -> dict:
    """
    Initialize a Paystack transaction.

    `amount_in_naira` is supplied in Naira.
    Paystack requires the amount in Kobo.
    """

    # ---------------------------------------------------------
    # Validate amount
    # ---------------------------------------------------------

    if amount_in_naira <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment amount must be greater than zero.",
        )

    # ---------------------------------------------------------
    # Convert Naira → Kobo
    #
    # Example:
    # ₦30,000 → 3,000,000 kobo
    # ₦5,500  →   550,000 kobo
    # ---------------------------------------------------------

    amount_in_kobo = int(
        round(amount_in_naira * 100)
    )

    if amount_in_kobo <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid payment amount.",
        )

    url = f"{PAYSTACK_BASE_URL}/transaction/initialize"

    headers = {
        "Authorization": (
            f"Bearer {settings.PAYSTACK_SECRET_KEY}"
        ),
        "Content-Type": "application/json",
    }

    payload = {
        "email": email,
        "amount": amount_in_kobo,
        "metadata": {
            "order_id": order_id,
        },
    }

    # ---------------------------------------------------------
    # Temporary debugging information
    #
    # This lets us see exactly what your backend sends to
    # Paystack.
    # ---------------------------------------------------------

    print(
        f"PAYSTACK DEBUG | "
        f"order_id={order_id} | "
        f"amount_naira={amount_in_naira} | "
        f"amount_kobo={amount_in_kobo}"
    )

    async with httpx.AsyncClient() as client:

        try:

            response = await client.post(
                url,
                json=payload,
                headers=headers,
                timeout=10.0,
            )

            res_data = response.json()

            if (
                response.status_code != 200
                or not res_data.get("status")
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        "Paystack Initialization Failed: "
                        f"{res_data.get('message', 'Unknown Error')}"
                    ),
                )

            return res_data["data"]

        except httpx.RequestError as exc:

            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Failed to communicate with Paystack: "
                    f"{exc}"
                ),
            )