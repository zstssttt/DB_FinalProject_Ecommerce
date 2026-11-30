#!/usr/bin/env python3
"""
generate_mongo_data.py — Part 3 data generation for the MongoDB sub-system.

Produces the two MongoDB collections the team's MongoDB part owns:
  * products  (>= 5,000, several categories, each with its own attributes + variants)
  * events    (>= 500,000 views/searches/clicks/cart actions, spread over 12 months)

It does NOT create users/orders/returns — those live in MySQL (a teammate owns them).
Events only *reference* user ids U00001..U10000, which are deterministic, so this script
is independent of the MySQL load. It also dumps products.json as the shared product catalog
(the whole team reads product_id / category from it, so every store stays consistent).

Sarah (U00001) gets a full behavior history baked in: views in the past 6 months,
searches in the past 30 days across all four Chicago time-of-day periods, and cart actions
on two devices (tablet + laptop).

Design decisions (see Part 3 / 5 / 7):
  * stock lives per-variant in MongoDB as an eventually-consistent catalog snapshot
    (MySQL remains the transactional source of truth).
  * all numbers use a FIXED SEED so every run is reproducible and matches teammates.

Usage:
  pip install pymongo faker
  python3 generate_mongo_data.py                      # full scale (5k products, 500k events)
  python3 generate_mongo_data.py --products 500 --events 5000   # quick test run
"""

import argparse
import json
import random
from datetime import datetime, timedelta, timezone

from faker import Faker
# pymongo is imported lazily inside main() so --no-mongo runs without the driver.

SEED = 42
NOW = datetime.now(timezone.utc)

# --------------------------------------------------------------------------- #
# Category specifications: each category defines how to build its attributes
# and its variant dimensions. This is what makes products heterogeneous.
# --------------------------------------------------------------------------- #
COLORS = ["black", "silver", "white", "navy", "red", "aqua-blue", "beige", "green"]
SIZES = ["XS", "S", "M", "L", "XL"]
SHOE_SIZES = ["6", "7", "8", "9", "10", "11", "12"]

CATEGORY_SPECS = {
    "headphones": {
        "weight": 0.22,
        "brands": ["Sony", "Bose", "Sennheiser", "Apple", "JBL", "Anker"],
        "price": (20, 400),
        "noun": ["Headphones", "Earbuds", "Over-Ear", "Earphones"],
        "attributes": lambda f: {
            "battery_life_hours": random.choice([8, 12, 20, 24, 30, 40]),
            "connectivity": random.choice(["bluetooth", "wired", "usb-c"]),
            "weight_g": random.randint(15, 350),
            "noise_cancelling": random.choice([True, False]),
        },
        "variant_dims": lambda: [{"color": c} for c in random.sample(COLORS, random.randint(2, 4))],
    },
    "fashion": {
        "weight": 0.30,
        "brands": ["Aria", "Uniqlo", "Zara", "H&M", "Everlane", "Mango"],
        "price": (15, 200),
        "noun": ["Dress", "Shirt", "Jacket", "Skirt", "Sweater", "Trousers"],
        "attributes": lambda f: {
            "material": random.choice(["cotton", "linen", "polyester", "silk", "wool"]),
            "pattern": random.choice(["solid", "floral", "striped", "checked"]),
            "season": random.choice(["spring", "summer", "autumn", "winter"]),
        },
        "variant_dims": lambda: [
            {"size": s, "color": c}
            for c in random.sample(COLORS, random.randint(1, 2))
            for s in random.sample(SIZES, random.randint(2, 4))
        ],
    },
    "home_decor": {
        "weight": 0.20,
        "brands": ["Kinto", "Muji", "IKEA", "West Elm", "HAY"],
        "price": (10, 300),
        "noun": ["Vase", "Lamp", "Cushion", "Bowl", "Planter", "Frame"],
        "attributes": lambda f: {
            "material": random.choice(["stoneware", "glass", "ceramic", "wood", "metal"]),
            "dimensions_cm": {"h": random.randint(5, 60), "w": random.randint(5, 40),
                              "d": random.randint(5, 40)},
            "weight_g": random.randint(100, 4000),
            "care_instructions": random.choice(["hand wash only", "wipe clean", "dishwasher safe"]),
        },
        "variant_dims": lambda: [{"color": c} for c in random.sample(COLORS, random.randint(1, 3))],
    },
    "footwear": {
        "weight": 0.15,
        "brands": ["Nike", "Adidas", "New Balance", "Converse", "Vans"],
        "price": (30, 250),
        "noun": ["Sneakers", "Boots", "Loafers", "Sandals", "Runners"],
        "attributes": lambda f: {
            "material": random.choice(["leather", "canvas", "mesh", "suede"]),
            "gender": random.choice(["men", "women", "unisex"]),
            "style": random.choice(["casual", "sport", "formal"]),
        },
        "variant_dims": lambda: [
            {"size": s, "color": c}
            for c in random.sample(COLORS, random.randint(1, 2))
            for s in random.sample(SHOE_SIZES, random.randint(3, 5))
        ],
    },
    "electronics": {
        "weight": 0.13,
        "brands": ["Samsung", "LG", "Dell", "Logitech", "Xiaomi"],
        "price": (50, 1500),
        "noun": ["Monitor", "Keyboard", "Mouse", "Speaker", "Charger", "Webcam"],
        "attributes": lambda f: {
            "warranty_months": random.choice([12, 24, 36]),
            "power_w": random.randint(5, 150),
            "connectivity": random.choice(["bluetooth", "usb-c", "wifi", "wired"]),
        },
        "variant_dims": lambda: [{"color": c} for c in random.sample(COLORS, random.randint(1, 3))],
    },
}
CATEGORIES = list(CATEGORY_SPECS)
CATEGORY_WEIGHTS = [CATEGORY_SPECS[c]["weight"] for c in CATEGORIES]

