# Voice AI Multi-Agent Product Comparison App
## Complete Build Guide: Google ADK → Docker → Cloud Run

---

## What you're building

A voice-first web app with 4 AI agents:
- **Agent 1 (Intake)** — Understands what you want via voice
- **Agent 2 (Discovery)** — Searches and fetches products + specs
- **Agent 3 (Comparison)** — Renders side-by-side premium cards
- **Agent 4 (Purchase)** — Finds cheapest store with bank discounts

**Stack:** Python + Google ADK + Gemini 2.0 + FastAPI + WebSocket + Docker + Cloud Run

---

## Phase 1 — Prerequisites & Accounts

### 1.1 Install tools on your machine

```bash
# Python 3.11+
python --version   # should show 3.11 or higher

# Node (for frontend dev, optional)
node --version

# Docker Desktop
docker --version

# Google Cloud CLI
# Download from: https://cloud.google.com/sdk/docs/install
gcloud --version
```

### 1.2 API Keys you need

| Service | What it does | Free tier |
|---|---|---|
| Google AI Studio (Gemini) | LLM backbone for all agents | Yes — 1M tokens/day |
| Google Cloud (STT + TTS) | Voice in and out | $300 free credits |
| SerpAPI | Google Shopping product search | 100 searches/month free |

**Get Gemini API key:**
1. Go to https://aistudio.google.com
2. Click "Get API Key" → Create API Key
3. Copy it

**Get SerpAPI key:**
1. Go to https://serpapi.com
2. Sign up → Dashboard → API Key

**Set up Google Cloud:**
```bash
gcloud auth login
gcloud projects create voice-agent-demo-001
gcloud config set project voice-agent-demo-001
gcloud services enable \
  speech.googleapis.com \
  texttospeech.googleapis.com \
  run.googleapis.com \
  containerregistry.googleapis.com \
  artifactregistry.googleapis.com
```

---

## Phase 2 — Project Structure

Create this exact folder structure:

```
voice-agent-app/
├── agents/
│   ├── __init__.py
│   ├── intake_agent.py          # Agent 1: voice → intent
│   ├── discovery_agent.py       # Agent 2: product search
│   ├── comparison_agent.py      # Agent 3: compare + rank specs
│   └── purchase_agent.py        # Agent 4: price routing
├── tools/
│   ├── __init__.py
│   ├── product_search.py        # SerpAPI wrapper
│   └── price_scraper.py         # Multi-store price tool
├── static/
│   └── index.html               # Full frontend (single file)
├── main.py                      # FastAPI app + WebSocket
├── orchestrator.py              # Coordinates all 4 agents
├── requirements.txt
├── Dockerfile
├── docker-compose.yml           # For local development
├── .env                         # Your API keys (never commit this)
├── .env.example                 # Template to share
└── .gitignore
```

```bash
# Create the structure
mkdir voice-agent-app && cd voice-agent-app
mkdir agents tools static
touch agents/__init__.py tools/__init__.py
touch main.py orchestrator.py requirements.txt Dockerfile docker-compose.yml .env .env.example .gitignore
touch agents/intake_agent.py agents/discovery_agent.py agents/comparison_agent.py agents/purchase_agent.py
touch tools/product_search.py tools/price_scraper.py
touch static/index.html
```

---

## Phase 3 — Environment & Dependencies

### 3.1 `.env` file

```bash
# .env
GEMINI_API_KEY=your_gemini_api_key_here
SERPAPI_KEY=your_serpapi_key_here
GOOGLE_CLOUD_PROJECT=voice-agent-demo-001
```

### 3.2 `.env.example`

```bash
GEMINI_API_KEY=
SERPAPI_KEY=
GOOGLE_CLOUD_PROJECT=
```

### 3.3 `.gitignore`

```
.env
__pycache__/
*.pyc
.DS_Store
venv/
node_modules/
```

### 3.4 `requirements.txt`

```txt
fastapi==0.115.0
uvicorn[standard]==0.30.6
websockets==13.0
google-generativeai==0.8.3
google-cloud-speech==2.27.0
google-cloud-texttospeech==2.17.2
serpapi==0.1.5
httpx==0.27.2
python-dotenv==1.0.1
pydantic==2.9.2
aiofiles==24.1.0
```

```bash
# Create virtual environment and install
python -m venv venv
source venv/bin/activate          # Mac/Linux
# venv\Scripts\activate           # Windows

pip install -r requirements.txt
```

---

## Phase 4 — Tools Layer (shared across agents)

### 4.1 `tools/product_search.py`

This fetches real products from Google Shopping via SerpAPI.

```python
import httpx
import os
from typing import Optional

SERPAPI_KEY = os.getenv("SERPAPI_KEY")

async def search_products(query: str, category: str = "", budget_inr: Optional[int] = None) -> list[dict]:
    """
    Search Google Shopping for products matching query.
    Returns list of products with name, price, specs, image, link.
    """
    search_query = f"{category} {query}".strip()
    if budget_inr:
        search_query += f" under {budget_inr}"

    params = {
        "engine": "google_shopping",
        "q": search_query,
        "api_key": SERPAPI_KEY,
        "num": 6,
        "gl": "in",        # India
        "hl": "en",
        "currency": "INR"
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get("https://serpapi.com/search", params=params)
        data = response.json()

    results = []
    shopping_results = data.get("shopping_results", [])

    for item in shopping_results[:6]:
        results.append({
            "name": item.get("title", "Unknown"),
            "price": item.get("price", "N/A"),
            "price_numeric": extract_price(item.get("price", "0")),
            "source": item.get("source", ""),
            "link": item.get("link", "#"),
            "image": item.get("thumbnail", ""),
            "rating": item.get("rating", 0),
            "reviews": item.get("reviews", 0),
        })

    return results


def extract_price(price_str: str) -> float:
    """Extract numeric value from price string like '₹89,990'"""
    try:
        cleaned = price_str.replace("₹", "").replace(",", "").replace("$", "").strip()
        return float(cleaned.split()[0])
    except:
        return 0.0
```

### 4.2 `tools/price_scraper.py`

Multi-store price comparison tool.

