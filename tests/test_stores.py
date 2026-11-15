import pytest


# ==============================================================
# 1. PENGUJIAN ROLE-BASED ACCESS CONTROL (RBAC) PADA MASTER_STORES
# ==============================================================

def test_akses_stores_tanpa_token_ditolak_401(client):
    """Memastikan request tanpa Authorization Header ditolak 401 Unauthorized"""
    response = client.get("/api/stores")
    assert response.status_code == 401


def test_akses_stores_role_admin_hq_ditolak_403(client, admin_hq_headers):
    """ADMIN_HQ dilarang mengelola toko (Blueprint Bagian 2)"""
    response = client.get("/api/stores", headers=admin_hq_headers)
    assert response.status_code == 403
    assert "Akses Ditolak!" in response.get_json()["message"]


def test_akses_stores_role_manager_ditolak_403(client, manager_headers):
    """MANAGER dilarang mengelola toko"""
    response = client.get("/api/stores", headers=manager_headers)
    assert response.status_code == 403
    assert "Akses Ditolak!" in response.get_json()["message"]


def test_akses_stores_role_cashier_ditolak_403(client, cashier_headers):
    """CASHIER dilarang mengelola toko"""
    response = client.get("/api/stores", headers=cashier_headers)
    assert response.status_code == 403
    assert "Akses Ditolak!" in response.get_json()["message"]


# ==============================================================
# 2. PENGUJIAN OPERASI CRUD MASTER_STORES OLEH SYS_ADMIN
# ==============================================================

def test_sysadmin_sukses_melihat_daftar_toko(client, sysadmin_headers):
    """SYS_ADMIN berhak melihat semua toko (lengkap dengan is_active)"""
    response = client.get("/api/stores", headers=sysadmin_headers)
    assert response.status_code == 200

    data = response.get_json()
    assert data["status"] == "success"
    assert data["total"] == 2
    assert len(data["data"]) == 2


def test_sysadmin_sukses_membuat_toko_baru(client, sysadmin_headers):
    """SYS_ADMIN dapat membuat cabang baru sesuai skema Blueprint Bagian 3.1"""
    payload = {
        "_id": "STR-BDG-001",
        "store_name": "Cabang Bandung Dago",
        "address": "Jl. Ir. H. Juanda No. 10, Bandung",
        "city": "Bandung",
        "phone_number": "022-2501234",
        "receipt_config": {
            "header": "TOKO RITEL KITA - BANDUNG",
            "footer": "Hatur nuhun parantos balanja."
        }
    }
    response = client.post("/api/stores", json=payload, headers=sysadmin_headers)
    assert response.status_code == 201

    hasil = response.get_json()
    assert hasil["status"] == "success"
    assert hasil["data"]["_id"] == "STR-BDG-001"
    assert hasil["data"]["store_name"] == "Cabang Bandung Dago"
    assert hasil["data"]["is_active"] is True


def test_gagal_membuat_toko_jika_nama_toko_kosong(client, sysadmin_headers):
    """Validasi: store_name wajib diisi"""
    payload = {
        "_id": "STR-TEST-99",
        "store_name": ""
    }
    response = client.post("/api/stores", json=payload, headers=sysadmin_headers)
    assert response.status_code == 400
    assert "Nama toko (store_name) wajib diisi" in response.get_json()["error"]


def test_gagal_membuat_toko_jika_id_sudah_ada(client, sysadmin_headers):
    """Validasi: duplikasi _id harus ditolak dengan kode 409 Conflict"""
    payload = {
        "_id": "STR-JKT-001",  # ID sudah ada di mock fixture
        "store_name": "Cabang Sudirman Duplikat"
    }
    response = client.post("/api/stores", json=payload, headers=sysadmin_headers)
    assert response.status_code == 409
    assert "sudah terdaftar" in response.get_json()["error"]


def test_sysadmin_sukses_melihat_detail_toko_by_id(client, sysadmin_headers):
    """SYS_ADMIN dapat melihat detail 1 toko"""
    response = client.get("/api/stores/STR-JKT-001", headers=sysadmin_headers)
    assert response.status_code == 200

    data = response.get_json()["data"]
    assert data["_id"] == "STR-JKT-001"
    assert data["store_name"] == "Cabang Sudirman"


def test_melihat_detail_toko_tidak_ditemukan_404(client, sysadmin_headers):
    """Mencari toko yang tidak terdaftar menghasilkan 404 Not Found"""
    response = client.get("/api/stores/STR-UNKNOWN", headers=sysadmin_headers)
    assert response.status_code == 404
    assert "tidak ditemukan" in response.get_json()["error"]