# --------------------------------------------------------------------------- #
# $jsonSchema validators (mirror schema_setup.js / behavior_events.js)
# --------------------------------------------------------------------------- #
PRODUCT_VALIDATOR = {"$jsonSchema": {
    "bsonType": "object",
    "required": ["_id", "product_id", "name", "category", "base_price", "created_at", "variants"],
    "properties": {
        "_id": {"bsonType": "string"},
        "product_id": {"bsonType": "string", "pattern": "^P[0-9]{5}$"},
        "name": {"bsonType": "string"},
        "category": {"enum": CATEGORIES},
        "brand": {"bsonType": "string"},
        "base_price": {"bsonType": ["double", "int"], "minimum": 0},
        "created_at": {"bsonType": "date"},
        "attributes": {"bsonType": "object"},
        "variants": {"bsonType": "array", "minItems": 1, "items": {
            "bsonType": "object",
            "required": ["variant_id", "sku_attrs", "stock", "price"],
            "properties": {
                "variant_id": {"bsonType": "string", "pattern": "^V[0-9]{6}$"},
                "sku_attrs": {"bsonType": "object"},
                "stock": {"bsonType": ["int", "long"], "minimum": 0},
                "price": {"bsonType": ["double", "int"], "minimum": 0},
            }}},
    }}}

EVENT_VALIDATOR = {"$jsonSchema": {
    "bsonType": "object",
    "required": ["event_type", "user_id", "ts"],
    "properties": {
        "event_type": {"enum": ["view", "search", "click", "cart_add", "cart_remove"]},
        "user_id": {"bsonType": "string", "pattern": "^U[0-9]{5}$"},
        "session_id": {"bsonType": "string"},
        "device": {"enum": ["tablet", "laptop", "phone", "desktop"]},
        "ts": {"bsonType": "date"},
        "product_id": {"bsonType": "string"},
        "category": {"bsonType": "string"},
        "dwell_ms": {"bsonType": ["int", "long"], "minimum": 0},
        "query": {"bsonType": "string"},
        "results_count": {"bsonType": ["int", "long"], "minimum": 0},
        "position": {"bsonType": ["int", "long"], "minimum": 0},
        "variant_id": {"bsonType": "string"},
        "qty": {"bsonType": ["int", "long"], "minimum": 0},
        "cart_id": {"bsonType": "string"},
    }}}

DEVICES = ["tablet", "laptop", "phone", "desktop"]


def pid(i):  return f"P{i:05d}"
def uid(i):  return f"U{i:05d}"
def vid(i):  return f"V{i:06d}"
def sid(i):  return f"S{i:06d}"
def cid(i):  return f"C{i:06d}"


# --------------------------------------------------------------------------- #
# Product generation
# --------------------------------------------------------------------------- #
def generate_products(fake, n):
    products = []
    variant_counter = 0
    for i in range(1, n + 1):
        # P00001 is forced to headphones so Sarah's story product exists at a known id.
        category = "headphones" if i == 1 else random.choices(CATEGORIES, CATEGORY_WEIGHTS)[0]
        spec = CATEGORY_SPECS[category]
        brand = random.choice(spec["brands"])
        lo, hi = spec["price"]
        base_price = round(random.uniform(lo, hi), 2)

        variants = []
        for dims in spec["variant_dims"]():
            variant_counter += 1
            variants.append({
                "variant_id": vid(variant_counter),
                "sku_attrs": dims,
                "stock": random.randint(0, 40),          # some < 5 so Task 3 returns rows
                "price": base_price,
            })

        created = NOW - timedelta(days=random.randint(0, 365))
        products.append({
            "_id": pid(i), "product_id": pid(i),
            "name": f"{brand} {random.choice(spec['noun'])} {fake.word().capitalize()}",
            "category": category, "brand": brand,
            "base_price": base_price,
            "created_at": created,
            "attributes": spec["attributes"](fake),
            "variants": variants,
        })
    return products


