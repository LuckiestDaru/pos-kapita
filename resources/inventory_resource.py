from flask import request
from flask_restful import Resource
from middlewares.auth_guard import guard_role
from services.inventory_service import get_inventory, get_inventory_by_id


class InventoryListResource(Resource):
    """
    Controller untuk endpoint inventaris stok cabang:
    - GET /api/inventory : Menarik data stok (bisa filter ?store_id=... & ?product_id=...)
      Dapat diakses oleh ADMIN_PRODUK, MANAGER, dan KASIR.
    """

    def get(self):
        cek_user = guard_role(["ADMIN_PRODUK", "MANAGER", "KASIR", "CASHIER"])
        if cek_user is not None:
            return cek_user

        store_id = request.args.get("store_id")
        product_id = request.args.get("product_id")

        # Panggil service untuk mengambil data inventaris
        daftar_stok = get_inventory(store_id=store_id, product_id=product_id)
        return {
            "status": "success",
            "total": len(daftar_stok),
            "data": daftar_stok
        }, 200


class InventoryDetailResource(Resource):
    """
    Controller untuk detail 1 item inventaris:
    - GET /api/inventory/<inventory_id>
    """

    def get(self, inventory_id):
        cek_user = guard_role(["ADMIN_PRODUK", "MANAGER", "KASIR", "CASHIER"])
        if cek_user is not None:
            return cek_user

        stok = get_inventory_by_id(inventory_id)
        if not stok:
            return {"error": f"Data inventaris dengan ID '{inventory_id}' tidak ditemukan"}, 404

        return {
            "status": "success",
            "data": stok
        }, 200
