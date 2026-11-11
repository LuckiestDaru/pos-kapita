from werkzeug.security import check_password_hash
from database import db

karyawan = db["master_karyawan"]


def authenticate_user(username, password):
    user = karyawan.find_one({
        "username": username
    })

    if not user:
        return None
    if user.get("status") != "active":
        return None

    password_hash = user.get("password")

    if not password_hash:
        return None
    if not check_password_hash(password_hash, password):
        return None

    allowed_roles = ["admin", "manager", "kasir"]
    if user.get("role") not in allowed_roles:
        return None

    return {
        "id": str(user["_id"]),
        "username": user["username"],
        "nama": user.get("nama", ""),
        "role": user["role"],
        "branch_id": (
            str(user["branch_id"])
            if user.get("branch_id")
            else None
        )
    }
