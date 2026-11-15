import pytest
from werkzeug.security import generate_password_hash
from services import auth_service

# 1. Simulasi Collection MongoDB yang menampung banyak user
class FakeCollection:
    def __init__(self, users):
        self.users = users

    def find_one(self, query):
        username = query.get("username")
        for user in self.users:
            if user["username"] == username:
                return user.copy() 
        return None

# 2. Fixture berisi data persis seperti seeder terbaru v3.0
@pytest.fixture
def mock_db_users():
    return [
        {
            "_id": "USR-9001",
            "username": "sysadmin",
            "password_hash": generate_password_hash("admin123"),
            "full_name": "System Administrator",
            "role": "SYS_ADMIN",
            "store_id": None,
            "is_active": True
        },
        {
            "_id": "USR-8000",
            "username": "admin_hq",
            "password_hash": generate_password_hash("adminhq123"),
            "full_name": "Admin Pusat (HQ)",
            "role": "ADMIN_HQ",
            "store_id": None,
            "is_active": True
        },
        {
            "_id": "USR-8001",
            "username": "manager",
            "password_hash": generate_password_hash("manager123"),
            "full_name": "Andi Manager",
            "role": "MANAGER",
            "store_id": "STR-JKT-001",
            "is_active": True
        },
        {
            "_id": "USR-1002",
            "username": "kasir",
            "password_hash": generate_password_hash("kasir123"),
            "full_name": "Budi Santoso",
            "role": "CASHIER",
            "store_id": "STR-JKT-001",
            "is_active": True
        }
    ]

@pytest.fixture(autouse=True)
def setup_mock_db(monkeypatch, mock_db_users):
    fake_db = FakeCollection(mock_db_users)
    monkeypatch.setattr(auth_service, "master_users", fake_db)

# ==================== SKENARIO POSITIF (SUKSES) ====================

def test_sukses_login_sebagai_sysadmin_dan_store_id_harus_kosong():
    result = auth_service.authenticate_user("sysadmin", "admin123")
    assert result is not None
    assert result["role"] == "SYS_ADMIN"
    assert result["store_id"] is None

def test_sukses_login_sebagai_admin_hq_dan_store_id_harus_kosong():
    result = auth_service.authenticate_user("admin_hq", "adminhq123")
    assert result is not None
    assert result["role"] == "ADMIN_HQ"
    assert result["store_id"] is None

def test_sukses_login_sebagai_manager_dan_harus_terikat_ke_cabang_jkt():
    result = auth_service.authenticate_user("manager", "manager123")
    assert result is not None
    assert result["role"] == "MANAGER"
    assert result["store_id"] == "STR-JKT-001"

def test_sukses_login_sebagai_kasir_dan_harus_terikat_ke_cabang_jkt():
    result = auth_service.authenticate_user("kasir", "kasir123")
    assert result is not None
    assert result["username"] == "kasir"
    assert result["role"] == "CASHIER"
    assert result["store_id"] == "STR-JKT-001"

# ==================== SKENARIO NEGATIF (GAGAL) ====================

def test_gagal_login_karena_input_password_salah():
    result = auth_service.authenticate_user("kasir", "password_salah")
    assert result is None

def test_gagal_login_karena_username_tidak_ditemukan_di_database():
    result = auth_service.authenticate_user("hacker", "admin123")
    assert result is None

def test_gagal_login_karena_status_akun_user_sedang_tidak_aktif(monkeypatch, mock_db_users):
    # Manipulasi data mock: matikan akun kasir
    for user in mock_db_users:
        if user["username"] == "kasir":
            user["is_active"] = False
            
    fake_db = FakeCollection(mock_db_users)
    monkeypatch.setattr(auth_service, "master_users", fake_db)

    result = auth_service.authenticate_user("kasir", "kasir123")
    assert result is None