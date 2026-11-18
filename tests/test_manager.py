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


def test_manager_void_midtrans_fail_safe(client, manager_headers, fake_transactions, fake_inventory, monkeypatch):
    import services.manager_service as mgr_svc

    # 1. Setup transaksi Midtrans SUCCESS di cabang STR-JKT-001
    fake_transactions.insert_one({
        "_id": "TRX-MTR-FAIL-01",
        "transaction_id": "TRX-MTR-FAIL-01",
        "store_id": "STR-JKT-001",
        "cashier_id": "kasir_jkt",
        "created_at": datetime.now().isoformat(),
        "grand_total": 75000.0,
        "payment_method": "MIDTRANS",
        "payment_type": "midtrans",
        "status": "SUCCESS",
        "items": [
            {"product_id": "PROD-KOP-001", "product_name": "Kopi Susu", "qty": 2, "base_price": 20000.0}
        ]
    })

    inv_before = fake_inventory.find_one({"store_id": "STR-JKT-001", "product_id": "PROD-KOP-001"})
    stock_before = inv_before["stock_qty"]

    # Simulasikan Midtrans menolak refund/cancel (Misal status 400 atau response bukan 200)
    monkeypatch.setattr(
        mgr_svc,
        "cancel_or_refund_midtrans_transaction",
        lambda order_id, amount=None, reason=None: (False, "Midtrans reject mock error", 400)
    )

    # Eksekusi Void oleh Manager
    resp = client.post("/api/pos/manager/void/TRX-MTR-FAIL-01", headers=manager_headers)
    assert resp.status_code == 400
    assert "Refund/Cancel Midtrans gagal" in resp.get_json()["message"]

    # FAIL-SAFE: Dokumen di database TIDAK BOLEH berubah, status tetap SUCCESS, stok tidak berubah
    trx_after = fake_transactions.find_one({"_id": "TRX-MTR-FAIL-01"})
    assert trx_after["status"] == "SUCCESS"

    inv_after = fake_inventory.find_one({"store_id": "STR-JKT-001", "product_id": "PROD-KOP-001"})
    assert inv_after["stock_qty"] == stock_before


def test_manager_void_midtrans_success(client, manager_headers, fake_transactions, fake_inventory, monkeypatch):
    import services.manager_service as mgr_svc

    # Setup transaksi Midtrans SUCCESS
    fake_transactions.insert_one({
        "_id": "TRX-MTR-SUCC-01",
        "transaction_id": "TRX-MTR-SUCC-01",
        "store_id": "STR-JKT-001",
        "cashier_id": "kasir_jkt",
        "created_at": datetime.now().isoformat(),
        "grand_total": 60000.0,
        "payment_method": "MIDTRANS",
        "payment_type": "midtrans",
        "status": "SUCCESS",
        "items": [
            {"product_id": "PROD-KOP-001", "product_name": "Kopi Susu", "qty": 2, "base_price": 30000.0}
        ]
    })

    inv_before = fake_inventory.find_one({"store_id": "STR-JKT-001", "product_id": "PROD-KOP-001"})
    stock_before = inv_before["stock_qty"]

    # Simulasikan Midtrans berhasil 200
    monkeypatch.setattr(
        mgr_svc,
        "cancel_or_refund_midtrans_transaction",
        lambda order_id, amount=None, reason=None: (True, {"status_code": "200", "status_message": "Success"}, 200)
    )

    # Eksekusi Void oleh Manager
    resp = client.post("/api/pos/manager/void/TRX-MTR-SUCC-01", headers=manager_headers)
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "success"

    # Status berubah menjadi VOID
    trx_after = fake_transactions.find_one({"_id": "TRX-MTR-SUCC-01"})
    assert trx_after["status"] == "VOID"

    # Stok bertambah kembali (+2)
    inv_after = fake_inventory.find_one({"store_id": "STR-JKT-001", "product_id": "PROD-KOP-001"})
    assert inv_after["stock_qty"] == stock_before + 2


