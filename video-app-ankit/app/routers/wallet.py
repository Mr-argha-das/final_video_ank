from fastapi import APIRouter, HTTPException, Depends, Query, UploadFile, File, Form
from datetime import datetime
from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ReturnDocument
from typing import Optional
from pydantic import BaseModel
import asyncio
import io
import os
import re
import uuid

import aiofiles
from PIL import Image

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_user, get_current_admin
from app.utils.helpers import serialize_doc
from app.utils.ocr_utils import (
    OCRUnavailableError,
    analyze_payment_screenshot,
    match_utr,
    normalize_utr,
)
from app.routers.upid_module import validate_upid

router = APIRouter(prefix="/wallet", tags=["Wallet"])

QR_UPLOAD_DIR = "static/uploads/qr"
DEPOSIT_UPLOAD_DIR = "static/uploads/deposits"
os.makedirs(QR_UPLOAD_DIR, exist_ok=True)
os.makedirs(DEPOSIT_UPLOAD_DIR, exist_ok=True)

ALLOWED_IMAGE_EXTS = {"jpg", "jpeg", "png", "webp"}
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}

MAX_PENDING_DEPOSITS = 5  # ek user ki max pending deposit/recharge requests


async def _read_valid_image(upload: UploadFile, field_label: str) -> tuple:
    """QR/screenshot upload validate karo: extension + content-type + size + Pillow.

    Returns (bytes, ext). Unsafe filename kabhi use nahi hota — sirf whitelisted
    extension aage jaata hai (actual filename caller uuid se banata hai).
    """
    filename = upload.filename or ""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_IMAGE_EXTS:
        raise HTTPException(status_code=400, detail=f"{field_label}: sirf JPG/PNG/WEBP images allowed")

    content_type = (upload.content_type or "").split(";")[0].strip().lower()
    if content_type and content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail=f"{field_label}: sirf JPG/PNG/WEBP images allowed")

    data = await upload.read(settings.MAX_IMAGE_SIZE + 1)
    if not data:
        raise HTTPException(status_code=400, detail=f"{field_label}: empty file")
    if len(data) > settings.MAX_IMAGE_SIZE:
        raise HTTPException(status_code=400, detail=f"{field_label}: file 5 MB se chhoti honi chahiye")

    try:
        img = Image.open(io.BytesIO(data))
        img.verify()
    except Exception:
        raise HTTPException(status_code=400, detail=f"{field_label}: valid image nahi hai (corrupt ya unsupported)")
    if getattr(img, "format", None) not in ALLOWED_IMAGE_FORMATS:
        raise HTTPException(status_code=400, detail=f"{field_label}: sirf JPG/PNG/WEBP images allowed")

    return data, ext

class RechargeRequest(BaseModel):
    amount: float
    payment_method: str = "upi"
    transaction_ref: Optional[str] = None  # UPI ka 12-digit UTR/ref — admin verify karega

class AdminCreditRequest(BaseModel):
    user_id: str
    amount: float
    reason: str = "Admin Credit"

class RejectRechargeRequest(BaseModel):
    reason: Optional[str] = "Payment not verified"

# Coin packages
COIN_PACKAGES = [
    {"id": "pack_50", "coins": 50, "price": 49, "bonus": 0, "label": "Starter Pack"},
    {"id": "pack_100", "coins": 100, "price": 89, "bonus": 10, "label": "Basic Pack"},
    {"id": "pack_250", "coins": 250, "price": 199, "bonus": 30, "label": "Popular Pack"},
    {"id": "pack_500", "coins": 500, "price": 379, "bonus": 75, "label": "Value Pack"},
    {"id": "pack_1000", "coins": 1000, "price": 699, "bonus": 200, "label": "Mega Pack"},
    {"id": "pack_2000", "coins": 2000, "price": 1299, "bonus": 500, "label": "Super Pack"},
]

def _package_for_amount(amount: float) -> dict:
    """Amount se matching package find karo (bonus ke saath).
    Custom amount pe 1 INR = 1 coin, no bonus."""
    for pack in COIN_PACKAGES:
        if pack["price"] == amount:
            return {"coins": pack["coins"] + pack["bonus"], "bonus": pack["bonus"], "pack": pack}
    return {"coins": amount, "bonus": 0, "pack": None}

