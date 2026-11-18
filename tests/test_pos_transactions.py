import pytest
from datetime import datetime, timezone


@pytest.fixture(autouse=True)
def open_default_cashier_session(client, cashier_headers):
    """Pastikan sesi kasir terbuka secara default untuk test checkout standar"""
    client.post("/api/pos/session/open", json={"store_id": "STR-JKT-001"}, headers=cashier_headers)
    yield


# =========================================================================
# 1. TEST 4-TIER WATERFALL CART CALCULATOR (NON-STACKING QUANTITY LOCK)
# =========================================================================

def test_kalkulasi_keranjang_gabungan_tier_1_2_3_tanpa_double_dipping(client, cashier_headers, fake_promotions):
    """
    Skenario:
    Pelanggan membeli 4 Kopi (@18.000) dan 1 Roti (@15.000). Total gross = 72.000 + 15.000 = 87.000.
    Promo aktif:
    1. Tier 1 (Bundling Combo): 1 Kopi + 1 Roti = FIXED_PRICE Rp 25.000.
       Diskon = (18.000 + 15.000) - 25.000 = Rp 8.000.
       Unit terkunci: 1 Kopi & 1 Roti. (Sisa: 3 Kopi, 0 Roti).
    2. Tier 2 (Grosir): Beli 2 Kopi dapat diskon PERCENTAGE 20%.
       Diskon = (2 * 18.000) * 0.20 = Rp 7.200.
       Unit terkunci: 2 Kopi. (Sisa: 1 Kopi).
    3. Tier 3 (Harga Coret): Beli 1 Kopi dapat potongan NOMINAL_OFF Rp 2.000.
       Diskon = Rp 2.000.
       Unit terkunci: 1 Kopi. (Sisa: 0 Kopi).
       
    Total Diskon Promo = 8.000 + 7.200 + 2.000 = Rp 17.200.
    Grand Total = 87.000 - 17.200 = Rp 69.800.
    """
    # Daftarkan promo ke in-memory collection
    fake_promotions.docs = [
        {
            "_id": "PRM-T1-COMBO",
            "promo_name": "Paket Sarapan",
            "priority_tier": 1,
            "involved_product_ids": ["PROD-KOP-001", "PROD-ROT-001"],
            "conditions": [
                {"product_id": "PROD-KOP-001", "min_qty": 1},
                {"product_id": "PROD-ROT-001", "min_qty": 1}
            ],
            "reward": {
                "reward_type": "FIXED_PRICE",
                "discount_value": 25000.0,
                "applies_to_multiply": True
            },
            "valid_from": "2020-01-01T00:00:00Z",
            "valid_until": "2030-12-31T23:59:59Z",
            "is_active": True
        },
        {
            "_id": "PRM-T2-WHOLESALE",
            "promo_name": "Grosir 2 Kopi 20%",
            "priority_tier": 2,
            "involved_product_ids": ["PROD-KOP-001"],
            "conditions": [
                {"product_id": "PROD-KOP-001", "min_qty": 2}
            ],
            "reward": {
                "reward_type": "PERCENTAGE",
                "discount_value": 20.0,
                "applies_to_multiply": True
            },
            "valid_from": "2020-01-01T00:00:00Z",
            "valid_until": "2030-12-31T23:59:59Z",
            "is_active": True
        },
        {
            "_id": "PRM-T3-DIRECT",
            "promo_name": "Potongan Kopi 2K",
            "priority_tier": 3,
            "involved_product_ids": ["PROD-KOP-001"],
            "conditions": [
                {"product_id": "PROD-KOP-001", "min_qty": 1}
            ],
            "reward": {
                "reward_type": "NOMINAL_OFF",
                "discount_value": 2000.0,
                "applies_to_multiply": True
            },
            "valid_from": "2020-01-01T00:00:00Z",
            "valid_until": "2030-12-31T23:59:59Z",
            "is_active": True
        }
    ]

    payload = {
        "store_id": "STR-JKT-001",
        "items": [
            {"product_id": "PROD-KOP-001", "qty": 4},
            {"product_id": "PROD-ROT-001", "qty": 1}
        ]
    }

    response = client.post("/api/pos/calculate", json=payload, headers=cashier_headers)
    assert response.status_code == 200
    data = response.get_json()["data"]

    assert data["gross_subtotal"] == 87000.0
    assert data["total_promo_discount"] == 17200.0
    assert data["grand_total"] == 69800.0
    assert len(data["applied_promos"]) == 3


