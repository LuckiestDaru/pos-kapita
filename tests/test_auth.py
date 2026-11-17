import pytest
from services import auth_service


# ==============================================================
# 1. PENGUJIAN LOGIKA AUTENTIKASI SERVICE (SERVICES/AUTH_SERVICE)
# ==============================================================

def test_sukses_login_sebagai_sysadmin_dan_store_id_harus_kosong(client):
    result = auth_service.authenticate_user("sysadmin", "admin123")
    assert result is not None
    assert result["role"] == "SYS_ADMIN"
    assert result["store_id"] is None


def test_sukses_login_sebagai_admin_produk_dan_store_id_harus_kosong(client):
    result = auth_service.authenticate_user("adminproduk", "adminproduk123")
    assert result is not None
    assert result["role"] == "ADMIN_PRODUK"
    assert result["store_id"] is None


def test_sukses_login_sebagai_manager_dan_harus_terikat_ke_cabang_jkt(client):
    result = auth_service.authenticate_user("manager", "manager123")
    assert result is not None
    assert result["role"] == "MANAGER"
    assert result["store_id"] == "STR-JKT-001"


def test_sukses_login_sebagai_kasir_dan_harus_terikat_ke_cabang_jkt(client):
    result = auth_service.authenticate_user("kasir", "kasir123")
    assert result is not None
    assert result["username"] == "kasir"
    assert result["role"] == "KASIR"
    assert result["store_id"] == "STR-JKT-001"


def test_gagal_login_karena_input_password_salah(client):
    result = auth_service.authenticate_user("kasir", "password_salah")
    assert result is None


def test_gagal_login_karena_username_tidak_ditemukan_di_database(client):
    result = auth_service.authenticate_user("hacker", "admin123")
    assert result is None


def test_gagal_login_karena_status_akun_user_sedang_tidak_aktif(client):
    # Matikan akun kasir
    auth_service.master_users.update_one(
        {"username": "kasir"},
        {"$set": {"is_active": False}}
    )

    result = auth_service.authenticate_user("kasir", "kasir123")
    assert result is None


def test_login_kebal_nosql_injection(client):
    """
    Simulasi serangan NoSQL Injection:
    Attacker mencoba menyusupkan operator $ne (not equal) agar query mencari user apa saja.
    Sistem wajib menolak karena input bukan string murni.
    """
    payload_nosql = {
        "username": {"$ne": None},
        "password": {"$ne": None}
    }
    response = client.post("/api/auth/login", json=payload_nosql)
    assert response.status_code == 401
    assert "salah" in response.get_json()["message"]


# ==============================================================
# 2. PENGUJIAN REST API AUTENTIKASI (/API/AUTH/LOGIN & PROFILE)
# ==============================================================

def test_api_login_sukses_menghasilkan_access_token_jwt(client):
    payload = {
        "username": "sysadmin",
        "password": "admin123"
    }
    response = client.post("/api/auth/login", json=payload)
    assert response.status_code == 200

    data = response.get_json()
    assert "access_token" in data
    assert data["user"]["role"] == "SYS_ADMIN"


def test_api_login_gagal_jika_kredensial_salah(client):
    payload = {
        "username": "sysadmin",
        "password": "wrong_password"
    }
    response = client.post("/api/auth/login", json=payload)
    assert response.status_code == 401
    assert "salah" in response.get_json()["message"]


def test_api_profile_dapat_dibaca_dengan_token(client, sysadmin_headers):
    response = client.get("/api/auth/profile", headers=sysadmin_headers)
    assert response.status_code == 200

    data = response.get_json()
    assert data["message"] == "Token valid"
    assert data["user"]["role"] == "SYS_ADMIN"


# ==============================================================
# 3. PENGUJIAN STATIC FILE & AUTH FRONTEND SERVING
# ==============================================================

def test_halaman_login_html_dapat_diakses(client):
    response = client.get("/login.html")
    assert response.status_code == 200
    assert b"TERMINAL OTENTIKASI POS" in response.data
    assert b"webix" in response.data
    assert response.headers.get("Access-Control-Allow-Origin") == "*"


def test_halaman_pos_cashier_html_dapat_diakses(client):
    response = client.get("/pos_cashier.html")
    assert response.status_code == 200
    assert b"TERMINAL KASIR POS" in response.data
    assert b"checkAuthGuard" in response.data
    assert b"pos_token" in response.data


def test_halaman_admin_dashboard_html_dapat_diakses(client):
    response = client.get("/admin_dashboard.html")
    assert response.status_code == 200
    assert b"PANEL ADMINISTRATOR PUSAT POS" in response.data


def test_halaman_manager_dashboard_html_dapat_diakses(client):
    response = client.get("/manager_dashboard.html")
    assert response.status_code == 200
    assert b"DASHBOARD MANAGER TOKO" in response.data


def test_halaman_manager_panel_html_dapat_diakses(client):
    response = client.get("/manager_panel.html")
    assert response.status_code == 200
    assert b"PANEL MANAGER CABANG" in response.data


def test_halaman_sys_admin_html_dapat_diakses(client):
    response = client.get("/sys_admin.html")
    assert response.status_code == 200
    assert b"DASHBOARD SYSTEM ADMIN" in response.data

