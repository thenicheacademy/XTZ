from __future__ import annotations

from fastapi.testclient import TestClient


def test_chat_answers_from_demo_content(client: TestClient) -> None:
    config = client.get("/api/widget/config")
    assert config.status_code == 200
    bot = config.json()["bot_id"]

    response = client.post(
        "/api/widget/chat",
        json={"bot": bot, "message": "What are the shop hours on Sunday?"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["grounded"] is True
    assert payload["citations"]
    assert "Sunday" in payload["answer"] or "11:00" in payload["answer"]
    assert payload["conversation_id"]


def test_chat_says_idk_when_content_does_not_cover_it(client: TestClient) -> None:
    response = client.post(
        "/api/widget/chat",
        json={"message": "Who won the 1998 World Cup final?"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["grounded"] is False
    assert "don't know" in payload["answer"].lower()
    assert payload["citations"] == []


def test_chat_is_logged_for_the_owner(admin_client: TestClient) -> None:
    chat = admin_client.post(
        "/api/widget/chat",
        json={"message": "Do you ship internationally?"},
    )
    assert chat.status_code == 200
    conversation_id = chat.json()["conversation_id"]

    listing = admin_client.get("/api/admin/conversations")
    assert listing.status_code == 200
    ids = [item["id"] for item in listing.json()["conversations"]]
    assert conversation_id in ids

    detail = admin_client.get(f"/api/admin/conversations/{conversation_id}")
    assert detail.status_code == 200
    roles = [message["role"] for message in detail.json()["messages"]]
    assert roles == ["user", "assistant"]


def test_chat_rejects_empty_message(client: TestClient) -> None:
    response = client.post("/api/widget/chat", json={"message": "   "})
    assert response.status_code == 400


def test_model_key_is_not_returned_to_the_browser(admin_client: TestClient) -> None:
    saved = admin_client.post(
        "/api/admin/model",
        json={
            "provider": "openai",
            "base_url": "https://api.openai.com/v1",
            "api_key": "sk-secret-test-key",
            "chat_model": "gpt-4o-mini",
            "embedding_model": "",
        },
    )
    assert saved.status_code == 200
    settings = saved.json()["settings"]
    assert settings["api_key_set"] is True
    assert "sk-secret-test-key" not in str(settings)
    overview = admin_client.get("/api/admin/overview").json()
    assert "sk-secret-test-key" not in str(overview)
