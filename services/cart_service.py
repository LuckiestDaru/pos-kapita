from datetime import datetime, timezone
from database import db

master_products = db["master_products"]
store_inventory = db["store_inventory"]
master_promo = db["master_promo"]
promotions = master_promo
master_voucher = db["master_voucher"]
vouchers = master_voucher


# =========================================================================
# 1. UTILITAS SANITASI & PARSING
# =========================================================================

def clean_text(value):
    """
    Proteksi NoSQL Injection:
    Hanya menerima string murni, membuang whitespace di awal dan akhir.
    Raw data dipertahankan tanpa html.escape().
    """
    if isinstance(value, str):
        return value.strip()
    return ""


def parse_iso_datetime(dt_str):
    """
    Helper untuk memvalidasi dan memparsing ISO 8601 datetime string.
    Mengembalikan datetime object timezone-aware (UTC) jika valid, atau None jika format salah.
    """
    if not isinstance(dt_str, str):
        return None
    cleaned = dt_str.strip()
    try:
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


# =========================================================================
# 2. FUNGSI VALIDASI INPUT & KETERSEDIAAN STOK
# =========================================================================

def validate_cart_input(store_id, raw_items):
    """
    Validasi awal payload keranjang belanja:
    - store_id wajib ada dan bertipe string.
    - raw_items wajib berupa list minimal 1 item.
    - Otomatis menggabungkan qty jika ada product_id yang duplikat di keranjang.
    
    Mengembalikan: (clean_store_id, consolidated_items, error_message)
    """
    clean_store = clean_text(store_id)
    if not clean_store:
        return None, None, "Field 'store_id' wajib diisi!"

    if not isinstance(raw_items, list) or len(raw_items) == 0:
        return None, None, "Field 'items' wajib berupa list dan minimal berisi 1 item belanjaan!"

    item_qty_map = {}
    for it in raw_items:
        if not isinstance(it, dict):
            return None, None, "Setiap item di dalam 'items' harus berupa objek dictionary!"

        pid = clean_text(it.get("product_id"))
        if not pid:
            return None, None, "Field 'product_id' pada items tidak boleh kosong!"

        try:
            qty = int(it.get("qty", 0))
        except (ValueError, TypeError):
            return None, None, f"Field 'qty' untuk produk '{pid}' harus berupa angka bulat!"

        if qty < 1:
            return None, None, f"Field 'qty' untuk produk '{pid}' harus minimal 1!"

        item_qty_map[pid] = item_qty_map.get(pid, 0) + qty

    consolidated_items = [{"product_id": pid, "qty": qty} for pid, qty in item_qty_map.items()]
    return clean_store, consolidated_items, None


def fetch_cart_products_and_stock(store_id, consolidated_items):
    """
    Memvalidasi ketersediaan produk di katalog pusat (master_products)
    dan stok fisik di cabang (store_inventory). Menolak barang yang sedang dikarantina.
    Menyiapkan in-memory item tracker untuk kalkulasi diskon.
    
    Mengembalikan: (item_map, error_message)
    """
    item_map = {}

    for it in consolidated_items:
        pid = it["product_id"]
        qty = it["qty"]

        # 1. Cek produk di katalog pusat
        prod = master_products.find_one({"_id": pid})
        if not prod or not prod.get("is_active", False):
            return None, f"Produk '{pid}' tidak ditemukan atau sedang dinonaktifkan di master_products!"

        # 2. Cek stok fisik di cabang toko terkait
        inv = store_inventory.find_one({"store_id": store_id, "product_id": pid})
        if not inv:
            return None, f"Catatan stok untuk produk '{pid}' tidak ditemukan di cabang '{store_id}'!"

        if inv.get("is_quarantined", False):
            return None, f"Produk '{pid}' ({prod.get('product_name')}) sedang dalam status KARANTINA di cabang '{store_id}' dan tidak boleh dijual!"

        available_stock = int(inv.get("stock_qty", 0))
        if available_stock < qty:
            return None, f"Stok tidak mencukupi untuk produk '{prod.get('product_name')}'! Diminta: {qty}, Tersedia: {available_stock}."

        base_price = float(prod.get("base_price", 0.0))
        average_cost = float(prod.get("average_cost", 0.0))
        line_gross = qty * base_price

        item_map[pid] = {
            "product_id": pid,
            "product_name": prod.get("product_name", pid),
            "qty": qty,
            "available_qty": qty,  # Tracker unit yang belum terkunci promo
            "base_price": base_price,
            "average_cost": average_cost,
            "line_gross": line_gross,
            "discount_amount": 0.0
        }

    return item_map, None


# =========================================================================
# 3. MESIN DISKON: 4-TIER WATERFALL & NON-STACKING LOCK
# =========================================================================

