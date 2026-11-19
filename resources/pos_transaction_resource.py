from flask import request, Response
from flask_restful import Resource
from flask_jwt_extended import get_jwt_identity, get_jwt
from database import db
from middlewares.auth_guard import guard_role
from services.cart_service import calculate_cart

master_stores = db["master_stores"]
from services.pos_transaction_service import (
    get_pos_catalog,
    execute_checkout,
    initiate_midtrans_checkout,
    verify_and_finish_midtrans_checkout,
    execute_void_transaction,
    generate_receipt_text,
    get_today_transactions_summary,
    get_cashier_session_status,
    open_cashier_session,
    close_cashier_session
)
from services.midtrans_service import check_midtrans_status
from services.audit_service import record_audit_log


class PosCatalogResource(Resource):
    """
    ntroller Katalog POS KaCosir:
    - GET /api/pos/products
    Menyediakan daftar produk aktif dan stok fisik cabang untuk tampilan layar kasir.
    Dapat diakses oleh KASIR, MANAGER, ADMIN_PRODUK.
    """

    def get(self):
        cek_user = guard_role(["KASIR", "MANAGER"])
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


#Calc cart
class PosCalculateResource(Resource):
    """
    Controller Real-Time Cart Calculator:
    - POST /api/pos/calculate
    Dapat diakses oleh KASIR, MANAGER
    """

    def post(self):
        cek_user = guard_role(["KASIR", "MANAGER"])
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
        cek_user = guard_role(["KASIR", "MANAGER", "ADMIN_PRODUK"])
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


