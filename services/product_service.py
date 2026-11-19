from database import db

master_products = db["master_products"]
master_categories = db["master_categories"]


def clean_text(value):
    """
    Proteksi dasar input teks:
    1. Memastikan input adalah string murni (menangkal NoSQL Injection).
    2. Menghapus spasi berlebih di awal/akhir string (strip).
    3. Menyimpan data ASLI (raw).
    """
    if isinstance(value, str):
        return value.strip()
    return ""


def parse_numeric(value, default_val=0.0):
    """
    Melakukan type-casting angka yang aman untuk harga dan HPP.
    Menolak nilai negatif dan non-angka.
    """
    try:
        angka = float(value)
        if angka < 0:
            return None
        return angka
    except (ValueError, TypeError):
        return None


def get_all_products():
    """
    Mengambil semua data produk
    """
    return list(master_products.find({}))


def get_product_by_id(product_id):
    """
    Mengambil detail 1 produk berdasarkan ID-nya.
    """
    if not isinstance(product_id, str):
        return None

    produk = master_products.find_one({"_id": product_id})
    return produk


def create_product(data):
    """
    Membuat produk baru di master_products.
    
    Skema:
    - _id: String (Wajib unik)
    - category_id: String (Wajib valid di master_categories)
    - product_name: String
    - base_price: Float/Int (Harga jual >= 0)
    - average_cost: Float/Int (HPP terpusat >= 0)
    - is_active: Boolean
    """

    raw_name = data.get("product_name")
    raw_category = data.get("category_id")
    raw_price = data.get("base_price")
    raw_cost = data.get("average_cost")

    # 1. Validasi teks dasar
    if not isinstance(raw_name, str) or not raw_name.strip():
        return {"error": "Nama produk (product_name) wajib diisi dengan teks valid"}, 400

    if not isinstance(raw_category, str) or not raw_category.strip():
        return {"error": "Kategori produk (category_id) wajib diisi"}, 400

    product_name = clean_text(raw_name)
    category_id = clean_text(raw_category)

    # 2. Cek apakah category_id ada dan aktif di master_categories
    kategori = master_categories.find_one({"_id": category_id, "is_active": True})
    if not kategori:
        return {
            "error": f"Kategori dengan ID '{category_id}' tidak ditemukan atau sedang tidak aktif"
        }, 400

    # 3. Validasi angka: base_price dan average_cost
    base_price = parse_numeric(raw_price)
    if base_price is None:
        return {"error": "Harga jual (base_price) harus berupa angka positif atau nol"}, 400

    average_cost = parse_numeric(raw_cost)
    if average_cost is None:
        return {"error": "HPP terpusat (average_cost) harus berupa angka positif atau nol"}, 400

    # 4. Tentukan ID Produk (bisa custom atau auto-generate)
    raw_id = data.get("_id") or data.get("product_id")
    if raw_id:
        if not isinstance(raw_id, str) or not raw_id.strip():
            return {"error": "Format product_id harus berupa string teks"}, 400
        product_id = clean_text(raw_id)
    else:
        nama_pendek = "".join(product_name.split())[:3].upper()
        total_sekarang = master_products.count_documents({}) + 1
        product_id = f"PROD-{nama_pendek}-{total_sekarang:03d}"

    # Cek duplikasi ID produk
    id_ada = master_products.find_one({"_id": product_id})
    if id_ada:
        return {"error": f"Produk dengan ID '{product_id}' sudah terdaftar"}, 409

    # 5. Susun dokumen master_products
    dokumen_produk = {
        "_id": product_id,
        "category_id": category_id,
        "product_name": product_name,
        "base_price": base_price,
        "average_cost": average_cost,
        "is_active": True
    }

    master_products.insert_one(dokumen_produk)
    return dokumen_produk, 201


