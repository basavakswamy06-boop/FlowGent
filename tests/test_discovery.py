import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from engines.discovery_engine import discover_products

def test_discovery_boundaries():
    # We generated catalog previously, so we test it
    phones = discover_products("smartphones", limit=50)
    for p in phones:
        assert p["category"] == "smartphones"
        
    tvs = discover_products("smart_tv", limit=50)
    for t in tvs:
        assert t["category"] == "smart_tv"
        
    print("PASS: Discovery engine respects strict category boundaries.")

if __name__ == "__main__":
    test_discovery_boundaries()
