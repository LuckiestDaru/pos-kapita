# Sequence Diagram Pembuatan Promosi (Create Promotion)

Diagram ini mengilustrasikan alur pembuatan promosi bertingkat (Tier 1 Combo, Tier 2 Wholesale, Tier 3 Direct) oleh Admin Produk, lengkap dengan validasi Universal Margin Safeguard dan Tier Overlap Blocker.

![Sequence Diagram Pembuatan Promosi](create_promotion_sequence_diagram.png)

```mermaid
sequenceDiagram
    autonumber
    actor Adm as 🎨 Admin Produk (UI Panel)
    participant Res as 🌐 PromotionListResource
    participant Svc as ⚙️ promotion_service
    participant DB as 🗄️ MongoDB Collections
    participant Aud as 📜 audit_service

    Adm->>Res: POST /api/promotions (payload promo)
    Res->>Res: guard_role(["ADMIN_PRODUK"])
    Res->>Svc: create_promotion(data)
    
    Svc->>Svc: validate_and_calculate_promotion(data)
    Svc->>Svc: Validasi format tanggal & priority_tier (1, 2, 3)
    
    Svc->>DB: master_products.find (cek status aktif & HPP modal)
    DB-->>Svc: Data produk & average_cost

    alt Produk Tidak Aktif / Tidak Ada
        Svc-->>Res: Error 400 (Produk tidak ditemukan/tidak aktif)
        Res-->>Adm: 400 Bad Request
    else Validasi Produk Lolos
        Note over Svc: 1. Universal Margin Safeguard Check
        Svc->>Svc: verify_margin_safeguard() (Net Revenue >= Total HPP)
        alt Margin Defisit (Jual Rugi di bawah Modal)
            Svc-->>Res: Error 400 (Margin Safeguard Rejection)
            Res-->>Adm: 400 Bad Request
        else Margin Aman
            Note over Svc,DB: 2. Tier Overlap Blocker Check
            Svc->>DB: master_promo.find (promo aktif di tier yang sama)
            DB-->>Svc: List promo aktif tier terkait
            Svc->>Svc: check_overlap_conflict() (irisan produk & tanggal)
            
            alt Ada Konflik Overlap di Tier yang Sama
                Svc-->>Res: Error 400 (Overlap Conflict Rejection)
                Res-->>Adm: 400 Bad Request
            else Tidak Ada Konflik
                Note over Svc,DB: 3. Simpan Dokumen Promosi
                Svc->>Svc: Generate ID PRM-T{tier}-{UUID}
                Svc->>DB: master_promo.insert_one(doc)
                Svc-->>Res: Dokumen Promosi Berhasil Dibuat
                
                Note over Res,Aud: 4. Pencatatan Audit Log
                Res->>Aud: record_audit_log(action="CREATE_PROMO", actor="admin_produk", target=promo_id)
                Aud->>DB: audit_logs.insert_one()

                Res-->>Adm: 201 Created (Promosi Berhasil Diterbitkan)
            end
        end
    end
```

## Rincian Komponen Terkait
* **Endpoint Controller**: `PromotionListResource.post` di [promotion_resource.py](file:///c:/kapita/pos-kapita/resources/promotion_resource.py)
* **Fungsi Service**: `create_promotion()` & `validate_and_calculate_promotion()` di [promotion_service.py](file:///c:/kapita/pos-kapita/services/promotion_service.py)
* **Proteksi Bisnis**: `verify_margin_safeguard()` & `check_overlap_conflict()`
* **Collections MongoDB**: `master_promo`, `master_products`, `audit_logs`
