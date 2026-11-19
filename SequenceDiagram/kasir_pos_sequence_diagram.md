# Sequence Diagram Alur Transaksi Kasir (POS Cashier)

Berikut adalah diagram alur proses kasir mulai dari inisialisasi sesi, katalog produk, kalkulasi keranjang bertingkat (promo & voucher), hingga checkout transaksi atomik.

![Kasir Sequence Diagram](kasir_pos_sequence_diagram.jpg)

## Kode Sumber Mermaid

```mermaid
sequenceDiagram
    autonumber
    actor Kasir as 👤 Kasir (UI Layar)
    participant Res as 🌐 POS Resource Layer
    participant Svc as ⚙️ POS & Cart Service
    participant DB as 🗄️ MongoDB Collections

    Note over Kasir,DB: 1. Inisialisasi Sesi Kasir
    Kasir->>Res: GET /api/pos/session
    Res->>Svc: get_cashier_session_status()
    Svc->>DB: Query register_sessions (status: OPEN)
    DB-->>Kasir: Info Sesi Aktif (ID Sesi, Jam Buka, Total Kas)

    Note over Kasir,DB: 2. Pengambilan Data Katalog Barang Cabang
    Kasir->>Res: GET /api/pos/products
    Res->>Svc: get_pos_catalog(store_id)
    Svc->>DB: store_inventory (stok cabang) + master_products (info produk aktif)
    Svc-->>Kasir: List Barang (id, nama, harga jual, stok fisik cabang)

    Note over Kasir,DB: 3. Simulasi & Hitung Keranjang (Setiap tambah barang / voucher)
    Kasir->>Res: POST /api/pos/calculate (items, voucher_code)
    Res->>Svc: calculate_cart(store_id, items, voucher_code)
    Svc->>Svc: Validasi Stok & Karantina (fetch_cart_products_and_stock)
    Svc->>Svc: Evaluasi Promo Tier 1, 2, 3 (apply_promotions_waterfall)
    Svc->>Svc: Evaluasi Voucher Tier 4 (apply_cart_voucher)
    Svc-->>Kasir: Rincian Subtotal, Diskon Promo, Diskon Voucher, Grand Total

    Note over Kasir,DB: 4. Eksekusi Pembayaran / Checkout (Zero-Trust)
    Kasir->>Res: POST /api/pos/checkout (metode bayar, cash_tendered)
    Res->>Svc: execute_checkout() -> _atomic_deduct_and_commit()
    Svc->>Svc: Hitung ulang kalkulasi di backend (Anti-Tamper)
    Svc->>DB: Potong stok cabang (store_inventory: $inc: -qty)
    Svc->>DB: Update kuota voucher jika ada (master_voucher: used_count + 1)
    Svc->>DB: Simpan transaksi (transactions.insert_one)
    Svc-->>Kasir: Transaksi Sukses + Teks Struk Belanja
```
