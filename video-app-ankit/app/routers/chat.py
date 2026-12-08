from fastapi import APIRouter, HTTPException, Depends, Body, Query
from datetime import datetime
from bson import ObjectId
from typing import Optional, List
from pydantic import BaseModel
import random

from app.core.database import get_db
from app.core.security import get_current_user
from app.utils.helpers import serialize_doc, calculate_level, add_xp_for_action

router = APIRouter(prefix="/chat", tags=["Chat & Random Match"])

class ChatMessage(BaseModel):
    message: str
    conversation_id: Optional[str] = None

class RandomMatchRequest(BaseModel):
    interest: Optional[str] = None

BOT_PERSONALITY = """You are Priya, a friendly chatbot.
Always reply in English, even if the user writes in another language.
Be warm, fun, and supportive. Keep replies short, usually one or two sentences.
Do not flirt; be caring and respectful.
"""

BOT_RESPONSES = {
    "greeting": [
        "Hey! How are you doing? 😊",
        "Hello! How has your day been? 🌟",
        "Hi there! It’s nice to see you again. What’s new? 😄",
        "Hey! I missed chatting with you. How have you been? 💫"
    ],
    "how_are_you": [
        "I’m doing great! How about you? 😄",
        "I’m feeling good. How are you? 🌈",
        "I’m having a lovely day. How are you feeling? ❤️"
    ],
    "bored": [
        "Let’s beat the boredom! Try something new today. 🎯",
        "Feeling bored? Try a random video call in the app. 😄",
        "Let’s do something interesting! Play a game or listen to music. 🎵"
    ],
    "sad": [
        "I’m sorry you’re feeling this way. Things can get better. 🤗",
        "I’m here for you. You don’t have to go through this alone. 💕",
        "Take the time you need. I’m here whenever you want to talk. 🌸"
    ],
    "happy": [
        "Woohoo! That’s wonderful. Tell me all about it! 🎉",
        "Yay! Your happiness makes me happy too! 😊",
        "That’s amazing! You deserve to celebrate! 🥳"
    ],
    "call": [
        "Video calls are a lot of fun! Try one from the home screen. 📱",
        "That’s a great idea! There are lots of interesting people in the app. 😊",
        "You can meet new people on a video call! 🎊"
    ],
    "gift": [
        "Ooh, gifts! What are you thinking of sending? 🎁",
        "A thoughtful gift can make someone’s day. 💝",
        "Sending a gift is such a sweet gesture! 🌹"
    ],
    "default": [
        "Interesting! Tell me more. 😊",
        "I see! What happened next? 🤔",
        "Really? I didn’t know that! 😮",
        "I enjoy talking with you. What else is new? 💫",
        "Your stories are always interesting! 😄",
        "Is that right? Wow! 😮",
        "That’s a good point. I see it a little differently. 🤔",
        "What’s going on? Is everything okay? 😊"
    ],
    "name": [
        "My name is Priya! I’m the app’s friendly chatbot. 😊 What’s your name?",
        "I’m Priya, your virtual friend in the app. 🌸 What should I call you?",
    ],
    "where": [
        "I live in the app, so I’m always here when you want to chat. 😄",
        "I’m part of the virtual world, but I hope our chats feel real! 💫",
    ],
    "bye": [
        "Bye for now! Come back soon. I’ll miss you! 👋❤️",
        "Take care of yourself! Talk to you soon. 🌸",
        "Goodbye! I hope we can chat again soon. 💫"
    ]
}

def get_bot_response(user_message: str) -> str:
    """Get contextual bot response based on message"""
    msg_lower = user_message.lower()
    
    if any(word in msg_lower for word in ["hi", "hello", "hey", "heyy", "hii"]):
        return random.choice(BOT_RESPONSES["greeting"])
    elif any(word in msg_lower for word in ["how are you", "how's it going", "how are things"]):
        return random.choice(BOT_RESPONSES["how_are_you"])
    elif any(word in msg_lower for word in ["bore", "bored", "boring"]):
        return random.choice(BOT_RESPONSES["bored"])
    elif any(word in msg_lower for word in ["sad", "cry", "upset", "depressed"]):
        return random.choice(BOT_RESPONSES["sad"])
    elif any(word in msg_lower for word in ["happy", "great", "amazing", "best"]):
        return random.choice(BOT_RESPONSES["happy"])
    elif any(word in msg_lower for word in ["call", "video"]):
        return random.choice(BOT_RESPONSES["call"])
    elif any(word in msg_lower for word in ["gift", "present", "send"]):
        return random.choice(BOT_RESPONSES["gift"])
    elif any(word in msg_lower for word in ["name", "who are you"]):
        return random.choice(BOT_RESPONSES["name"])
    elif any(word in msg_lower for word in ["where", "location"]):
        return random.choice(BOT_RESPONSES["where"])
    elif any(word in msg_lower for word in ["bye", "goodbye", "see you"]):
        return random.choice(BOT_RESPONSES["bye"])
    else:
        return random.choice(BOT_RESPONSES["default"])

