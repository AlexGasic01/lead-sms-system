# Tradie SMS Proxy

Missed-call auto-reply + two-way SMS proxy for Australian tradies.

**How it works:**
1. Customer calls the Twilio number you gave the tradie
2. Call forwards to the tradie's real mobile (20s timeout)
3. If no answer → customer gets auto-SMS, tradie gets an alert
4. Customer replies to the Twilio number → forwarded to tradie
5. Tradie replies from normal phone → forwarded back to customer
6. Customer sees seamless conversation from one number. Tradie never exposes their real number.

---

## Quick Start

### 1. Clone and install

```bash
git clone <your-repo>
cd tradie-sms-proxy
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your Twilio credentials
```

Get `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN` from [console.twilio.com](https://console.twilio.com) → Account Info.

### 3. Add your first client

Edit `clients.json`:

```json
{
  "clients": [
    {
      "id": "client_001",
      "tradie_name": "Mike's Plumbing",
      "tradie_mobile": "+61412999888",
      "twilio_number": "+61400111222",
      "booking_link": "calendly.com/mikesplumbing"
    }
  ]
}
```

No restart needed — config reloads on every request.

### 4. Run locally (with ngrok for Twilio webhooks)

```bash
# Terminal 1
python app.py

# Terminal 2
ngrok http 5000
```

Copy the ngrok HTTPS URL (e.g. `https://abc123.ngrok.io`).

### 5. Configure Twilio number webhooks

In the Twilio console for each number:

| Event | URL | Method |
|-------|-----|--------|
| A call comes in | `https://abc123.ngrok.io/webhook/voice` | HTTP POST |
| A message comes in | `https://abc123.ngrok.io/webhook/sms` | HTTP POST |

The call-status webhook is configured automatically by TwiML (no manual setup needed).

---

## Testing

### Simulate a missed call (TEST_MODE)

Set `TEST_MODE=true` in `.env` and `VALIDATE_TWILIO=false`. Then send a POST to the webhooks manually:

```bash
# Simulate incoming call
curl -X POST http://localhost:5000/webhook/voice \
  -d "To=+61400111222&From=+61498765432&CallSid=CA123"

# Simulate no-answer (call status)
curl -X POST "http://localhost:5000/webhook/call-status?client_id=client_001&customer=%2B61498765432&twilio_number=%2B61400111222" \
  -d "DialCallStatus=no-answer"

# Simulate customer texting in
curl -X POST http://localhost:5000/webhook/sms \
  -d "To=+61400111222&From=+61498765432&Body=Need+hot+water+heater+fixed"

# Simulate tradie replying
curl -X POST http://localhost:5000/webhook/sms \
  -d "To=+61400111222&From=+61412999888&Body=Can+do+2pm+today+250+dollars"
```

Watch the console logs to verify routing decisions.

### Check stats

```
http://localhost:5000/stats?token=your_stats_token
```

### Health check

```
http://localhost:5000/health
```

---

## Adding New Clients

1. Buy a new Australian number in Twilio console (Local numbers ~$1.15 USD/month)
2. Add entry to `clients.json` (no restart needed)
3. Configure webhooks on the new number in Twilio console
4. Test with a real call

See [ONBOARDING.md](ONBOARDING.md) for the full step-by-step checklist.

---

## Deploying to Production

See [DEPLOYMENT.md](DEPLOYMENT.md) for Render/Railway/Fly.io guides.

---

## Cost Breakdown (per client, per month)

| Item | Cost (USD) |
|------|-----------|
| Twilio AU local number | ~$1.15 |
| Inbound calls (per min) | ~$0.0085 |
| Outbound SMS (auto-reply) | ~$0.05 per missed call |
| Inbound SMS (customer) | ~$0.0075 each |
| Outbound SMS (forward) | ~$0.05 each |
| Hosting (shared, 50 clients) | ~$0/month (free tier) |

**Realistic total:** ~$3-5 USD/month per active client  
**Selling price:** $200 AUD/month  
**Margin:** ~97%+

---

## Troubleshooting

**SMS not sending**
- Check `logs/app.log` for errors
- Verify `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN` in `.env`
- Check Twilio console → Logs → Errors

**Webhooks not firing**
- Confirm ngrok is running and URL matches Twilio console
- Set `VALIDATE_TWILIO=false` for local testing (re-enable in production)

**Tradie reply goes to wrong customer**
- Conversations expire after 2 hours
- Most recent customer within 2hrs gets the reply
- The forwarded message includes the customer number for reference

**Call forwarding not working**
- Verify `tradie_mobile` in `clients.json` is correct E.164 format (`+61XXXXXXXXX`)
- Check Twilio call logs in the console

**"No active conversation" message sent to tradie**
- Customer conversation expired (>2 hours since last message)
- Ask customer to text again to restart the conversation

---

## File Structure

```
.
├── app.py            # Flask webhooks (voice, SMS, stats)
├── config.py         # Client config loader (hot-reload)
├── conversation.py   # SQLite conversation tracking + event logging
├── clients.json      # Client configuration (edit to add clients)
├── requirements.txt
├── Procfile          # For Render/Railway
├── .env.example      # Copy to .env and fill in
├── data/             # SQLite database (auto-created, gitignored)
└── logs/             # Log files (auto-created, gitignored)
```
