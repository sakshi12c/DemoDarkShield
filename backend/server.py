import asyncio
import logging
import os
import re
import time
from urllib.parse import urlparse
import uuid
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, HTTPException, Query, Header
from fastapi.responses import Response
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field
from starlette.middleware.cors import CORSMiddleware

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

from detector import PATTERNS, build_result, fetch_page, is_public_host, make_summary, normalize_url, reference_profile, rule_detect, site_name_from  # noqa: E402
from pdf_report import build_pdf  # noqa: E402
from lib.db import ensure_indexes, seed_rules
from auth import hash_password
from admin import build_admin_router
from routers.contacts import build_contact_router

client = AsyncIOMotorClient(os.environ["MONGO_URL"])
db = client[os.environ["DB_NAME"]]
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")

async def init_database() -> None:
    await ensure_indexes(db)
    # Preserve existing device-based scan history from the previous app version.
    await db.scans.update_many({"client_id": {"$exists": False}, "device_id": {"$exists": True}},
                               [{"$set": {"client_id": "$device_id"}}])
    await seed_rules(db, PATTERNS)
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    admin_password = os.getenv("ADMIN_PASSWORD", "")
    if not admin_email or not admin_password:
        raise RuntimeError("Set both ADMIN_EMAIL and ADMIN_PASSWORD to create the DarkShield admin account")
    if len(os.getenv("JWT_SECRET", "")) < 32:
        raise RuntimeError("Set JWT_SECRET to a random value of at least 32 characters before configuring the admin account")
    if len(admin_password.encode("utf-8")) > 72:
        raise RuntimeError("ADMIN_PASSWORD must be 72 bytes or fewer for bcrypt")
    existing = await db.admins.find_one({"email": admin_email})
    if not existing:
        await db.admins.insert_one({"email": admin_email, "password_hash": hash_password(admin_password),
                                    "created_at": datetime.now(timezone.utc).isoformat()})
    # Seed editable learning content once; later admin deletions stay deleted.
    if not await db.app_settings.find_one({"key": "quiz_seeded"}):
        if await db.quiz_items.count_documents({}) == 0:
            await db.quiz_items.insert_many([
                {"question": "A product page shows 'Only 1 left in stock — 27 people are viewing this!'. What is this most likely?", "options": ["Helpful stock info", "Fake urgency / scarcity", "A shipping update", "A customer review"], "answer": 1, "explain": "Combining low stock with live viewer counts is a classic pressure tactic. These numbers are often fabricated or exaggerated to rush you."},
                {"question": "At checkout a ₹49 'convenience fee' appears that was never shown on the product page. This is called…", "options": ["Hidden costs", "Loyalty reward", "Price matching", "Forced action"], "answer": 0, "explain": "Hidden costs (drip pricing) reveal fees late, when you're already committed. Always compare the final total, not the headline price."},
                {"question": "A pop-up's decline button says 'No thanks, I prefer paying full price'. Which dark pattern is this?", "options": ["Misleading discount", "Scarcity", "Confirm shaming", "Bait and switch"], "answer": 2, "explain": "Confirm shaming uses guilt-laden wording so declining feels foolish. You can safely decline offers you don't want."},
                {"question": "A site asks you to 'Sign up to see the price'. What's the best response?", "options": ["Sign up immediately", "Look for guest browsing or check other stores", "Share your phone number", "Download their app"], "answer": 1, "explain": "Forced actions collect your data before you can make a decision. Seek guest options or compare elsewhere first."},
                {"question": "A timer says 'Deal ends in 04:59'. You refresh and it resets to 05:00. This means…", "options": ["The deal was extended for you", "The timer is fake urgency", "Your internet is slow", "It's a bug that helps you"], "answer": 1, "explain": "Resetting countdowns are fabricated urgency. A genuine deadline doesn't restart on refresh."},
                {"question": "An item shows 'MRP ₹9,999 — now ₹999 (90% OFF)'. What should you do first?", "options": ["Buy before it ends", "Check price history and other stores", "Share it with friends", "Add 3 to cart"], "answer": 1, "explain": "Inflated reference prices make discounts look huge. Price trackers often reveal the item usually sells near the 'sale' price."},
                {"question": "Which of these is NOT a dark pattern?", "options": ["Pre-ticked paid insurance checkbox", "Clear total price shown upfront", "'Last chance!' on an always-available item", "Hard-to-find unsubscribe link"], "answer": 1, "explain": "Transparent, upfront pricing is ethical design. The others are sneaking, false scarcity and obstruction."},
                {"question": "'Flash Sale — Mega Savings!' banners appear every single day on a site. This is an example of…", "options": ["Seasonal pricing", "Misleading discounts / false urgency", "Customer loyalty", "Fair competition"], "answer": 1, "explain": "Permanent 'flash' sales create a false sense of rarity. If a sale never ends, it isn't really a sale."}
            ])
        await db.app_settings.update_one({"key": "quiz_seeded"}, {"$setOnInsert": {"key": "quiz_seeded"}}, upsert=True)
    if not await db.app_settings.find_one({"key": "checklist_seeded"}):
        if await db.checklist_items.count_documents({}) == 0:
            await db.checklist_items.insert_many([
                {"title": "The final price matches expectations", "description": "The checkout total matches the product page."},
                {"title": "No hidden charges are added", "description": "No surprise convenience, platform or handling fees."},
                {"title": "No unnecessary subscriptions are selected", "description": "No pre-ticked memberships or add-ons."},
                {"title": "Return and refund policies are clearly visible", "description": "You can easily find the return window and terms."},
                {"title": "The discount appears genuine", "description": "Compare the price with other stores."}
            ])
        await db.app_settings.update_one({"key": "checklist_seeded"}, {"$setOnInsert": {"key": "checklist_seeded"}}, upsert=True)


