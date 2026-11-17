from werkzeug.security import generate_password_hash
from database import db

master_users = db["master_users"]

def seed_users():
    users_data = [
        {
            "_id": "USR-9001",
            "username": "sysadmin",
            "password_hash": generate_password_hash("admin123"),
            "full_name": "System Administrator",
            "role": "SYS_ADMIN",
            "store_id": None,
            "is_active": True
        },
        {
            "_id": "USR-8000",
            "username": "adminproduk",
            "password_hash": generate_password_hash("adminproduk123"),
            "full_name": "Admin Produk",
            "role": "ADMIN_PRODUK",
            "store_id": None,
            "is_active": True
        },
        {
            "_id": "USR-5001",
            "username": "manager",
            "password_hash": generate_password_hash("manager123"),
            "full_name": "Andi Manager",
            "role": "MANAGER",
            "store_id": "STR-JKT-001",
            "is_active": True
        },
        {
            "_id": "USR-1002",
            "username": "kasir",
            "password_hash": generate_password_hash("kasir123"),
            "full_name": "Budi Santoso",
            "role": "KASIR",
            "store_id": "STR-JKT-001",
            "is_active": True
        }
    ]

    for user in users_data:
        master_users.update_one(
            {"_id": user["_id"]},
            {"$set": user},
            upsert=True
        )

    print("User seeder berhasil dijalankan.")
