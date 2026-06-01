import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from engines.swap_engine import get_swap_recommendation
from core.db import init_db, get_db_connection

def test_swap():
    init_db()
    
    # Insert mock interaction for test_user
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM interactions WHERE user_id = 'test_user_swap'")
    cursor.execute("INSERT INTO interactions (user_id, product_id, action) VALUES ('test_user_swap', 'p2', 'view')")
    conn.commit()
    conn.close()
    
    available = [
        {"id": "p1", "name": "Phone 1"},
        {"id": "p2", "name": "Phone 2"},
        {"id": "p3", "name": "Phone 3"}
    ]
    
    # Current product is p1. History has p2.
    # Therefore unseen should only be p3.
    rec = get_swap_recommendation("test_user_swap", "p1", available)
    
    assert rec is not None
    assert rec["id"] == "p3"
    print("PASS: Swap excluded current product and previously viewed products.")

if __name__ == "__main__":
    test_swap()