def test_sysadmin_sukses_update_data_toko(client, sysadmin_headers):
    """SYS_ADMIN dapat memperbarui data toko"""
    payload = {
        "store_name": "Cabang Sudirman Renovasi",
        "phone_number": "021-9998888"
    }
    response = client.put("/api/stores/STR-JKT-001", json=payload, headers=sysadmin_headers)
    assert response.status_code == 200

    data = response.get_json()["data"]
    assert data["store_name"] == "Cabang Sudirman Renovasi"
    assert data["phone_number"] == "021-9998888"


# ==============================================================
# 3. PENGUJIAN DEAKTIVASI TOKO DENGAN KONFIRMASI NAMA LENGKAP
# ==============================================================

def test_gagal_menonaktifkan_toko_tanpa_konfirmasi_nama(client, sysadmin_headers):
    """Menonaktifkan toko tanpa mengisi nama toko harus ditolak 400"""
    response = client.delete("/api/stores/STR-BYL-001", headers=sysadmin_headers)
    assert response.status_code == 400
    assert "Konfirmasi wajib diisi" in response.get_json()["error"]


def test_gagal_menonaktifkan_toko_jika_konfirmasi_nama_salah(client, sysadmin_headers):
    """Menonaktifkan toko dengan nama yang salah harus ditolak 400"""
    payload = {"store_name": "Nama Toko Asal Asalan"}
    response = client.delete("/api/stores/STR-BYL-001", json=payload, headers=sysadmin_headers)
    assert response.status_code == 400
    assert "tidak cocok" in response.get_json()["error"]


def test_sukses_menonaktifkan_toko_dengan_konfirmasi_nama_cocok(client, sysadmin_headers):
    """
    Jika nama toko konfirmasi cocok persis ('Cabang Boyolali'),
    toko berhasil dinonaktifkan (is_active = False).
    """
    payload = {"store_name": "Cabang Boyolali"}
    response = client.delete("/api/stores/STR-BYL-001", json=payload, headers=sysadmin_headers)
    assert response.status_code == 200
    assert "berhasil dinonaktifkan" in response.get_json()["message"]

    # Toko tetap ada di daftar get all (agar Webix bisa menampilkan & memfilter), tetapi is_active = False
    res_list = client.get("/api/stores", headers=sysadmin_headers)
    toko_byl = None
    for item in res_list.get_json()["data"]:
        if item["_id"] == "STR-BYL-001":
            toko_byl = item
            break
    assert toko_byl is not None
    assert toko_byl["is_active"] is False

    # Data detail juga menunjukkan is_active: False
    res_detail = client.get("/api/stores/STR-BYL-001", headers=sysadmin_headers)
    assert res_detail.status_code == 200
    assert res_detail.get_json()["data"]["is_active"] is False


# ==============================================================
# 4. PENGUJIAN KEAMANAN NOSQL & DATA RAW ASLI (UNALTERED)
# ==============================================================

def test_store_kebal_nosql_injection(client, sysadmin_headers):
    """
    Attacker mencoba mengirim query operator {"$gt": ""} sebagai nama toko.
    Sistem harus menolak karena input bukan tipe data string.
    """
    payload = {
        "store_name": {"$gt": ""}
    }
    response = client.post("/api/stores", json=payload, headers=sysadmin_headers)
    assert response.status_code == 400
    assert "wajib diisi dengan teks valid" in response.get_json()["error"]


def test_store_menyimpan_data_raw_asli_tanpa_rusak_html(client, sysadmin_headers):
    """
    Memastikan backend menyimpan data murni (raw) apa adanya:
    Karakter seperti '&' atau '<' tidak boleh dirusak menjadi entity HTML (&amp; / &lt;)
    agar tidak merusak cetakan printer struk kasir atau query database.
    """
    payload = {
        "_id": "STR-RAW-001",
        "store_name": "Toko Roti & Kopi <Cabang 1>",
        "receipt_config": {
            "header": "TOKO & KAFE KITA",
            "footer": "Harga promo < 50rb"
        }
    }
    response = client.post("/api/stores", json=payload, headers=sysadmin_headers)
    assert response.status_code == 201

    data = response.get_json()["data"]
    # Data tersimpan asli (raw), spasi terpotong rapi, tidak ada &amp; atau &lt;
    assert data["store_name"] == "Toko Roti & Kopi <Cabang 1>"
    assert data["receipt_config"]["header"] == "TOKO & KAFE KITA"
    assert data["receipt_config"]["footer"] == "Harga promo < 50rb"
