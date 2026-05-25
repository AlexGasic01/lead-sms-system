# Deployment Guide

Deploy to Railway (recommended), Render, or Fly.io. All have free tiers sufficient for 50+ clients.

---

## Option A: Railway (Recommended)

Railway is the easiest — auto-detects Python, runs your Procfile, persistent disk available.

### Steps

1. **Push your code to GitHub** (make sure `.env` is in `.gitignore`)

2. **Create Railway project**
   - Go to [railway.app](https://railway.app) → New Project → Deploy from GitHub
   - Select your repo

3. **Add environment variables** (Railway dashboard → Variables):
   ```
   TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   TWILIO_AUTH_TOKEN=your_auth_token
   STATS_TOKEN=your_random_token
   VALIDATE_TWILIO=true
   TEST_MODE=false
   ```

4. **Add a persistent volume** (so SQLite survives redeploys):
   - Railway dashboard → New → Volume
   - Mount path: `/app/data`
   - Set `DB_PATH=/app/data/conversations.db`

5. **Get your deployment URL** (e.g. `https://tradie-proxy.up.railway.app`)

6. **Update Twilio webhook URLs** for each number (see below)

**Free tier:** 500 hours/month (enough for always-on with a credit card on file).  
**Paid:** ~$5/month for always-on hobby plan — splits across all clients.

---

## Option B: Render

1. Create account at [render.com](https://render.com)
2. New → Web Service → Connect GitHub repo
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn app:app --workers 2 --timeout 30`
5. Add environment variables in Render dashboard
6. For persistent SQLite: use Render Disk (~$1/month) mounted at `/data`
   - Set `DB_PATH=/data/conversations.db`

**Note:** Render free tier spins down after 15 minutes of inactivity. Use paid ($7/month) or set up a cron ping to keep it alive.

---

## Option C: Fly.io

```bash
# Install flyctl
curl -L https://fly.io/install.sh | sh

# From project root
fly launch          # follow prompts, choose Sydney region (syd) for AU latency
fly secrets set TWILIO_ACCOUNT_SID=AC...
fly secrets set TWILIO_AUTH_TOKEN=...
fly secrets set STATS_TOKEN=...
fly secrets set VALIDATE_TWILIO=true

# Persistent volume for SQLite
fly volumes create data --size 1 --region syd

# Add to fly.toml:
# [mounts]
#   source = "data"
#   destination = "/app/data"

fly secrets set DB_PATH=/app/data/conversations.db
fly deploy
```

**Free tier:** 3 shared-CPU VMs included. More than enough.

---

## Configuring Twilio Webhooks

After deployment, update each Twilio number's webhooks.

### Via Twilio Console (manual)

1. Go to [console.twilio.com](https://console.twilio.com) → Phone Numbers → Manage → Active Numbers
2. Click each number
3. Set **Voice & Fax** → "A Call Comes In":
   - Webhook: `https://YOUR-APP-URL/webhook/voice`
   - Method: HTTP POST
4. Set **Messaging** → "A Message Comes In":
   - Webhook: `https://YOUR-APP-URL/webhook/sms`
   - Method: HTTP POST
5. Save

Repeat for each client's Twilio number.

### Via Script (bulk update)

Run this once to configure all numbers at once (after deploying):

```python
# configure_twilio.py - run once after deploy
import json
from twilio.rest import Client
import os

TWILIO_ACCOUNT_SID = os.environ["TWILIO_ACCOUNT_SID"]
TWILIO_AUTH_TOKEN = os.environ["TWILIO_AUTH_TOKEN"]
BASE_URL = os.environ["BASE_URL"]  # e.g. https://tradie-proxy.up.railway.app

client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)

with open("clients.json") as f:
    clients = json.load(f)["clients"]

for c in clients:
    number = c["twilio_number"]
    # Find the number's SID
    numbers = client.incoming_phone_numbers.list(phone_number=number)
    if not numbers:
        print(f"WARN: {number} not found in Twilio account")
        continue
    
    numbers[0].update(
        voice_url=f"{BASE_URL}/webhook/voice",
        voice_method="POST",
        sms_url=f"{BASE_URL}/webhook/sms",
        sms_method="POST",
    )
    print(f"OK: {number} ({c['tradie_name']})")
```

```bash
TWILIO_ACCOUNT_SID=AC... TWILIO_AUTH_TOKEN=... BASE_URL=https://yourapp.com python configure_twilio.py
```

---

## Post-Deploy Checklist

- [ ] `/health` returns `{"status": "ok"}`
- [ ] `/stats?token=YOUR_TOKEN` returns monthly stats
- [ ] Test call to a client's Twilio number → forwards correctly
- [ ] Let it ring out → auto-SMS arrives on your test phone
- [ ] Text the Twilio number → message forwarded to tradie
- [ ] Reply as tradie → message forwarded back to customer
- [ ] Set `VALIDATE_TWILIO=true` (should already be default)
- [ ] Verify `TEST_MODE=false`

---

## Scaling

The app is stateless (SQLite on a mounted disk). For 50+ clients:
- 2 gunicorn workers handle concurrent webhooks fine
- SQLite WAL mode is enabled — handles concurrent writes
- If you exceed ~200 clients, consider migrating the DB to Postgres (Railway add-on, ~$5/month)
