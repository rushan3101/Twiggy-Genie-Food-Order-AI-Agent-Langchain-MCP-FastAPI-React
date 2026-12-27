import uuid

from tests.conftest import register_and_get_token


def test_conversation_crud_and_user_isolation(client):
    tok_a, _ = register_and_get_token(client, f"a_{uuid.uuid4().hex[:6]}@example.com")
    tok_b, _ = register_and_get_token(client, f"b_{uuid.uuid4().hex[:6]}@example.com")
    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}

    created = client.post("/api/conversations", headers=h_a, json={"title": "Friday Dinner"})
    assert created.status_code == 201
    thread_id = created.json()["thread_id"]
    assert thread_id.startswith("THR_")

    # Owner sees conversation
    listed_a = client.get("/api/conversations", headers=h_a)
    assert listed_a.status_code == 200
    assert any(c["thread_id"] == thread_id for c in listed_a.json())

    # Other user cannot list, read, or delete it
    listed_b = client.get("/api/conversations", headers=h_b)
    assert all(c["thread_id"] != thread_id for c in listed_b.json())
    assert client.get(f"/api/conversations/{thread_id}", headers=h_b).status_code == 403
    assert client.delete(f"/api/conversations/{thread_id}", headers=h_b).status_code == 403

    # Owner can read detail and delete
    detail = client.get(f"/api/conversations/{thread_id}", headers=h_a)
    assert detail.status_code == 200
    assert detail.json()["title"] == "Friday Dinner"

    deleted = client.delete(f"/api/conversations/{thread_id}", headers=h_a)
    assert deleted.status_code == 200
    assert client.get(f"/api/conversations/{thread_id}", headers=h_a).status_code == 404
