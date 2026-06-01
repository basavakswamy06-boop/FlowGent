import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from engines.trend_engine import get_trending_products
from engines.collaborative_engine import get_collaborative_score
from engines.embedding_engine import get_semantic_score
from models.user_profile import UserTasteProfile
from core.db import init_db

def test_phase2():
    print("Testing Trend Engine...")
    init_db()
    trends = get_trending_products(limit=2)
    print(f"Top 2 Trends: {trends}")
    
    print("\nTesting Collaborative Engine...")
    p = UserTasteProfile("test_user_collab")
    p.favorite_brands = ["Apple"]
    score = get_collaborative_score(p, "p1")
    print(f"Collab Score for p1: {score}")
    
    print("\nTesting FAISS Semantic Search...")
    semantic_score = get_semantic_score("best laptop for gaming", "p2")
    print(f"Semantic Score for 'p2' with gaming query: {semantic_score}")
    
    print("\nAll Phase 2 modules verified.")

if __name__ == "__main__":
    test_phase2()
