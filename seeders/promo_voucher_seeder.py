"""
Seeder Khusus Promo (3 Tier) dan Voucher (Tier 4)
Spesifikasi:
- Promo Tier 1 (Combo): Kopi Susu Gula Aren + Croissant Butter (Potongan Rp 5.000)
- Promo Tier 2 (Diskon Kuantitas): Beli 3 Mie Instan Goreng (Potongan Rp 3.000)
- Promo Tier 3 (Diskon Langsung): Roti Coklat Keju (Potongan Rp 2.000)
- Voucher Tier 4 (HEMAT20K): Potongan Rp 20.000, Min. Belanja Rp 50.000, Kuota Unlimited (Tanpa Batas), Berlaku s/d Minggu Depan
"""

import sys
import os
from datetime import datetime, timedelta, timezone

# Tambahkan root directory ke sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database import db

master_promo = db["master_promo"]
promotions = master_promo
master_voucher = db["master_voucher"]
vouchers = master_voucher


def seed_promotions_and_vouchers():
    print("==================================================")
    print("Memulai Seeding Promo (3 Tier) & Voucher...")
    print("==================================================")

    now_dt = datetime.now(timezone.utc)
    today_start = now_dt.strftime("%Y-%m-%dT00:00:00")
    next_week_end = (now_dt + timedelta(days=7)).strftime("%Y-%m-%dT23:59:59")
    one_year_end = (now_dt + timedelta(days=365)).strftime("%Y-%m-%dT23:59:59")

    # =========================================================================
    # 1. PROMO TIER 1: MULTI-ITEM COMBO
    # =========================================================================
    # Beli 1 Kopi Susu Gula Aren (Rp 18.000) + 1 Croissant Butter (Rp 22.000)
    # Total Normal: Rp 40.000 -> Diskon Rp 5.000 -> Total Bayar: Rp 35.000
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
        "created_at": now_dt.isoformat()
    }
    promotions.update_one({"_id": promo_tier1["_id"]}, {"$set": promo_tier1}, upsert=True)
    print("✓ [Tier 1 - Combo] Combo Kopi Susu + Croissant (Diskon Rp 5.000) berhasil di-seed.")

    # =========================================================================
    # 2. PROMO TIER 2: MULTI-QTY / WHOLESALE
    # =========================================================================
    # Beli minimal 3 Mie Instan Goreng Spesial (@Rp 10.000 = Rp 30.000) -> Diskon Rp 3.000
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
        "created_at": now_dt.isoformat()
    }
    promotions.update_one({"_id": promo_tier2["_id"]}, {"$set": promo_tier2}, upsert=True)
    print("✓ [Tier 2 - Wholesale] Beli 3 Mie Instan (Diskon Rp 3.000) berhasil di-seed.")

    # =========================================================================
    # 3. PROMO TIER 3: SINGLE-ITEM DIRECT DISCOUNT
    # =========================================================================
    # Beli 1 Roti Coklat Keju (Rp 15.000) -> Langsung Diskon Rp 2.000 (Jadi Rp 13.000)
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
        "created_at": now_dt.isoformat()
    }
    promotions.update_one({"_id": promo_tier3["_id"]}, {"$set": promo_tier3}, upsert=True)
    print("✓ [Tier 3 - Direct] Diskon Langsung Roti Coklat Keju (Diskon Rp 2.000) berhasil di-seed.")

    # =========================================================================
    # 4. VOUCHER TIER 4: POTONGAN RP 20K, MIN BELANJA 50K, BERLAKU S/D MINGGU DEPAN
    # =========================================================================
    voucher_doc = {
        "_id": "HEMAT20K",
        "voucher_code": "HEMAT20K",
        "campaign_name": "Promo Spesial Mingguan Hemat",
        "discount_type": "NOMINAL",
        "discount_value": 20000.0,
        "min_purchase": 50000.0,
        "max_discount_amount": None,
        "quota": None,  # Unlimited / Tanpa batas penggunaan
        "used_count": 0,
        "valid_from": today_start,
        "valid_until": next_week_end,  # Habis sampai minggu depan
        "is_active": True,
        "created_at": now_dt.isoformat()
    }
    vouchers.update_one({"_id": voucher_doc["_id"]}, {"$set": voucher_doc}, upsert=True)
    print("✓ [Tier 4 - Voucher] Kode 'HEMAT20K': Potongan Rp 20.000, Min. Belanja Rp 50.000 (Unlimited, Berakhir Minggu Depan) berhasil di-seed.")

    print("==================================================")
    print("Seeding Promo 3 Tier & Voucher Selesai!")
    print("==================================================")


if __name__ == "__main__":
    seed_promotions_and_vouchers()
