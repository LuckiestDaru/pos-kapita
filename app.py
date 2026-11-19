from datetime import timedelta
from flask import Flask, send_from_directory, redirect
from flask_restful import Api
from flask_jwt_extended import JWTManager

from config import SECRET_KEY, JWT_SECRET_KEY
from database import check_database_connection
from resources.auth_resource import AuthLogin, AuthProfile
from resources.store_resource import StoreListResource, StoreDetailResource
from resources.user_resource import UserListResource, UserDetailResource
from resources.category_resource import (
    CategoryListResource,
    CategoryDetailResource,
    CategoryActivateResource
)
from resources.product_resource import (
    ProductListResource,
    ProductDetailResource,
    ProductActivateResource
)
from resources.inventory_resource import InventoryListResource, InventoryDetailResource
from resources.promotion_resource import PromotionListResource, PromotionDetailResource
from resources.voucher_resource import (
    VoucherListResource,
    VoucherBulkGenerateResource,
    VoucherDetailResource,
    VoucherCampaignDeactivateResource,
    VoucherCampaignUpdateResource,
    VoucherCampaignActivateResource,
    VoucherActivateResource
)
from resources.pos_transaction_resource import (
    PosCatalogResource,
    PosCalculateResource,
    PosCheckoutResource,
    PosMidtransTokenResource,
    PosMidtransFinishResource,
    PosMidtransStatusResource,
    PosVoidResource,
    PosReceiptResource,
    PosTodayTransactionsResource,
    PosSessionStatusResource,
    PosSessionOpenResource,
    PosSessionCloseResource
)
from resources.manager_resource import (
    ManagerSalesReportResource,
    ManagerSessionsResource,
    ManagerTransactionsResource,
    ManagerVoidResource,
    ManagerProductsResource
)
from resources.admin_report_resource import (
    AdminCrossStoreReportResource,
    AdminProductSalesReportResource
)
from resources.audit_resource import AuditLogListResource