def test_skenario_beli_2_gratis_1_free_product(client, cashier_headers, fake_promotions):
    """
    Skenario:
    Promo: Beli 2 Kopi Gratis 1 Kopi (reward_type = 'FREE_PRODUCT').
    Syarat min_qty: 2, gratis free_qty: 1 -> Total 3 unit fisik wajib ada di keranjang.
    Gross: 3 * 18.000 = 54.000.
    Diskon: 1x harga kopi = Rp 18.000.
    Grand Total: 36.000.
    Total COGS: 3 * 8.000 = Rp 24.000 (HPP barang gratis tetap dihitung modal!).
    Laba kotor: 36.000 - 24.000 = Rp 12.000.
    """
    fake_promotions.docs = [
        {
            "_id": "PRM-B2G1",
            "promo_name": "Beli 2 Gratis 1 Kopi",
            "priority_tier": 2,
            "involved_product_ids": ["PROD-KOP-001"],
            "conditions": [
                {"product_id": "PROD-KOP-001", "min_qty": 2}
            ],
            "reward": {
                "reward_type": "FREE_PRODUCT",
                "discount_value": 0.0,
                "free_items": [
                    {"product_id": "PROD-KOP-001", "free_qty": 1}
                ],
                "applies_to_multiply": True
            },
            "valid_from": "2020-01-01T00:00:00Z",
            "valid_until": "2030-12-31T23:59:59Z",
            "is_active": True
        }
    ]

    payload = {
        "store_id": "STR-JKT-001",
        "items": [
            {"product_id": "PROD-KOP-001", "qty": 3}
        ]
    }

    response = client.post("/api/pos/calculate", json=payload, headers=cashier_headers)
    assert response.status_code == 200
    data = response.get_json()["data"]

    assert data["gross_subtotal"] == 54000.0
    assert data["total_promo_discount"] == 18000.0
    assert data["grand_total"] == 36000.0
    assert data["total_cogs"] == 24000.0
    assert data["gross_profit"] == 12000.0


# =========================================================================
# 2. TEST ZERO-TRUST CHECKOUT & POTONG STOK / KUOTA VOUCHER
# =========================================================================

def test_checkout_sukses_potong_stok_dan_kuota_voucher(client, cashier_headers, fake_vouchers, fake_inventory):
    """
    Checkout sukses:
    1. Mengurangi stock_qty di store_inventory
    2. Menambah used_count di vouchers
    3. Menyimpan dokumen transaksi berstatus SUCCESS
    """
    # Daftarkan voucher aktif
    fake_vouchers.docs = [
        {
            "_id": "HEMAT10",
            "voucher_code": "HEMAT10",
            "campaign_name": "Campaign Hemat",
            "discount_type": "NOMINAL",
            "discount_value": 10000.0,
            "min_purchase": 20000.0,
            "quota": 5,
            "used_count": 0,
            "valid_from": "2020-01-01T00:00:00Z",
            "valid_until": "2030-12-31T23:59:59Z",
            "is_active": True
        }
    ]

    # Stok awal kopi di JKT adalah 50
    stok_awal = fake_inventory.find_one({"store_id": "STR-JKT-001", "product_id": "PROD-KOP-001"})["stock_qty"]
    assert stok_awal == 50

    payload = {
        "store_id": "STR-JKT-001",
        "items": [
            {"product_id": "PROD-KOP-001", "qty": 2}
        ],
        "voucher_code": "HEMAT10",
        "payment_method": "CASH"
    }

    response = client.post("/api/pos/checkout", json=payload, headers=cashier_headers)
    assert response.status_code == 201
    trx = response.get_json()["data"]
    assert trx["status"] == "SUCCESS"
    assert trx["grand_total"] == 26000.0  # (2 * 18.000) - 10.000 voucher

    # Verifikasi stok terpotong 2 unit -> sisa 48
    stok_akhir = fake_inventory.find_one({"store_id": "STR-JKT-001", "product_id": "PROD-KOP-001"})["stock_qty"]
    assert stok_akhir == 48

    # Verifikasi kuota voucher bertambah used_count = 1
    vch_akhir = fake_vouchers.find_one({"_id": "HEMAT10"})
    assert vch_akhir["used_count"] == 1


