from datetime import datetime, timezone
import uuid
from database import db
from services.cart_service import calculate_cart, clean_text

master_stores = db["master_stores"]
store_inventory = db["store_inventory"]
vouchers = db["vouchers"]
transactions = db["transactions"]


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

    # 5. Susun dokumen transaksi dengan snapshot harga & modal
    now_dt = datetime.now(timezone.utc)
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
# 2. PEMBATALAN STRUK (TRANSACTION VOID & REVERSAL)
# =========================================================================

def execute_void_transaction(transaction_id, voided_by, void_reason, return_to_quarantine=False):
    """
    Pembatalan transaksi oleh Manager/Admin HQ:
    - Reversal stok:
      * return_to_quarantine == False -> Kembalikan ke stock_qty reguler siap jual.
      * return_to_quarantine == True  -> Masukkan ke quarantined_qty dan aktifkan is_quarantined = True.
    - Reversal voucher: Kembalikan kuota voucher (used_count - 1).
    - Tandai transaksi sebagai VOIDED.
    
    Mengembalikan: (updated_trx, error_message)
    """
    clean_trx_id = clean_text(transaction_id)
    clean_reason = clean_text(void_reason)
    clean_manager = clean_text(voided_by)

    if not clean_reason:
        return None, "Alasan pembatalan ('void_reason') wajib diisi!"

    trx = transactions.find_one({"_id": clean_trx_id})
    if not trx:
        return None, f"Transaksi dengan ID '{clean_trx_id}' tidak ditemukan!"

    if trx.get("status") == "VOIDED":
        return None, f"Transaksi '{clean_trx_id}' sudah pernah dibatalkan sebelumnya!"

    store_id = trx.get("store_id")

    # 1. Reversal Stok Fisik Cabang
    for it in trx.get("items", []):
        pid = it["product_id"]
        qty = it["qty"]

        if return_to_quarantine:
            # Barang retur rusak/cacat -> masukkan ke karantina
            store_inventory.update_one(
                {"store_id": store_id, "product_id": pid},
                {
                    "$inc": {"quarantined_qty": qty},
                    "$set": {"is_quarantined": True}
                }
            )
        else:
            # Batal belanja biasa -> kembalikan ke stok reguler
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
    now_str = datetime.now(timezone.utc).isoformat()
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

    return trx, None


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
