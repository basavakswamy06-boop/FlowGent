import json
import random
import uuid
import os

CATEGORIES = {
    "smartphones": 100,
    "gaming_laptop": 100,
    "smart_tv": 100,
    "headphones": 50,
    "earbuds": 50
}

BRANDS = {
    "smartphones": ["Apple", "Samsung", "Google", "OnePlus", "Xiaomi", "Motorola", "Vivo", "Oppo", "Realme", "Nothing"],
    "smart_tv": ["Samsung", "LG", "Sony", "TCL", "Hisense", "Panasonic", "Philips", "Vizio", "Xiaomi", "Toshiba"],
    "gaming_laptop": ["ASUS", "Acer", "Lenovo", "HP", "Dell", "MSI", "Razer", "Gigabyte", "Alienware"],
    "headphones": ["Sony", "Bose", "Sennheiser", "Audio-Technica", "Apple", "JBL", "Beats", "Skullcandy", "Jabra"],
    "earbuds": ["Apple", "Samsung", "Sony", "Jabra", "Bose", "Sennheiser", "Nothing", "OnePlus", "Google"]
}

MODIFIERS = ["Pro", "Ultra", "Max", "Plus", "Lite", "SE", "Classic", "Neo", "FE", "Slim", "X", "Z", "Gaming"]

def generate_catalog():
    catalog = []
    
    for category, count in CATEGORIES.items():
        brands = BRANDS[category]
        for i in range(count):
            brand = random.choice(brands)
            
            if category == "smartphones":
                base = random.choice(["Galaxy S", "iPhone ", "Pixel ", "Nord ", "Redmi Note ", "Edge ", "X", "Find ", "Phone "])
                number = random.randint(10, 25)
                modifier = random.choice([""] * 5 + MODIFIERS[:6])
                name = f"{brand} {base}{number} {modifier}".strip()
                price = random.randint(15000, 150000)
                tags = random.sample(["camera", "battery", "display", "fast charging", "5G", "gaming", "budget", "premium", "compact"], k=random.randint(2, 5))
                features = {"ram": f"{random.choice([6, 8, 12, 16])}GB", "storage": f"{random.choice([128, 256, 512, 1024])}GB"}
            elif category == "smart_tv":
                base = random.choice(["QLED", "OLED", "UHD", "Crystal", "Bravia", "Mini-LED"])
                size = random.choice([43, 50, 55, 65, 75, 85])
                name = f"{brand} {size}-inch {base} 4K Smart TV"
                price = random.randint(30000, 250000)
                tags = random.sample(["4k", "hdr", "smart", "dolby vision", "gaming mode", "oled", "qled", "budget"], k=random.randint(2, 5))
                features = {"resolution": "4K UHD", "refresh_rate": f"{random.choice([60, 120, 144])}Hz"}
            elif category == "gaming_laptop":
                base = random.choice(["ROG Strix", "TUF", "Predator", "Legion", "Omen", "Alienware", "Stealth", "Blade"])
                name = f"{brand} {base} {random.randint(14, 18)}"
                price = random.randint(60000, 300000)
                tags = random.sample(["gaming", "rtx", "high refresh rate", "rgb", "performance", "creator", "budget gaming"], k=random.randint(2, 5))
                features = {"cpu": random.choice(["Intel i7", "Intel i9", "Ryzen 7", "Ryzen 9"]), "gpu": random.choice(["RTX 4050", "RTX 4060", "RTX 4070", "RTX 4080", "RTX 4090"])}
            elif category == "headphones":
                name = f"{brand} {random.choice(['WH', 'QuietComfort', 'Momentum', 'ATH', 'AirPods Max', 'Tune'])} {random.randint(100, 9000)}"
                price = random.randint(5000, 45000)
                tags = random.sample(["anc", "wireless", "over-ear", "bass", "audiophile", "budget", "travel", "studio"], k=random.randint(2, 5))
                features = {"type": "Over-Ear", "anc": "Yes", "battery": f"{random.randint(20, 60)} hours"}
            elif category == "earbuds":
                name = f"{brand} {random.choice(['AirPods', 'Galaxy Buds', 'WF', 'Elite', 'QuietComfort Earbuds', 'Ear'])} {random.randint(1, 8)} {random.choice(MODIFIERS[:4])}"
                price = random.randint(3000, 25000)
                tags = random.sample(["tws", "anc", "in-ear", "compact", "sports", "calls", "bass", "workout"], k=random.randint(2, 5))
                features = {"type": "In-Ear", "anc": "Yes", "water_resistance": "IPX4"}

            rating = round(random.uniform(3.5, 4.9), 1)
            popularity_score = round(random.uniform(0.1, 1.0), 2)
            
            product = {
                "id": f"prod_{uuid.uuid4().hex[:12]}",
                "name": name,
                "brand": brand,
                "category": category,
                "price": price,
                "rating": rating,
                "features": features,
                "tags": tags,
                "description": f"High quality {category.replace('_', ' ')} from {brand}.",
                "popularity_score": popularity_score
            }
            catalog.append(product)

    os.makedirs("data", exist_ok=True)
    with open("data/catalog.json", "w", encoding="utf-8") as f:
        json.dump(catalog, f, indent=2)

    print(f"Generated {len(catalog)} products in data/catalog.json")

if __name__ == "__main__":
    generate_catalog()
