from datetime import datetime
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.database import get_db
from app.core.security import get_current_admin

router = APIRouter(prefix="/facebook-pixel", tags=["Facebook Pixel"])
PIXEL_ID_REGEX = re.compile(r"^\d{5,30}$")


class FacebookPixelRequest(BaseModel):
    pixel_id: str


def normalize_pixel_id(raw: str) -> str:
    pixel_id = (raw or "").strip()
    if pixel_id and not PIXEL_ID_REGEX.fullmatch(pixel_id):
        raise HTTPException(status_code=400, detail="Pixel ID must contain digits only.")
    return pixel_id


@router.get("/get")
async def get_facebook_pixel(db=Depends(get_db)):
    doc = await db.facebook_pixel_config.find_one({})
    return {
        "success": True,
        "pixel_id": doc.get("pixel_id", "") if doc else "",
        "updated_at": doc.get("updated_at") if doc else None,
    }


@router.put("/update")
async def update_facebook_pixel(
    request: FacebookPixelRequest,
    db=Depends(get_db),
    admin=Depends(get_current_admin),
):
    pixel_id = normalize_pixel_id(request.pixel_id)
    now = datetime.utcnow()
    existing = await db.facebook_pixel_config.find_one({})
    if existing:
        await db.facebook_pixel_config.update_one(
            {"_id": existing["_id"]},
            {"$set": {"pixel_id": pixel_id, "updated_at": now}},
        )
    else:
        await db.facebook_pixel_config.insert_one(
            {"pixel_id": pixel_id, "created_at": now, "updated_at": now}
        )
    return {"success": True, "message": "Facebook Pixel ID updated", "pixel_id": pixel_id}
