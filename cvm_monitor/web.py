from __future__ import annotations

from pathlib import Path

from flask import Flask, jsonify, render_template

from .config import load_config
from .monitor import CVMMonitor


def create_app() -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    config = load_config(Path(app.root_path).parent)
    monitor = CVMMonitor(config)
    monitor.start()
    app.config["monitor"] = monitor

    @app.get("/")
    def index() -> str:
        return render_template("index.html")

    @app.get("/api/status")
    def status():
        return jsonify(app.config["monitor"].get_snapshot())

    @app.post("/api/refresh")
    def refresh():
        app.config["monitor"].force_refresh()
        return jsonify(app.config["monitor"].get_snapshot())

    return app
