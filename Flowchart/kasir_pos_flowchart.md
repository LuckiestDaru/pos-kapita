# Flowchart Alur Transaksi Kasir (POS Cashier)

Flowchart ini memetakan logika pengambilan katalog cabang, kalkulasi bertingkat keranjang belanja (Promo Tier 1-3 & Voucher Tier 4), hingga eksekusi checkout pembayaran tunai maupun digital.

![Flowchart Transaksi Kasir](kasir_pos_flowchart.png)

```mermaid
flowchart TD
    Start(["Mulai Sesi Kasir"]) --> CheckSession{"Apakah kasir memiliki sesi aktif (OPEN)?"}
    CheckSession -- "Tidak" --> OpenSession["Buka Sesi Kasir Baru (POST /api/pos/session/open)"]
    OpenSession --> FetchCatalog["Ambil Katalog Barang Cabang (GET /api/pos/products)"]
    CheckSession -- "Ya" --> FetchCatalog

    FetchCatalog --> ScanItem["Kasir Scan Barcode / Pilih Produk"]
    ScanItem --> AddCart["Tambah Item / Ubah Qty di Keranjang"]
    AddCart --> TriggerCalc["Panggil Mesin Hitung (POST /api/pos/calculate)"]

    TriggerCalc --> ValidateStock{"Apakah stok fisik cabang mencukupi dan tidak dikarantina?"}
    ValidateStock -- "Tidak" --> AlertStock["Tampilkan Peringatan Stok Tidak Cukup"]
    AlertStock --> ScanItem

    ValidateStock -- "Ya" --> EvalTier1["Evaluasi Promo Tier 1 (Combo / Paket)"]
    EvalTier1 --> EvalTier2["Evaluasi Promo Tier 2 (Wholesale / Grosir)"]
    EvalTier2 --> EvalTier3["Evaluasi Promo Tier 3 (Direct / Buy X Get Y)"]
    EvalTier3 --> LockUnits["Kunci Unit (Quantity Lock Non-Stacking)"]
    LockUnits --> CalcNetSubtotal["Hitung Subtotal Bersih Barang"]

    CalcNetSubtotal --> HasVoucher{"Apakah ada kode voucher yang diinput?"}
    HasVoucher -- "Ya" --> ValidateVch{"Cek masa berlaku, kuota, dan syarat min. belanja"}
    ValidateVch -- "Valid" --> ApplyVch["Potong Diskon Voucher (Aturan: No Change Given)"]
    ValidateVch -- "Tidak Valid" --> AlertVch["Batalkan Voucher & Beri Notifikasi Error"]
    AlertVch --> ShowTotal["Tampilkan Grand Total di Layar"]
    ApplyVch --> ShowTotal
    HasVoucher -- "Tidak" --> ShowTotal

    ShowTotal --> ActionChoice{"Aksi Kasir Selanjutnya"}
    ActionChoice -- "Ubah Keranjang" --> AddCart
    ActionChoice -- "Bayar" --> SelectPayment{"Pilih Metode Pembayaran"}

    SelectPayment -- "TUNAI (CASH)" --> InputCash["Input Uang Diterima Pelanggan"]
    InputCash --> CheckCash{"Apakah uang diterima >= Grand Total?"}
    CheckCash -- "Kurang" --> AlertCash["Peringatan: Uang Tunai Kurang"]
    AlertCash --> InputCash
    CheckCash -- "Cukup" --> ExecCash["POST /api/pos/checkout"]

    SelectPayment -- "DIGITAL / QRIS" --> ReqSnap["POST /api/pos/checkout/midtrans-token"]
    ReqSnap --> ShowQR["Tampilkan QRIS / Popup Snap Midtrans"]
    ShowQR --> PollStatus{"Status Pembayaran Midtrans"}
    PollStatus -- "Pending / Batal" --> WaitPay["Tunggu atau Batalkan Transaksi"]
    WaitPay --> ActionChoice
    PollStatus -- "Sukses (settlement)" --> FinishMidtrans["POST /api/pos/checkout/midtrans-finish"]

    ExecCash --> AtomicDeduct["Atomic Deduct: Potong Stok Cabang (store_inventory)"]
    FinishMidtrans --> AtomicDeduct

    AtomicDeduct --> DeductVoucher["Tambah used_count Voucher jika ada"]
    DeductVoucher --> SaveTrx["Simpan Dokumen ke Koleksi transactions"]
    SaveTrx --> PrintReceipt["Cetak Struk Belanja Kasir"]
    PrintReceipt --> Done(["Transaksi Sukses & Selesai"])
```
