import os
import logging
import threading
from datetime import datetime, timezone
from functools import wraps
from urllib.parse import urlencode

from flask import Flask, request, abort
from werkzeug.middleware.proxy_fix import ProxyFix
from twilio.twiml.voice_response import VoiceResponse, Dial
from twilio.rest import Client
from twilio.request_validator import RequestValidator

from config import (
    get_client_by_twilio_number,
    get_client_by_id,
    get_all_clients,
    normalize_phone,
)
from conversation import ConversationTracker

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("logs/app.log"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# App + Twilio client
# ---------------------------------------------------------------------------
app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "")
STATS_TOKEN = os.environ.get("STATS_TOKEN", "")
TEST_MODE = os.environ.get("TEST_MODE", "false").lower() == "true"
VALIDATE_TWILIO = os.environ.get("VALIDATE_TWILIO", "true").lower() == "true"

if not TWILIO_ACCOUNT_SID or not TWILIO_AUTH_TOKEN:
    log.error("TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN must be set as environment variables")

twilio = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN) if TWILIO_ACCOUNT_SID else None
tracker = ConversationTracker()

if TEST_MODE:
    log.warning("TEST_MODE enabled - SMS sends will be logged but NOT sent via Twilio")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def send_sms(to: str, from_: str, body: str, client_id: str = "", direction: str = ""):
    """Send SMS via Twilio (or log-only in TEST_MODE)."""
    log.info(f"SMS [{direction}] {from_} -> {to}: {body[:80]!r}")
    if TEST_MODE:
        return
    if not twilio:
        log.error("Twilio client not configured - check TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN")
        return
    try:
        twilio.messages.create(to=to, from_=from_, body=body)
        if client_id and direction:
            tracker.log_event(client_id, direction)
    except Exception as e:
        log.error(f"SMS send failed ({from_} -> {to}): {e}")


def local_time() -> str:
    """Return current time formatted for Australia display."""
    now = datetime.now()
    return now.strftime("%-I:%M%p").lower() if os.name != "nt" else now.strftime("%I:%M%p").lstrip("0")


def twilio_required(f):
    """Reject requests that don't carry a valid Twilio signature."""
    @wraps(f)
    def wrapped(*args, **kwargs):
        if VALIDATE_TWILIO and TWILIO_AUTH_TOKEN:
            validator = RequestValidator(TWILIO_AUTH_TOKEN)
            url = request.url
            signature = request.headers.get("X-Twilio-Signature", "")
            if not validator.validate(url, request.form, signature):
                log.warning(f"Invalid Twilio signature on {request.path} from {request.remote_addr}")
                abort(403)
        return f(*args, **kwargs)
    return wrapped


# ---------------------------------------------------------------------------
# Webhook: incoming call
# ---------------------------------------------------------------------------
@app.route("/webhook/voice", methods=["POST"])
@twilio_required
def handle_voice():
    """Forward call to tradie. On no-answer, the action URL triggers missed-call flow."""
    to_number = normalize_phone(request.form.get("To", ""))
    from_number = normalize_phone(request.form.get("From", ""))

    client = get_client_by_twilio_number(to_number)
    if not client:
        log.warning(f"Incoming call to unknown number: {to_number}")
        r = VoiceResponse()
        r.say("This number is not configured.")
        r.hangup()
        return str(r), 200, {"Content-Type": "text/xml"}

    log.info(f"Call: {from_number} -> {to_number} ({client['tradie_name']})")

    action_qs = urlencode({
        "client_id": client["id"],
        "customer": from_number,
        "twilio_number": to_number,
    })
    r = VoiceResponse()
    dial = Dial(
        timeout=20,
        action=f"/webhook/call-status?{action_qs}",
        method="POST",
    )
    dial.number(client["tradie_mobile"])
    r.append(dial)
    return str(r), 200, {"Content-Type": "text/xml"}


# ---------------------------------------------------------------------------
# Webhook: call completed / no-answer
# ---------------------------------------------------------------------------
@app.route("/webhook/call-status", methods=["POST"])
@twilio_required
def handle_call_status():
    """Detect missed calls and fire auto-SMS to customer + alert to tradie."""
    dial_status = request.form.get("DialCallStatus", "")
    client_id = request.args.get("client_id", "")
    customer_number = request.args.get("customer", "")
    twilio_number = request.args.get("twilio_number", "")

    log.info(f"Call status={dial_status} client={client_id} customer={customer_number}")

    r = VoiceResponse()

    if dial_status in ("no-answer", "busy", "failed", "canceled"):
        client = get_client_by_id(client_id)
        if client:
            # Play brief message while SMS sends in background
            r.say(
                f"{client['tradie_name']} is currently on a job. "
                "We're sending you a text now with options. Talk soon!",
                voice="alice",
            )
            threading.Thread(
                target=_send_missed_call_sms,
                args=(client, customer_number, twilio_number),
                daemon=True,
            ).start()

    r.hangup()
    return str(r), 200, {"Content-Type": "text/xml"}


