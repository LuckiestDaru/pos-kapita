# Sequence Diagram Pembatalan Transaksi (Void Transaction)

Diagram ini mengilustrasikan proses pembatalan struk penjualan oleh Manager Toko cabang dengan isolasi cabang, reversal stok fisik cabang, pemulihan kuota voucher, penanganan fail-safe Midtrans, dan pencatatan audit log.

![Sequence Diagram Void Transaksi](void_transaction_sequence_diagram.png)

```mermaid
sequenceDiagram
    autonumber
    actor Mgr as 👔 Store Manager (UI Panel)
    participant Res as 🌐 PosVoidTransactionResource
    participant Svc as ⚙️ pos_transaction_service
    participant Mid as 💳 midtrans_service
    participant DB as 🗄️ MongoDB Collections
    participant Aud as 📜 audit_service

    Mgr->>Res: POST /api/pos/transactions/{id}/void (void_reason)
    Res->>Res: guard_role(["MANAGER"])
    Res->>Svc: execute_void_transaction(trx_id, voided_by, void_reason, manager_store_id)
    
    Svc->>DB: Query transactions by _id
    DB-->>Svc: Dokumen Transaksi

    alt Transaksi Tidak Ditemukan
        Svc-->>Res: Error 404 (Transaksi tidak ditemukan)
        Res-->>Mgr: 404 Not Found
    else Transaksi Sudah VOIDED
        Svc-->>Res: Error 400 (Transaksi sudah pernah dibatalkan)
        Res-->>Mgr: 400 Bad Request
    else Cabang Tidak Cocok (Beda Store)
        Svc-->>Res: Error 403 (Akses ditolak: hanya cabang sendiri)
        Res-->>Mgr: 403 Forbidden
    else Validasi Berhasil
        opt Pembayaran Digital / Midtrans
            Svc->>Mid: cancel_or_refund_midtrans_transaction(trx_id, amount, reason)
            alt Refund Midtrans Gagal
                Mid-->>Svc: Fail
                Svc-->>Res: Error 400 (Refund Midtrans gagal, abort void)
                Res-->>Mgr: 400 Bad Request
            else Refund Midtrans Berhasil
                Mid-->>Svc: Success
            end
        end

        Note over Svc,DB: 1. Reversal Stok Fisik Toko
        Svc->>DB: store_inventory.update_one($inc: {stock_qty: +qty})
        
        opt Transaksi Menggunakan Voucher
            Note over Svc,DB: 2. Reversal Kuota Voucher
            Svc->>DB: master_voucher.update_one($inc: {used_count: -1})
        end

        Note over Svc,DB: 3. Update Status Transaksi
        Svc->>DB: transactions.update_one(status: "VOIDED", voided_by, void_reason, voided_at)
        Svc-->>Res: Dokumen Transaksi Berstatus VOIDED

        Note over Res,Aud: 4. Pencatatan Audit Log
        Res->>Aud: record_audit_log(action="VOID_TRANSACTION", actor="manager", target=trx_id)
        Aud->>DB: audit_logs.insert_one()

        Res-->>Mgr: 200 OK (Transaksi Berhasil Dibatalkan)
    end
```

## Rincian Komponen Terkait
* **Endpoint Controller**: `PosVoidTransactionResource.post` di [pos_transaction_resource.py](file:///c:/kapita/pos-kapita/resources/pos_transaction_resource.py)
* **Fungsi Service**: `execute_void_transaction()` di [pos_transaction_service.py](file:///c:/kapita/pos-kapita/services/pos_transaction_service.py)
* **Integrasi Payment Gateway**: `cancel_or_refund_midtrans_transaction()` di [midtrans_service.py](file:///c:/kapita/pos-kapita/services/midtrans_service.py)
* **Collections MongoDB**: `transactions`, `store_inventory`, `master_voucher`, `audit_logs`
