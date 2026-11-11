
from datetime import datetime, timezone

from werkzeug.security import generate_password_hash

from database import db


karyawan = db["master_karyawan"]
branches = db["branch"]


def seed_users():

    # Ambil ID cabang untuk manager dan kasir
    branch = branches.find_one({
        "kode_cabang": "CBG001"
    })

    if not branch:
        raise Exception(
            "Cabang CBG001 tidak ditemukan. Jalankan branch seeder terlebih dahulu."
        )

    branch_id = branch["_id"]

    user_data = [
        {
            "username": "admin",
            "password": "admin123",
            "nama": "Administrator Pusat",
            "role": "admin",
            "status": "active",
            "branch_id": None
        },
        {
            "username": "manager",
            "password": "manager123",
            "nama": "Manager Salatiga",
            "role": "manager",
            "status": "active",
            "branch_id": branch_id
        },
        {
            "username": "kasir",
            "password": "kasir123",
            "nama": "Kasir Salatiga",
            "role": "kasir",
            "status": "active",
            "branch_id": branch_id
        }
    ]

    now = datetime.now(timezone.utc)

    # Username harus unik
    karyawan.create_index(
        "username",
        unique=True
    )

    for user in user_data:

        password_hash = generate_password_hash(
            user["password"]
        )

        karyawan.update_one(
            {"username": user["username"]},
            {
                "$set": {
                    "password": password_hash,
                    "nama": user["nama"],
                    "role": user["role"],
                    "status": user["status"],
                    "branch_id": user["branch_id"],
                    "updated_at": now
                },
                "$setOnInsert": {
                    "created_at": now
                }
            },
            upsert=True
        )

    print("User seeder berhasil dijalankan.")
