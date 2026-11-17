from database import db

# Mengakses koleksi master_stores di database MongoDB
master_stores = db["master_stores"]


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


def get_all_stores():
    """
    Mengambil semua data toko (lengkap dengan status is_active)
    agar frontend (Webix) leluasa melakukan sorting, filtering, dan paging.
    """
    return list(master_stores.find({}))


def get_store_by_id(store_id):
    """
    Mengambil 1 data toko berdasarkan ID-nya.
    """
    if not isinstance(store_id, str):
        return None

    toko = master_stores.find_one({"_id": store_id})
    return toko


def create_store(data):
    """
    Membuat cabang toko baru di master_stores.
    """
    # 1. Pastikan nama toko ada dan bertipe string murni
    raw_name = data.get("store_name")
    if not isinstance(raw_name, str) or not raw_name.strip():
        return {"error": "Nama toko (store_name) wajib diisi dengan teks valid"}, 400

    store_name = clean_text(raw_name)

    # 2. Ambil store_id (bisa manual atau auto-generate)
    raw_id = data.get("_id") or data.get("store_id")
    if raw_id:
        if not isinstance(raw_id, str) or not raw_id.strip():
            return {"error": "Format store_id harus berupa string teks"}, 400
        store_id = clean_text(raw_id)
    else:
        nama_pendek = "".join(store_name.split())[:3].upper()
        total_sekarang = master_stores.count_documents({}) + 1
        store_id = f"STR-{nama_pendek}-{total_sekarang:03d}"

    # 3. Cek duplikasi ID toko
    toko_ada = master_stores.find_one({"_id": store_id})
    if toko_ada:
        return {"error": f"Toko dengan ID '{store_id}' sudah terdaftar"}, 409

    # 4. Susun receipt_config (data raw tetap terjaga)
    receipt_config = data.get("receipt_config")
    if isinstance(receipt_config, dict):
        header = clean_text(str(receipt_config.get("header", f"TOKO KITA - {store_name.upper()}")))
        footer = clean_text(str(receipt_config.get("footer", "Terima kasih atas kunjungan Anda.")))
        final_receipt = {"header": header, "footer": footer}
    else:
        final_receipt = {
            "header": f"TOKO KITA - {store_name.upper()}",
            "footer": "Terima kasih. Barang promo tidak dapat ditukar."
        }

    # 5. Susun dokumen toko bersih (Tanpa pajak sesuai Blueprint)
    phone_val = clean_text(str(data.get("phone_number") or data.get("phone") or ""))
    dokumen_toko = {
        "_id": store_id,
        "store_name": store_name,
        "address": clean_text(str(data.get("address", ""))),
        "city": clean_text(str(data.get("city", ""))),
        "phone_number": phone_val,
        "phone": phone_val,
        "receipt_config": final_receipt,
        "is_active": True
    }

    master_stores.insert_one(dokumen_toko)
    return dokumen_toko, 201


def update_store(store_id, data):
    """
    Mengupdate informasi toko yang sudah ada.
    """
    if not isinstance(store_id, str):
        return {"error": "ID toko tidak valid"}, 400

    toko = master_stores.find_one({"_id": store_id})
    if not toko:
        return {"error": "Toko tidak ditemukan"}, 404

    update_fields = {}

    if "store_name" in data:
        nama = data.get("store_name")
        if not isinstance(nama, str) or not nama.strip():
            return {"error": "Nama toko tidak boleh kosong"}, 400
        update_fields["store_name"] = clean_text(nama)

    if "address" in data:
        update_fields["address"] = clean_text(str(data.get("address", "")))

    if "city" in data:
        update_fields["city"] = clean_text(str(data.get("city", "")))

    if "phone_number" in data or "phone" in data:
        phone_val = clean_text(str(data.get("phone_number") or data.get("phone") or ""))
        update_fields["phone_number"] = phone_val
        update_fields["phone"] = phone_val

    if "receipt_config" in data:
        rc = data.get("receipt_config")
        if isinstance(rc, dict):
            update_fields["receipt_config"] = {
                "header": clean_text(str(rc.get("header", ""))),
                "footer": clean_text(str(rc.get("footer", "")))
            }

    if "is_active" in data:
        update_fields["is_active"] = bool(data.get("is_active"))

    if len(update_fields) > 0:
        master_stores.update_one({"_id": store_id}, {"$set": update_fields})

    toko_terbaru = master_stores.find_one({"_id": store_id})
    return toko_terbaru, 200


def deactivate_store(store_id, confirmation_name):
    """
    Menonaktifkan toko (is_active = False).
    Wajib memasukkan nama toko lengkap sebagai konfirmasi keamanan
    agar tidak terjadi ketidaksengajaan saat menonaktifkan cabang.
    """
    if not isinstance(store_id, str):
        return {"error": "ID toko tidak valid"}, 400

    toko = master_stores.find_one({"_id": store_id})
    if not toko:
        return {"error": "Toko tidak ditemukan"}, 404

    # Validasi konfirmasi: nama toko wajib diisi dan harus cocok persis
    if not isinstance(confirmation_name, str) or not confirmation_name.strip():
        return {
            "error": "Konfirmasi wajib diisi: masukkan nama toko lengkap untuk menonaktifkan"
        }, 400

    nama_input = clean_text(confirmation_name)
    nama_asli = toko.get("store_name", "")

    if nama_input != nama_asli:
        return {
            "error": f"Konfirmasi gagal: Nama toko '{nama_input}' tidak cocok dengan nama toko saat ini '{nama_asli}'"
        }, 400

    # Ubah status menjadi non-aktif
    master_stores.update_one(
        {"_id": store_id},
        {"$set": {"is_active": False}}
    )

    return {
        "message": f"Toko '{nama_asli}' ({store_id}) berhasil dinonaktifkan."
    }, 200
