from datetime import datetime, timezone
import uuid
from database import db
from services.cart_service import calculate_cart, clean_text

master_stores = db["master_stores"]
master_products = db["master_products"]
master_categories = db["master_categories"]
store_inventory = db["store_inventory"]
vouchers = db["vouchers"]
transactions = db["transactions"]
petty_cash = db["petty_cash"]


# =========================================================================
# 0. KATALOG PRODUK KASIR (POS CATALOG)
# =========================================================================

def get_pos_catalog(store_id):
    """
    Mengambil katalog produk aktif untuk tampilan kasir pada cabang tertentu:
    - Melampirkan ketersediaan stok fisik (stock_qty) di store_inventory cabang.
    - Melampirkan nama kategori produk.
    - Menyembunyikan average_cost (HPP pusat) demi keamanan data.
    """
    clean_store = clean_text(store_id)
    products = list(master_products.find({"is_active": True}))
    categories = {c["_id"]: c.get("category_name", "Umum") for c in master_categories.find({})}

    inv_map = {}
    if clean_store:
        inv_list = list(store_inventory.find({"store_id": clean_store}))
        for inv in inv_list:
            inv_map[inv.get("product_id")] = inv.get("stock_qty", 0)

    catalog = []
    for p in products:
        p_id = p["_id"]
        cat_id = p.get("category_id", "")
        cat_name = categories.get(cat_id, "Umum")
        stock = inv_map.get(p_id, 0)
        catalog.append({
            "id": p_id,
            "_id": p_id,
            "name": p.get("product_name", ""),
            "product_name": p.get("product_name", ""),
            "barcode": p.get("barcode", ""),
            "category": cat_name,
            "category_id": cat_id,
            "price": float(p.get("base_price", 0.0)),
            "base_price": float(p.get("base_price", 0.0)),
            "stock": int(stock),
            "stock_qty": int(stock)
        })
    return catalog


# =========================================================================
# 1. ATOMIC CHECKOUT & EKSEKUSI TRANSAKSI KASIR
# =========================================================================

def execute_checkout(store_id, cashier_id, raw_items, voucher_code=None, payment_method="CASH", cash_tendered=None):
    """
    Zero-Trust Atomic Checkout:
    1. Memanggil mesin hitung internal (calculate_cart) untuk mendapatkan total yang sah.
    2. Menghitung uang kembalian (change_amount) jika pembayaran secara tunai (CASH).
    3. Memotong stok fisik di cabang secara atomic (rollback otomatis jika ada barang yang habis).
    4. Mengurangi kuota voucher jika voucher digunakan.
    5. Menyimpan dokumen transaksi lengkap ke koleksi 'transactions'.
    
    Mengembalikan: (trx_doc, error_message)
    """
    clean_cashier = clean_text(cashier_id)
    if not clean_cashier:
        clean_cashier = "SYSTEM"

    clean_payment = clean_text(payment_method).upper()
    if not clean_payment:
        clean_payment = "CASH"

    # 1. Kalkulasi angka resmi di backend menggunakan cart_service
    calc, err = calculate_cart(store_id, raw_items, voucher_code=voucher_code)
    if err:
        return None, err

    clean_store = calc["store_id"]
    grand_total = calc["grand_total"]
    items_to_deduct = calc["items"]

    # 2. Validasi pembayaran tunai & uang kembalian (jika ada cash_tendered)
    change_amount = 0.0
    paid_amount = grand_total
    if clean_payment == "CASH" and cash_tendered is not None:
        try:
            tendered = float(cash_tendered)
        except (ValueError, TypeError):
            return None, "Field 'cash_tendered' harus berupa angka!"

        if tendered < grand_total:
            return None, f"Uang tunai yang diserahkan (Rp {tendered:g}) kurang dari total belanja (Rp {grand_total:g})!"

        paid_amount = tendered
        change_amount = tendered - grand_total

    # 3. Potong stok fisik cabang secara atomic
    deducted_so_far = []
    for it in items_to_deduct:
        pid = it["product_id"]
        qty = it["qty"]

        update_res = store_inventory.update_one(
            {
                "store_id": clean_store,
                "product_id": pid,
                "stock_qty": {"$gte": qty}
            },
            {"$inc": {"stock_qty": -qty}}
        )

        if not update_res:
            # ROLLBACK stok yang sudah terlanjur dipotong sebelumnya
            for rb_pid, rb_qty in deducted_so_far:
                store_inventory.update_one(
                    {"store_id": clean_store, "product_id": rb_pid},
                    {"$inc": {"stock_qty": rb_qty}}
                )
            return None, f"Stok barang '{it['product_name']}' tiba-tiba habis saat checkout!"

        deducted_so_far.append((pid, qty))

    # 4. Potong kuota voucher jika digunakan
    if calc["voucher_code"]:
        vouchers.update_one(
            {"_id": calc["voucher_code"], "is_active": True},
            {"$inc": {"used_count": 1}}
        )

    # 5. Susun dokumen transaksi dengan snapshot harga & modal (Waktu Lokal Server)
    now_dt = datetime.now()
    now_str = now_dt.isoformat()
    unique_suffix = uuid.uuid4().hex[:6].upper()
    trx_id = f"TRX-{clean_store}-{now_dt.strftime('%y%m%d')}-{unique_suffix}"

    trx_doc = {
        "_id": trx_id,
        "transaction_id": trx_id,
        "store_id": clean_store,
        "cashier_id": clean_cashier,
        "items": calc["items"],
        "gross_subtotal": calc["gross_subtotal"],
        "total_promo_discount": calc["total_promo_discount"],
        "applied_promos": calc["applied_promos"],
        "voucher_code": calc["voucher_code"],
        "voucher_discount": calc["voucher_discount"],
        "grand_total": grand_total,
        "total_cogs": calc["total_cogs"],
        "gross_profit": calc["gross_profit"],
        "payment_method": clean_payment,
        "cash_tendered": paid_amount,
        "change_amount": change_amount,
        "status": "SUCCESS",
        "created_at": now_str,
        "voided_by": None,
        "void_reason": None,
        "voided_at": None
    }

    transactions.insert_one(trx_doc)
    return trx_doc, None


