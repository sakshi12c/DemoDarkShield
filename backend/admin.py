from datetime import datetime, timezone
import re
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field, field_validator
from auth import require_admin, verify_password, create_token
from bson import ObjectId

def as_oid(value: str):
    if not ObjectId.is_valid(value):
        raise HTTPException(404, "Item not found")
    return ObjectId(value)

VALID_PATTERN_KEYS = {"fake_urgency", "scarcity", "hidden_costs", "confirm_shaming", "forced_action", "misleading_discount"}

class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)
class RuleIn(BaseModel):
    key: str = Field(min_length=2, max_length=60)
    category: str = Field(min_length=2, max_length=100)
    phrase: str = Field(min_length=1, max_length=300)
    enabled: bool = True
    weight: int = Field(default=10, ge=0, le=100)
    explanation: str = Field(default="", max_length=1000)
    recommendation: str = Field(default="", max_length=1000)
    @field_validator("key")
    @classmethod
    def valid_category(cls, value):
        if value not in VALID_PATTERN_KEYS:
            raise ValueError("Choose one of the six existing detection categories")
        return value
    @field_validator("phrase")
    @classmethod
    def valid_regex(cls, value):
        try: re.compile(value, re.IGNORECASE)
        except re.error as exc: raise ValueError(f"Invalid regular expression: {exc}")
        return value
