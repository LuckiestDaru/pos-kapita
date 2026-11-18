import pytest


def test_cross_store_report_rbac(client, admin_hq_headers, manager_headers, cashier_headers, sysadmin_headers):
    """
    Hanya ADMIN_PRODUK yang berhak mengakses /api/pos/admin/cross_store_report.
    Role lain (KASIR, MANAGER, SYS_ADMIN) harus ditolak 403.
    Tanpa token harus ditolak 401.
    """
    # Tanpa token -> 401
    resp_unauth = client.get("/api/pos/admin/cross_store_report")
    assert resp_unauth.status_code == 401

    # Role KASIR -> 403
    resp_cashier = client.get("/api/pos/admin/cross_store_report", headers=cashier_headers)
    assert resp_cashier.status_code == 403

    # Role MANAGER -> 403
    resp_manager = client.get("/api/pos/admin/cross_store_report", headers=manager_headers)
    assert resp_manager.status_code == 403

    # Role SYS_ADMIN -> 403
    resp_sysadmin = client.get("/api/pos/admin/cross_store_report", headers=sysadmin_headers)
    assert resp_sysadmin.status_code == 403

    # Role ADMIN_PRODUK -> 200
    resp_admin = client.get("/api/pos/admin/cross_store_report", headers=admin_hq_headers)
    assert resp_admin.status_code == 200
    json_data = resp_admin.get_json()
    assert json_data["status"] == "success"
    assert "data" in json_data
    assert "summary" in json_data["data"]
    assert "stores_performance" in json_data["data"]
    assert "promos_analytics" in json_data["data"]


def test_cross_store_report_calculation(client, admin_hq_headers, fake_stores, fake_transactions):
    """
    Pengujian kalkulasi omzet, rata-rata belanja (basket size), dan pengabaian transaksi VOID.
    """
    fake_stores.docs.clear()
    fake_transactions.docs.clear()

    # Siapkan data toko
    fake_stores.docs.append({"_id": "STR-JKT-001", "store_name": "Cabang Jakarta", "city": "Jakarta", "is_active": True})
    fake_stores.docs.append({"_id": "STR-SBY-001", "store_name": "Cabang Surabaya", "city": "Surabaya", "is_active": True})

    # Siapkan data transaksi: 2 SUCCESS di Jakarta, 1 VOID di Jakarta (harus diabaikan), 1 SUCCESS di Surabaya
    fake_transactions.docs.append({
        "_id": "TRX-01",
        "store_id": "STR-JKT-001",
        "grand_total": 50000.0,
        "status": "SUCCESS",
        "items": [{"product_id": "PROD-1", "qty": 2}],
        "applied_promos": [{"promo_id": "PRM-01", "promo_name": "Promo Diskon", "discount_amount": 5000.0}],
        "total_promo_discount": 5000.0,
        "voucher_discount": 0.0,
        "created_at": "2026-11-18T10:00:00"
    })
    fake_transactions.docs.append({
        "_id": "TRX-02",
        "store_id": "STR-JKT-001",
        "grand_total": 70000.0,
        "status": "SUCCESS",
        "items": [{"product_id": "PROD-2", "qty": 3}],
        "applied_promos": [],
        "total_promo_discount": 0.0,
        "voucher_discount": 0.0,
        "created_at": "2026-11-18T11:00:00"
    })
    # Transaksi VOID harus diabaikan dari omzet
    fake_transactions.docs.append({
        "_id": "TRX-03-VOID",
        "store_id": "STR-JKT-001",
        "grand_total": 100000.0,
        "status": "VOID",
        "items": [{"product_id": "PROD-1", "qty": 5}],
        "applied_promos": [],
        "total_promo_discount": 0.0,
        "voucher_discount": 0.0,
        "created_at": "2026-11-18T12:00:00"
    })
    # Transaksi Surabaya
    fake_transactions.docs.append({
        "_id": "TRX-04",
        "store_id": "STR-SBY-001",
        "grand_total": 40000.0,
        "status": "SUCCESS",
        "items": [{"product_id": "PROD-1", "qty": 1}],
        "applied_promos": [],
        "total_promo_discount": 0.0,
        "voucher_discount": 0.0,
        "created_at": "2026-11-18T13:00:00"
    })

    resp = client.get("/api/pos/admin/cross_store_report", headers=admin_hq_headers)
    assert resp.status_code == 200
    data = resp.get_json()["data"]

    # Omzet total riil yang dibayar customer: 50.000 + 70.000 + 40.000 = 160.000 (VOID 100.000 diabaikan!)
    assert data["summary"]["total_national_revenue"] == 160000.0
    assert data["summary"]["total_national_transactions"] == 3

    # Cek performa cabang Jakarta:
    # 2 transaksi, omzet 120.000 -> sales_per_customer = 60.000
    jkt = next(s for s in data["stores_performance"] if s["store_id"] == "STR-JKT-001")
    assert jkt["total_revenue"] == 120000.0
    assert jkt["total_transactions"] == 2
    assert jkt["sales_per_customer"] == 60000.0

    # Cek performa cabang Surabaya:
    # 1 transaksi, omzet 40.000 -> sales_per_customer = 40.000
    sby = next(s for s in data["stores_performance"] if s["store_id"] == "STR-SBY-001")
    assert sby["total_revenue"] == 40000.0
    assert sby["total_transactions"] == 1
    assert sby["sales_per_customer"] == 40000.0


