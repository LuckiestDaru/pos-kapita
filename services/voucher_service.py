import string
import random
from datetime import datetime, timezone
from database import db

master_voucher = db["master_voucher"]
vouchers = master_voucher


def clean_text(value):
    """
    Proteksi NoSQL Injection:
    Hanya menerima string, membuang whitespace ujung.
    Raw data dipertahankan tanpa html.escape().
    """
    if isinstance(value, str):
        return value.strip()
    return ""


def parse_iso_datetime(dt_str):
    """
    Helper untuk memvalidasi dan memparsing ISO 8601 datetime string.
    """
    if not isinstance(dt_str, str):
        return None
    cleaned = dt_str.strip()
    try:
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        return datetime.fromisoformat(cleaned)
    except (ValueError, TypeError):
        return None


def generate_random_code(length=6):
    """
    Menghasilkan string alfanumerik acak huruf kapital & angka.
    """
    chars = string.ascii_uppercase + string.digits
    return "".join(random.choice(chars) for _ in range(length))


def validate_voucher_rules(data):
    """
    Validasi aturan umum voucher:
    1. campaign_name mandatory
    2. discount_type: PERCENTAGE (1-100) atau NOMINAL
    3. Jika NOMINAL, min_purchase >= discount_value
    4. valid_until > valid_from
    """
    campaign_name = clean_text(data.get("campaign_name"))
    if not campaign_name:
        return None, "Field 'campaign_name' wajib diisi!"

    discount_type = clean_text(data.get("discount_type")).upper()
    if discount_type not in ["PERCENTAGE", "NOMINAL"]:
        return None, "Field 'discount_type' harus 'PERCENTAGE' atau 'NOMINAL'!"

    try:
        discount_value = float(data.get("discount_value", 0))
    except (ValueError, TypeError):
        return None, "Field 'discount_value' harus berupa angka!"

    if discount_value <= 0:
        return None, "Field 'discount_value' harus lebih besar dari 0!"

    try:
        min_purchase = float(data.get("min_purchase", 0.0))
    except (ValueError, TypeError):
        min_purchase = 0.0
    if min_purchase < 0:
        min_purchase = 0.0

    # Guardrail Spesifik Diskon
    if discount_type == "PERCENTAGE":
        if discount_value > 100:
            return None, "Diskon persentase tidak boleh lebih dari 100%!"
    elif discount_type == "NOMINAL":
        if min_purchase < discount_value:
            return None, "Voucher nominal mewajibkan 'min_purchase' lebih besar atau sama dengan 'discount_value'!"

    # max_discount_amount (opsional)
    max_discount_amount = data.get("max_discount_amount")
    if max_discount_amount is not None:
        try:
            max_discount_amount = float(max_discount_amount)
            if max_discount_amount <= 0:
                max_discount_amount = None
        except (ValueError, TypeError):
            max_discount_amount = None

    # Validasi rentang tanggal
    raw_from = clean_text(data.get("valid_from"))
    raw_until = clean_text(data.get("valid_until"))

    dt_from = parse_iso_datetime(raw_from)
    dt_until = parse_iso_datetime(raw_until)

    if dt_from is None:
        return None, "Field 'valid_from' wajib berupa ISO datetime string yang valid!"
    if dt_until is None:
        return None, "Field 'valid_until' wajib berupa ISO datetime string yang valid!"
    if dt_until <= dt_from:
        return None, "Field 'valid_until' harus lebih besar dari 'valid_from'!"

    is_active = data.get("is_active", True)
    if not isinstance(is_active, bool):
        is_active = True

    parsed_params = {
        "campaign_name": campaign_name,
        "discount_type": discount_type,
        "discount_value": discount_value,
        "max_discount_amount": max_discount_amount,
        "min_purchase": min_purchase,
        "valid_from": raw_from,
        "valid_until": raw_until,
        "is_active": is_active
    }

    return parsed_params, None


