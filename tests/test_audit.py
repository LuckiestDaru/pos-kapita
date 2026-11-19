import pytest


def test_akses_audit_logs_tanpa_token_401(client):
    """Memastikan akses /api/audit-logs tanpa token ditolak 401"""
    response = client.get("/api/audit-logs")
    assert response.status_code == 401


def test_akses_audit_logs_role_non_sysadmin_ditolak_403(client, cashier_headers, manager_headers, admin_hq_headers):
    """Memastikan selain SYS_ADMIN ditolak 403 saat mengakses audit logs"""
    assert client.get("/api/audit-logs", headers=cashier_headers).status_code == 403
    assert client.get("/api/audit-logs", headers=manager_headers).status_code == 403
    assert client.get("/api/audit-logs", headers=admin_hq_headers).status_code == 403


def test_sysadmin_dapat_melihat_audit_logs(client, sysadmin_headers):
    """SYS_ADMIN berhak melihat seluruh rekam jejak audit log"""
    # 1. Lakukan aksi oleh sysadmin (buat toko baru)
    payload_store = {
        "_id": "STR-LOG-001",
        "store_name": "Toko Uji Log",
        "city": "Jakarta"
    }
    res_store = client.post("/api/stores", json=payload_store, headers=sysadmin_headers)
    assert res_store.status_code == 201

    # 2. Ambil audit logs
    response = client.get("/api/audit-logs", headers=sysadmin_headers)
    assert response.status_code == 200

    data = response.get_json()
    assert data["status"] == "success"
    logs = data["data"]
    assert len(logs) >= 1

    # Cek log toko yang baru saja dibuat
    log_entry = next((l for l in logs if l.get("action") == "CREATE_STORE"), None)
    assert log_entry is not None
    assert "membuat cabang toko baru" in log_entry["description"]
    assert "timestamp" in log_entry
    assert log_entry["actor_role"] == "SYS_ADMIN"