```python
import httpx
import os
from typing import Optional

SERPAPI_KEY = os.getenv("SERPAPI_KEY")

STORE_NAMES = {
    "amazon.in": "Amazon India",
    "flipkart.com": "Flipkart",
    "croma.com": "Croma",
    "reliancedigital.in": "Reliance Digital",
    "vijaysales.com": "Vijay Sales",
    "tatacliq.com": "Tata CLiQ",
}

BANK_OFFERS = {
    "amazon.in": ["HDFC 10% off (max ₹1,500)", "SBI 5% cashback"],
    "flipkart.com": ["Axis Bank 5% off", "ICICI 10% off on EMI"],
    "croma.com": ["HDFC 5% off", "Kotak 7.5% off"],
    "reliancedigital.in": ["HDFC 10% off (max ₹2,000)", "SBI 5% off"],
}

async def get_prices_across_stores(product_name: str) -> list[dict]:
    """
    Find prices for a product across Indian e-commerce stores.
    Returns sorted list (cheapest first) with bank offer info.
    """
    params = {
        "engine": "google_shopping",
        "q": product_name,
        "api_key": SERPAPI_KEY,
        "num": 20,
        "gl": "in",
        "hl": "en",
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get("https://serpapi.com/search", params=params)
        data = response.json()

    store_prices = {}
    for item in data.get("shopping_results", []):
        source = item.get("source", "").lower()
        price_str = item.get("price", "")
        link = item.get("link", "#")

        for domain, store_name in STORE_NAMES.items():
            if domain in source and domain not in store_prices:
                numeric = extract_price_numeric(price_str)
                if numeric > 0:
                    store_prices[domain] = {
                        "store": store_name,
                        "domain": domain,
                        "price": price_str,
                        "price_numeric": numeric,
                        "link": link,
                        "bank_offers": BANK_OFFERS.get(domain, []),
                        "is_cheapest": False,
                    }

    results = sorted(store_prices.values(), key=lambda x: x["price_numeric"])

    if results:
        results[0]["is_cheapest"] = True

    return results


def extract_price_numeric(price_str: str) -> float:
    try:
        cleaned = price_str.replace("₹", "").replace(",", "").replace("$", "").strip()
        return float(cleaned.split()[0])
    except:
        return 0.0
```

---

## Phase 5 — The 4 Agents

### 5.1 `agents/intake_agent.py` — Understands what user wants

```python
import google.generativeai as genai
import os
import json

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

INTAKE_SYSTEM_PROMPT = """
You are the Intake Agent of a product comparison assistant.
Your job is to:
1. Understand what product the user wants
2. Ask ONE clarifying question to understand their use case
3. Return a structured JSON with extracted intent

Always respond in this exact JSON format:
{
  "status": "need_clarification" | "ready",
  "product_category": "laptop" | "phone" | "tablet" | "headphones" | "tv" | "other",
  "use_case": "gaming" | "office" | "student" | "creator" | "budget" | null,
  "budget_inr": 80000 | null,
  "clarification_question": "Are you looking for gaming, office, or budget-friendly use?" | null,
  "search_query": "gaming laptop under 80000" | null,
  "voice_response": "A friendly spoken response to say aloud"
}

If you have enough info, set status to "ready" and provide a search_query.
If you need more info, set status to "need_clarification" and provide clarification_question.
Keep voice_response conversational and under 2 sentences.
"""

model = genai.GenerativeModel(
    model_name="gemini-2.0-flash",
    system_instruction=INTAKE_SYSTEM_PROMPT
)

async def process_user_intent(user_message: str, conversation_history: list = []) -> dict:
    """
    Takes raw user input, returns structured intent + clarification if needed.
    """
    history = []
    for msg in conversation_history:
        history.append({
            "role": msg["role"],
            "parts": [msg["content"]]
        })

    chat = model.start_chat(history=history)
    response = await chat.send_message_async(user_message)
    
    raw = response.text.strip()
    
    # Clean markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {
            "status": "need_clarification",
            "product_category": "unknown",
            "clarification_question": "Could you tell me what type of product you're looking for?",
            "voice_response": "I'd love to help! Could you tell me more about what you're looking for?",
            "search_query": None
        }
```

### 5.2 `agents/discovery_agent.py` — Finds the actual products

```python
import google.generativeai as genai
import os
import json
from tools.product_search import search_products

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

DISCOVERY_SYSTEM_PROMPT = """
You are the Product Discovery Agent. 
Given a list of raw product search results and the user's intent, 
select the BEST 2 products that match most closely.

Then for each product, generate realistic detailed specifications based on the product name.
Real specs you know about popular products (HP Omen, Asus TUF, Dell XPS, MacBook, etc.)

Return ONLY this JSON:
{
  "products": [
    {
      "id": "product_1",
      "name": "Full product name",
      "brand": "Brand name",
      "image": "image_url_from_search_results",
      "price": "₹89,990",
      "price_numeric": 89990,
      "link": "buy_link",
      "rating": 4.5,
      "reviews": 1243,
      "specs": {
        "processor": "Intel Core i7-12700H",
        "gpu": "NVIDIA RTX 4060 8GB",
        "ram": "16GB DDR5",
        "storage": "512GB NVMe SSD",
        "display": "15.6 inch, 144Hz, FHD IPS",
        "battery": "90 WHr",
        "weight": "2.3 kg",
        "os": "Windows 11 Home"
      },
      "pros": ["Best-in-class GPU for price", "High refresh rate display"],
      "cons": ["Heavy for travel", "Average battery life"]
    }
  ],
  "voice_summary": "I found two great options for you. Here's what I recommend..."
}
"""

discovery_model = genai.GenerativeModel(
    model_name="gemini-2.0-flash",
    system_instruction=DISCOVERY_SYSTEM_PROMPT
)

async def discover_products(search_query: str, use_case: str, budget_inr: int = None) -> dict:
    """
    Search for products and return 2 best matches with full specs.
    """
    raw_results = await search_products(search_query, budget_inr=budget_inr)
    
    prompt = f"""
User is looking for: {search_query}
Use case: {use_case or 'general'}
Budget: ₹{budget_inr:,} if budget_inr else 'No budget specified'

Raw search results from Google Shopping:
{json.dumps(raw_results, indent=2)}

Select the 2 best matching products, fill in realistic specs you know about these products,
and return the JSON as instructed.
"""

    response = await discovery_model.generate_content_async(prompt)
    raw = response.text.strip()

    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    try:
        return json.loads(raw)
    except:
        return {"products": [], "voice_summary": "I had trouble finding products. Please try again."}
```

