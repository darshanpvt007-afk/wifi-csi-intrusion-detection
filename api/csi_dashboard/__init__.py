"""
csi_dashboard

Local Wi-Fi CSI intrusion dashboard API (Flask).

This package is deliberately split into single-responsibility modules:
    - config.py     app configuration
    - database.py   all SQLite access
    - ml_logic.py   feature extraction / distance / severity classification
    - validators.py upload validation
    - routes.py     HTTP API endpoints
"""

from __future__ import annotations

from flask import Flask, jsonify, render_template

from . import database
from .config import Config
from .routes import api_bp

__all__ = ["create_app"]


def create_app(config_object: type = Config) -> Flask:
    """Application factory for the CSI dashboard API."""

    app = Flask(__name__)

    app.config.from_object(config_object)

    database.init_db(app.config["DATABASE_PATH"])

    # Register the existing API routes
    app.register_blueprint(api_bp)

    # Web dashboard homepage
    @app.route("/")
    def dashboard():
        return render_template("index.html")

    # JSON error handlers
    _register_error_handlers(app)

    return app


def _register_error_handlers(app: Flask) -> None:
    """Make sure every error response is JSON."""

    @app.errorhandler(400)
    def bad_request(err):
        return jsonify({
            "error": getattr(err, "description", "Bad request.")
        }), 400

    @app.errorhandler(404)
    def not_found(err):
        return jsonify({
            "error": "Resource not found."
        }), 404

    @app.errorhandler(405)
    def method_not_allowed(err):
        return jsonify({
            "error": "Method not allowed."
        }), 405

    @app.errorhandler(413)
    def payload_too_large(err):
        return jsonify({
            "error": "Uploaded file exceeds the maximum allowed size."
        }), 413

    @app.errorhandler(500)
    def internal_error(err):
        return jsonify({
            "error": "Internal server error."
        }), 500