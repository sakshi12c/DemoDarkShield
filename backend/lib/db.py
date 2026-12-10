"""MongoDB helpers and indexes for DarkShield."""
from datetime import datetime, timezone
from pymongo import ASCENDING, DESCENDING

async def ensure_indexes(db):
    await db.scans.create_index([("client_id", ASCENDING), ("created_at", DESCENDING)], name="client_created")
    await db.scans.create_index([("created_at", DESCENDING)], name="created_desc")
    await db.detection_rules.create_index([("key", ASCENDING), ("phrase", ASCENDING)], unique=True, name="rule_phrase")
    await db.contact_messages.create_index([("created_at", DESCENDING)], name="contact_created")
    await db.admins.create_index("email", unique=True, name="admin_email", sparse=True)

async def seed_rules(db, patterns):
    marker = await db.app_settings.find_one({"key": "detection_rules_seeded"})
    if marker:
        return
    for key, item in patterns.items():
        for phrase in item.get("regex", []):
            await db.detection_rules.update_one(
                {"key": key, "phrase": phrase},
                {"$setOnInsert": {"key": key, "category": item["name"], "phrase": phrase,
                    "enabled": True, "weight": item["weight"], "explanation": item["explanation"],
                    "recommendation": item["recommendation"]}}, upsert=True)
    await db.app_settings.update_one({"key": "detection_rules_seeded"},
                                     {"$setOnInsert": {"key": "detection_rules_seeded", "created_at": datetime.now(timezone.utc).isoformat()}},
                                     upsert=True)
