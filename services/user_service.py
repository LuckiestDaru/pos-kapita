import html
from werkzeug.security import generate_password_hash
from database import db

# Mengakses koleksi MongoDB
master_users = db["master_users"]
master_stores = db["master_stores"]

# Daftar 4 Role Resmi sesuai Blueprint Bagian 2
ALLOWED_ROLES = ["SYS_ADMIN", "ADMIN_HQ", "MANAGER", "CASHIER"]


def sanitize_input(value):
    """
    Proteksi XSS dan NoSQL Injection:
    1. Pure String.
    2. Clear whitespace di awal/akhir string.
    3. Escape karakter HTML for XSS.
    """
    if not isinstance(value, str):
        return ""
    return html.escape(value.strip())


def strip_password(user):
    """
    delete password_hash before send to client
    """
    if not user:
        return None
    user_copy = dict(user)
    if "password_hash" in user_copy:
        del user_copy["password_hash"]
    return user_copy


def get_all_users(only_active=True):
    """
    Mengambil semua data user tanpa password_hash.
    """
    query = {}
    if only_active:
        query["is_active"] = True

    daftar_user = []
    hasil_pencarian = master_users.find(query)
    for item in hasil_pencarian:
        daftar_user.append(strip_password(item))

    return daftar_user


def get_user_by_id(user_id):
    """
    Mengambil detail 1 user berdasarkan ID (tanpa password_hash).
    """
    if not isinstance(user_id, str):
        return None

    user = master_users.find_one({"_id": user_id})
    if not user:
        return None
    return strip_password(user)


def create_user(data):
    """
    Membuat user baru dengan proteksi NoSQL Injection & XSS.
    """
    raw_username = data.get("username")
    raw_password = data.get("password")
    raw_role = data.get("role")
    raw_full_name = data.get("full_name", "")

    # Proteksi NoSQL Injection: input harus bertipe string murni
    if not isinstance(raw_username, str) or not raw_username.strip():
        return {"error": "Username wajib diisi dengan teks valid"}, 400

    if not isinstance(raw_password, str) or not raw_password:
        return {"error": "Password wajib diisi dengan teks valid"}, 400

    if not isinstance(raw_role, str) or not raw_role.strip():
        return {"error": "Role wajib diisi dengan teks valid"}, 400

    # Proteksi XSS pada data teks
    username = sanitize_input(raw_username)
    role = raw_role.strip()
    full_name = sanitize_input(str(raw_full_name))

    if role not in ALLOWED_ROLES:
        return {
            "error": f"Role '{role}' tidak valid. Pilihan role: {', '.join(ALLOWED_ROLES)}"
        }, 400

    # Cek duplikasi username di database
    user_ada = master_users.find_one({"username": username})
    if user_ada:
        return {"error": f"Username '{username}' sudah digunakan"}, 409

    # Validasi Store ID berdasarkan Role (Blueprint Bagian 2 & 3.2)
    raw_store_id = data.get("store_id")

    if role in ["SYS_ADMIN", "ADMIN_HQ"]:
        if raw_store_id is not None and raw_store_id != "":
            return {
                "error": f"Role '{role}' adalah akun tingkat pusat, store_id wajib null/kosong"
            }, 400
        final_store_id = None
    else:
        if not raw_store_id or not isinstance(raw_store_id, str):
            return {
                "error": f"Role '{role}' adalah akun cabang, store_id wajib diisi"
            }, 400

        clean_store_id = sanitize_input(raw_store_id)
        toko = master_stores.find_one({"_id": clean_store_id, "is_active": True})
        if not toko:
            return {
                "error": f"Toko dengan store_id '{clean_store_id}' tidak ditemukan atau sedang tidak aktif"
            }, 400
        final_store_id = clean_store_id

    # User ID: sanitasi jika kustom
    raw_id = data.get("_id") or data.get("user_id")
    if raw_id and isinstance(raw_id, str):
        user_id = sanitize_input(raw_id)
    else:
        total_user = master_users.count_documents({}) + 1
        user_id = f"USR-{total_user:04d}"

    id_ada = master_users.find_one({"_id": user_id})
    if id_ada:
        return {"error": f"User dengan ID '{user_id}' sudah terdaftar"}, 409

    # Enkripsi Password (hashing)
    hashed_password = generate_password_hash(raw_password)

    dokumen_user = {
        "_id": user_id,
        "username": username,
        "password_hash": hashed_password,
        "full_name": full_name,
        "role": role,
        "store_id": final_store_id,
        "is_active": True
    }

    master_users.insert_one(dokumen_user)
    return strip_password(dokumen_user), 201