# =========================================================================
# 3. TEST VOID TRANSAKSI & REVERSAL (NORMAL VS KARANTINA)
# =========================================================================

def test_void_transaksi_normal_mengembalikan_stok_dan_voucher(client, cashier_headers, manager_headers, fake_vouchers, fake_inventory):
    """
    Void normal (return_to_quarantine = False):
    Mengembalikan stock_qty reguler dan mengembalikan used_count voucher (-1).
    """
    fake_vouchers.docs = [
        {
            "_id": "DISKON5",
            "voucher_code": "DISKON5",
            "campaign_name": "Test",
            "discount_type": "NOMINAL",
            "discount_value": 5000.0,
            "min_purchase": 10000.0,
            "quota": 10,
            "used_count": 0,
            "valid_from": "2020-01-01T00:00:00Z",
            "valid_until": "2030-12-31T23:59:59Z",
            "is_active": True
        }
    ]

    # Kasir melakukan checkout 2 Kopi
    res_chk = client.post("/api/pos/checkout", json={
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-KOP-001", "qty": 2}],
        "voucher_code": "DISKON5"
    }, headers=cashier_headers)
    trx_id = res_chk.get_json()["data"]["_id"]

    # Cek used_count voucher bertambah 1
    assert fake_vouchers.find_one({"_id": "DISKON5"})["used_count"] == 1

    # MANAGER melakukan VOID dengan alasan batal transaksi (tanpa karantina)
    res_void = client.post(f"/api/pos/transactions/{trx_id}/void", json={
        "void_reason": "Pelanggan salah pesan dan membatalkan transaksi"
    }, headers=manager_headers)

    assert res_void.status_code == 200
    data_void = res_void.get_json()["data"]
    assert data_void["status"] == "VOIDED"
    assert data_void["void_reason"] == "Pelanggan salah pesan dan membatalkan transaksi"

    # Verifikasi stok kopi kembali bertambah +2 ke stock_qty reguler
    inv = fake_inventory.find_one({"store_id": "STR-JKT-001", "product_id": "PROD-KOP-001"})
    assert inv["stock_qty"] == 50  # Kembali ke 50

    # Verifikasi used_count voucher kembali berkurang 1 (jadi 0)
    vch = fake_vouchers.find_one({"_id": "DISKON5"})
    assert vch["used_count"] == 0


def test_void_tanpa_karantina_stok_selalu_kembali_ke_stock_qty(client, cashier_headers, manager_headers, fake_inventory):
    """
    Arsitektur Terbaru: Fitur Karantina Dihapus Sepenuhnya.
    Void SELALU mengembalikan stok barang ke stock_qty normal siap jual,
    tanpa menyentuh field karantina apa pun.
    """
    # Checkout 2 Roti (stok awal 40 -> jadi 38)
    res_chk = client.post("/api/pos/checkout", json={
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-ROT-001", "qty": 2}]
    }, headers=cashier_headers)
    trx_id = res_chk.get_json()["data"]["_id"]

    inv_after_chk = fake_inventory.find_one({"store_id": "STR-JKT-001", "product_id": "PROD-ROT-001"})
    assert inv_after_chk["stock_qty"] == 38

    # Manager melakukan VOID
    res_void = client.post(f"/api/pos/transactions/{trx_id}/void", json={
        "void_reason": "Batal transaksi kasir"
    }, headers=manager_headers)

    assert res_void.status_code == 200

    # Cek inventaris: stock_qty otomatis bertambah kembali +2 menjadi 40
    inv_after_void = fake_inventory.find_one({"store_id": "STR-JKT-001", "product_id": "PROD-ROT-001"})
    assert inv_after_void["stock_qty"] == 40


