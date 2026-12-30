from fastapi.testclient import TestClient


def test_allowed_domains_block_other_sites(admin_client: TestClient) -> None:
    saved = admin_client.post(
        "/api/admin/widget",
        json={
            "bot_name": "Harborlight Books",
            "bot_color": "#0F6E6B",
            "bot_greeting": "Hi",
            "allowed_domains": "books.example",
        },
    )
    assert saved.status_code == 200

    blocked = admin_client.post(
        "/api/widget/chat",
        json={"message": "What are the shop hours on Sunday?"},
        headers={"Origin": "https://evil.example"},
    )
    assert blocked.status_code == 403

    allowed = admin_client.post(
        "/api/widget/chat",
        json={"message": "What are the shop hours on Sunday?"},
        headers={"Origin": "https://books.example"},
    )
    assert allowed.status_code == 200
    assert allowed.json()["grounded"] is True
