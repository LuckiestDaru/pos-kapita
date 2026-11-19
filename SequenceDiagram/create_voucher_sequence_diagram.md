# Sequence Diagram Pembuatan Voucher Belanja (Create Voucher)

Diagram ini mengilustrasikan alur pembuatan voucher belanja oleh Admin Produk, baik untuk **Voucher Tunggal/Global** (1 kode dipakai berulang kali) maupun **Voucher Massal / Bulk Campaign** (ratusan kode kupon unik).

![Sequence Diagram Pembuatan Voucher](create_voucher_sequence_diagram.png)

```mermaid
sequenceDiagram
    autonumber
    actor Adm as 🎨 Admin Produk (UI Panel)
    participant ResV as 🌐 VoucherListResource
    participant ResB as 🌐 VoucherBulkGenerateResource
    participant Svc as ⚙️ voucher_service
    participant DB as 🗄️ MongoDB Collections
    participant Aud as 📜 audit_service

    alt Skenario A: Pembuatan Voucher Tunggal / Global
        Adm->>ResV: POST /api/vouchers (voucher_code, diskon, kuota, periode)
        ResV->>ResV: guard_role(["ADMIN_PRODUK"])
        ResV->>Svc: create_global_voucher(data)
        Svc->>Svc: Validasi diskon, nominal vs min_purchase, periode
        Svc->>DB: master_voucher.find_one(_id: voucher_code)
        
        alt Kode Voucher Sudah Dipakai
            DB-->>Svc: Dokumen Duplikat Ditemukan
            Svc-->>ResV: Error 400 (Kode voucher sudah terdaftar)
            ResV-->>Adm: 400 Bad Request
        else Kode Unik & Valid
            Svc->>DB: master_voucher.insert_one(generation_type: "GLOBAL")
            Svc-->>ResV: Dokumen Voucher Baru
            ResV->>Aud: record_audit_log(action="CREATE_VOUCHER", actor="admin_produk", target=voucher_code)
            Aud->>DB: audit_logs.insert_one()
            ResV-->>Adm: 201 Created (Voucher Tunggal Berhasil Dibuat)
        end

    else Skenario B: Pembuatan Voucher Massal (Bulk Campaign)
        Adm->>ResB: POST /api/vouchers/bulk-generate (campaign_name, prefix, amount, diskon, periode)
        ResB->>ResB: guard_role(["ADMIN_PRODUK"])
        ResB->>Svc: bulk_generate_vouchers(data)
        Svc->>Svc: Validasi input (amount 1 s/d 1000, diskon, min_purchase)
        
        loop Sebanyak Amount (Kupon Unik)
            Svc->>Svc: Generate candidate_code: {prefix}-{RANDOM_6}
            Svc->>DB: Cek keunikan _id di master_voucher
            Svc->>Svc: Append ke list dokumen kupon (quota: 1, generation_type: "BULK_UNIQUE")
        end

        Svc->>DB: master_voucher.insert_many(generated_docs)
        Svc-->>ResB: Summary {campaign_name, total_generated, voucher_codes}
        ResB->>Aud: record_audit_log(action="BULK_GENERATE_VOUCHER", actor="admin_produk", target=campaign_name)
        Aud->>DB: audit_logs.insert_one()
        ResB-->>Adm: 201 Created (Kampanye Voucher Massal Berhasil Diterbitkan)
    end
```

## Rincian Komponen Terkait
* **Endpoint Controller**:
  * `VoucherListResource.post` (`POST /api/vouchers`) di [voucher_resource.py](file:///c:/kapita/pos-kapita/resources/voucher_resource.py)
  * `VoucherBulkGenerateResource.post` (`POST /api/vouchers/bulk-generate`) di [voucher_resource.py](file:///c:/kapita/pos-kapita/resources/voucher_resource.py)
* **Fungsi Service**:
  * `create_global_voucher()` di [voucher_service.py](file:///c:/kapita/pos-kapita/services/voucher_service.py)
  * `bulk_generate_vouchers()` di [voucher_service.py](file:///c:/kapita/pos-kapita/services/voucher_service.py)
* **Collections MongoDB**: `master_voucher`, `audit_logs`
