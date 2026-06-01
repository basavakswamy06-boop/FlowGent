import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from models.user_profile import UserTasteProfile
from engines.recommendation_ranker import rank_products
from core.db import init_db

def test_ranker_cold_start():
    init_db()
    # Empty profile triggers cold start
    profile = UserTasteProfile("cold_user")
    
    products = [
        {"id": "p1", "brand": "Apple", "popularity_score": 0.9, "rating": 4.8},
        {"id": "p2", "brand": "Samsung", "popularity_score": 0.2, "rating": 3.5}
    ]
    
    ranked = rank_products(products, profile, "")
    
    assert ranked[0]["id"] == "p1"
    assert ranked[0]["_metrics"]["is_cold_start"] == True
    print("PASS: Cold start logic successfully applied.")

def test_ranker_deterministic():
    init_db()
    profile = UserTasteProfile("taste_user")
    profile.favorite_brands = ["Samsung"]
    
    products = [
        {"id": "p1", "brand": "Apple", "popularity_score": 0.9, "rating": 4.8},
        {"id": "p2", "brand": "Samsung", "popularity_score": 0.2, "rating": 3.5}
    ]
    
    ranked1 = rank_products(products, profile, "")
    ranked2 = rank_products(products, profile, "")
    
    assert ranked1[0]["id"] == ranked2[0]["id"]
    assert ranked1[0]["_metrics"]["final_score"] == ranked2[0]["_metrics"]["final_score"]
    assert ranked1[0]["_metrics"]["is_cold_start"] == False
    
    # Because of taste profile, Samsung should be boosted, but let's just ensure they are identical across runs.
    print("PASS: Ranker scores are deterministic.")

if __name__ == "__main__":
    test_ranker_cold_start()
    test_ranker_deterministic()
