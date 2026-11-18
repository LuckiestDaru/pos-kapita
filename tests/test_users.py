import pytest
from werkzeug.security import check_password_hash
from services import user_service


# ==============================================================
# 1. PENGUJIAN ROLE-BASED ACCESS CONTROL (RBAC) PADA MASTER_USERS
# ==============================================================

def test_akses_users_tanpa_token_ditolak_401(client):
    """Request tanpa token ditolak 401 Unauthorized"""
    response = client.get("/api/users")
    assert response.status_code == 401


def test_akses_users_role_admin_hq_ditolak_403(client, admin_hq_headers):
    """ADMIN_HQ dilarang mengelola pengguna (Blueprint Bagian 2)"""
    response = client.get("/api/users", headers=admin_hq_headers)
    assert response.status_code == 403
    assert "Akses Ditolak!" in response.get_json()["message"]


def test_akses_users_role_manager_ditolak_403(client, manager_headers):
    """MANAGER dilarang mengelola pengguna"""
    response = client.get("/api/users", headers=manager_headers)
    assert response.status_code == 403
    assert "Akses Ditolak!" in response.get_json()["message"]


def test_akses_users_role_cashier_ditolak_403(client, cashier_headers):
    """CASHIER dilarang mengelola pengguna"""
    response = client.get("/api/users", headers=cashier_headers)
    assert response.status_code == 403
    assert "Akses Ditolak!" in response.get_json()["message"]


# ==============================================================
# 2. PENGUJIAN OPERASI CRUD & VALIDASI BISNIS MASTER_USERS
# ==============================================================

def test_sysadmin_sukses_melihat_daftar_pengguna(client, sysadmin_headers):
    """SYS_ADMIN dapat melihat semua user (lengkap dengan is_active), tanpa membocorkan password_hash"""
    response = client.get("/api/users", headers=sysadmin_headers)
    assert response.status_code == 200

    data = response.get_json()
    assert data["status"] == "success"
    assert data["total"] == 4

    # Verifikasi keamanan: password_hash tidak boleh bocor ke client
    for user in data["data"]:
        assert "password_hash" not in user


def test_sysadmin_sukses_membuat_user_pusat_admin_hq(client, sysadmin_headers):
    """
    Blueprint Bagian 2 & 3.2:
    User tingkat pusat (SYS_ADMIN / ADMIN_HQ) WAJIB memiliki store_id = None.
    """
    payload = {
        "_id": "USR-8002",
        "username": "admin_audit",
        "password": "password123",
        "full_name": "Auditor Pusat",
        "role": "ADMIN_PRODUK",
        "store_id": None
    }
    response = client.post("/api/users", json=payload, headers=sysadmin_headers)
    assert response.status_code == 201

    data = response.get_json()["data"]
    assert data["username"] == "admin_audit"
    assert data["role"] == "ADMIN_PRODUK"
    assert data["store_id"] is None
    assert "password_hash" not in data


def test_sysadmin_sukses_membuat_user_pusat_admin_produk(client, sysadmin_headers):
    """
    Validasi pembuatan user pusat resmi role ADMIN_PRODUK (store_id = None).
    """
    payload = {
        "_id": "USR-8005",
        "username": "admin_produk_jaya",
        "password": "password123",
        "full_name": "Admin Produk Jaya",
        "role": "ADMIN_PRODUK",
        "store_id": None
    }
    response = client.post("/api/users", json=payload, headers=sysadmin_headers)
    assert response.status_code == 201

    data = response.get_json()["data"]
    assert data["username"] == "admin_produk_jaya"
    assert data["role"] == "ADMIN_PRODUK"
    assert data["store_id"] is None


def test_gagal_buat_user_pusat_jika_diberi_store_id(client, sysadmin_headers):
    """
    Blueprint Rule: SYS_ADMIN dan ADMIN_HQ tidak boleh diikat ke cabang (store_id harus null).
    """
    payload = {
        "username": "hq_nyasar",
        "password": "password123",
        "role": "ADMIN_PRODUK",
        "store_id": "STR-JKT-001"  # Ini melanggar aturan blueprint!
    }
    response = client.post("/api/users", json=payload, headers=sysadmin_headers)
    assert response.status_code == 400
    assert "tingkat pusat" in response.get_json()["error"]


