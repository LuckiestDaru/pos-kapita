from flask import request, Response
from flask_restful import Resource
from flask_jwt_extended import get_jwt_identity, get_jwt
from middlewares.auth_guard import guard_role
from services.cart_service import calculate_cart
from services.pos_transaction_service import (
    execute_checkout,
    execute_void_transaction,
    generate_receipt_text
)


class PosCalculateResource(Resource):
    """
    Controller Real-Time Cart Calculator:
    - POST /api/pos/calculate
    Dapat diakses oleh CASHIER, MANAGER, atau ADMIN_HQ.
    """

    def post(self):
        cek_user = guard_role(["CASHIER", "KASIR", "MANAGER", "ADMIN_HQ"])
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
        cek_user = guard_role(["CASHIER", "KASIR", "MANAGER", "ADMIN_HQ"])
        if cek_user is not None:
            return cek_user

        data = request.get_json()
        if not data:
            return {"error": "Request body tidak boleh kosong (format JSON diperlukan)"}, 400

        claims = get_jwt()
        cashier_id = get_jwt_identity()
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
    HANYA dapat diakses oleh MANAGER dan ADMIN_HQ.
    """

    def post(self, transaction_id):
        cek_user = guard_role(["MANAGER", "ADMIN_HQ"])
        if cek_user is not None:
            return cek_user

        data = request.get_json() or {}
        void_reason = data.get("void_reason")
        return_to_quarantine = bool(data.get("return_to_quarantine", False))
        manager_id = get_jwt_identity()

        updated_trx, error_msg = execute_void_transaction(
            transaction_id=transaction_id,
            voided_by=manager_id,
            void_reason=void_reason,
            return_to_quarantine=return_to_quarantine
        )
        if error_msg:
            if "tidak ditemukan" in error_msg:
                return {"error": error_msg}, 404
            return {"error": error_msg}, 400

        return {
            "status": "success",
            "message": f"Transaksi '{transaction_id}' berhasil dibatalkan (VOID).",
            "data": updated_trx
        }, 200


class PosReceiptResource(Resource):
    """
    Controller Cetak & Download Struk Kasir Thermal:
    - GET /api/pos/transactions/<transaction_id>/receipt
    Dapat diakses oleh CASHIER, MANAGER, atau ADMIN_HQ.
    Mendukung download teks struk (?format=download) atau preview JSON/Text.
    """

    def get(self, transaction_id):
        cek_user = guard_role(["CASHIER", "KASIR", "MANAGER", "ADMIN_HQ"])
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
