from flask import request
from flask_restful import Resource
from flask_jwt_extended import get_jwt, get_jwt_identity
from middlewares.auth_guard import guard_role
from services.user_service import (
    get_all_users,
    get_user_by_id,
    create_user,
    update_user,
    deactivate_user
)
from services.audit_service import record_audit_log


class UserListResource(Resource):
    """
    Controller untuk endpoint koleksi user:
    - GET /api/users : Mengambil seluruh daftar pengguna (lengkap dengan is_active)
    - POST /api/users : Membuat akun pengguna baru
    """

    def get(self):
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        daftar_user = get_all_users()
        return {
            "status": "success",
            "total": len(daftar_user),
            "data": daftar_user
        }, 200

    def post(self):
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        data = request.get_json(silent=True)
        if not data:
            return {"error": "Format request body harus berupa JSON"}, 400

        hasil, status_code = create_user(data)
        if status_code != 201:
            return hasil, status_code

        record_audit_log(
            action="CREATE_USER",
            description=f"membuat user baru '{hasil.get('username')}' (Role: {hasil.get('role')})",
            target_entity="USER",
            target_id=hasil.get("_id")
        )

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
    - DELETE /api/users/<user_id> : Menonaktifkan user (wajib konfirmasi username)
    """

    def get(self, user_id):
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        user = get_user_by_id(user_id)
        if not user:
            return {"error": f"User dengan ID '{user_id}' tidak ditemukan"}, 404

        return {
            "status": "success",
            "data": user
        }, 200

    def put(self, user_id):
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        current_user_id = get_jwt_identity()
        claims = get_jwt()
        current_username = claims.get("username")

        target_user = get_user_by_id(user_id)
        if target_user and (target_user.get("_id") == current_user_id or target_user.get("username") == current_username or target_user.get("role") == "SYS_ADMIN"):
            return {"error": "Sys Admin tidak dapat mengedit akun sendiri atau sesama Sys Admin"}, 403

        data = request.get_json(silent=True)
        if not data:
            return {"error": "Format request body harus berupa JSON"}, 400

        hasil, status_code = update_user(user_id, data)
        if status_code != 200:
            return hasil, status_code

        record_audit_log(
            action="UPDATE_USER",
            description=f"memperbarui data user '{hasil.get('username')}' ({user_id})",
            target_entity="USER",
            target_id=user_id
        )

        return {
            "status": "success",
            "message": "Data user berhasil diperbarui",
            "data": hasil
        }, 200

    #sofe delete user
    def delete(self, user_id):
        cek_user = guard_role(["SYS_ADMIN"])
        if cek_user is not None:
            return cek_user

        current_user_id = get_jwt_identity()
        claims = get_jwt()
        current_username = claims.get("username")

        target_user = get_user_by_id(user_id)
        if target_user and (target_user.get("_id") == current_user_id or target_user.get("username") == current_username or target_user.get("role") == "SYS_ADMIN"):
            return {"error": "Sys Admin tidak dapat menonaktifkan akun sendiri atau sesama Sys Admin"}, 403

        data = request.get_json(silent=True) or {}
        confirmation_username = data.get("username") or request.args.get("username", "")

        hasil, status_code = deactivate_user(user_id, confirmation_username)
        if status_code == 200:
            record_audit_log(
                action="DEACTIVATE_USER",
                description=f"menonaktifkan akun user '{confirmation_username}' ({user_id})",
                target_entity="USER",
                target_id=user_id
            )
        return hasil, status_code
