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


def create_snap_transaction(order_id, gross_amount, items, customer_details=None):
    """
    Meminta Snap Token ke Midtrans Sandbox API:
    POST https://app.sandbox.midtrans.com/snap/v1/transactions
    Headers:
      - Authorization: Basic {base64(MIDTRANS_SERVER_KEY + ':')}
      - Content-Type: application/json
      - Accept: application/json
    Payload:
      - transaction_details: { order_id, gross_amount }
      - item_details: [ { id, price, quantity, name } ]
      - customer_details: { first_name, email }
    Mengembalikan: (snap_token, redirect_url, error_message)
    """
    auth_header = get_midtrans_auth_header()
    if not auth_header:
        return None, None, "MIDTRANS_SERVER_KEY belum dikonfigurasi di file .env."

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

    # 2. Hitung selisih antara sum(item_details) dan gross_amount (karena diskon promo / voucher)
    items_sum = sum(it["price"] * it["quantity"] for it in item_details)
    diff = target_gross - items_sum

    if diff < 0:
        # Ada diskon promo / voucher
        item_details.append({
            "id": "DISCOUNT",
            "price": int(diff),
            "quantity": 1,
            "name": "Total Diskon & Voucher"
        })
    elif diff > 0:
        # Ada penyesuaian biaya / pembulatan
        item_details.append({
            "id": "ADJUSTMENT",
            "price": int(diff),
            "quantity": 1,
            "name": "Biaya Lain / Penyesuaian"
        })

    # Jika item_details masih kosong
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

    data_bytes = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        MIDTRANS_SNAP_URL,
        data=data_bytes,
        headers={
            "Authorization": auth_header,
            "Content-Type": "application/json",
            "Accept": "application/json"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            resp_body = resp.read().decode("utf-8")
            data = json.loads(resp_body) if resp_body else {}
            token = data.get("token")
            redirect_url = data.get("redirect_url")
            if token:
                return token, redirect_url, None
            return None, None, f"Response Midtrans tidak memuat Snap token: {resp_body}"
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8")
        try:
            parsed = json.loads(err_body)
            err_msg = ", ".join(parsed.get("error_messages", [])) or parsed.get("message") or err_body
        except Exception:
            err_msg = err_body
        return None, None, f"Gagal membuat Snap token Midtrans ({e.code}): {err_msg}"
    except Exception as e:
        return None, None, f"Koneksi Midtrans Snap error: {str(e)}"


def check_midtrans_status(order_id):
    """
    Pengecekan Status Transaksi Langsung ke Midtrans Core API (Server-to-Server Verification):
    GET https://api.sandbox.midtrans.com/v2/{order_id}/status
    Headers:
      - Authorization: Basic {base64(MIDTRANS_SERVER_KEY + ':')}
      - Accept: application/json
    Mengembalikan: (status_code, response_dict, error_message)
    """
    auth_header = get_midtrans_auth_header()
    if not auth_header:
        return 500, None, "MIDTRANS_SERVER_KEY belum dikonfigurasi di file .env."

    url = f"{MIDTRANS_API_BASE_URL}/{order_id}/status"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": auth_header,
            "Accept": "application/json"
        },
        method="GET"
    )

    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            status_code = resp.getcode()
            resp_body = resp.read().decode("utf-8")
            data = json.loads(resp_body) if resp_body else {}
            return status_code, data, None
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8")
        try:
            data = json.loads(err_body)
        except Exception:
            data = {"status_message": err_body}
        return e.code, data, f"Midtrans status error ({e.code}): {data.get('status_message', err_body)}"
    except Exception as e:
        return 502, None, f"Koneksi status Midtrans error: {str(e)}"


def cancel_or_refund_midtrans_transaction(order_id, amount=None, reason="Void oleh Manager"):
    """
    Eksekusi Cancel atau Refund API ke Midtrans Sandbox:
    1. Cek status transaksi via check_midtrans_status(order_id).
    2. Jika transaksi 'settlement' atau 'capture':
       Coba refund API: POST https://api.sandbox.midtrans.com/v2/{order_id}/refund
       Jika berhasil (200), return (True, data, 200).
       Jika refund ditolak/tidak didukung oleh channel (HTTP 412/400), fallback ke cancel API.
    3. Jika transaksi 'pending' atau 'authorize':
       Panggil cancel API: POST https://api.sandbox.midtrans.com/v2/{order_id}/cancel
    4. FAIL-SAFE: Jika response Midtrans BUKAN 200, return (False, error_msg, status_code).
    """
    auth_header = get_midtrans_auth_header()
    if not auth_header:
        return False, "MIDTRANS_SERVER_KEY tidak ditemukan di environment.", 500

    # 1. Pengecekan status riil transaksi di Midtrans
    status_code, status_data, err = check_midtrans_status(order_id)
    trx_status = ""
    gross_amount = amount or 0.0
    if status_data:
        trx_status = (status_data.get("transaction_status") or "").lower()
        if not amount:
            try:
                gross_amount = float(status_data.get("gross_amount", 0.0))
            except Exception:
                gross_amount = 0.0

    # 2. Jika status adalah settlement atau capture, coba Refund terlebih dahulu
    if trx_status in ["settlement", "capture"]:
        refund_url = f"{MIDTRANS_API_BASE_URL}/{order_id}/refund"
        refund_payload = {
            "refund_key": f"ref-{uuid.uuid4().hex[:12]}",
            "amount": int(round(gross_amount)),
            "reason": reason
        }
        data_bytes = json.dumps(refund_payload).encode("utf-8")
        req_ref = urllib.request.Request(
            refund_url,
            data=data_bytes,
            headers={
                "Authorization": auth_header,
                "Content-Type": "application/json",
                "Accept": "application/json"
            },
            method="POST"
        )
        try:
            with urllib.request.urlopen(req_ref, timeout=12) as response:
                sc = response.getcode()
                body = response.read().decode("utf-8")
                res_data = json.loads(body) if body else {}
                if sc == 200:
                    return True, res_data, 200
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8")
            # Jika HTTP 412 atau 400 (misal channel tidak mendukung online refund), fallback ke cancel
            pass
        except Exception:
            pass

    # 3. Panggil Cancel API jika status pending/authorize atau jika refund tidak didukung
    cancel_url = f"{MIDTRANS_API_BASE_URL}/{order_id}/cancel"
    req_cancel = urllib.request.Request(
        cancel_url,
        data=b"{}",
        headers={
            "Authorization": auth_header,
            "Content-Type": "application/json",
            "Accept": "application/json"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(req_cancel, timeout=12) as response:
            sc = response.getcode()
            body = response.read().decode("utf-8")
            res_data = json.loads(body) if body else {}
            if sc == 200:
                return True, res_data, 200
            return False, f"Midtrans cancel response bukan 200 ({sc}): {body}", sc
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8")
        try:
            parsed = json.loads(err_body)
            msg = parsed.get("status_message") or parsed.get("error") or err_body
        except Exception:
            msg = err_body
        return False, f"Midtrans cancel/refund gagal ({e.code}): {msg}", e.code
    except Exception as e:
        return False, f"Koneksi cancel/refund Midtrans error: {str(e)}", 502