class ContentIn(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    content: dict = Field(default_factory=dict)
    enabled: bool = True

def content_document(collection, body):
    content = body.content
    if collection.name == "quiz_items":
        options = content.get("options")
        answer = content.get("answer")
        if not isinstance(options, list) or not 2 <= len(options) <= 8 or not all(isinstance(x, str) and x.strip() for x in options):
            raise HTTPException(422, "Quiz options must contain between 2 and 8 non-empty choices")
        if not isinstance(answer, int) or answer < 0 or answer >= len(options):
            raise HTTPException(422, "Quiz answer must be a valid option index")
        explain = content.get("explain", "")
        if not isinstance(explain, str) or len(explain) > 1000:
            raise HTTPException(422, "Quiz explanation must be 1,000 characters or fewer")
        return {"question": body.title, "options": options, "answer": answer, "explain": explain, "enabled": body.enabled}
    description = content.get("description", "")
    if not isinstance(description, str) or len(description) > 1000:
        raise HTTPException(422, "Checklist description must be 1,000 characters or fewer")
    return {"title": body.title, "description": description, "enabled": body.enabled}

def build_admin_router(db):
    router = APIRouter(prefix="/api/admin", tags=["admin"])
    guard = [Depends(require_admin)]
    @router.post("/login")
    async def login(body: LoginIn):
        admin = await db.admins.find_one({"email": body.email.lower()}, {"_id": 0})
        if not admin or not verify_password(body.password, admin.get("password_hash", "")):
            raise HTTPException(401, "Incorrect admin email or password")
        return {"access_token": create_token(admin["email"]), "token_type": "bearer", "email": admin["email"]}
    @router.get("/me", dependencies=guard)
    async def me(admin=Depends(require_admin)):
        return admin
    @router.get("/dashboard", dependencies=guard)
    async def dashboard():
        today = datetime.now(timezone.utc).date().isoformat()
        total = await db.scans.count_documents({})
        today_count = await db.scans.count_documents({"created_at": {"$regex": f"^{today}"}})
        levels = {level: await db.scans.count_documents({"risk_level": level}) for level in ["Low", "Medium", "High"]}
        sites = await db.scans.aggregate([{"$group": {"_id": "$website_name", "count": {"$sum": 1}}}, {"$sort": {"count": -1}}, {"$limit": 8}]).to_list(8)
        cats = await db.scans.aggregate([{"$unwind": "$patterns"}, {"$group": {"_id": "$patterns.name", "count": {"$sum": 1}}}, {"$sort": {"count": -1}}, {"$limit": 8}]).to_list(8)
        return {"total_scans": total, "scans_today": today_count, "risk_counts": levels,
                "most_scanned_sites": sites, "common_categories": cats}
    @router.get("/scans", dependencies=guard)
    async def scans(search: str = "", risk: str = "", scan_type: str = "", limit: int = Query(200, ge=1, le=500)):
        q = {}
        if risk in ["Low", "Medium", "High"]: q["risk_level"] = risk
        if scan_type: q["scan_type"] = scan_type
        if search:
            term = re.escape(search)
            q["$or"] = [{"website_name": {"$regex": term, "$options": "i"}}, {"url": {"$regex": term, "$options": "i"}}, {"client_id": {"$regex": term, "$options": "i"}}]
        return await db.scans.find(q, {"_id": 0}).sort("created_at", -1).limit(limit).to_list(limit)
    @router.get("/scans/{scan_id}", dependencies=guard)
    async def scan_detail(scan_id: str):
        item = await db.scans.find_one({"id": scan_id}, {"_id": 0})
        if not item: raise HTTPException(404, "Scan not found")
        return item
    @router.delete("/scans/{scan_id}", dependencies=guard)
    async def delete_scan(scan_id: str):
        result = await db.scans.delete_one({"id": scan_id})
        if not result.deleted_count: raise HTTPException(404, "Scan not found")
        return {"deleted": 1}
    @router.get("/rules", dependencies=guard)
    async def rules():
        rows = await db.detection_rules.find({}).sort([("key", 1), ("phrase", 1)]).to_list(1000)
        return [{**{k: v for k, v in row.items() if k != "_id"}, "id": str(row["_id"])} for row in rows]
    @router.post("/rules", dependencies=guard)
    async def add_rule(body: RuleIn):
        doc = body.model_dump()
        try: await db.detection_rules.insert_one(doc)
        except Exception: raise HTTPException(409, "This phrase already exists in the category")
        return doc
    @router.put("/rules/{rule_id}", dependencies=guard)
    async def edit_rule(rule_id: str, body: RuleIn):
        doc = body.model_dump()
        r = await db.detection_rules.update_one({"_id": as_oid(rule_id)}, {"$set": doc})
        if not r.matched_count: raise HTTPException(404, "Rule not found")
        return {"updated": True}
    @router.patch("/rules/{rule_id}/toggle", dependencies=guard)
    async def toggle_rule(rule_id: str):
        item = await db.detection_rules.find_one({"_id": as_oid(rule_id)})
        if not item: raise HTTPException(404, "Rule not found")
        await db.detection_rules.update_one({"_id": as_oid(rule_id)}, {"$set": {"enabled": not item.get("enabled", True)}})
        return {"enabled": not item.get("enabled", True)}
    @router.delete("/rules/{rule_id}", dependencies=guard)
    async def delete_rule(rule_id: str):
        r = await db.detection_rules.delete_one({"_id": as_oid(rule_id)})
        if not r.deleted_count: raise HTTPException(404, "Rule not found")
        return {"deleted": 1}
    def make_list_content(collection):
        async def endpoint():
            rows = await collection.find({}).to_list(500)
            return [{**{k: v for k, v in row.items() if k != "_id"}, "id": str(row["_id"])} for row in rows]
        return endpoint

    def make_create_content(collection):
        async def endpoint(body: ContentIn):
            doc = content_document(collection, body)
            await collection.insert_one(doc)
            return doc
        return endpoint

    def make_update_content(collection):
        async def endpoint(item_id: str, body: ContentIn):
            values = content_document(collection, body)
            result = await collection.update_one({"_id": as_oid(item_id)}, {"$set": values})
            if not result.matched_count:
                raise HTTPException(404, "Item not found")
            return {"updated": True}
        return endpoint

    def make_delete_content(collection):
        async def endpoint(item_id: str):
            result = await collection.delete_one({"_id": as_oid(item_id)})
            if not result.deleted_count:
                raise HTTPException(404, "Item not found")
            return {"deleted": 1}
        return endpoint

    for collection_name in ("quiz_items", "checklist_items"):
        collection = db[collection_name]
        path = "/" + collection_name.replace("_items", "")
        router.add_api_route(path, make_list_content(collection), methods=["GET"], dependencies=guard)
        router.add_api_route(path, make_create_content(collection), methods=["POST"], dependencies=guard)
        router.add_api_route(path + "/{item_id}", make_update_content(collection), methods=["PUT"], dependencies=guard)
        router.add_api_route(path + "/{item_id}", make_delete_content(collection), methods=["DELETE"], dependencies=guard)
    @router.get("/contacts", dependencies=guard)
    async def contacts(status: str = ""):
        q = {"status": status} if status in ["new", "read"] else {}
        rows = await db.contact_messages.find(q, {"source_ip": 0, "source_ip_hash": 0, "created_at_dt": 0}).sort("created_at", -1).to_list(500)
        return [{**{k: v for k, v in row.items() if k != "_id"}, "id": str(row["_id"])} for row in rows]
    @router.patch("/contacts/{message_id}/read", dependencies=guard)
    async def mark_read(message_id: str):
        r = await db.contact_messages.update_one({"_id": as_oid(message_id)}, {"$set": {"status": "read"}})
        if not r.matched_count: raise HTTPException(404, "Message not found")
        return {"status": "read"}
    @router.delete("/contacts/{message_id}", dependencies=guard)
    async def delete_contact(message_id: str):
        r = await db.contact_messages.delete_one({"_id": as_oid(message_id)})
        if not r.deleted_count: raise HTTPException(404, "Message not found")
        return {"deleted": 1}
    return router
