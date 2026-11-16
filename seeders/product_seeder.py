from database import db

master_categories = db["master_categories"]
master_products = db["master_products"]

def seed_products():
    """
    Seeder untuk 2 kategori dan 5 master produk sesuai spesifikasi Blueprint.
    Field master_products:
    - _id: String
    - category_id: String
    - product_name: String
    - barcode: String
    - base_price: Float (harga jual)
    - average_cost: Float (HPP terpusat)
    - is_active: Boolean
    """
    categories_data = [
        {
            "_id": "CAT-MNM",
            "category_name": "Minuman",
            "is_active": True
        },
        {
            "_id": "CAT-MKN",
            "category_name": "Makanan",
            "is_active": True
        }
    ]

    for cat in categories_data:
        master_categories.update_one(
            {"_id": cat["_id"]},
            {"$set": cat},
            upsert=True
        )

    products_data = [
        {
            "_id": "PROD-KOP-001",
            "category_id": "CAT-MNM",
            "product_name": "Kopi Susu Gula Aren",
            "barcode": "8991234567890",
            "base_price": 18000.0,
            "average_cost": 8000.0,
            "is_active": True
        },
        {
            "_id": "PROD-TEH-001",
            "category_id": "CAT-MNM",
            "product_name": "Teh Tarik Melati",
            "barcode": "8991234567891",
            "base_price": 12000.0,
            "average_cost": 5000.0,
            "is_active": True
        },
        {
            "_id": "PROD-ROT-001",
            "category_id": "CAT-MKN",
            "product_name": "Roti Coklat Keju",
            "barcode": "8991234567892",
            "base_price": 15000.0,
            "average_cost": 7000.0,
            "is_active": True
        },
        {
            "_id": "PROD-CRN-001",
            "category_id": "CAT-MKN",
            "product_name": "Croissant Butter",
            "barcode": "8991234567893",
            "base_price": 22000.0,
            "average_cost": 10000.0,
            "is_active": True
        },
        {
            "_id": "PROD-DON-001",
            "category_id": "CAT-MKN",
            "product_name": "Donat Gula Klasik",
            "barcode": "8991234567894",
            "base_price": 10000.0,
            "average_cost": 4000.0,
            "is_active": True
        }
    ]

    for prod in products_data:
        master_products.update_one(
            {"_id": prod["_id"]},
            {"$set": prod},
            upsert=True
        )

    print("Product seeder berhasil dijalankan (2 Kategori & 5 Produk).")
