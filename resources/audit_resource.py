from flask_restful import Resource
from middlewares.auth_guard import guard_role
from services.audit_service import get_all_audit_logs


class AuditLogListResource(Resource):
    """
    Endpoint untuk SysAdmin melihat seluruh rekam jejak aktivitas sistem:
    - GET /api/audit-logs atau /api/pos/admin/audit-logs
    """

    def get(self):
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        logs, status_code = get_all_audit_logs()
        if status_code != 200:
            return logs, status_code

        return {
            "status": "success",
            "total": len(logs),
            "data": logs
        }, 200
