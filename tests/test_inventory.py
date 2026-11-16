def test_get_inventory_unauthorized_without_token(client):
    """
    Memastikan endpoint inventaris ditolak (401) jika tidak membawa Bearer Token.
    """
    response = client.get("/api/inventory")
    assert response.status_code == 401


def test_get_inventory_forbidden_role(client, sysadmin_headers):
    """
    Memastikan role yang tidak ada di daftar diperbolehkan (seperti SYS_ADMIN)
    ditolak dengan status 403 Forbidden.
    """
    response = client.get("/api/inventory", headers=sysadmin_headers)
    assert response.status_code == 403
    assert "Akses Ditolak" in response.get_json()["message"]


def test_get_inventory_success_admin_hq(client, admin_hq_headers):
    """
    ADMIN_HQ berhasil mengambil seluruh data inventaris.
    """
    response = client.get("/api/inventory", headers=admin_hq_headers)
    assert response.status_code == 200
    res_data = response.get_json()
    assert res_data["status"] == "success"
    assert res_data["total"] >= 2
    assert len(res_data["data"]) == res_data["total"]


def test_get_inventory_success_manager_and_cashier(client, manager_headers, cashier_headers):
    """
    Memastikan MANAGER dan CASHIER juga memiliki akses GET ke inventaris.
    """
    res_mgr = client.get("/api/inventory", headers=manager_headers)
    assert res_mgr.status_code == 200

    res_cashier = client.get("/api/inventory", headers=cashier_headers)
    assert res_cashier.status_code == 200


def test_get_inventory_filter_by_store_id(client, admin_hq_headers):
    """
    Filter query parameter ?store_id=STR-JKT-001 hanya mengembalikan stok cabang Jakarta.
    """
    response = client.get("/api/inventory?store_id=STR-JKT-001", headers=admin_hq_headers)
    assert response.status_code == 200
    res_data = response.get_json()
    assert res_data["total"] >= 1
    for it in res_data["data"]:
        assert it["store_id"] == "STR-JKT-001"


def test_get_inventory_filter_by_product_id(client, admin_hq_headers):
    """
    Filter query parameter ?product_id=PROD-KOP-001 mengembalikan stok produk kopi di semua cabang.
    """
    response = client.get("/api/inventory?product_id=PROD-KOP-001", headers=admin_hq_headers)
    assert response.status_code == 200
    res_data = response.get_json()
    assert res_data["total"] == 2
    for item in res_data["data"]:
        assert item["product_id"] == "PROD-KOP-001"


def test_get_inventory_detail_success(client, admin_hq_headers):
    """
    Mengambil 1 item inventaris spesifik berdasarkan ID.
    """
    response = client.get("/api/inventory/INV-STR-JKT-001-PROD-KOP-001", headers=admin_hq_headers)
    assert response.status_code == 200
    res_data = response.get_json()
    assert res_data["status"] == "success"
    assert res_data["data"]["_id"] == "INV-STR-JKT-001-PROD-KOP-001"
    assert res_data["data"]["stock_qty"] == 50
    assert res_data["data"]["is_quarantined"] is False


def test_get_inventory_detail_not_found(client, admin_hq_headers):
    """
    Mengambil ID inventaris yang tidak terdaftar menghasilkan 404 Not Found.
    """
    response = client.get("/api/inventory/INV-TIDAK-ADA", headers=admin_hq_headers)
    assert response.status_code == 404
    assert "tidak ditemukan" in response.get_json()["error"]


def test_inventory_strict_schema_no_price_fields(client, admin_hq_headers):
    """
    STRICT GUARDRAIL:
    Memastikan skema store_inventory SANGAT RAMPING dan TIDAK menyimpan
    field harga/cost (base_price, average_cost, price, cost).
    HPP terpusat di master_products!
    """
    response = client.get("/api/inventory", headers=admin_hq_headers)
    assert response.status_code == 200
    items = response.get_json()["data"]

    forbidden_fields = ["base_price", "average_cost", "cost", "price", "hpp"]

    for item in items:
        # Field yang wajib ada
        assert "_id" in item
        assert "store_id" in item
        assert "product_id" in item
        assert "stock_qty" in item
        assert "is_quarantined" in item

        # Field yang DILARANG ada
        for field in forbidden_fields:
            assert field not in item, f"Field '{field}' dilarang ada di store_inventory!"
