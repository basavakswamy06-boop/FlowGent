# 1. Early environment variable loading
print("FLOWGENT BACKEND IS STARTING EXECUTION (MVP Architecture)...")
from dotenv import load_dotenv
load_dotenv()

import os
import json
import uuid
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, UploadFile, File, Form, HTTPException, Request, Body, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

os.makedirs("static", exist_ok=True)

# New MVP Engines
from core.db import init_db
from core.analytics import track_event
from engines.category_classifier import classify_category
from engines.discovery_engine import discover_products
from engines.recommendation_ranker import rank_products
from engines.taste_engine import get_profile, _save_profile
from engines.explanation_engine import generate_explanation
from engines.swap_engine import get_swap_recommendation
from tools.auth_helper import verify_firebase_token
from tools.db_helper import get_price_history, create_price_alert, save_comparison_to_db, get_comparison_by_slug
from orchestrator import AgentOrchestrator
from tools.gemini_vision import GeminiVisionExtractor

async def rate_limit_dependency(request: Request):
    pass # Disabled rate limiting for MVP scale



app = FastAPI(title="FlowGent Premium Voice Shopping API")

# Add CORS middleware config to allow easy local and cross-origin testing
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Startup hook to initialize DB pools
@app.on_event("startup")
async def startup_event():
    print("[Main] Initializing SQLite MVP database...")
    init_db()

# Serve frontend
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def root():
    return FileResponse("static/index.html")

@app.get("/health")
async def health():
    return {"status": "ok", "version": "2.0.0", "storage": "pgvector_postgres"}

# ── 1. AGENT Rest Execution (run-agent) ──────────────────────────────────────

class AgentRequest(BaseModel):
    message: str | None = None

@app.post("/run-agent", dependencies=[Depends(rate_limit_dependency)])
async def run_agent_endpoint(
    req: AgentRequest | None = Body(default=None),
    mode: str | None = Query(default=None),
    user: dict = Depends(verify_firebase_token),
):
    """Runs a query directly through the orchestrator asynchronously, returning the card results."""
    if mode == "game_sync":
        try:
            from tools.igdb_sync import sync_games_to_db
            result = await sync_games_to_db()
            return {"status": "success", **result}
        except Exception as e:
            import traceback
            traceback.print_exc()
            raise HTTPException(status_code=500, detail=str(e))

    if not req or not req.message:
        raise HTTPException(status_code=400, detail="message is required unless mode=game_sync")

    user_id = user["uid"]
    orchestrator = AgentOrchestrator(user_id=user_id)
    try:
        result = await orchestrator.handle_message(req.message)
        return result
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

# ── 2. MULTIMODAL IMAGE UPLOAD (upload-photo) ────────────────────────────────