# --------------------------------------------------------------------------- #
# Event generation (bulk random + Sarah's scripted history)
# --------------------------------------------------------------------------- #
SEARCH_TERMS = ["noise cancelling headphones", "wireless earbuds", "summer dress",
                "ceramic vase", "running shoes", "4k monitor", "linen shirt",
                "table lamp", "bluetooth speaker", "winter boots"]
EVENT_TYPES = ["view", "search", "click", "cart_add", "cart_remove"]
EVENT_WEIGHTS = [0.55, 0.15, 0.18, 0.09, 0.03]


def random_event(fake, products, n_users):
    et = random.choices(EVENT_TYPES, EVENT_WEIGHTS)[0]
    user = uid(random.randint(1, n_users))
    ts = NOW - timedelta(seconds=random.randint(0, 365 * 24 * 3600))
    device = random.choice(DEVICES)
    session = sid(random.randint(1, n_users * 3))
    ev = {"event_type": et, "user_id": user, "session_id": session, "device": device, "ts": ts}

    if et == "search":
        ev["query"] = random.choice(SEARCH_TERMS)
        ev["results_count"] = random.randint(0, 120)
    else:
        p = random.choice(products)
        ev["product_id"] = p["product_id"]
        ev["category"] = p["category"]
        if et == "view":
            ev["dwell_ms"] = random.randint(2000, 120000)
        elif et == "click":
            ev["position"] = random.randint(1, 20)
        else:  # cart_add / cart_remove
            v = random.choice(p["variants"])
            ev["variant_id"] = v["variant_id"]
            ev["qty"] = random.randint(1, 3)
            ev["cart_id"] = cid(random.randint(1, n_users))
    return ev


