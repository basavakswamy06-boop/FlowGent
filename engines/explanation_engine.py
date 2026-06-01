from typing import Dict, Any

def generate_explanation(product: Dict[str, Any]) -> str:
    metrics = product.get("_metrics", {})
    if not metrics:
        return "Recommended based on overall match."
        
    reasons = []
    
    if metrics.get("taste", 0) > 0.6:
        reasons.append("Matches your preferred brands and features")
    elif metrics.get("taste", 0) > 0.3:
        reasons.append("Aligns with your general interests")
        
    if metrics.get("collab", 0) > 0.5:
        reasons.append("Popular among users with similar tastes")
        
    if metrics.get("trend", 0) > 0.6:
        reasons.append("Highly trending right now")
        
    if metrics.get("quality", 0) > 0.7:
        reasons.append("Outstanding user ratings")
        
    if metrics.get("semantic", 0) > 0.6:
        reasons.append("Semantically matches your request perfectly")
        
    if not reasons:
        reasons.append("Solid overall recommendation")
        
    explanation = "Recommended because:\n"
    for r in reasons[:4]:  # Top 4 reasons
        explanation += f"✓ {r}\n"
        
    return explanation.strip()
