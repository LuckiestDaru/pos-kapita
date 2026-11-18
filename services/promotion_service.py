from datetime import datetime, timezone
import uuid
from database import db

master_promo = db["master_promo"]
promotions = master_promo
master_products = db["master_products"]


# =========================================================================
# 1. HELPER & SANITASI
# =========================================================================

def clean_text(value):
    """
    Proteksi NoSQL Injection:
    Hanya menerima string, membuang whitespace di awal dan akhir.
    Raw data dipertahankan tanpa html.escape().
    """
    if isinstance(value, str):
        return value.strip()
    return ""


def parse_iso_datetime(dt_str):
    """
    Helper untuk memvalidasi dan memparsing ISO 8601 datetime string.
    Mengembalikan objek datetime naive UTC jika valid, atau None jika format salah.
    """
    if not isinstance(dt_str, str):
        return None
    cleaned = dt_str.strip()
    try:
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except (ValueError, TypeError):
        return None


def calculate_priority_tier(conditions):
    """
    Auto-calculation priority_tier sesuai hierarki 4-Tier Waterfall:
    - len(conditions) > 1 -> Tier 1 (Multi-Item Combo)
    - len(conditions) == 1 dan min_qty > 1 -> Tier 2 (Multi-Qty / Wholesale)
    - len(conditions) == 1 dan min_qty == 1 -> Tier 3 (Single-Item Direct)
    """
    total_items = len(conditions)
    if total_items > 1:
        return 1
    if total_items == 1:
        min_qty = conditions[0].get("min_qty", 1)
        if min_qty > 1:
            return 2
        return 3
    return 3


# =========================================================================
# 2. FUNGSI VALIDASI MODULAR (SINGLE RESPONSIBILITY)
# =========================================================================

def validate_conditions(raw_conditions):
    """
    Validasi daftar produk syarat (conditions):
    - Wajib list minimal 1 item
    - Setiap item wajib dict: product_id (str) dan min_qty (int >= 1)
    
    Mengembalikan: (clean_conditions, trigger_pids, error_message)
    """
    if not isinstance(raw_conditions, list) or len(raw_conditions) == 0:
        return None, None, "Field 'conditions' wajib berupa list dan minimal berisi 1 item syarat!"

    clean_conditions = []
    trigger_pids = []

    for cond in raw_conditions:
        if not isinstance(cond, dict):
            return None, None, "Setiap item di dalam 'conditions' harus berupa objek dictionary!"

        pid = clean_text(cond.get("product_id"))
        if not pid:
            return None, None, "Field 'product_id' pada conditions tidak boleh kosong!"

        try:
            min_qty = int(cond.get("min_qty", 0))
        except (ValueError, TypeError):
            return None, None, f"Field 'min_qty' untuk produk '{pid}' harus berupa angka bulat!"

        if min_qty < 1:
            return None, None, f"Field 'min_qty' untuk produk '{pid}' harus lebih besar atau sama dengan 1!"

        clean_conditions.append({
            "product_id": pid,
            "min_qty": min_qty
        })
        if pid not in trigger_pids:
            trigger_pids.append(pid)

    return clean_conditions, trigger_pids, None


