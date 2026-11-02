import os
from .app import Config, build_app
from .store import Store


def create_app():
    config=Config.environment()
    store=Store.from_environment()
    # Provision schema explicitly with CLI; app startup never silently migrates production.
    return build_app(config,store)
