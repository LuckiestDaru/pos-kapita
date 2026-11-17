from flask import request
from flask_restful import Resource
from middlewares.auth_guard import guard_role
from services.product_service import (
    get_all_products,
    get_product_by_id,
    create_product,
    update_product,
    deactivate_product
)


class ProductListResource(Resource):
    """
    Controller untuk endpoint koleksi produk:
    - GET /api/products : Mengambil seluruh katalog produk pusat (ADMIN_PRODUK only)
    - POST /api/products : Menambah produk baru ke katalog (ADMIN_PRODUK only)
    """

    def get(self):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        # Ambil seluruh produk dari database
        daftar_produk = get_all_products()
        return {
            "status": "success",
            "total": len(daftar_produk),
            "data": daftar_produk
        }, 200

    def post(self):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json(silent=True)
        if not data:
            return {"error": "Format request body harus berupa JSON"}, 400

        # Panggil service untuk membuat produk
        hasil, status_code = create_product(data)
        if status_code != 201:
            return hasil, status_code

        return {
            "status": "success",
            "message": "Produk baru berhasil ditambahkan",
            "data": hasil
        }, 201


class ProductDetailResource(Resource):
    """
    Controller untuk endpoint detail produk:
    - GET /api/products/<product_id> : Detail produk (ADMIN_PRODUK only)
    - PUT /api/products/<product_id> : Update informasi produk (ADMIN_PRODUK only)
    - DELETE /api/products/<product_id> : Menonaktifkan produk (ADMIN_PRODUK only)
    """

    def get(self, product_id):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        produk = get_product_by_id(product_id)
        if not produk:
            return {"error": f"Produk dengan ID '{product_id}' tidak ditemukan"}, 404

        return {
            "status": "success",
            "data": produk
        }, 200

    def put(self, product_id):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json(silent=True)
        if not data:
            return {"error": "Format request body harus berupa JSON"}, 400

        hasil, status_code = update_product(product_id, data)
        if status_code != 200:
            return hasil, status_code

        return {
            "status": "success",
            "message": "Data produk berhasil diperbarui",
            "data": hasil
        }, 200

    def delete(self, product_id):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json(silent=True) or {}
        confirmation_name = data.get("product_name") or request.args.get("product_name", "")

        hasil, status_code = deactivate_product(product_id, confirmation_name)
        return hasil, status_code
