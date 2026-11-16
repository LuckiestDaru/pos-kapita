from database import db

store_inventory = db["store_inventory"]


def clean_text(value):
    """
    Proteksi input teks NoSQLi.
    """
    if isinstance(value, str):
        return value.strip()
    return ""


def get_inventory(store_id=None, product_id=None):
    """
    Mengambil data inventaris stok.
    Bisa difilter berdasarkan store_id dan/atau product_id.
    
    Skema sangat ramping:
    - _id: String
    - store_id: String
    - product_id: String
    - stock_qty: Integer
    - is_quarantined: Boolean
    """
    query = {}

    if store_id:
        clean_store = clean_text(str(store_id))
        if clean_store:
            query["store_id"] = clean_store

    if product_id:
        clean_prod = clean_text(str(product_id))
        if clean_prod:
            query["product_id"] = clean_prod

    return list(store_inventory.find(query))


def get_inventory_by_id(inventory_id):
    """
    Mengambil detail 1 catatan inventaris berdasarkan ID.
    """
    if not isinstance(inventory_id, str):
        return None

    clean_id = clean_text(inventory_id)
    return store_inventory.find_one({"_id": clean_id})


def upsert_inventory_stock(store_id, product_id, stock_qty, is_quarantined=False):
    """
    Fungsi utilitas (dipakai Seeder & modul inventaris) untuk menambah atau update stok.
    Menggunakan ID format standar: INV-<store_id>-<product_id>
    """
    clean_store = clean_text(str(store_id))
    clean_prod = clean_text(str(product_id))

    try:
        qty = int(stock_qty)
    except (ValueError, TypeError):
        qty = 0

    inventory_id = f"INV-{clean_store}-{clean_prod}"

    dokumen_stok = {
        "_id": inventory_id,
        "store_id": clean_store,
        "product_id": clean_prod,
        "stock_qty": qty,
        "is_quarantined": bool(is_quarantined)
    }

    store_inventory.update_one(
        {"_id": inventory_id},
        {"$set": dokumen_stok},
        upsert=True
    )

    return dokumen_stok
