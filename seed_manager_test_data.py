"""
Script untuk memastikan database memiliki data transaksi, sesi kasir aktif,
dan stok produk untuk cabang STR-JKT-001 pada tanggal hari ini (real-time).
"""
import sys
import os
from datetime import datetime, timedelta
from bson import ObjectId

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from database import db

transactions = db["transactions"]
register_sessions = db["register_sessions"]
store_inventory = db["store_inventory"]
master_products = db["master_products"]
master_stores = db["master_stores"]

def seed_today_data():
    now_dt = datetime.now()
    today_str = now_dt.strftime("%Y-%m-%d")

    # 1. Pastikan toko STR-JKT-001 aktif
    master_stores.update_one(
        {"_id": "STR-JKT-001"},
        {
            "$set": {
                "store_name": "Toko Retail Jakarta Pusat",
                "address": "Jl. MH Thamrin No. 1, Jakarta Pusat",
                "is_active": True
            }
        },
        upsert=True
    )

    # 2. Set variasi stok di cabang STR-JKT-001 (termasuk beberapa produk <= 5 untuk menguji highlight stok kritis)
    stock_levels = {
        "PROD-KOP-001": 85,
        "PROD-CRN-001": 4,   # <= 5 (Kritis)
        "PROD-ROT-001": 3,   # <= 5 (Kritis)
        "PROD-MIE-001": 50,
        "PROD-TEH-001": 2,   # <= 5 (Kritis)
        "PROD-AIR-001": 95,
        "PROD-JUS-001": 40,
        "PROD-DON-001": 5    # <= 5 (Kritis)
    }

    for pid, qty in stock_levels.items():
        inv_id = f"INV-STR-JKT-001-{pid}"
        store_inventory.update_one(
            {"_id": inv_id},
            {
                "$set": {
                    "store_id": "STR-JKT-001",
                    "product_id": pid,
                    "stock_qty": qty
                }
            },
            upsert=True
        )
    print(f"✓ Stok cabang STR-JKT-001 disetel (termasuk produk kritis <= 5).")

    # 3. Buat sesi kasir aktif (OPEN) hari ini
    active_session_id = ObjectId()
    sess_doc = {
        "_id": active_session_id,
        "session_id": active_session_id,
        "cashier_id": "kasir",
        "store_id": "STR-JKT-001",
        "start_time": now_dt - timedelta(hours=3),
        "end_time": None,
        "status": "OPEN",
        "total_cash": 0,
        "total_digital": 0
    }
    # Tutup sesi kasir OPEN sebelumnya jika ada
    register_sessions.update_many(
        {"cashier_id": "kasir", "status": "OPEN"},
        {"$set": {"status": "CLOSED", "end_time": now_dt - timedelta(hours=4)}}
    )
    register_sessions.insert_one(sess_doc)
    print(f"✓ Sesi kasir aktif (OPEN) berhasil dibuat untuk 'kasir' di STR-JKT-001.")

    # 4. Buat transaksi SUCCESS hari ini dalam sesi aktif ini
    time1 = (now_dt - timedelta(hours=2)).isoformat()
    time2 = (now_dt - timedelta(hours=1, minutes=30)).isoformat()
    time3 = (now_dt - timedelta(minutes=45)).isoformat()
    time4 = (now_dt - timedelta(minutes=15)).isoformat()

    sample_transactions = [
        {
            "_id": f"TRX-STR-JKT-001-{now_dt.strftime('%y%m%d')}-001A",
            "transaction_id": f"TRX-STR-JKT-001-{now_dt.strftime('%y%m%d')}-001A",
            "session_id": str(active_session_id),
            "store_id": "STR-JKT-001",
            "cashier_id": "kasir",
            "items": [
                {"product_id": "PROD-KOP-001", "product_name": "Kopi Susu Gula Aren", "qty": 3, "base_price": 18000.0, "line_gross": 54000.0},
                {"product_id": "PROD-CRN-001", "product_name": "Croissant Butter", "qty": 2, "base_price": 22000.0, "line_gross": 44000.0}
            ],
            "grand_total": 98000.0,
            "payment_method": "CASH",
            "status": "SUCCESS",
            "created_at": time1
        },
        {
            "_id": f"TRX-STR-JKT-001-{now_dt.strftime('%y%m%d')}-002B",
            "transaction_id": f"TRX-STR-JKT-001-{now_dt.strftime('%y%m%d')}-002B",
            "session_id": str(active_session_id),
            "store_id": "STR-JKT-001",
            "cashier_id": "kasir",
            "items": [
                {"product_id": "PROD-ROT-001", "product_name": "Roti Coklat Keju", "qty": 4, "base_price": 15000.0, "line_gross": 60000.0},
                {"product_id": "PROD-TEH-001", "product_name": "Teh Tarik Melati", "qty": 2, "base_price": 12000.0, "line_gross": 24000.0}
            ],
            "grand_total": 84000.0,
            "payment_method": "MIDTRANS",
            "status": "SUCCESS",
            "created_at": time2
        },
        {
            "_id": f"TRX-STR-JKT-001-{now_dt.strftime('%y%m%d')}-003C",
            "transaction_id": f"TRX-STR-JKT-001-{now_dt.strftime('%y%m%d')}-003C",
            "session_id": str(active_session_id),
            "store_id": "STR-JKT-001",
            "cashier_id": "kasir",
            "items": [
                {"product_id": "PROD-MIE-001", "product_name": "Mie Instan Goreng Spesial", "qty": 5, "base_price": 10000.0, "line_gross": 50000.0},
                {"product_id": "PROD-AIR-001", "product_name": "Air Mineral Botol 600ml", "qty": 3, "base_price": 5000.0, "line_gross": 15000.0}
            ],
            "grand_total": 65000.0,
            "payment_method": "CASH",
            "status": "SUCCESS",
            "created_at": time3
        },
        {
            "_id": f"TRX-STR-JKT-001-{now_dt.strftime('%y%m%d')}-004D",
            "transaction_id": f"TRX-STR-JKT-001-{now_dt.strftime('%y%m%d')}-004D",
            "session_id": str(active_session_id),
            "store_id": "STR-JKT-001",
            "cashier_id": "kasir",
            "items": [
                {"product_id": "PROD-KOP-001", "product_name": "Kopi Susu Gula Aren", "qty": 2, "base_price": 18000.0, "line_gross": 36000.0},
                {"product_id": "PROD-DON-001", "product_name": "Donat Gula Klasik", "qty": 2, "base_price": 10000.0, "line_gross": 20000.0}
            ],
            "grand_total": 56000.0,
            "payment_method": "CASH",
            "status": "SUCCESS",
            "created_at": time4
        }
    ]

    for trx in sample_transactions:
        transactions.update_one({"_id": trx["_id"]}, {"$set": trx}, upsert=True)

    print(f"✓ {len(sample_transactions)} Transaksi hari ini berhasil dibuat.")

if __name__ == "__main__":
    seed_today_data()
