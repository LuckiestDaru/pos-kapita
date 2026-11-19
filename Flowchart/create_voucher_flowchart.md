# Flowchart Pembuatan Voucher Belanja (Create Voucher)

Flowchart ini memetakan alur pembuatan voucher belanja oleh Admin Produk, baik untuk cabang Voucher Tunggal/Global maupun pembuatan kupon unik massal (Bulk Campaign).

![Flowchart Pembuatan Voucher](create_voucher_flowchart.png)

```mermaid
flowchart TD
    Start(["Mulai Buat Voucher"]) --> ChooseType{"Pilih Tipe Pembuatan Voucher"}

    %% Cabang A: Voucher Global
    ChooseType -- "Voucher Global (1 Kode)" --> InputGlobal["Input: Nama Kampanye, Kode Voucher, Diskon, Min. Belanja, Periode, Kuota"]
    InputGlobal --> PostGlobal["POST /api/vouchers"]
    PostGlobal --> GuardGlobal{"Role = ADMIN_PRODUK?"}
    GuardGlobal -- "Bukan" --> RejectAuthA["Tolak 403"]
    RejectAuthA --> EndFail(["Gagal"])
    GuardGlobal -- "Ya" --> ValidateGlobal{"Validasi: Diskon Valid & min_purchase >= Diskon Nominal?"}
    ValidateGlobal -- "Tidak Valid" --> RejectValA["Tolak 400 (Parameter Salah)"]
    RejectValA --> EndFail
    ValidateGlobal -- "Valid" --> CheckCodeUnique{"Apakah Kode Voucher Belum Pernah Dipakai?"}
    CheckCodeUnique -- "Sudah Ada" --> RejectDup["Tolak 400 (Kode Voucher Sudah Terdaftar)"]
    RejectDup --> EndFail
    CheckCodeUnique -- "Unik" --> SaveGlobal["Simpan ke master_voucher (generation_type: 'GLOBAL')"]
    SaveGlobal --> AuditGlobal["Catat audit_logs (CREATE_VOUCHER)"]
    AuditGlobal --> SuccessA["Kirim Response 201 Created"]
    SuccessA --> EndSuccess(["Voucher Global Siap Digunakan"])

    %% Cabang B: Voucher Massal
    ChooseType -- "Voucher Massal (Bulk Campaign)" --> InputBulk["Input: Nama Kampanye, Prefix Kode, Jumlah Kupon (1-1000), Diskon, Min. Belanja, Periode"]
    InputBulk --> PostBulk["POST /api/vouchers/bulk-generate"]
    PostBulk --> GuardBulk{"Role = ADMIN_PRODUK?"}
    GuardBulk -- "Bukan" --> RejectAuthB["Tolak 403"]
    RejectAuthB --> EndFail
    GuardBulk -- "Ya" --> ValidateBulk{"Validasi Jumlah (1 <= amount <= 1000) & Diskon?"}
    ValidateBulk -- "Tidak Valid" --> RejectValB["Tolak 400 (Parameter Salah)"]
    RejectValB --> EndFail
    ValidateBulk -- "Valid" --> LoopGen["Generate N Kupon Unik: {prefix}-{RANDOM_6}"]
    LoopGen --> CheckBulkUnique{"Pastikan Semua Kode Unik di Database"}
    CheckBulkUnique --> InsertMany["Batch Insert: master_voucher.insert_many() (generation_type: 'BULK_UNIQUE', quota: 1)"]
    InsertMany --> AuditBulk["Catat audit_logs (BULK_GENERATE_VOUCHER)"]
    AuditBulk --> SuccessB["Kirim Response 201 Created (Daftar Kode Kupon)"]
    SuccessB --> EndSuccess
```
