from models.user_profile import UserTasteProfile
from engines.trend_engine import get_trend_score
from engines.collaborative_engine import get_collaborative_score
from engines.embedding_engine import get_semantic_score
from core.analytics import track_event
from typing import Dict, Any, List

def rank_products(products: List[Dict[str, Any]], user_profile: UserTasteProfile, query: str = "") -> List[Dict[str, Any]]:
    ranked = []
    
    for product in products:
        pid = product["id"]
        brand = product["brand"]
        tags = set(product.get("tags", []))
        
        # 1. Taste Score (Max ~1.0)
        taste_score = 0.0
        if brand in user_profile.favorite_brands:
            taste_score += 0.5
        elif brand in user_profile.avoids:
            taste_score -= 0.5
            
        overlap = len(tags.intersection(set(user_profile.interests)))
        taste_score += min(0.5, overlap * 0.1)
        
        # Budget alignment
        if user_profile.preferred_budget[0] <= product.get("price", 0) <= user_profile.preferred_budget[1]:
            taste_score += 0.2
            
        taste_score = max(0.0, min(1.0, taste_score))
        
        # 2. Collaborative Score
        collab_score = get_collaborative_score(user_profile, pid)
        
        # 3. Trend Score
        trend_score = min(1.0, get_trend_score(pid) / 10.0)
        
        # 4. Quality Score (Rating based)
        rating = product.get("rating", 0.0)
        quality_score = max(0.0, (rating - 3.0) / 2.0)
        
        # 5. Semantic Score
        semantic_score = get_semantic_score(query, pid) if query else 0.0
        
        # Check for cold start (no history)
        is_cold_start = not user_profile.favorite_brands and not user_profile.interests and not user_profile.avoids
        
        if is_cold_start:
            # Cold Start Handling
            popularity_score = product.get("popularity_score", 0.0)
            final_score = (
                0.50 * trend_score +
                0.30 * quality_score +
                0.20 * popularity_score
            )
        else:
            # FINAL SCORE
            final_score = (
                0.35 * taste_score +
                0.25 * collab_score +
                0.20 * trend_score +
                0.10 * quality_score +
                0.10 * semantic_score
            )
        
        # Store metadata for explanation engine
        product["_metrics"] = {
            "taste": taste_score,
            "collab": collab_score,
            "trend": trend_score,
            "quality": quality_score,
            "semantic": semantic_score,
            "popularity": product.get("popularity_score", 0.0),
            "is_cold_start": is_cold_start,
            "final_score": final_score
        }
        ranked.append(product)
        
    ranked.sort(key=lambda x: x["_metrics"]["final_score"], reverse=True)
    
    # Log top 3 recommendations to telemetry
    if ranked:
        top_picks = [{"id": p["id"], "score": p["_metrics"]["final_score"], "cold_start": p["_metrics"].get("is_cold_start", False)} for p in ranked[:3]]
        track_event(user_profile.user_id, "recommendation_ranked", {"query": query, "top_picks": top_picks})
        
    return ranked