def test_void_ditolak_jika_dilakukan_oleh_role_cashier_atau_admin_hq(client, cashier_headers, admin_hq_headers):
    """
    Guardrail RBAC Baru:
    Endpoint void SEKARANG HANYA BOLEH diakses oleh role MANAGER cabang.
    Role CASHIER dan ADMIN_HQ DITOLAK dengan status 403 Forbidden.
    """
    # 1. CASHIER ditolak
    res_csh = client.post("/api/pos/transactions/TRX-DUMMY/void", json={
        "void_reason": "Coba void sendiri"
    }, headers=cashier_headers)
    assert res_csh.status_code == 403
    assert "Akses Ditolak" in res_csh.get_json()["message"]

    # 2. ADMIN_HQ juga DITOLAK (hanya MANAGER cabang yang boleh)
    res_hq = client.post("/api/pos/transactions/TRX-DUMMY/void", json={
        "void_reason": "Admin HQ coba void"
    }, headers=admin_hq_headers)
    assert res_hq.status_code == 403
    assert "Akses Ditolak" in res_hq.get_json()["message"]


def test_void_ditolak_jika_manager_cabang_lain_mencoba_void_transaksi_toko_berbeda(client, cashier_headers, manager_sby_headers):
    """
    Strict Store Manager Isolation:
    Manager cabang Surabaya (STR-SBY-001) DILARANG mem-void transaksi cabang Jakarta (STR-JKT-001).
    Wajib ditolak dengan HTTP 403: 'Akses ditolak: Anda hanya dapat membatalkan transaksi di cabang Anda sendiri.'
    """
    # 1. Checkout transaksi di Jakarta (STR-JKT-001)
    res_chk = client.post("/api/pos/checkout", json={
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-KOP-001", "qty": 1}],
        "payment_method": "CASH"
    }, headers=cashier_headers)
    assert res_chk.status_code == 201
    trx_id = res_chk.get_json()["data"]["_id"]

    # 2. Manager Surabaya (STR-SBY-001) mencoba void transaksi toko Jakarta
    res_void = client.post(f"/api/pos/transactions/{trx_id}/void", json={
        "void_reason": "Manager Surabaya iseng void toko Jakarta"
    }, headers=manager_sby_headers)

    assert res_void.status_code == 403
    assert res_void.get_json()["error"] == "Akses ditolak: Anda hanya dapat membatalkan transaksi di cabang Anda sendiri."


# =========================================================================
# 4. TEST PEMBAYARAN TUNAI (KEMBALIAN) & CETAK/DOWNLOAD STRUK
# =========================================================================

def test_checkout_tunai_dengan_uang_kembalian(client, cashier_headers):
    """
    Memastikan kasir dapat menerima uang tunai (cash_tendered)
    dan sistem otomatis menghitung uang kembalian (change_amount).
    """
    # Beli 1 Kopi (Rp 18.000). Bayar pakai uang Rp 50.000 -> Kembalian Rp 32.000.
    payload = {
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-KOP-001", "qty": 1}],
        "payment_method": "CASH",
        "cash_tendered": 50000.0
    }
    res = client.post("/api/pos/checkout", json=payload, headers=cashier_headers)
    assert res.status_code == 201
    trx = res.get_json()["data"]
    assert trx["grand_total"] == 18000.0
    assert trx["cash_tendered"] == 50000.0
    assert trx["change_amount"] == 32000.0

    # Gagal jika uang yang diserahkan kurang dari total belanja
    payload_kurang = {
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-KOP-001", "qty": 1}],
        "payment_method": "CASH",
        "cash_tendered": 10000.0
    }
    res_kurang = client.post("/api/pos/checkout", json=payload_kurang, headers=cashier_headers)
    assert res_kurang.status_code == 400
    assert "kurang dari total belanja" in res_kurang.get_json()["error"]


def test_cetak_dan_download_struk_thermal(client, cashier_headers):
    """
    Memastikan struk kasir thermal dapat dilihat (JSON)
    dan dapat di-download langsung sebagai file teks attachment.
    """
    # Checkout 1 Kopi
    res_chk = client.post("/api/pos/checkout", json={
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-KOP-001", "qty": 1}],
        "payment_method": "CASH",
        "cash_tendered": 20000.0
    }, headers=cashier_headers)
    trx_id = res_chk.get_json()["data"]["_id"]

    # 1. Preview teks struk
    res_receipt = client.get(f"/api/pos/transactions/{trx_id}/receipt", headers=cashier_headers)
    assert res_receipt.status_code == 200
    struk_text = res_receipt.get_json()["receipt_text"]
    assert "TOKO RITEL KITA - CABANG SUDIRMAN" in struk_text
    assert "Kopi Susu Gula Aren" in struk_text
    assert "Kembalian" in struk_text

    # 2. Download file struk (.txt)
    res_download = client.get(f"/api/pos/transactions/{trx_id}/receipt?format=download", headers=cashier_headers)
    assert res_download.status_code == 200
    assert res_download.mimetype == "text/plain"
    assert "attachment;filename=" in res_download.headers["Content-Disposition"]


