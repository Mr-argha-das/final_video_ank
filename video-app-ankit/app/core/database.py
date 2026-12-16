from motor.motor_asyncio import AsyncIOMotorClient
from app.core.config import settings

class Database:
    client: AsyncIOMotorClient = None
    db = None

db_instance = Database()

async def connect_db():
    # MongoDB Atlas ke liye tlsAllowInvalidCertificates nahi chahiye
    # motor automatically Atlas SRV handle karta hai
    db_instance.client = AsyncIOMotorClient(
        settings.MONGODB_URL,
        serverSelectionTimeoutMS=10000,  # 10 sec timeout
        connectTimeoutMS=10000,
        tls=True,
        tlsAllowInvalidCertificates=False,
    )
    db_instance.db = db_instance.client[settings.DATABASE_NAME]

    # FIX: ping fail hone pe poora server crash mat karo — motor lazily reconnect
    # karta hai, DB wapas aate hi requests kaam karne lagengi.
    try:
        await db_instance.client.admin.command("ping")
        print(f"✅ MongoDB Connected — DB: {settings.DATABASE_NAME}")
    except Exception as e:
        print(f"⚠️  MongoDB unreachable at startup (will keep retrying on requests): {type(e).__name__}")
        return

    # Indexes banao
    try:
        await db_instance.db.users.create_index("username", unique=True)
        # FIX: mobile unique hona chahiye par guests ka mobile NULL hota hai.
        # Partial index sirf real mobile strings pe unique enforce karta hai,
        # NULL/missing values (guests) ko ignore karta hai.
        await db_instance.db.users.create_index(
            "mobile",
            unique=True,
            partialFilterExpression={"mobile": {"$type": "string"}},
            name="mobile_unique"
        )
        await db_instance.db.host_users.create_index("name")
        await db_instance.db.transactions.create_index("user_id")
        await db_instance.db.call_logs.create_index([("caller_id", 1), ("created_at", -1)])
        await db_instance.db.gifts.create_index("category")
        await db_instance.db.recharge_requests.create_index([("status", 1), ("created_at", -1)])
        # UTRs stay reserved after rejection too. Migrate the former partial
        # index to a lifetime unique index when historical data permits it.
        requests = db_instance.db.recharge_requests
        indexes = await requests.index_information()
        if "txn_ref_unique" not in indexes:
            duplicate_refs = await requests.aggregate([
                {"$match": {"transaction_ref": {"$type": "string", "$ne": ""}}},
                {"$group": {"_id": "$transaction_ref", "count": {"$sum": 1}}},
                {"$match": {"count": {"$gt": 1}}},
                {"$limit": 1},
            ]).to_list(length=1)
            if duplicate_refs:
                if "txn_ref_unique_active" not in indexes:
                    await requests.create_index(
                        "transaction_ref",
                        unique=True,
                        partialFilterExpression={
                            "$and": [
                                {"transaction_ref": {"$type": "string"}},
                                {"$or": [{"status": "pending"}, {"status": "approved"}]},
                            ]
                        },
                        name="txn_ref_unique_active",
                    )
                print("⚠️  Existing duplicate UTRs prevent a lifetime unique index. New requests check every status; active requests remain index-protected.")
            else:
                if "txn_ref_unique_active" in indexes:
                    await requests.drop_index("txn_ref_unique_active")
                await requests.create_index(
                    "transaction_ref",
                    unique=True,
                    partialFilterExpression={"transaction_ref": {"$type": "string"}},
                    name="txn_ref_unique",
                )
        print("✅ Indexes created")
    except Exception as e:
        print(f"⚠️  Index warning (non-fatal): {e}")

async def close_db():
    if db_instance.client:
        db_instance.client.close()
        print("MongoDB Disconnected")

def get_db():
    return db_instance.db
