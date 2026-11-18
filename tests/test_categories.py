import pytest


# ==============================================================
# 1. PENGUJIAN ROLE-BASED ACCESS CONTROL (RBAC) PADA KATEGORI
# ==============================================================

def test_akses_kategori_tanpa_token_ditolak_401(client):
    """Request tanpa token ditolak 401 Unauthorized"""
    response = client.get("/api/categories")
    assert response.status_code == 401


def test_akses_kategori_role_bukan_admin_hq_ditolak_403(client, sysadmin_headers, manager_headers, cashier_headers):
    """
    Aturan Ketat Blueprint:
    Kategori HANYA boleh diakses oleh ADMIN_HQ.
    SYS_ADMIN, MANAGER, dan CASHIER wajib ditolak 403 Forbidden.
    """
    # SYS_ADMIN ditolak
    res_sys = client.get("/api/categories", headers=sysadmin_headers)
    assert res_sys.status_code == 403

    # MANAGER ditolak
    res_mgr = client.get("/api/categories", headers=manager_headers)
    assert res_mgr.status_code == 403

    # CASHIER ditolak
    res_csh = client.get("/api/categories", headers=cashier_headers)
    assert res_csh.status_code == 403


# ==============================================================
# 2. PENGUJIAN OPERASI CRUD MASTER_CATEGORIES OLEH ADMIN_HQ
# ==============================================================

def test_admin_hq_sukses_melihat_daftar_kategori(client, admin_hq_headers):
    """ADMIN_HQ berhak melihat semua kategori"""
    response = client.get("/api/categories", headers=admin_hq_headers)
    assert response.status_code == 200

    data = response.get_json()
    assert data["status"] == "success"
    assert data["total"] == 2
    assert len(data["data"]) == 2


def test_admin_hq_sukses_membuat_kategori_baru(client, admin_hq_headers):
    """ADMIN_HQ dapat membuat kategori baru"""
    payload = {
        "_id": "CAT-SNK",
        "category_name": "Snack & Camilan"
    }
    response = client.post("/api/categories", json=payload, headers=admin_hq_headers)
    assert response.status_code == 201

    hasil = response.get_json()["data"]
    assert hasil["_id"] == "CAT-SNK"
    assert hasil["category_name"] == "Snack & Camilan"
    assert hasil["is_active"] is True


def test_gagal_buat_kategori_jika_nama_kosong(client, admin_hq_headers):
    payload = {
        "category_name": ""
    }
    response = client.post("/api/categories", json=payload, headers=admin_hq_headers)
    assert response.status_code == 400
    assert "category_name" in response.get_json()["error"]


def test_gagal_buat_kategori_jika_nama_duplikat(client, admin_hq_headers):
    payload = {
        "category_name": "Minuman"  # Sudah ada di fixture
    }
    response = client.post("/api/categories", json=payload, headers=admin_hq_headers)
    assert response.status_code == 409
    assert "sudah terdaftar" in response.get_json()["error"]


def test_admin_hq_sukses_melihat_detail_kategori(client, admin_hq_headers):
    response = client.get("/api/categories/CAT-MNM", headers=admin_hq_headers)
    assert response.status_code == 200

    data = response.get_json()["data"]
    assert data["_id"] == "CAT-MNM"
    assert data["category_name"] == "Minuman"


def test_melihat_detail_kategori_tidak_ditemukan_404(client, admin_hq_headers):
    response = client.get("/api/categories/CAT-UNKNOWN", headers=admin_hq_headers)
    assert response.status_code == 404
    assert "tidak ditemukan" in response.get_json()["error"]


def test_admin_hq_sukses_update_kategori(client, admin_hq_headers):
    payload = {
        "category_name": "Minuman Segar & Kopi"
    }
    response = client.put("/api/categories/CAT-MNM", json=payload, headers=admin_hq_headers)
    assert response.status_code == 200

    data = response.get_json()["data"]
    assert data["category_name"] == "Minuman Segar & Kopi"


def test_deaktivasi_kategori_dengan_konfirmasi(client, admin_hq_headers, fake_products):
    # 1. Gagal jika tanpa konfirmasi nama
    res_fail = client.delete("/api/categories/CAT-MKN", headers=admin_hq_headers)
    assert res_fail.status_code == 400
    assert "Konfirmasi wajib diisi" in res_fail.get_json()["error"]

    # 2. Gagal jika masih ada produk aktif di kategori tersebut
    payload = {"category_name": "Makanan"}
    res_has_prod = client.delete("/api/categories/CAT-MKN", json=payload, headers=admin_hq_headers)
    assert res_has_prod.status_code == 400
    assert "masih terdapat" in res_has_prod.get_json()["error"]

    # Nonaktifkan semua produk di kategori CAT-MKN
    for p in fake_products.docs:
        if p.get("category_id") == "CAT-MKN":
            p["is_active"] = False

    # 3. Sukses jika nama cocok dan tidak ada lagi produk aktif
    res_ok = client.delete("/api/categories/CAT-MKN", json=payload, headers=admin_hq_headers)
    assert res_ok.status_code == 200
    assert "berhasil dinonaktifkan" in res_ok.get_json()["message"]

    # Cek detail: is_active menjadi False
    res_detail = client.get("/api/categories/CAT-MKN", headers=admin_hq_headers)
    assert res_detail.status_code == 200
    assert res_detail.get_json()["data"]["is_active"] is False

    # 4. Uji Pengaktifan Kembali Kategori (Re-activate)
    res_act = client.post("/api/categories/CAT-MKN/activate", headers=admin_hq_headers)
    assert res_act.status_code == 200
    assert "berhasil diaktifkan kembali" in res_act.get_json()["message"]

    # Cek detail: is_active kembali menjadi True
    res_detail2 = client.get("/api/categories/CAT-MKN", headers=admin_hq_headers)
    assert res_detail2.status_code == 200
    assert res_detail2.get_json()["data"]["is_active"] is True


# ==============================================================
# 3. PENGUJIAN KEAMANAN NOSQL & DATA RAW ASLI (UNALTERED)
# ==============================================================

def test_kategori_kebal_nosql_injection(client, admin_hq_headers):
    payload = {
        "category_name": {"$gt": ""}
    }
    response = client.post("/api/categories", json=payload, headers=admin_hq_headers)
    assert response.status_code == 400
    assert "wajib diisi dengan teks valid" in response.get_json()["error"]


def test_kategori_simpan_raw_data_asli(client, admin_hq_headers):
    payload = {
        "_id": "CAT-RAW",
        "category_name": "Makanan & Minuman <Fresh>"
    }
    response = client.post("/api/categories", json=payload, headers=admin_hq_headers)
    assert response.status_code == 201

    data = response.get_json()["data"]
    assert data["category_name"] == "Makanan & Minuman <Fresh>"