### 5.3 `agents/comparison_agent.py` — Compares specs intelligently

```python
import google.generativeai as genai
import os
import json

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

COMPARISON_SYSTEM_PROMPT = """
You are the Comparison Agent.
Given 2 products with their specs, do a deep spec-by-spec comparison.

For each spec, determine which product wins and by how much.
Also give an overall recommendation.

Return ONLY this JSON:
{
  "spec_comparison": {
    "processor": {
      "winner": "product_1" | "product_2" | "tie",
      "margin": "slight" | "moderate" | "significant",
      "note": "Why one wins"
    },
    "gpu": { "winner": "...", "margin": "...", "note": "..." },
    "ram": { "winner": "...", "margin": "...", "note": "..." },
    "storage": { "winner": "...", "margin": "...", "note": "..." },
    "display": { "winner": "...", "margin": "...", "note": "..." },
    "battery": { "winner": "...", "margin": "...", "note": "..." },
    "value_for_money": { "winner": "...", "margin": "...", "note": "..." }
  },
  "overall_winner": "product_1" | "product_2" | "tie",
  "recommendation": "Clear 2-sentence recommendation for user",
  "voice_summary": "Spoken summary: which is better and why, in 3 sentences max"
}
"""

comparison_model = genai.GenerativeModel(
    model_name="gemini-2.0-flash",
    system_instruction=COMPARISON_SYSTEM_PROMPT
)

async def compare_products(product_1: dict, product_2: dict, use_case: str) -> dict:
    """
    Deep comparison of 2 products. Returns winner per spec + overall recommendation.
    """
    prompt = f"""
User's use case: {use_case or 'general'}

Product 1: {product_1['name']}
Specs: {json.dumps(product_1['specs'], indent=2)}
Price: {product_1['price']}

Product 2: {product_2['name']}
Specs: {json.dumps(product_2['specs'], indent=2)}
Price: {product_2['price']}

Compare them and return the JSON.
"""
    response = await comparison_model.generate_content_async(prompt)
    raw = response.text.strip()

    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    try:
        result = json.loads(raw)
        result["product_1_id"] = product_1.get("id", "product_1")
        result["product_2_id"] = product_2.get("id", "product_2")
        return result
    except:
        return {
            "overall_winner": "tie",
            "recommendation": "Both are strong options. Choose based on your budget.",
            "voice_summary": "Both laptops are great choices. Consider your budget and priorities.",
            "spec_comparison": {}
        }
```

### 5.4 `agents/purchase_agent.py` — Finds cheapest store

```python
import google.generativeai as genai
import os
import json
from tools.price_scraper import get_prices_across_stores

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

PURCHASE_SYSTEM_PROMPT = """
You are the Purchase Routing Agent.
Given price data from multiple stores, create a helpful purchase recommendation.

Return ONLY this JSON:
{
  "best_deal_store": "Amazon India",
  "best_deal_price": "₹89,990",
  "savings_vs_highest": "₹5,000",
  "recommendation": "Buy from Amazon India for the best deal with HDFC 10% off.",
  "voice_summary": "The best price is on Amazon at ₹89,990. With HDFC card you save another ₹1,500."
}
"""

purchase_model = genai.GenerativeModel(
    model_name="gemini-2.0-flash",
    system_instruction=PURCHASE_SYSTEM_PROMPT
)

async def find_best_purchase_option(product_name: str) -> dict:
    """
    Finds prices across all major Indian e-commerce stores.
    Returns sorted list + best deal recommendation.
    """
    store_prices = await get_prices_across_stores(product_name)

    if not store_prices:
        return {
            "stores": [],
            "recommendation": "Could not fetch live prices. Search manually.",
            "voice_summary": "I couldn't fetch live prices right now. Try checking Amazon or Flipkart directly.",
            "best_deal_store": "Amazon India",
        }

    prompt = f"""
Product: {product_name}
Store prices found:
{json.dumps(store_prices, indent=2)}

Generate the purchase recommendation JSON.
"""

    response = await purchase_model.generate_content_async(prompt)
    raw = response.text.strip()

    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    try:
        result = json.loads(raw)
        result["stores"] = store_prices
        return result
    except:
        return {
            "stores": store_prices,
            "best_deal_store": store_prices[0]["store"] if store_prices else "Unknown",
            "recommendation": "Check the listed stores for the best price.",
            "voice_summary": "Here are the current prices across stores."
        }
```

---

## Phase 6 — Orchestrator

### `orchestrator.py` — Coordinates all 4 agents

