from datetime import datetime, timezone
import uuid
from bson import ObjectId
from database import db
from services.cart_service import calculate_cart, clean_text
from services.midtrans_service import (
    create_snap_transaction,
    check_midtrans_status,
    cancel_or_refund_midtrans_transaction,
    get_midtrans_client_key
)

master_stores = db["master_stores"]
master_products = db["master_products"]
master_categories = db["master_categories"]
store_inventory = db["store_inventory"]
vouchers = db["vouchers"]
transactions = db["transactions"]
register_sessions = db["register_sessions"]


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

    # Validasi Sesi Kasir: Wajib memiliki sesi berstatus OPEN
    active_session = register_sessions.find_one({"cashier_id": clean_cashier, "status": "OPEN"})
    if not active_session:
        return None, "Buka sesi kasir terlebih dahulu"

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
        "session_id": str(active_session.get("session_id", active_session.get("_id"))),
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
# 1B. MIDTRANS PAYMENT GATEWAY INTEGRATION (AMAN & WAJIB VERIFIKASI)
# =========================================================================

def initiate_midtrans_checkout(store_id, cashier_id, raw_items, voucher_code=None):
    """
    Inisialisasi Transaksi Pembayaran Online via Midtrans Snap:
    1. Validasi sesi kasir aktif (OPEN).
    2. Hitung ulang total belanja secara aman dengan calculate_cart.
    3. Generate Order ID unik (TRX-{store_id}-{YYMMDD}-{SUFFIX}).
    4. Minta Snap Token ke API Midtrans Sandbox.
    5. Mengembalikan snap_token, order_id, grand_total, dan client_key untuk membuka panel Midtrans di kasir.
    """
    clean_cashier = clean_text(cashier_id) or "SYSTEM"
    active_session = register_sessions.find_one({"cashier_id": clean_cashier, "status": "OPEN"})
    if not active_session:
        return None, "Buka sesi kasir terlebih dahulu sebelum memulai transaksi."

    calc, err = calculate_cart(store_id, raw_items, voucher_code=voucher_code)
    if err:
        return None, err

    clean_store = calc["store_id"]
    grand_total = calc["grand_total"]

    if grand_total <= 0:
        return None, "Total belanja harus lebih besar dari Rp 0 untuk pembayaran Midtrans."

    now_dt = datetime.now()
    unique_suffix = uuid.uuid4().hex[:6].upper()
    order_id = f"TRX-{clean_store}-{now_dt.strftime('%y%m%d')}-{unique_suffix}"

    customer_details = {
        "first_name": f"Kasir {clean_cashier}",
        "email": f"{clean_cashier}@pos-kapita.local"
    }

    token, redirect_url, midtrans_err = create_snap_transaction(
        order_id=order_id,
        gross_amount=grand_total,
        items=calc["items"],
        customer_details=customer_details
    )

    if midtrans_err or not token:
        return None, midtrans_err or "Gagal membuat Snap token Midtrans."

    return {
        "order_id": order_id,
        "token": token,
        "redirect_url": redirect_url,
        "grand_total": grand_total,
        "client_key": get_midtrans_client_key(),
        "store_id": clean_store
    }, None