# =========================================================================
# 5. TEST RIWAYAT & SUMMARY TRANSAKSI HARI INI (ISOLASI PER KASIR)
# =========================================================================

def test_get_today_transactions_kasir_terisolasi_dan_summary_akurat(client, cashier_headers, manager_headers):
    """
    Spesifikasi Baru:
    1. Kasir hanya melihat transaksi hari ini miliknya sendiri.
    2. Ringkasan summary (total_transactions & total_revenue) HANYA menghitung status 'SUCCESS'
       dan mengabaikan transaksi yang berstatus 'VOIDED'.
    """
    # 1. Kasir checkout 2 transaksi
    # Trx 1: 1 Kopi (Rp 18.000)
    res1 = client.post("/api/pos/checkout", json={
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-KOP-001", "qty": 1}],
        "payment_method": "CASH"
    }, headers=cashier_headers)
    assert res1.status_code == 201
    trx1_id = res1.get_json()["data"]["_id"]

    # Trx 2: 1 Roti (Rp 15.000)
    res2 = client.post("/api/pos/checkout", json={
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-ROT-001", "qty": 1}],
        "payment_method": "CASH"
    }, headers=cashier_headers)
    assert res2.status_code == 201

    # 2. Manager melakukan VOID pada Trx 1
    res_void = client.post(f"/api/pos/transactions/{trx1_id}/void", json={
        "void_reason": "Pembeli salah pesan kopi"
    }, headers=manager_headers)
    assert res_void.status_code == 200

    # 3. Kasir memanggil GET /api/pos/transactions/today
    res_today = client.get("/api/pos/transactions/today", headers=cashier_headers)
    assert res_today.status_code == 200

    body = res_today.get_json()
    assert body["status"] == "success"
    data = body["data"]
    summary = body["summary"]

    # Total data transaksi ada 2 (1 SUCCESS, 1 VOIDED)
    assert len(data) >= 2

    # Namun summary HANYA menghitung yang SUCCESS (Trx 2 senilai 15.000)
    assert summary["total_transactions"] == 1
    assert summary["total_revenue"] == 15000.0


def test_get_today_transactions_manager_dapat_melihat_seluruh_kasir(client, manager_headers):
    """
    Manager dapat melihat seluruh transaksi cabang hari ini.
    """
    res = client.get("/api/pos/transactions/today", headers=manager_headers)
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "success"
    assert "data" in body
    assert "summary" in body


# =========================================================================
# 6. TEST REGISTER SESSIONS (BUKA / TUTUP SESI KASIR)
# =========================================================================

def test_session_status_saat_belum_ada_sesi(client, cashier_headers):
    """
    Ketika kasir belum membuka sesi (atau sudah ditutup), GET /api/pos/session/status
    mengembalikan has_active_session: False dan session: None.
    """
    # Tutup sesi default terlebih dahulu
    client.post("/api/pos/session/close", headers=cashier_headers)

    res = client.get("/api/pos/session/status", headers=cashier_headers)
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "success"
    assert body["has_active_session"] is False
    assert body["session"] is None
    assert body["total_cash"] == 0
    assert body["total_digital"] == 0


def test_buka_sesi_kasir_sukses_dan_gagal_jika_sudah_open(client, cashier_headers):
    """
    1. Membuka sesi baru dengan status OPEN.
    2. Menolak pembukaan sesi kedua jika sesi pertama belum ditutup.
    """
    # Tutup sesi default dulu
    client.post("/api/pos/session/close", headers=cashier_headers)

    # 1. Buka sesi baru
    res_open = client.post("/api/pos/session/open", json={"store_id": "STR-JKT-001"}, headers=cashier_headers)
    assert res_open.status_code == 201
    body_open = res_open.get_json()
    assert body_open["status"] == "success"
    assert body_open["session"]["status"] == "OPEN"
    assert body_open["session"]["session_id"] is not None

    # 2. Coba buka lagi saat masih OPEN -> Ditolak 400
    res_double = client.post("/api/pos/session/open", json={"store_id": "STR-JKT-001"}, headers=cashier_headers)
    assert res_double.status_code == 400
    assert "masih memiliki sesi aktif" in res_double.get_json()["error"]


