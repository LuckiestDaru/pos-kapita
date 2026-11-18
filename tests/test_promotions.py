import pytest


# =========================================================================
# 1. PENGUJIAN ROLE-BASED ACCESS CONTROL (RBAC) PADA PROMOTIONS
# =========================================================================

def test_akses_promotions_tanpa_token_ditolak_401(client):
    """Memastikan endpoint promosi wajib membawa token JWT"""
    res = client.get("/api/promotions")
    assert res.status_code == 401

    res_post = client.post("/api/promotions", json={})
    assert res_post.status_code == 401


def test_akses_promotions_role_bukan_admin_hq_ditolak_403(client, sysadmin_headers, manager_headers, cashier_headers):
    """
    Aturan Ketat Blueprint:
    Promosi HANYA boleh diakses oleh ADMIN_HQ.
    SYS_ADMIN, MANAGER, dan CASHIER wajib ditolak 403 Forbidden.
    """
    res_sys = client.get("/api/promotions", headers=sysadmin_headers)
    assert res_sys.status_code == 403

    res_mgr = client.get("/api/promotions", headers=manager_headers)
    assert res_mgr.status_code == 403

    res_cashier = client.get("/api/promotions", headers=cashier_headers)
    assert res_cashier.status_code == 403


# =========================================================================
# 2. PENGUJIAN AUTO-ASSIGN PRIORITY_TIER (TIER 1, TIER 2, TIER 3)
# =========================================================================

def test_auto_assign_tier_1_multi_item_combo(client, admin_hq_headers):
    """
    Kondisi len(conditions) > 1 -> Auto assign priority_tier = 1 (Multi-Item Combo).
    Contoh: Beli 1 Kopi (Rp 18rb, cost Rp 8rb) + 1 Roti (Rp 15rb, cost Rp 7rb) = Total cost Rp 15rb.
    Harga paket (FIXED_PRICE) = Rp 25.000 (net revenue Rp 25.000 > cost Rp 15.000).
    """
    payload = {
        "campaign_name": "Combo Pagi Hemat",
        "promo_name": "Paket Kopi + Roti 25K",
        "conditions": [
            {"product_id": "PROD-KOP-001", "min_qty": 1},
            {"product_id": "PROD-ROT-001", "min_qty": 1}
        ],
        "reward": {
            "reward_type": "FIXED_PRICE",
            "discount_value": 25000.0,
            "applies_to_multiply": True
        },
        "valid_from": "2026-11-01T00:00:00Z",
        "valid_until": "2026-11-30T23:59:59Z"
    }
    response = client.post("/api/promotions", json=payload, headers=admin_hq_headers)
    assert response.status_code == 201
    data = response.get_json()["data"]
    assert data["priority_tier"] == 1
    assert "PROD-KOP-001" in data["trigger_product_ids"]
    assert "PROD-ROT-001" in data["trigger_product_ids"]


def test_auto_assign_tier_2_multi_qty_wholesale(client, admin_hq_headers):
    """
    Kondisi len(conditions) == 1 dan min_qty > 1 -> Auto assign priority_tier = 2 (Grosir).
    Contoh: Beli 3 Kopi (min_qty: 3). Base revenue = 3 * 18.000 = 54.000.
    Cost = 3 * 8.000 = 24.000. Diskon 20% -> Net revenue = 43.200 > cost 24.000.
    """
    payload = {
        "campaign_name": "Grosir Kopi",
        "promo_name": "Beli 3 Kopi Diskon 20%",
        "conditions": [
            {"product_id": "PROD-KOP-001", "min_qty": 3}
        ],
        "reward": {
            "reward_type": "PERCENTAGE",
            "discount_value": 20.0,
            "applies_to_multiply": True
        },
        "valid_from": "2026-11-01T00:00:00Z",
        "valid_until": "2026-11-30T23:59:59Z"
    }
    response = client.post("/api/promotions", json=payload, headers=admin_hq_headers)
    assert response.status_code == 201
    data = response.get_json()["data"]
    assert data["priority_tier"] == 2