@router.get("/balance")
async def get_wallet_balance(current_user=Depends(get_current_user), db=Depends(get_db)):
    """Get user wallet balance"""
    user = await db.users.find_one({"_id": current_user["_id"]})
    return {
        "success": True,
        "balance": user.get("wallet_balance", 0),
        "currency": "coins",
        "user_id": str(user["_id"])
    }

@router.get("/packages")
async def get_coin_packages():
    """Get available coin/recharge packages"""
    return {"success": True, "packages": COIN_PACKAGES}


# ========== PAYMENT QR (admin-uploaded, users scan & pay) ==========

@router.get("/qr")
async def get_payment_qr(current_user=Depends(get_current_user), db=Depends(get_db)):
    """User: payment QR image + UPI id (fallback) — app me dikhane ke liye."""
    doc = await db.payment_qr.find_one({"is_active": True})
    if not doc:
        raise HTTPException(status_code=404, detail="Abhi payment QR set nahi hai. Support se contact karo.")
    upi = doc.get("upi_id")
    if not upi:
        # Fallback: single UPID module se
        upi_doc = await db.upid_config.find_one({})
        upi = upi_doc.get("upid") if upi_doc else None
    return {
        "success": True,
        "qr_url": doc.get("image_path"),
        "upi_id": upi,
        "payee_name": doc.get("payee_name"),
    }


@router.get("/admin/qr")
async def admin_get_payment_qr(db=Depends(get_db), admin=Depends(get_current_admin)):
    """Admin: current payment QR."""
    doc = await db.payment_qr.find_one({})
    if not doc:
        return {"success": True, "qr": None, "message": "Abhi koi payment QR upload nahi hua"}
    d = serialize_doc(doc)
    d["qr_url"] = d.get("image_path")
    return {"success": True, "qr": d}


@router.post("/admin/qr")
async def admin_upload_payment_qr(
    qr_image: UploadFile = File(...),
    upi_id: Optional[str] = Form(None),
    payee_name: Optional[str] = Form(None),
    db=Depends(get_db),
    admin=Depends(get_current_admin),
):
    """Admin: payment QR upload/replace. Purana QR replace ho jaata hai (single active doc)."""
    data, ext = await _read_valid_image(qr_image, "QR image")

    upi = (upi_id or "").strip() or None
    if upi:
        upi = validate_upid(upi)  # format check (name@bank / number@upi)
    payee = (payee_name or "").strip() or None

    filename = f"{uuid.uuid4()}.{ext}"  # unguessable name — original filename kabhi use nahi
    async with aiofiles.open(f"{QR_UPLOAD_DIR}/{filename}", "wb") as f:
        await f.write(data)
    image_path = f"/static/uploads/qr/{filename}"

    now = datetime.utcnow()
    await db.payment_qr.update_one(
        {},
        {"$set": {
            "image_path": image_path,
            "upi_id": upi,
            "payee_name": payee,
            "is_active": True,
            "updated_at": now,
        }},
        upsert=True,
    )
    return {
        "success": True,
        "message": "Payment QR updated",
        "qr": {
            "qr_url": image_path,
            "upi_id": upi,
            "payee_name": payee,
            "is_active": True,
            "updated_at": now.isoformat(),
        },
    }


# ========== DEPOSIT REQUEST (QR se pay → screenshot + UTR → admin approve) ==========