def test_sysadmin_sukses_membuat_user_kasir_cabang(client, sysadmin_headers):
    """
    Blueprint Rule: Kasir (CASHIER) wajib terikat ke store_id yang valid di master_stores.
    """
    payload = {
        "_id": "USR-1003",
        "username": "kasir_siti",
        "password": "kasir123password",
        "full_name": "Siti Aminah",
        "role": "KASIR",
        "store_id": "STR-JKT-001"
    }
    response = client.post("/api/users", json=payload, headers=sysadmin_headers)
    assert response.status_code == 201

    data = response.get_json()["data"]
    assert data["username"] == "kasir_siti"
    assert data["store_id"] == "STR-JKT-001"

    # Verifikasi langsung ke database: password harus tersimpan dalam bentuk hash
    raw_user = user_service.master_users.find_one({"_id": "USR-1003"})
    assert raw_user is not None
    assert raw_user["password_hash"] != "kasir123password"
    assert check_password_hash(raw_user["password_hash"], "kasir123password") is True


def test_gagal_buat_user_kasir_tanpa_store_id(client, sysadmin_headers):
    """Role CASHIER wajib punya store_id"""
    payload = {
        "username": "kasir_tanpa_toko",
        "password": "password123",
        "role": "KASIR",
        "store_id": None
    }
    response = client.post("/api/users", json=payload, headers=sysadmin_headers)
    assert response.status_code == 400
    assert "store_id wajib diisi" in response.get_json()["error"]


def test_gagal_buat_user_kasir_dengan_store_id_fiktif(client, sysadmin_headers):
    """store_id cabang harus terdaftar dan aktif di master_stores"""
    payload = {
        "username": "kasir_hantu",
        "password": "password123",
        "role": "KASIR",
        "store_id": "STR-GHO-999"  # Toko fiktif
    }
    response = client.post("/api/users", json=payload, headers=sysadmin_headers)
    assert response.status_code == 400
    assert "tidak ditemukan" in response.get_json()["error"]


def test_gagal_buat_user_dengan_username_duplikat(client, sysadmin_headers):
    """Username wajib unik"""
    payload = {
        "username": "kasir",  # Sudah ada di fixture
        "password": "password123",
        "role": "KASIR",
        "store_id": "STR-JKT-001"
    }
    response = client.post("/api/users", json=payload, headers=sysadmin_headers)
    assert response.status_code == 409
    assert "sudah digunakan" in response.get_json()["error"]


def test_sysadmin_sukses_melihat_detail_user(client, sysadmin_headers):
    """Melihat detail 1 user tanpa membocorkan hash password"""
    response = client.get("/api/users/USR-1002", headers=sysadmin_headers)
    assert response.status_code == 200

    data = response.get_json()["data"]
    assert data["_id"] == "USR-1002"
    assert data["username"] == "kasir"
    assert "password_hash" not in data


def test_sysadmin_sukses_update_data_user(client, sysadmin_headers):
    """Update nama lengkap dan password user"""
    payload = {
        "full_name": "Budi Santoso S.Kom",
        "password": "newpassword123"
    }
    response = client.put("/api/users/USR-1002", json=payload, headers=sysadmin_headers)
    assert response.status_code == 200

    data = response.get_json()["data"]
    assert data["full_name"] == "Budi Santoso S.Kom"

    # Verifikasi password baru terhash dengan benar
    raw_user = user_service.master_users.find_one({"_id": "USR-1002"})
    assert check_password_hash(raw_user["password_hash"], "newpassword123") is True


# ==============================================================
# 3. PENGUJIAN DEAKTIVASI USER DENGAN KONFIRMASI USERNAME
# ==============================================================

def test_gagal_menonaktifkan_user_tanpa_konfirmasi_username(client, sysadmin_headers):
    """Menonaktifkan user tanpa mengisi username harus ditolak 400"""
    response = client.delete("/api/users/USR-1002", headers=sysadmin_headers)
    assert response.status_code == 400
    assert "Konfirmasi wajib diisi" in response.get_json()["error"]


def test_gagal_menonaktifkan_user_jika_konfirmasi_username_salah(client, sysadmin_headers):
    """Menonaktifkan user dengan username yang salah harus ditolak 400"""
    payload = {"username": "username_salah_ketik"}
    response = client.delete("/api/users/USR-1002", json=payload, headers=sysadmin_headers)
    assert response.status_code == 400
    assert "tidak cocok" in response.get_json()["error"]