def create_app():
    """
    Factory function untuk membuat instance Flask App.
    Sesuai Blueprint v3.0: 100% Stateless JWT, tanpa Session/Cookies/CSRF.
    """
    app = Flask(__name__)

    # Konfigurasi Secret Key dan JWT Secret Key
    app.config["SECRET_KEY"] = SECRET_KEY
    app.config["JWT_SECRET_KEY"] = JWT_SECRET_KEY
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=1)  # Masa aktif token disetel 1 Jam

    # Inisialisasi JWT Manager (Stateless)
    JWTManager(app)

    # Inisialisasi RESTful API
    api = Api(app)

    # 1. Endpoint Autentikasi
    api.add_resource(AuthLogin, "/api/auth/login")
    api.add_resource(AuthProfile, "/api/auth/profile")

    # 2. Endpoint Master Stores (CRUD - Khusus SYS_ADMIN)
    api.add_resource(StoreListResource, "/api/stores", "/api/pos/stores")
    api.add_resource(StoreDetailResource, "/api/stores/<string:store_id>", "/api/pos/stores/<string:store_id>")

    # 3. Endpoint Master Users (CRUD - Khusus SYS_ADMIN)
    api.add_resource(UserListResource, "/api/users", "/api/pos/users")
    api.add_resource(UserDetailResource, "/api/users/<string:user_id>", "/api/pos/users/<string:user_id>")

    # 4. Endpoint Master Categories (CRUD - Khusus ADMIN_HQ)
    api.add_resource(CategoryListResource, "/api/categories")
    api.add_resource(CategoryDetailResource, "/api/categories/<string:category_id>")
    api.add_resource(CategoryActivateResource, "/api/categories/<string:category_id>/activate")

    # 5. Endpoint Master Products (CRUD Katalog Pusat - Khusus ADMIN_HQ)
    api.add_resource(ProductListResource, "/api/products")
    api.add_resource(ProductDetailResource, "/api/products/<string:product_id>")
    api.add_resource(ProductActivateResource, "/api/products/<string:product_id>/activate")

    # 6. Endpoint Store Inventory (Inventaris Stok Cabang)
    api.add_resource(InventoryListResource, "/api/inventory")
    api.add_resource(InventoryDetailResource, "/api/inventory/<string:inventory_id>")

    # 7. Endpoint Promotions (Item & Bundle Level - Khusus ADMIN_HQ)
    api.add_resource(PromotionListResource, "/api/promotions")
    api.add_resource(PromotionDetailResource, "/api/promotions/<string:promo_id>")

    # 8. Endpoint Vouchers (Cart / Bill Level - Khusus ADMIN_HQ)
    api.add_resource(VoucherListResource, "/api/vouchers")
    api.add_resource(VoucherBulkGenerateResource, "/api/vouchers/bulk-generate")
    api.add_resource(VoucherDetailResource, "/api/vouchers/<string:voucher_code>")
    api.add_resource(VoucherCampaignDeactivateResource, "/api/vouchers/campaign/deactivate")
    api.add_resource(VoucherCampaignActivateResource, "/api/vouchers/campaign/activate")
    api.add_resource(VoucherCampaignUpdateResource, "/api/vouchers/campaign/<string:campaign_name>")
    api.add_resource(VoucherActivateResource, "/api/vouchers/<string:voucher_code>/activate")

    # 9. Endpoint POS Cashier & Transaction Engine
    api.add_resource(PosCatalogResource, "/api/pos/products")
    api.add_resource(PosCalculateResource, "/api/pos/calculate")
    api.add_resource(PosCheckoutResource, "/api/pos/checkout", "/api/pos/transactions")
    api.add_resource(PosMidtransTokenResource, "/api/pos/checkout/midtrans-token")
    api.add_resource(PosMidtransFinishResource, "/api/pos/checkout/midtrans-finish")
    api.add_resource(PosMidtransStatusResource, "/api/pos/checkout/midtrans-status/<string:order_id>")
    api.add_resource(PosVoidResource, "/api/pos/transactions/<string:transaction_id>/void")
    api.add_resource(PosReceiptResource, "/api/pos/transactions/<string:transaction_id>/receipt")
    api.add_resource(PosTodayTransactionsResource, "/api/pos/transactions/today")

    # 10. Endpoint Register Sessions (Buka / Tutup Sesi Kasir)
    api.add_resource(PosSessionStatusResource, "/api/pos/session/status")
    api.add_resource(PosSessionOpenResource, "/api/pos/session/open")
    api.add_resource(PosSessionCloseResource, "/api/pos/session/close")

    # 11. Endpoint Manager Cabang (Strict Store Isolation)
    api.add_resource(ManagerSalesReportResource, "/api/pos/manager/sales_report")
    api.add_resource(ManagerSessionsResource, "/api/pos/manager/sessions")
    api.add_resource(ManagerTransactionsResource, "/api/pos/manager/transactions")
    api.add_resource(ManagerVoidResource, "/api/pos/manager/void/<string:trx_id>")
    api.add_resource(ManagerProductsResource, "/api/pos/manager/products")

    # 12. Endpoint Admin Produk (Laporan Lintas Cabang, Analitik Promo & Laporan Penjualan Produk)
    api.add_resource(AdminCrossStoreReportResource, "/api/pos/admin/cross_store_report")
    api.add_resource(AdminProductSalesReportResource, "/api/pos/admin/product_sales_report")

    # 13. Endpoint Audit Logs (Khusus SYS_ADMIN)
    api.add_resource(AuditLogListResource, "/api/audit-logs", "/api/pos/admin/audit-logs")

    @app.after_request
    def add_cors_headers(response):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
        return response

    @app.route("/")
    def index():
        return redirect("/login")

    @app.route("/login")
    @app.route("/login.html")
    def serve_login():
        return send_from_directory("static", "login.html")

    @app.route("/pos")
    @app.route("/pos_cashier.html")
    def serve_pos():
        return send_from_directory("static", "pos_cashier.html")

    @app.route("/sys_admin")
    @app.route("/sys_admin.html")
    def serve_sys_admin():
        return send_from_directory("static", "sys_admin.html")

    @app.route("/admin_dashboard")
    @app.route("/admin_dashboard.html")
    def serve_admin_dashboard():
        return send_from_directory("static", "admin_dashboard.html")

    @app.route("/manager_panel")
    @app.route("/manager_panel.html")
    def serve_manager_panel():
        return send_from_directory("static", "manager_panel.html")

    @app.route("/manager_dashboard.html")
    def serve_manager_dashboard():
        return send_from_directory("static", "manager_dashboard.html")

    return app


app = create_app()

if __name__ == "__main__":
    check_database_connection()
    app.run(debug=True, port=5000)