def validate_reward(raw_reward, trigger_pids):
    """
    Validasi objek hadiah/diskon (reward):
    - reward_type: PERCENTAGE | NOMINAL_OFF | FIXED_PRICE | FREE_PRODUCT
    - discount_value: > 0 untuk diskon harga, 0 untuk FREE_PRODUCT
    - free_items: wajib diisi jika reward_type == FREE_PRODUCT
    
    Mengembalikan: (clean_reward, involved_pids, error_message)
    """
    if not isinstance(raw_reward, dict):
        return None, None, "Field 'reward' wajib berupa objek dictionary!"

    reward_type = clean_text(raw_reward.get("reward_type")).upper()
    valid_reward_types = ["PERCENTAGE", "NOMINAL_OFF", "FIXED_PRICE", "FREE_PRODUCT"]
    if reward_type not in valid_reward_types:
        return None, None, f"Field 'reward_type' tidak valid! Pilihan: {', '.join(valid_reward_types)}"

    try:
        discount_value = float(raw_reward.get("discount_value", 0))
    except (ValueError, TypeError):
        return None, None, "Field 'discount_value' harus berupa angka!"

    if reward_type in ["PERCENTAGE", "NOMINAL_OFF", "FIXED_PRICE"]:
        if discount_value <= 0:
            return None, None, f"Field 'discount_value' harus lebih besar dari 0 untuk reward_type '{reward_type}'!"
        if reward_type == "PERCENTAGE" and discount_value > 100:
            return None, None, "Diskon persentase tidak boleh lebih dari 100%!"
    else:
        # FREE_PRODUCT tidak memerlukan discount_value nominal
        discount_value = 0.0

    clean_free_items = []
    involved_pids = list(trigger_pids)

    if reward_type == "FREE_PRODUCT":
        raw_free = raw_reward.get("free_items")
        if not isinstance(raw_free, list) or len(raw_free) == 0:
            return None, None, "Field 'free_items' wajib diisi minimal 1 item jika reward_type adalah 'FREE_PRODUCT'!"

        for f_item in raw_free:
            if not isinstance(f_item, dict):
                return None, None, "Setiap item di dalam 'free_items' harus berupa objek dictionary!"

            f_pid = clean_text(f_item.get("product_id"))
            if not f_pid:
                return None, None, "Field 'product_id' pada free_items tidak boleh kosong!"

            try:
                free_qty = int(f_item.get("free_qty", 0))
            except (ValueError, TypeError):
                return None, None, f"Field 'free_qty' untuk produk '{f_pid}' harus berupa angka bulat!"

            if free_qty < 1:
                return None, None, f"Field 'free_qty' untuk produk '{f_pid}' harus lebih besar atau sama dengan 1!"

            clean_free_items.append({
                "product_id": f_pid,
                "free_qty": free_qty
            })
            if f_pid not in involved_pids:
                involved_pids.append(f_pid)

    applies_to_multiply = raw_reward.get("applies_to_multiply", True)
    if not isinstance(applies_to_multiply, bool):
        applies_to_multiply = True

    clean_reward = {
        "reward_type": reward_type,
        "discount_value": discount_value,
        "free_items": clean_free_items,
        "applies_to_multiply": applies_to_multiply
    }

    return clean_reward, involved_pids, None


def validate_promo_dates(raw_valid_from, raw_valid_until):
    """
    Validasi rentang tanggal berlaku promosi.
    
    Mengembalikan: (dt_from, dt_until, error_message)
    """
    dt_from = parse_iso_datetime(raw_valid_from)
    dt_until = parse_iso_datetime(raw_valid_until)

    if dt_from is None:
        return None, None, "Field 'valid_from' wajib berupa ISO datetime string yang valid (contoh: '2026-11-16T00:00:00Z')!"
    if dt_until is None:
        return None, None, "Field 'valid_until' wajib berupa ISO datetime string yang valid (contoh: '2026-11-20T23:59:59Z')!"

    if dt_until <= dt_from:
        return None, None, "Field 'valid_until' harus lebih besar dari 'valid_from'!"

    return dt_from, dt_until, None


def fetch_and_validate_products(involved_pids):
    """
    Mengambil data produk yang terlibat dari master_products dan memastikan aktif.
    
    Mengembalikan: (products_map, error_message)
    """
    products_map = {}
    for pid in involved_pids:
        prod_doc = master_products.find_one({"_id": pid})
        if not prod_doc or not prod_doc.get("is_active", False):
            return None, f"Produk dengan ID '{pid}' tidak ditemukan atau sedang dinonaktifkan di master_products!"
        products_map[pid] = prod_doc

    return products_map, None


# =========================================================================
# 3. FUNGSI GUARDRAIL BISNIS INTI (SAFEGUARD & OVERLAP)
# =========================================================================