def apply_promotions_waterfall(item_map, now_dt):
    """
    Mengevaluasi promo berurutan: Tier 1 (Combo) -> Tier 2 (Wholesale) -> Tier 3 (Direct).
    Menggunakan algoritma Non-Stacking Quantity Lock:
    Unit yang sudah dikunci oleh promo tier lebih tinggi tidak boleh dipakai di tier berikutnya.
    
    Mengembalikan: (total_promo_discount, applied_promos)
    """
    cart_pids = list(item_map.keys())

    # Ambil semua promo aktif yang produknya bersentuhan dengan keranjang
    raw_promos = list(promotions.find({
        "is_active": True,
        "involved_product_ids": {"$in": cart_pids}
    }))

    # Filter rentang tanggal berlaku (valid_from <= now <= valid_until)
    active_promos = []
    for p in raw_promos:
        p_from = parse_iso_datetime(p.get("valid_from", ""))
        p_until = parse_iso_datetime(p.get("valid_until", ""))
        if p_from and p_until and (p_from <= now_dt <= p_until):
            active_promos.append(p)

    # Urutkan secara tegas: Tier 1, lalu Tier 2, lalu Tier 3
    active_promos.sort(key=lambda x: int(x.get("priority_tier", 99)))

    total_promo_discount = 0.0
    applied_promos = []

    for promo in active_promos:
        tier = promo.get("priority_tier", 3)
        reward = promo.get("reward", {})
        reward_type = reward.get("reward_type")
        discount_value = float(reward.get("discount_value") or reward.get("discount_amount") or 0.0)
        free_items = reward.get("free_items", [])
        applies_to_multiply = reward.get("applies_to_multiply", True)

        # a. Hitung kebutuhan unit per 1x paket promo
        required_map = {}
        for cond in promo.get("conditions", []):
            c_pid = cond["product_id"]
            required_map[c_pid] = required_map.get(c_pid, 0) + int(cond.get("min_qty", 1))

        if reward_type == "FREE_PRODUCT":
            for f_item in free_items:
                f_pid = f_item["product_id"]
                required_map[f_pid] = required_map.get(f_pid, 0) + int(f_item.get("free_qty", 1))

        # b. Cek apakah setiap barang di required_map tersedia unit bebasnya (available_qty)
        can_apply = True
        for req_pid, req_qty in required_map.items():
            if req_pid not in item_map:
                can_apply = False
                break
            if item_map[req_pid]["available_qty"] < req_qty:
                can_apply = False
                break

        if not can_apply:
            continue

        # c. Hitung berapa kali paket promo dapat diterapkan (multiplier)
        multipliers = [
            item_map[req_pid]["available_qty"] // req_qty
            for req_pid, req_qty in required_map.items()
        ]
        multiplier = min(multipliers)
        if not applies_to_multiply:
            multiplier = min(multiplier, 1)

        if multiplier < 1:
            continue

        # d. Kunci unit (Lock) agar tidak terkena diskon ganda di tier bawahnya
        for req_pid, req_qty in required_map.items():
            locked_units = req_qty * multiplier
            item_map[req_pid]["available_qty"] -= locked_units

        # e. Hitung nominal rupiah diskon promo
        if reward_type == "PERCENTAGE":
            base_sum = sum(
                cond["min_qty"] * item_map[cond["product_id"]]["base_price"]
                for cond in promo.get("conditions", [])
            )
            package_discount = (base_sum * (discount_value / 100.0)) * multiplier
        elif reward_type in ["NOMINAL_OFF", "DISCOUNT_AMOUNT"]:
            package_discount = discount_value * multiplier
        elif reward_type == "FIXED_PRICE":
            base_sum = sum(
                cond["min_qty"] * item_map[cond["product_id"]]["base_price"]
                for cond in promo.get("conditions", [])
            )
            package_discount = max(0.0, base_sum - discount_value) * multiplier
        elif reward_type == "FREE_PRODUCT":
            package_discount = sum(
                f_it["free_qty"] * item_map[f_it["product_id"]]["base_price"]
                for f_it in free_items
            ) * multiplier
        else:
            package_discount = 0.0

        total_promo_discount += package_discount
        applied_promos.append({
            "promo_id": promo.get("_id"),
            "promo_name": promo.get("promo_name"),
            "tier": tier,
            "reward_type": reward_type,
            "multiplier": multiplier,
            "discount_amount": package_discount
        })

    return total_promo_discount, applied_promos


