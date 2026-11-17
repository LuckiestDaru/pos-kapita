"""
Script Seeder Otomatis Database POS Enterprise
Sesuai spesifikasi MVP POS Ritel:
- 4 Akun Default: sysadmin (SYS_ADMIN), admin1 (ADMIN_PRODUK), manager1 (MANAGER), kasir1 (KASIR)
- 8 Produk Ritel (Kopi Susu, Teh Tarik, Croissant, Mie Instan, dll)
- Stok Cabang STR-JKT-001 stock_qty: 100 (TANPA is_quarantined / quarantined_qty)
- 1 Promo Tier 1 (Combo), 1 Promo Tier 2 (Diskon Kuantitas), 1 Voucher Tier 4 (HACKATHON2026)
"""

import sys
import os
from datetime import datetime, timedelta, timezone
from werkzeug.security import generate_password_hash

# Tambahkan root directory ke sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from database import db

# Koleksi MongoDB
master_stores = db["master_stores"]
master_users = db["master_users"]
master_categories = db["master_categories"]
master_products = db["master_products"]
store_inventory = db["store_inventory"]
promotions = db["promotions"]
vouchers = db["vouchers"]


def seed_all():
    print("==================================================")
    print("Memulai Seeding Database POS Ritel (seed.py)...")
    print("==================================================")

    # 1. Cabang Toko Resmi
    stores = [
        {
            "_id": "STR-JKT-001",
            "store_name": "Toko Retail Jakarta Pusat",
            "address": "Jl. MH Thamrin No. 1, Jakarta Pusat",
            "phone": "021-5550123",
            "receipt_config": {
                "header": "KAPITA POS - JAKARTA PUSAT",
                "footer": "Terima kasih atas kunjungan Anda!"
            },
            "is_active": True
        },
        {
            "_id": "STR-SBY-001",
            "store_name": "Toko Retail Surabaya Gubeng",
            "address": "Jl. Pemuda No. 45, Surabaya",
            "phone": "031-5550456",
            "receipt_config": {
                "header": "KAPITA POS - SURABAYA",
                "footer": "Matur nuwun sampun blonjo!"
            },
            "is_active": True
        }
    ]
    for s in stores:
        master_stores.update_one({"_id": s["_id"]}, {"$set": s}, upsert=True)
    print(f"✓ {len(stores)} Toko berhasil di-seed (STR-JKT-001, STR-SBY-001).")

    # 2. 4 Akun Pengguna Resmi
    users = [
        {
            "_id": "USR-SYS-001",
            "username": "sysadmin",
            "password_hash": generate_password_hash("admin123"),
            "full_name": "System Administrator",
            "role": "SYS_ADMIN",
            "store_id": None,
            "is_active": True
        },
        {
            "_id": "USR-ADM-001",
            "username": "admin1",
            "password_hash": generate_password_hash("admin123"),
            "full_name": "Administrator Produk HQ",
            "role": "ADMIN_PRODUK",
            "store_id": None,
            "is_active": True
        },
        {
            "_id": "USR-MGR-001",
            "username": "manager1",
            "password_hash": generate_password_hash("manager123"),
            "full_name": "Bambang Manager",
            "role": "MANAGER",
            "store_id": "STR-JKT-001",
            "is_active": True
        },
        {
            "_id": "USR-KSR-001",
            "username": "kasir1",
            "password_hash": generate_password_hash("kasir123"),
            "full_name": "Siti Kasir",
            "role": "KASIR",
            "store_id": "STR-JKT-001",
            "is_active": True
        }
    ]
    for u in users:
        master_users.update_one({"_id": u["_id"]}, {"$set": u}, upsert=True)
    print("✓ 4 Akun default berhasil di-seed:")
    print("  - sysadmin (SYS_ADMIN)")
    print("  - admin1 (ADMIN_PRODUK)")
    print("  - manager1 (MANAGER, STR-JKT-001)")
    print("  - kasir1 (KASIR, STR-JKT-001)")

    # 3. Kategori Produk
    categories = [
        {"_id": "CAT-MNM", "category_name": "Minuman", "is_active": True},
        {"_id": "CAT-MKN", "category_name": "Makanan", "is_active": True}
    ]
    for c in categories:
        master_categories.update_one({"_id": c["_id"]}, {"$set": c}, upsert=True)
    print("✓ 2 Kategori produk berhasil di-seed (Minuman & Makanan).")

    # 4. 8 Produk Ritel di master_products
    products = [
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
            "_id": "PROD-AIR-001",
            "category_id": "CAT-MNM",
            "product_name": "Air Mineral Botol 600ml",
            "barcode": "8991234567892",
            "base_price": 5000.0,
            "average_cost": 2000.0,
            "is_active": True
        },
        {
            "_id": "PROD-JUS-001",
            "category_id": "CAT-MNM",
            "product_name": "Jus Jeruk Segar",
            "barcode": "8991234567893",
            "base_price": 15000.0,
            "average_cost": 6000.0,
            "is_active": True
        },
        {
            "_id": "PROD-CRN-001",
            "category_id": "CAT-MKN",
            "product_name": "Croissant Butter",
            "barcode": "8991234567894",
            "base_price": 22000.0,
            "average_cost": 10000.0,
            "is_active": True
        },
        {
            "_id": "PROD-ROT-001",
            "category_id": "CAT-MKN",
            "product_name": "Roti Coklat Keju",
            "barcode": "8991234567895",
            "base_price": 15000.0,
            "average_cost": 7000.0,
            "is_active": True
        },
        {
            "_id": "PROD-MIE-001",
            "category_id": "CAT-MKN",
            "product_name": "Mie Instan Goreng Spesial",
            "barcode": "8991234567896",
            "base_price": 10000.0,
            "average_cost": 4000.0,
            "is_active": True
        },
        {
            "_id": "PROD-DON-001",
            "category_id": "CAT-MKN",
            "product_name": "Donat Gula Klasik",
            "barcode": "8991234567897",
            "base_price": 10000.0,
            "average_cost": 4000.0,
            "is_active": True
        }
    ]
    for p in products:
        master_products.update_one({"_id": p["_id"]}, {"$set": p}, upsert=True)
    print(f"✓ {len(products)} Produk ritel berhasil di-seed ke master_products.")

    # 5. Stok Cabang STR-JKT-001: stock_qty 100 (TANPA is_quarantined atau quarantined_qty)
    for p in products:
        inv_id = f"INV-STR-JKT-001-{p['_id']}"
        inv_doc = {
            "_id": inv_id,
            "store_id": "STR-JKT-001",
            "product_id": p["_id"],
            "stock_qty": 100
        }
        # Hapus field karantina jika sebelumnya sempat ada di dokumen
        store_inventory.update_one(
            {"_id": inv_id},
            {
                "$set": inv_doc,
                "$unset": {"is_quarantined": "", "quarantined_qty": ""}
            },
            upsert=True
        )
    print(f"✓ Stok {len(products)} produk di cabang 'STR-JKT-001' diset 100 unit (clean schema).")

    # 6. Promosi 3 Tier Lengkap (4-Tier Waterfall POS)
    now_dt = datetime.now(timezone.utc)
    today_start = now_dt.strftime("%Y-%m-%dT00:00:00")
    next_week_end = (now_dt + timedelta(days=7)).strftime("%Y-%m-%dT23:59:59")
    one_year_end = (now_dt + timedelta(days=365)).strftime("%Y-%m-%dT23:59:59")
    now_iso = now_dt.isoformat()

    # Tier 1: Multi-Item Combo (Kopi Susu + Croissant -> Diskon Rp 5.000)
    promo_tier1 = {
        "_id": "PROMO-COMBO-SARAPAN",
        "campaign_name": "Paket Sarapan Hemat Pagi",
        "promo_name": "Combo Kopi Susu + Croissant",
        "priority_tier": 1,
        "trigger_product_ids": ["PROD-KOP-001", "PROD-CRN-001"],
        "involved_product_ids": ["PROD-KOP-001", "PROD-CRN-001"],
        "conditions": [
            {"product_id": "PROD-KOP-001", "min_qty": 1},
            {"product_id": "PROD-CRN-001", "min_qty": 1}
        ],
        "reward": {
            "reward_type": "NOMINAL_OFF",
            "discount_value": 5000.0,
            "target_product_id": None
        },
        "valid_from": today_start,
        "valid_until": one_year_end,
        "is_active": True,
        "created_at": now_iso
    }
    promotions.update_one({"_id": promo_tier1["_id"]}, {"$set": promo_tier1}, upsert=True)
    print("✓ [Tier 1 - Combo] Combo Kopi Susu + Croissant (Diskon Rp 5.000) berhasil di-seed.")

    # Tier 2: Multi-Qty / Wholesale (Beli 3 Mie Instan -> Diskon Rp 3.000)
    promo_tier2 = {
        "_id": "PROMO-GROSIR-MIE",
        "campaign_name": "Grosir Makanan Instan",
        "promo_name": "Beli 3 Mie Instan Hemat Rp 3.000",
        "priority_tier": 2,
        "trigger_product_ids": ["PROD-MIE-001"],
        "involved_product_ids": ["PROD-MIE-001"],
        "conditions": [
            {"product_id": "PROD-MIE-001", "min_qty": 3}
        ],
        "reward": {
            "reward_type": "NOMINAL_OFF",
            "discount_value": 3000.0,
            "target_product_id": None
        },
        "valid_from": today_start,
        "valid_until": one_year_end,
        "is_active": True,
        "created_at": now_iso
    }
    promotions.update_one({"_id": promo_tier2["_id"]}, {"$set": promo_tier2}, upsert=True)
    print("✓ [Tier 2 - Wholesale] Beli 3 Mie Instan (Diskon Rp 3.000) berhasil di-seed.")

    # Tier 3: Single-Item Direct Discount (Beli 1 Roti Coklat Keju -> Diskon Langsung Rp 2.000)
    promo_tier3 = {
        "_id": "PROMO-ROTI-HEMAT",
        "campaign_name": "Diskon Spesial Bakery",
        "promo_name": "Diskon Langsung Roti Coklat Keju Rp 2.000",
        "priority_tier": 3,
        "trigger_product_ids": ["PROD-ROT-001"],
        "involved_product_ids": ["PROD-ROT-001"],
        "conditions": [
            {"product_id": "PROD-ROT-001", "min_qty": 1}
        ],
        "reward": {
            "reward_type": "NOMINAL_OFF",
            "discount_value": 2000.0,
            "target_product_id": None
        },
        "valid_from": today_start,
        "valid_until": one_year_end,
        "is_active": True,
        "created_at": now_iso
    }
    promotions.update_one({"_id": promo_tier3["_id"]}, {"$set": promo_tier3}, upsert=True)
    print("✓ [Tier 3 - Direct] Diskon Langsung Roti Coklat Keju (Diskon Rp 2.000) berhasil di-seed.")

    # 7. Voucher Tier 4
    # Voucher A: HEMAT20K (Potongan Rp 20.000, Min. Belanja Rp 50.000, Kuota Unlimited, Berlaku s/d Minggu Depan)
    voucher_hemat = {
        "_id": "HEMAT20K",
        "voucher_code": "HEMAT20K",
        "campaign_name": "Promo Spesial Mingguan Hemat",
        "discount_type": "NOMINAL",
        "discount_value": 20000.0,
        "min_purchase": 50000.0,
        "max_discount_amount": None,
        "quota": None,  # Unlimited pemakaian
        "used_count": 0,
        "valid_from": today_start,
        "valid_until": next_week_end,  # Berakhir minggu depan
        "is_active": True,
        "created_at": now_iso
    }
    vouchers.update_one({"_id": voucher_hemat["_id"]}, {"$set": voucher_hemat}, upsert=True)
    print("✓ [Tier 4 - Voucher] Kode 'HEMAT20K': Potongan Rp 20.000, Min. Belanja Rp 50.000 (Unlimited, Berakhir Minggu Depan).")

    # Voucher B: HACKATHON2026 (Potongan Rp 10.000, Min. Belanja Rp 30.000, Kuota 100)
    voucher_hackathon = {
        "_id": "HACKATHON2026",
        "voucher_code": "HACKATHON2026",
        "campaign_name": "Hackathon 2026 Special Voucher",
        "discount_type": "NOMINAL",
        "discount_value": 10000.0,
        "min_purchase": 30000.0,
        "max_discount_amount": None,
        "quota": 100,
        "used_count": 0,
        "valid_from": today_start,
        "valid_until": one_year_end,
        "is_active": True,
        "created_at": now_iso
    }
    vouchers.update_one({"_id": voucher_hackathon["_id"]}, {"$set": voucher_hackathon}, upsert=True)
    print("✓ [Tier 4 - Voucher] Kode 'HACKATHON2026': Potongan Rp 10.000, Min. Belanja Rp 30.000 (Kuota 100).")

    print("==================================================")
    print("Seeding database selesai 100% dan siap digunakan!")
    print("==================================================")


if __name__ == "__main__":
    seed_all()
