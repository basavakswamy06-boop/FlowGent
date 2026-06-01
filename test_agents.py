import asyncio
import json
import sys
from agents.intake_agent import process_user_intent
from agents.discovery_agent import discover_products
from agents.comparison_agent import compare_products
from dotenv import load_dotenv

load_dotenv()

async def main():
    print("--- Testing Intake Agent ---")
    query = "What is the best phone for gaming under 50000?"
    print(f"User Query: {query}")
    intent = await process_user_intent(query)
    print(f"Intake Result:\n{json.dumps(intent, indent=2)}\n")
    
    if intent.get("status") == "ready":
        category = intent["product_category"]
        use_case = intent["use_case"]
        budget = intent["budget_inr"]
        search_query = intent["search_query"]
        
        print("--- Testing Discovery Agent ---")
        discovery = await discover_products(search_query, use_case, budget)
        
        print("Discovery Result (Products Count: {}):".format(len(discovery.get('products', []))))
        for i, p in enumerate(discovery.get("products", [])):
            name = p.get('name', '')
            price = p.get('price', '')
            print(f"Product {i+1}: {name} - {price}".encode('utf-8', 'replace').decode('utf-8', 'ignore'))
            print(f"Specs Keys: {list(p.get('specs', {}).keys())}")
        print()
        
        if len(discovery.get("products", [])) >= 2:
            p1 = discovery["products"][0]
            p2 = discovery["products"][1]
            print("--- Testing Comparison Agent ---")
            comparison = await compare_products(p1, p2, use_case)
            print("Comparison Result:")
            print(json.dumps(comparison, indent=2, ensure_ascii=False).encode('utf-8', 'replace').decode('utf-8', 'ignore'))
        else:
            print("Not enough products to compare.")
            
if __name__ == "__main__":
    if sys.stdout.encoding.lower() != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8')
    asyncio.run(main())