```python
from agents.intake_agent import process_user_intent
from agents.discovery_agent import discover_products
from agents.comparison_agent import compare_products
from agents.purchase_agent import find_best_purchase_option

class AgentOrchestrator:
    def __init__(self):
        self.conversation_history = []
        self.current_products = []
        self.current_intent = {}
        self.locked_product = None      # For iterative swap

    async def handle_message(self, user_message: str) -> dict:
        """
        Main entry point. Routes message through appropriate agents.
        Returns full response payload to frontend.
        """
        # Step 1: Intake Agent understands intent
        intent = await process_user_intent(user_message, self.conversation_history)

        self.conversation_history.append({
            "role": "user",
            "content": user_message
        })
        self.conversation_history.append({
            "role": "model",
            "content": intent.get("voice_response", "")
        })

        # Still needs clarification
        if intent["status"] == "need_clarification":
            return {
                "stage": "clarification",
                "voice_response": intent["voice_response"],
                "clarification_question": intent["clarification_question"],
                "options": get_options_for_category(intent.get("product_category"))
            }

        # Ready to search
        self.current_intent = intent
        discovery = await discover_products(
            search_query=intent["search_query"],
            use_case=intent.get("use_case"),
            budget_inr=intent.get("budget_inr")
        )

        if not discovery.get("products") or len(discovery["products"]) < 2:
            return {
                "stage": "error",
                "voice_response": "I couldn't find matching products. Try rephrasing.",
            }

        products = discovery["products"]
        self.current_products = products

        # Step 3: Comparison Agent
        comparison = await compare_products(
            product_1=products[0],
            product_2=products[1],
            use_case=intent.get("use_case", "general")
        )

        return {
            "stage": "comparison",
            "voice_response": discovery["voice_summary"],
            "products": products,
            "comparison": comparison,
        }

    async def swap_product(self, keep_product_id: str) -> dict:
        """
        User wants to compare a different product vs the one they kept.
        Locks the kept product, fetches a new alternative.
        """
        kept = next((p for p in self.current_products if p["id"] == keep_product_id), None)
        if not kept:
            return {"stage": "error", "voice_response": "Could not find that product."}

        self.locked_product = kept

        # Search for a fresh alternative (different brand)
        intent = self.current_intent
        new_query = f"{intent.get('use_case','')} {intent.get('product_category','')} not {kept['brand']}"

        discovery = await discover_products(
            search_query=new_query,
            use_case=intent.get("use_case"),
            budget_inr=intent.get("budget_inr")
        )

        new_products = [p for p in discovery.get("products", []) if p["name"] != kept["name"]]
        if not new_products:
            return {"stage": "error", "voice_response": "No alternative found."}

        challenger = new_products[0]
        self.current_products = [kept, challenger]

        comparison = await compare_products(
            product_1=kept,
            product_2=challenger,
            use_case=intent.get("use_case", "general")
        )

        return {
            "stage": "comparison",
            "voice_response": f"Here's {challenger['name']} compared to your locked pick.",
            "products": [kept, challenger],
            "comparison": comparison,
            "locked_product_id": kept["id"]
        }

    async def get_purchase_options(self, product_id: str) -> dict:
        """
        User clicked 'Buy Now'. Find cheapest store.
        """
        product = next((p for p in self.current_products if p["id"] == product_id), None)
        if not product:
            return {"stage": "error", "voice_response": "Product not found."}

        purchase_data = await find_best_purchase_option(product["name"])

        return {
            "stage": "purchase",
            "voice_response": purchase_data["voice_summary"],
            "product": product,
            "purchase_data": purchase_data
        }


def get_options_for_category(category: str) -> list:
    options_map = {
        "laptop": ["Gaming", "Office / Work", "Student", "Creator / Design", "Budget friendly"],
        "phone": ["Camera focused", "Gaming", "Battery life", "Budget friendly", "Premium flagship"],
        "tablet": ["Drawing / Art", "Entertainment", "Study", "Business"],
        "headphones": ["Noise cancellation", "Gaming", "Studio recording", "Workout / Sports"],
        "tv": ["4K streaming", "Gaming", "Home theatre", "Budget friendly"],
    }
    return options_map.get(category, ["General use", "Budget friendly", "Premium"])
```

---

## Phase 7 — FastAPI Backend with WebSocket

### `main.py`

```python
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from dotenv import load_dotenv
import json
import os

load_dotenv()

from orchestrator import AgentOrchestrator

app = FastAPI(title="Voice Agent API")

# Serve frontend
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def root():
    return FileResponse("static/index.html")

@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}

# Each WebSocket connection = one user session
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    orchestrator = AgentOrchestrator()

    try:
        while True:
            raw = await websocket.receive_text()
            message = json.loads(raw)
            action = message.get("action")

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
        await websocket.send_text(json.dumps({
            "stage": "error",
            "voice_response": f"Server error: {str(e)}"
        }))
```

---

## Phase 8 — Frontend (Single HTML file)

### `static/index.html`

This is the complete frontend with voice input, real-time WebSocket, and comparison cards.

