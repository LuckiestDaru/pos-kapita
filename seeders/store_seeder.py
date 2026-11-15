from database import db

master_stores = db["master_stores"]

def seed_stores():
    stores_data = [
        {
            "_id": "STR-JKT-001",
            "store_name": "Cabang Sudirman",
            "is_active": True,
            "receipt_config": {
                "header": "TOKO RITEL KITA - CABANG SUDIRMAN",
                "footer": "Barang promo tidak dapat ditukar."
            }
        },
        {
            "_id": "STR-BYL-001",
            "store_name": "Cabang Boyolali",
            "is_active": True,
            "receipt_config": {
                "header": "TOKO RITEL KITA - CABANG BOYOLALI",
                "footer": "Terima kasih atas kunjungan Anda."
            }
        }
    ]

    for store in stores_data:
        # Gunakan upsert agar data ditambahkan jika belum ada, atau diupdate jika sudah ada
        master_stores.update_one(
            {"_id": store["_id"]},
            {"$set": store},
            upsert=True
        )

    print("Store seeder berhasil dijalankan.")