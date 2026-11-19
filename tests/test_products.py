import pytest


# ==============================================================
# 1. PENGUJIAN ROLE-BASED ACCESS CONTROL (RBAC) PADA PRODUK
# ==============================================================

def test_akses_produk_tanpa_token_ditolak_401(client):
    response = client.get("/api/products")
    assert response.status_code == 401


def test_akses_produk_role_bukan_admin_hq_ditolak_403(client, sysadmin_headers, manager_headers, cashier_headers):
    """Produk katalog pusat HANYA boleh diakses oleh ADMIN_HQ"""
    # SYS_ADMIN ditolak
    res_sys = client.get("/api/products", headers=sysadmin_headers)
    assert res_sys.status_code == 403

    # MANAGER ditolak
    res_mgr = client.get("/api/products", headers=manager_headers)
    assert res_mgr.status_code == 403

    # CASHIER ditolak
    res_csh = client.get("/api/products", headers=cashier_headers)
    assert res_csh.status_code == 403


# ==============================================================
# 2. PENGUJIAN OPERASI CRUD MASTER_PRODUCTS OLEH ADMIN_HQ
# ==============================================================

def test_admin_hq_sukses_melihat_daftar_produk(client, admin_hq_headers):
    response = client.get("/api/products", headers=admin_hq_headers)
    assert response.status_code == 200

    data = response.get_json()
    assert data["status"] == "success"
    assert data["total"] >= 2
    assert len(data["data"]) == data["total"]


def test_admin_hq_sukses_membuat_produk_baru(client, admin_hq_headers):
    """
    Skema master_products sesuai Blueprint:
    _id, category_id, product_name, base_price, average_cost, is_active
    """
    payload = {
        "_id": "PROD-TEH-002",
        "category_id": "CAT-MNM",
        "product_name": "Teh Manis Dingin",
        "base_price": 8000.0,
        "average_cost": 3000.0
    }
    response = client.post("/api/products", json=payload, headers=admin_hq_headers)
    assert response.status_code == 201

    data = response.get_json()["data"]
    assert data["_id"] == "PROD-TEH-002"
    assert data["product_name"] == "Teh Manis Dingin"
    assert data["category_id"] == "CAT-MNM"
    assert data["base_price"] == 8000.0
    assert data["average_cost"] == 3000.0
    assert data["is_active"] is True


def test_gagal_buat_produk_jika_kategori_tidak_ada(client, admin_hq_headers):
    payload = {
        "category_id": "CAT-FIKTIF-999",
        "product_name": "Produk Kategori Palsu",
        "base_price": 10000.0,
        "average_cost": 5000.0
    }
    response = client.post("/api/products", json=payload, headers=admin_hq_headers)
    assert response.status_code == 400
    assert "tidak ditemukan" in response.get_json()["error"]


def test_gagal_buat_produk_jika_id_duplikat(client, admin_hq_headers):
    payload = {
        "_id": "PROD-KOP-001",  # ID sudah ada di fixture
        "category_id": "CAT-MNM",
        "product_name": "Kopi Lain",
        "base_price": 20000.0,
        "average_cost": 9000.0
    }
    response = client.post("/api/products", json=payload, headers=admin_hq_headers)
    assert response.status_code == 409
    assert "sudah terdaftar" in response.get_json()["error"]


def test_gagal_buat_produk_jika_harga_negatif(client, admin_hq_headers):
    payload = {
        "category_id": "CAT-MNM",
        "product_name": "Kopi Minus",
        "base_price": -5000.0,
        "average_cost": 2000.0
    }
    response = client.post("/api/products", json=payload, headers=admin_hq_headers)
    assert response.status_code == 400
    assert "base_price" in response.get_json()["error"]


def test_admin_hq_sukses_melihat_detail_produk(client, admin_hq_headers):
    response = client.get("/api/products/PROD-KOP-001", headers=admin_hq_headers)
    assert response.status_code == 200

    data = response.get_json()["data"]
    assert data["_id"] == "PROD-KOP-001"
    assert data["product_name"] == "Kopi Susu Gula Aren"
    assert data["base_price"] == 18000.0
    assert data["average_cost"] == 8000.0


def test_admin_hq_sukses_update_produk(client, admin_hq_headers):
    payload = {
        "base_price": 19000.0,
        "average_cost": 8500.0
    }
    response = client.put("/api/products/PROD-KOP-001", json=payload, headers=admin_hq_headers)
    assert response.status_code == 200

    data = response.get_json()["data"]
    assert data["base_price"] == 19000.0
    assert data["average_cost"] == 8500.0


def test_deaktivasi_produk_dengan_konfirmasi(client, admin_hq_headers):
    # 1. Gagal jika konfirmasi salah
    payload_wrong = {"product_name": "Salah Nama"}
    res_fail = client.delete("/api/products/PROD-ROT-001", json=payload_wrong, headers=admin_hq_headers)
    assert res_fail.status_code == 400
    assert "tidak cocok" in res_fail.get_json()["error"]

    # 2. Sukses jika nama cocok
    payload_ok = {"product_name": "Roti Coklat Keju"}
    res_ok = client.delete("/api/products/PROD-ROT-001", json=payload_ok, headers=admin_hq_headers)
    assert res_ok.status_code == 200
    assert "berhasil dinonaktifkan" in res_ok.get_json()["message"]

    # Cek status is_active: False
    res_detail = client.get("/api/products/PROD-ROT-001", headers=admin_hq_headers)
    assert res_detail.status_code == 200
    assert res_detail.get_json()["data"]["is_active"] is False


def test_aktivasi_produk_kembali(client, admin_hq_headers):
    # Deaktivasi dulu
    payload_ok = {"product_name": "Roti Coklat Keju"}
    client.delete("/api/products/PROD-ROT-001", json=payload_ok, headers=admin_hq_headers)
    res_detail = client.get("/api/products/PROD-ROT-001", headers=admin_hq_headers)
    assert res_detail.get_json()["data"]["is_active"] is False

    # Aktifkan kembali
    res_act = client.post("/api/products/PROD-ROT-001/activate", headers=admin_hq_headers)
    assert res_act.status_code == 200
    assert "berhasil diaktifkan kembali" in res_act.get_json()["message"]

    # Cek is_active sudah True
    res_detail_after = client.get("/api/products/PROD-ROT-001", headers=admin_hq_headers)
    assert res_detail_after.get_json()["data"]["is_active"] is True


# ==============================================================
# 3. PENGUJIAN KEAMANAN NOSQL & DATA RAW ASLI (UNALTERED)
# ==============================================================

def test_produk_kebal_nosql_injection(client, admin_hq_headers):
    payload = {
        "category_id": "CAT-MNM",
        "product_name": {"$gt": ""},
        "base_price": 10000.0,
        "average_cost": 5000.0
    }
    response = client.post("/api/products", json=payload, headers=admin_hq_headers)
    assert response.status_code == 400
    assert "wajib diisi dengan teks valid" in response.get_json()["error"]


def test_produk_simpan_raw_data_asli(client, admin_hq_headers):
    payload = {
        "_id": "PROD-RAW-001",
        "category_id": "CAT-MNM",
        "product_name": "Kopi & Cincau <Spesial>",
        "base_price": 17500.0,
        "average_cost": 7500.0
    }
    response = client.post("/api/products", json=payload, headers=admin_hq_headers)
    assert response.status_code == 201

    data = response.get_json()["data"]
    assert data["product_name"] == "Kopi & Cincau <Spesial>"