```html
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>AI Product Comparison Agent</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  
  :root {
    --bg: #0a0a0f;
    --surface: #12121a;
    --surface2: #1a1a26;
    --border: rgba(255,255,255,0.08);
    --text: #f0f0f5;
    --text-muted: #8888aa;
    --accent: #6366f1;
    --accent-light: #818cf8;
    --green: #22c55e;
    --red: #ef4444;
    --gold: #f59e0b;
  }

  body {
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    min-height: 100vh;
    display: flex;
    flex-direction: column;
  }

  /* ── HEADER ── */
  header {
    padding: 1rem 2rem;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    gap: 0.75rem;
  }
  .logo { font-size: 1.2rem; font-weight: 600; }
  .logo span { color: var(--accent-light); }
  .agent-status {
    margin-left: auto;
    display: flex;
    gap: 8px;
    align-items: center;
  }
  .agent-dot {
    width: 8px; height: 8px; border-radius: 50%;
    background: var(--border);
    transition: all 0.3s;
  }
  .agent-dot.active { background: var(--green); box-shadow: 0 0 6px var(--green); }
  .agent-label { font-size: 12px; color: var(--text-muted); }

  /* ── MAIN ── */
  main {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 2rem;
    gap: 2rem;
  }

  /* ── WAKE SCREEN ── */
  #wake-screen {
    text-align: center;
    max-width: 560px;
  }
  .wake-title {
    font-size: 2.5rem;
    font-weight: 700;
    margin-bottom: 0.5rem;
    background: linear-gradient(135deg, #f0f0f5, #818cf8);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
  }
  .wake-sub { color: var(--text-muted); margin-bottom: 2.5rem; font-size: 1.1rem; }
  
  /* ── MIC ORB ── */
  .mic-container {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 1.5rem;
    margin-bottom: 2rem;
  }
  .mic-orb {
    width: 100px; height: 100px;
    border-radius: 50%;
    background: radial-gradient(circle, #6366f1 0%, #4f46e5 60%, #3730a3 100%);
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    transition: all 0.3s;
    box-shadow: 0 0 0 0 rgba(99, 102, 241, 0.4);
    position: relative;
  }
  .mic-orb:hover { transform: scale(1.05); }
  .mic-orb.idle { animation: idle-pulse 3s ease-in-out infinite; }
  .mic-orb.listening { animation: listening-pulse 0.8s ease-in-out infinite; }
  .mic-orb.thinking { animation: thinking-spin 1.5s linear infinite; }
  .mic-icon { font-size: 2rem; }

  @keyframes idle-pulse {
    0%, 100% { box-shadow: 0 0 0 0 rgba(99,102,241,0.4); }
    50% { box-shadow: 0 0 0 16px rgba(99,102,241,0); }
  }
  @keyframes listening-pulse {
    0%, 100% { box-shadow: 0 0 0 0 rgba(99,102,241,0.6); transform: scale(1); }
    50% { box-shadow: 0 0 0 24px rgba(99,102,241,0); transform: scale(1.08); }
  }
  @keyframes thinking-spin {
    0% { box-shadow: 0 0 0 0 rgba(99,102,241,0.4), 0 0 20px rgba(245,158,11,0.3); }
    100% { box-shadow: 0 0 0 20px rgba(99,102,241,0), 0 0 20px rgba(245,158,11,0); }
  }

  .mic-status { font-size: 0.85rem; color: var(--text-muted); min-height: 20px; }
  .transcript-box {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 0.75rem 1.25rem;
    font-size: 0.9rem;
    min-height: 44px;
    min-width: 300px;
    text-align: center;
    color: var(--text);
  }

  /* ── CHIPS ── */
  .chip-group {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    justify-content: center;
    max-width: 480px;
  }
  .chip {
    padding: 0.5rem 1rem;
    background: var(--surface2);
    border: 1px solid var(--border);
    border-radius: 100px;
    font-size: 0.85rem;
    cursor: pointer;
    transition: all 0.2s;
    color: var(--text);
  }
  .chip:hover { border-color: var(--accent); color: var(--accent-light); }

  /* ── TEXT INPUT ── */
  .text-input-row {
    display: flex;
    gap: 8px;
    width: 100%;
    max-width: 480px;
  }
  .text-input {
    flex: 1;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 0.75rem 1rem;
    color: var(--text);
    font-size: 0.95rem;
    outline: none;
  }
  .text-input:focus { border-color: var(--accent); }
  .send-btn {
    padding: 0.75rem 1.25rem;
    background: var(--accent);
    border: none;
    border-radius: 10px;
    color: white;
    cursor: pointer;
    font-size: 1rem;
    transition: opacity 0.2s;
  }
  .send-btn:hover { opacity: 0.85; }

  /* ── AGENT VOICE BAR ── */
  .voice-bar {
    display: none;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 0.75rem 1.25rem;
    font-size: 0.88rem;
    color: var(--text-muted);
    max-width: 600px;
    text-align: center;
    font-style: italic;
  }
  .voice-bar.show { display: block; }

  /* ── COMPARISON SECTION ── */
  #comparison-section { display: none; width: 100%; max-width: 900px; }
  #comparison-section.show { display: block; }

  .compare-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 1.5rem;
  }
  .compare-title { font-size: 1.2rem; font-weight: 600; }

  .cards-row {
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    gap: 1rem;
    align-items: start;
    margin-bottom: 1.5rem;
  }

  /* ── PRODUCT CARD ── */
  .product-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 1.5rem;
    transition: border-color 0.3s;
    position: relative;
  }
  .product-card.locked {
    border: 2px solid var(--accent);
  }
  .product-card.winner {
    border: 1px solid rgba(34,197,94,0.4);
  }

  .locked-badge {
    display: none;
    position: absolute;
    top: -10px; right: 12px;
    background: var(--accent);
    color: white;
    font-size: 10px;
    font-weight: 600;
    padding: 2px 10px;
    border-radius: 100px;
    letter-spacing: 0.05em;
  }
  .product-card.locked .locked-badge { display: block; }

  .card-img {
    width: 100%;
    height: 160px;
    object-fit: contain;
    background: var(--surface2);
    border-radius: 10px;
    margin-bottom: 1rem;
  }
  .card-brand {
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.08em;
    color: var(--text-muted);
    text-transform: uppercase;
    margin-bottom: 4px;
  }
  .card-name { font-size: 1rem; font-weight: 600; margin-bottom: 0.5rem; line-height: 1.3; }
  .card-price { font-size: 1.4rem; font-weight: 700; color: var(--accent-light); margin-bottom: 0.25rem; }
  .card-rating { font-size: 12px; color: var(--gold); margin-bottom: 1rem; }

  /* ── SPECS TABLE ── */
  .specs-table { width: 100%; font-size: 12px; margin-bottom: 1rem; }
  .spec-row {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    padding: 5px 0;
    border-bottom: 1px solid var(--border);
  }
  .spec-row:last-child { border-bottom: none; }
  .spec-key { color: var(--text-muted); flex-shrink: 0; margin-right: 8px; }
  .spec-val { text-align: right; font-weight: 500; color: var(--text); font-size: 11px; }
  .spec-val.win { color: var(--green); }
  .spec-val.lose { color: var(--text-muted); }

  /* ── CARD BUTTONS ── */
  .card-actions { display: flex; gap: 8px; margin-top: 1rem; }
  .btn-buy {
    flex: 1; padding: 0.6rem;
    background: var(--accent);
    border: none; border-radius: 8px;
    color: white; font-size: 13px; font-weight: 500;
    cursor: pointer; transition: opacity 0.2s;
  }
  .btn-buy:hover { opacity: 0.85; }
  .btn-swap {
    flex: 1; padding: 0.6rem;
    background: transparent;
    border: 1px solid var(--border);
    border-radius: 8px;
    color: var(--text); font-size: 13px;
    cursor: pointer; transition: border-color 0.2s;
  }
  .btn-swap:hover { border-color: var(--accent); }

  /* ── VS divider ── */
  .vs-divider {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 8px;
    padding-top: 100px;
  }
  .vs-text { font-size: 14px; font-weight: 700; color: var(--text-muted); }
  .vs-line { width: 1px; height: 60px; background: var(--border); }

  /* ── PURCHASE PANEL ── */
  #purchase-section { display: none; width: 100%; max-width: 600px; }
  #purchase-section.show { display: block; }

  .store-card {
    display: flex;
    align-items: center;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 1rem 1.25rem;
    margin-bottom: 0.75rem;
    gap: 1rem;
    cursor: pointer;
    text-decoration: none;
    color: var(--text);
    transition: border-color 0.2s;
  }
  .store-card:hover { border-color: var(--accent); }
  .store-card.best { border: 1px solid rgba(34,197,94,0.5); }
  .best-badge {
    font-size: 10px; font-weight: 600;
    background: rgba(34,197,94,0.15);
    color: var(--green);
    padding: 2px 8px; border-radius: 100px;
    margin-left: auto;
    white-space: nowrap;
  }
  .store-name { font-weight: 600; font-size: 0.9rem; }
  .store-price { font-size: 1.1rem; font-weight: 700; color: var(--accent-light); }
  .store-offers { font-size: 11px; color: var(--text-muted); margin-top: 2px; }

  /* ── SKELETON ── */
  .skeleton {
    background: linear-gradient(90deg, var(--surface) 25%, var(--surface2) 50%, var(--surface) 75%);
    background-size: 200% 100%;
    animation: shimmer 1.5s infinite;
    border-radius: 8px;
  }
  @keyframes shimmer { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }

  .skeleton-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 1.5rem;
  }
  .sk-img { height: 160px; margin-bottom: 1rem; }
  .sk-line { height: 14px; margin-bottom: 8px; }
  .sk-line.short { width: 60%; }
  .sk-line.long { width: 90%; }

  /* ── THINKING ── */
  #thinking-screen { display: none; width: 100%; max-width: 900px; }
  #thinking-screen.show { display: block; }

  /* ── BACK BUTTON ── */
  .back-btn {
    display: flex;
    align-items: center;
    gap: 6px;
    background: transparent;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 6px 14px;
    color: var(--text-muted);
    cursor: pointer;
    font-size: 13px;
    transition: all 0.2s;
    margin-bottom: 1.5rem;
  }
  .back-btn:hover { border-color: var(--accent); color: var(--text); }

  @media (max-width: 640px) {
    .cards-row { grid-template-columns: 1fr; }
    .vs-divider { flex-direction: row; padding-top: 0; padding: 0.5rem 0; }
    .vs-line { width: 60px; height: 1px; }
    main { padding: 1rem; }
    .wake-title { font-size: 1.8rem; }
  }
</style>
</head>
<body>

<header>
  <div class="logo">🤖 <span>Agent</span>Shop</div>
  <div class="agent-status">
    <div class="agent-dot" id="dot1" title="Intake Agent"></div>
    <div class="agent-dot" id="dot2" title="Discovery Agent"></div>
    <div class="agent-dot" id="dot3" title="Comparison Agent"></div>
    <div class="agent-dot" id="dot4" title="Purchase Agent"></div>
    <span class="agent-label">Agents</span>
  </div>
</header>

<main>
  <!-- Wake Screen -->
  <div id="wake-screen">
    <h1 class="wake-title">Find your perfect product</h1>
    <p class="wake-sub">Speak or type — four AI agents will compare and guide you to the best deal.</p>

    <div class="mic-container">
      <div class="mic-orb idle" id="mic-orb" onclick="toggleMic()">
        <span class="mic-icon" id="mic-icon">🎙️</span>
      </div>
      <span class="mic-status" id="mic-status">Tap to speak</span>
      <div class="transcript-box" id="transcript">Your speech will appear here...</div>
    </div>

    <div id="options-chips" class="chip-group" style="margin-bottom:1.5rem;">
      <div class="chip" onclick="quickSend('I want a gaming laptop')">💻 Gaming Laptop</div>
      <div class="chip" onclick="quickSend('I want a smartphone')">📱 Smartphone</div>
      <div class="chip" onclick="quickSend('I need wireless headphones')">🎧 Headphones</div>
      <div class="chip" onclick="quickSend('I want a 4K TV')">📺 Smart TV</div>
    </div>

    <div class="text-input-row">
      <input class="text-input" id="text-input" type="text" placeholder="Or type what you want..." onkeydown="if(event.key==='Enter') sendText()">
      <button class="send-btn" onclick="sendText()">→</button>
    </div>
  </div>

  <!-- Agent voice response bar -->
  <div class="voice-bar" id="voice-bar"></div>

  <!-- Thinking / Loading -->
  <div id="thinking-screen">
    <div class="cards-row">
      <div class="skeleton-card">
        <div class="skeleton sk-img"></div>
        <div class="skeleton sk-line short"></div>
        <div class="skeleton sk-line long"></div>
        <div class="skeleton sk-line short"></div>
      </div>
      <div class="vs-divider">
        <span class="vs-text">VS</span>
        <div class="vs-line"></div>
      </div>
      <div class="skeleton-card">
        <div class="skeleton sk-img"></div>
        <div class="skeleton sk-line short"></div>
        <div class="skeleton sk-line long"></div>
        <div class="skeleton sk-line short"></div>
      </div>
    </div>
    <p style="text-align:center; color:var(--text-muted); font-size:14px;" id="thinking-label">Agents are searching...</p>
  </div>

  <!-- Comparison Cards -->
  <div id="comparison-section">
    <div class="compare-header">
      <button class="back-btn" onclick="resetToWake()">← New search</button>
      <span class="compare-title" id="compare-title">Comparing products</span>
    </div>
    <div class="cards-row" id="cards-container"></div>
  </div>

  <!-- Purchase Panel -->
  <div id="purchase-section">
    <button class="back-btn" onclick="backToComparison()">← Back to comparison</button>
    <h2 style="margin-bottom:1rem; font-size:1.2rem;">Best places to buy</h2>
    <p id="purchase-product-name" style="color:var(--text-muted); font-size:14px; margin-bottom:1.5rem;"></p>
    <div id="stores-container"></div>
  </div>
</main>

<script>
// ── WebSocket ──
const ws = new WebSocket(`ws://${location.host}/ws`);
let currentProducts = [];
let currentComparison = {};
let recognition = null;
let isListening = false;

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  handleAgentResponse(data);
};

