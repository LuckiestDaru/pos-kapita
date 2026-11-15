from flask_jwt_extended import verify_jwt_in_request, get_jwt


def guard_role(allowed_roles):
    """
    Fungsi Satpam RBAC (Role-Based Access Control).
    
    Cara kerja sangat sederhana:
    1. Periksa apakah request membawa token JWT yang sah di header Authorization.
    2. Buka isi token dan baca atribut 'role' pengguna.
    3. Jika role TIDAK ADA di dalam daftar allowed_roles:
       -> Kembalikan tuple (pesan_error, 403 Forbidden).
    4. Jika role COCOK / DIIZINKAN:
       -> Kembalikan None (artinya silakan lewat/lanjutkan).
    """
    # 1. Pastikan token JWT ada dan valid
    verify_jwt_in_request()

    # 2. Ambil data payload (claims) dari token JWT
    claims = get_jwt()
    user_role = claims.get("role")

    # 3. Cek wewenang
    if user_role not in allowed_roles:
        return {
            "message": f"Akses Ditolak! Wewenang '{user_role}' tidak mencukupi."
        }, 403

    # 4. Lolos pemeriksaan
    return None