@app.post("/upload-photo", dependencies=[Depends(rate_limit_dependency)])
async def upload_photo_endpoint(
    file: UploadFile = File(...),
    user: dict = Depends(verify_firebase_token)
):
    """
    Accepts an uploaded image file (spec sheets, laptop boxes, stickers),
    runs OCR spec extraction via Gemini Vision, searches Google Shopping,
    and returns compared product cards.
    """
    user_id = user["uid"]
    
    # Read file bytes
    contents = await file.read()
    mime_type = file.content_type or "image/jpeg"

    # 1. Run vision extractor
    extractor = GeminiVisionExtractor()
    extracted_data = await extractor.extract_product(contents, mime_type)
    
    query = extracted_data.get("search_query") or extracted_data.get("product_name")
    if not query:
        raise HTTPException(status_code=400, detail="Could not recognize product specs from this image.")

    print(f"[Main] Extracted search query from image upload: '{query}'")

    # 2. Run orchestrator search & return results
    orchestrator = AgentOrchestrator(user_id=user_id)
    try:
        # Prompt the agent with the search query extracted
        agent_response = await orchestrator.handle_message(f"Compare and find prices for {query}")
        return {
            "extracted_specs": extracted_data,
            "agent_response": agent_response
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch cards: {str(e)}")

# ── 3. PRICE DROP ALERT SUBSCRIPTION ─────────────────────────────────────────

class AlertSubscriptionRequest(BaseModel):
    product_id: str
    product_name: str
    target_price: float
    email: str = None
    whatsapp: str = None
    channel: str = "both"  # "email", "whatsapp", "both"

@app.post("/subscribe-alert", dependencies=[Depends(rate_limit_dependency)])
async def subscribe_alert_endpoint(req: AlertSubscriptionRequest, user: dict = Depends(verify_firebase_token)):
    user_id = user["uid"]
    
    # Ensure at least one alert destination is provided
    email = req.email or (user.get("email") if req.channel in ("email", "both") else None)
    whatsapp = req.whatsapp

    if not email and not whatsapp:
        raise HTTPException(status_code=400, detail="Please provide either email or WhatsApp number for alerts.")

    alert_id = await create_price_alert(
        user_id=user_id,
        product_id=req.product_id,
        product_name=req.product_name,
        target_price=req.target_price,
        email=email,
        whatsapp=whatsapp,
        channel=req.channel
    )

    if not alert_id:
        raise HTTPException(status_code=500, detail="Failed to create price alert subscription.")

    # Dispatch production email/whatsapp confirmation immediately
    try:
        from agents.notification_agent import dispatch_notification
        confirm_content = {
            "subject": f"🔔 Price Alert Activated: {req.product_name}",
            "email_html": f"""
                <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #e2e8f0; border-radius: 12px; background-color: #f8fafc;">
                    <h2 style="color: #0ea5e9;">FlowGent Price Alert Set!</h2>
                    <p>Hello,</p>
                    <p>We have successfully registered your price drop alert tracker.</p>
                    <table style="width: 100%; border-collapse: collapse; margin: 20px 0;">
                        <tr>
                            <td style="padding: 8px 0; font-weight: bold; color: #475569;">Product:</td>
                            <td style="padding: 8px 0; color: #0f172a;">{req.product_name}</td>
                        </tr>
                        <tr>
                            <td style="padding: 8px 0; font-weight: bold; color: #475569;">Target Price:</td>
                            <td style="padding: 8px 0; font-weight: bold; color: #0ea5e9;">₹{req.target_price:,.0f}</td>
                        </tr>
                    </table>
                    <p>The moment the product price drops to or below your target, we will send you an instant notification link to grab the deal.</p>
                    <hr style="border: 0; border-top: 1px solid #e2e8f0; margin: 20px 0;" />
                    <p style="font-size: 11px; color: #94a3b8;">This is an automated message from FlowGent Premium Shopping Assistant.</p>
                </div>
            """,
            "whatsapp_text": f"🔔 FlowGent Alert Set! We are tracking '{req.product_name}' for you. We will alert you immediately if the price falls to ₹{req.target_price:,.0f} or lower! 🚀"
        }
        recipient_info = {
            "channel": req.channel,
            "notify_email": email,
            "notify_whatsapp": whatsapp
        }
        import asyncio
        asyncio.create_task(dispatch_notification(recipient_info, confirm_content))
    except Exception as e:
        print(f"[Main] Warning: Could not trigger instant alert dispatch ({e})")

    return {
        "status": "success",
        "alert_id": alert_id,
        "message": f"Successfully subscribed to price alerts for {req.product_name}!"
    }

# ── 4. PRICE HISTORY GRAPH (GET) ──────────────────────────────────────────────

@app.get("/price-history/{product_id}", dependencies=[Depends(rate_limit_dependency)])
async def get_price_history_endpoint(product_id: str):
    """Fetches historical price list for visual line graphs or sparklines."""
    history = await get_price_history(product_id)
    # Format dates
    formatted = []
    for h in history:
        date_str = h["recorded_at"].strftime("%Y-%m-%d") if hasattr(h["recorded_at"], "strftime") else str(h["recorded_at"])
        formatted.append({
            "store": h["store"],
            "price": float(h["price"]),
            "date": date_str
        })
    return formatted

# ── 5. USER INTERACTION COLLECTOR (POST) ─────────────────────────────────────

class InteractionRequest(BaseModel):
    product_id: str
    interaction_type: str  # "click", "hover", "swap", "buy"
    dwell_time: int = 0    # in seconds

@app.post("/interaction", dependencies=[Depends(rate_limit_dependency)])
async def interaction_endpoint(req: InteractionRequest, user: dict = Depends(verify_firebase_token)):
    """Logs implicit signals (dwell time, swaps, click) to update collaborative filtering."""
    user_id = user["uid"]
    await record_interaction(
        user_id=user_id,
        product_id=req.product_id,
        interaction_type=req.interaction_type,
        dwell_time=req.dwell_time
    )
    return {"status": "recorded"}

# ── 6. RECOMMENDATIONS FOR USER (GET) ─────────────────────────────────────────

@app.get("/recommendations", dependencies=[Depends(rate_limit_dependency)])
async def get_recommendations_endpoint(
    q: str = "laptop",
    limit: int = 5,
    user: dict = Depends(verify_firebase_token)
):
    """Fetches hybrid recommendation list using FAISS + Taste Profile MVP."""
    user_id = user["uid"]
    
    try:
        category = classify_category(q)
        profile = get_profile(user_id)
        
        # Discover products based on rules
        found = discover_products(category=category, limit=50)
        
        # Rank via MVP RecommendationRanker
        ranked = rank_products(found, profile, query=q)
        
        # Apply explanations
        for p in ranked:
            p["explanation"] = generate_explanation(p)
            
        return ranked[:limit]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── 7. SHAREABLE COMPARISONS REST ENDPOINTS ──────────────────────────────────

class SaveComparisonRequest(BaseModel):
    title: str
    product_1_id: str
    product_2_id: str
    comparison_data: dict

@app.post("/save-comparison", dependencies=[Depends(rate_limit_dependency)])
async def save_comparison_endpoint(req: SaveComparisonRequest):
    """Generates a clean slug and saves the current comparison matrix to the DB."""
    import re
    # clean title for slug: replace non-alphanumeric with -
    cleaned = re.sub(r'[^a-zA-Z0-9\s-]', '', req.title).lower().strip()
    slug_base = re.sub(r'[\s-]+', '-', cleaned)
    random_suffix = uuid.uuid4().hex[:6]
    slug = f"{slug_base}-{random_suffix}" if slug_base else f"compare-{random_suffix}"

    success = await save_comparison_to_db(
        slug=slug,
        title=req.title,
        p1_id=req.product_1_id,
        p2_id=req.product_2_id,
        data=req.comparison_data
    )
    if not success:
        raise HTTPException(status_code=500, detail="Failed to save comparison.")
    return {
        "slug": slug,
        "share_url": f"/comparison/{slug}"
    }

@app.get("/comparison/{slug}")
async def render_comparison_page(slug: str):
    """Serve the root index.html; the client side JS will parse the slug and render it."""
    # Ensure file exists
    if os.path.exists("static/index.html"):
        return FileResponse("static/index.html")
    return FileResponse("index.html")

@app.get("/api/comparison/{slug}", dependencies=[Depends(rate_limit_dependency)])
async def get_comparison_api_endpoint(slug: str):
    """Fetch raw saved comparison by slug."""
    comp = await get_comparison_by_slug(slug)
    if not comp:
        raise HTTPException(status_code=404, detail="Comparison not found.")
    return comp

# ── 8. DETAILED USER INTERACTION LOGGING ENDPOINT ───────────────────────────

class UserInteractionRequest(BaseModel):
    product_id: str
    interaction_type: str  # "card_view", "swap", "buy_click"
    dwell_time: int = 0

@app.post("/log-interaction", dependencies=[Depends(rate_limit_dependency)])
async def log_interaction_endpoint(req: UserInteractionRequest, user: dict = Depends(verify_firebase_token)):
    """Logs detailed user interaction events (card_view, swap, buy_click) to the DB."""
    user_id = user["uid"]
    
    # Map frontend interactions to our DB schema
    action = "view"
    if req.interaction_type == "card_view":
        action = "view"
    elif req.interaction_type == "swap":
        action = "swap"
    elif req.interaction_type == "buy_click":
        action = "purchase"
        
    from core.db import get_db_connection
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO interactions (user_id, product_id, action) VALUES (?, ?, ?)",
        (user_id, req.product_id, action)
    )
    conn.commit()
    conn.close()
    
    track_event(user_id, "interaction_logged", {"action": action, "product_id": req.product_id})
    return {"status": "success"}

