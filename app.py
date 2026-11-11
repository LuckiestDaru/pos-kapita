from flask import Flask
from database import check_database_connection

app = Flask(__name__, static_folder="static")


@app.route("/")
def home():
    return {"message": "POS API is running"}


if __name__ == "__main__":
    check_database_connection()
    app.run(debug=True)
