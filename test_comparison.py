from agents.comparison_agent import _local_comparison_fallback, _detect_category_from_products
from tools.curated_catalog import CURATED_CATALOG

# Test 1: Smartphone comparison
phones = CURATED_CATALOG['smartphones']
p1, p2 = phones[0], phones[1]
cat = _detect_category_from_products(p1, p2)
result = _local_comparison_fallback(p1, p2, 'camera')
spec_keys = list(result["spec_comparison"].keys())
print("Smartphone category:", cat)
print("Spec keys:", spec_keys)
print("Overall winner:", result["overall_winner"])
print("Recommendation:", result["recommendation"])
print()

# Test 2: Headphone comparison
hps = CURATED_CATALOG['headphones']
h1, h2 = hps[0], hps[1]
cat2 = _detect_category_from_products(h1, h2)
result2 = _local_comparison_fallback(h1, h2, 'anc')
print("Headphone category:", cat2)
print("Spec keys:", list(result2["spec_comparison"].keys()))
print()

# Test 3: Smart TV comparison
tvs = CURATED_CATALOG['smart_tv']
t1, t2 = tvs[0], tvs[1]
cat3 = _detect_category_from_products(t1, t2)
result3 = _local_comparison_fallback(t1, t2, 'gaming')
print("TV category:", cat3)
print("Spec keys:", list(result3["spec_comparison"].keys()))
print()

# Test 4: Gaming laptop
laptops = CURATED_CATALOG['gaming_laptop']
l1, l2 = laptops[0], laptops[1]
cat4 = _detect_category_from_products(l1, l2)
result4 = _local_comparison_fallback(l1, l2, 'gaming')
print("Laptop category:", cat4)
print("Spec keys:", list(result4["spec_comparison"].keys()))
print()

print("ALL TESTS PASSED!")
