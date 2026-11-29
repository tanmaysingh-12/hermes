import os

from flask import Flask, jsonify, send_from_directory

from .extensions import db, jwt, cors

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

    origins = [o.strip() for o in app.config["CORS_ORIGINS"].split(",") if o.strip()]
    # Auth uses a bearer token header, not cookies, so credentials aren't needed.
    cors.init_app(app, resources={r"/api/*": {"origins": origins}})

    from . import auth, transactions, recurring

    app.register_blueprint(auth.bp)
    app.register_blueprint(transactions.bp)
    app.register_blueprint(recurring.bp)

    @app.get("/health")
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
