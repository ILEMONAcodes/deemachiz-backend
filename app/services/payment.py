
import httpx

from fastapi import HTTPException, status

from app.config import settings



PAYSTACK_BASE_URL = "https://api.paystack.co"



async def initialize_paystack_transaction(email: str, amount_in_naira: float, order_id: int) -> dict:

    """

    Calls Paystack API to generate a secure checkout link for the customer.

    """

    # CRITICAL: Paystack calculates money in KOBO (multiply Naira by 100)

    amount_in_kobo = int(amount_in_naira * 100)

    

    url = f"{PAYSTACK_BASE_URL}/transaction/initialize"

    headers = {

        "Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}",

        "Content-Type": "application/json"

    }

    payload = {

        "email": email,

        "amount": amount_in_kobo,

        # We store metadata so when Paystack alerts us later, we know exactly which order this belongs to

        "metadata": {

            "order_id": order_id

        }

    }

    

    async with httpx.AsyncClient() as client:

        try:

            response = await client.post(url, json=payload, headers=headers, timeout=10.0)

            res_data = response.json()

            

            if response.status_code != 200 or not res_data.get("status"):

                raise HTTPException(

                    status_code=status.HTTP_400_BAD_REQUEST,

                    detail=f"Paystack Initialization Failed: {res_data.get('message', 'Unknown Error')}"

                )

                

            # Returns a dict containing the 'authorization_url' and unique 'reference' string

            return res_data["data"]

            

        except httpx.RequestError as exc:

            raise HTTPException(

                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,

                detail=f"Failed to communicate with Paystack gatekeeper: {exc}"

            )