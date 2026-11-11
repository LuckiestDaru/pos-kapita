
from flask import request, session, current_app
from flask_restful import Resource
from flask_wtf.csrf import generate_csrf

from services.auth_service import authenticate_user


class Session(Resource):
    # POST: Login
    def post(self):
        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return {
                "message": "Format request tidak valid"
            }, 400
        username = data.get("username")
        password = data.get("password")

        if not isinstance(username, str) or not isinstance(password, str):
            return {
                "message": "Username dan password wajib diisi"
            }, 400
        username = username.strip()

        if not username or not password:
            return {
                "message": "Username dan password wajib diisi"
            }, 400

        if len(username) > 50 or len(password) > 128:
            return {
                "message": "Username atau password tidak valid"
            }, 400

        user = authenticate_user(username, password)

        if not user:
            return {
                "message": "Username atau password salah"
            }, 401

        current_app.session_interface.regenerate(session)

        session.clear()
        session.permanent = True
        session["user"] = user

        return {
            "message": "Login berhasil",
            "user": user
        }, 200


    # GET: Check Session
    def get(self):
        if "user" not in session:
            return {
                "message": "Silakan login terlebih dahulu"
            }, 401

        return {
            "user": session["user"]
        }, 200


    # DELETE: Logout
    def delete(self):
        if "user" not in session:
            return {
                "message": "Silakan login terlebih dahulu"
            }, 401

        session.clear()

        return {
            "message": "Logout berhasil"
        }, 200


class Csrf(Resource):
    def get(self):
        return {
            "csrf_token": generate_csrf()
        }, 200
