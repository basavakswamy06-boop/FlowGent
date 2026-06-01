import json

with open("data/catalog.json", "r", encoding="utf-8") as f:
    catalog = json.load(f)

# The new phones to add
new_phones = [
    {
        "id": "prod_phone_op12",
        "name": "OnePlus 12 5G",
        "brand": "OnePlus",
        "category": "smartphones",
        "price": 64999,
        "rating": 4.6,
        "reviews": 1100,
        "image_url": "https://m.media-amazon.com/images/I/717Qo4MH97L._SX679_.jpg",
        "tags": ["gaming", "camera", "battery"],
        "specs": {
            "chipset": "Snapdragon 8 Gen 3",
            "ram": "12GB",
            "storage": "256GB",
            "display": "6.82 inch 120Hz ProXDR",
            "rear_camera": "50MP + 64MP + 48MP",
            "battery": "5400 mAh",
            "charging": "100W SUPERVOOC"
        }
    },
    {
        "id": "prod_phone_px8p",
        "name": "Google Pixel 8 Pro",
        "brand": "Google",
        "category": "smartphones",
        "price": 89999,
        "rating": 4.5,
        "reviews": 950,
        "image_url": "https://m.media-amazon.com/images/I/61NlA7h9bXL._SX679_.jpg",
        "tags": ["camera", "ai", "display"],
        "specs": {
            "chipset": "Tensor G3",
            "ram": "12GB",
            "storage": "128GB",
            "display": "6.7 inch 120Hz Super Actua",
            "rear_camera": "50MP + 48MP + 48MP",
            "battery": "5050 mAh",
            "charging": "30W"
        }
    },
    {
        "id": "prod_phone_ne2",
        "name": "Nothing Phone (2)",
        "brand": "Nothing",
        "category": "smartphones",
        "price": 44999,
        "rating": 4.3,
        "reviews": 820,
        "image_url": "https://m.media-amazon.com/images/I/718y6P9vj8L._SX679_.jpg",
        "tags": ["gaming", "design", "battery"],
        "specs": {
            "chipset": "Snapdragon 8+ Gen 1",
            "ram": "12GB",
            "storage": "256GB",
            "display": "6.7 inch 120Hz OLED",
            "rear_camera": "50MP + 50MP",
            "battery": "4700 mAh",
            "charging": "45W"
        }
    },
    {
        "id": "prod_phone_s23fe",
        "name": "Samsung Galaxy S23 FE",
        "brand": "Samsung",
        "category": "smartphones",
        "price": 54999,
        "rating": 4.4,
        "reviews": 1500,
        "image_url": "https://m.media-amazon.com/images/I/71Xm06oR1mL._SX679_.jpg",
        "tags": ["camera", "value", "display"],
        "specs": {
            "chipset": "Exynos 2200",
            "ram": "8GB",
            "storage": "128GB",
            "display": "6.4 inch 120Hz AMOLED",
            "rear_camera": "50MP + 12MP + 8MP",
            "battery": "4500 mAh",
            "charging": "25W"
        }
    }
]

# Avoid duplicates
existing_ids = {p["id"] for p in catalog}
for phone in new_phones:
    if phone["id"] not in existing_ids:
        catalog.append(phone)

with open("data/catalog.json", "w", encoding="utf-8") as f:
    json.dump(catalog, f, indent=2)

print("Added new smartphones to catalog.json")
