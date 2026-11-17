from werkzeug.security import check_password_hash
from database import db
from services.user_service import ALLOWED_ROLES

master_users = db["master_users"]


def authenticate_user(username, password):
    """
    Memvalidasi kredensial login pengguna.
    Mengembalikan None jika gagal, return dictionary user bersih jika berhasil.
    """
    # Proteksi NoSQL Injection: Pastikan input adalah string murni.
    if not isinstance(username, str) or not isinstance(password, str):
        return None
    username = username.strip()

    user = master_users.find_one({"username": username})
    if not user:
        return None

    if user.get("is_active") is not True:
        return None

    password_hash = user.get("password_hash")
    if not password_hash:
        return None

    if not check_password_hash(password_hash, password):
        return None

    user_role = user.get("role")
    if user_role not in ALLOWED_ROLES:
        return None

    store_id = user.get("store_id")
    return {
        "id": str(user["_id"]),
        "username": user["username"],
        "full_name": user.get("full_name", ""),
        "role": user_role,
        "store_id": str(store_id) if store_id else None
    }
