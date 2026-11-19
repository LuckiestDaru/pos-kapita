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


def test_deaktivasi_voucher_campaign_massal(client, admin_hq_headers):
    """Pengujian soft-deactivate seluruh voucher massal dalam 1 kampanye"""
    # 1. Bulk generate 5 voucher
    payload = {
        "campaign_name": "Promo Kemerdekaan",
        "prefix": "MERDEKA",
        "amount": 5,
        "discount_type": "NOMINAL",
        "discount_value": 15000.0,
        "min_purchase": 50000.0,
        "valid_from": "2026-11-01T00:00:00Z",
        "valid_until": "2026-11-30T23:59:59Z"
    }
    res_gen = client.post("/api/vouchers/bulk-generate", json=payload, headers=admin_hq_headers)
    assert res_gen.status_code == 201

    # 2. Deaktivasi gagal jika konfirmasi nama kampanye salah
    res_fail = client.post(
        "/api/vouchers/campaign/deactivate",
        json={"campaign_name": "Promo Kemerdekaan", "confirmation_name": "Salah Nama"},
        headers=admin_hq_headers
    )
    assert res_fail.status_code == 400

    # 3. Deaktivasi sukses jika konfirmasi nama kampanye cocok
    res_ok = client.post(
        "/api/vouchers/campaign/deactivate",
        json={"campaign_name": "Promo Kemerdekaan", "confirmation_name": "Promo Kemerdekaan"},
        headers=admin_hq_headers
    )
    assert res_ok.status_code == 200

    # 4. Cek semua voucher di kampanye ini sudah is_active == False
    res_all = client.get("/api/vouchers?campaign_name=Promo Kemerdekaan", headers=admin_hq_headers)
    assert res_all.status_code == 200
    for v in res_all.get_json()["data"]:
        assert v["is_active"] is False


def test_deaktivasi_satuan_pada_voucher_massal_ditolak(client, admin_hq_headers):
    """Pengujian penolakan deaktivasi satuan jika voucher bertipe BULK_UNIQUE"""
    payload = {
        "campaign_name": "Promo Seru",
        "prefix": "SERU",
        "amount": 2,
        "discount_type": "NOMINAL",
        "discount_value": 10000.0,
        "min_purchase": 50000.0,
        "valid_from": "2026-11-01T00:00:00Z",
        "valid_until": "2026-11-30T23:59:59Z"
    }
    res_gen = client.post("/api/vouchers/bulk-generate", json=payload, headers=admin_hq_headers)
    assert res_gen.status_code == 201
    code = res_gen.get_json()["data"]["voucher_codes"][0]

    # Coba hapus/nonaktifkan satuan -> Harus ditolak 400
    res_del = client.delete(
        f"/api/vouchers/{code}",
        json={"voucher_code": code},
        headers=admin_hq_headers
    )
    assert res_del.status_code == 400
    assert "tidak dapat dinonaktifkan satuan" in res_del.get_json()["error"]


def test_aktivasi_voucher_campaign_massal(client, admin_hq_headers):
    """Pengujian mengaktifkan kembali seluruh voucher dalam kampanye massal"""
    payload = {
        "campaign_name": "Promo Gembira",
        "prefix": "GEMBIRA",
        "amount": 3,
        "discount_type": "NOMINAL",
        "discount_value": 5000.0,
        "min_purchase": 20000.0,
        "valid_from": "2026-11-01T00:00:00Z",
        "valid_until": "2026-11-30T23:59:59Z"
    }
    client.post("/api/vouchers/bulk-generate", json=payload, headers=admin_hq_headers)

    # Deaktivasi kampanye
    client.post(
        "/api/vouchers/campaign/deactivate",
        json={"campaign_name": "Promo Gembira", "confirmation_name": "Promo Gembira"},
        headers=admin_hq_headers
    )
    res_check = client.get("/api/vouchers?campaign_name=Promo Gembira", headers=admin_hq_headers)
    assert all(v["is_active"] is False for v in res_check.get_json()["data"])

    # Aktifkan kembali kampanye
    res_act = client.post(
        "/api/vouchers/campaign/activate",
        json={"campaign_name": "Promo Gembira"},
        headers=admin_hq_headers
    )
    assert res_act.status_code == 200

    # Cek seluruh voucher sudah is_active == True kembali
    res_all = client.get("/api/vouchers?campaign_name=Promo Gembira", headers=admin_hq_headers)
    assert res_all.status_code == 200
    assert all(v["is_active"] is True for v in res_all.get_json()["data"])