def _send_missed_call_sms(client: dict, customer_number: str, twilio_number: str):
    now_str = local_time()
    booking = client.get("booking_link", "")
    name = client["tradie_name"]

    # Auto-reply to customer
    customer_msg = (
        f"Hey! Just missed your call - on a job right now but I'll call you back within the hour.\n\n"
        f"-> Text me what you need\n"
        f"-> Book here: {booking}\n\n"
        f"- {name}"
    )
    send_sms(
        to=customer_number,
        from_=twilio_number or client["twilio_number"],
        body=customer_msg,
        client_id=client["id"],
        direction="sms_sent",
    )

    # Alert to tradie
    tradie_msg = f"MISSED CALL from {customer_number} at {now_str}\nAuto-reply sent. Call them back ASAP."
    send_sms(
        to=client["tradie_mobile"],
        from_=twilio_number or client["twilio_number"],
        body=tradie_msg,
        client_id=client["id"],
        direction="sms_sent",
    )

    tracker.log_event(client["id"], "missed_call")
    log.info(f"Missed call flow complete for {customer_number} -> {name}")


# ---------------------------------------------------------------------------
# Webhook: SMS routing (customer <-> tradie)
# ---------------------------------------------------------------------------
@app.route("/webhook/sms", methods=["POST"])
@twilio_required
def handle_sms():
    """Route SMS both ways: customer->tradie and tradie->customer."""
    from_number = normalize_phone(request.form.get("From", ""))
    to_number = normalize_phone(request.form.get("To", ""))
    body = request.form.get("Body", "").strip()

    client = get_client_by_twilio_number(to_number)
    if not client:
        log.warning(f"SMS to unknown Twilio number: {to_number}")
        return "", 200

    tradie_mobile = normalize_phone(client["tradie_mobile"])

    if from_number == tradie_mobile:
        # Tradie replying -> route to most recent active customer
        customer = tracker.get_recent_customer(to_number)
        if not customer:
            log.info(f"No active conversation for {tradie_mobile} ({client['tradie_name']})")
            send_sms(
                to=tradie_mobile,
                from_=to_number,
                body="No active customer conversation (expires after 2hrs). Ask the customer to text again.",
            )
            return "", 200

        log.info(f"Tradie reply: {tradie_mobile} -> {customer}: {body[:60]!r}")
        send_sms(
            to=customer,
            from_=to_number,
            body=body,
            client_id=client["id"],
            direction="sms_sent",
        )
    else:
        # Customer texting in -> forward to tradie
        tracker.update_conversation(to_number, from_number)
        tracker.log_event(client["id"], "sms_received")

        forward_msg = f"MSG from {from_number}:\n\"{body}\"\n\nReply to this text -> goes back to them."
        log.info(f"Customer msg: {from_number} -> {tradie_mobile}: {body[:60]!r}")
        send_sms(
            to=tradie_mobile,
            from_=to_number,
            body=forward_msg,
            client_id=client["id"],
            direction="sms_sent",
        )

    return "", 200


# ---------------------------------------------------------------------------
# Stats endpoint (basic auth via token)
# ---------------------------------------------------------------------------
@app.route("/stats")
def stats():
    token = request.args.get("token", "")
    if STATS_TOKEN and token != STATS_TOKEN:
        abort(403)

    lines = [f"MONTHLY STATS - {datetime.now().strftime('%B %Y')}\n"]
    for client in get_all_clients():
        s = tracker.get_monthly_stats(client["id"])
        lines.append(f"CLIENT: {client['tradie_name']} ({client['id']})")
        lines.append(f"  Missed calls : {s.get('missed_call', 0)}")
        lines.append(f"  SMS sent     : {s.get('sms_sent', 0)}")
        lines.append(f"  SMS received : {s.get('sms_received', 0)}")
        lines.append("")

    return "\n".join(lines), 200, {"Content-Type": "text/plain; charset=utf-8"}


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------
@app.route("/health")
def health():
    return {"status": "ok", "clients": len(get_all_clients())}, 200


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
