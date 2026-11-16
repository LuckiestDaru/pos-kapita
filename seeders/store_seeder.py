from database import db

master_stores = db["master_stores"]

def seed_stores():
    stores_data = [
        {
            "_id": "STR-JKT-001",
            "store_name": "Cabang Sudirman",
            "address": "Jl. Jend. Sudirman No. 1, Jakarta",
            "city": "Jakarta",
            "phone_number": "021-5551234",
            "receipt_config": {
                "header": "TOKO RITEL KITA - CABANG SUDIRMAN",
                "footer": "Barang promo tidak dapat ditukar."
            },
            "is_active": True
        },
        {
            "_id": "STR-BYL-001",
            "store_name": "Cabang Boyolali",
            "address": "Jl. Pandanaran No. 45, Boyolali",
            "city": "Boyolali",
            "phone_number": "0276-321456",
            "receipt_config": {
                "header": "TOKO RITEL KITA - CABANG BOYOLALI",
                "footer": "Terima kasih atas kunjungan Anda."
            },
            "is_active": True
        },
        {
            "_id": "STR-SBY-001",
            "store_name": "Cabang Surabaya Gubeng",
            "address": "Jl. Gubeng Pojok No. 12, Surabaya",
            "city": "Surabaya",
            "phone_number": "031-5031234",
            "receipt_config": {
                "header": "TOKO RITEL KITA - CABANG SURABAYA",
                "footer": "Matur nuwun sampun blonjo."
            },
            "is_active": True
        }
    ]

    for store in stores_data:
        master_stores.update_one(
            {"_id": store["_id"]},
            {"$set": store},
            upsert=True
        )

    print("Store seeder berhasil dijalankan.")