def verify_and_finish_midtrans_checkout(store_id, cashier_id, order_id, raw_items, voucher_code=None, payment_result=None):
    """
    Verifikasi Server-to-Server dan Finalisasi Transaksi Midtrans:
    AMAN: Sistem tidak langsung percaya pada frontend, melainkan wajib mengecek status
    resmi langsung ke API Midtrans (GET /v2/{order_id}/status).
    
    Hanya jika status Midtrans bernilai 'settlement' atau 'capture' (dengan fraud_status 'accept'),
    maka stok fisik dipotong secara atomic, kuota voucher dikurangi, dan transaksi disimpan.
    """
    clean_cashier = clean_text(cashier_id) or "SYSTEM"
    clean_order_id = clean_text(order_id)
    if not clean_order_id:
        return None, "Parameter 'order_id' wajib disertakan.", 400

    active_session = register_sessions.find_one({"cashier_id": clean_cashier, "status": "OPEN"})
    if not active_session:
        return None, "Buka sesi kasir terlebih dahulu.", 400

    # Cek apakah transaksi sudah pernah tersimpan sebelumnya
    existing_trx = transactions.find_one({"_id": clean_order_id})
    if existing_trx and existing_trx.get("status") == "SUCCESS":
        return existing_trx, None, 200

    # 1. Pengecekan Status Riil Langsung ke Midtrans Server (Server-to-Server Verification)
    status_code, status_data, err_msg = check_midtrans_status(clean_order_id)
    if status_code != 200 or not status_data:
        # Jika Midtrans mengembalikan status error / not found
        return None, f"Verifikasi Midtrans gagal: {err_msg or 'Transaksi tidak ditemukan di server Midtrans'}.", 400

    trx_status = (status_data.get("transaction_status") or "").lower()
    fraud_status = (status_data.get("fraud_status") or "accept").lower()

    # Validasi Status Pembayaran
    if trx_status not in ["settlement", "capture"] or fraud_status not in ["accept", ""]:
        if trx_status == "pending":
            return None, "Pembayaran masih berstatus PENDING di Midtrans. Pelanggan belum menyelesaikan pembayaran.", 400
        return None, f"Pembayaran Midtrans tidak valid atau gagal (Status: {trx_status}, Fraud: {fraud_status}). Transaksi tidak dapat disimpan.", 400

    # 2. Kalkulasi Ulang Resmi di Backend
    calc, err = calculate_cart(store_id, raw_items, voucher_code=voucher_code)
    if err:
        return None, err, 400

    clean_store = calc["store_id"]
    grand_total = calc["grand_total"]
    items_to_deduct = calc["items"]

    # 3. Potong Stok Fisik Cabang Secara Atomic dengan Reversal Rollback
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
            for rb_pid, rb_qty in deducted_so_far:
                store_inventory.update_one(
                    {"store_id": clean_store, "product_id": rb_pid},
                    {"$inc": {"stock_qty": rb_qty}}
                )
            return None, f"Stok barang '{it['product_name']}' tidak mencukupi saat proses finalisasi!", 400

        deducted_so_far.append((pid, qty))

    # 4. Potong Kuota Voucher jika Digunakan
    if calc["voucher_code"]:
        vouchers.update_one(
            {"_id": calc["voucher_code"], "is_active": True},
            {"$inc": {"used_count": 1}}
        )

    # 5. Susun Dokumen Transaksi Midtrans Lengkap
    now_dt = datetime.now()
    now_str = now_dt.isoformat()
    pay_type_detail = status_data.get("payment_type") or "midtrans"

    trx_doc = {
        "_id": clean_order_id,
        "transaction_id": clean_order_id,
        "session_id": str(active_session.get("session_id", active_session.get("_id"))),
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
        "payment_method": "MIDTRANS",
        "payment_type": pay_type_detail,
        "cash_tendered": grand_total,
        "change_amount": 0.0,
        "status": "SUCCESS",
        "created_at": now_str,
        "voided_by": None,
        "void_reason": None,
        "voided_at": None,
        "midtrans_data": status_data
    }

    transactions.insert_one(trx_doc)
    return trx_doc, None, 201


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

    # Pengecekan Midtrans Fail-Safe: Jika payment_method / payment_type adalah Midtrans atau Online
    pay_type = (trx.get("payment_type") or trx.get("payment_method") or "").strip().lower()
    if pay_type in ["midtrans", "online"] or "midtrans" in pay_type:
        amount = float(trx.get("grand_total", 0.0))
        success, refund_res, status_code = cancel_or_refund_midtrans_transaction(
            clean_trx_id,
            amount=amount,
            reason=f"Void oleh {clean_manager}: {clean_reason}"
        )
        if not success:
            # FAIL-SAFE: Jika response Midtrans BUKAN 200, kembalikan error ke frontend (Refund/Cancel gagal).
            # JANGAN ubah apapun di database.
            return None, f"Refund/Cancel Midtrans gagal: {refund_res}", 400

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

