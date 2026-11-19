"""Flask app factory for the Smart Meteo Station backend."""

import os

from flask import Flask

from . import repo
from . import api as appapi
from . import device
from . import ui

# template/static dirs live next to the app package: backend/templates, backend/static
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_DIR = os.path.join(BACKEND_DIR, "templates")
STATIC_DIR = os.path.join(BACKEND_DIR, "static")


def create_app():
    app = Flask(__name__, template_folder=TEMPLATE_DIR, static_folder=STATIC_DIR)
    repo.init_db()
    app.register_blueprint(device.bp)
    app.register_blueprint(appapi.bp)
    app.register_blueprint(ui.bp)
    return app
