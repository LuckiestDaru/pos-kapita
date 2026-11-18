from werkzeug.security import generate_password_hash
from database import db

master_users = db["master_users"]
master_stores = db["master_stores"]

# Daftar 4 Role Resmi sesuai Blueprint Bagian 2 (didukung alias kompatibel)
ALLOWED_ROLES = ["SYS_ADMIN", "ADMIN_PRODUK", "MANAGER", "KASIR"]


def clean_text(value):
    """
    Proteksi dasar input teks:
    1. Memastikan input adalah string murni (menangkal NoSQL Injection).
    2. Menghapus spasi berlebih di awal/akhir string (strip).
    3. Menyimpan data ASLI (raw) tanpa merusak karakter ke bentuk HTML.
    """
    if isinstance(value, str):
        return value.strip()
    return ""


def strip_password(user):
    """
    Menghapus password_hash dari dictionary user sebelum dikirim ke client.
    Agar hash password tidak bocor ke luar.
    """
    if not user:
        return None
    user_copy = dict(user)
    if "password_hash" in user_copy:
        del user_copy["password_hash"]
    return user_copy


def get_all_users():
    """
    Mengambil semua data user (lengkap dengan status is_active) tanpa password_hash
    agar frontend (Webix) leluasa melakukan filtering, sorting, dan paging.
    """
    daftar_user = []
    hasil_pencarian = master_users.find({})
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
    Membuat user baru dengan proteksi NoSQL Injection & validasi cabang.
    """
    raw_username = data.get("username")
    raw_password = data.get("password")
    raw_role = data.get("role")
    raw_full_name = data.get("full_name", "")

    # 1. Proteksi NoSQL Injection: input harus bertipe string murni
    if not isinstance(raw_username, str) or not raw_username.strip():
        return {"error": "Username wajib diisi dengan teks valid"}, 400

    if not isinstance(raw_password, str) or not raw_password:
        return {"error": "Password wajib diisi dengan teks valid"}, 400

    if not isinstance(raw_role, str) or not raw_role.strip():
        return {"error": "Role wajib diisi dengan teks valid"}, 400

    username = clean_text(raw_username)
    role = raw_role.strip()
    full_name = clean_text(str(raw_full_name))

    if role not in ALLOWED_ROLES:
        return {
            "error": f"Role '{role}' tidak valid. Pilihan role: {', '.join(ALLOWED_ROLES)}"
        }, 400

    if role == "SYS_ADMIN":
        return {
            "error": "Sys Admin tidak dapat membuat akun dengan role SYS_ADMIN. Role yang diizinkan: KASIR, MANAGER, ADMIN_PRODUK"
        }, 400

    # 2. Cek duplikasi username di database
    user_ada = master_users.find_one({"username": username})
    if user_ada:
        return {"error": f"Username '{username}' sudah digunakan"}, 409

    # 3. Validasi Store ID berdasarkan Role (Blueprint Bagian 2 & 3.2)
    raw_store_id = data.get("store_id")

    if role in ["SYS_ADMIN", "ADMIN_PRODUK"]:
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

        clean_store_id = clean_text(raw_store_id)
        toko = master_stores.find_one({"_id": clean_store_id, "is_active": True})
        if not toko:
            return {
                "error": f"Toko dengan store_id '{clean_store_id}' tidak ditemukan atau sedang tidak aktif"
            }, 400
        final_store_id = clean_store_id

    # 4. User ID: ambil atau generate otomatis
    raw_id = data.get("_id") or data.get("user_id")
    if raw_id and isinstance(raw_id, str):
        user_id = clean_text(raw_id)
    else:
        total_user = master_users.count_documents({}) + 1
        user_id = f"USR-{total_user:04d}"

    id_ada = master_users.find_one({"_id": user_id})
    if id_ada:
        return {"error": f"User dengan ID '{user_id}' sudah terdaftar"}, 409

    # 5. Enkripsi Password (hashing)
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
    Mengupdate data user.
    """
    if not isinstance(user_id, str):
        return {"error": "ID user tidak valid"}, 400

    user = master_users.find_one({"_id": user_id})
    if not user:
        return {"error": "User tidak ditemukan"}, 404

    # Proteksi: Akun SYS_ADMIN terproteksi dan tidak dapat diedit
    if user.get("role") == "SYS_ADMIN":
        return {"error": "Akun dengan role SYS_ADMIN terproteksi dan tidak dapat diedit"}, 403

    update_fields = {}

    # Update Username
    if "username" in data:
        raw_username = data.get("username")
        if not isinstance(raw_username, str) or not raw_username.strip():
            return {"error": "Username tidak boleh kosong"}, 400
        clean_user = clean_text(raw_username)
        duplikat = master_users.find_one({"username": clean_user, "_id": {"$ne": user_id}})
        if duplikat:
            return {"error": f"Username '{clean_user}' sudah digunakan user lain"}, 409
        update_fields["username"] = clean_user

    # Update Nama Lengkap
    if "full_name" in data:
        update_fields["full_name"] = clean_text(str(data.get("full_name", "")))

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

        if role_target in ["SYS_ADMIN", "ADMIN_PRODUK"]:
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
            clean_store = clean_text(store_target)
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


def deactivate_user(user_id, confirmation_username):
    """
    Menonaktifkan user (is_active = False).
    Wajib memasukkan username pengguna sebagai konfirmasi keamanan
    agar tidak terjadi ketidaksengajaan saat menonaktifkan akun pegawai.
    """
    if not isinstance(user_id, str):
        return {"error": "ID user tidak valid"}, 400

    user = master_users.find_one({"_id": user_id})
    if not user:
        return {"error": "User tidak ditemukan"}, 404

    # Proteksi: Akun SYS_ADMIN terproteksi dan tidak dapat dinonaktifkan
    if user.get("role") == "SYS_ADMIN":
        return {"error": "Akun dengan role SYS_ADMIN terproteksi dan tidak dapat dinonaktifkan"}, 403

    # Validasi konfirmasi: username wajib diisi dan harus cocok persis
    if not isinstance(confirmation_username, str) or not confirmation_username.strip():
        return {
            "error": "Konfirmasi wajib diisi: masukkan username pengguna untuk menonaktifkan"
        }, 400

    username_input = clean_text(confirmation_username)
    username_asli = user.get("username", "")

    if username_input != username_asli:
        return {
            "error": f"Konfirmasi gagal: Username '{username_input}' tidak cocok dengan user saat ini '{username_asli}'"
        }, 400

    # Ubah status menjadi non-aktif
    master_users.update_one(
        {"_id": user_id},
        {"$set": {"is_active": False}}
    )

    return {
        "message": f"User '{username_asli}' ({user_id}) berhasil dinonaktifkan."
    }, 200