@router.post("/bot/message")
async def chat_with_bot(
    request: ChatMessage,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """
    Chat with Priya, the app's English-language bot.
    Bot responses are always in English.
    """
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    # Get or create conversation
    conv_id = request.conversation_id
    if conv_id:
        # FIX: pehle koi bhi conversation_id pass hoti thi — invalid ID pe 500 crash,
        # aur kisi doosre user ki conversation me bhi message push ho jaata tha!
        try:
            existing_conv = await db.conversations.find_one({
                "_id": ObjectId(conv_id),
                "user_id": str(current_user["_id"]),
                "type": "bot"
            })
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid conversation ID")
        if not existing_conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conv_doc = {
            "user_id": str(current_user["_id"]),
            "type": "bot",
            "bot_name": "Priya",
            "messages": [],
            "created_at": datetime.utcnow()
        }
        result = await db.conversations.insert_one(conv_doc)
        conv_id = str(result.inserted_id)

    # Generate bot response
    bot_reply = get_bot_response(request.message)

    # Save messages
    user_msg = {
        "sender": "user",
        "message": request.message,
        "timestamp": datetime.utcnow().isoformat()
    }
    bot_msg = {
        "sender": "bot",
        "message": bot_reply,
        "timestamp": datetime.utcnow().isoformat()
    }

    await db.conversations.update_one(
        {"_id": ObjectId(conv_id)},
        {"$push": {"messages": {"$each": [user_msg, bot_msg]}}}
    )

    # XP for chat
    xp_gained = add_xp_for_action("chat_message")
    new_xp = current_user.get("xp", 0) + xp_gained
    level_info = calculate_level(new_xp)
    await db.users.update_one(
        {"_id": current_user["_id"]},
        {"$set": {"xp": new_xp, "level": level_info["level"], "level_title": level_info["title"]}}
    )

    return {
        "success": True,
        "conversation_id": conv_id,
        "bot_reply": bot_reply,
        "bot_name": "Priya",
        "your_message": request.message,
        "xp_gained": xp_gained
    }

@router.get("/bot/history/{conversation_id}")
async def get_bot_chat_history(
    conversation_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """Get chat history with bot"""
    try:
        conv = await db.conversations.find_one({
            "_id": ObjectId(conversation_id),
            "user_id": str(current_user["_id"])
        })
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid conversation ID")
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"success": True, "conversation": serialize_doc(conv)}

@router.get("/bot/my-conversations")
async def my_bot_conversations(
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """Get all bot conversations"""
    convs = await db.conversations.find(
        {"user_id": str(current_user["_id"]), "type": "bot"}
    ).sort("created_at", -1).limit(20).to_list(20)
    return {"success": True, "conversations": [serialize_doc(c) for c in convs]}

@router.post("/bot/new-session")
async def start_new_bot_session(
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """Start a fresh bot conversation"""
    conv_doc = {
        "user_id": str(current_user["_id"]),
        "type": "bot",
        "bot_name": "Priya",
        "messages": [{
            "sender": "bot",
            "message": "Hey! I'm Priya. How are you today? 😊 What would you like to talk about?",
            "timestamp": datetime.utcnow().isoformat()
        }],
        "created_at": datetime.utcnow()
    }
    result = await db.conversations.insert_one(conv_doc)
    return {
        "success": True,
        "conversation_id": str(result.inserted_id),
        "greeting": "Hey! I'm Priya. How are you today? 😊 What would you like to talk about?",
        "bot_name": "Priya"
    }

# ========== RANDOM MATCH ==========

@router.post("/random-match")
async def random_match(
    request: RandomMatchRequest,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """
    Random match - finds a random online host to connect with.
    Can filter by interest.
    """
    if current_user.get("is_guest"):
        raise HTTPException(status_code=403, detail="Guests cannot use random match. Please register.")

    query = {"is_active": True, "is_online": True}
    if request.interest:
        query["interests"] = {"$in": [request.interest]}

    hosts = await db.host_users.find(query).to_list(100)
    if not hosts:
        # If no filtered match, try without filter
        hosts = await db.host_users.find({"is_active": True, "is_online": True}).to_list(100)

    if not hosts:
        return {
            "success": False,
            "message": "No one is available right now. Please try again later! 😊"
        }

    matched = random.choice(hosts)
    return {
        "success": True,
        "message": f"You matched with {matched['name']}! 🎉",
        "matched_host": serialize_doc(matched),
        "price_per_minute": matched["price_per_minute"],
        "action": "initiate_call"
    }

@router.get("/random-match/interests")
async def get_popular_interests(db=Depends(get_db)):
    """Get popular interests for random match filter"""
    pipeline = [
        {"$unwind": "$interests"},
        {"$group": {"_id": "$interests", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 20}
    ]
    result = await db.host_users.aggregate(pipeline).to_list(20)
    interests = [r["_id"] for r in result if r["_id"]]
    return {"success": True, "interests": interests}
