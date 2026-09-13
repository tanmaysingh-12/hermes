from flask import Flask, jsonify

from .extensions import db, jwt, cors


def create_app(config_object="config.Config"):
    app = Flask(__name__)
    app.config.from_object(config_object)

    db.init_app(app)
    jwt.init_app(app)

    origins = app.config["CORS_ORIGINS"]
    origins = origins.split(",") if origins != "*" else "*"
    cors.init_app(app, resources={r"/api/*": {"origins": origins}}, supports_credentials=True)

    from . import auth, transactions, recurring

    app.register_blueprint(auth.bp)
    app.register_blueprint(transactions.bp)
    app.register_blueprint(recurring.bp)

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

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

    with app.app_context():
        db.create_all()

    return app