def get_today_transactions_summary(cashier_id=None, store_id=None, role="KASIR"):
    """
    Mengambil daftar transaksi hari ini (00:00:00 s/d 23:59:59) dan ringkasan pendapatan:
    - Jika role 'KASIR': dipaksa filter cashier_id milik kasir yang login.
    - Jika role 'MANAGER' / 'ADMIN_PRODUK': menampilkan seluruh transaksi cabang terkait.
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
    if clean_role == "KASIR":
        clean_cashier = clean_text(cashier_id)
        if clean_cashier:
            # Filter HANYA transaksi dari session_id yang sedang aktif saat ini
            active_session = register_sessions.find_one({"cashier_id": clean_cashier, "status": "OPEN"})
            if active_session:
                sess_id_raw = active_session.get("session_id", active_session.get("_id"))
                sess_id_str = str(sess_id_raw)
                query = {
                    "session_id": {"$in": [sess_id_raw, sess_id_str]}
                }
                if clean_store:
                    query["store_id"] = clean_store
            else:
                return {
                    "data": [],
                    "summary": {
                        "total_transactions": 0,
                        "total_revenue": 0.0
                    }
                }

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
# 4. REGISTER SESSIONS KASIR (BUKA / TUTUP SESI KASIR)
# =========================================================================

def serialize_session(doc, total_cash=None, total_digital=None):
    """
    Serialisasi dokumen register session agar aman dikirim sebagai JSON.
    """
    if not doc:
        return None
    session_id_val = doc.get("session_id") or doc.get("_id")
    start_time_val = doc.get("start_time")
    if hasattr(start_time_val, "isoformat"):
        start_time_str = start_time_val.isoformat()
    else:
        start_time_str = str(start_time_val) if start_time_val else None

    end_time_val = doc.get("end_time")
    if hasattr(end_time_val, "isoformat"):
        end_time_str = end_time_val.isoformat()
    elif end_time_val:
        end_time_str = str(end_time_val)
    else:
        end_time_str = None

    tc = doc.get("total_cash", 0) if total_cash is None else total_cash
    td = doc.get("total_digital", 0) if total_digital is None else total_digital

    return {
        "_id": str(doc.get("_id", session_id_val)),
        "session_id": str(session_id_val),
        "cashier_id": doc.get("cashier_id"),
        "store_id": doc.get("store_id"),
        "start_time": start_time_str,
        "end_time": end_time_str,
        "status": doc.get("status", "OPEN"),
        "total_cash": int(tc),
        "total_digital": int(td)
    }


def get_cashier_session_status(cashier_id):
    """
    Mengecek apakah kasir saat ini memiliki sesi berstatus OPEN:
    - Jika ada, hitung agregasi real-time dari tabel transactions khusus sesi tersebut.
    - Mengembalikan (serialized_session, total_cash, total_digital).
    - Jika tidak ada, mengembalikan (None, 0, 0).
    """
    clean_cashier = clean_text(cashier_id)
    if not clean_cashier:
        return None, 0, 0

    session = register_sessions.find_one({"cashier_id": clean_cashier, "status": "OPEN"})
    if not session:
        return None, 0, 0

    sess_id_raw = session.get("session_id", session.get("_id"))
    sess_id_str = str(sess_id_raw)

    trx_list = list(transactions.find({
        "session_id": {"$in": [sess_id_raw, sess_id_str]},
        "status": "SUCCESS"
    }))

    total_cash = int(round(sum([float(t.get("grand_total", 0)) for t in trx_list if (t.get("payment_method") or "").upper() == "CASH"])))
    total_digital = int(round(sum([float(t.get("grand_total", 0)) for t in trx_list if (t.get("payment_method") or "").upper() != "CASH"])))

    serialized = serialize_session(session, total_cash=total_cash, total_digital=total_digital)
    return serialized, total_cash, total_digital


def open_cashier_session(cashier_id, store_id=None):
    """
    Membuka sesi kasir baru:
    - Menolak jika kasir masih memiliki sesi berstatus OPEN.
    - Menyimpan dokumen baru ke register_sessions dengan status OPEN.
    """
    clean_cashier = clean_text(cashier_id)
    if not clean_cashier:
        return None, "ID kasir tidak valid!"

    clean_store = clean_text(store_id)

    existing = register_sessions.find_one({"cashier_id": clean_cashier, "status": "OPEN"})
    if existing:
        return None, "Kasir masih memiliki sesi aktif yang belum ditutup."

    sess_id = ObjectId()
    now_dt = datetime.now()
    doc = {
        "_id": sess_id,
        "session_id": sess_id,
        "cashier_id": clean_cashier,
        "store_id": clean_store,
        "start_time": now_dt,
        "end_time": None,
        "status": "OPEN",
        "total_cash": 0,
        "total_digital": 0
    }
    register_sessions.insert_one(doc)
    return serialize_session(doc), None


def close_cashier_session(cashier_id):
    """
    Menutup sesi kasir yang sedang OPEN:
    - Set status menjadi CLOSED dan set end_time.
    - Hitung dan simpan permanen total_cash dan total_digital dari transaksi di sesi tersebut.
    """
    clean_cashier = clean_text(cashier_id)
    if not clean_cashier:
        return None, "ID kasir tidak valid!"

    session = register_sessions.find_one({"cashier_id": clean_cashier, "status": "OPEN"})
    if not session:
        return None, "Tidak ada sesi aktif yang dapat ditutup."

    sess_id_raw = session.get("session_id", session.get("_id"))
    sess_id_str = str(sess_id_raw)

    trx_list = list(transactions.find({
        "session_id": {"$in": [sess_id_raw, sess_id_str]},
        "status": "SUCCESS"
    }))

    final_cash = int(round(sum([float(t.get("grand_total", 0)) for t in trx_list if (t.get("payment_method") or "").upper() == "CASH"])))
    final_digital = int(round(sum([float(t.get("grand_total", 0)) for t in trx_list if (t.get("payment_method") or "").upper() != "CASH"])))

    end_dt = datetime.now()
    register_sessions.update_one(
        {"_id": session["_id"]},
        {
            "$set": {
                "status": "CLOSED",
                "end_time": end_dt,
                "total_cash": final_cash,
                "total_digital": final_digital
            }
        }
    )

    session["status"] = "CLOSED"
    session["end_time"] = end_dt
    session["total_cash"] = final_cash
    session["total_digital"] = final_digital

    return serialize_session(session), None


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
