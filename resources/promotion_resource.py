from flask import request
from flask_restful import Resource
from middlewares.auth_guard import guard_role
from services.promotion_service import (
    create_promotion,
    get_all_promotions,
    get_promotion_by_id,
    update_promotion,
    deactivate_promotion
)
from services.audit_service import record_audit_log


class PromotionListResource(Resource):
    """
    Controller untuk endpoint koleksi promosi:
    - GET  /api/promotions : Melihat daftar seluruh promo (Hanya ADMIN_PRODUK)
    - POST /api/promotions : Membuat promosi baru dengan Margin Safeguard & Overlap Blocker (Hanya ADMIN_PRODUK)
    """

    def get(self):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        is_active_arg = request.args.get("is_active")
        is_active = None
        if is_active_arg is not None:
            is_active = is_active_arg.lower() in ["true", "1"]

        tier = request.args.get("tier")
        product_id = request.args.get("product_id")

        promos = get_all_promotions(is_active=is_active, tier=tier, product_id=product_id)
        return {
            "status": "success",
            "total": len(promos),
            "data": promos
        }, 200

    def post(self):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json()
        if not data:
            return {"error": "Request body tidak boleh kosong (format JSON diperlukan)"}, 400

        doc, error_msg = create_promotion(data)
        if error_msg:
            return {"error": error_msg}, 400

        record_audit_log(
            action="CREATE_PROMO",
            description=f"membuat promosi baru '{doc.get('promo_name')}' ({doc.get('_id')})",
            target_entity="PROMOTION",
            target_id=doc.get("_id")
        )

        return {
            "status": "success",
            "message": "Promosi berhasil dibuat",
            "data": doc
        }, 201


class PromotionDetailResource(Resource):
    """
    Controller untuk endpoint detail promosi:
    - GET    /api/promotions/<promo_id> : Ambil detail 1 promo
    - PUT    /api/promotions/<promo_id> : Update promo
    - DELETE /api/promotions/<promo_id> : Deaktivasi promo dengan konfirmasi nama
    """

    def get(self, promo_id):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        promo = get_promotion_by_id(promo_id)
        if not promo:
            return {"error": f"Promosi dengan ID '{promo_id}' tidak ditemukan"}, 404

        return {
            "status": "success",
            "data": promo
        }, 200

    def put(self, promo_id):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json()
        if not data:
            return {"error": "Request body tidak boleh kosong (format JSON diperlukan)"}, 400

        doc, error_msg = update_promotion(promo_id, data)
        if error_msg:
            if "tidak ditemukan" in error_msg:
                return {"error": error_msg}, 404
            return {"error": error_msg}, 400

        record_audit_log(
            action="UPDATE_PROMO",
            description=f"merubah promo '{doc.get('promo_name')}' ({promo_id})",
            target_entity="PROMOTION",
            target_id=promo_id
        )

        return {
            "status": "success",
            "message": "Promosi berhasil diperbarui",
            "data": doc
        }, 200

    def delete(self, promo_id):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json() or {}
        confirmation_name = data.get("promo_name", "")

        sukses, error_msg = deactivate_promotion(promo_id, confirmation_name)
        if not sukses:
            if "tidak ditemukan" in error_msg:
                return {"error": error_msg}, 404
            return {"error": error_msg}, 400

        record_audit_log(
            action="DEACTIVATE_PROMO",
            description=f"menonaktifkan promo '{confirmation_name}' ({promo_id})",
            target_entity="PROMOTION",
            target_id=promo_id
        )

        return {
            "status": "success",
            "message": f"Promosi dengan ID '{promo_id}' berhasil dinonaktifkan."
        }, 200