def test_auto_assign_tier_3_single_item_direct(client, admin_hq_headers):
    """
    Kondisi len(conditions) == 1 dan min_qty == 1 -> Auto assign priority_tier = 3 (Harga Coret).
    Contoh: Beli 1 Roti (min_qty: 1, base Rp 15rb, cost Rp 7rb). Potongan Rp 3.000 (NOMINAL_OFF).
    Net revenue = 12.000 > cost 7.000.
    """
    payload = {
        "campaign_name": "Flash Sale Roti",
        "promo_name": "Potongan Roti 3 Ribu",
        "conditions": [
            {"product_id": "PROD-ROT-001", "min_qty": 1}
        ],
        "reward": {
            "reward_type": "NOMINAL_OFF",
            "discount_value": 3000.0,
            "applies_to_multiply": True
        },
        "valid_from": "2026-11-01T00:00:00Z",
        "valid_until": "2026-11-30T23:59:59Z"
    }
    response = client.post("/api/promotions", json=payload, headers=admin_hq_headers)
    assert response.status_code == 201
    data = response.get_json()["data"]
    assert data["priority_tier"] == 3


# =========================================================================
# 3. PENGUJIAN UNIVERSAL MARGIN SAFEGUARD
# =========================================================================

def test_margin_safeguard_gagal_jika_diskon_membuat_rugi(client, admin_hq_headers):
    """
    Gagal jika net_revenue < total_cost:
    Kopi base Rp 18.000, cost Rp 8.000.
    Jika diberi diskon NOMINAL_OFF Rp 12.000 -> Net revenue = Rp 6.000.
    Karena Rp 6.000 < Rp 8.000 (HPP), wajib ditolak HTTP 400.
    """
    payload = {
        "campaign_name": "Promo Rugi",
        "promo_name": "Kopi Banting Harga",
        "conditions": [
            {"product_id": "PROD-KOP-001", "min_qty": 1}
        ],
        "reward": {
            "reward_type": "NOMINAL_OFF",
            "discount_value": 12000.0
        },
        "valid_from": "2026-12-01T00:00:00Z",
        "valid_until": "2026-12-31T23:59:59Z"
    }
    response = client.post("/api/promotions", json=payload, headers=admin_hq_headers)
    assert response.status_code == 400
    res_data = response.get_json()
    assert "Margin Safeguard Rejection" in res_data["error"]
    assert "berada di bawah total HPP" in res_data["error"]


def test_margin_safeguard_gagal_kasus_beli_a_gratis_b_mahal(client, admin_hq_headers):
    """
    Kasus FREE_PRODUCT:
    Beli 1 Kopi (Harga jual Rp 18.000, HPP Rp 8.000).
    Gratis 1 Matcha Premium (Harga jual Rp 35.000, HPP Rp 30.000).
    Base revenue = Rp 18.000.
    Total cost = HPP Kopi (Rp 8.000) + HPP Matcha (Rp 30.000) = Rp 38.000.
    Net revenue = Rp 18.000.
    Karena Rp 18.000 < Rp 38.000, wajib ditolak HTTP 400!
    """
    payload = {
        "campaign_name": "Promo Blunder",
        "promo_name": "Beli Kopi Gratis Matcha Mewah",
        "conditions": [
            {"product_id": "PROD-KOP-001", "min_qty": 1}
        ],
        "reward": {
            "reward_type": "FREE_PRODUCT",
            "discount_value": 0.0,
            "free_items": [
                {"product_id": "PROD-MAHAL-001", "free_qty": 1}
            ]
        },
        "valid_from": "2026-12-01T00:00:00Z",
        "valid_until": "2026-12-31T23:59:59Z"
    }
    response = client.post("/api/promotions", json=payload, headers=admin_hq_headers)
    assert response.status_code == 400
    res_data = response.get_json()
    assert "Margin Safeguard Rejection" in res_data["error"]


