# Client Onboarding Guide

How to onboard a new tradie client in under 5 minutes.

---

## What You Need From the Tradie

- Their full name / business name
- Their real mobile number (the one they always carry)
- Their Calendly link (or other booking URL)

---

## Step 1: Buy an Australian Twilio Number (~2 min)

1. Log into [console.twilio.com](https://console.twilio.com)
2. Phone Numbers → Manage → Buy a Number
3. Search settings:
   - **Country:** Australia
   - **Type:** Local
   - **Capabilities:** Voice + SMS ✓
4. Pick any available number → Buy ($1.15 USD/month)
5. Note the number (e.g. `+61400111222`)

**Tip:** Buy numbers in bulk if you're onboarding multiple clients at once — they're all in the same Twilio account.

---

## Step 2: Configure Webhooks (~1 min)

On the new number's configuration page in Twilio console:

1. **Voice & Fax** → "A Call Comes In":
   - Webhook URL: `https://YOUR-APP-URL/webhook/voice`
   - Method: HTTP POST

2. **Messaging** → "A Message Comes In":
   - Webhook URL: `https://YOUR-APP-URL/webhook/sms`
   - Method: HTTP POST

3. Click **Save**

---

## Step 3: Add Client to Config (~1 min)

Open `clients.json` and add a new entry:

```json
{
  "id": "client_003",
  "tradie_name": "Sarah's Locksmith",
  "tradie_mobile": "+61455123456",
  "twilio_number": "+61400111333",
  "booking_link": "calendly.com/sarahlocksmith"
}
```

**Rules:**
- `id` must be unique — use `client_001`, `client_002`, etc.
- Phone numbers must be in `+61XXXXXXXXX` format (or `04XXXXXXXX` — both work)
- No restart needed — config reloads automatically

---

## Step 4: Test (~2 min)

Use a second phone to run through the full flow:

**Test 1: Missed call flow**
1. Call the new Twilio number from your test phone
2. Don't answer (wait 20 seconds)
3. Verify: test phone gets the auto-SMS with booking link
4. Verify: tradie's mobile gets the "MISSED CALL" alert

**Test 2: Customer text → tradie**
1. Text the Twilio number from your test phone: "Hi, I need a quote"
2. Verify: tradie's mobile receives "MSG from [your number]: 'Hi, I need a quote'"

**Test 3: Tradie reply → customer**
1. From tradie's mobile, reply to that forwarded message
2. Verify: your test phone receives the reply (from the Twilio number)

All three pass → client is live.

---

## Step 5: Send Client Their Details

Send the tradie this message (copy/paste):

```
Hi [NAME],

Your new business number is all set up!

NEW NUMBER: [TWILIO_NUMBER]

This is the number to put on your website, van, business cards, etc.

Here's what it does:
- All calls go straight to your mobile
- If you miss a call, the customer automatically gets a text letting them know you'll call back
- Customers can text the number and you get the message on your phone — just reply normally to chat with them
- You never need to download any app or change how you work

Any questions, just ask!
```

---

## Checklist

- [ ] New Twilio number purchased
- [ ] Voice webhook configured (`/webhook/voice`)
- [ ] SMS webhook configured (`/webhook/sms`)
- [ ] Entry added to `clients.json`
- [ ] Missed call flow tested
- [ ] Two-way SMS tested
- [ ] Client notified with their new number

**Total time:** ~5 minutes per client

---

## Common Issues

**Tradie's mobile rings but immediately goes to voicemail**
- Their phone is set to divert after fewer rings than our 20-second timeout
- Ask tradie to increase their voicemail timeout (Settings → Phone on iPhone, or via carrier)
- Alternatively, set `timeout=15` in the `Dial` TwiML in `app.py`

**Client changes their mobile number**
- Update `tradie_mobile` in `clients.json` — takes effect immediately

**Client wants to change their booking link**
- Update `booking_link` in `clients.json` — takes effect immediately

**Client wants to pause the service**
- Either remove them from `clients.json`, or in Twilio console set the number to "No webhook" temporarily
