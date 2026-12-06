"""Application factory + entry point.

    python app.py            -> creates the database (and the Admin) and starts the server
"""
import os

from flask import Flask, jsonify, render_template, request, send_from_directory
from werkzeug.exceptions import HTTPException

from config import Config
from db import close_db, init_db
from routes import register_blueprints
from utils import ApiError, error_response


def create_app(config_class=Config):
    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.config.from_object(config_class)
    app.config["JSON_SORT_KEYS"] = False
    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024

    init_db(app.config)          # tables + the single Admin, created in code
    app.teardown_appcontext(close_db)
    register_blueprints(app)

    @app.errorhandler(ApiError)
    def handle_api_error(err):
        return error_response(err)

    @app.errorhandler(HTTPException)
    def handle_http_error(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": err.description or err.name}), err.code
        return err

    @app.errorhandler(Exception)
    def handle_unexpected(err):
        app.logger.exception("Unhandled error")
        if request.path.startswith("/api/"):
            return jsonify({"error": "Something went wrong on the server."}), 500
        return "Internal server error", 500

    @app.after_request
    def secure_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/api/health")
    def health():
        import cache
        return jsonify({"status": "ok", "cache": cache.backend_name()})

    @app.get("/sw.js")
    def service_worker():
        # Served from the site root so the service worker can control the whole app ("Add to desktop").
        resp = send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    @app.get("/")
    def index():
        # Jinja2 is used only to serve the single entry point; the UI itself is Vue.
        return render_template("index.html")

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False, threaded=True)
