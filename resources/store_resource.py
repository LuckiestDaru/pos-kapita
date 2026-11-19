from flask import request
from flask_restful import Resource
from middlewares.auth_guard import guard_role
from services.store_service import (
    get_all_stores,
    get_store_by_id,
    create_store,
    update_store,
    deactivate_store
)
from services.audit_service import record_audit_log


class StoreListResource(Resource):
    """
    Controller untuk endpoint koleksi toko:
    - GET /api/stores : Mengambil daftar semua toko (lengkap dengan is_active)
    - POST /api/stores : Menambah cabang toko baru
    """

    def get(self):
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        daftar_toko = get_all_stores()
        return {
            "status": "success",
            "total": len(daftar_toko),
            "data": daftar_toko
        }, 200

    def post(self):
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        # 2. Baca data JSON yang dikirim client
        data = request.get_json(silent=True)
        if not data:
            return {"error": "Format request body harus berupa JSON"}, 400

        # 3. Panggil service untuk membuat toko
        hasil, status_code = create_store(data)
        if status_code != 201:
            return hasil, status_code

        record_audit_log(
            action="CREATE_STORE",
            description=f"membuat cabang toko baru '{hasil.get('store_name')}' ({hasil.get('_id')})",
            target_entity="STORE",
            target_id=hasil.get("_id")
        )

        return {
            "status": "success",
            "message": "Cabang toko berhasil ditambahkan",
            "data": hasil
        }, 201


class StoreDetailResource(Resource):
    """
    Controller untuk endpoint detail toko:
    - GET /api/stores/<store_id> : Detail toko
    - PUT /api/stores/<store_id> : Update informasi toko
    - DELETE /api/stores/<store_id> : Menonaktifkan toko (wajib konfirmasi nama toko)
    """

    def get(self, store_id):
        cek_user = guard_role(["SYS_ADMIN", "KASIR", "MANAGER", "ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        toko = get_store_by_id(store_id)
        if not toko:
            return {"error": f"Toko dengan ID '{store_id}' tidak ditemukan"}, 404

        return {
            "status": "success",
            "data": toko
        }, 200

    def put(self, store_id):
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        data = request.get_json(silent=True)
        if not data:
            return {"error": "Format request body harus berupa JSON"}, 400

        hasil, status_code = update_store(store_id, data)
        if status_code != 200:
            return hasil, status_code

        record_audit_log(
            action="UPDATE_STORE",
            description=f"memperbarui data cabang toko '{hasil.get('store_name')}' ({store_id})",
            target_entity="STORE",
            target_id=store_id
        )

        return {
            "status": "success",
            "message": "Data toko berhasil diperbarui",
            "data": hasil
        }, 200
    #soft delete store
    def delete(self, store_id):
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        data = request.get_json(silent=True) or {}
        confirmation_name = data.get("store_name") or request.args.get("store_name", "")

        hasil, status_code = deactivate_store(store_id, confirmation_name)
        if status_code == 200:
            record_audit_log(
                action="DEACTIVATE_STORE",
                description=f"menonaktifkan cabang toko '{confirmation_name}' ({store_id})",
                target_entity="STORE",
                target_id=store_id
            )
        return hasil, status_code
