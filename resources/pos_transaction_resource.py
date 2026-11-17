from flask import request, Response
from flask_restful import Resource
from flask_jwt_extended import get_jwt_identity, get_jwt
from middlewares.auth_guard import guard_role
from services.cart_service import calculate_cart
from services.pos_transaction_service import (
    get_pos_catalog,
    execute_checkout,
    execute_void_transaction,
    generate_receipt_text,
    get_today_transactions_summary,
    create_petty_cash,
    get_today_petty_cash
)


class PosCatalogResource(Resource):
    """
    Controller Katalog POS Kasir:
    - GET /api/pos/products
    Menyediakan daftar produk aktif dan stok fisik cabang untuk tampilan layar kasir.
    Dapat diakses oleh KASIR, MANAGER, ADMIN_PRODUK.
    """

    def get(self):
        cek_user = guard_role(["KASIR", "CASHIER", "MANAGER", "ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        claims = get_jwt()
        store_id = request.args.get("store_id") or claims.get("store_id")
        catalog = get_pos_catalog(store_id)
        return {
            "status": "success",
            "total": len(catalog),
            "data": catalog
        }, 200


class PosCalculateResource(Resource):
    """
    Controller Real-Time Cart Calculator:
    - POST /api/pos/calculate
    Dapat diakses oleh KASIR, MANAGER, atau ADMIN_PRODUK.
    """

    def post(self):
        cek_user = guard_role(["KASIR", "CASHIER", "MANAGER", "ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json()
        if not data:
            return {"error": "Request body tidak boleh kosong (format JSON diperlukan)"}, 400

        # Ambil store_id dari body atau dari token JWT kasir
        claims = get_jwt()
        store_id = data.get("store_id") or claims.get("store_id")
        items = data.get("items")
        voucher_code = data.get("voucher_code")

        result, error_msg = calculate_cart(store_id, items, voucher_code=voucher_code)
        if error_msg:
            return {"error": error_msg}, 400

        return {
            "status": "success",
            "message": "Kalkulasi keranjang belanja berhasil",
            "data": result
        }, 200


class PosCheckoutResource(Resource):
    """
    Controller Zero-Trust Atomic Checkout:
    - POST /api/pos/checkout
    Hanya menerima store_id, items, voucher_code, payment_method, dan cash_tendered.
    Seluruh angka dihitung ulang di backend demi keamanan transaksi.
    """

    def post(self):
        cek_user = guard_role(["KASIR", "CASHIER", "MANAGER", "ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json()
        if not data:
            return {"error": "Request body tidak boleh kosong (format JSON diperlukan)"}, 400

        claims = get_jwt()
        cashier_id = claims.get("username") or get_jwt_identity()
        store_id = data.get("store_id") or claims.get("store_id")
        items = data.get("items")
        voucher_code = data.get("voucher_code")
        payment_method = data.get("payment_method", "CASH")
        cash_tendered = data.get("cash_tendered")

        trx_doc, error_msg = execute_checkout(
            store_id=store_id,
            cashier_id=cashier_id,
            raw_items=items,
            voucher_code=voucher_code,
            payment_method=payment_method,
            cash_tendered=cash_tendered
        )
        if error_msg:
            return {"error": error_msg}, 400

        return {
            "status": "success",
            "message": "Transaksi checkout berhasil disimpan",
            "data": trx_doc
        }, 201


class PosVoidResource(Resource):
    """
    Controller Pembatalan Struk (Transaction Void):
    - POST /api/pos/transactions/<transaction_id>/void
    HANYA dapat diakses oleh role MANAGER di cabang yang bersangkutan.
    Tanpa fitur karantina (reversal stok langsung ke stock_qty normal).
    """

    def post(self, transaction_id):
        cek_user = guard_role(["MANAGER"])
        if cek_user is not None:
            return cek_user

        claims = get_jwt()
        manager_store_id = claims.get("store_id")
        manager_id = claims.get("username") or get_jwt_identity()

        data = request.get_json() or {}
        void_reason = data.get("void_reason")

        updated_trx, error_msg, status_code = execute_void_transaction(
            transaction_id=transaction_id,
            voided_by=manager_id,
            void_reason=void_reason,
            manager_store_id=manager_store_id
        )
        if error_msg:
            return {"error": error_msg}, status_code

        return {
            "status": "success",
            "message": f"Transaksi '{transaction_id}' berhasil dibatalkan (VOID).",
            "data": updated_trx
        }, 200


class PosTodayTransactionsResource(Resource):
    """
    Controller Riwayat & Summary Transaksi Hari Ini:
    - GET /api/pos/transactions/today
    - Jika role KASIR: Dipaksa hanya melihat transaksinya sendiri hari ini.
    - Jika role MANAGER/ADMIN_HQ: Dapat melihat seluruh transaksi kasir di cabang terkait.
    - Output menyertakan rangkuman (summary) total transaksi & total pendapatan dari transaksi SUCCESS.
    """

    def get(self):
        cek_user = guard_role(["KASIR", "CASHIER", "MANAGER", "ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        claims = get_jwt()
        role = claims.get("role", "CASHIER")
        username = claims.get("username") or get_jwt_identity()
        store_id = claims.get("store_id") or request.args.get("store_id")

        result = get_today_transactions_summary(
            cashier_id=username,
            store_id=store_id,
            role=role
        )

        return {
            "status": "success",
            "data": result["data"],
            "summary": result["summary"]
        }, 200


class PettyCashListResource(Resource):
    """
    Controller Pencatatan Kas Laci Kasir (Petty Cash):
    - POST /api/pos/petty-cash
    Mencatat kas masuk (modal/setoran) atau kas keluar (pengeluaran kecil/operasional).
    """

    def post(self):
        cek_user = guard_role(["KASIR", "CASHIER", "MANAGER", "ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json()
        if not data:
            return {"error": "Request body tidak boleh kosong (format JSON diperlukan)"}, 400

        claims = get_jwt()
        cashier_id = claims.get("username") or get_jwt_identity()
        store_id = data.get("store_id") or claims.get("store_id")
        cash_type = data.get("type")
        amount = data.get("amount")
        description = data.get("description")

        doc, error_msg = create_petty_cash(
            store_id=store_id,
            cashier_id=cashier_id,
            cash_type=cash_type,
            amount=amount,
            description=description
        )
        if error_msg:
            return {"error": error_msg}, 400

        return {
            "status": "success",
            "message": "Catatan kas berhasil disimpan",
            "data": doc
        }, 201


class PettyCashTodayResource(Resource):
    """
    Controller Riwayat Kas Laci Hari Ini:
    - GET /api/pos/petty-cash/today
    - Kasir hanya dapat melihat riwayat kas miliknya sendiri hari ini.
    - Manager dan Admin dapat melihat seluruh mutasi kas di cabang terkait.
    """

    def get(self):
        cek_user = guard_role(["KASIR", "CASHIER", "MANAGER", "ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        claims = get_jwt()
        role = claims.get("role", "CASHIER")
        username = claims.get("username") or get_jwt_identity()
        store_id = claims.get("store_id") or request.args.get("store_id")

        result = get_today_petty_cash(
            cashier_id=username,
            store_id=store_id,
            role=role
        )

        return {
            "status": "success",
            "data": result["data"],
            "summary": result["summary"]
        }, 200


class PosReceiptResource(Resource):
    """
    Controller Cetak & Download Struk Kasir Thermal:
    - GET /api/pos/transactions/<transaction_id>/receipt
    Dapat diakses oleh KASIR, MANAGER, atau ADMIN_PRODUK.
    Mendukung download teks struk (?format=download) atau preview JSON/Text.
    """

    def get(self, transaction_id):
        cek_user = guard_role(["KASIR", "CASHIER", "MANAGER", "ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        receipt_text, error_msg = generate_receipt_text(transaction_id)
        if error_msg:
            if "tidak ditemukan" in error_msg:
                return {"error": error_msg}, 404
            return {"error": error_msg}, 400

        # Jika query params format=download, kirim file attachment
        format_param = request.args.get("format", "").lower()
        if format_param == "download":
            return Response(
                receipt_text,
                mimetype="text/plain",
                headers={"Content-Disposition": f"attachment;filename=receipt_{transaction_id}.txt"}
            )

        return {
            "status": "success",
            "transaction_id": transaction_id,
            "receipt_text": receipt_text
        }, 200
