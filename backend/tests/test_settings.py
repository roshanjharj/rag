import pytest

from app.config import get_settings
from app.crypto import decrypt, encrypt, mask
from app.models import AIConfig, ProviderCredential
from app.rag.providers import Credential, ProviderError, build_chat_model, build_embeddings
from app.rag.vectorstore import collection_name

KEY = "sk-abcdefghijkl1234"


def test_api_key_is_encrypted_and_masked(client, db):
    res = client.put("/api/settings/providers/openai", json={"api_key": KEY})

    assert res.json()["key_preview"] == "sk-••••1234"
    assert KEY not in client.get("/api/settings/providers").text
    stored = db.get(ProviderCredential, "openai").api_key
    assert KEY not in stored
    assert decrypt(stored) == KEY


def test_key_is_kept_when_omitted_and_removed_when_blank(client):
    url = "/api/settings/providers/openai"
    client.put(url, json={"api_key": KEY})
    assert client.put(url, json={"base_url": "http://proxy"}).json()["has_key"] is True
    assert client.put(url, json={"api_key": ""}).json()["has_key"] is False


@pytest.mark.parametrize("name", ["demo", "nope"])
def test_cannot_save_credentials_for(client, name):
    assert client.put(f"/api/settings/providers/{name}", json={"api_key": "x"}).status_code == 404


def test_key_saved_with_another_secret_reads_as_missing(monkeypatch):
    token = encrypt(KEY)
    monkeypatch.setattr(get_settings(), "secret_key", "rotated")
    assert decrypt(token) is None


def test_short_keys_are_fully_masked():
    assert mask("abc123") == "••••"
    assert mask(None) is None


@pytest.mark.parametrize(
    "change",
    [
        {"chunk_size": 200, "chunk_overlap": 200},
        {"temperature": 3},
        {"top_k": 0},
        {"chat_provider": "nope"},
        {"embedding_provider": "anthropic"},
    ],
)
def test_invalid_settings_are_rejected(client, change):
    before = client.get("/api/settings").json()
    assert client.put("/api/settings", json=before | change).status_code == 422
    assert client.get("/api/settings").json() == before


def test_connection_test_in_demo_mode(client):
    result = client.post("/api/settings/test").json()
    assert result["chat_ok"] and result["embedding_ok"]
    assert result["embedding_dims"] == 384


def test_connection_test_reports_errors_separately(client):
    cfg = client.get("/api/settings").json() | {"chat_provider": "azure_openai", "chat_model": "my-deployment"}
    client.put("/api/settings", json=cfg)

    result = client.post("/api/settings/test").json()
    assert result["chat_ok"] is False
    assert "endpoint" in result["chat_error"]
    assert result["embedding_ok"] is True


@pytest.mark.parametrize(
    ("provider", "cls"),
    [
        ("openai", "ChatOpenAI"),
        ("anthropic", "ChatAnthropic"),
        ("azure_openai", "AzureChatOpenAI"),
        ("ollama", "ChatOllama"),
    ],
)
def test_builds_the_right_chat_model(provider, cls):
    cfg = AIConfig(chat_provider=provider, chat_model="some-model", temperature=0.2, max_tokens=100)
    creds = {provider: Credential(api_key="k", base_url="http://localhost:9")}
    assert type(build_chat_model(cfg, creds)).__name__ == cls


def test_anthropic_has_no_embeddings():
    with pytest.raises(ProviderError):
        build_embeddings(AIConfig(embedding_provider="anthropic", embedding_model="x"), {})


def test_collection_name_is_valid_for_chroma():
    cfg = AIConfig(embedding_provider="ollama", embedding_model="Some/Model:v1.5" + "x" * 100)
    name = collection_name(cfg)
    assert name.startswith("kestrel-ollama-some-model-v1-5")
    assert len(name) <= 60