# =========================================================================
# 2. PEMBATALAN STRUK (TRANSACTION VOID & REVERSAL - TANPA KARANTINA)
# =========================================================================

def execute_void_transaction(transaction_id, voided_by, void_reason, manager_store_id=None):
    """
    Pembatalan transaksi oleh Manager cabang (Strict Store Manager Isolation):
    - Validasi keberadaan transaksi & alasan pembatalan ('void_reason').
    - Validasi isolasi cabang: transaction.store_id == manager_store_id.
      Jika berbeda, tolak dengan HTTP 403 (Forbidden).
    - Reversal stok: Mengembalikan kuantitas barang langsung ke 'stock_qty' reguler di store_inventory.
      (Fitur karantina stok DIHAPUS SEPENUHNYA sesuai arsitektur ritel).
    - Reversal voucher: Kembalikan kuota voucher (used_count - 1).
    - Tandai status transaksi menjadi 'VOIDED', serta catat voided_by, void_reason, dan voided_at.
    
    Mengembalikan: (updated_trx, error_message, status_code)
    """
    clean_trx_id = clean_text(transaction_id)
    clean_reason = clean_text(void_reason)
    clean_manager = clean_text(voided_by)
    clean_manager_store = clean_text(manager_store_id)

    if not clean_reason:
        return None, "Alasan pembatalan ('void_reason') wajib diisi!", 400

    trx = transactions.find_one({"_id": clean_trx_id})
    if not trx:
        return None, f"Transaksi dengan ID '{clean_trx_id}' tidak ditemukan!", 404

    if trx.get("status") == "VOIDED":
        return None, f"Transaksi '{clean_trx_id}' sudah pernah dibatalkan sebelumnya!", 400

    store_id = trx.get("store_id")

    # Validasi isolasi cabang: Manajer hanya boleh membatalkan transaksi di cabangnya sendiri
    if clean_manager_store and store_id != clean_manager_store:
        return None, "Akses ditolak: Anda hanya dapat membatalkan transaksi di cabang Anda sendiri.", 403

    # 1. Reversal Stok Fisik Cabang Langsung ke stock_qty Normal
    for it in trx.get("items", []):
        pid = it["product_id"]
        qty = it["qty"]
        store_inventory.update_one(
            {"store_id": store_id, "product_id": pid},
            {"$inc": {"stock_qty": qty}}
        )

    # 2. Reversal Kuota Voucher
    vch_code = trx.get("voucher_code")
    if vch_code:
        vouchers.update_one(
            {"_id": vch_code},
            {"$inc": {"used_count": -1}}
        )

    # 3. Update status transaksi menjadi VOIDED
    now_str = datetime.now().isoformat()
    transactions.update_one(
        {"_id": clean_trx_id},
        {
            "$set": {
                "status": "VOIDED",
                "voided_by": clean_manager,
                "void_reason": clean_reason,
                "voided_at": now_str
            }
        }
    )

    trx["status"] = "VOIDED"
    trx["voided_by"] = clean_manager
    trx["void_reason"] = clean_reason
    trx["voided_at"] = now_str

    return trx, None, 200


