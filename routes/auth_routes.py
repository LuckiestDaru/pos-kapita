from flask import request
from flask_restful import Resource
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity

#services
from services.auth_service import authenticate_user


class AuthLogin(Resource):
    # POST: Login
    def post(self):
        # ambil data json dari request
        data = request.get_json(silent=True)

        username = data.get("username")
        password = data.get("password")

        if not username or not password:
            return {"message": "Username dan password wajib diisi"}, 400

        # from services.auth_service import authenticate_user
        user = authenticate_user(username, password)

        if not user:
            return {"message": "Username atau password salah / akun tidak aktif"}, 401

        #generate JWT token with dict user as identity
        access_token = create_access_token(identity=user)

        return {
            "message": "Login berhasil",
            "access_token": access_token,
            "user": user
        }, 200

class AuthProfile(Resource):
    # Decorator, auto tolak invalid token
    @jwt_required()
    def get(self):
        # Ambil data user dari token JWT
        current_user = get_jwt_identity()
        
        return {
            "message": "Token valid",
            "user": current_user
        }, 200