def test_sukses_menonaktifkan_user_dengan_konfirmasi_username_cocok(client, sysadmin_headers):
    """
    Jika username konfirmasi cocok persis ('kasir'),
    akun berhasil dinonaktifkan (is_active = False).
    """
    payload = {"username": "kasir"}
    response = client.delete("/api/users/USR-1002", json=payload, headers=sysadmin_headers)
    assert response.status_code == 200
    assert "berhasil dinonaktifkan" in response.get_json()["message"]

    # User tetap ada di list get all (agar Webix bisa menampilkan & memfilter), tetapi is_active = False
    res_list = client.get("/api/users", headers=sysadmin_headers)
    user_budi = None
    for item in res_list.get_json()["data"]:
        if item["username"] == "kasir":
            user_budi = item
            break
    assert user_budi is not None
    assert user_budi["is_active"] is False

    # Namun fisiknya masih ada saat dicek langsung dengan is_active: False
    raw_user = user_service.master_users.find_one({"_id": "USR-1002"})
    assert raw_user is not None
    assert raw_user["is_active"] is False


# ==============================================================
# 4. PENGUJIAN KEAMANAN NOSQL & DATA RAW ASLI (UNALTERED)
# ==============================================================

def test_user_kebal_nosql_injection(client, sysadmin_headers):
    """
    Attacker mencoba menyuntikkan query operator {"$gt": ""} sebagai username.
    Sistem harus menolak dengan 400 Bad Request.
    """
    payload = {
        "username": {"$gt": ""},
        "password": "password123",
        "role": "ADMIN_PRODUK"
    }
    response = client.post("/api/users", json=payload, headers=sysadmin_headers)
    assert response.status_code == 400
    assert "wajib diisi dengan teks valid" in response.get_json()["error"]


def test_user_menyimpan_data_raw_asli_tanpa_rusak_html(client, sysadmin_headers):
    """
    Memastikan nama user dengan karakter khusus (' & < >) disimpan apa adanya (raw).
    """
    payload = {
        "username": "user_raw_test",
        "password": "password123",
        "full_name": "Budi & Rekan (O'Connor) <Senior>",
        "role": "ADMIN_PRODUK"
    }
    response = client.post("/api/users", json=payload, headers=sysadmin_headers)
    assert response.status_code == 201

    data = response.get_json()["data"]
    # Karakter asli tidak diubah menjadi entity HTML
    assert data["full_name"] == "Budi & Rekan (O'Connor) <Senior>"


# ==============================================================
# 5. PENGUJIAN PROTEKSI AKUN SYS_ADMIN & PEMBATASAN ROLE
# ==============================================================

def test_sysadmin_gagal_buat_user_role_sysadmin(client, sysadmin_headers):
    """Sys Admin dilarang membuat akun dengan role SYS_ADMIN"""
    payload = {
        "username": "sysadmin_baru",
        "password": "password123",
        "role": "SYS_ADMIN"
    }
    response = client.post("/api/users", json=payload, headers=sysadmin_headers)
    assert response.status_code == 400
    assert "tidak dapat membuat akun dengan role SYS_ADMIN" in response.get_json()["error"]


def test_sysadmin_gagal_edit_akun_sysadmin_sendiri(client, sysadmin_headers):
    """Sys Admin dilarang mengedit akun diri sendiri (USR-9001)"""
    payload = {
        "full_name": "SysAdmin Diedit"
    }
    response = client.put("/api/users/USR-9001", json=payload, headers=sysadmin_headers)
    assert response.status_code == 403
    assert "tidak dapat mengedit akun" in response.get_json()["error"]


def test_sysadmin_gagal_menonaktifkan_akun_sysadmin_sendiri(client, sysadmin_headers):
    """Sys Admin dilarang menonaktifkan akun diri sendiri (USR-9001)"""
    payload = {
        "username": "sysadmin"
    }
    response = client.delete("/api/users/USR-9001", json=payload, headers=sysadmin_headers)
    assert response.status_code == 403
    assert "tidak dapat menonaktifkan akun" in response.get_json()["error"]
