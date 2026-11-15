from flask import request
from flask_restful import Resource
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity, get_jwt

from services.auth_service import authenticate_user


class AuthLogin(Resource):
    def post(self):
        # Ambil data JSON dari body request
        data = request.get_json(silent=True)
        if not data:
            return {"message": "Format data request harus berupa JSON"}, 400

        username = data.get("username")
        password = data.get("password")

        if not username or not password:
            return {"message": "Username dan password wajib diisi"}, 400

        # Validasi kecocokan username dan password ke database
        user = authenticate_user(username, password)
        if not user:
            return {"message": "Username atau password salah / akun tidak aktif"}, 401

        # Buat token JWT stateless:
        # identity diisi user ID (string), sedangkan role dan store_id ditanam di additional_claims
        token_claims = {
            "username": user["username"],
            "full_name": user["full_name"],
            "role": user["role"],
            "store_id": user["store_id"]
        }
        access_token = create_access_token(
            identity=user["id"],
            additional_claims=token_claims
        )

        return {
            "message": "Login berhasil",
            "access_token": access_token,
            "user": user
        }, 200


class AuthProfile(Resource):
    @jwt_required()
    def get(self):
        user_id = get_jwt_identity()
        claims = get_jwt()

        current_user = {
            "id": user_id,
            "username": claims.get("username"),
            "full_name": claims.get("full_name"),
            "role": claims.get("role"),
            "store_id": claims.get("store_id")
        }

        return {
            "message": "Token valid",
            "user": current_user
        }, 200
