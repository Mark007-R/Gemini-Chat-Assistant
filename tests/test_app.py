def test_index_page(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"chat-box" in res.data


def test_empty_question_is_rejected(client, fake_models):
    res = client.post("/ask", json={"question": "   "})
    assert res.status_code == 400
    assert fake_models.calls == []


def test_answer_is_rendered_from_markdown(client, fake_models):
    fake_models.reply = "**bold**"
    res = client.post("/ask", json={"question": "hi"})
    assert res.status_code == 200
    assert res.get_json()["answer"] == "<p><strong>bold</strong></p>"


def test_history_is_sent_with_next_question(client, fake_models):
    client.post("/ask", json={"question": "first"})
    client.post("/ask", json={"question": "second"})
    assert fake_models.calls[-1] == "User: first\nAssistant: Hello\nUser: second"


def test_clear_resets_history(client, fake_models):
    client.post("/ask", json={"question": "first"})
    assert client.post("/clear").status_code == 200
    client.post("/ask", json={"question": "second"})
    assert fake_models.calls[-1] == "User: second"
