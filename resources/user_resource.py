from flask import request
from flask_restful import Resource
from middlewares.auth_guard import guard_role
from services.user_service import (
    get_all_users,
    get_user_by_id,
    create_user,
    update_user,
    delete_user
)


class UserListResource(Resource):
    """
    Controller untuk endpoint koleksi user:
    - GET /api/users : Mengambil seluruh daftar pengguna
    - POST /api/users : Membuat akun pengguna baru
    """

    def get(self):
        # 1. Cek wewenang pengguna (Hanya SYS_ADMIN)
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        # 2. Ambil parameter filter
        include_inactive = request.args.get("include_inactive", "false").lower() == "true"
        only_active = not include_inactive

        # 3. Panggil service untuk mengambil user aktif dari database
        daftar_user = get_all_users(only_active=only_active)
        return {
            "status": "success",
            "total": len(daftar_user),
            "data": daftar_user
        }, 200

    def post(self):
        # 1. Cek wewenang pengguna
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        # 2. Baca data JSON user baru
        data = request.get_json(silent=True)
        if not data:
            return {"error": "Format request body harus berupa JSON"}, 400

        # 3. Panggil service untuk validasi dan simpan user baru
        hasil, status_code = create_user(data)
        if status_code != 201:
            return hasil, status_code

        return {
            "status": "success",
            "message": "User baru berhasil dibuat",
            "data": hasil
        }, 201


class UserDetailResource(Resource):
    """
    Controller untuk endpoint detail user:
    - GET /api/users/<user_id> : Detail user
    - PUT /api/users/<user_id> : Update data user
    - DELETE /api/users/<user_id> : Soft delete user
    """

    def get(self, user_id):
        # 1. Cek wewenang pengguna
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        # 2. Panggil service untuk mencari user
        user = get_user_by_id(user_id)
        if not user:
            return {"error": f"User dengan ID '{user_id}' tidak ditemukan"}, 404

        return {
            "status": "success",
            "data": user
        }, 200

    def put(self, user_id):
        # 1. Cek wewenang pengguna
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        # 2. Baca data JSON yang mau diupdate
        data = request.get_json(silent=True)
        if not data:
            return {"error": "Format request body harus berupa JSON"}, 400

        # 3. Panggil service untuk update user
        hasil, status_code = update_user(user_id, data)
        if status_code != 200:
            return hasil, status_code

        return {
            "status": "success",
            "message": "Data user berhasil diperbarui",
            "data": hasil
        }, 200

    def delete(self, user_id):
        # 1. Cek wewenang pengguna
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        # 2. Panggil service untuk soft delete user
        hasil, status_code = delete_user(user_id)
        return hasil, status_code
