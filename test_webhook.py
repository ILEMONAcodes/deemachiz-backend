import hmac
import hashlib
import urllib.request
import urllib.error
import ssl  # 1. Import the built-in ssl module

from app.config import settings

# Your active localtunnel URL
url = "https://old-houses-drum.loca.lt/orders/webhooks/paystack"

# Pulled from .env via settings, not hardcoded
secret_key = settings.PAYSTACK_SECRET_KEY

# The raw JSON data string Paystack would send
payload = '{"event": "charge.success", "data": {"reference": "tywzu08knl", "amount": 3000}}'
payload_bytes = bytes(payload, 'utf-8')

# Compute the exact signature hash your FastAPI code is looking for
computed_sig = hmac.new(
    bytes(secret_key, 'utf-8'),
    msg=payload_bytes,
    digestmod=hashlib.sha512
).hexdigest()

# Set up the headers, including the bypass header for localtunnel
headers = {
    "Content-Type": "application/json",
    "x-paystack-signature": computed_sig,
    "bypass-tunnel-reminder": "true"  
}

req = urllib.request.Request(url, data=payload_bytes, headers=headers, method="POST")

# 2. Create an unverified SSL context to bypass the local issuer certificate check
context = ssl._create_unverified_context()

try:
    # 3. Pass the context here
    with urllib.request.urlopen(req, context=context) as response:
        print(f"Status Code: {response.getcode()}")
        print(f"Response Text: {response.read().decode('utf-8')}")
except urllib.error.HTTPError as e:
    print(f"Status Code: {e.code}")
    print(f"Response Text: {e.read().decode('utf-8')}")
except Exception as e:
    print(f"An error occurred: {e}")