from flask import Flask

from . import web
from .renderer import Renderer
from .store import Store


def create_app(database, output):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 256 * 1024
    app.store = Store(database)
    app.renderer = Renderer(app.store, output)
    app.register_blueprint(web.bp)
    return app
