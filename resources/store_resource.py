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


class StoreListResource(Resource):
    """
    Controller untuk endpoint koleksi toko:
    - GET /api/stores : Mengambil daftar semua toko (lengkap dengan is_active)
    - POST /api/stores : Menambah cabang toko baru
    """

    def get(self):
        # 1. Cek wewenang pengguna (Hanya SYS_ADMIN)
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        # 2. Ambil semua data toko agar Webix leluasa melakukan filtering & sorting di frontend
        daftar_toko = get_all_stores()
        return {
            "status": "success",
            "total": len(daftar_toko),
            "data": daftar_toko
        }, 200

    def post(self):
        # 1. Cek wewenang pengguna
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
        # 1. Cek wewenang pengguna (semua role terautentikasi dapat membaca informasi/status toko)
        cek_user = guard_role(["SYS_ADMIN", "KASIR", "MANAGER", "ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        # 2. Panggil service untuk mencari toko berdasarkan ID
        toko = get_store_by_id(store_id)
        if not toko:
            return {"error": f"Toko dengan ID '{store_id}' tidak ditemukan"}, 404

        return {
            "status": "success",
            "data": toko
        }, 200

    def put(self, store_id):
        # 1. Cek wewenang pengguna
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        # 2. Baca data JSON yang mau diupdate
        data = request.get_json(silent=True)
        if not data:
            return {"error": "Format request body harus berupa JSON"}, 400

        # 3. Panggil service untuk update data toko
        hasil, status_code = update_store(store_id, data)
        if status_code != 200:
            return hasil, status_code

        return {
            "status": "success",
            "message": "Data toko berhasil diperbarui",
            "data": hasil
        }, 200

    def delete(self, store_id):
        # 1. Cek wewenang pengguna
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        # 2. Ambil konfirmasi nama toko dari JSON body atau query parameter ?store_name=...
        data = request.get_json(silent=True) or {}
        confirmation_name = data.get("store_name") or request.args.get("store_name", "")

        # 3. Panggil service untuk menonaktifkan toko
        hasil, status_code = deactivate_store(store_id, confirmation_name)
        return hasil, status_code