@router.post("/deposit")
async def create_deposit(
    amount: float = Form(...),
    utr: str = Form(...),
    pack_id: Optional[str] = Form(None),
    screenshot: UploadFile = File(...),
    current_user=Depends(get_current_user),
    db=Depends(get_db),
):
    """
    QR-se pay karne ke baad deposit request banao (payment_method="upi_qr").

    Flow: UTR normalize/validate → duplicate check → screenshot OCR se UTR
    verify (typed UTR screenshot me hona chahiye) → pending request create.
    Coins sirf admin approval ke baad credit hote hain.
    """
    if current_user.get("is_guest"):
        raise HTTPException(status_code=403, detail="Guests cannot recharge. Please register first.")

    if amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be positive")

    # Coins server decide karta hai — pack se coins + bonus, custom = 1₹ = 1 coin
    bonus = 0
    if pack_id:
        pack = next((p for p in COIN_PACKAGES if p["id"] == pack_id), None)
        if not pack:
            raise HTTPException(status_code=400, detail="Invalid pack_id")
        if abs(pack["price"] - amount) > 0.001:
            raise HTTPException(status_code=400, detail="Amount selected pack se match nahi karta")
        coins_to_credit = pack["coins"] + pack["bonus"]
        bonus = pack["bonus"]
    else:
        coins_to_credit = amount

    # UTR normalize (trim, spaces/dashes hatao, uppercase) + validate
    normalized_utr = normalize_utr(utr)
    if not re.match(r"^[A-Z0-9]{12,22}$", normalized_utr):
        raise HTTPException(
            status_code=400,
            detail="UTR / Transaction ID galat hai. 12-22 characters ka UPI reference number daalo.",
        )

    # Duplicate UTR — pending/approved request me pehle se hai to reject
    dup = await db.recharge_requests.find_one({
        "transaction_ref": normalized_utr,
        "status": {"$in": ["pending", "approved"]},
    })
    if dup:
        raise HTTPException(status_code=409, detail="Ye UTR pehle use ho chuka hai. Har payment ka alag UTR use karo.")

    # Abuse limit — zyada pending requests nahi
    pending_count = await db.recharge_requests.count_documents({
        "user_id": str(current_user["_id"]),
        "status": "pending",
    })
    if pending_count >= MAX_PENDING_DEPOSITS:
        raise HTTPException(
            status_code=400,
            detail=f"Aapki {MAX_PENDING_DEPOSITS} pending requests already hain. Pehle unka approval hone do.",
        )

    img_bytes, ext = await _read_valid_image(screenshot, "Screenshot")

    # OCR verification — blocking hai, thread me chalao
    try:
        candidates, ocr_amounts = await asyncio.to_thread(analyze_payment_screenshot, img_bytes)
    except OCRUnavailableError as e:
        print(f"❌ OCR unavailable: {e}")
        raise HTTPException(
            status_code=503,
            detail="Screenshot verify karne ke liye OCR engine (tesseract-ocr) chahiye — server admin se contact karo.",
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    ocr_matched = match_utr(normalized_utr, candidates)
    if not candidates:
        if settings.OCR_STRICT:
            raise HTTPException(
                status_code=400,
                detail="Screenshot se UTR padh nahi paye. Clear full-screen screenshot upload karo.",
            )
    elif not ocr_matched:
        if settings.OCR_STRICT:
            raise HTTPException(
                status_code=400,
                detail="Screenshot me UTR aur aapka dala hua UTR match nahi karte. Sahi UTR dalo ya saaf screenshot upload karo.",
            )
    # OCR_STRICT=false → request ban sakti hai, but ocr_matched=false flag
    # admin panel me manual review ke liye dikhega.

    # Optional amount check — mismatch pe reject nahi, sirf admin ko warning flag
    ocr_amount_match = None
    if ocr_amounts:
        ocr_amount_match = any(abs(a - amount) < 0.01 for a in ocr_amounts)

    filename = f"{uuid.uuid4()}.{ext}"
    async with aiofiles.open(f"{DEPOSIT_UPLOAD_DIR}/{filename}", "wb") as f:
        await f.write(img_bytes)
    screenshot_path = f"/static/uploads/deposits/{filename}"

    req_doc = {
        "user_id": str(current_user["_id"]),
        "user_name": current_user.get("name"),
        "user_mobile": current_user.get("mobile"),
        "amount_inr": amount,
        "coins_to_credit": coins_to_credit,
        "bonus_coins": bonus,
        "package_id": pack_id,
        "payment_method": "upi_qr",
        "transaction_ref": normalized_utr,
        "screenshot_path": screenshot_path,
        "ocr_matched": ocr_matched,
        "ocr_candidates": candidates,
        "ocr_amount_match": ocr_amount_match,
        "status": "pending",  # pending -> approved / rejected
        "created_at": datetime.utcnow(),
    }
    try:
        result = await db.recharge_requests.insert_one(req_doc)
    except Exception as e:
        # Unique-index race — do request ne same UTR concurrently submit kiya
        if "duplicate key" in str(e).lower():
            raise HTTPException(status_code=409, detail="Ye UTR pehle use ho chuka hai. Har payment ka alag UTR use karo.")
        raise

    return {
        "success": True,
        "message": "Deposit request admin ko bhej di gayi. Approval ke baad coins add honge.",
        "request_id": str(result.inserted_id),
        "status": "pending",
        "coins_to_receive": coins_to_credit,
        "bonus_coins": bonus,
    }

@router.post("/recharge")
async def recharge_wallet(
    request: RechargeRequest,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """
    Create a recharge REQUEST. Coins tabhi credit honge jab admin
    UPI payment verify karke approve karega.
    FIX: pehle koi bhi amount bhejte hi coins instantly credit ho jaate the —
    bina kisi payment verification ke.
    """
    if current_user.get("is_guest"):
        raise HTTPException(status_code=403, detail="Guests cannot recharge. Please register first.")

    if request.amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be positive")

    match = _package_for_amount(request.amount)
    coins_to_credit = match["coins"]
    bonus = match["bonus"]

    # Get current UPID so user ko pata ho kahan payment bhejni hai
    upid_doc = await db.upid_config.find_one({})

    req_doc = {
        "user_id": str(current_user["_id"]),
        "user_name": current_user.get("name"),
        "user_mobile": current_user.get("mobile"),
        "amount_inr": request.amount,
        "coins_to_credit": coins_to_credit,
        "bonus_coins": bonus,
        "package_id": match["pack"]["id"] if match["pack"] else None,
        "payment_method": request.payment_method,
        "transaction_ref": request.transaction_ref,
        "status": "pending",  # pending -> approved / rejected
        "created_at": datetime.utcnow()
    }
    result = await db.recharge_requests.insert_one(req_doc)

    return {
        "success": True,
        "message": "Recharge request created. Coins will be credited after admin verifies your payment.",
        "request_id": str(result.inserted_id),
        "amount_inr": request.amount,
        "coins_to_receive": coins_to_credit,
        "bonus_coins": bonus,
        "status": "pending",
        "pay_to_upid": upid_doc["upid"] if upid_doc else None
    }

@router.get("/my-recharges")
async def my_recharge_requests(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=50),
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """User: Apni recharge requests ka status dekho"""
    skip = (page - 1) * limit
    query = {"user_id": str(current_user["_id"])}
    reqs = await db.recharge_requests.find(query).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    total = await db.recharge_requests.count_documents(query)
    return {
        "success": True,
        "recharges": [serialize_doc(r) for r in reqs],
        "total": total,
        "page": page
    }

@router.get("/transactions")
async def get_transactions(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=50),
    txn_type: Optional[str] = Query(None, enum=["credit", "debit"]),
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """Get transaction history"""
    query = {"user_id": str(current_user["_id"])}
    if txn_type:
        query["type"] = txn_type

    skip = (page - 1) * limit
    txns = await db.transactions.find(query).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    total = await db.transactions.count_documents(query)

    return {
        "success": True,
        "transactions": [serialize_doc(t) for t in txns],
        "total": total,
        "page": page
    }

async def deduct_wallet(user_id: ObjectId, amount: float, description: str, db) -> dict:
    """
    Internal function to deduct wallet balance.
    FIX: pehle read-modify-write tha (race condition — concurrent calls pe
    balance galat ho sakta tha). Ab atomic conditional $inc hai.
    """
    # Atomic: balance sirf tabhi kam hoga jab sufficient hai
    user = await db.users.find_one_and_update(
        {"_id": user_id, "wallet_balance": {"$gte": amount}},
        {"$inc": {"wallet_balance": -amount}},
        return_document=ReturnDocument.AFTER
    )

    if not user:
        existing = await db.users.find_one({"_id": user_id})
        if not existing:
            return {"success": False, "reason": "user_not_found"}
        return {"success": False, "reason": "insufficient_balance", "balance": existing.get("wallet_balance", 0)}

    new_balance = user.get("wallet_balance", 0)
    await db.transactions.insert_one({
        "user_id": str(user_id),
        "type": "debit",
        "amount": amount,
        "description": description,
        "status": "success",
        "balance_before": new_balance + amount,
        "balance_after": new_balance,
        "created_at": datetime.utcnow()
    })

    return {"success": True, "new_balance": new_balance, "deducted": amount}

# ========== ADMIN WALLET APIs ==========

@router.post("/admin/credit")
async def admin_credit_user(
    request: AdminCreditRequest,
    db=Depends(get_db),
    admin=Depends(get_current_admin)
):
    """Admin: Credit coins to user"""
    if request.amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be positive")
    try:
        user = await db.users.find_one({"_id": ObjectId(request.user_id)})
    except (InvalidId, TypeError):
        raise HTTPException(status_code=400, detail="Invalid user ID")
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Atomic credit
    updated = await db.users.find_one_and_update(
        {"_id": user["_id"]},
        {"$inc": {"wallet_balance": request.amount}},
        return_document=ReturnDocument.AFTER
    )
    new_balance = updated.get("wallet_balance", 0)

    await db.transactions.insert_one({
        "user_id": request.user_id,
        "type": "credit",
        "amount": request.amount,
        "description": f"Admin Credit: {request.reason}",
        "status": "success",
        "balance_before": new_balance - request.amount,
        "balance_after": new_balance,
        "created_at": datetime.utcnow()
    })
    return {"success": True, "message": f"{request.amount} coins credited", "new_balance": new_balance}

@router.get("/admin/all-transactions")
async def admin_all_transactions(
    page: int = 1,
    limit: int = 20,
    db=Depends(get_db),
    admin=Depends(get_current_admin)
):
    """Admin: View all transactions"""
    skip = (page - 1) * limit
    txns = await db.transactions.find().sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    total = await db.transactions.count_documents({})

    # Calculate stats
    pipeline = [
        {"$group": {"_id": "$type", "total": {"$sum": "$amount"}, "count": {"$sum": 1}}}
    ]
    stats = await db.transactions.aggregate(pipeline).to_list(10)
    stats_dict = {s["_id"]: {"total": s["total"], "count": s["count"]} for s in stats}

    return {
        "success": True,
        "transactions": [serialize_doc(t) for t in txns],
        "total": total,
        "stats": stats_dict
    }

# ========== ADMIN: RECHARGE APPROVAL FLOW ==========

@router.get("/admin/recharges")
async def admin_list_recharges(
    status: Optional[str] = Query(None, enum=["pending", "approved", "rejected"]),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db=Depends(get_db),
    admin=Depends(get_current_admin)
):
    """Admin: Recharge requests list (payment verify karne ke liye)"""
    query = {}
    if status:
        query["status"] = status
    skip = (page - 1) * limit
    reqs = await db.recharge_requests.find(query).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    total = await db.recharge_requests.count_documents(query)
    pending = await db.recharge_requests.count_documents({"status": "pending"})
    # serialize_doc sab fields (transaction_ref, ocr_matched, ocr_amount_match,
    # payment_method, screenshot_path) deta hai — screenshot_url alias add karo
    items = []
    for r in reqs:
        d = serialize_doc(r)
        d["screenshot_url"] = d.get("screenshot_path")
        items.append(d)
    return {
        "success": True,
        "recharges": items,
        "total": total,
        "pending_count": pending,
        "page": page
    }

@router.post("/admin/recharges/{request_id}/approve")
async def admin_approve_recharge(
    request_id: str,
    db=Depends(get_db),
    admin=Depends(get_current_admin)
):
    """
    Admin: Payment verify karke recharge approve karo — coins user ko credit honge.
    Atomic: dobara approve ho hi nahi sakta (status race-safe).
    """
    try:
        oid = ObjectId(request_id)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=400, detail="Invalid request ID")

    # UTR duplicate re-check — ek hi UTR se do request approve nahi honi chahiye
    peek = await db.recharge_requests.find_one({"_id": oid})
    if not peek:
        raise HTTPException(status_code=404, detail="Recharge request not found")
    ref = (peek.get("transaction_ref") or "").strip()
    if ref:
        ref_norm = re.sub(r"[\s\-]", "", ref).upper()
        clash = await db.recharge_requests.find_one({
            "status": "approved",
            "_id": {"$ne": oid},
            "$or": [{"transaction_ref": ref}, {"transaction_ref": ref_norm}],
        })
        if clash:
            raise HTTPException(
                status_code=409,
                detail=f"UTR {ref} already approved dusre request pe — ye approve nahi hoga",
            )

    # Pehle "pending" se "approved" karo — agar dobara call aaya toh matched 0
    req = await db.recharge_requests.find_one_and_update(
        {"_id": oid, "status": "pending"},
        {"$set": {"status": "approved", "approved_at": datetime.utcnow()}},
        return_document=ReturnDocument.BEFORE
    )
    if not req:
        existing = await db.recharge_requests.find_one({"_id": oid})
        if not existing:
            raise HTTPException(status_code=404, detail="Recharge request not found")
        raise HTTPException(status_code=400, detail=f"Request already {existing['status']}")

    try:
        user_oid = ObjectId(req["user_id"])
    except (InvalidId, TypeError):
        raise HTTPException(status_code=400, detail="Invalid user ID on request")

    updated = await db.users.find_one_and_update(
        {"_id": user_oid},
        {"$inc": {"wallet_balance": req["coins_to_credit"]}},
        return_document=ReturnDocument.AFTER
    )
    if not updated:
        # User deleted ho gaya — request wapas pending karo
        await db.recharge_requests.update_one(
            {"_id": oid},
            {"$set": {"status": "pending"}, "$unset": {"approved_at": ""}}
        )
        raise HTTPException(status_code=404, detail="User not found")

    new_balance = updated.get("wallet_balance", 0)
    await db.transactions.insert_one({
        "user_id": req["user_id"],
        "type": "credit",
        "amount": req["coins_to_credit"],
        "base_amount": req["amount_inr"],
        "bonus_coins": req.get("bonus_coins", 0),
        "payment_method": req.get("payment_method", "upi"),
        "transaction_ref": req.get("transaction_ref") or f"RCH{request_id[-8:]}",
        "description": f"Wallet Recharge - ₹{req['amount_inr']} (approved)",
        "status": "success",
        "balance_before": new_balance - req["coins_to_credit"],
        "balance_after": new_balance,
        "recharge_request_id": request_id,
        "created_at": datetime.utcnow()
    })

    return {
        "success": True,
        "message": f"{req['coins_to_credit']} coins credited to {req.get('user_name', 'user')}",
        "new_balance": new_balance
    }

@router.post("/admin/recharges/{request_id}/reject")
async def admin_reject_recharge(
    request_id: str,
    body: Optional[RejectRechargeRequest] = None,
    db=Depends(get_db),
    admin=Depends(get_current_admin)
):
    """Admin: Recharge request reject karo (payment nahi mili / ref mismatch)"""
    try:
        oid = ObjectId(request_id)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=400, detail="Invalid request ID")

    req = await db.recharge_requests.find_one_and_update(
        {"_id": oid, "status": "pending"},
        {"$set": {
            "status": "rejected",
            "reject_reason": (body.reason if body else None) or "Payment not verified",
            "rejected_at": datetime.utcnow()
        }},
        return_document=ReturnDocument.BEFORE
    )
    if not req:
        existing = await db.recharge_requests.find_one({"_id": oid})
        if not existing:
            raise HTTPException(status_code=404, detail="Recharge request not found")
        raise HTTPException(status_code=400, detail=f"Request already {existing['status']}")

    return {"success": True, "message": "Recharge request rejected"}
