# ATURAN BAKU SISTEM POS ENTERPRISE (RULE.MD)
**Dokumen Kebijakan Mutlak & Batasan Ketat Pengkodean (Strict Guardrails)**

Dokumen ini mengikat seluruh pengembang, kontributor, dan agen AI yang bekerja pada basis kode proyek ini. Pelanggaran terhadap aturan ini dianggap sebagai cacat arsitektur (architectural flaw).

---

## 1. LARANGAN KERAS DATA DUMMY (KECUALI UNIT TEST)

1. **PRODUKSI & FRONTEND HARUS 100% NYATA:**
   - Di seluruh kode frontend (`static/*.html`, skrip JavaScript) dan backend (`services/`, `resources/`, `middlewares/`), **DILARANG KERAS** menggunakan array dummy statis, data tiruan hardcoded, atau token tiruan (seperti `dummy_token_pos_ritel_2026`).
   - Semua data katalog, harga, stok, keranjang, riwayat transaksi, dan mutasi kas laci kasir wajib berasal dan tersimpan secara nyata di database MongoDB melalui endpoint API resmi.
2. **SATU-SATUNYA PENGECUALIAN:**
   - Data tiruan (mocking) **HANYA** diperbolehkan di dalam direktori `tests/` (`tests/conftest.py`, `tests/test_*.py`) semata-mata untuk isolasi unit test in-memory otomatis (CI/CD) agar tidak mengotori database live.

---

## 2. STANDARISASI TUNGGAL 4 PERAN RESMI (STRICT ROLE ENUM)

Sistem POS Enterprise hanya mengenal **4 ROLE RESMI TUNGGAL**:
1. **`SYS_ADMIN`** (Administrator Sistem & Konfigurasi Cabang Toko)
2. **`ADMIN_PRODUK`** (Administrator Produk & Master Katalog, HPP, Promosi & Voucher)
3. **`MANAGER`** (Manajer Toko Cabang - Monitoring Cabang & Otorisasi Void Transaksi)
4. **`KASIR`** (Kasir Toko Cabang - POS Terminal, Hitung Keranjang, Checkout Tunai, & Kas Laci)

### CATATAN TERKAIT PERAN:
* Nama resmi peran kasir di sistem MVP POS Ritel adalah **`KASIR`** (dengan alias `CASHIER` didukung untuk kompatibilitas pengujian).
* Nama resmi peran administrator produk adalah **`ADMIN_PRODUK`** (menggantikan nama lama `ADMIN_HQ`).
* Panggilan fungsi satpam hak akses `guard_role(...)` menggunakan subset dari 4 nama di atas (Contoh yang benar: `guard_role(["KASIR", "MANAGER", "ADMIN_PRODUK"])`).

---

## 3. ZERO-TRUST CHECKOUT & INTEGRITAS TRANSAKSI

1. **Frontend Tidak Boleh Menentukan Total Tagihan:**
   - Frontend kasir dilarang mengirimkan total tagihan akhir atau nominal diskon.
   - Frontend hanya mengirim daftar belanja (`product_id` dan `qty`) serta kode voucher.
   - Backend menghitung ulang seluruh subtotal, diskon 4-tier waterfall, dan grand total.
2. **Atomic Inventory Deduction:**
   - Pemotongan stok kasir di cabang wajib bersifat atomic (`$inc: {"stock_qty": -qty}`) dengan rollback seketika jika ada stok yang tidak mencukupi.
3. **Void Transaksi (Strict Store Manager Isolation):**
   - Void transaksi **HANYA BOLEH** dilakukan oleh role `MANAGER` di cabang tempat transaksi tersebut diterbitkan. Role `ADMIN_HQ` dan `CASHIER` dilarang melakukan void.
   - Wajib memvalidasi isolasi cabang: `transaction.store_id == current_user.store_id`. Manajer dari cabang lain ditolak dengan HTTP 403 (*"Akses ditolak: Anda hanya dapat membatalkan transaksi di cabang Anda sendiri."*).
   - Barang dari transaksi yang dibatalkan langsung dikembalikan ke `stock_qty` siap jual cabang (fitur karantina telah dihapus sepenuhnya).

---

## 4. ATURAN PENGURUSAN DAN AUDIT FILE (NO DELETION WITHOUT REASON)

1. **Dilarang Menghapus File Tanpa Alasan Jelas:**
   - Tidak boleh ada file yang dihapus tanpa dokumentasi alasan teknis yang logis dan disetujui.
2. **Struktur File Tetap Bersih & Modular:**
   - Setiap file memiliki tanggung jawab tunggal (Single Responsibility Principle).
   - Jangan menyatukan logika penghitungan keranjang (CQRS Read) dengan eksekusi transaksi checkout database (CQRS Write).
3. **Larangan `*args` dan `**kwargs`:**
   - Seluruh fungsi controller dan service wajib mendeklarasikan parameter secara eksplisit untuk menjaga keterbacaan kode (*readability*).
4. **Penyimpanan Data Mentah (Raw Data):**
   - Database menyimpan karakter asli tanpa `html.escape()`. Proteksi NoSQL injection dilakukan dengan type-checking dan `.strip()`.
