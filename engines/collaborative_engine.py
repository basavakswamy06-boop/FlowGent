from core.db import get_db_connection
from models.user_profile import UserTasteProfile
from typing import Dict, List

def get_collaborative_score(user_profile: UserTasteProfile, product_id: str) -> float:
    """
    Finds users with similar taste profiles (based on overlapping favorite brands and interests).
    Returns a score based on how much those similar users interacted with the given product.
    """
    if not user_profile.favorite_brands and not user_profile.interests:
        return 0.0

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM users WHERE user_id != ?', (user_profile.user_id,))
    all_users = cursor.fetchall()
    
    import json
    similar_users = []
    for u in all_users:
        u_brands = set(json.loads(u["favorite_brands"]))
        u_interests = set(json.loads(u["interests"]))
        
        brand_overlap = len(set(user_profile.favorite_brands).intersection(u_brands))
        interest_overlap = len(set(user_profile.interests).intersection(u_interests))
        
        similarity = (brand_overlap * 2) + interest_overlap
        if similarity > 0:
            similar_users.append((u["user_id"], similarity))
            
    if not similar_users:
        conn.close()
        return 0.0
        
    # Find how these similar users interacted with the product
    user_ids = [u[0] for u in similar_users]
    placeholders = ','.join(['?']*len(user_ids))
    
    query = f'''
        SELECT user_id, action FROM interactions 
        WHERE product_id = ? AND user_id IN ({placeholders})
    '''
    cursor.execute(query, [product_id] + user_ids)
    interactions = cursor.fetchall()
    conn.close()
    
    score = 0.0
    sim_dict = dict(similar_users)
    
    for row in interactions:
        uid = row["user_id"]
        action = row["action"]
        weight = 0
        if action == "like": weight = 3
        elif action == "purchase": weight = 5
        elif action == "view": weight = 1
        elif action == "dislike": weight = -3
        elif action == "swap": weight = -1
        
        score += weight * sim_dict.get(uid, 1)
        
    # Normalize loosely
    return max(0.0, score / 10.0)
