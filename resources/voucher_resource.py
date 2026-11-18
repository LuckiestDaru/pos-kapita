from flask import request
from flask_restful import Resource
from middlewares.auth_guard import guard_role
from services.voucher_service import (
    create_global_voucher,
    bulk_generate_vouchers,
    get_all_vouchers,
    get_voucher_by_code,
    update_voucher,
    update_voucher_campaign,
    deactivate_voucher,
    deactivate_voucher_campaign
)


class VoucherListResource(Resource):
    """
    Controller untuk endpoint voucher:
    - GET  /api/vouchers : Daftar seluruh voucher (ADMIN_PRODUK)
    - POST /api/vouchers : Membuat 1 voucher global spesifik (ADMIN_PRODUK)
    """

    def get(self):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        campaign_name = request.args.get("campaign_name")
        is_active_arg = request.args.get("is_active")
        is_active = None
        if is_active_arg is not None:
            is_active = is_active_arg.lower() in ["true", "1"]

        daftar_voucher = get_all_vouchers(campaign_name=campaign_name, is_active=is_active)
        return {
            "status": "success",
            "total": len(daftar_voucher),
            "data": daftar_voucher
        }, 200

    def post(self):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json()
        if not data:
            return {"error": "Request body tidak boleh kosong (format JSON diperlukan)"}, 400

        doc, error_msg = create_global_voucher(data)
        if error_msg:
            return {"error": error_msg}, 400

        return {
            "status": "success",
            "message": "Voucher global berhasil dibuat",
            "data": doc
        }, 201


class VoucherBulkGenerateResource(Resource):
    """
    Controller untuk pembuatan massal kode voucher unik sekali pakai:
    - POST /api/vouchers/bulk-generate (ADMIN_PRODUK)
    """

    def post(self):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json()
        if not data:
            return {"error": "Request body tidak boleh kosong (format JSON diperlukan)"}, 400

        result, error_msg = bulk_generate_vouchers(data)
        if error_msg:
            return {"error": error_msg}, 400

        return {
            "status": "success",
            "message": f"Berhasil men-generate {result['total_generated']} voucher unik.",
            "data": result
        }, 201


class VoucherDetailResource(Resource):
    """
    Controller untuk detail & deaktivasi voucher:
    - GET    /api/vouchers/<voucher_code> : Ambil detail 1 voucher
    - DELETE /api/vouchers/<voucher_code> : Deaktivasi voucher dengan konfirmasi kode
    """

    def get(self, voucher_code):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        vch = get_voucher_by_code(voucher_code)
        if not vch:
            return {"error": f"Voucher dengan kode '{voucher_code}' tidak ditemukan"}, 404

        return {
            "status": "success",
            "data": vch
        }, 200

    def put(self, voucher_code):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json() or {}
        doc, error_msg = update_voucher(voucher_code, data)
        if error_msg:
            if "tidak ditemukan" in error_msg:
                return {"error": error_msg}, 404
            return {"error": error_msg}, 400

        return {
            "status": "success",
            "message": f"Voucher '{voucher_code}' berhasil diperbarui",
            "data": doc
        }, 200

    def delete(self, voucher_code):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json() or {}
        confirmation_code = data.get("voucher_code", "")

        sukses, error_msg = deactivate_voucher(voucher_code, confirmation_code)
        if not sukses:
            if "tidak ditemukan" in error_msg:
                return {"error": error_msg}, 404
            return {"error": error_msg}, 400

        return {
            "status": "success",
            "message": f"Voucher '{voucher_code}' berhasil dinonaktifkan."
        }, 200


class VoucherCampaignDeactivateResource(Resource):
    """
    Controller untuk deaktivasi seluruh voucher dalam 1 kampanye:
    - POST /api/vouchers/campaign/deactivate
    Body JSON:
    - campaign_name: Nama kampanye
    - confirmation_name: Ketik ulang nama kampanye
    """

    def post(self):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json() or {}
        camp_name = data.get("campaign_name", "")
        conf_name = data.get("confirmation_name", "")

        sukses, error_msg = deactivate_voucher_campaign(camp_name, conf_name)
        if not sukses:
            return {"error": error_msg}, 400

        return {
            "status": "success",
            "message": f"Seluruh voucher dalam kampanye '{camp_name}' berhasil dinonaktifkan."
        }, 200


class VoucherCampaignUpdateResource(Resource):
    """
    Controller untuk pembaruan parameter seluruh voucher dalam 1 kampanye:
    - PUT /api/vouchers/campaign/<campaign_name>
    """

    def put(self, campaign_name):
        cek_user = guard_role(["ADMIN_PRODUK"])
        if cek_user is not None:
            return cek_user

        data = request.get_json() or {}
        result, error_msg = update_voucher_campaign(campaign_name, data)
        if error_msg:
            if "tidak ditemukan" in error_msg:
                return {"error": error_msg}, 404
            return {"error": error_msg}, 400

        return {
            "status": "success",
            "message": f"Seluruh voucher dalam kampanye '{campaign_name}' berhasil diperbarui",
            "data": result
        }, 200

