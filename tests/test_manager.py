import pytest
from datetime import datetime
from copy import deepcopy


def test_manager_sales_report_success(client, manager_headers, fake_transactions):
    # Setup data transaksi sukses
    today_iso = datetime.now().strftime("%Y-%m-%d") + "T10:00:00"
    fake_transactions.insert_many([
        {
            "_id": "TRX-001",
            "transaction_id": "TRX-001",
            "store_id": "STR-JKT-001",
            "status": "SUCCESS",
            "grand_total": 50000.0,
            "created_at": today_iso,
            "items": [
                {"product_id": "PROD-KOP-001", "product_name": "Kopi Susu", "qty": 2, "base_price": 15000.0, "line_gross": 30000.0},
                {"product_id": "PROD-ROT-001", "product_name": "Roti Cokelat", "qty": 1, "base_price": 20000.0, "line_gross": 20000.0}
            ]
        },
        {
            "_id": "TRX-002",
            "transaction_id": "TRX-002",
            "store_id": "STR-JKT-001",
            "status": "VOID",
            "grand_total": 30000.0,
            "created_at": today_iso,
            "items": [
                {"product_id": "PROD-KOP-001", "product_name": "Kopi Susu", "qty": 2, "base_price": 15000.0, "line_gross": 30000.0}
            ]
        },
        {
            "_id": "TRX-003",
            "transaction_id": "TRX-003",
            "store_id": "STR-BYL-001",  # Cabang lain
            "status": "SUCCESS",
            "grand_total": 100000.0,
            "created_at": today_iso,
            "items": []
        }
    ])

    response = client.get("/api/pos/manager/sales_report?period=today", headers=manager_headers)
    assert response.status_code == 200
    res_data = response.get_json()
    assert res_data["status"] == "success"

    report = res_data["data"]
    assert report["store_id"] == "STR-JKT-001"
    metrics = report["metrics"]
    # Hanya TRX-001 yang SUCCESS di STR-JKT-001 (VOID dan cabang lain dihiraukan)
    assert metrics["total_revenue"] == 50000.0
    assert metrics["total_cash"] == 50000.0
    assert metrics["total_digital"] == 0.0
    assert metrics["total_transactions"] == 1
    assert metrics["total_items_sold"] == 3
    assert len(report["transactions_detail"]) == 1

    top_products = report["top_products"]
    assert len(top_products) == 2
    assert top_products[0]["product_id"] == "PROD-KOP-001"
    assert top_products[0]["total_sold"] == 2
    assert top_products[0]["total_sales"] == 30000.0


def test_manager_sales_report_forbidden_for_cashier(client, cashier_headers):
    response = client.get("/api/pos/manager/sales_report", headers=cashier_headers)
    assert response.status_code == 403


def test_manager_sessions_monitoring(client, manager_headers, fake_register_sessions, fake_transactions):
    now_dt = datetime.now()
    today_str = now_dt.strftime("%Y-%m-%d")

    fake_register_sessions.insert_many([
        {
            "_id": "SESS-001",
            "session_id": "SESS-001",
            "cashier_id": "kasir_1",
            "store_id": "STR-JKT-001",
            "start_time": now_dt,
            "end_time": None,
            "status": "OPEN",
            "total_cash": 0,
            "total_digital": 0
        },
        {
            "_id": "SESS-002",
            "session_id": "SESS-002",
            "cashier_id": "kasir_byl",
            "store_id": "STR-BYL-001",
            "start_time": now_dt,
            "end_time": None,
            "status": "OPEN",
            "total_cash": 0,
            "total_digital": 0
        }
    ])

    fake_transactions.insert_one({
        "_id": "TRX-CASH-1",
        "session_id": "SESS-001",
        "store_id": "STR-JKT-001",
        "payment_method": "CASH",
        "grand_total": 45000.0,
        "status": "SUCCESS",
        "created_at": now_dt.isoformat()
    })

    response = client.get(f"/api/pos/manager/sessions?date={today_str}", headers=manager_headers)
    assert response.status_code == 200
    res_data = response.get_json()
    assert res_data["status"] == "success"
    # Hanya sesi toko STR-JKT-001 yang muncul
    assert res_data["total"] == 1
    session = res_data["data"][0]
    assert session["cashier_id"] == "kasir_1"
    assert session["status"] == "OPEN"
    assert session["total_cash"] == 45000.0


def test_manager_transactions_and_void(client, manager_headers, manager_sby_headers, fake_transactions, fake_inventory):
    now_iso = datetime.now().isoformat()
    today_str = datetime.now().strftime("%Y-%m-%d")

    fake_transactions.insert_one({
        "_id": "TRX-TEST-VOID-01",
        "transaction_id": "TRX-TEST-VOID-01",
        "store_id": "STR-JKT-001",
        "cashier_id": "kasir_jkt",
        "created_at": now_iso,
        "grand_total": 30000.0,
        "payment_method": "CASH",
        "status": "SUCCESS",
        "items": [
            {"product_id": "PROD-KOP-001", "product_name": "Kopi Susu", "qty": 3, "base_price": 10000.0, "line_gross": 30000.0}
        ]
    })

    # Catat stok awal PROD-KOP-001 di STR-JKT-001
    inv = fake_inventory.find_one({"store_id": "STR-JKT-001", "product_id": "PROD-KOP-001"})
    initial_stock = inv["stock_qty"]

    # 1. Cek riwayat transaksi
    trx_resp = client.get(f"/api/pos/manager/transactions?date={today_str}", headers=manager_headers)
    assert trx_resp.status_code == 200
    assert trx_resp.get_json()["total"] == 1

    # 2. Coba void oleh manager cabang lain (STR-SBY-001) -> Harus Ditolak 403
    cross_void = client.post("/api/pos/manager/void/TRX-TEST-VOID-01", headers=manager_sby_headers)
    assert cross_void.status_code == 403

    # 3. Void oleh manager cabang sendiri (STR-JKT-001) -> Sukses 200
    void_resp = client.post("/api/pos/manager/void/TRX-TEST-VOID-01", headers=manager_headers)
    assert void_resp.status_code == 200
    assert void_resp.get_json()["status"] == "success"

    # Cek transaksi berubah jadi VOID
    updated_trx = fake_transactions.find_one({"_id": "TRX-TEST-VOID-01"})
    assert updated_trx["status"] == "VOID"
    assert updated_trx["voided_by"] is not None

    # Cek stok bertambah kembali (initial + 3)
    updated_inv = fake_inventory.find_one({"store_id": "STR-JKT-001", "product_id": "PROD-KOP-001"})
    assert updated_inv["stock_qty"] == initial_stock + 3

    # 4. Coba void kedua kalinya -> Harus Ditolak 400
    re_void = client.post("/api/pos/manager/void/TRX-TEST-VOID-01", headers=manager_headers)
    assert re_void.status_code == 400


def test_manager_products_catalog(client, manager_headers):
    response = client.get("/api/pos/manager/products", headers=manager_headers)
    assert response.status_code == 200
    res_data = response.get_json()
    assert res_data["status"] == "success"
    products = res_data["data"]
    assert len(products) > 0

    # Pastikan setiap item memiliki properti product_name, sku, price, stock
    for p in products:
        assert "product_name" in p
        assert "sku" in p
        assert "price" in p
        assert "stock" in p
