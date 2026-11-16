import pytest


# =========================================================================
# 1. PENGUJIAN ROLE-BASED ACCESS CONTROL (RBAC) PADA VOUCHERS
# =========================================================================

def test_akses_vouchers_tanpa_token_ditolak_401(client):
    """Memastikan endpoint voucher wajib membawa token JWT"""
    res = client.get("/api/vouchers")
    assert res.status_code == 401

    res_post = client.post("/api/vouchers", json={})
    assert res_post.status_code == 401


def test_akses_vouchers_role_bukan_admin_hq_ditolak_403(client, sysadmin_headers, manager_headers, cashier_headers):
    """
    Aturan Ketat Blueprint:
    Voucher HANYA boleh diakses oleh ADMIN_HQ.
    SYS_ADMIN, MANAGER, dan CASHIER wajib ditolak 403 Forbidden.
    """
    res_sys = client.get("/api/vouchers", headers=sysadmin_headers)
    assert res_sys.status_code == 403

    res_mgr = client.get("/api/vouchers", headers=manager_headers)
    assert res_mgr.status_code == 403

    res_cashier = client.get("/api/vouchers", headers=cashier_headers)
    assert res_cashier.status_code == 403


# =========================================================================
# 2. PENGUJIAN VOUCHER GLOBAL (SINGLE CODE)
# =========================================================================

def test_pembuatan_voucher_global_unlimited_quota(client, admin_hq_headers):
    """
    Membuat voucher global massal tanpa batas kuota (quota: None).
    """
    payload = {
        "campaign_name": "Promo Kemerdekaan",
        "voucher_code": "MERDEKA79",
        "discount_type": "NOMINAL",
        "discount_value": 17000.0,
        "min_purchase": 50000.0,
        "quota": None,
        "valid_from": "2026-08-01T00:00:00Z",
        "valid_until": "2026-08-31T23:59:59Z"
    }
    response = client.post("/api/vouchers", json=payload, headers=admin_hq_headers)
    assert response.status_code == 201
    data = response.get_json()["data"]
    assert data["voucher_code"] == "MERDEKA79"
    assert data["quota"] is None
    assert data["generation_type"] == "GLOBAL"
    assert data["used_count"] == 0


def test_pembuatan_voucher_global_gagal_jika_min_purchase_kurang_dari_diskon(client, admin_hq_headers):
    """
    Guardrail: Voucher tipe NOMINAL mewajibkan min_purchase >= discount_value!
    """
    payload = {
        "campaign_name": "Voucher Ngaco",
        "voucher_code": "RUGIDONG",
        "discount_type": "NOMINAL",
        "discount_value": 50000.0,
        "min_purchase": 30000.0,  # Kurang dari 50.000!
        "valid_from": "2026-08-01T00:00:00Z",
        "valid_until": "2026-08-31T23:59:59Z"
    }
    response = client.post("/api/vouchers", json=payload, headers=admin_hq_headers)
    assert response.status_code == 400
    assert "min_purchase" in response.get_json()["error"]


def test_pembuatan_voucher_global_gagal_jika_kode_duplikat(client, admin_hq_headers):
    """Memastikan kode voucher global bersifat unik"""
    payload = {
        "campaign_name": "Promo Awal Bulan",
        "voucher_code": "PAYDAY10",
        "discount_type": "PERCENTAGE",
        "discount_value": 10.0,
        "min_purchase": 20000.0,
        "valid_from": "2026-09-01T00:00:00Z",
        "valid_until": "2026-09-05T23:59:59Z"
    }
    res1 = client.post("/api/vouchers", json=payload, headers=admin_hq_headers)
    assert res1.status_code == 201

    res2 = client.post("/api/vouchers", json=payload, headers=admin_hq_headers)
    assert res2.status_code == 400
    assert "sudah terdaftar" in res2.get_json()["error"]


# =========================================================================
# 3. PENGUJIAN BULK GENERATE VOUCHER UNIK SEKALI PAKAI
# =========================================================================

def test_bulk_generate_50_voucher_unik(client, admin_hq_headers):
    """
    Men-generate 50 voucher unik dengan prefix 'MDK'.
    Memastikan:
    1. Total generated = 50
    2. Semua kode unik dan berawalan 'MDK-'
    3. Semua dokumen memiliki quota = 1 dan generation_type = 'BULK_UNIQUE'
    """
    payload = {
        "campaign_name": "Voucher Unik Member VIP",
        "prefix": "MDK",
        "amount": 50,
        "discount_type": "PERCENTAGE",
        "discount_value": 15.0,
        "max_discount_amount": 25000.0,
        "min_purchase": 50000.0,
        "valid_from": "2026-10-01T00:00:00Z",
        "valid_until": "2026-10-31T23:59:59Z"
    }
    response = client.post("/api/vouchers/bulk-generate", json=payload, headers=admin_hq_headers)
    assert response.status_code == 201
    res_data = response.get_json()["data"]
    assert res_data["total_generated"] == 50
    codes = res_data["voucher_codes"]
    assert len(codes) == 50
    # Pastikan seluruh kode unik
    assert len(set(codes)) == 50

    for code in codes:
        assert code.startswith("MDK-")

    # Verifikasi data tersimpan di DB lewat GET /api/vouchers
    res_list = client.get("/api/vouchers?campaign_name=Voucher Unik Member VIP", headers=admin_hq_headers)
    assert res_list.status_code == 200
    db_items = res_list.get_json()["data"]
    assert len(db_items) == 50
    for item in db_items:
        assert item["generation_type"] == "BULK_UNIQUE"
        assert item["quota"] == 1
        assert item["used_count"] == 0
        assert item["is_active"] is True


# =========================================================================
# 4. PENGUJIAN DEAKTIVASI VOUCHER
# =========================================================================

def test_deaktivasi_voucher_dengan_konfirmasi_kode(client, admin_hq_headers):
    """Memastikan deaktivasi voucher memerlukan konfirmasi voucher_code yang cocok"""
    payload = {
        "campaign_name": "Promo Kilat",
        "voucher_code": "KILAT50",
        "discount_type": "NOMINAL",
        "discount_value": 10000.0,
        "min_purchase": 40000.0,
        "valid_from": "2026-11-01T00:00:00Z",
        "valid_until": "2026-11-05T23:59:59Z"
    }
    client.post("/api/vouchers", json=payload, headers=admin_hq_headers)

    # Gagal jika konfirmasi kode salah
    res_fail = client.delete(
        "/api/vouchers/KILAT50",
        json={"voucher_code": "SALAHKODE"},
        headers=admin_hq_headers
    )
    assert res_fail.status_code == 400

    # Sukses jika konfirmasi kode cocok
    res_ok = client.delete(
        "/api/vouchers/KILAT50",
        json={"voucher_code": "KILAT50"},
        headers=admin_hq_headers
    )
    assert res_ok.status_code == 200

    # Cek is_active sudah False
    res_get = client.get("/api/vouchers/KILAT50", headers=admin_hq_headers)
    assert res_get.get_json()["data"]["is_active"] is False
