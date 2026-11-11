
import pytest

from bson import ObjectId
from werkzeug.security import generate_password_hash

from services import auth_service


# Simulasi collection MongoDB
class FakeCollection:

    def __init__(self, user=None):
        self.user = user

    def find_one(self, query):
        if self.user is None:
            return None

        if query["username"] == self.user["username"]:
            return self.user

        return None


# Membuat user dummy untuk pengujian
@pytest.fixture
def sample_user():

    return {
        "_id": ObjectId(),
        "username": "admin",
        "password": generate_password_hash("admin123"),
        "nama": "Administrator Pusat",
        "role": "admin",
        "status": "active",
        "branch_id": None
    }


# Test 1: Username tidak ditemukan
def test_username_not_found(monkeypatch):

    fake_collection = FakeCollection()

    monkeypatch.setattr(
        auth_service,
        "karyawan",
        fake_collection
    )

    result = auth_service.authenticate_user(
        "unknown",
        "admin123"
    )

    assert result is None


# Test 2: Akun inactive
def test_inactive_user(monkeypatch, sample_user):

    sample_user["status"] = "inactive"

    fake_collection = FakeCollection(sample_user)

    monkeypatch.setattr(
        auth_service,
        "karyawan",
        fake_collection
    )

    result = auth_service.authenticate_user(
        "admin",
        "admin123"
    )

    assert result is None


# Test 3: Password salah
def test_wrong_password(monkeypatch, sample_user):

    fake_collection = FakeCollection(sample_user)

    monkeypatch.setattr(
        auth_service,
        "karyawan",
        fake_collection
    )

    result = auth_service.authenticate_user(
        "admin",
        "password_salah"
    )

    assert result is None


# Test 4: Password hash tidak tersedia
def test_missing_password_hash(monkeypatch, sample_user):

    sample_user["password"] = None

    fake_collection = FakeCollection(sample_user)

    monkeypatch.setattr(
        auth_service,
        "karyawan",
        fake_collection
    )

    result = auth_service.authenticate_user(
        "admin",
        "admin123"
    )

    assert result is None


# Test 5: Role tidak valid
def test_invalid_role(monkeypatch, sample_user):

    sample_user["role"] = "superadmin"

    fake_collection = FakeCollection(sample_user)

    monkeypatch.setattr(
        auth_service,
        "karyawan",
        fake_collection
    )

    result = auth_service.authenticate_user(
        "admin",
        "admin123"
    )

    assert result is None


# Test 6: Login berhasil
def test_valid_login(monkeypatch, sample_user):

    fake_collection = FakeCollection(sample_user)

    monkeypatch.setattr(
        auth_service,
        "karyawan",
        fake_collection
    )

    result = auth_service.authenticate_user(
        "admin",
        "admin123"
    )

    assert result is not None
    assert result["id"] == str(sample_user["_id"])
    assert result["username"] == "admin"
    assert result["nama"] == "Administrator Pusat"
    assert result["role"] == "admin"
    assert result["branch_id"] is None