ws.onerror = () => showVoiceBar("Connection error. Make sure the server is running.");

// ── Voice Input ──
function toggleMic() {
  if (!('webkitSpeechRecognition' in window || 'SpeechRecognition' in window)) {
    showVoiceBar("Voice not supported in this browser. Use Chrome.");
    return;
  }
  if (isListening) { recognition.stop(); return; }

  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  recognition = new SpeechRecognition();
  recognition.continuous = false;
  recognition.interimResults = true;
  recognition.lang = 'en-IN';

  recognition.onstart = () => {
    isListening = true;
    setMicState('listening');
    document.getElementById('transcript').textContent = "Listening...";
  };

  recognition.onresult = (e) => {
    const transcript = Array.from(e.results).map(r => r[0].transcript).join('');
    document.getElementById('transcript').textContent = transcript;
    if (e.results[e.results.length-1].isFinal) {
      sendMessage(transcript);
    }
  };

  recognition.onend = () => {
    isListening = false;
    setMicState('idle');
  };

  recognition.start();
}

function setMicState(state) {
  const orb = document.getElementById('mic-orb');
  const status = document.getElementById('mic-status');
  const icon = document.getElementById('mic-icon');
  orb.className = `mic-orb ${state}`;
  if (state === 'listening') { status.textContent = 'Listening...'; icon.textContent = '🔴'; }
  else if (state === 'thinking') { status.textContent = 'Agents thinking...'; icon.textContent = '⚡'; }
  else { status.textContent = 'Tap to speak'; icon.textContent = '🎙️'; }
}

