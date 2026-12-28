from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from jobsearch_agents.config import LLMConfig
from jobsearch_agents.web import create_app


def test_provider_key_stays_with_its_endpoint(tmp_path):
    with TestClient(create_app(runs_dir=tmp_path)) as client:
        settings = {"provider": "compatible", "model": "model-a",
                    "base_url": "https://provider.example/v1", "api_key": "example-test-key"}
        response = client.put("/api/model-settings", json=settings)
        assert response.status_code == 200
        assert response.json()["has_api_key"]
        assert "example-test-key" not in response.text
        root = tmp_path / "delivery"
        assert LLMConfig(root).require().api_key == "example-test-key"
        stored = root / "models" / "preferences.json"
        assert "example-test-key" not in stored.read_text(encoding="utf-8")
        changed = {name: value for name, value in settings.items() if name != "api_key"}
        changed["base_url"] = "https://another.example/v1"
        assert client.put("/api/model-settings", json=changed).status_code == 200
        assert not LLMConfig(root).api_key


def test_named_custom_apis_keep_separate_credentials_and_can_be_reselected(tmp_path):
    root = tmp_path / "delivery"
    with TestClient(create_app(runs_dir=tmp_path)) as client:
        base_url = "https://provider.example/v1"
        settings = configured = None
        for name, model, key in (("First", "model-a", "private-first-key"), ("Second", "model-b", "private-second-key")):
            response = client.put("/api/model-settings", json={
                "provider": "compatible", "base_url": base_url, "model": model,
                "custom_api_name": name, "api_key": key,
            })
            assert response.status_code == 200
            assert key not in response.text
            settings = response.json()
            assert settings["has_api_key"]
            if configured is None:
                configured = settings["custom_api_id"]

        assert [profile["name"] for profile in settings["custom_apis"]] == ["First", "Second"]
        assert LLMConfig(root).require().api_key == "private-second-key"
        response = client.put("/api/model-settings", json={
            "provider": "compatible", "base_url": base_url, "model": "model-a",
            "custom_api_id": configured,
        })
        assert response.status_code == 200
        config = LLMConfig(root).require()
        assert config.model == "model-a" and config.api_key == "private-first-key"

        response = client.put("/api/model-settings", json={
            "provider": "compatible", "base_url": "https://another.example/v1", "model": "model-a",
            "custom_api_id": configured, "custom_api_name": "Renamed",
        })
        assert response.status_code == 200
        assert not response.json()["has_api_key"]
        assert response.json()["custom_apis"][0]["name"] == "Renamed"
        assert response.json()["custom_apis"][1]["has_api_key"]
        assert not LLMConfig(root).require().api_key


def test_settings_and_chatgpt_oauth_start_are_local(tmp_path):
    with TestClient(create_app(runs_dir=tmp_path), base_url="http://127.0.0.1:8765",
                    client=("127.0.0.1", 61000)) as client:
        response = client.put("/api/model-settings", json={
            "provider": "ollama", "model": "qwen2.5:7b", "ui_language": "en",
            "content_language": "en", "context_window": 16384,
        })
        assert response.status_code == 200
        config = LLMConfig(tmp_path / "delivery").require()
        assert config.provider == "ollama" and config.content_language == "en"
        assert config.preference.context_window == 16384

        assert not client.get("/api/model-settings/chatgpt").json()["connected"]
        authorization = client.post("/api/model-settings/chatgpt/login").json()["authorization_url"]
        url = urlsplit(authorization)
        query = parse_qs(url.query)
        assert url.hostname == "auth.openai.com"
        assert query["redirect_uri"] == ["http://127.0.0.1:8765/auth/callback"]
        assert query["code_challenge_method"] == ["S256"]
        assert "chatgpt.tokens.use.direct" in query["scope"][0]
        denied = client.get("/auth/callback?state=invalid&code=invalid", follow_redirects=False)
        assert denied.status_code == 303
        assert denied.headers["location"].endswith("#settings")