def test_cashier_midtrans_checkout_flow(client, cashier_headers, fake_register_sessions, fake_inventory, monkeypatch):
    import services.pos_transaction_service as pos_svc

    # 1. Pastikan ada sesi kasir OPEN untuk cashier yang login
    fake_register_sessions.insert_one({
        "_id": "SESS-MTR-01",
        "session_id": "SESS-MTR-01",
        "cashier_id": "user_kasir",
        "store_id": "STR-JKT-001",
        "status": "OPEN",
        "start_time": datetime.now()
    })

    inv = fake_inventory.find_one({"store_id": "STR-JKT-001", "product_id": "PROD-KOP-001"})
    stock_initial = inv["stock_qty"]

    # Mock create_snap_transaction
    monkeypatch.setattr(
        pos_svc,
        "create_snap_transaction",
        lambda order_id, gross_amount, items, customer_details: ("mock-token-xyz", "https://redirect.url", None)
    )

    # 2. Kasir meminta Snap Token untuk keranjang belanja
    cart_payload = {
        "store_id": "STR-JKT-001",
        "items": [
            {"product_id": "PROD-KOP-001", "qty": 1}
        ]
    }
    resp_token = client.post("/api/pos/checkout/midtrans-token", json=cart_payload, headers=cashier_headers)
    assert resp_token.status_code == 200
    token_data = resp_token.get_json()["data"]
    order_id = token_data["order_id"]
    assert token_data["token"] == "mock-token-xyz"

    # 3. Coba finish saat status Midtrans masih PENDING -> Harus Ditolak 400 (Wajib nunggu response valid)
    monkeypatch.setattr(
        pos_svc,
        "check_midtrans_status",
        lambda oid: (200, {"transaction_status": "pending", "fraud_status": "accept"}, None)
    )
    resp_pending = client.post("/api/pos/checkout/midtrans-finish", json={
        "store_id": "STR-JKT-001",
        "order_id": order_id,
        "items": cart_payload["items"]
    }, headers=cashier_headers)
    assert resp_pending.status_code == 400
    assert "PENDING" in resp_pending.get_json()["error"]

    # 4. Pelanggan selesai bayar -> Status Midtrans menjadi SETTLEMENT -> Transaksi Valid 201
    monkeypatch.setattr(
        pos_svc,
        "check_midtrans_status",
        lambda oid: (200, {"transaction_status": "settlement", "fraud_status": "accept", "payment_type": "gopay"}, None)
    )
    resp_success = client.post("/api/pos/checkout/midtrans-finish", json={
        "store_id": "STR-JKT-001",
        "order_id": order_id,
        "items": cart_payload["items"]
    }, headers=cashier_headers)
    assert resp_success.status_code == 201
    trx_saved = resp_success.get_json()["data"]
    assert trx_saved["status"] == "SUCCESS"
    assert trx_saved["payment_method"] == "MIDTRANS"

    # Stok berkurang 1
    inv_final = fake_inventory.find_one({"store_id": "STR-JKT-001", "product_id": "PROD-KOP-001"})
    assert inv_final["stock_qty"] == stock_initial - 1


def test_manager_sales_report_daily_sales_and_periods(client, manager_headers, fake_transactions):
    today_iso = datetime.now().strftime("%Y-%m-%d") + "T14:30:00"
    fake_transactions.insert_one({
        "_id": "TRX-DAILY-01",
        "transaction_id": "TRX-DAILY-01",
        "store_id": "STR-JKT-001",
        "status": "SUCCESS",
        "grand_total": 75000.0,
        "created_at": today_iso,
        "items": [
            {"product_id": "PROD-KOP-001", "product_name": "Kopi Susu", "qty": 2, "base_price": 25000.0, "line_gross": 50000.0},
            {"product_id": "PROD-ROT-001", "product_name": "Roti Cokelat", "qty": 1, "base_price": 25000.0, "line_gross": 25000.0}
        ]
    })

    # Test Minggu Ini
    resp_week = client.get("/api/pos/manager/sales_report?period=this_week", headers=manager_headers)
    assert resp_week.status_code == 200
    data_week = resp_week.get_json()["data"]
    assert "daily_sales" in data_week
    assert len(data_week["daily_sales"]) >= 1
    first_day = data_week["daily_sales"][0]
    assert "date" in first_day
    assert "day_label" in first_day
    assert "revenue" in first_day
    assert "transactions" in first_day
    assert "items_sold" in first_day

    # Test Bulan Ini
    resp_month = client.get("/api/pos/manager/sales_report?period=this_month", headers=manager_headers)
    assert resp_month.status_code == 200
    data_month = resp_month.get_json()["data"]
    assert "daily_sales" in data_month
    assert len(data_month["daily_sales"]) >= 1


def test_manager_and_pos_catalog_strictly_filtered_by_store_inventory(client, manager_headers, cashier_headers, fake_products, fake_inventory):
    # Buat produk baru di master yang TIDAK PERNAH dimasukkan ke store_inventory toko STR-JKT-001
    ghost_prod = {
        "_id": "PROD-GHOST-999",
        "product_name": "Produk Hantu Belum Masuk Toko",
        "category_id": "CAT-001",
        "barcode": "8999999999999",
        "base_price": 50000.0,
        "average_cost": 30000.0,
        "is_active": True
    }
    fake_products.insert_one(ghost_prod)

    # 1. Cek di katalog Manajer: produk hantu TIDAK BOLEH muncul
    resp_mgr = client.get("/api/pos/manager/products", headers=manager_headers)
    assert resp_mgr.status_code == 200
    mgr_prods = resp_mgr.get_json()["data"]
    mgr_ids = [p["_id"] for p in mgr_prods]
    assert "PROD-GHOST-999" not in mgr_ids

    # 2. Cek di katalog Kasir: produk hantu TIDAK BOLEH muncul
    resp_cashier = client.get("/api/pos/products?store_id=STR-JKT-001", headers=cashier_headers)
    assert resp_cashier.status_code == 200
    cashier_prods = resp_cashier.get_json()["data"]
    cashier_ids = [p["_id"] for p in cashier_prods]
    assert "PROD-GHOST-999" not in cashier_ids


