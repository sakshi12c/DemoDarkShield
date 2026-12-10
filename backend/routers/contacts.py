from datetime import datetime, timezone, timedelta
import hashlib
from fastapi import APIRouter, Request, HTTPException
from models.contacts import ContactMessageIn

def build_contact_router(db):
    router = APIRouter(prefix="/api/contact", tags=["contact"])
    @router.post("")
    async def submit_contact(body: ContactMessageIn, request: Request):
        if body.website.strip():
            return {"submitted": True}
        now = datetime.now(timezone.utc)
        ip = request.client.host if request.client else "unknown"
        ip_hash = hashlib.sha256(ip.encode("utf-8")).hexdigest()
        recent = await db.contact_messages.count_documents({"source_ip_hash": ip_hash, "created_at_dt": {"$gte": now - timedelta(hours=1)}})
        if recent >= 5:
            raise HTTPException(429, "Too many messages. Please try again later.")
        doc = {"name": body.name, "email": str(body.email), "subject": body.subject,
               "message": body.message, "status": "new", "created_at": now.isoformat(),
               "created_at_dt": now, "source_ip_hash": ip_hash}
        await db.contact_messages.insert_one(doc)
        return {"submitted": True, "message": "Thank you. Your message has been sent."}
    return router
