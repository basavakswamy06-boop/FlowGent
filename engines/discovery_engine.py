import json
from typing import List, Dict, Any, Optional

def load_catalog() -> List[Dict[str, Any]]:
    try:
        with open('data/catalog.json', 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return []

def discover_products(
    category: str,
    budget_max: Optional[int] = None,
    budget_min: Optional[int] = None,
    preferred_brands: Optional[List[str]] = None,
    avoid_brands: Optional[List[str]] = None,
    features: Optional[List[str]] = None,
    limit: int = 10
) -> List[Dict[str, Any]]:
    """
    Discovery must never return products outside the requested category.
    """
    catalog = load_catalog()
    
    # Strict category boundary
    results = [p for p in catalog if p.get('category') == category]
    
    # Budget filter
    if budget_max is not None:
        results = [p for p in results if p.get('price', 0) <= budget_max]
    if budget_min is not None:
        results = [p for p in results if p.get('price', 0) >= budget_min]
        
    # Brand inclusion
    if preferred_brands:
        brands_lower = [b.lower() for b in preferred_brands]
        results = [p for p in results if p.get('brand', '').lower() in brands_lower]
        
    # Brand exclusion
    if avoid_brands:
        avoid_lower = [b.lower() for b in avoid_brands]
        results = [p for p in results if p.get('brand', '').lower() not in avoid_lower]
        
    # Features (tags) match
    if features:
        features_lower = set(f.lower() for f in features)
        # We keep products that have at least one matching feature, or if none, we skip filtering
        # To be strict, let's rank them by feature match count later, but for discovery we just filter
        filtered_by_features = []
        for p in results:
            p_tags = set(t.lower() for t in p.get('tags', []))
            if features_lower.intersection(p_tags):
                filtered_by_features.append(p)
        if filtered_by_features:
            results = filtered_by_features

    return results[:limit]
