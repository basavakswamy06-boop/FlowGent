import json
import collections
from core.db import get_db_connection
from models.user_profile import UserTasteProfile

def record_interaction(user_id: str, product_id: str, action: str):
    """Actions: view, like, dislike, swap, purchase"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO interactions (user_id, product_id, action) 
        VALUES (?, ?, ?)
    ''', (user_id, product_id, action))
    conn.commit()
    conn.close()
    
    # Trigger profile update on significant actions
    if action in ['like', 'dislike', 'purchase']:
        update_user_profile(user_id)

def get_user_interactions(user_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT product_id, action FROM interactions WHERE user_id = ?', (user_id,))
    rows = cursor.fetchall()
    conn.close()
    return [{"product_id": r["product_id"], "action": r["action"]} for r in rows]

def update_user_profile(user_id: str):
    """Recomputes user taste profile based on interaction history."""
    interactions = get_user_interactions(user_id)
    
    # We need product catalog to know what they liked/disliked
    with open('data/catalog.json', 'r', encoding='utf-8') as f:
        catalog = json.load(f)
    product_map = {p["id"]: p for p in catalog}
    
    brand_scores = collections.defaultdict(int)
    tag_scores = collections.defaultdict(int)
    prices = []
    
    for interaction in interactions:
        pid = interaction["product_id"]
        action = interaction["action"]
        product = product_map.get(pid)
        if not product:
            continue
            
        weight = 0
        if action == "view": weight = 1
        elif action == "like": weight = 3
        elif action == "purchase": weight = 5
        elif action == "dislike": weight = -3
        elif action == "swap": weight = -1
        
        brand_scores[product["brand"]] += weight
        for tag in product.get("tags", []):
            tag_scores[tag] += weight
            
        if weight > 0:
            prices.append(product["price"])
            
    # Compile results
    profile = UserTasteProfile(user_id)
    
    # Favorite brands (score > 2)
    profile.favorite_brands = [b for b, s in brand_scores.items() if s > 2]
    # Avoids (score < 0)
    profile.avoids = [b for b, s in brand_scores.items() if s < 0]
    
    # Interests
    profile.interests = [t for t, s in sorted(tag_scores.items(), key=lambda x: x[1], reverse=True)[:5] if s > 0]
    
    if prices:
        profile.preferred_budget = [min(prices), max(prices)]
        
    _save_profile(profile)
    return profile

def _save_profile(profile: UserTasteProfile):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO users (user_id, favorite_brands, interests, avoids, budget_min, budget_max)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
        favorite_brands=excluded.favorite_brands,
        interests=excluded.interests,
        avoids=excluded.avoids,
        budget_min=excluded.budget_min,
        budget_max=excluded.budget_max
    ''', (
        profile.user_id,
        json.dumps(profile.favorite_brands),
        json.dumps(profile.interests),
        json.dumps(profile.avoids),
        profile.preferred_budget[0],
        profile.preferred_budget[1]
    ))
    conn.commit()
    conn.close()

def get_profile(user_id: str) -> UserTasteProfile:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
    row = cursor.fetchone()
    conn.close()
    
    if row:
        profile = UserTasteProfile(user_id)
        profile.favorite_brands = json.loads(row["favorite_brands"])
        profile.interests = json.loads(row["interests"])
        profile.avoids = json.loads(row["avoids"])
        profile.preferred_budget = [row["budget_min"], row["budget_max"]]
        return profile
    return UserTasteProfile(user_id)
