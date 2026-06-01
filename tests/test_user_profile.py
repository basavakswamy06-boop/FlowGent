import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from models.user_profile import UserTasteProfile
from engines.taste_engine import _save_profile, get_profile
from core.db import init_db

def test_user_profile_persistence():
    init_db()
    
    p = UserTasteProfile("test_persist_user")
    p.favorite_brands = ["Sony", "Apple"]
    p.interests = ["anc", "camera"]
    p.preferred_budget = [10000, 50000]
    
    _save_profile(p)
    
    # Retrieve
    p2 = get_profile("test_persist_user")
    
    assert p2.user_id == "test_persist_user"
    assert "Sony" in p2.favorite_brands
    assert "anc" in p2.interests
    assert p2.preferred_budget == [10000, 50000]
    print("PASS: User profile survives and retrieves from SQLite successfully.")

if __name__ == "__main__":
    test_user_profile_persistence()
