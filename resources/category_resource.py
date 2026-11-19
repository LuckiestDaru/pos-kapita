from flask import request
from flask_restful import Resource
from middlewares.auth_guard import guard_role
from services.category_service import (
    get_all_categories,
    get_category_by_id,
    create_category,
    update_category,
    deactivate_category,
    activate_category
)
from services.audit_service import record_audit_log


class CategoryListResource(Resource):
    """
    Controller untuk endpoint koleksi kategori:
    - GET /api/categories : Mengambil semua data kategori (ADMIN_PRODUK only)
    - POST /api/categories : Menambah kategori baru (ADMIN_PRODUK only)
    """

    def get(self):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        daftar_kategori = get_all_categories()
        return {
            "status": "success",
            "total": len(daftar_kategori),
            "data": daftar_kategori
        }, 200

    def post(self):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json(silent=True)
        if not data:
            return {"error": "Format request body harus berupa JSON"}, 400

        hasil, status_code = create_category(data)
        if status_code != 201:
            return hasil, status_code

        record_audit_log(
            action="CREATE_CATEGORY",
            description=f"menambahkan kategori baru '{hasil.get('category_name')}' ({hasil.get('_id')})",
            target_entity="CATEGORY",
            target_id=hasil.get("_id")
        )

        return {
            "status": "success",
            "message": "Kategori baru berhasil ditambahkan",
            "data": hasil
        }, 201


class CategoryDetailResource(Resource):
    """
    Controller untuk endpoint detail kategori:
    - GET /api/categories/<category_id> : Detail kategori (ADMIN_PRODUK only)
    - PUT /api/categories/<category_id> : Update informasi kategori (ADMIN_PRODUK only)
    - DELETE /api/categories/<category_id> : Menonaktifkan kategori (ADMIN_PRODUK only)
    """

    def get(self, category_id):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        kategori = get_category_by_id(category_id)
        if not kategori:
            return {"error": f"Kategori dengan ID '{category_id}' tidak ditemukan"}, 404

        return {
            "status": "success",
            "data": kategori
        }, 200

    def put(self, category_id):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json(silent=True)
        if not data:
            return {"error": "Format request body harus berupa JSON"}, 400

        hasil, status_code = update_category(category_id, data)
        if status_code != 200:
            return hasil, status_code

        record_audit_log(
            action="UPDATE_CATEGORY",
            description=f"memperbarui kategori '{hasil.get('category_name')}' ({category_id})",
            target_entity="CATEGORY",
            target_id=category_id
        )

        return {
            "status": "success",
            "message": "Data kategori berhasil diperbarui",
            "data": hasil
        }, 200

    def delete(self, category_id):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json(silent=True) or {}
        confirmation_name = data.get("category_name") or request.args.get("category_name", "")

        hasil, status_code = deactivate_category(category_id, confirmation_name)
        if status_code == 200:
            record_audit_log(
                action="DEACTIVATE_CATEGORY",
                description=f"menonaktifkan kategori '{confirmation_name}' ({category_id})",
                target_entity="CATEGORY",
                target_id=category_id
            )
        return hasil, status_code


class CategoryActivateResource(Resource):
    """
    Controller untuk mengaktifkan kembali kategori non-aktif:
    - POST /api/categories/<category_id>/activate (ADMIN_PRODUK only)
    """

    def post(self, category_id):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        hasil, status_code = activate_category(category_id)
        if status_code == 200:
            record_audit_log(
                action="ACTIVATE_CATEGORY",
                description=f"mengaktifkan kembali kategori ({category_id})",
                target_entity="CATEGORY",
                target_id=category_id
            )
        return hasil, status_code
