from flask import request
from flask_restful import Resource
from flask_jwt_extended import get_jwt, get_jwt_identity
from middlewares.auth_guard import guard_role
from services.manager_service import (
    get_manager_sales_report,
    get_manager_sessions,
    get_manager_transactions,
    void_transaction_by_manager,
    get_manager_products
)
from services.audit_service import record_audit_log


class ManagerSalesReportResource(Resource):
    """
    Endpoint Laporan Penjualan & Top 10 Produk Terlaris untuk Manager:
    - GET /api/pos/manager/sales_report
    Otomatis difilter berdasarkan store_id dari token JWT manager.
    """
    def get(self):
        cek_user = guard_role(["MANAGER"])
        if cek_user is not None:
            return cek_user

        claims = get_jwt()
        store_id = claims.get("store_id")
        if not store_id:
            return {"message": "Akses ditolak: Akun manajer tidak terikat pada cabang toko manapun."}, 403

        period = request.args.get("period", "today")
        date_str = request.args.get("date")
        start_date = request.args.get("start_date")
        end_date = request.args.get("end_date")

        report, err = get_manager_sales_report(
            store_id=store_id,
            period=period,
            start_date=start_date,
            end_date=end_date,
            date_str=date_str
        )

        if err:
            return {"message": err}, 400

        return {
            "status": "success",
            "data": report
        }, 200


class ManagerSessionsResource(Resource):
    """
    Endpoint Pantauan Sesi Kasir untuk Manager:
    - GET /api/pos/manager/sessions
    Otomatis difilter berdasarkan store_id dari token JWT manager.
    """
    def get(self):
        cek_user = guard_role(["MANAGER"])
        if cek_user is not None:
            return cek_user

        claims = get_jwt()
        store_id = claims.get("store_id")
        if not store_id:
            return {"message": "Akses ditolak: Akun manajer tidak terikat pada cabang toko manapun."}, 403

        date_str = request.args.get("date")
        sessions, err = get_manager_sessions(store_id=store_id, date_str=date_str)

        if err:
            return {"message": err}, 400

        return {
            "status": "success",
            "total": len(sessions),
            "data": sessions
        }, 200


class ManagerTransactionsResource(Resource):
    """
    Endpoint Riwayat Transaksi Cabang untuk Manager:
    - GET /api/pos/manager/transactions
    Otomatis difilter berdasarkan store_id dari token JWT manager.
    """
    def get(self):
        cek_user = guard_role(["MANAGER"])
        if cek_user is not None:
            return cek_user

        claims = get_jwt()
        store_id = claims.get("store_id")
        if not store_id:
            return {"message": "Akses ditolak: Akun manajer tidak terikat pada cabang toko manapun."}, 403

        date_str = request.args.get("date")
        trx_list, err = get_manager_transactions(store_id=store_id, date_str=date_str)

        if err:
            return {"message": err}, 400

        return {
            "status": "success",
            "total": len(trx_list),
            "data": trx_list
        }, 200


class ManagerVoidResource(Resource):
    """
    Endpoint Pembatalan Transaksi (VOID) oleh Manager:
    - POST /api/pos/manager/void/<string:trx_id>
    Mengembalikan kuantitas item ke stok cabang dan menandai transaksi sebagai VOID.
    """
    def post(self, trx_id):
        cek_user = guard_role(["MANAGER"])
        if cek_user is not None:
            return cek_user

        claims = get_jwt()
        store_id = claims.get("store_id")
        manager_username = claims.get("username") or get_jwt_identity()

        if not store_id:
            return {"message": "Akses ditolak: Akun manajer tidak terikat pada cabang toko manapun."}, 403

        trx, err, code = void_transaction_by_manager(
            store_id=store_id,
            transaction_id=trx_id,
            manager_username=manager_username
        )

        if err:
            return {"message": err}, code

        record_audit_log(
            action="VOID_TRANSACTION",
            description=f"melakukan void transaksi '{trx_id}' di cabang ({store_id})",
            target_entity="TRANSACTION",
            target_id=trx_id
        )

        return {
            "status": "success",
            "message": "Transaksi berhasil dibatalkan (VOID) dan stok produk telah dikembalikan.",
            "data": trx
        }, 200


class ManagerProductsResource(Resource):
    """
    Endpoint Katalog & Stok Produk Cabang untuk Manager (Read-Only):
    - GET /api/pos/manager/products
    Otomatis difilter berdasarkan store_id dari token JWT manager.
    """
    def get(self):
        cek_user = guard_role(["MANAGER"])
        if cek_user is not None:
            return cek_user

        claims = get_jwt()
        store_id = claims.get("store_id")
        if not store_id:
            return {"message": "Akses ditolak: Akun manajer tidak terikat pada cabang toko manapun."}, 403

        products, err = get_manager_products(store_id=store_id)

        if err:
            return {"message": err}, 400

        return {
            "status": "success",
            "total": len(products),
            "data": products
        }, 200
