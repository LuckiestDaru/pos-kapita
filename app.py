from datetime import timedelta

from flask import Flask
from flask_session import Session as FlaskSession
from flask_wtf.csrf import CSRFProtect
from flask_restful import Api

from config import SECRET_KEY, SESSION_COOKIE_SECURE
from database import client, db, check_database_connection
from routes.auth_routes import Session, Csrf


app = Flask(__name__, static_folder="static")

# Application configuration
app.config["SECRET_KEY"] = SECRET_KEY

# Server-side session configuration
app.config["SESSION_TYPE"] = "mongodb"
app.config["SESSION_MONGODB"] = client
app.config["SESSION_MONGODB_DB"] = db.name
app.config["SESSION_MONGODB_COLLECT"] = "sessions"

app.config["SESSION_PERMANENT"] = True
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SECURE"] = SESSION_COOKIE_SECURE
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Initialize session
FlaskSession(app)

# CSRF protection
csrf = CSRFProtect(app)

# Initialize REST API
api = Api(app)

# Register API endpoints
api.add_resource(Session, "/api/auth/session")
api.add_resource(Csrf, "/api/auth/csrf")


@app.route("/")
def home():
    return {
        "message": "POS API is running"
    }, 200


if __name__ == "__main__":
    check_database_connection()
    app.run(debug=True)