def test_aktivasi_voucher_global(client, admin_hq_headers):
    """Pengujian mengaktifkan kembali voucher global tunggal"""
    payload = {
        "campaign_name": "Promo Ultah",
        "voucher_code": "ULTAH50",
        "discount_type": "NOMINAL",
        "discount_value": 20000.0,
        "min_purchase": 100000.0,
        "valid_from": "2026-11-01T00:00:00Z",
        "valid_until": "2026-11-30T23:59:59Z"
    }
    client.post("/api/vouchers", json=payload, headers=admin_hq_headers)

    # Nonaktifkan
    client.delete("/api/vouchers/ULTAH50", json={"voucher_code": "ULTAH50"}, headers=admin_hq_headers)
    res_get = client.get("/api/vouchers/ULTAH50", headers=admin_hq_headers)
    assert res_get.get_json()["data"]["is_active"] is False

    # Aktifkan kembali
    res_act = client.post("/api/vouchers/ULTAH50/activate", headers=admin_hq_headers)
    assert res_act.status_code == 200
    res_get_after = client.get("/api/vouchers/ULTAH50", headers=admin_hq_headers)
    assert res_get_after.get_json()["data"]["is_active"] is True


def test_update_voucher_global(client, admin_hq_headers):
    """
    Menguji edit voucher global: nama kampanye, min pembayaran, nilai potongan, tanggal.
    Kode voucher tidak berubah.
    """
    # 1. Buat voucher
    payload = {
        "campaign_name": "Promo Awal",
        "voucher_code": "VCH-EDIT-TEST",
        "discount_type": "NOMINAL",
        "discount_value": 10000.0,
        "min_purchase": 50000.0,
        "valid_from": "2026-10-01T00:00:00Z",
        "valid_until": "2026-10-31T23:59:59Z"
    }
    client.post("/api/vouchers", json=payload, headers=admin_hq_headers)

    # 2. Update voucher via PUT /api/vouchers/<code_or_id>
    update_payload = {
        "campaign_name": "Promo Diperbarui",
        "discount_type": "NOMINAL",
        "discount_value": 15000.0,
        "min_purchase": 60000.0,
        "valid_from": "2026-10-05T00:00:00Z",
        "valid_until": "2026-11-15T23:59:59Z"
    }
    res_put = client.put("/api/vouchers/VCH-EDIT-TEST", json=update_payload, headers=admin_hq_headers)
    assert res_put.status_code == 200
    data = res_put.get_json()["data"]
    assert data["voucher_code"] == "VCH-EDIT-TEST"
    assert data["campaign_name"] == "Promo Diperbarui"
    assert data["discount_value"] == 15000.0
    assert data["min_purchase"] == 60000.0


def test_update_voucher_campaign(client, admin_hq_headers):
    """
    Menguji edit seluruh voucher dalam satu kampanye via PUT /api/vouchers/campaign/<campaign_name>.
    """
    # 1. Buat bulk voucher
    payload = {
        "campaign_name": "Flash Sale Bulanan",
        "prefix": "FSB",
        "amount": 5,
        "discount_type": "NOMINAL",
        "discount_value": 10000.0,
        "min_purchase": 40000.0,
        "valid_from": "2026-11-01T00:00:00Z",
        "valid_until": "2026-11-05T23:59:59Z"
    }
    client.post("/api/vouchers/bulk-generate", json=payload, headers=admin_hq_headers)

    # 2. Update via PUT
    update_payload = {
        "new_campaign_name": "Flash Sale Bulanan Extended",
        "discount_type": "NOMINAL",
        "discount_value": 12000.0,
        "min_purchase": 50000.0,
        "valid_from": "2026-11-01T00:00:00Z",
        "valid_until": "2026-11-10T23:59:59Z"
    }
    res_put = client.put("/api/vouchers/campaign/Flash Sale Bulanan", json=update_payload, headers=admin_hq_headers)
    assert res_put.status_code == 200
    assert res_put.get_json()["data"]["updated_count"] == 5

    # 3. Verifikasi
    res_get = client.get("/api/vouchers?campaign_name=Flash Sale Bulanan Extended", headers=admin_hq_headers)
    assert res_get.status_code == 200
    vouchers_list = res_get.get_json()["data"]
    assert len(vouchers_list) == 5
    for v in vouchers_list:
        assert v["discount_value"] == 12000.0
        assert v["min_purchase"] == 50000.0


