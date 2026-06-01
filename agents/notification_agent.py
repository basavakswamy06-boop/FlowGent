import os
import json
import asyncio
try:
    import asyncpg
except ImportError:
    asyncpg = None
import httpx
from datetime import datetime, timedelta
from dotenv import load_dotenv
import google.generativeai as genai

load_dotenv()

# Set up Gemini config using available API key
api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
genai.configure(api_key=api_key)

DB_URL          = os.getenv("DATABASE_URL")
SENDGRID_KEY    = os.getenv("SENDGRID_API_KEY")
TWILIO_SID      = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_TOKEN    = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_WA_FROM  = os.getenv("TWILIO_WHATSAPP_FROM")  # whatsapp:+14155238886
FROM_EMAIL      = os.getenv("FROM_EMAIL")             # alerts@yourdomain.com

MODEL_NAME = "gemini-2.5-flash"  # fallback safe model name

model = genai.GenerativeModel(MODEL_NAME)

# ── 1. PRICE DROP ALERT CHECKER ──────────────────────────────────────────────

async def run_price_alert_checks():
    """
    Called by Cloud Scheduler daily.
    Checks every active alert subscription against latest price.
    Fires notification if current price <= target price.
    """
    if not asyncpg:
        print("[NotificationAgent] asyncpg not installed, skipping alert checks.")
        return
    conn = await asyncpg.connect(DB_URL)
    try:
        alerts = await conn.fetch("""
            SELECT pa.*, 
                   ph.price AS current_price,
                   ph.store AS cheapest_store
            FROM price_alerts pa
            JOIN LATERAL (
                SELECT price, store FROM price_history
                WHERE product_id = pa.product_id
                ORDER BY recorded_at DESC LIMIT 1
            ) ph ON TRUE
            WHERE pa.is_active = TRUE
        """)

        for alert in alerts:
            if alert["current_price"] <= alert["target_price"]:
                content = await generate_alert_message(
                    product_name=alert["product_name"],
                    current_price=float(alert["current_price"]),
                    target_price=float(alert["target_price"]),
                    store=alert["cheapest_store"],
                    alert_type="price_drop"
                )
                await dispatch_notification(alert, content)

                # Deactivate after firing so user isn't spammed
                await conn.execute(
                    "UPDATE price_alerts SET is_active = FALSE WHERE id = $1",
                    alert["id"]
                )
    finally:
        await conn.close()


# ── 2. TRENDING PRICE DIGEST ─────────────────────────────────────────────────

async def run_trending_digest():
    """
    Called by Cloud Scheduler weekly (every Monday 9am IST).
    Detects products with significant price drops in last 7 days.
    Sends personalised digest to opted-in users.
    """
    if not asyncpg:
        print("[NotificationAgent] asyncpg not installed, skipping trending digest.")
        return
    conn = await asyncpg.connect(DB_URL)
    try:
        # Find products where price dropped > 8% in last 7 days
        trending_drops = await conn.fetch("""
            SELECT 
                product_id,
                product_name,
                MIN(price) AS current_low,
                MAX(price) AS week_high,
                ROUND(((MAX(price) - MIN(price)) / MAX(price)) * 100, 1) AS drop_pct,
                (SELECT store FROM price_history p2 
                 WHERE p2.product_id = p1.product_id 
                 ORDER BY recorded_at DESC LIMIT 1) AS cheapest_store
            FROM price_history p1
            WHERE recorded_at >= NOW() - INTERVAL '7 days'
            GROUP BY product_id, product_name
            HAVING ((MAX(price) - MIN(price)) / MAX(price)) * 100 >= 8
            ORDER BY drop_pct DESC
            LIMIT 10
        """)

        if not trending_drops:
            return

        # Get all users opted into weekly digest
        users = await conn.fetch("""
            SELECT DISTINCT user_id, notify_email, notify_whatsapp, channel
            FROM price_alerts
            WHERE is_active = TRUE
        """)

        for user in users:
            content = await generate_digest_message(
                trending_drops=list(trending_drops),
                user_id=user["user_id"]
            )
            await dispatch_notification(user, content)

    finally:
        await conn.close()


# ── 3. GEMINI MESSAGE WRITER ──────────────────────────────────────────────────

async def generate_alert_message(
    product_name: str,
    current_price: float,
    target_price: float,
    store: str,
    alert_type: str
) -> dict:
    """
    Uses Gemini to write a natural, personalised notification message.
    Returns dict with 'subject', 'email_html', 'whatsapp_text'.
    """
    prompt = f"""
You are writing a price alert notification for an Indian e-commerce user.
Be concise, warm, and action-oriented. Use INR formatting.

Alert type: {alert_type}
Product: {product_name}
Current price: ₹{current_price:,.0f}
User's target price: ₹{target_price:,.0f}
Cheapest store right now: {store}
Savings vs target: ₹{(target_price - current_price):,.0f}

Generate JSON with exactly these keys:
{{
  "subject": "Email subject line (under 60 chars)",
  "email_html": "Clean HTML email body (3-4 short paragraphs, include a bold CTA button placeholder: <a href='{{LINK}}'>Buy now on {store}</a>)",
  "whatsapp_text": "WhatsApp message (plain text, under 200 chars, conversational, include price and store name, end with a relevant emoji)"
}}

Return ONLY the JSON. No markdown fences.
"""
    try:
        response = await model.generate_content_async(prompt)
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()
        return json.loads(raw)
    except Exception as e:
        print(f"[NotificationAgent] Error generating alert content via Gemini: {e}")
        return {
            "subject": f"Price drop alert: {product_name}",
            "email_html": f"<p>Good news! {product_name} is now ₹{current_price:,.0f} on {store}.</p>",
            "whatsapp_text": f"Price drop! {product_name} is now ₹{current_price:,.0f} on {store}. Grab it now!"
        }


