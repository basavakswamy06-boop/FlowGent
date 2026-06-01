from core.db import get_db_connection
from typing import List, Dict, Any
import json

def get_swap_recommendation(user_id: str, current_product_id: str, available_products: List[Dict[str, Any]]) -> Dict[str, Any]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT product_id, action FROM interactions 
        WHERE user_id = ?
    ''', (user_id,))
    interactions = cursor.fetchall()
    conn.close()
    
    seen_or_swapped = set()
    for row in interactions:
        seen_or_swapped.add(row["product_id"])
        
    seen_or_swapped.add(current_product_id)
    
    # Filter out seen products
    unseen = [p for p in available_products if p["id"] not in seen_or_swapped]
    
    if not unseen:
        # Fallback to least recently interacted if inventory is exhausted
        # We just return the top available excluding current
        unseen = [p for p in available_products if p["id"] != current_product_id]
        if not unseen:
            return None
            
    # Return the highest ranked (assuming available_products is pre-sorted by ranker)
    return unseen[0]
