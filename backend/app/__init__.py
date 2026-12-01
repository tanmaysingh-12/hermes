import os

from flask import Flask, jsonify, send_from_directory

from .extensions import db, jwt, limiter
from .security import register_security_headers
from .validation import ValidationError

# The static frontend lives at <repo>/frontend. Serving it from this same app
# means the site and the API share one URL: one service to deploy, and no
# cross-origin (CORS) setup needed in production.
FRONTEND_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "frontend")
)


def create_app(config_object="config.Config"):
    app = Flask(__name__, static_folder=None)
    app.config.from_object(config_object)

    db.init_app(app)
    jwt.init_app(app)
    limiter.init_app(app)
    register_security_headers(app)

    from . import auth, transactions, recurring

    app.register_blueprint(auth.bp)
    app.register_blueprint(transactions.bp)
    app.register_blueprint(recurring.bp)

    @app.get("/health")
    @limiter.exempt
    def health():
        return jsonify({"status": "ok"})

    if os.path.isdir(FRONTEND_DIR):

        @app.get("/")
        def frontend_index():
            return send_from_directory(FRONTEND_DIR, "index.html")

        @app.get("/<path:filename>")
        def frontend_files(filename):
            # send_from_directory refuses paths that escape FRONTEND_DIR.
            return send_from_directory(FRONTEND_DIR, filename)

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(500)
    def server_error(e):
        return jsonify({"error": "Internal server error"}), 500

    @app.errorhandler(ValidationError)
    def bad_input(e):
        # Any invalid client input becomes a 400 with a readable message,
        # never an unhandled 500 (audit finding #9).
        return jsonify({"error": str(e)}), 400

    @app.errorhandler(413)
    def too_large(e):
        return jsonify({"error": "That file is too large (max 2 MB)."}), 413

    @app.errorhandler(429)
    def too_many_requests(e):
        return jsonify({"error": "Too many attempts. Please wait and try again."}), 429

    @jwt.token_in_blocklist_loader
    def is_revoked(jwt_header, jwt_payload):
        from .models import RevokedToken
        return RevokedToken.query.filter_by(jti=jwt_payload["jti"]).first() is not None

    @jwt.revoked_token_loader
    def revoked_token(jwt_header, jwt_payload):
        return jsonify({"error": "Invalid or expired token."}), 401

    @jwt.unauthorized_loader
    def unauthorized(reason):
        return jsonify({"error": "Authentication required."}), 401

    @jwt.invalid_token_loader
    def invalid_token(reason):
        return jsonify({"error": "Invalid or expired token."}), 401

    @jwt.expired_token_loader
    def expired_token(jwt_header, jwt_payload):
        return jsonify({"error": "Invalid or expired token."}), 401

    with app.app_context():
        db.create_all()

    return app