def apply_cart_voucher(voucher_code, net_merchandise_subtotal, now_dt):
    """
    Evaluasi Tier 4: Diskon Struk menggunakan Kupon Voucher.
    Aturan: No Change Given (diskon voucher tidak boleh melebihi net subtotal belanja).
    
    Mengembalikan: (clean_code, voucher_discount, error_message)
    """
    clean_code = clean_text(voucher_code).upper()
    if not clean_code:
        return None, 0.0, None

    vch = vouchers.find_one({"_id": clean_code})
    if not vch or not vch.get("is_active", False):
        return None, 0.0, f"Kode voucher '{clean_code}' tidak valid atau sudah tidak aktif!"

    # Validasi masa berlaku
    v_from = parse_iso_datetime(vch.get("valid_from", ""))
    v_until = parse_iso_datetime(vch.get("valid_until", ""))
    if not (v_from and v_until and (v_from <= now_dt <= v_until)):
        return None, 0.0, f"Voucher '{clean_code}' sudah kadaluwarsa atau belum mulai berlaku!"

    # Validasi kuota
    quota = vch.get("quota")
    used_count = int(vch.get("used_count", 0))
    if quota is not None and used_count >= quota:
        return None, 0.0, f"Kuota pemakaian voucher '{clean_code}' sudah habis!"

    # Validasi syarat minimal pembelian
    min_purchase = float(vch.get("min_purchase", 0.0))
    if net_merchandise_subtotal < min_purchase:
        return None, 0.0, f"Syarat minimal pembelian untuk voucher '{clean_code}' adalah Rp {min_purchase:g} (subtotal saat ini: Rp {net_merchandise_subtotal:g})!"

    discount_type = vch.get("discount_type")
    discount_value = float(vch.get("discount_value", 0.0))
    max_discount = vch.get("max_discount_amount")

    if discount_type == "NOMINAL":
        voucher_discount = discount_value
    elif discount_type == "PERCENTAGE":
        voucher_discount = net_merchandise_subtotal * (discount_value / 100.0)
        if max_discount is not None:
            voucher_discount = min(voucher_discount, float(max_discount))
    else:
        voucher_discount = 0.0

    # No change given
    voucher_discount = min(voucher_discount, net_merchandise_subtotal)

    return clean_code, voucher_discount, None


# =========================================================================
# 4. FUNGSI UTAMA KALKULATOR KERANJANG (EXPORTABLE)
# =========================================================================

def calculate_cart(store_id, raw_items, voucher_code=None, now_dt=None):
    """
    Fungsi Utama Cart Calculator (Idempotent / Read-Only):
    Menjalankan simulasi kalkulasi belanjaan real-time tanpa mengubah database.
    
    Mengembalikan: (calculation_result, error_message)
    """
    if now_dt is None:
        now_dt = datetime.now(timezone.utc)
    elif now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=timezone.utc)
    else:
        now_dt = now_dt.astimezone(timezone.utc)

    # 1. Validasi format input
    clean_store, consolidated_items, err = validate_cart_input(store_id, raw_items)
    if err:
        return None, err

    # 2. Ambil data produk & periksa ketersediaan stok fisik
    item_map, err = fetch_cart_products_and_stock(clean_store, consolidated_items)
    if err:
        return None, err

    # 3. Hitung diskon promosi Tier 1, 2, 3 (Item & Bundle Level)
    total_promo_discount, applied_promos = apply_promotions_waterfall(item_map, now_dt)

    # 4. Hitung subtotal barang kotor & bersih setelah promo
    gross_subtotal = sum(it["line_gross"] for it in item_map.values())
    net_merchandise_subtotal = max(0.0, gross_subtotal - total_promo_discount)

    # 5. Hitung diskon voucher Tier 4 (Struk Level)
    applied_voucher_code, voucher_discount, vch_err = apply_cart_voucher(
        voucher_code, net_merchandise_subtotal, now_dt
    )
    if vch_err:
        return None, vch_err

    # 6. Hitung total tagihan akhir, modal HPP, dan proyeksi laba kotor
    grand_total = max(0.0, net_merchandise_subtotal - voucher_discount)
    total_cogs = sum(it["qty"] * it["average_cost"] for it in item_map.values())
    gross_profit = grand_total - total_cogs

    final_items = []
    for it in item_map.values():
        final_items.append({
            "product_id": it["product_id"],
            "product_name": it["product_name"],
            "qty": it["qty"],
            "base_price": it["base_price"],
            "average_cost": it["average_cost"],
            "line_gross": it["line_gross"]
        })

    result = {
        "store_id": clean_store,
        "items": final_items,
        "gross_subtotal": gross_subtotal,
        "total_promo_discount": total_promo_discount,
        "net_merchandise_subtotal": net_merchandise_subtotal,
        "applied_promos": applied_promos,
        "voucher_code": applied_voucher_code,
        "voucher_discount": voucher_discount,
        "grand_total": grand_total,
        "total_cogs": total_cogs,
        "gross_profit": gross_profit
    }

    return result, None