def test_transaksi_gagal_jika_kasir_belum_buka_sesi(client, cashier_headers):
    """
    Transaksi POS WAJIB ditolak 400 dengan pesan 'Buka sesi kasir terlebih dahulu'
    jika kasir belum memiliki sesi yang berstatus OPEN.
    """
    # Tutup sesi kasir terlebih dahulu
    client.post("/api/pos/session/close", headers=cashier_headers)

    payload = {
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-KOP-001", "qty": 1}],
        "payment_method": "CASH",
        "cash_tendered": 50000.0
    }
    res = client.post("/api/pos/transactions", json=payload, headers=cashier_headers)
    assert res.status_code == 400
    assert res.get_json()["error"] == "Buka sesi kasir terlebih dahulu"


def test_transaksi_sukses_menyisipkan_session_id_aktif(client, cashier_headers):
    """
    Transaksi yang berhasil wajib menyisipkan session_id kasir aktif ke dokumen transaksi.
    """
    # Ambil session_id aktif
    res_status = client.get("/api/pos/session/status", headers=cashier_headers)
    sess_id = res_status.get_json()["session"]["session_id"]

    payload = {
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-KOP-001", "qty": 1}],
        "payment_method": "CASH",
        "cash_tendered": 20000.0
    }
    res_trx = client.post("/api/pos/transactions", json=payload, headers=cashier_headers)
    assert res_trx.status_code == 201
    trx_data = res_trx.get_json()["data"]
    assert trx_data["session_id"] == sess_id


def test_tutup_sesi_kasir_dan_kalkulasi_total_cash_total_digital(client, cashier_headers):
    """
    Saat sesi ditutup:
    - Status sesi berubah jadi CLOSED dan tercatat end_time.
    - Menghitung agregasi transaksi: total_cash untuk pembayaran CASH dan total_digital untuk non-CASH.
    """
    # 1. Transaksi CASH (1 Kopi Susu @ 18.000)
    client.post("/api/pos/transactions", json={
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-KOP-001", "qty": 1}],
        "payment_method": "CASH",
        "cash_tendered": 20000.0
    }, headers=cashier_headers)

    # 2. Transaksi Digital / Non-Tunai (1 Roti Coklat @ 15.000)
    client.post("/api/pos/transactions", json={
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-ROT-001", "qty": 1}],
        "payment_method": "DIGITAL"
    }, headers=cashier_headers)

    # 3. Cek status sebelum tutup (realtime aggregation)
    res_status = client.get("/api/pos/session/status", headers=cashier_headers)
    assert res_status.status_code == 200
    body_status = res_status.get_json()
    assert body_status["total_cash"] == 18000
    assert body_status["total_digital"] == 15000

    # 4. Tutup sesi
    res_close = client.post("/api/pos/session/close", headers=cashier_headers)
    assert res_close.status_code == 200
    body_close = res_close.get_json()
    closed_sess = body_close["session"]
    assert closed_sess["status"] == "CLOSED"
    assert closed_sess["end_time"] is not None
    assert closed_sess["total_cash"] == 18000
    assert closed_sess["total_digital"] == 15000


