# Use Case Diagram Sistem POS Kapita

Diagram ini memetakan batasan sistem, aktor (pengguna dan sistem eksternal), serta seluruh use case (kasus penggunaan) yang tersedia di dalam sistem POS Kapita sesuai hak akses dan peran masing-masing.

![Use Case Diagram POS Kapita](pos_kapita_usecase_diagram.png)

---

## 👥 Aktor & Hak Akses Sistem

### 1. 👑 System Administrator (`SYS_ADMIN`)
Aktor tingkat sistem tertinggi yang mengelola konfigurasi entitas global:
* **Kelola Data Cabang Toko**: Mendaftarkan cabang baru, mengubah data toko, dan menonaktifkan cabang.
* **Kelola Akun Pengguna**: Membuat akun untuk semua role, menetapkan penempatan toko, dan mengaktifkan/menonaktifkan akun.
* **Monitoring Log Audit Sistem**: Memantau seluruh rekam jejak aktivitas operasional (siapa melakukan apa dan kapan).

### 2. 🎨 Admin Produk & Promosi (`ADMIN_PRODUK` - HQ)
Aktor level kantor pusat (Backoffice) yang mengelola katalog ritel dan program marketing:
* **Kelola Kategori Produk**: Membuat kategori, mengubah, dan menonaktifkan kategori.
* **Kelola Katalog & Harga**: Mendaftarkan master produk, mengatur HPP dan harga jual, serta mengaktifkan/menonaktifkan produk.
* **Distribusi Stok Cabang**: Mengatur kuantitas stok fisik awal dan karantina barang per cabang toko.
* **Kelola Promo Bertingkat (Tier 1–3)**: Menerbitkan promo paket combo (Tier 1), grosir (Tier 2), diskon langsung (Tier 3) dengan Margin Safeguard.
* **Kelola Voucher Belanja**: Membuat voucher global (1 kode) dan kampanye voucher massal ratusan kupon unik.

### 3. 👔 Store Manager (`MANAGER` - Cabang)
Aktor supervisor operasional di toko cabang fisik:
* **Monitoring Sesi Kasir**: Memantau status register kasir yang sedang buka (`OPEN`) beserta perhitungan uang kas live.
* **Monitoring Riwayat Penjualan**: Melihat daftar seluruh transaksi harian toko di cabangnya.
* **Pembatalan Transaksi (Void)**: Membatalkan struk penjualan salah dengan reversal stok otomatis, pemulihan kuota voucher, dan refund Midtrans.
* **Cetak Ulang Struk**: Mencetak kembali struk belanja transaksi yang telah lalu.

### 4. 👤 Kasir Toko (`KASIR`)
Aktor operasional garda depan di meja kasir:
* **Buka & Tutup Sesi Register**: Memulai shift kerja dan menutup shift dengan pelaporan rekapitulasi uang kas.
* **Lihat Katalog & Stok Cabang**: Melihat kartu produk beserta sisa stok fisik cabang secara real-time.
* **Kelola Keranjang Belanja**: Menambah barang, mengubah kuantitas, memindai barcode, dan menginput voucher.
* **Kalkulasi Promo & Voucher (*include*)**: Sistem otomatis menghitung diskon bertingkat (Tier 1–4) tanpa salah hitung.
* **Checkout Pembayaran Tunai**: Menerima uang tunai dan menghitung kembalian pelanggan.
* **Checkout Pembayaran Digital QRIS**: Berkomunikasi dengan Midtrans untuk pembayaran non-tunai.
* **Cetak Struk Belanja (*include*)**: Mencetak struk belanja thermal 58mm/80mm saat checkout sukses.

### 5. 💳 Midtrans Payment Gateway (Aktor Eksternal)
Sistem gerbang pembayaran pihak ketiga:
* **Generate Snap Token**: Menyediakan kode QRIS dan metode pembayaran digital.
* **Verifikasi & Refund**: Mengonfirmasi status lunas serta memproses refund saat transaksi di-void oleh Manager.

---

## 💻 Kode Sumber Mermaid

```mermaid
flowchart LR
    subgraph A_Left [Aktor Toko Cabang]
        direction TB
        Kasir["👤 KASIR"]
        Manager["👔 STORE MANAGER"]
    end

    subgraph A_Right [Aktor Pusat & Payment]
        direction TB
        AdminProd["🎨 ADMIN PRODUK - HQ"]
        SysAdmin["👑 SYS ADMIN"]
        Midtrans["💳 MIDTRANS GATEWAY"]
    end

    subgraph System [🏢 SISTEM POS KAPITA]
        direction TB

        %% SysAdmin
        UC_Store(["Kelola Data Cabang Toko"]):::sys
        UC_User(["Kelola Akun Pengguna"]):::sys
        UC_Audit(["Monitoring Log Audit Sistem"]):::sys

        %% AdminProduk
        UC_Category(["Kelola Kategori Produk"]):::prod
        UC_Product(["Kelola Katalog & Harga"]):::prod
        UC_Inventory(["Distribusi Stok Cabang"]):::prod
        UC_Promo(["Kelola Promo Tier 1-3"]):::prod
        UC_Voucher(["Kelola Voucher Belanja"]):::prod

        %% Manager
        UC_MonSession(["Monitoring Sesi Kasir"]):::mgr
        UC_MonTrx(["Monitoring Riwayat Penjualan"]):::mgr
        UC_Void(["Void / Pembatalan Struk"]):::mgr
        UC_Reprint(["Cetak Ulang Struk Transaksi"]):::mgr

        %% Kasir
        UC_Shift(["Buka & Tutup Sesi Kasir"]):::ksr
        UC_Catalog(["Lihat Katalog & Stok Cabang"]):::ksr
        UC_Cart(["Kelola Keranjang Belanja"]):::ksr
        UC_Calc(["Kalkulasi Diskon Promo & Kupon"]):::ksr
        UC_PayCash(["Checkout Pembayaran Tunai"]):::ksr
        UC_PayQRIS(["Checkout Pembayaran QRIS"]):::ksr
        UC_Receipt(["Cetak Struk Belanja"]):::ksr
    end

    classDef sys fill:#FEE2E2,stroke:#DC2626,stroke-width:1.5px,color:#991B1B;
    classDef prod fill:#FEF3C7,stroke:#D97706,stroke-width:1.5px,color:#92400E;
    classDef mgr fill:#E0E7FF,stroke:#4F46E5,stroke-width:1.5px,color:#3730A3;
    classDef ksr fill:#DCFCE7,stroke:#16A34A,stroke-width:1.5px,color:#166534;

    SysAdmin --- UC_Store
    SysAdmin --- UC_User
    SysAdmin --- UC_Audit

    AdminProd --- UC_Category
    AdminProd --- UC_Product
    AdminProd --- UC_Inventory
    AdminProd --- UC_Promo
    AdminProd --- UC_Voucher

    Manager --- UC_MonSession
    Manager --- UC_MonTrx
    Manager --- UC_Void
    Manager --- UC_Reprint

    Kasir --- UC_Shift
    Kasir --- UC_Catalog
    Kasir --- UC_Cart
    Kasir --- UC_PayCash
    Kasir --- UC_PayQRIS

    UC_Cart -.->|include| UC_Calc
    UC_PayCash -.->|include| UC_Receipt
    UC_PayQRIS -.->|include| UC_Receipt
    UC_PayQRIS --- Midtrans
    UC_Void -.->|extend| Midtrans
```
