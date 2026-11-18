from database import db

# Mengakses koleksi master_categories dan master_products di MongoDB
master_categories = db["master_categories"]
master_products = db["master_products"]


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


def get_all_categories():
    """
    Mengambil semua data kategori.
    """
    return list(master_categories.find({}))


def get_category_by_id(category_id):
    """
    Mengambil 1 data kategori berdasarkan ID-nya.
    """
    if not isinstance(category_id, str):
        return None

    kategori = master_categories.find_one({"_id": category_id})
    return kategori


def create_category(data):
    """
    Membuat kategori baru di master_categories.
    Hanya untuk ADMIN_PRODUK.
    """
    raw_name = data.get("category_name")
    if not isinstance(raw_name, str) or not raw_name.strip():
        return {"error": "Nama kategori (category_name) wajib diisi dengan teks valid"}, 400

    category_name = clean_text(raw_name)

    # Cek apakah nama kategori sudah ada
    nama_ada = master_categories.find_one({"category_name": category_name})
    if nama_ada:
        return {"error": f"Kategori dengan nama '{category_name}' sudah terdaftar"}, 409

    # ID kategori: bisa custom atau generate otomatis
    raw_id = data.get("_id") or data.get("category_id")
    if raw_id:
        if not isinstance(raw_id, str) or not raw_id.strip():
            return {"error": "Format category_id harus berupa string teks"}, 400
        category_id = clean_text(raw_id)
    else:
        nama_pendek = "".join(category_name.split())[:3].upper()
        total_sekarang = master_categories.count_documents({}) + 1
        category_id = f"CAT-{nama_pendek}-{total_sekarang:03d}"

    # Cek duplikasi ID kategori
    id_ada = master_categories.find_one({"_id": category_id})
    if id_ada:
        return {"error": f"Kategori dengan ID '{category_id}' sudah terdaftar"}, 409

    dokumen_kategori = {
        "_id": category_id,
        "category_name": category_name,
        "is_active": True
    }

    master_categories.insert_one(dokumen_kategori)
    return dokumen_kategori, 201


def update_category(category_id, data):
    """
    Mengupdate informasi kategori.
    """
    if not isinstance(category_id, str):
        return {"error": "ID kategori tidak valid"}, 400

    kategori = master_categories.find_one({"_id": category_id})
    if not kategori:
        return {"error": "Kategori tidak ditemukan"}, 404

    update_fields = {}

    if "category_name" in data:
        raw_name = data.get("category_name")
        if not isinstance(raw_name, str) or not raw_name.strip():
            return {"error": "Nama kategori tidak boleh kosong"}, 400
        category_name = clean_text(raw_name)

        # Cek apakah nama dipakai kategori lain
        duplikat = master_categories.find_one({
            "category_name": category_name,
            "_id": {"$ne": category_id}
        })
        if duplikat:
            return {"error": f"Kategori dengan nama '{category_name}' sudah digunakan"}, 409

        update_fields["category_name"] = category_name

    if "is_active" in data:
        update_fields["is_active"] = bool(data.get("is_active"))

    if len(update_fields) > 0:
        master_categories.update_one({"_id": category_id}, {"$set": update_fields})

    kategori_terbaru = master_categories.find_one({"_id": category_id})
    return kategori_terbaru, 200


def deactivate_category(category_id, confirmation_name):
    """
    Menonaktifkan kategori (is_active = False).
    Wajib memasukkan nama kategori sebagai konfirmasi keamanan.
    """
    if not isinstance(category_id, str):
        return {"error": "ID kategori tidak valid"}, 400

    kategori = master_categories.find_one({"_id": category_id})
    if not kategori:
        return {"error": "Kategori tidak ditemukan"}, 404

    if not isinstance(confirmation_name, str) or not confirmation_name.strip():
        return {
            "error": "Konfirmasi wajib diisi: masukkan nama kategori untuk menonaktifkan"
        }, 400

    nama_input = clean_text(confirmation_name)
    nama_asli = kategori.get("category_name", "")

    if nama_input != nama_asli:
        return {
            "error": f"Konfirmasi gagal: Nama kategori '{nama_input}' tidak cocok dengan nama kategori saat ini '{nama_asli}'"
        }, 400

    # 3. Validasi Zero-Trust: Kategori HANYA bisa dinonaktifkan jika TIDAK ADA produk yang aktif
    active_products_count = master_products.count_documents({
        "category_id": category_id,
        "is_active": True
    })
    if active_products_count > 0:
        return {
            "error": f"Kategori '{nama_asli}' tidak dapat dinonaktifkan karena masih terdapat {active_products_count} produk yang aktif di kategori ini. Nonaktifkan atau ubah kategori produk-produk tersebut terlebih dahulu."
        }, 400

    master_categories.update_one(
        {"_id": category_id},
        {"$set": {"is_active": False}}
    )

    return {
        "message": f"Kategori '{nama_asli}' ({category_id}) berhasil dinonaktifkan."
    }, 200


def activate_category(category_id):
    """
    Mengaktifkan kembali kategori yang non-aktif (is_active = True).
    """
    if not isinstance(category_id, str):
        return {"error": "ID kategori tidak valid"}, 400

    kategori = master_categories.find_one({"_id": category_id})
    if not kategori:
        return {"error": "Kategori tidak ditemukan"}, 404

    master_categories.update_one(
        {"_id": category_id},
        {"$set": {"is_active": True}}
    )

    kategori_terbaru = master_categories.find_one({"_id": category_id})
    return {
        "message": f"Kategori '{kategori_terbaru.get('category_name', category_id)}' berhasil diaktifkan kembali.",
        "data": kategori_terbaru
    }, 200
