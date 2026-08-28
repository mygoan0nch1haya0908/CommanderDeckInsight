import os
from pathlib import Path

from flask import Flask


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "development-only"),
        SCRYFALL_CACHE_DIR=str(Path(app.instance_path) / "cache"),
        SCRYFALL_USER_AGENT="CommanderDeckInsight/0.1 (local deck analyzer)",
        SHARE_TOKEN_MAX_AGE=2_592_000,
    )
    if test_config:
        app.config.update(test_config)

    Path(app.config["SCRYFALL_CACHE_DIR"]).mkdir(parents=True, exist_ok=True)

    from app.routes import bp

    app.register_blueprint(bp)
    return app