# =========================================================================
# 3. RIWAYAT TRANSAKSI HARIAN KASIR & SUMMARY PENDAPATAN (ISOLASI)
# =========================================================================

def get_today_transactions_summary(cashier_id=None, store_id=None, role="CASHIER"):
    """
    Mengambil daftar transaksi hari ini (00:00:00 s/d 23:59:59) dan ringkasan pendapatan:
    - Jika role 'KASIR' / 'CASHIER': dipaksa filter cashier_id milik kasir yang login.
    - Jika role 'MANAGER' / 'ADMIN_HQ': menampilkan seluruh transaksi cabang terkait.
    - Rangkuman summary HANYA menghitung transaksi dengan status 'SUCCESS' (mengabaikan 'VOIDED').
    
    Mengembalikan dictionary: { "data": list_transaksi, "summary": { "total_transactions": int, "total_revenue": float } }
    """
    now_local = datetime.now()
    today_prefix = now_local.strftime("%Y-%m-%d")
    today_start = f"{today_prefix}T00:00:00"
    today_end = f"{today_prefix}T23:59:59.999999"

    query = {
        "created_at": {"$gte": today_start, "$lte": today_end}
    }

    clean_store = clean_text(store_id)
    if clean_store:
        query["store_id"] = clean_store

    clean_role = (role or "KASIR").upper()
    if clean_role in ["KASIR", "CASHIER"]:
        clean_cashier = clean_text(cashier_id)
        if clean_cashier:
            query["cashier_id"] = clean_cashier

    docs = list(transactions.find(query))

    # Agregasi hanya untuk transaksi yang sah (status SUCCESS)
    success_docs = [d for d in docs if d.get("status") == "SUCCESS"]
    total_count = len(success_docs)
    total_rev = sum([float(d.get("grand_total", 0.0)) for d in success_docs])

    return {
        "data": docs,
        "summary": {
            "total_transactions": total_count,
            "total_revenue": total_rev
        }
    }


# =========================================================================
# 4. KAS KASIR / PETTY CASH (TAB 3)
# =========================================================================

def create_petty_cash(store_id, cashier_id, cash_type, amount, description):
    """
    Menyimpan catatan kas masuk / kas keluar (petty cash) laci kasir:
    - store_id: ID cabang toko (string, required)
    - cashier_id: ID/username kasir yang bertugas (string, required)
    - cash_type: Tipe mutasi wajib 'IN' atau 'OUT'
    - amount: Nominal mutasi kas (float > 0)
    - description: Catatan mutasi (string, required)
    
    Mengembalikan: (petty_cash_doc, error_message)
    """
    clean_store = clean_text(store_id)
    if not clean_store:
        return None, "Field 'store_id' wajib diisi!"

    clean_cashier = clean_text(cashier_id)
    if not clean_cashier:
        return None, "Field 'cashier_id' wajib diisi!"

    clean_type = clean_text(cash_type).upper()
    if clean_type not in ["IN", "OUT"]:
        return None, "Tipe mutasi kas ('type') hanya boleh 'IN' (Kas Masuk) atau 'OUT' (Kas Keluar)!"

    try:
        float_amt = float(amount)
    except (ValueError, TypeError):
        return None, "Field 'amount' (nominal) harus berupa angka valid!"

    if float_amt <= 0:
        return None, "Nominal mutasi kas ('amount') harus lebih besar dari 0!"

    clean_desc = clean_text(description)
    if not clean_desc:
        return None, "Keterangan mutasi kas ('description') wajib diisi!"

    now_dt = datetime.now()
    unique_id = uuid.uuid4().hex[:6].upper()
    pc_id = f"PC-{clean_store}-{now_dt.strftime('%y%m%d%H%M%S')}-{unique_id}"

    doc = {
        "_id": pc_id,
        "store_id": clean_store,
        "cashier_id": clean_cashier,
        "type": clean_type,
        "amount": float_amt,
        "description": clean_desc,
        "created_at": now_dt.isoformat()
    }

    petty_cash.insert_one(doc)
    return doc, None