app = FastAPI()
api = APIRouter(prefix="/api")
PROJ = {"_id": 0}


class UrlScanIn(BaseModel):
    url: str = Field(min_length=3, max_length=2048)


class ShotScanIn(BaseModel):
    text: str = Field(max_length=50000)
    filename: str = Field(default="", max_length=255)


async def save_scan(client_id: str, website: str, url: str, scan_type: str, result: dict, mode: str, started: float, extra=None) -> dict:
    doc = {"id": str(uuid.uuid4()), "client_id": client_id, "device_id": client_id, "website_name": website, "url": url, "scan_type": scan_type,
           "analysis_mode": mode, "created_at": datetime.now(timezone.utc).isoformat(),
           "duration_ms": int((time.time() - started) * 1000), **result, **(extra or {})}
    await db.scans.insert_one(dict(doc))
    return doc


async def active_patterns():
    rows = await db.detection_rules.find({"enabled": True}).to_list(2000)
    result = {}
    for row in rows:
        key = row["key"]
        result.setdefault(key, {"name": row.get("category", key), "weight": row.get("weight", 10),
                                "explanation": row.get("explanation", ""), "recommendation": row.get("recommendation", ""), "regex": []})
        result[key]["regex"].append(row["phrase"])
    return result


@api.get("/")
async def root():
    return {"message": "DarkShield API"}


@api.post("/scan/url")
async def scan_url(body: UrlScanIn, client_id: str = Header(..., alias="X-Client-Id", min_length=16, max_length=64)):
    started = time.time()
    url = normalize_url(body.url)
    host = urlparse(url).hostname or ""
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}", host.lower()):
        raise HTTPException(400, "Please enter a valid website URL")
    if not await asyncio.to_thread(is_public_host, url):
        raise HTTPException(400, "This address can't be scanned. Enter a public website URL.")
    text, live = await fetch_page(url)
    rules = rule_detect(text, await active_patterns()) if text else {}
    mode = "live"
    ref = reference_profile(url)
    if not live or (ref and (len(rules) < 2 or len(text) < 1000)):
        if ref:
            ref_rules = rule_detect(ref, await active_patterns())
            for k, v in ref_rules.items():
                rules.setdefault(k, v)
            mode = "estimated"
        else:
            mode = "live" if rules else "limited"
    result = build_result(rules, estimated=mode == "estimated", patterns_config=await active_patterns())
    website = site_name_from(url)
    result["summary"] = make_summary(website, result["patterns"], result["risk_level"], mode)
    return await save_scan(client_id, website, url, "URL Scan", result, mode, started)