def update_user(user_id, data):
    """
    Mengupdate data user dengan proteksi NoSQL Injection & XSS.
    """
    if not isinstance(user_id, str):
        return {"error": "ID user tidak valid"}, 400

    user = master_users.find_one({"_id": user_id})
    if not user:
        return {"error": "User tidak ditemukan"}, 404

    update_fields = {}

    # Update Username
    if "username" in data:
        raw_username = data.get("username")
        if not isinstance(raw_username, str) or not raw_username.strip():
            return {"error": "Username tidak boleh kosong"}, 400
        clean_user = sanitize_input(raw_username)
        duplikat = master_users.find_one({"username": clean_user, "_id": {"$ne": user_id}})
        if duplikat:
            return {"error": f"Username '{clean_user}' sudah digunakan user lain"}, 409
        update_fields["username"] = clean_user

    # Update Nama Lengkap
    if "full_name" in data:
        update_fields["full_name"] = sanitize_input(str(data.get("full_name", "")))

    # Update Password (re-hashing)
    if "password" in data:
        pwd = data.get("password")
        if not isinstance(pwd, str) or not pwd:
            return {"error": "Password tidak boleh kosong"}, 400
        update_fields["password_hash"] = generate_password_hash(pwd)

    # Validasi Role & Store ID
    role_target = data.get("role", user.get("role"))
    if "role" in data:
        if role_target not in ALLOWED_ROLES:
            return {"error": f"Role '{role_target}' tidak valid"}, 400
        update_fields["role"] = role_target

    if "store_id" in data or "role" in data:
        store_target = data.get("store_id") if "store_id" in data else user.get("store_id")

        if role_target in ["SYS_ADMIN", "ADMIN_HQ"]:
            if store_target is not None and store_target != "":
                return {
                    "error": f"Role '{role_target}' tingkat pusat, store_id wajib null"
                }, 400
            update_fields["store_id"] = None
        else:
            if not store_target or not isinstance(store_target, str):
                return {
                    "error": f"Role '{role_target}' tingkat cabang, store_id wajib diisi"
                }, 400
            clean_store = sanitize_input(store_target)
            toko = master_stores.find_one({"_id": clean_store, "is_active": True})
            if not toko:
                return {
                    "error": f"Toko '{clean_store}' tidak ditemukan atau tidak aktif"
                }, 400
            update_fields["store_id"] = clean_store

    if "is_active" in data:
        update_fields["is_active"] = bool(data.get("is_active"))

    if len(update_fields) > 0:
        master_users.update_one({"_id": user_id}, {"$set": update_fields})

    user_terbaru = master_users.find_one({"_id": user_id})
    return strip_password(user_terbaru), 200


def delete_user(user_id):
    """
    Soft delete user: mengubah status is_active menjadi False.
    """
    if not isinstance(user_id, str):
        return {"error": "ID user tidak valid"}, 400

    user = master_users.find_one({"_id": user_id})
    if not user:
        return {"error": "User tidak ditemukan"}, 404

    master_users.update_one(
        {"_id": user_id},
        {"$set": {"is_active": False}}
    )

    return {
        "message": f"User '{user_id}' berhasil dinonaktifkan (soft delete)."
    }, 200