def test_margin_safeguard_sukses_kasus_beli_a_gratis_a(client, admin_hq_headers):
    """
    Kasus Buy 2 Kopi Get 1 Kopi (Beli 2 gratis 1):
    Syarat: min_qty = 2 Kopi (Base revenue: 2 * 18.000 = 36.000).
    Total cost: 2 Kopi syarat (16.000) + 1 Kopi gratis (8.000) = 24.000.
    Net revenue = 36.000 > Total cost 24.000.
    Lolos validasi!
    """
    payload = {
        "campaign_name": "Buy 2 Get 1 Kopi",
        "promo_name": "Beli 2 Kopi Gratis 1 Kopi",
        "conditions": [
            {"product_id": "PROD-KOP-001", "min_qty": 2}
        ],
        "reward": {
            "reward_type": "FREE_PRODUCT",
            "discount_value": 0.0,
            "free_items": [
                {"product_id": "PROD-KOP-001", "free_qty": 1}
            ]
        },
        "valid_from": "2026-12-01T00:00:00Z",
        "valid_until": "2026-12-31T23:59:59Z"
    }
    response = client.post("/api/promotions", json=payload, headers=admin_hq_headers)
    assert response.status_code == 201
    assert response.get_json()["status"] == "success"


# =========================================================================
# 4. PENGUJIAN TIER-BASED OVERLAP BLOCKER
# =========================================================================

def test_overlap_blocker_menolak_promo_di_tier_yang_sama_dan_tanggal_bentrok(client, admin_hq_headers):
    """
    Memastikan dua promo dengan produk syarat yang sama di Tier yang SAMA
    pada rentang tanggal yang beririsan DITOLAK (HTTP 400).
    """
    # Promo Pertama (Tier 3: Kopi Susu, rentang 1-15 Des)
    p1 = {
        "campaign_name": "Desember Ceria 1",
        "promo_name": "Kopi Diskon 10%",
        "conditions": [{"product_id": "PROD-KOP-001", "min_qty": 1}],
        "reward": {"reward_type": "PERCENTAGE", "discount_value": 10.0},
        "valid_from": "2026-12-01T00:00:00Z",
        "valid_until": "2026-12-15T23:59:59Z"
    }
    res1 = client.post("/api/promotions", json=p1, headers=admin_hq_headers)
    assert res1.status_code == 201

    # Promo Kedua (Tier 3 juga: Kopi Susu juga, rentang 10-20 Des beririsan tanggal!)
    p2 = {
        "campaign_name": "Desember Ceria 2",
        "promo_name": "Kopi Potongan 2 Ribu",
        "conditions": [{"product_id": "PROD-KOP-001", "min_qty": 1}],
        "reward": {"reward_type": "NOMINAL_OFF", "discount_value": 2000.0},
        "valid_from": "2026-12-10T00:00:00Z",
        "valid_until": "2026-12-20T23:59:59Z"
    }
    res2 = client.post("/api/promotions", json=p2, headers=admin_hq_headers)
    assert res2.status_code == 400
    assert "Overlap Rejection" in res2.get_json()["error"]


