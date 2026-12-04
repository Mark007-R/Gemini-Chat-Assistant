import os
import sys
from types import SimpleNamespace

import pytest

# app.py refuses to start without a key; a dummy one is enough because
# every test replaces the Gemini client, so no real API call is made.
os.environ.setdefault("GEMINI_API_KEY", "test-key")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as app_module  # noqa: E402


class FakeModels:
    def __init__(self):
        self.reply = "Hello"
        self.error = None
        self.calls = []

    def generate_content(self, model, contents):
        self.calls.append(contents)
        if self.error:
            raise self.error
        return SimpleNamespace(text=self.reply)


@pytest.fixture
def fake_models(monkeypatch):
    models = FakeModels()
    monkeypatch.setattr(app_module, "client", SimpleNamespace(models=models))
    return models


@pytest.fixture
def client(fake_models):
    app_module.app.config["TESTING"] = True
    app_module.limiter.enabled = False
    with app_module.app.test_client() as test_client:
        yield test_client