def test_riwayat_transaksi_kasir_hanya_menampilkan_sesi_aktif(client, cashier_headers):
    """
    Endpoint GET /api/pos/transactions/today milik kasir HANYA menampilkan transaksi
    dari session_id yang sedang aktif saat ini.
    """
    # Transaksi di Sesi 1
    res1 = client.post("/api/pos/transactions", json={
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-KOP-001", "qty": 1}],
        "payment_method": "CASH",
        "cash_tendered": 20000.0
    }, headers=cashier_headers)
    assert res1.status_code == 201

    # Tutup Sesi 1
    client.post("/api/pos/session/close", headers=cashier_headers)

    # Saat sesi sudah ditutup, riwayat kasir kosong (karena tidak ada sesi OPEN)
    res_today_closed = client.get("/api/pos/transactions/today", headers=cashier_headers)
    assert res_today_closed.status_code == 200
    assert len(res_today_closed.get_json()["data"]) == 0

    # Buka Sesi 2
    client.post("/api/pos/session/open", json={"store_id": "STR-JKT-001"}, headers=cashier_headers)

    # Transaksi di Sesi 2
    res2 = client.post("/api/pos/transactions", json={
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-ROT-001", "qty": 1}],
        "payment_method": "CASH",
        "cash_tendered": 15000.0
    }, headers=cashier_headers)
    assert res2.status_code == 201

    # Riwayat kasir HANYA memuat transaksi dari Sesi 2 (1 transaksi)
    res_today_s2 = client.get("/api/pos/transactions/today", headers=cashier_headers)
    assert res_today_s2.status_code == 200
    body = res_today_s2.get_json()
    assert len(body["data"]) == 1
    assert body["data"][0]["_id"] == res2.get_json()["data"]["_id"]
    assert body["summary"]["total_transactions"] == 1
    assert body["summary"]["total_revenue"] == 15000.0


# =========================================================================
# 7. TEST KATALOG PRODUK KASIR (GET /api/pos/products)
# =========================================================================

def test_pos_products_kasir_dapat_melihat_katalog_dan_stok_cabang(client, cashier_headers):
    """
    Kasir dapat melihat katalog produk aktif beserta stok cabang tanpa membocorkan average_cost.
    """
    res = client.get("/api/pos/products?store_id=STR-JKT-001", headers=cashier_headers)
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "success"
    assert "data" in body
    assert len(body["data"]) >= 1

    first_item = body["data"][0]
    assert "name" in first_item
    assert "price" in first_item
    assert "stock" in first_item
    # Pastikan average_cost TIDAK dibocorkan ke kasir
    assert "average_cost" not in first_item


# =========================================================================
# 8. TEST PROTEKSI TOKO NON-AKTIF (IMPACT DEAKTIVASI TOKO TERHADAP KASIR)
# =========================================================================

def test_transaksi_kasir_ditolak_jika_toko_non_aktif(client, cashier_headers, fake_stores):
    """
    Jika status toko non-aktif (is_active = False):
    1. Buka sesi kasir ditolak.
    2. Status sesi mengembalikan is_store_active = False.
    3. Eksekusi checkout ditolak.
    4. Permintaan token Midtrans ditolak.
    """
    # 1. Nonaktifkan toko STR-JKT-001
    fake_stores.update_one({"_id": "STR-JKT-001"}, {"$set": {"is_active": False}})

    # Pengecekan status sesi & status keaktifan toko
    res_status = client.get("/api/pos/session/status?store_id=STR-JKT-001", headers=cashier_headers)
    assert res_status.status_code == 200
    assert res_status.get_json()["is_store_active"] is False

    # Buka sesi kasir di toko non-aktif harus ditolak
    res_open = client.post("/api/pos/session/open", json={"store_id": "STR-JKT-001"}, headers=cashier_headers)
    assert res_open.status_code == 400
    assert "Toko sedang dinonaktifkan" in res_open.get_json()["error"]

    # Checkout tunai di toko non-aktif harus ditolak
    cart_payload = {
        "store_id": "STR-JKT-001",
        "items": [{"product_id": "PROD-KOP-001", "qty": 1}],
        "payment_method": "CASH",
        "cash_tendered": 20000.0
    }
    res_chk = client.post("/api/pos/checkout", json=cart_payload, headers=cashier_headers)
    assert res_chk.status_code == 400
    assert "Toko sedang dinonaktifkan" in res_chk.get_json()["error"]

    # Inisialisasi Midtrans di toko non-aktif harus ditolak
    res_mid = client.post("/api/pos/checkout/midtrans-token", json=cart_payload, headers=cashier_headers)
    assert res_mid.status_code == 400
    assert "Toko sedang dinonaktifkan" in res_mid.get_json()["error"]

    # Pulihkan status toko STR-JKT-001 menjadi aktif agar tidak mengganggu fixture lain
    fake_stores.update_one({"_id": "STR-JKT-001"}, {"$set": {"is_active": True}})