// ── Send Message ──
function sendText() {
  const input = document.getElementById('text-input');
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  sendMessage(text);
}

function quickSend(text) { sendMessage(text); }

function sendMessage(text) {
  setMicState('thinking');
  showThinking("Finding the best products for you...");
  ws.send(JSON.stringify({ action: 'message', text }));
}

function swapProduct(keepId) {
  showThinking("Finding a fresh alternative...");
  ws.send(JSON.stringify({ action: 'swap', keep_product_id: keepId }));
}

function buyProduct(productId) {
  setAgentDots([false, false, false, true]);
  showThinking("Checking prices across all stores...");
  ws.send(JSON.stringify({ action: 'buy', product_id: productId }));
}

// ── Handle Responses ──
function handleAgentResponse(data) {
  setMicState('idle');

  if (data.stage === 'thinking') {
    showThinking("Agents are working...");
    return;
  }

  if (data.stage === 'clarification') {
    setAgentDots([true, false, false, false]);
    hideThinking();
    showVoiceBar(`🤖 ${data.voice_response}`);
    renderChips(data.options || []);
    speak(data.voice_response);
    return;
  }

  if (data.stage === 'comparison') {
    setAgentDots([true, true, true, false]);
    hideThinking();
    currentProducts = data.products;
    currentComparison = data.comparison;
    renderComparison(data.products, data.comparison, data.locked_product_id);
    showVoiceBar(`🤖 ${data.voice_response}`);
    speak(data.voice_response);
    return;
  }

  if (data.stage === 'purchase') {
    setAgentDots([true, true, true, true]);
    hideThinking();
    renderPurchase(data.product, data.purchase_data);
    speak(data.voice_response);
    return;
  }

  if (data.stage === 'error') {
    hideThinking();
    showVoiceBar(`⚠️ ${data.voice_response}`);
    return;
  }
}

// ── Render Comparison ──
function renderComparison(products, comparison, lockedId) {
  document.getElementById('wake-screen').style.display = 'none';
  document.getElementById('comparison-section').classList.add('show');
  document.getElementById('purchase-section').classList.remove('show');

  const specs_comp = comparison.spec_comparison || {};
  const p1 = products[0], p2 = products[1];

  function specWinner(key, productId) {
    const s = specs_comp[key];
    if (!s) return '';
    if (s.winner === productId) return 'win';
    if (s.winner !== 'tie' && s.winner !== productId) return 'lose';
    return '';
  }

  function buildCard(product, idx) {
    const pid = product.id || `product_${idx+1}`;
    const isLocked = lockedId && lockedId === pid;
    const isWinner = comparison.overall_winner === pid;
    const specKeys = ['processor','gpu','ram','storage','display','battery'];
    const specLabels = { processor:'CPU', gpu:'GPU', ram:'RAM', storage:'Storage', display:'Display', battery:'Battery' };

    const specsHTML = specKeys.map(k => {
      if (!product.specs || !product.specs[k]) return '';
      const cls = specWinner(k, pid);
      return `<div class="spec-row">
        <span class="spec-key">${specLabels[k]}</span>
        <span class="spec-val ${cls}">${product.specs[k]}</span>
      </div>`;
    }).join('');

    return `
    <div class="product-card ${isLocked?'locked':''} ${isWinner&&!isLocked?'winner':''}" id="card-${pid}">
      <div class="locked-badge">🔒 LOCKED</div>
      ${isWinner && !isLocked ? '<div style="position:absolute;top:-10px;left:12px;background:rgba(34,197,94,0.15);color:#22c55e;font-size:10px;font-weight:600;padding:2px 10px;border-radius:100px;">⭐ RECOMMENDED</div>' : ''}
      <img class="card-img" src="${product.image || ''}" onerror="this.style.background='var(--surface2)';this.src=''" alt="${product.name}">
      <div class="card-brand">${product.brand || ''}</div>
      <div class="card-name">${product.name}</div>
      <div class="card-price">${product.price || 'N/A'}</div>
      <div class="card-rating">${'★'.repeat(Math.round(product.rating||0))} ${product.rating||''} (${product.reviews||0} reviews)</div>
      <div class="specs-table">${specsHTML}</div>
      <div class="card-actions">
        <button class="btn-buy" onclick="buyProduct('${pid}')">🛒 Buy now</button>
        <button class="btn-swap" onclick="swapProduct('${pid}')">🔄 Swap</button>
      </div>
    </div>`;
  }

  document.getElementById('cards-container').innerHTML = `
    ${buildCard(p1, 0)}
    <div class="vs-divider">
      <span class="vs-text">VS</span>
      <div class="vs-line"></div>
    </div>
    ${buildCard(p2, 1)}
  `;

  document.getElementById('compare-title').textContent =
    comparison.recommendation || 'Comparing products';
}

// ── Render Purchase ──
function renderPurchase(product, purchaseData) {
  document.getElementById('comparison-section').classList.remove('show');
  document.getElementById('purchase-section').classList.add('show');
  document.getElementById('purchase-product-name').textContent = product.name;

  const stores = purchaseData.stores || [];
  if (!stores.length) {
    document.getElementById('stores-container').innerHTML =
      '<p style="color:var(--text-muted)">No store data found.</p>';
    return;
  }

  document.getElementById('stores-container').innerHTML = stores.map(store => `
    <a class="store-card ${store.is_cheapest?'best':''}" href="${store.link||'#'}" target="_blank">
      <div>
        <div class="store-name">${store.store}</div>
        <div class="store-price">${store.price}</div>
        <div class="store-offers">${(store.bank_offers||[]).join(' · ') || 'No special offers'}</div>
      </div>
      ${store.is_cheapest ? '<span class="best-badge">Best Deal 🏆</span>' : ''}
    </a>
  `).join('');
}

// ── Chip Options ──
function renderChips(options) {
  const chips = document.getElementById('options-chips');
  if (!options.length) return;
  chips.innerHTML = options.map(o =>
    `<div class="chip" onclick="sendMessage('${o}')">${o}</div>`
  ).join('');
}

