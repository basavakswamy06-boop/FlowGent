import os
import sys

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from engines.category_classifier import classify_category

def test_classifier():
    queries = [
        ("best smartphone under 50000", "smartphones"),
        ("oled display phone", "smartphones"),
        ("phone with 4k recording", "smartphones"),
        ("55 inch 4k television", "smart_tv"),
        ("oled tv", "smart_tv"),
        ("gaming laptop", "gaming_laptop"),
        ("noise cancelling headphones", "headphones"),
        ("wireless earbuds", "earbuds"),
        ("samsung galaxy s24 ultra", "smartphones"),
        ("lg oled tv", "smart_tv"),
        ("apple airpods pro", "earbuds"),
        ("iphone 16 pro max", "smartphones")
    ]
    
    passed = 0
    for query, expected in queries:
        result = classify_category(query)
        if result == expected:
            passed += 1
            print(f"PASS: '{query}' -> {result}")
        else:
            print(f"FAIL: '{query}' -> {result} (Expected {expected})")
            
    print(f"\nTests passed: {passed}/{len(queries)}")

if __name__ == "__main__":
    test_classifier()
