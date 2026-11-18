import os
import json
import base64
import uuid
import urllib.request
import urllib.error
from datetime import datetime

# URL Endpoint Midtrans Sandbox
MIDTRANS_SNAP_URL = "https://app.sandbox.midtrans.com/snap/v1/transactions"
MIDTRANS_API_BASE_URL = "https://api.sandbox.midtrans.com/v2"


def get_midtrans_server_key():
    """Mengambil Server Key Midtrans dari file .env via os.getenv."""
    return os.getenv("MIDTRANS_SERVER_KEY", "").strip()


def get_midtrans_client_key():
    """Mengambil Client Key Midtrans dari file .env via os.getenv."""
    return os.getenv("MIDTRANS_CLIENT_KEY", "").strip()


def get_midtrans_auth_header():
    """Menghasilkan Authorization Basic Header dari MIDTRANS_SERVER_KEY."""
    server_key = get_midtrans_server_key()
    if not server_key:
        return None
    auth_bytes = f"{server_key}:".encode("utf-8")
    return f"Basic {base64.b64encode(auth_bytes).decode('utf-8')}"


def _send_midtrans_request(url, method="GET", payload=None):
    """
    Centralized HTTP Request Sender untuk seluruh interaksi API Midtrans:
    Mengeliminasi duplikasi konfigurasi header, payload encoding, timeout, dan error parsing.
    Mengembalikan: (status_code, response_data, error_message)
    """
    auth_header = get_midtrans_auth_header()
    if not auth_header:
        return 500, None, "MIDTRANS_SERVER_KEY belum dikonfigurasi di file .env."

    data_bytes = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": auth_header,
        "Accept": "application/json"
    }
    if data_bytes is not None:
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            body = resp.read().decode("utf-8")
            data = json.loads(body) if body else {}
            return resp.getcode(), data, None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        try:
            data = json.loads(body)
            msg = data.get("status_message") or data.get("error") or ", ".join(data.get("error_messages", [])) or body
        except Exception:
            data = {"status_message": body}
            msg = body
        return e.code, data, f"Gagal memproses Midtrans ({e.code}): {msg}"
    except Exception as e:
        return 502, None, f"Koneksi Midtrans error: {str(e)}"


def create_snap_transaction(order_id, gross_amount, items, customer_details=None):
    """
    Meminta Snap Token ke Midtrans Sandbox API:
    Otomatis menyelaraskan sum(item_details) == gross_amount agar tidak ditolak Midtrans (400).
    Mengembalikan: (snap_token, redirect_url, error_message)
    """
    target_gross = int(round(float(gross_amount)))
    item_details = []

    # 1. Masukkan rincian produk
    for it in (items or []):
        p_price = int(round(float(it.get("base_price", it.get("price", 0.0)))))
        p_qty = int(it.get("qty", 1))
        p_id = str(it.get("product_id") or it.get("id") or "ITEM")[:50]
        p_name = str(it.get("product_name") or it.get("name") or "Produk Ritel")[:50]
        if p_qty > 0 and p_price > 0:
            item_details.append({
                "id": p_id,
                "price": p_price,
                "quantity": p_qty,
                "name": p_name
            })

    # 2. Penyesuaian diskon promo / voucher agar sum(items) == gross_amount
    items_sum = sum(it["price"] * it["quantity"] for it in item_details)
    diff = target_gross - items_sum

    if diff < 0:
        item_details.append({
            "id": "DISCOUNT",
            "price": int(diff),
            "quantity": 1,
            "name": "Total Diskon & Voucher"
        })
    elif diff > 0:
        item_details.append({
            "id": "ADJUSTMENT",
            "price": int(diff),
            "quantity": 1,
            "name": "Biaya Lain / Penyesuaian"
        })

    if not item_details:
        item_details.append({
            "id": "TOTAL",
            "price": target_gross,
            "quantity": 1,
            "name": "Total Pembayaran POS"
        })

    payload = {
        "transaction_details": {
            "order_id": str(order_id),
            "gross_amount": target_gross
        },
        "item_details": item_details,
        "customer_details": customer_details or {
            "first_name": "Pelanggan POS",
            "email": "customer@pos-kapita.local"
        }
    }

    sc, data, err = _send_midtrans_request(MIDTRANS_SNAP_URL, method="POST", payload=payload)
    if err and ("item_details" in err.lower() or "gross_amount" in err.lower()):
        # Fallback resilien: jika rincian item ditolak Midtrans karena selisih hitung/diskon,
        # kirim ulang secara aman hanya dengan gross_amount tanpa item_details.
        fallback_payload = {
            "transaction_details": {
                "order_id": str(order_id),
                "gross_amount": target_gross
            },
            "customer_details": payload["customer_details"]
        }
        sc_fb, data_fb, err_fb = _send_midtrans_request(MIDTRANS_SNAP_URL, method="POST", payload=fallback_payload)
        if not err_fb and data_fb and data_fb.get("token"):
            return data_fb["token"], data_fb.get("redirect_url"), None

    if err or not data or not data.get("token"):
        return None, None, err or "Response Midtrans tidak memuat Snap token."

    return data["token"], data.get("redirect_url"), None


def check_midtrans_status(order_id):
    """
    Pengecekan Status Transaksi Langsung ke Midtrans Core API (Server-to-Server Verification):
    GET https://api.sandbox.midtrans.com/v2/{order_id}/status
    Mengembalikan: (status_code, response_dict, error_message)
    """
    url = f"{MIDTRANS_API_BASE_URL}/{order_id}/status"
    return _send_midtrans_request(url, method="GET")


def cancel_or_refund_midtrans_transaction(order_id, amount=None, reason="Void oleh Manager"):
    """
    Eksekusi Cancel atau Refund API ke Midtrans Sandbox:
    1. Cek status transaksi via check_midtrans_status(order_id).
    2. Jika transaksi 'settlement' atau 'capture': coba refund API; fallback ke cancel API jika tidak didukung channel.
    3. Jika transaksi 'pending' atau 'authorize': panggil cancel API.
    4. FAIL-SAFE: Jika response Midtrans BUKAN 200, return (False, error_msg, status_code).
    """
    status_code, status_data, err = check_midtrans_status(order_id)
    trx_status = (status_data.get("transaction_status") or "").lower() if status_data else ""
    gross_amount = amount or (float(status_data.get("gross_amount", 0.0)) if status_data else 0.0)

    # 1. Coba Refund untuk transaksi berstatus settlement / capture
    if trx_status in ["settlement", "capture"]:
        refund_url = f"{MIDTRANS_API_BASE_URL}/{order_id}/refund"
        refund_payload = {
            "refund_key": f"ref-{uuid.uuid4().hex[:12]}",
            "amount": int(round(gross_amount)),
            "reason": reason
        }
        sc, data, ref_err = _send_midtrans_request(refund_url, method="POST", payload=refund_payload)
        if sc == 200:
            return True, data, 200

    # 2. Panggil Cancel API untuk transaksi pending/authorize atau jika refund fallback
    cancel_url = f"{MIDTRANS_API_BASE_URL}/{order_id}/cancel"
    sc, data, cancel_err = _send_midtrans_request(cancel_url, method="POST", payload={})
    if sc == 200:
        return True, data, 200

    return False, cancel_err or "Midtrans cancel/refund response bukan 200", sc
