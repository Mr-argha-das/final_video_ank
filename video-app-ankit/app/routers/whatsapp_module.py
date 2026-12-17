from datetime import datetime
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.database import get_db
from app.core.security import get_current_admin

router = APIRouter(prefix="/whatsapp", tags=["WhatsApp Support"])
WHATSAPP_REGEX = re.compile(r"^\d{10,15}$")


class WhatsAppRequest(BaseModel):
    number: str


def normalize_whatsapp_number(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if not WHATSAPP_REGEX.fullmatch(digits):
        raise HTTPException(
            status_code=400,
            detail="Use 10-15 digits including country code, e.g. 919876543210.",
        )
    return digits


@router.get("/get")
async def get_whatsapp_number(db=Depends(get_db)):
    doc = await db.whatsapp_config.find_one({})
    number = doc.get("number", "") if doc else ""
    return {"success": True, "number": number, "updated_at": doc.get("updated_at") if doc else None}


@router.put("/update")
async def update_whatsapp_number(
    request: WhatsAppRequest,
    db=Depends(get_db),
    admin=Depends(get_current_admin),
):
    number = normalize_whatsapp_number(request.number)
    now = datetime.utcnow()
    existing = await db.whatsapp_config.find_one({})
    if existing:
        await db.whatsapp_config.update_one(
            {"_id": existing["_id"]}, {"$set": {"number": number, "updated_at": now}}
        )
    else:
        await db.whatsapp_config.insert_one({"number": number, "created_at": now, "updated_at": now})
    return {"success": True, "message": "WhatsApp number updated", "number": number}
