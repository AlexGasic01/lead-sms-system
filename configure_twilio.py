"""
Run this once after deploying to configure webhook URLs for all Twilio numbers.

Usage:
    TWILIO_ACCOUNT_SID=AC... TWILIO_AUTH_TOKEN=... BASE_URL=https://your-app.railway.app \
    python configure_twilio.py

Set DRY_RUN=true to preview changes without applying them.
"""

import json
import os
import sys

from twilio.rest import Client

TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN")
BASE_URL = os.environ.get("BASE_URL", "").rstrip("/")
CONFIG_PATH = os.environ.get("CONFIG_PATH", "clients.json")
DRY_RUN = os.environ.get("DRY_RUN", "false").lower() == "true"

if not all([TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, BASE_URL]):
    print("ERROR: Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and BASE_URL env vars.")
    sys.exit(1)

client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)

with open(CONFIG_PATH) as f:
    clients = json.load(f)["clients"]

voice_url = f"{BASE_URL}/webhook/voice"
sms_url = f"{BASE_URL}/webhook/sms"

print(f"Configuring {len(clients)} clients -> {BASE_URL}")
if DRY_RUN:
    print("DRY RUN - no changes will be made\n")

ok = 0
errors = 0

for c in clients:
    number = c["twilio_number"]
    name = c["tradie_name"]
    print(f"  {name} ({number})...", end=" ", flush=True)

    try:
        numbers = client.incoming_phone_numbers.list(phone_number=number)
        if not numbers:
            print(f"NOT FOUND in Twilio account")
            errors += 1
            continue

        if not DRY_RUN:
            numbers[0].update(
                voice_url=voice_url,
                voice_method="POST",
                sms_url=sms_url,
                sms_method="POST",
            )
        print("OK")
        ok += 1
    except Exception as e:
        print(f"ERROR: {e}")
        errors += 1

print(f"\nDone: {ok} configured, {errors} errors")
if errors:
    sys.exit(1)
