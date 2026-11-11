
from datetime import datetime, timezone

from database import db

branches = db["branch"]

def seed_branches():
    branch_data = [
        {
            "kode_cabang": "CBG001",
            "nama_cabang": "Cabang Salatiga",
            "alamat": "Jl. Diponegoro No. 1",
            "kota": "Salatiga",
            "provinsi": "Jawa Tengah",
            "telepon": "081234567890",
            "status": "active"
        },
        {
            "kode_cabang": "CBG002",
            "nama_cabang": "Cabang Boyolali",
            "alamat": "Jl. Pandanaran No. 1",
            "kota": "Boyolali",
            "provinsi": "Jawa Tengah",
            "telepon": "081234567891",
            "status": "active"
        },
        {
            "kode_cabang": "CBG003",
            "nama_cabang": "Cabang Solo",
            "alamat": "Jl. Slamet Riyadi No. 1",
            "kota": "Surakarta",
            "provinsi": "Jawa Tengah",
            "telepon": "081234567892",
            "status": "active"
        }
    ]

    now = datetime.now(timezone.utc)

    branches.create_index(
        "kode_cabang",
        unique=True
    )

    for branch in branch_data:
        branches.update_one(
            {"kode_cabang": branch["kode_cabang"]},
            {
                "$set": {
                    "nama_cabang": branch["nama_cabang"],
                    "alamat": branch["alamat"],
                    "kota": branch["kota"],
                    "provinsi": branch["provinsi"],
                    "telepon": branch["telepon"],
                    "status": branch["status"],
                    "updated_at": now
                },
                "$setOnInsert": {
                    "created_at": now
                }
            },
            upsert=True
        )

    print("Branch seeder berhasil dijalankan.")
