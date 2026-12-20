from flask import Flask, render_template
from waitress import serve

APP_VERSION = "0.1.0"


def create_app():
    app = Flask(__name__)

    @app.get("/")
    def dashboard():
        return render_template(
            "dashboard.html",
            version=APP_VERSION
        )

    return app


if __name__ == "__main__":
    print("Starting MBA CET Mock Test Tracker...")
    print("Open http://127.0.0.1:8765")

    serve(
        create_app(),
        host="127.0.0.1",
        port=8765
    )