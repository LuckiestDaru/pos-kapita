from datetime import datetime, timezone
import uuid
from database import db
from flask_jwt_extended import get_jwt, get_jwt_identity

audit_logs = db["audit_logs"]


def record_audit_log(action, description, actor_username=None, actor_role=None, target_entity=None, target_id=None):
    """
    Mencatat log audit aktivitas pengguna: SIAPA, NGAPAIN, dan KAPAN.
    Dibuat aman (fail-safe) agar jika terjadi kendala logging tidak menggagalkan proses utama.
    """
    try:
        # jika actor name tidak masuk kedalam parameter
        if not actor_username or not actor_role:
            try:
                claims = get_jwt()
                if not actor_username:
                    actor_username = claims.get("username") or get_jwt_identity() or "system"
                if not actor_role:
                    actor_role = claims.get("role") or "UNKNOWN"
            except Exception:
                actor_username = actor_username or "system"
                actor_role = actor_role or "SYSTEM"

        now_dt = datetime.now(timezone.utc)
        log_id = f"LOG-{now_dt.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"

        desc_str = str(description).strip()
        if actor_username and not desc_str.lower().startswith(str(actor_username).lower()):
            full_description = f"{actor_username} {desc_str}"
        else:
            full_description = desc_str

        log_doc = {
            "_id": log_id,
            "timestamp": now_dt.isoformat(),
            "actor_username": str(actor_username),
            "actor_role": str(actor_role),
            "action": str(action),
            "description": full_description,
            "target_entity": str(target_entity) if target_entity else "-",
            "target_id": str(target_id) if target_id else "-"
        }

        audit_logs.insert_one(log_doc)
        return log_doc
    except Exception as e:
        # Fail-safe: logging error tidak boleh membuat crash aplikasi
        print(f"[AUDIT LOG WARNING] Gagal menyimpan log: {e}")
        return None


def get_all_audit_logs(limit=200):
    """
    Mengambil seluruh riwayat log audit untuk ditampilkan di panel Sys Admin.
    Diurutkan dari yang paling baru (terkini).
    """
    try:
        cursor = audit_logs.find()
        if isinstance(cursor, list):
            logs = list(cursor)
            logs.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
            logs = logs[:limit]
        else:
            cursor = cursor.sort("timestamp", -1).limit(limit)
            logs = list(cursor)
        return logs, 200
    except Exception as e:
        return {"error": f"Gagal mengambil log audit: {str(e)}"}, 500