def get_today_petty_cash(cashier_id=None, store_id=None, role="CASHIER"):
    """
    Mengambil data mutasi kas laci kasir hari ini (00:00:00 s/d 23:59:59):
    - Kasir hanya dapat melihat riwayat mutasi miliknya sendiri hari ini.
    - Manager dan Admin dapat melihat seluruh mutasi kas di cabang terkait.
    - Mengembalikan data beserta ringkasan (total_in, total_out, net_balance).
    """
    now_local = datetime.now()
    today_prefix = now_local.strftime("%Y-%m-%d")
    today_start = f"{today_prefix}T00:00:00"
    today_end = f"{today_prefix}T23:59:59.999999"

    query = {
        "created_at": {"$gte": today_start, "$lte": today_end}
    }

    clean_store = clean_text(store_id)
    if clean_store:
        query["store_id"] = clean_store

    clean_role = (role or "KASIR").upper()
    if clean_role in ["KASIR", "CASHIER"]:
        clean_cashier = clean_text(cashier_id)
        if clean_cashier:
            query["cashier_id"] = clean_cashier

    docs = list(petty_cash.find(query))

    total_in = sum([float(d.get("amount", 0.0)) for d in docs if d.get("type") == "IN"])
    total_out = sum([float(d.get("amount", 0.0)) for d in docs if d.get("type") == "OUT"])
    net_balance = total_in - total_out

    return {
        "data": docs,
        "summary": {
            "total_in": total_in,
            "total_out": total_out,
            "net_balance": net_balance
        }
    }


# =========================================================================
# 3. UTILITAS CETAK & DOWNLOAD STRUK (RECEIPT FORMATTER)
# =========================================================================

def get_transaction_by_id(transaction_id):
    """
    Mengambil data 1 transaksi berdasarkan ID.
    """
    clean_id = clean_text(transaction_id)
    if not clean_id:
        return None
    return transactions.find_one({"_id": clean_id})


def generate_receipt_text(transaction_id):
    """
    Menghasilkan teks struk kasir format thermal printer (standar POS):
    Lengkap dengan header toko, rincian barang, diskon, grand total, uang tunai,
    kembalian, dan footer toko dari master_stores.
    
    Mengembalikan: (receipt_text, error_message)
    """
    trx = get_transaction_by_id(transaction_id)
    if not trx:
        return None, f"Transaksi dengan ID '{transaction_id}' tidak ditemukan!"

    store = master_stores.find_one({"_id": trx["store_id"]}) or {}
    receipt_cfg = store.get("receipt_config", {})
    header_text = receipt_cfg.get("header", store.get("store_name", "TOKO KITA"))
    footer_text = receipt_cfg.get("footer", "Terima kasih atas kunjungan Anda.")

    line_separator = "=" * 38
    dash_separator = "-" * 38

    lines = []
    lines.append(header_text.center(38))
    if store.get("address"):
        lines.append(store["address"][:38].center(38))
    lines.append(line_separator)
    lines.append(f"No. Invoice : {trx['_id']}")
    lines.append(f"Waktu       : {trx['created_at'][:19].replace('T', ' ')}")
    lines.append(f"Kasir       : {trx.get('cashier_id', '-')}")
    lines.append(f"Status      : {trx.get('status', 'SUCCESS')}")
    lines.append(dash_separator)

    # Rincian Barang
    for it in trx.get("items", []):
        name = it["product_name"][:20]
        qty_price = f"{it['qty']}x {int(it['base_price']):,}"
        total_line = f"{int(it['line_gross']):,}"
        lines.append(f"{name:<20} {qty_price:>17}")
        lines.append(f"{'':<20} {total_line:>17}")

    lines.append(dash_separator)
    lines.append(f"{'Subtotal':<20} Rp {int(trx['gross_subtotal']):>14,}")

    if trx.get("total_promo_discount", 0) > 0:
        lines.append(f"{'Diskon Promo':<20} -Rp {int(trx['total_promo_discount']):>13,}")

    if trx.get("voucher_discount", 0) > 0:
        vch = trx.get("voucher_code", "VOUCHER")
        lines.append(f"{f'Voucher ({vch})':<20} -Rp {int(trx['voucher_discount']):>13,}")

    lines.append(line_separator)
    lines.append(f"{'GRAND TOTAL':<20} Rp {int(trx['grand_total']):>14,}")
    lines.append(f"{'Metode Bayar':<20} {trx.get('payment_method', 'CASH'):>17}")

    if trx.get("payment_method") == "CASH" and trx.get("cash_tendered"):
        lines.append(f"{'Tunai':<20} Rp {int(trx['cash_tendered']):>14,}")
        lines.append(f"{'Kembalian':<20} Rp {int(trx.get('change_amount', 0)):>14,}")

    lines.append(line_separator)
    lines.append(footer_text.center(38))
    lines.append("\n")

    return "\n".join(lines), None