def create_global_voucher(data):
    """
    Mode Global: Membuat 1 kode voucher spesifik (bisa kuota tertentu atau unlimited/None).
    """
    params, error_msg = validate_voucher_rules(data)
    if error_msg:
        return None, error_msg

    raw_code = clean_text(data.get("voucher_code")).upper()
    if not raw_code:
        return None, "Field 'voucher_code' wajib diisi untuk voucher global!"

    # Cek keunikan kode
    existing = vouchers.find_one({"_id": raw_code})
    if existing:
        return None, f"Kode voucher '{raw_code}' sudah terdaftar di sistem!"

    # Quota: None jika unlimited, atau int >= 1
    raw_quota = data.get("quota")
    quota = None
    if raw_quota is not None:
        try:
            quota = int(raw_quota)
            if quota < 1:
                return None, "Field 'quota' harus minimal 1 jika ditentukan, atau kosongkan untuk unlimited!"
        except (ValueError, TypeError):
            return None, "Field 'quota' harus berupa angka bulat atau null!"

    doc = {
        "_id": raw_code,
        "voucher_code": raw_code,
        "campaign_name": params["campaign_name"],
        "generation_type": "GLOBAL",
        "discount_type": params["discount_type"],
        "discount_value": params["discount_value"],
        "max_discount_amount": params["max_discount_amount"],
        "min_purchase": params["min_purchase"],
        "quota": quota,
        "used_count": 0,
        "valid_from": params["valid_from"],
        "valid_until": params["valid_until"],
        "is_active": params["is_active"],
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    vouchers.insert_one(doc)
    return doc, None


def bulk_generate_vouchers(data):
    """
    Mode Massal: Membuat N voucher unik sekali pakai (quota = 1) dengan prefix tertentu.
    Disimpan secara efisien menggunakan insert_many.
    """
    params, error_msg = validate_voucher_rules(data)
    if error_msg:
        return None, error_msg

    prefix = clean_text(data.get("prefix")).upper()
    if not prefix:
        prefix = "VCH"

    try:
        amount = int(data.get("amount", 0))
    except (ValueError, TypeError):
        return None, "Field 'amount' harus berupa angka bulat!"

    if amount < 1 or amount > 1000:
        return None, "Field 'amount' harus berada di antara 1 dan 1000!"

    generated_docs = []
    generated_codes = []
    seen_codes = set()

    # Generate kode unik
    created_now = datetime.now(timezone.utc).isoformat()
    for _ in range(amount):
        while True:
            candidate_code = f"{prefix}-{generate_random_code(6)}"
            if candidate_code not in seen_codes:
                # Pastikan juga tidak ada di DB
                if not vouchers.find_one({"_id": candidate_code}):
                    seen_codes.add(candidate_code)
                    break

        doc = {
            "_id": candidate_code,
            "voucher_code": candidate_code,
            "campaign_name": params["campaign_name"],
            "generation_type": "BULK_UNIQUE",
            "discount_type": params["discount_type"],
            "discount_value": params["discount_value"],
            "max_discount_amount": params["max_discount_amount"],
            "min_purchase": params["min_purchase"],
            "quota": 1,
            "used_count": 0,
            "valid_from": params["valid_from"],
            "valid_until": params["valid_until"],
            "is_active": params["is_active"],
            "created_at": created_now
        }
        generated_docs.append(doc)
        generated_codes.append(candidate_code)

    vouchers.insert_many(generated_docs)

    return {
        "campaign_name": params["campaign_name"],
        "total_generated": len(generated_docs),
        "voucher_codes": generated_codes
    }, None


def get_all_vouchers(campaign_name=None, is_active=None):
    """
    Mengambil daftar seluruh voucher dengan opsional filter.
    """
    query = {}
    if campaign_name:
        clean_camp = clean_text(campaign_name)
        if clean_camp:
            query["campaign_name"] = clean_camp
    if is_active is not None:
        query["is_active"] = bool(is_active)

    return list(vouchers.find(query))


def get_voucher_by_code(voucher_code):
    """
    Mengambil detail 1 voucher berdasarkan kode.
    """
    clean_c = clean_text(voucher_code).upper()
    if not clean_c:
        return None
    return vouchers.find_one({"_id": clean_c})


def deactivate_voucher(voucher_code, confirmation_code):
    """
    Soft-delete voucher (is_active = False) dengan konfirmasi kode voucher.
    """
    clean_c = clean_text(voucher_code).upper()
    clean_conf = clean_text(confirmation_code).upper()

    existing = vouchers.find_one({"_id": clean_c})
    if not existing:
        return False, f"Voucher dengan kode '{clean_c}' tidak ditemukan!"

    if existing.get("generation_type") == "BULK_UNIQUE":
        camp = existing.get("campaign_name", "")
        return False, f"Voucher massal '{clean_c}' tidak dapat dinonaktifkan satuan! Silakan nonaktifkan seluruh kampanye '{camp}'."

    if not clean_conf:
        return False, "Konfirmasi kode voucher ('voucher_code') wajib diisi!"

    if existing.get("voucher_code") != clean_conf:
        return False, "Kode voucher konfirmasi tidak cocok! Deaktivasi dibatalkan."

    vouchers.update_one(
        {"_id": clean_c},
        {"$set": {"is_active": False}}
    )

    return True, None


def deactivate_voucher_campaign(campaign_name, confirmation_name):
    """
    Soft-delete seluruh voucher dalam 1 kampanye massal (is_active = False) dengan konfirmasi nama kampanye.
    """
    clean_camp = clean_text(campaign_name)
    clean_conf = clean_text(confirmation_name)

    if not clean_camp:
        return False, "Nama kampanye wajib diisi!"

    if not clean_conf:
        return False, "Konfirmasi nama kampanye ('campaign_name') wajib diisi!"

    if clean_camp.lower() != clean_conf.lower():
        return False, "Nama kampanye konfirmasi tidak cocok! Deaktivasi dibatalkan."

    res = vouchers.update_many(
        {"campaign_name": clean_camp, "is_active": True},
        {"$set": {"is_active": False}}
    )

    return True, None


def activate_voucher_campaign(campaign_name):
    """
    Mengaktifkan kembali seluruh voucher dalam satu kampanye massal (is_active = True).
    """
    clean_camp = clean_text(campaign_name)
    if not clean_camp:
        return False, "Nama kampanye wajib diisi!"

    count = vouchers.count_documents({"campaign_name": clean_camp})
    if count == 0:
        return False, f"Kampanye voucher '{clean_camp}' tidak ditemukan!"

    vouchers.update_many(
        {"campaign_name": clean_camp},
        {"$set": {"is_active": True}}
    )

    return True, None


def activate_voucher(voucher_code):
    """
    Mengaktifkan kembali voucher spesifik (is_active = True).
    Hanya untuk voucher tunggal/global (SINGLE_CODE).
    """
    clean_c = clean_text(voucher_code).upper()
    existing = vouchers.find_one({"_id": clean_c})
    if not existing:
        return False, f"Voucher dengan kode '{clean_c}' tidak ditemukan!"

    if existing.get("generation_type") == "BULK_UNIQUE":
        camp = existing.get("campaign_name", "")
        return False, f"Voucher massal '{clean_c}' tidak dapat diaktifkan satuan! Silakan aktifkan seluruh kampanye '{camp}'."

    vouchers.update_one(
        {"_id": clean_c},
        {"$set": {"is_active": True}}
    )

    return True, None


def update_voucher(voucher_code, data):
    """
    Memperbarui parameter voucher spesifik:
    Dapat mengubah: campaign_name, min_purchase, discount_value, discount_type, valid_from, valid_until, quota.
    KODE VOUCHER TIDAK DAPAT DIUBAH (tetap sama).
    """
    clean_code = clean_text(voucher_code).upper()
    existing = vouchers.find_one({"voucher_code": clean_code}) or vouchers.find_one({"_id": clean_code})
    if not existing:
        return None, f"Voucher dengan kode '{clean_code}' tidak ditemukan!"

    clean_id = existing["_id"]

    campaign_name = clean_text(data.get("campaign_name")) or existing.get("campaign_name")
    discount_type = clean_text(data.get("discount_type", existing.get("discount_type", "NOMINAL"))).upper()
    if discount_type not in ["PERCENTAGE", "NOMINAL"]:
        return None, "Field 'discount_type' harus 'PERCENTAGE' atau 'NOMINAL'!"

    try:
        discount_value = float(data.get("discount_value", existing.get("discount_value", 0)))
    except (ValueError, TypeError):
        return None, "Field 'discount_value' harus berupa angka!"
    if discount_value <= 0:
        return None, "Field 'discount_value' harus lebih besar dari 0!"

    try:
        min_purchase = float(data.get("min_purchase", existing.get("min_purchase", 0)))
    except (ValueError, TypeError):
        min_purchase = 0.0
    if min_purchase < 0:
        min_purchase = 0.0

    if discount_type == "PERCENTAGE" and discount_value > 100:
        return None, "Diskon persentase tidak boleh lebih dari 100%!"
    elif discount_type == "NOMINAL" and min_purchase < discount_value:
        return None, "Voucher nominal mewajibkan 'min_purchase' lebih besar atau sama dengan 'discount_value'!"

    raw_from = clean_text(data.get("valid_from", existing.get("valid_from")))
    raw_until = clean_text(data.get("valid_until", existing.get("valid_until")))
    dt_from = parse_iso_datetime(raw_from)
    dt_until = parse_iso_datetime(raw_until)

    if dt_from is None or dt_until is None:
        return None, "Field 'valid_from' dan 'valid_until' wajib berupa ISO datetime string!"
    if dt_until <= dt_from:
        return None, "Field 'valid_until' harus lebih besar dari 'valid_from'!"

    update_fields = {
        "campaign_name": campaign_name,
        "discount_type": discount_type,
        "discount_value": discount_value,
        "min_purchase": min_purchase,
        "valid_from": raw_from,
        "valid_until": raw_until,
        "updated_at": datetime.now(timezone.utc).isoformat()
    }

    if "quota" in data and existing.get("generation_type") == "GLOBAL":
        try:
            q = int(data["quota"]) if data["quota"] is not None else None
            update_fields["quota"] = q if (q is not None and q > 0) else None
        except (ValueError, TypeError):
            pass

    vouchers.update_one({"_id": clean_id}, {"$set": update_fields})
    updated = vouchers.find_one({"_id": clean_id})
    return updated, None


def update_voucher_campaign(campaign_name, data):
    """
    Memperbarui parameter seluruh voucher dalam satu kampanye:
    Dapat mengubah: campaign_name (nama baru), min_purchase, discount_value, valid_from, valid_until.
    KODE VOUCHER TIDAK DAPAT DIUBAH.
    """
    clean_camp = clean_text(campaign_name)
    count = vouchers.count_documents({"campaign_name": clean_camp})
    if count == 0:
        return None, f"Kampanye voucher '{clean_camp}' tidak ditemukan!"

    new_camp_name = clean_text(data.get("new_campaign_name")) or clean_text(data.get("campaign_name")) or clean_camp
    discount_type = clean_text(data.get("discount_type", "NOMINAL")).upper()

    try:
        discount_value = float(data.get("discount_value", 0))
    except (ValueError, TypeError):
        return None, "Field 'discount_value' harus berupa angka!"
    if discount_value <= 0:
        return None, "Field 'discount_value' harus lebih besar dari 0!"

    try:
        min_purchase = float(data.get("min_purchase", 0))
    except (ValueError, TypeError):
        min_purchase = 0.0
    if min_purchase < 0:
        min_purchase = 0.0

    if discount_type == "PERCENTAGE" and discount_value > 100:
        return None, "Diskon persentase tidak boleh lebih dari 100%!"
    elif discount_type == "NOMINAL" and min_purchase < discount_value:
        return None, "Voucher nominal mewajibkan 'min_purchase' lebih besar atau sama dengan 'discount_value'!"

    raw_from = clean_text(data.get("valid_from"))
    raw_until = clean_text(data.get("valid_until"))
    dt_from = parse_iso_datetime(raw_from)
    dt_until = parse_iso_datetime(raw_until)

    if dt_from is None or dt_until is None:
        return None, "Field 'valid_from' dan 'valid_until' wajib berupa ISO datetime string!"
    if dt_until <= dt_from:
        return None, "Field 'valid_until' harus lebih besar dari 'valid_from'!"

    update_fields = {
        "campaign_name": new_camp_name,
        "discount_type": discount_type,
        "discount_value": discount_value,
        "min_purchase": min_purchase,
        "valid_from": raw_from,
        "valid_until": raw_until,
        "updated_at": datetime.now(timezone.utc).isoformat()
    }

    vouchers.update_many({"campaign_name": clean_camp}, {"$set": update_fields})
    return {"updated_count": count, "campaign_name": new_camp_name}, None

