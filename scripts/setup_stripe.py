#!/usr/bin/env python3
"""
One-time script to create your Stripe product and price.
Run this after setting STRIPE_SECRET_KEY in .env

Usage:
    python scripts/setup_stripe.py
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

import stripe
stripe.api_key = os.getenv("STRIPE_SECRET_KEY")

if not stripe.api_key:
    print("ERROR: Set STRIPE_SECRET_KEY in your .env file first")
    print("  1. Go to https://dashboard.stripe.com/test/apikeys")
    print("  2. Copy your Secret key (starts with sk_test_)")
    print("  3. Add it to .env: STRIPE_SECRET_KEY=sk_test_...")
    sys.exit(1)

print("Creating Stripe product and price...")

# Create product
product = stripe.Product.create(
    name="PageWatch Pro",
    description="50 monitors, hourly checks, CSS selector targeting, priority support",
)
print(f"Product created: {product.id}")

# Create price ($9/month)
price = stripe.Price.create(
    product=product.id,
    unit_amount=900,  # $9.00
    currency="usd",
    recurring={"interval": "month"},
)
print(f"Price created: {price.id}")

# Create webhook endpoint
print(f"""
Done! Add these to your .env:

  STRIPE_PRICE_ID={price.id}

Next steps:
  1. Go to https://dashboard.stripe.com/test/webhooks
  2. Click 'Add endpoint'
  3. Set URL to: <your-app-url>/billing/webhook
  4. Select event: customer.subscription.deleted
  5. Copy the signing secret and add to .env:
     STRIPE_WEBHOOK_SECRET=whsec_...

Your Stripe test dashboard: https://dashboard.stripe.com/test/products/{product.id}
""")
