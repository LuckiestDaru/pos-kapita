import random
from database import db

store_inventory = db["store_inventory"]

def seed_inventory():
    """
    Seeder untuk menyebarkan stok awal 5 produk secara acak ke 2 cabang toko:
    STR-JKT-001 (Jakarta) dan STR-SBY-001 (Surabaya).
    
    Skema store_inventory (Sangat ramping, TANPA field harga/cost):
    - _id: String
    - store_id: String
    - product_id: String
    - stock_qty: Integer
    - is_quarantined: Boolean
    """
    stores = ["STR-JKT-001", "STR-SBY-001"]
    products = [
        "PROD-KOP-001",
        "PROD-TEH-001",
        "PROD-ROT-001",
        "PROD-CRN-001",
        "PROD-DON-001"
    ]

    total_inserted = 0

    for store_id in stores:
        for product_id in products:
            inventory_id = f"INV-{store_id}-{product_id}"
            # Stok acak antara 25 sampai 100 unit per cabang
            random_stock = random.randint(25, 100)

            dokumen_inventaris = {
                "_id": inventory_id,
                "store_id": store_id,
                "product_id": product_id,
                "stock_qty": random_stock,
                "is_quarantined": False
            }

            store_inventory.update_one(
                {"_id": inventory_id},
                {"$set": dokumen_inventaris},
                upsert=True
            )
            total_inserted = total_inserted + 1

    print(f"Inventory seeder berhasil dijalankan ({total_inserted} catatan stok di 2 toko).")
