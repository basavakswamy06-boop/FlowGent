from core.db import get_db_connection
from typing import List, Dict, Any

def get_trending_products(category: str = None, time_frame: str = 'all_time', limit: int = 5) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # We score trends by recent interactions (likes + 3, views + 1, purchase + 5)
    
    time_condition = ""
    if time_frame == 'today':
        time_condition = "WHERE timestamp >= date('now')"
    elif time_frame == 'this_week':
        time_condition = "WHERE timestamp >= date('now', '-7 days')"
        
    # Add time-decay (exponential decay approximation): older interactions count less.
    query = f'''
        SELECT product_id,
               SUM(
                   (CASE WHEN action='purchase' THEN 5
                         WHEN action='like' THEN 3
                         WHEN action='view' THEN 1
                         WHEN action='swap' THEN -1
                         WHEN action='dislike' THEN -3
                         ELSE 0 END)
                   * max(0.1, (1.0 - (julianday('now') - julianday(timestamp))/30.0))
               ) as trend_score
        FROM interactions
        {time_condition}
        GROUP BY product_id
        ORDER BY trend_score DESC
    '''
    cursor.execute(query)
    rows = cursor.fetchall()
    conn.close()
    
    # Needs to join with catalog for category filtering
    import json
    with open('data/catalog.json', 'r', encoding='utf-8') as f:
        catalog = json.load(f)
    product_map = {p["id"]: p for p in catalog}
    
    trending = []
    for r in rows:
        pid = r["product_id"]
        score = r["trend_score"]
        if score <= 0: continue
        
        p = product_map.get(pid)
        if p:
            if category and p.get("category") != category:
                continue
            trending.append({"product": p, "trend_score": score})
            if len(trending) >= limit:
                break
                
    return trending

def get_trend_score(product_id: str) -> float:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT SUM(
                   (CASE WHEN action='purchase' THEN 5
                         WHEN action='like' THEN 3
                         WHEN action='view' THEN 1
                         WHEN action='swap' THEN -1
                         WHEN action='dislike' THEN -3
                         ELSE 0 END)
                   * max(0.1, (1.0 - (julianday('now') - julianday(timestamp))/30.0))
               ) as score
        FROM interactions WHERE product_id = ?
    ''', (product_id,))
    row = cursor.fetchone()
    conn.close()
    return float(row["score"] or 0.0)