@api.post("/scan/screenshot")
async def scan_screenshot(body: ShotScanIn, client_id: str = Header(..., alias="X-Client-Id", min_length=16, max_length=64)):
    started = time.time()
    text = body.text.strip()
    config = await active_patterns()
    result = build_result(rule_detect(text, config), patterns_config=config)
    mode = "live" if text else "limited"
    result["summary"] = ("No readable text was found in this screenshot. Try a clearer, higher-resolution screenshot." if not text
                         else make_summary("This screenshot", result["patterns"], result["risk_level"], mode))
    return await save_scan(client_id, "Uploaded Screenshot", body.filename, "Screenshot Scan", result, mode, started,
                           {"extracted_text": text[:3000]})


@api.get("/scans")
async def list_scans(client_id: str = Header(..., alias="X-Client-Id", min_length=16, max_length=64), limit: int = Query(100, le=200)):
    return await db.scans.find({"client_id": client_id}, PROJ).sort("created_at", -1).limit(limit).to_list(limit)


@api.get("/scans/{scan_id}")
async def get_scan(scan_id: str, client_id: str = Header(..., alias="X-Client-Id", min_length=16, max_length=64)):
    doc = await db.scans.find_one({"id": scan_id, "client_id": client_id}, PROJ)
    if not doc:
        raise HTTPException(404, "Scan not found")
    return doc


@api.delete("/scans/{scan_id}")
async def delete_scan(scan_id: str, client_id: str = Header(..., alias="X-Client-Id", min_length=16, max_length=64)):
    r = await db.scans.delete_one({"id": scan_id, "client_id": client_id})
    if not r.deleted_count:
        raise HTTPException(404, "Scan not found")
    return {"deleted": 1}


@api.delete("/scans")
async def clear_scans(client_id: str = Header(..., alias="X-Client-Id", min_length=16, max_length=64)):
    r = await db.scans.delete_many({"client_id": client_id})
    return {"deleted": r.deleted_count}


@api.get("/scans/{scan_id}/pdf")
async def scan_pdf(scan_id: str, client_id: str = Header(..., alias="X-Client-Id", min_length=16, max_length=64)):
    doc = await db.scans.find_one({"id": scan_id, "client_id": client_id}, PROJ)
    if not doc:
        raise HTTPException(404, "Scan not found")
    pdf = await asyncio.to_thread(build_pdf, doc)
    name = f"DarkShield_{doc['website_name'].replace(' ', '_')}_{scan_id[:8]}.pdf"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})



@api.get("/content/quiz")
async def public_quiz():
    items = await db.quiz_items.find({"enabled": {"$ne": False}}, {"_id": 0}).to_list(200)
    return items

@api.get("/content/checklist")
async def public_checklist():
    items = await db.checklist_items.find({"enabled": {"$ne": False}}, {"_id": 0}).to_list(200)
    return items

app.include_router(api)
app.include_router(build_admin_router(db))
app.include_router(build_contact_router(db))
app.add_middleware(CORSMiddleware, allow_credentials=True, allow_origins=[origin.strip() for origin in os.environ.get("CORS_ORIGINS", "*").split(",") if origin.strip()],
                   allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
async def startup():
    await init_database()
    app.state.index_task = None


@app.on_event("shutdown")
async def shutdown():
    if app.state.index_task and not app.state.index_task.done():
        app.state.index_task.cancel()
        with suppress(asyncio.CancelledError):
            await app.state.index_task
    client.close()
