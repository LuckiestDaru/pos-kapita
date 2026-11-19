# Flowchart Pembatalan Transaksi (Void Transaction)

Flowchart ini memetakan tahapan pembatalan transaksi oleh Manager Toko cabang, mulai dari validasi hak akses, pengecekan isolasi cabang, reversal stok dan voucher, hingga fail-safe pembatalan payment gateway.

![Flowchart Void Transaksi](void_transaction_flowchart.png)

```mermaid
flowchart TD
    Start(["Mulai Void Transaksi"]) --> InputReason["Manager Pilih Transaksi & Isi void_reason"]
    InputReason --> SendReq["Kirim Request (POST /api/pos/transactions/:id/void)"]
    
    SendReq --> CheckRole{"Apakah Role = MANAGER?"}
    CheckRole -- "Bukan" --> RejectAuth["Tolak 403 (Hanya Manager Toko yang Diizinkan)"]
    RejectAuth --> EndFail(["Void Gagal"])

    CheckRole -- "Ya" --> FindTrx{"Apakah transaksi ditemukan di database?"}
    FindTrx -- "Tidak" --> Reject404["Tolak 404 (Transaksi Tidak Ditemukan)"]
    Reject404 --> EndFail

    FindTrx -- "Ya" --> CheckStatus{"Apakah status transaksi = SUCCESS?"}
    CheckStatus -- "Sudah VOIDED" --> RejectAlready["Tolak 400 (Transaksi Sudah Pernah Dibatalkan)"]
    RejectAlready --> EndFail

    CheckStatus -- "Ya" --> CheckStore{"Apakah store_id transaksi == store_id Manager?"}
    CheckStore -- "Beda Toko" --> RejectStore["Tolak 403 (Hanya Boleh Batalkan Transaksi di Cabang Sendiri)"]
    RejectStore --> EndFail

    CheckStore -- "Cabang Cocok" --> CheckPaymentType{"Metode Pembayaran Online / Midtrans?"}
    
    CheckPaymentType -- "Ya" --> CallMidtransRefund["Panggil cancel_or_refund_midtrans_transaction()"]
    CallMidtransRefund --> CheckRefundRes{"Apakah Refund Midtrans Berhasil?"}
    CheckRefundRes -- "Gagal" --> AbortVoid["Tolak 400 (Fail-Safe: Refund Gagal, Database Tidak Diubah)"]
    AbortVoid --> EndFail

    CheckPaymentType -- "Tunai (CASH)" --> ReversalStock["Reversal Stok: Kembalikan Qty ke store_inventory"]
    CheckRefundRes -- "Sukses" --> ReversalStock

    ReversalStock --> CheckVchUsed{"Apakah transaksi ini memakai voucher?"}
    CheckVchUsed -- "Ya" --> ReversalVch["Pulihkan Kuota: Kurangi used_count di master_voucher (-1)"]
    CheckVchUsed -- "Tidak" --> UpdateTrxDoc["Perbarui Dokumen Transaksi: status = VOIDED"]
    ReversalVch --> UpdateTrxDoc

    UpdateTrxDoc --> RecordAudit["Catat Aktivitas ke Koleksi audit_logs"]
    RecordAudit --> SendSuccess["Kirim Response 200 OK ke Panel Manager"]
    SendSuccess --> EndSuccess(["Void Sukses & Transaksi Dibatalkan"])
```