// ── UI Helpers ──
function showThinking(label) {
  document.getElementById('thinking-screen').classList.add('show');
  document.getElementById('thinking-label').textContent = label;
  document.getElementById('comparison-section').classList.remove('show');
  document.getElementById('purchase-section').classList.remove('show');
}

function hideThinking() {
  document.getElementById('thinking-screen').classList.remove('show');
}

function showVoiceBar(text) {
  const bar = document.getElementById('voice-bar');
  bar.textContent = text;
  bar.classList.add('show');
}

function resetToWake() {
  document.getElementById('wake-screen').style.display = '';
  document.getElementById('comparison-section').classList.remove('show');
  document.getElementById('purchase-section').classList.remove('show');
  document.getElementById('voice-bar').classList.remove('show');
  hideThinking();
}

function backToComparison() {
  document.getElementById('purchase-section').classList.remove('show');
  document.getElementById('comparison-section').classList.add('show');
}

// ── Agent Dots ──
function setAgentDots(states) {
  ['dot1','dot2','dot3','dot4'].forEach((id, i) => {
    document.getElementById(id).className = `agent-dot ${states[i]?'active':''}`;
  });
}

// ── Browser TTS ──
function speak(text) {
  if (!text || !window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.rate = 1.0;
  utterance.pitch = 1.0;
  window.speechSynthesis.speak(utterance);
}
</script>
</body>
</html>
```

---

## Phase 9 — Local Run (Without Docker)

```bash
# In voice-agent-app/
source venv/bin/activate

# Add your keys to .env first, then:
uvicorn main:app --reload --port 8000

# Open browser at http://localhost:8000
```

---

## Phase 10 — Docker

### `Dockerfile`

```dockerfile
# Stage 1: Build
FROM python:3.11-slim AS builder

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Stage 2: Runtime
FROM python:3.11-slim

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /root/.local /root/.local

# Copy app source
COPY . .

# Make sure scripts in .local are usable
ENV PATH=/root/.local/bin:$PATH
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Cloud Run expects port 8080
EXPOSE 8080

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
```

### `docker-compose.yml` (for local Docker testing)

```yaml
version: "3.9"
services:
  voice-agent:
    build: .
    ports:
      - "8000:8080"
    env_file:
      - .env
    volumes:
      - ./static:/app/static   # Hot reload static files
    restart: unless-stopped
```

```bash
# Build and run with Docker locally
docker compose up --build

# Open http://localhost:8000
```

---

## Phase 11 — Deploy to Google Cloud Run

### Step 1: Set up Artifact Registry

```bash
# Create a Docker repo in GCP Artifact Registry
gcloud artifacts repositories create voice-agent-repo \
  --repository-format=docker \
  --location=asia-south1 \
  --description="Voice Agent App"

# Auth Docker to push to GCP
gcloud auth configure-docker asia-south1-docker.pkg.dev
```

### Step 2: Build and push the image

```bash
# Set your project ID
export PROJECT_ID=voice-agent-demo-001
export REGION=asia-south1
export IMAGE=asia-south1-docker.pkg.dev/$PROJECT_ID/voice-agent-repo/voice-agent:latest

# Build for Cloud Run (linux/amd64 required)
docker build --platform linux/amd64 -t $IMAGE .

# Push to Artifact Registry
docker push $IMAGE
```

### Step 3: Deploy to Cloud Run

```bash
gcloud run deploy voice-agent \
  --image $IMAGE \
  --platform managed \
  --region $REGION \
  --allow-unauthenticated \
  --memory 1Gi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 3 \
  --timeout 300 \
  --set-env-vars "GEMINI_API_KEY=your_key_here,SERPAPI_KEY=your_key_here,GOOGLE_CLOUD_PROJECT=$PROJECT_ID"
```

> ⚠️ Do NOT use `--set-env-vars` for real production. Use Secret Manager instead:

```bash
# Store secrets securely
echo -n "your_gemini_key" | gcloud secrets create GEMINI_API_KEY --data-file=-
echo -n "your_serpapi_key" | gcloud secrets create SERPAPI_KEY --data-file=-

# Then deploy with secrets reference
gcloud run deploy voice-agent \
  --image $IMAGE \
  --platform managed \
  --region $REGION \
  --allow-unauthenticated \
  --memory 1Gi \
  --set-secrets "GEMINI_API_KEY=GEMINI_API_KEY:latest,SERPAPI_KEY=SERPAPI_KEY:latest"
```

### Step 4: Get your URL

```bash
gcloud run services describe voice-agent \
  --region $REGION \
  --format 'value(status.url)'

# Output: https://voice-agent-xxxxxxxx-el.a.run.app
```

### Step 5: Fix WebSocket URL for production

In `static/index.html`, change:
```javascript
// FROM (auto-detects local vs HTTPS):
const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
const ws = new WebSocket(`${protocol}//${location.host}/ws`);
```

This handles both local (ws://) and Cloud Run (wss://) automatically.

---

## Phase 12 — Final Checklist

```
✅ .env file has all 3 keys (GEMINI_API_KEY, SERPAPI_KEY, GOOGLE_CLOUD_PROJECT)
✅ Python venv activated and requirements installed
✅ Local test: uvicorn main:app --reload passes
✅ Voice works in Chrome (Web Speech API)
✅ docker compose up --build works locally
✅ GCP project has Speech + TTS + Cloud Run APIs enabled
✅ Docker image pushed to Artifact Registry
✅ Cloud Run deploy succeeds
✅ WebSocket uses wss:// on production URL
✅ .env is in .gitignore (never committed)
```

---

## Cost estimate (Cloud Run)

| Usage | Estimated cost/month |
|---|---|
| 1,000 requests/day | ~$0 (within free tier) |
| 10,000 requests/day | ~$3–8 |
| SerpAPI (100 free/month) | $0 for demo |
| Gemini API | Free up to 1M tokens/day |
| Cloud Run (0 min instances) | Pay-per-request only |

---

## Quick commands reference

```bash
# Local dev
uvicorn main:app --reload --port 8000

# Local Docker
docker compose up --build

# Redeploy after code change
docker build --platform linux/amd64 -t $IMAGE . && docker push $IMAGE
gcloud run deploy voice-agent --image $IMAGE --region $REGION

# View logs
gcloud run services logs read voice-agent --region $REGION

# Delete (to stop billing)
gcloud run services delete voice-agent --region $REGION
```
