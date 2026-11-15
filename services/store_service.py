import html
from database import db

# Mengakses koleksi master_stores di database MongoDB
master_stores = db["master_stores"]


def sanitize_input(value):
    """
    Fungsi sanitasi untuk proteksi XSS dan NoSQL Injection:
    1. Pastikan tipe data adalah string murni.
    2. Bersihkan whitespace di awal/akhir string.
    3. Escape karakter HTML khusus (<, >, &, ", ') agar kebal XSS.
    """
    if not isinstance(value, str):
        return ""
    return html.escape(value.strip())


def get_all_stores(only_active=True):
    """
    Mengambil semua data toko.
    """
    query = {}
    if only_active:
        query["is_active"] = True

    daftar_toko = []
    hasil_pencarian = master_stores.find(query)
    for item in hasil_pencarian:
        daftar_toko.append(item)

    return daftar_toko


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
    # 1. Proteksi NoSQL Injection: pastikan input bukan objek/dict query
    raw_name = data.get("store_name")
    if not isinstance(raw_name, str) or not raw_name.strip():
        return {"error": "Nama toko (store_name) wajib diisi dengan teks valid"}, 400

    # 2. Proteksi XSS: sanitasi teks
    store_name = sanitize_input(raw_name)

    # Validasi dan sanitasi store_id
    raw_id = data.get("_id") or data.get("store_id")
    if raw_id:
        if not isinstance(raw_id, str):
            return {"error": "Format store_id harus berupa string teks"}, 400
        store_id = sanitize_input(raw_id)
    else:
        nama_pendek = "".join(store_name.split())[:3].upper()
        total_sekarang = master_stores.count_documents({}) + 1
        store_id = f"STR-{nama_pendek}-{total_sekarang:03d}"

    # Cek duplikasi ID toko
    toko_ada = master_stores.find_one({"_id": store_id})
    if toko_ada:
        return {"error": f"Toko dengan ID '{store_id}' sudah terdaftar"}, 409

    # Validasi dan sanitasi receipt_config (header & footer)
    receipt_config = data.get("receipt_config")
    if isinstance(receipt_config, dict):
        header = sanitize_input(receipt_config.get("header", f"TOKO KITA - {store_name.upper()}"))
        footer = sanitize_input(receipt_config.get("footer", "Terima kasih atas kunjungan Anda."))
        final_receipt = {"header": header, "footer": footer}
    else:
        final_receipt = {
            "header": f"TOKO KITA - {store_name.upper()}",
            "footer": "Terima kasih. Barang promo tidak dapat ditukar."
        }

    # Susun dokumen toko bersih (Tanpa pajak sesuai Blueprint)
    dokumen_toko = {
        "_id": store_id,
        "store_name": store_name,
        "address": sanitize_input(data.get("address", "")),
        "city": sanitize_input(data.get("city", "")),
        "phone_number": sanitize_input(data.get("phone_number", "")),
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
        update_fields["store_name"] = sanitize_input(nama)

    if "address" in data:
        update_fields["address"] = sanitize_input(str(data.get("address", "")))

    if "city" in data:
        update_fields["city"] = sanitize_input(str(data.get("city", "")))

    if "phone_number" in data:
        update_fields["phone_number"] = sanitize_input(str(data.get("phone_number", "")))

    if "receipt_config" in data:
        rc = data.get("receipt_config")
        if isinstance(rc, dict):
            update_fields["receipt_config"] = {
                "header": sanitize_input(rc.get("header", "")),
                "footer": sanitize_input(rc.get("footer", ""))
            }

    if "is_active" in data:
        update_fields["is_active"] = bool(data.get("is_active"))

    if len(update_fields) > 0:
        master_stores.update_one({"_id": store_id}, {"$set": update_fields})

    toko_terbaru = master_stores.find_one({"_id": store_id})
    return toko_terbaru, 200


def delete_store(store_id):
    """
    Soft delete toko: mengubah is_active menjadi False.
    """
    if not isinstance(store_id, str):
        return {"error": "ID toko tidak valid"}, 400

    toko = master_stores.find_one({"_id": store_id})
    if not toko:
        return {"error": "Toko tidak ditemukan"}, 404

    master_stores.update_one(
        {"_id": store_id},
        {"$set": {"is_active": False}}
    )

    return {
        "message": f"Toko '{store_id}' berhasil dinonaktifkan (soft delete)."
    }, 200