def verify_margin_safeguard(clean_conditions, clean_reward, products_map):
    """
    Universal Margin Safeguard:
    Menghitung total pendapatan kotor, total HPP modal (termasuk gratisan),
    dan memastikan pendapatan bersih (net_revenue) >= total_cost.
    
    Mengembalikan: (is_safe, error_message)
    """
    base_revenue = 0.0
    total_cost = 0.0

    # 1. Hitung pendapatan dasar & modal dari barang syarat
    for cond in clean_conditions:
        p = products_map[cond["product_id"]]
        qty = cond["min_qty"]
        base_price = float(p.get("base_price", 0.0))
        average_cost = float(p.get("average_cost", 0.0))

        base_revenue = base_revenue + (qty * base_price)
        total_cost = total_cost + (qty * average_cost)

    # 2. Tambahkan modal dari barang gratisan (jika ada)
    for free_it in clean_reward.get("free_items", []):
        p = products_map[free_it["product_id"]]
        f_qty = free_it["free_qty"]
        average_cost = float(p.get("average_cost", 0.0))
        total_cost = total_cost + (f_qty * average_cost)

    # 3. Hitung pendapatan bersih berdasarkan jenis reward
    reward_type = clean_reward["reward_type"]
    discount_value = clean_reward["discount_value"]

    if reward_type == "PERCENTAGE":
        net_revenue = base_revenue * (1.0 - (discount_value / 100.0))
    elif reward_type == "NOMINAL_OFF":
        net_revenue = base_revenue - discount_value
    elif reward_type == "FIXED_PRICE":
        net_revenue = discount_value
    elif reward_type == "FREE_PRODUCT":
        net_revenue = base_revenue
    else:
        net_revenue = base_revenue

    # 4. Evaluasi Margin
    if net_revenue < total_cost:
        return False, f"Margin Safeguard Rejection: Net revenue (Rp {net_revenue:g}) berada di bawah total HPP (Rp {total_cost:g})!"

    return True, None


def check_overlap_conflict(priority_tier, trigger_pids, dt_from, dt_until, current_promo_id=None):
    """
    Tier-Based Overlap Blocker:
    Mencegah produk yang sama terdaftar pada promo aktif di Tier yang sama
    dengan rentang tanggal yang beririsan.
    HANYA menolak jika promo berada pada Tier yang SAMA (priority_tier identik).
    Produk diizinkan terdaftar pada promo aktif di Tier berbeda (Waterfall Non-Stacking).
    
    Mengembalikan: (has_conflict, error_message)
    """
    try:
        tier_int = int(priority_tier)
    except (ValueError, TypeError):
        tier_int = 1

    existing_promos = list(promotions.find({
        "is_active": True,
        "priority_tier": {"$in": [tier_int, str(tier_int)]}
    }))

    for ex in existing_promos:
        # Abaikan dokumen diri sendiri jika sedang mode update
        if current_promo_id and ex.get("_id") == current_promo_id:
            continue

        # Cek apakah ada irisan trigger_product_ids
        ex_triggers = ex.get("trigger_product_ids", [])
        has_trigger_overlap = any(pid in ex_triggers for pid in trigger_pids)
        if not has_trigger_overlap:
            continue

        # Cek apakah rentang tanggal beririsan:
        # valid_from <= ex.valid_until AND valid_until >= ex.valid_from
        ex_dt_from = parse_iso_datetime(ex.get("valid_from", ""))
        ex_dt_until = parse_iso_datetime(ex.get("valid_until", ""))

        if ex_dt_from and ex_dt_until:
            if dt_from <= ex_dt_until and dt_until >= ex_dt_from:
                conflict_pids = list(set(trigger_pids) & set(ex_triggers))
                return True, f"Overlap Rejection: Produk syarat ({', '.join(conflict_pids)}) sudah terdaftar pada promo aktif '{ex.get('promo_name', ex.get('_id'))}' di Tier {tier_int} pada rentang tanggal tersebut! (Promo di Tier berbeda tetap diperbolehkan)."

    return False, None


# =========================================================================
# 4. FUNGSI ORKESTRASI UTAMA (PROMOTION PROCESSOR)
# =========================================================================