async def generate_digest_message(trending_drops: list, user_id: str) -> dict:
    """
    Generates a weekly trending digest with Gemini.
    """
    drops_summary = "\n".join([
        f"- {r['product_name']}: dropped {r['drop_pct']}% to ₹{r['current_low']:,.0f} (was ₹{r['week_high']:,.0f}) on {r['cheapest_store']}"
        for r in trending_drops[:5]
    ])

    prompt = f"""
You are writing a weekly price trends digest for an Indian shopper.
Be enthusiastic but concise. Highlight the best deals.

This week's top price drops:
{drops_summary}

Generate JSON with exactly these keys:
{{
  "subject": "Email subject (exciting, under 60 chars, mention best deal)",
  "email_html": "HTML digest (use a simple table or list for the drops, friendly intro paragraph)",
  "whatsapp_text": "WhatsApp digest (plain text, max 300 chars, list top 3 drops, use line breaks, end with fire emoji)"
}}

Return ONLY the JSON. No markdown fences.
"""
    try:
        response = await model.generate_content_async(prompt)
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()
        return json.loads(raw)
    except Exception as e:
        print(f"[NotificationAgent] Error generating digest content via Gemini: {e}")
        product_lines = "\n".join([f"• {r['product_name']} — dropped {r['drop_pct']}%" for r in trending_drops[:3]])
        return {
            "subject": "This week's top price drops for you",
            "email_html": f"<p>Top deals this week:</p><pre>{drops_summary}</pre>",
            "whatsapp_text": f"This week's top drops:\n{product_lines}\n🔥"
        }


# ── 4. CHANNEL DISPATCHER ─────────────────────────────────────────────────────

async def dispatch_notification(recipient: dict, content: dict):
    """Routes to email, WhatsApp, or both based on recipient preference."""
    channel = recipient.get("channel", "both")
    tasks = []

    if channel in ("email", "both") and recipient.get("notify_email"):
        tasks.append(send_email(
            to_email=recipient["notify_email"],
            subject=content["subject"],
            html_body=content["email_html"]
        ))

    if channel in ("whatsapp", "both") and recipient.get("notify_whatsapp"):
        tasks.append(send_whatsapp(
            to_number=recipient["notify_whatsapp"],
            message=content["whatsapp_text"]
        ))

    if tasks:
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for r in results:
            if isinstance(r, Exception):
                print(f"Notification dispatch error: {r}")


# ── 5. EMAIL VIA SENDGRID ─────────────────────────────────────────────────────

async def send_email(to_email: str, subject: str, html_body: str):
    """Send email via SendGrid API or mock fallback."""
    if not SENDGRID_KEY or not FROM_EMAIL:
        print(f"[NotificationAgent MOCK EMAIL] To: {to_email} | Subject: {subject} | HTML: {html_body[:100]}...")
        return
        
    payload = {
        "personalizations": [{"to": [{"email": to_email}]}],
        "from": {"email": FROM_EMAIL, "name": "AgentShop Alerts"},
        "subject": subject,
        "content": [{"type": "text/html", "value": html_body}]
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://api.sendgrid.com/v3/mail/send",
            json=payload,
            headers={
                "Authorization": f"Bearer {SENDGRID_KEY}",
                "Content-Type": "application/json"
            },
            timeout=10.0
        )
        resp.raise_for_status()
        print(f"Email sent to {to_email} — status {resp.status_code}")


# ── 6. WHATSAPP VIA TWILIO ────────────────────────────────────────────────────

async def send_whatsapp(to_number: str, message: str):
    """
    Send WhatsApp message via Twilio or mock fallback.
    to_number must be in E.164 format: +919876543210
    Twilio sandbox: from whatsapp:+14155238886
    """
    if not TWILIO_SID or not TWILIO_TOKEN or not TWILIO_WA_FROM:
        print(f"[NotificationAgent MOCK WHATSAPP] To: {to_number} | Body: {message}")
        return
        
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_SID}/Messages.json",
            data={
                "From": TWILIO_WA_FROM,            # whatsapp:+14155238886
                "To": f"whatsapp:{to_number}",
                "Body": message
            },
            auth=(TWILIO_SID, TWILIO_TOKEN),
            timeout=10.0
        )
        resp.raise_for_status()
        print(f"WhatsApp sent to {to_number} — SID {resp.json().get('sid')}")


# ── 7. ENTRY POINTS (called by Cloud Scheduler) ───────────────────────────────

if __name__ == "__main__":
    import sys
    mode = sys.argv[1] if len(sys.argv) > 1 else "alerts"

    if mode == "alerts":
        asyncio.run(run_price_alert_checks())
    elif mode == "digest":
        asyncio.run(run_trending_digest())
    else:
        print(f"Unknown mode: {mode}. Use 'alerts' or 'digest'.")