# ── 9. EXISTING WEBSOCKET ENDPOINT ───────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    
    # We allow the websocket client to optionally authenticate immediately
    user_id = "anonymous_user"
    orchestrator = AgentOrchestrator(user_id=user_id)

    try:
        while True:
            raw = await websocket.receive_text()
            message = json.loads(raw)
            action = message.get("action")

            # Check if client passed token to authenticate the session
            if action == "auth" and message.get("token"):
                try:
                    # Verify token manually
                    from fastapi.security import HTTPAuthorizationCredentials
                    cred = HTTPAuthorizationCredentials(scheme="Bearer", credentials=message["token"])
                    user_data = await verify_firebase_token(cred)
                    user_id = user_data["uid"]
                    orchestrator = AgentOrchestrator(user_id=user_id)
                    await websocket.send_text(json.dumps({
                        "stage": "auth_success",
                        "user": user_data
                    }))
                except Exception as e:
                    await websocket.send_text(json.dumps({
                        "stage": "auth_error",
                        "message": str(e)
                    }))
                continue

            # Send "thinking" indicator first
            await websocket.send_text(json.dumps({"stage": "thinking"}))

            if action == "message":
                result = await orchestrator.handle_message(message["text"])
                await websocket.send_text(json.dumps(result))

            elif action == "swap":
                result = await orchestrator.swap_product(message["keep_product_id"])
                await websocket.send_text(json.dumps(result))

            elif action == "buy":
                result = await orchestrator.get_purchase_options(message["product_id"])
                await websocket.send_text(json.dumps(result))

            else:
                await websocket.send_text(json.dumps({
                    "stage": "error",
                    "voice_response": "Unknown action"
                }))

    except WebSocketDisconnect:
        print("Client disconnected")
    except Exception as e:
        import traceback
        traceback.print_exc()
        await websocket.send_text(json.dumps({
            "stage": "error",
            "voice_response": f"Server error: {str(e)}"
        }))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)
