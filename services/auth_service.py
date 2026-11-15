from werkzeug.security import check_password_hash
from database import db
from services.user_service import ALLOWED_ROLES

# Mengakses koleksi master_users di MongoDB
master_users = db["master_users"]


def authenticate_user(username, password):
    """
    Memvalidasi kredensial login pengguna.
    Mengembalikan None jika gagal, atau dictionary user bersih jika berhasil.
    """
    # Proteksi NoSQL Injection: Pastikan input adalah string murni.
    # Jika attacker mengirimkan object JSON {"$ne": null}, tolak langsung!
    if not isinstance(username, str) or not isinstance(password, str):
        return None

    # Bersihkan whitespace
    username = username.strip()

    # 1. Cari data user di database (PyMongo memperlakukan string murni secara aman)
    user = master_users.find_one({"username": username})
    if not user:
        return None

    # 2. Cek apakah akun aktif
    if user.get("is_active") is not True:
        return None

    # 3. Validasi kecocokan password
    password_hash = user.get("password_hash")
    if not password_hash:
        return None

    if not check_password_hash(password_hash, password):
        return None

    # 4. Validasi bahwa role terdaftar di ALLOWED_ROLES
    user_role = user.get("role")
    if user_role not in ALLOWED_ROLES:
        return None

    # 5. Kembalikan data user yang bersih (tanpa password_hash)
    store_id = user.get("store_id")
    return {
        "_id": str(user["_id"]),
        "id": str(user["_id"]),
        "username": user["username"],
        "full_name": user.get("full_name", ""),
        "role": user_role,
        "store_id": str(store_id) if store_id else None
    }