class PosMidtransTokenResource(Resource):
    """
    Controller Inisialisasi Midtrans Snap Token:
    - POST /api/pos/checkout/midtrans-token
    Menghitung total tagihan kasir dan meminta Snap token ke Midtrans API.
    Dapat diakses oleh KASIR, MANAGER, ADMIN_PRODUK.
    """

    def post(self):
        cek_user = guard_role(["KASIR", "MANAGER", "ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json() or {}
        claims = get_jwt()
        cashier_id = claims.get("username") or get_jwt_identity()
        store_id = data.get("store_id") or claims.get("store_id")
        items = data.get("items")
        voucher_code = data.get("voucher_code")

        result, error_msg = initiate_midtrans_checkout(
            store_id=store_id,
            cashier_id=cashier_id,
            raw_items=items,
            voucher_code=voucher_code
        )

        if error_msg:
            return {"error": error_msg}, 400

        return {
            "status": "success",
            "message": "Snap token berhasil dibuat",
            "data": result
        }, 200


class PosMidtransFinishResource(Resource):
    """
    Controller Verifikasi & Finalisasi Checkout Midtrans:
    - POST /api/pos/checkout/midtrans-finish
    AMAN: Wajib memverifikasi status pembayaran langsung ke server Midtrans
    sebelum memotong stok dan mencatat transaksi di database.
    """

    def post(self):
        cek_user = guard_role(["KASIR", "MANAGER", "ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json() or {}
        claims = get_jwt()
        cashier_id = claims.get("username") or get_jwt_identity()
        store_id = data.get("store_id") or claims.get("store_id")
        order_id = data.get("order_id")
        items = data.get("items")
        voucher_code = data.get("voucher_code")
        payment_result = data.get("payment_result")

        trx_doc, error_msg, status_code = verify_and_finish_midtrans_checkout(
            store_id=store_id,
            cashier_id=cashier_id,
            order_id=order_id,
            raw_items=items,
            voucher_code=voucher_code,
            payment_result=payment_result
        )

        if error_msg:
            return {"error": error_msg}, status_code

        return {
            "status": "success",
            "message": "Pembayaran Midtrans valid dan transaksi berhasil difinalisasi",
            "data": trx_doc
        }, status_code


class PosMidtransStatusResource(Resource):
    """
    Controller Cek Status Pembayaran Midtrans:
    - GET /api/pos/checkout/midtrans-status/<string:order_id>
    Untuk pengecekan status transaksi yang berstatus pending/menunggu pembayaran.
    """

    def get(self, order_id):
        cek_user = guard_role(["KASIR", "MANAGER", "ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        status_code, status_data, error_msg = check_midtrans_status(order_id)
        if status_code != 200 or not status_data:
            return {"error": error_msg or "Status tidak ditemukan di Midtrans"}, status_code

        return {
            "status": "success",
            "data": status_data
        }, 200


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

        reason_suffix = f" dengan alasan: '{void_reason}'" if void_reason else ""
        record_audit_log(
            action="VOID_TRANSACTION",
            description=f"melakukan void transaksi '{transaction_id}'{reason_suffix}",
            target_entity="TRANSACTION",
            target_id=transaction_id
        )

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
    - Jika role MANAGER: Dapat melihat seluruh transaksi kasir di cabang terkait.
    - Output menyertakan rangkuman (summary) total transaksi & total pendapatan dari transaksi SUCCESS.
    """

    def get(self):
        cek_user = guard_role(["KASIR", "MANAGER"])
        if cek_user is not None:
            return cek_user

        claims = get_jwt()
        role = claims.get("role", "KASIR")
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


class PosSessionStatusResource(Resource):
    """
    Controller Cek Status Sesi Kasir:
    - GET /api/pos/session/status
    Mengecek apakah user saat ini memiliki sesi aktif (OPEN).
    Mengembalikan data sesi dan agregasi total_cash dan total_digital.
    """

    def get(self):
        cek_user = guard_role(["KASIR", "MANAGER"])
        if cek_user is not None:
            return cek_user

        claims = get_jwt()
        cashier_id = claims.get("username") or get_jwt_identity()
        store_id = request.args.get("store_id") or claims.get("store_id")

        session_data, total_cash, total_digital = get_cashier_session_status(cashier_id)

        target_store = store_id or (session_data.get("store_id") if session_data else None)
        store_doc = master_stores.find_one({"_id": target_store}) if target_store else None
        is_store_active = store_doc.get("is_active", True) if store_doc else True
        store_name = store_doc.get("store_name", "") if store_doc else ""

        if session_data:
            return {
                "status": "success",
                "has_active_session": True,
                "session": session_data,
                "total_cash": total_cash,
                "total_digital": total_digital,
                "is_store_active": is_store_active,
                "store_name": store_name
            }, 200

        return {
            "status": "success",
            "has_active_session": False,
            "session": None,
            "total_cash": 0,
            "total_digital": 0,
            "is_store_active": is_store_active,
            "store_name": store_name
        }, 200


class PosSessionOpenResource(Resource):
    """
    Controller Buka Sesi Kasir Baru:
    - POST /api/pos/session/open
    Membuat dokumen baru di register_sessions dengan status OPEN.
    Menolak jika kasir masih memiliki sesi aktif.
    """

    def post(self):
        cek_user = guard_role(["KASIR"])
        if cek_user is not None:
            return cek_user

        claims = get_jwt()
        cashier_id = claims.get("username") or get_jwt_identity()
        data = request.get_json() or {}
        store_id = data.get("store_id") or claims.get("store_id")

        session_data, error_msg = open_cashier_session(cashier_id=cashier_id, store_id=store_id)
        if error_msg:
            return {"error": error_msg}, 400

        return {
            "status": "success",
            "message": "Sesi kasir berhasil dibuka.",
            "session": session_data
        }, 201


class PosSessionCloseResource(Resource):
    """ 
    Controller Tutup Sesi Kasir:
    - POST /api/pos/session/close
    Mengubah sesi OPEN menjadi CLOSED, mencatat end_time, dan menyimpan permanen total_cash & total_digital.
    """

    def post(self):
        cek_user = guard_role(["KASIR"])
        if cek_user is not None:
            return cek_user

        claims = get_jwt()
        cashier_id = claims.get("username") or get_jwt_identity()

        session_data, error_msg = close_cashier_session(cashier_id=cashier_id)
        if error_msg:
            return {"error": error_msg}, 400

        return {
            "status": "success",
            "message": "Sesi kasir berhasil ditutup.",
            "session": session_data
        }, 200


class PosReceiptResource(Resource):
    """
    Controller Cetak & Download Struk Kasir Thermal:
    - GET /api/pos/transactions/<transaction_id>/receipt
    Dapat diakses oleh KASIR, MANAGER, atau ADMIN_PRODUK.
    Mendukung download teks struk (?format=download) atau preview JSON/Text.
    """

    def get(self, transaction_id):
        cek_user = guard_role(["KASIR", "MANAGER", "ADMIN_PRODUK"])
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
