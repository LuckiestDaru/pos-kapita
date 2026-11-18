from flask import request
from flask_restful import Resource
from middlewares.auth_guard import guard_role
from services.admin_report_service import (
    get_cross_store_and_promo_analytics,
    get_product_sales_analytics
)


class AdminCrossStoreReportResource(Resource):
    """
    Endpoint Analitik & Laporan Lintas Cabang untuk ADMIN_PRODUK:
    - GET /api/pos/admin/cross_store_report
    Query params:
    - period: 'all', 'today', 'month'
    - store_id: ID toko atau 'all'
    """

    def get(self):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        period = request.args.get("period", "all")
        store_id = request.args.get("store_id", "all")

        report, err = get_cross_store_and_promo_analytics(period=period, filter_store_id=store_id)
        if err:
            return {"error": err}, 400

        return {
            "status": "success",
            "data": report
        }, 200


class AdminProductSalesReportResource(Resource):
    """
    Endpoint Laporan Penjualan Detail Per-Produk untuk ADMIN_PRODUK:
    - GET /api/pos/admin/product_sales_report
    Query params:
    - period: 'all', 'today', 'month'
    - store_id: ID toko atau 'all'
    """

    def get(self):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        period = request.args.get("period", "all")
        store_id = request.args.get("store_id", "all")

        report, err = get_product_sales_analytics(period=period, filter_store_id=store_id)
        if err:
            return {"error": err}, 400

        return {
            "status": "success",
            "data": report
        }, 200
