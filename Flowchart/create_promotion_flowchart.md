# Flowchart Pembuatan Promosi (Create Promotion)

Flowchart ini memetakan alur pembuatan program promosi oleh Admin Produk, mencakup validasi input, verifikasi produk aktif, evaluasi Universal Margin Safeguard (anti rugi), serta deteksi konflik Tier Overlap Blocker.

![Flowchart Pembuatan Promosi](create_promotion_flowchart.png)

```mermaid
flowchart TD
    Start(["Mulai Buat Promosi"]) --> InputData["Admin Produk Input Parameter Promo di Dashboard"]
    InputData --> SendAPI["Kirim Request (POST /api/promotions)"]
    
    SendAPI --> CheckRole{"Apakah Role = ADMIN_PRODUK?"}
    CheckRole -- "Bukan" --> RejectAuth["Tolak 403 (Forbidden)"]
    RejectAuth --> EndFail(["Pembuatan Promo Ditolak"])

    CheckRole -- "Ya" --> ValidateBasic{"Validasi Format & Tanggal (valid_until > valid_from)?"}
    ValidateBasic -- "Format Salah" --> RejectBasic["Tolak 400 (Parameter Tidak Valid)"]
    RejectBasic --> EndFail

    ValidateBasic -- "Valid" --> CheckActiveProducts{"Cek Status Produk di master_products"}
    CheckActiveProducts -- "Ada Produk Non-Aktif / Hilang" --> RejectProd["Tolak 400 (Produk Tidak Valid)"]
    RejectProd --> EndFail

    CheckActiveProducts -- "Semua Aktif" --> MarginSafeguard{"Hitung Margin Safeguard: Apakah Net Revenue >= Total HPP Modal?"}
    MarginSafeguard -- "Rugi (Net Revenue < Modal HPP)" --> RejectMargin["Tolak 400 (Margin Safeguard Rejection: Program Jual Rugi Ditolak)"]
    RejectMargin --> EndFail

    MarginSafeguard -- "Aman (Profit)" --> OverlapCheck{"Cek Overlap Blocker: Apakah ada produk yang sama pada promo aktif di Tier yang sama pada rentang tanggal beririsan?"}
    OverlapCheck -- "Ada Konflik di Tier Sama" --> RejectOverlap["Tolak 400 (Overlap Conflict Rejection: Produk Sudah Terdaftar di Promo Aktif Tier Ini)"]
    RejectOverlap --> EndFail

    OverlapCheck -- "Tidak Ada Konflik" --> GeneratePromoId["Generate ID: PRM-T{tier}-{UUID}"]
    GeneratePromoId --> SavePromo["Simpan Dokumen Promo ke Koleksi master_promo"]
    SavePromo --> WriteAudit["Catat Aktivitas ke audit_logs (CREATE_PROMO)"]
    WriteAudit --> ResponseSuccess["Kirim Response 201 Created"]
    ResponseSuccess --> EndSuccess(["Promosi Aktif & Siap Digunakan Kasir"])
```