def update_product(product_id, data):
    """
    Mengupdate data produk.
    """
    if not isinstance(product_id, str):
        return {"error": "ID produk tidak valid"}, 400

    produk = master_products.find_one({"_id": product_id})
    if not produk:
        return {"error": "Produk tidak ditemukan"}, 404

    update_fields = {}

    # Update nama produk
    if "product_name" in data:
        raw_name = data.get("product_name")
        if not isinstance(raw_name, str) or not raw_name.strip():
            return {"error": "Nama produk tidak boleh kosong"}, 400
        update_fields["product_name"] = clean_text(raw_name)

    # Update kategori
    if "category_id" in data:
        raw_cat = data.get("category_id")
        if not isinstance(raw_cat, str) or not raw_cat.strip():
            return {"error": "Kategori tidak boleh kosong"}, 400
        cat_id = clean_text(raw_cat)
        kategori = master_categories.find_one({"_id": cat_id, "is_active": True})
        if not kategori:
            return {"error": f"Kategori '{cat_id}' tidak ditemukan atau tidak aktif"}, 400
        update_fields["category_id"] = cat_id

    # Update harga jual
    if "base_price" in data:
        price = parse_numeric(data.get("base_price"))
        if price is None:
            return {"error": "Harga jual (base_price) harus berupa angka positif atau nol"}, 400
        update_fields["base_price"] = price

    # Update HPP terpusat
    if "average_cost" in data:
        cost = parse_numeric(data.get("average_cost"))
        if cost is None:
            return {"error": "HPP terpusat (average_cost) harus berupa angka positif atau nol"}, 400
        update_fields["average_cost"] = cost

    if "is_active" in data:
        update_fields["is_active"] = bool(data.get("is_active"))

    if len(update_fields) > 0:
        master_products.update_one({"_id": product_id}, {"$set": update_fields})

    produk_terbaru = master_products.find_one({"_id": product_id})
    return produk_terbaru, 200


def deactivate_product(product_id, confirmation_name):
    """
    Menonaktifkan produk (is_active = False).
    Wajib memasukkan nama produk sebagai konfirmasi keamanan.
    """
    if not isinstance(product_id, str):
        return {"error": "ID produk tidak valid"}, 400

    produk = master_products.find_one({"_id": product_id})
    if not produk:
        return {"error": "Produk tidak ditemukan"}, 404

    if not isinstance(confirmation_name, str) or not confirmation_name.strip():
        return {
            "error": "Konfirmasi wajib diisi: masukkan nama produk untuk menonaktifkan"
        }, 400

    nama_input = clean_text(confirmation_name)
    nama_asli = produk.get("product_name", "")

    if nama_input != nama_asli:
        return {
            "error": f"Konfirmasi gagal: Nama produk '{nama_input}' tidak cocok dengan nama produk saat ini '{nama_asli}'"
        }, 400

    master_products.update_one(
        {"_id": product_id},
        {"$set": {"is_active": False}}
    )

    return {
        "message": f"Produk '{nama_asli}' ({product_id}) berhasil dinonaktifkan."
    }, 200


def activate_product(product_id):
    """
    Mengaktifkan kembali produk yang non-aktif (is_active = True).
    Memeriksa apakah kategori produk tersebut masih aktif.
    """
    if not isinstance(product_id, str):
        return {"error": "ID produk tidak valid"}, 400

    produk = master_products.find_one({"_id": product_id})
    if not produk:
        return {"error": "Produk tidak ditemukan"}, 404

    # Cek apakah kategori produk aktif
    cat_id = produk.get("category_id")
    if cat_id:
        kategori = master_categories.find_one({"_id": cat_id})
        if kategori and not kategori.get("is_active", True):
            return {
                "error": f"Tidak dapat mengaktifkan produk '{produk.get('product_name')}'. Kategori '{kategori.get('category_name')}' saat ini berstatus non-aktif. Silakan aktifkan kategorinya terlebih dahulu."
            }, 400

    master_products.update_one(
        {"_id": product_id},
        {"$set": {"is_active": True}}
    )

    produk_terbaru = master_products.find_one({"_id": product_id})
    return {
        "message": f"Produk '{produk_terbaru.get('product_name', product_id)}' berhasil diaktifkan kembali.",
        "data": produk_terbaru
    }, 200