def sarah_events(products):
    """Scripted history for Sarah (U00001): views (6mo), searches (30d, all periods),
    carts on two devices."""
    headphones = next(p for p in products if p["category"] == "headphones")  # P00001
    dress = next(p for p in products if p["category"] == "fashion")
    vase = next(p for p in products if p["category"] == "home_decor")
    U = "U00001"
    evs = []

    # --- views over the past 6 months (newest first will be Task 2) ---
    view_plan = [(headphones, 170, "tablet", "S000001"), (headphones, 30, "laptop", "S000020"),
                 (headphones, 3, "tablet", "S000041"), (dress, 20, "laptop", "S000022"),
                 (dress, 2, "phone", "S000042"), (vase, 1, "tablet", "S000043")]
    for prod, days_ago, dev, sess in view_plan:
        evs.append({"event_type": "view", "user_id": U, "session_id": sess, "device": dev,
                    "ts": NOW - timedelta(days=days_ago), "product_id": prod["product_id"],
                    "category": prod["category"], "dwell_ms": random.randint(25000, 65000)})

    # --- searches in the past 30 days: UTC hours chosen to hit all 4 Chicago periods ---
    # Chicago = UTC-6 (Nov). 08:30Z->night, 09:00Z->night, 15:00Z->morning,
    #                        20:00Z->afternoon, 02:00Z->evening (prev day).
    search_plan = [("noise cancelling headphones", 5, 8, 30), ("noise cancelling headphones", 3, 9, 0),
                   ("wireless earbuds", 4, 15, 0), ("summer dress", 4, 20, 0), ("ceramic vase", 3, 2, 0)]
    for term, days_ago, hour, minute in search_plan:
        ts = (NOW - timedelta(days=days_ago)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        evs.append({"event_type": "search", "user_id": U, "session_id": "S000041",
                    "device": "tablet", "ts": ts, "query": term, "results_count": random.randint(10, 60)})

    # --- cart actions on two devices (tablet + laptop) ---
    hv = headphones["variants"][0]
    evs.append({"event_type": "cart_add", "user_id": U, "session_id": "S000001", "device": "tablet",
                "ts": NOW - timedelta(days=3), "product_id": headphones["product_id"],
                "variant_id": hv["variant_id"], "qty": 1, "cart_id": "C000001"})
    dv = dress["variants"][0]
    evs.append({"event_type": "cart_add", "user_id": U, "session_id": "S000020", "device": "laptop",
                "ts": NOW - timedelta(days=2), "product_id": dress["product_id"],
                "variant_id": dv["variant_id"], "qty": 1, "cart_id": "C000001"})
    return evs


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uri", default="mongodb://127.0.0.1:27017/?serverSelectionTimeoutMS=15000")
    ap.add_argument("--db", default="ecommerce")
    ap.add_argument("--products", type=int, default=5000)
    ap.add_argument("--events", type=int, default=500000)
    ap.add_argument("--users", type=int, default=10000)
    ap.add_argument("--batch", type=int, default=5000)
    ap.add_argument("--dump-json", default="products.json")
    ap.add_argument("--dump-events", default="",
                    help="if set, stream every event to this JSONL file (one JSON object per line)")
    ap.add_argument("--no-mongo", action="store_true",
                    help="skip all MongoDB work; just generate data and write the dump files")
    args = ap.parse_args()

    random.seed(SEED)
    fake = Faker()
    Faker.seed(SEED)

    db = client = None
    if not args.no_mongo:
        from pymongo import MongoClient
        client = MongoClient(args.uri)
        db = client[args.db]

    # ---- products ----
    print(f"Generating {args.products} products ...")
    products = generate_products(fake, args.products)
    if db is not None:
        db.drop_collection("products")
        db.create_collection("products", validator=PRODUCT_VALIDATOR,
                             validationLevel="moderate", validationAction="error")
        db.products.create_index("category")
        db.products.create_index("variants.stock")
        db.products.create_index([("category", 1), ("variants.sku_attrs.color", 1)])
        db.products.create_index([("category", 1), ("variants.sku_attrs.size", 1)])
        db.products.insert_many(products)
        print(f"  inserted {db.products.count_documents({})} products")

    if args.dump_json:
        with open(args.dump_json, "w") as fh:
            json.dump(products, fh, default=str, indent=2)
        print(f"  wrote shared catalog -> {args.dump_json}")

    # ---- events ----
    print(f"Generating {args.events} events ...")
    if db is not None:
        db.drop_collection("events")
        db.create_collection("events", validator=EVENT_VALIDATOR,
                             validationLevel="moderate", validationAction="error")
        db.events.create_index([("user_id", 1), ("event_type", 1), ("ts", -1)])
        db.events.create_index([("event_type", 1), ("product_id", 1)])
        db.events.create_index("ts")

    # Optional JSONL sink: stream each event to disk one line at a time, so RAM
    # stays flat no matter how many events we generate.
    events_fh = open(args.dump_events, "w") if args.dump_events else None

    def sink(ev_list):
        if db is not None:
            db.events.insert_many(ev_list, ordered=False)
        if events_fh is not None:
            for ev in ev_list:
                events_fh.write(json.dumps(ev, default=str) + "\n")

    sink(sarah_events(products))  # scripted Sarah history first

    batch, inserted = [], 0
    for _ in range(args.events):
        batch.append(random_event(fake, products, args.users))
        if len(batch) >= args.batch:
            sink(batch)
            inserted += len(batch)
            batch = []
            print(f"  ... {inserted} events", end="\r")
    if batch:
        sink(batch)
        inserted += len(batch)
    print(f"\n  generated {inserted} random events (+ Sarah's scripted history)")
    if db is not None:
        print(f"  inserted {db.events.count_documents({})} events total into MongoDB")
    if events_fh is not None:
        events_fh.close()
        print(f"  wrote events -> {args.dump_events}")

    # ---- quick verification (needs MongoDB) ----
    if db is not None:
        print("\n=== verification ===")
        print("Task 5 (top 3 viewed products):")
        for row in db.events.aggregate([{"$match": {"event_type": "view"}},
                                        {"$group": {"_id": "$product_id", "views": {"$sum": 1}}},
                                        {"$sort": {"views": -1}}, {"$limit": 3}]):
            print("  ", row)
        print("Task 6 (Sarah searches by Chicago period):")
        for row in db.events.aggregate([
                {"$match": {"user_id": "U00001", "event_type": "search"}},
                {"$addFields": {"h": {"$hour": {"date": "$ts", "timezone": "America/Chicago"}}}},
                {"$addFields": {"period": {"$switch": {"branches": [
                    {"case": {"$lt": ["$h", 6]}, "then": "night"},
                    {"case": {"$lt": ["$h", 12]}, "then": "morning"},
                    {"case": {"$lt": ["$h", 18]}, "then": "afternoon"}],
                    "default": "evening"}}}},
                {"$group": {"_id": {"term": "$query", "period": "$period"}, "count": {"$sum": 1}}},
                {"$sort": {"count": -1}}]):
            print("  ", row)
        client.close()
    print("\nDone.")


if __name__ == "__main__":
    main()
