from datetime import datetime, timezone

from tests.test_contract import base_contexts


def reply(client, conversation_id, message, turn=2):
    return client.post("/v1/reply", json={
        "conversation_id": conversation_id,
        "merchant_id": "m1",
        "from_role": "merchant",
        "message": message,
        "received_at": datetime.now(timezone.utc).isoformat(),
        "turn_number": turn,
    })


def test_replay_can_bootstrap_conversation_and_transition(client):
    base_contexts(client)
    response = reply(client, "conv_replay", "Ok lets do it. Whats next?")
    assert response.status_code == 200
    assert response.json()["action"] == "send"
    assert "Here" in response.json()["body"]


def test_repeated_auto_reply_across_replay_ids_ends(client):
    base_contexts(client)
    message = "Thank you for contacting us! Our team will respond shortly."
    assert reply(client, "conv_auto_1", message).json()["action"] == "wait"
    assert reply(client, "conv_auto_2", message, 3).json()["action"] == "end"

