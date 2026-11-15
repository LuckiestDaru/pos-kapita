from werkzeug.security import check_password_hash
from database import db

master_users = db["master_users"]


def authenticate_user(username, password):
    """
    Validasi user dari db
    return none bila gagal dan return dict user bila berhasil
    """
    user = master_users.find_one({"username": username})

    # check if user exists and is active
    if not user:
        return None
    if user.get("is_active") is not True:
        return None

    # val password
    password_hash = user.get("password_hash")
    if not password_hash:
        return None
    if not check_password_hash(password_hash, password):
        return None

    # val role access
    allowed_roles = ["SYS_ADMIN", "ADMIN_HQ", "MANAGER", "CASHIER"]
    if user.get("role") not in allowed_roles:
        return None

    # return clear user data
    return {
        "id": str(user["_id"]),
        "username": user["username"],
        "full_name": user.get("full_name", ""),
        "role": user["role"],
        "store_id": str(user["store_id"]) if user.get("store_id") else None
    }
