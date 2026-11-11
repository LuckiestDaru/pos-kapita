from pymongo import MongoClient
from config import MONGO_URI, DATABASE_NAME

client = MongoClient(
    MONGO_URI,
    serverSelectionTimeoutMS=5000
)

db = client[DATABASE_NAME]


def check_database_connection():
    try:
        client.admin.command("ping")
        print("MongoDB connected successfully")

    except Exception as error:
        print(f"MongoDB connection failed: {error}")
        raise