def validate_and_calculate_promotion(data, current_promo_id=None):
    """
    Konduktor orkestrasi pemrosesan payload promosi:
    Memanggil seluruh modul validasi langkah demi langkah secara bersih.
    
    Mengembalikan: (processed_doc, error_message)
    """
    # 1. Validasi nama promo & campaign
    promo_name = clean_text(data.get("promo_name"))
    if not promo_name:
        return None, "Field 'promo_name' wajib diisi!"

    campaign_name = clean_text(data.get("campaign_name"))
    if not campaign_name:
        campaign_name = promo_name

    # 2. Validasi barang syarat (conditions)
    clean_conditions, trigger_pids, cond_err = validate_conditions(data.get("conditions"))
    if cond_err:
        return None, cond_err

    # 3. Validasi hadiah & diskon (reward)
    clean_reward, involved_pids, reward_err = validate_reward(data.get("reward"), trigger_pids)
    if reward_err:
        return None, reward_err

    # 4. Validasi tanggal berlaku
    raw_valid_from = clean_text(data.get("valid_from"))
    raw_valid_until = clean_text(data.get("valid_until"))
    dt_from, dt_until, date_err = validate_promo_dates(raw_valid_from, raw_valid_until)
    if date_err:
        return None, date_err

    # 5. Hitung priority_tier otomatis
    priority_tier = calculate_priority_tier(clean_conditions)

    # 6. Ambil & validasi data produk aktif dari master_products
    products_map, prod_err = fetch_and_validate_products(involved_pids)
    if prod_err:
        return None, prod_err

    # 7. Evaluasi Universal Margin Safeguard
    is_safe, margin_err = verify_margin_safeguard(clean_conditions, clean_reward, products_map)
    if not is_safe:
        return None, margin_err

    # 8. Evaluasi Tier-Based Overlap Blocker
    has_conflict, overlap_err = check_overlap_conflict(
        priority_tier, trigger_pids, dt_from, dt_until, current_promo_id=current_promo_id
    )
    if has_conflict:
        return None, overlap_err

    is_active = data.get("is_active", True)
    if not isinstance(is_active, bool):
        is_active = True

    # 9. Bentuk dokumen final yang siap disimpan ke database
    processed_doc = {
        "campaign_name": campaign_name,
        "promo_name": promo_name,
        "priority_tier": priority_tier,
        "trigger_product_ids": trigger_pids,
        "involved_product_ids": involved_pids,
        "conditions": clean_conditions,
        "reward": clean_reward,
        "valid_from": raw_valid_from,
        "valid_until": raw_valid_until,
        "is_active": is_active,
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    return processed_doc, None


# =========================================================================
# CRUD PROMOTION
# =========================================================================

def create_promotion(data):
    """
    Membuat promo baru dengan proteksi Margin Safeguard & Overlap Blocker.
    """
    processed_doc, error_msg = validate_and_calculate_promotion(data)
    if error_msg:
        return None, error_msg

    promo_id = f"PRM-T{processed_doc['priority_tier']}-{uuid.uuid4().hex[:8].upper()}"
    processed_doc["_id"] = promo_id

    promotions.insert_one(processed_doc)
    return processed_doc, None


def get_all_promotions(is_active=None, tier=None, product_id=None):
    """
    Mengambil daftar seluruh promosi dengan filter opsional.
    """
    query = {}
    if is_active is not None:
        query["is_active"] = bool(is_active)
    if tier is not None:
        try:
            query["priority_tier"] = int(tier)
        except (ValueError, TypeError):
            pass
    if product_id:
        clean_pid = clean_text(str(product_id))
        if clean_pid:
            query["trigger_product_ids"] = {"$in": [clean_pid]}

    return list(promotions.find(query))


def get_promotion_by_id(promo_id):
    """
    Mengambil 1 data promosi berdasarkan ID.
    """
    clean_id = clean_text(promo_id)
    if not clean_id:
        return None
    return promotions.find_one({"_id": clean_id})


def update_promotion(promo_id, data):
    """
    Memperbarui promosi dengan re-validasi Margin Safeguard & Overlap Blocker.
    """
    clean_id = clean_text(promo_id)
    existing = promotions.find_one({"_id": clean_id})
    if not existing:
        return None, f"Promosi dengan ID '{clean_id}' tidak ditemukan!"

    processed_doc, error_msg = validate_and_calculate_promotion(data, current_promo_id=clean_id)
    if error_msg:
        return None, error_msg

    processed_doc["_id"] = clean_id
    processed_doc["created_at"] = existing.get("created_at")
    processed_doc["updated_at"] = datetime.now(timezone.utc).isoformat()

    promotions.update_one(
        {"_id": clean_id},
        {"$set": processed_doc}
    )

    return processed_doc, None


def deactivate_promotion(promo_id, confirmation_name):
    """
    Soft-delete promosi (is_active = False) dengan konfirmasi promo_name.
    """
    clean_id = clean_text(promo_id)
    clean_conf = clean_text(confirmation_name)

    existing = promotions.find_one({"_id": clean_id})
    if not existing:
        return False, f"Promosi dengan ID '{clean_id}' tidak ditemukan!"

    if not clean_conf:
        return False, "Konfirmasi nama promo ('promo_name') wajib diisi!"

    if existing.get("promo_name") != clean_conf:
        return False, "Nama promosi konfirmasi tidak sesuai! Deaktivasi dibatalkan demi keamanan."

    promotions.update_one(
        {"_id": clean_id},
        {"$set": {"is_active": False}}
    )

    return True, None
