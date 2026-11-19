"""Flask app factory for the Smart Meteo Station backend."""

from flask import Flask

from . import repo
from . import api as appapi
from . import device


def create_app():
    app = Flask(__name__)
    repo.init_db()
    app.register_blueprint(device.bp)
    app.register_blueprint(appapi.bp)
    return app