def test_overlap_blocker_mengizinkan_produk_sama_di_tier_berbeda(client, admin_hq_headers):
    """
    Aturan Spesial:
    Produk yang sama BOLEH terdaftar di tanggal yang sama asalkan BERBEDA priority_tier!
    Contoh: Kopi ada di Tier 3 (Diskon langsung) sekaligus ikut di Tier 1 (Bundling Kopi + Roti).
    """
    # Promo Tier 3 (Kopi langsung, rentang Januari)
    p_tier3 = {
        "campaign_name": "Promo Januari",
        "promo_name": "Kopi Diskon Awal Tahun",
        "conditions": [{"product_id": "PROD-KOP-001", "min_qty": 1}],
        "reward": {"reward_type": "PERCENTAGE", "discount_value": 10.0},
        "valid_from": "2027-01-01T00:00:00Z",
        "valid_until": "2027-01-31T23:59:59Z"
    }
    res_tier3 = client.post("/api/promotions", json=p_tier3, headers=admin_hq_headers)
    assert res_tier3.status_code == 201

    # Promo Tier 1 (Kombo Kopi + Roti di tanggal yang sama)
    p_tier1 = {
        "campaign_name": "Kombo Januari",
        "promo_name": "Kombo Kopi Roti Awal Tahun",
        "conditions": [
            {"product_id": "PROD-KOP-001", "min_qty": 1},
            {"product_id": "PROD-ROT-001", "min_qty": 1}
        ],
        "reward": {"reward_type": "FIXED_PRICE", "discount_value": 26000.0},
        "valid_from": "2027-01-01T00:00:00Z",
        "valid_until": "2027-01-31T23:59:59Z"
    }
    res_tier1 = client.post("/api/promotions", json=p_tier1, headers=admin_hq_headers)
    assert res_tier1.status_code == 201
    assert res_tier1.get_json()["status"] == "success"

    # Promo Tier 2 (Grosir Kopi beli >= 3 diskon nominal di tanggal yang sama)
    p_tier2 = {
        "campaign_name": "Grosir Kopi",
        "promo_name": "Kopi Beli 3 Hemat",
        "conditions": [{"product_id": "PROD-KOP-001", "min_qty": 3}],
        "reward": {"reward_type": "NOMINAL_OFF", "discount_value": 3000.0},
        "valid_from": "2027-01-05T00:00:00",  # Naive ISO datetime
        "valid_until": "2027-01-20T23:59:59"
    }
    res_tier2 = client.post("/api/promotions", json=p_tier2, headers=admin_hq_headers)
    assert res_tier2.status_code == 201
    assert res_tier2.get_json()["status"] == "success"

    # Coba buat promo lagi di Tier 2 untuk produk Kopi yang sama pada tanggal beririsan -> Wajib DITOLAK
    p_tier2_conflict = {
        "campaign_name": "Grosir Kopi Duplikat",
        "promo_name": "Kopi Beli 2 Diskon Lagi",
        "conditions": [{"product_id": "PROD-KOP-001", "min_qty": 2}],
        "reward": {"reward_type": "NOMINAL_OFF", "discount_value": 2000.0},
        "valid_from": "2027-01-10T00:00:00",
        "valid_until": "2027-01-25T23:59:59"
    }
    res_conflict = client.post("/api/promotions", json=p_tier2_conflict, headers=admin_hq_headers)
    assert res_conflict.status_code == 400
    assert "Overlap Rejection" in res_conflict.get_json()["error"]


# =========================================================================
# 5. PENGUJIAN DEAKTIVASI PROMOSI DENGAN KONFIRMASI
# =========================================================================

def test_deaktivasi_promosi_dengan_konfirmasi_nama(client, admin_hq_headers):
    """Memastikan deaktivasi promo meminta konfirmasi promo_name yang cocok"""
    payload = {
        "campaign_name": "Hapus Nanti",
        "promo_name": "Promo Tester Deaktivasi",
        "conditions": [{"product_id": "PROD-ROT-001", "min_qty": 1}],
        "reward": {"reward_type": "PERCENTAGE", "discount_value": 5.0},
        "valid_from": "2027-02-01T00:00:00Z",
        "valid_until": "2027-02-28T23:59:59Z"
    }
    res_create = client.post("/api/promotions", json=payload, headers=admin_hq_headers)
    promo_id = res_create.get_json()["data"]["_id"]

    # Gagal tanpa konfirmasi
    res_fail = client.delete(f"/api/promotions/{promo_id}", json={}, headers=admin_hq_headers)
    assert res_fail.status_code == 400

    # Sukses dengan konfirmasi nama
    res_del = client.delete(
        f"/api/promotions/{promo_id}",
        json={"promo_name": "Promo Tester Deaktivasi"},
        headers=admin_hq_headers
    )
    assert res_del.status_code == 200

    # Cek bahwa is_active sekarang False
    res_get = client.get(f"/api/promotions/{promo_id}", headers=admin_hq_headers)
    assert res_get.get_json()["data"]["is_active"] is False