def test_product_sales_report_rbac_and_calculation(client, admin_hq_headers, cashier_headers, fake_products, fake_categories, fake_transactions):
    """
    Uji RBAC dan kalkulasi laporan penjualan per-produk (Qty, Omzet, COGS, Margin Rp, Margin %).
    """
    # 1. RBAC Test
    resp_unauth = client.get("/api/pos/admin/product_sales_report")
    assert resp_unauth.status_code == 401

    resp_cashier = client.get("/api/pos/admin/product_sales_report", headers=cashier_headers)
    assert resp_cashier.status_code == 403

    # 2. Data Setup
    fake_products.docs.clear()
    fake_categories.docs.clear()
    fake_transactions.docs.clear()

    fake_categories.docs.append({"_id": "CAT-01", "category_name": "Minuman"})
    fake_products.docs.append({
        "_id": "PROD-KOPI",
        "product_name": "Kopi Susu",
        "barcode": "899001",
        "category_id": "CAT-01",
        "base_price": 20000.0,
        "average_cost": 8000.0,
        "is_active": True
    })

    fake_transactions.docs.append({
        "_id": "TRX-P1",
        "store_id": "STR-JKT-001",
        "grand_total": 40000.0,
        "status": "SUCCESS",
        "items": [
            {
                "product_id": "PROD-KOPI",
                "product_name": "Kopi Susu",
                "qty": 2,
                "base_price": 20000.0,
                "average_cost": 8000.0,
                "line_gross": 40000.0
            }
        ],
        "created_at": "2026-11-18T10:00:00"
    })

    resp = client.get("/api/pos/admin/product_sales_report", headers=admin_hq_headers)
    assert resp.status_code == 200
    res_data = resp.get_json()["data"]

    summary = res_data["summary"]
    assert summary["total_qty_sold"] == 2
    assert summary["total_revenue"] == 40000.0
    assert summary["total_cogs"] == 16000.0
    assert summary["total_gross_profit"] == 24000.0
    assert summary["avg_margin_pct"] == 60.0

    prods = res_data["products"]
    assert len(prods) == 1
    p0 = prods[0]
    assert p0["product_name"] == "Kopi Susu"
    assert p0["total_qty_sold"] == 2
    assert p0["total_revenue"] == 40000.0
    assert p0["total_cogs"] == 16000.0
    assert p0["gross_profit"] == 24000.0
    assert p0["margin_pct"] == 60.0
    assert len(p0["stores_breakdown_list"]) == 1
    assert p0["stores_breakdown_list"][0]["store_id"] == "STR-JKT-001"
    assert p0["stores_breakdown_list"][0]["qty_sold"] == 2

