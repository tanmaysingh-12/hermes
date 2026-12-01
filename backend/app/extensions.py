from flask_jwt_extended import JWTManager
from flask_limiter import Limiter
from flask_sqlalchemy import SQLAlchemy

from .security import client_ip

db = SQLAlchemy()
jwt = JWTManager()
# Generous app-wide cap so one client can't flood the API; tighter limits
# are set on the login and register routes (checklist #16).
limiter = Limiter(key_func=client_ip, default_limits=["600 per minute"])
