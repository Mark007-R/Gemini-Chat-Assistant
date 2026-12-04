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


def test_raw_html_in_answer_is_escaped(client, fake_models):
    fake_models.reply = '<img src=x onerror="alert(1)">\n\n<script>alert(1)</script>'
    answer = client.post("/ask", json={"question": "hi"}).get_json()["answer"]
    assert "<img" not in answer
    assert "<script" not in answer
    assert "&lt;script&gt;" in answer


def test_javascript_links_are_dropped(client, fake_models):
    fake_models.reply = "[click](javascript:alert(1)) [docs](https://example.com)"
    answer = client.post("/ask", json={"question": "hi"}).get_json()["answer"]
    assert "javascript:" not in answer
    assert '<a href="https://example.com">docs</a>' in answer


def test_malformed_bodies_get_400(client, fake_models):
    assert client.post("/ask", data="not json").status_code == 400
    assert client.post("/ask", json=None).status_code == 400
    assert client.post("/ask", json=["hi"]).status_code == 400
    assert client.post("/ask", json={"question": 5}).status_code == 400
    assert fake_models.calls == []


def test_failed_question_is_not_kept_in_history(client, fake_models):
    fake_models.error = RuntimeError("quota exceeded")
    assert client.post("/ask", json={"question": "lost"}).status_code == 500
    fake_models.error = None
    client.post("/ask", json={"question": "second"})
    assert fake_models.calls[-1] == "User: second"


def test_gemini_client_has_a_timeout():
    import app as app_module

    assert app_module.client._api_client._http_options.timeout == app_module.REQUEST_TIMEOUT_MS
