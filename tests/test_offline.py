from fastapi.testclient import TestClient

from app.main import app
from app.services.offline import review


def test_local_proof_and_persisted_trees(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "unused-test-value")
    monkeypatch.delenv("CODEMEDIC_CLOUD", raising=False)
    source = "def divide(a, b):\n    return a / b\n\n\nprint(divide(10, 0))\n"
    with TestClient(app) as client:
        client.post(
            "/api/auth/register",
            json={"username": "offline_user", "password": "Local-test-password-48!"},
        )
        assert client.get("/api/health").json()["provider"] == "Local"
        reply = client.post(
            "/api/chat", json={"message": "Fix this\n```python\n" + source + "```"}
        ).json()
        assert "return None" in reply["reply"]
        result = client.post("/api/code-quality/analyze", json={"code": source}).json()
        repair = result["repair"]
        assert "Contradiction" in repair["proofs"][0]
        assert "if b == 0:" in repair["improved_code"]
        assert not any(i["category"] == "runtime" for i in repair["remaining"])
        assert repair["forward"]["children"] and repair["backward"]["children"]
        saved = client.get(f"/api/code-quality/reports/{result['report_id']}").json()
        assert saved["analysis_data"]["repair"] == repair
        assert (
            client.post("/api/code-quality/improve", json={"code": source}).json()
            == repair
        )


def test_syntax_and_ruff_repair():
    source = "import os\nif True\n    print('ok')\n"
    repair = review(source)["repair"]
    assert repair["original_code"] == source
    assert "if True:" in repair["improved_code"]
    assert "import os" not in repair["improved_code"]
    assert "rejected" in repair["proofs"][0]


def test_review_only_and_no_execution():
    source = "raise RuntimeError('never run')\n"
    repair = review(source)["repair"]
    assert repair["improved_code"] == source
    assert "No contradiction" in repair["proofs"][0]
    report = review("print(10 / 0, [1][2], missing)\n")
    assert len(report["repair"]["proofs"]) == 2
    assert any("F821" in i["title"] for i in report["detected_issues"])


def test_no_zero_guard_for_valid_call():
    source = "def ratio(a, b):\n    return a / b\n\n\nratio(3, 2)\n"
    assert review(source)["repair"]["improved_code"] == source


def test_api_switch_defaults_off_and_recovers_from_401(monkeypatch):
    import httpx
    from openai import AuthenticationError
    from app import main
    from app.routes import quality

    calls = []

    def rejected(**kwargs):
        calls.append(True)
        response = httpx.Response(
            401, request=httpx.Request("POST", "https://example.invalid")
        )
        raise AuthenticationError("unauthorized", response=response, body=None)

    monkeypatch.setenv("CODEMEDIC_CLOUD", "1")
    monkeypatch.setenv("GROQ_API_KEY", "unused-test-value")
    monkeypatch.setattr(main, "AsyncOpenAI", rejected)
    monkeypatch.setattr(quality, "AsyncOpenAI", rejected)
    with TestClient(app) as client:
        client.post(
            "/api/auth/register",
            json={"username": "switch_user", "password": "Local-test-password-48!"},
        )
        assert client.get("/api/health").json()["cloud_provider"] == "Groq"
        for mode in ({}, {"use_cloud": False}):
            chat = client.post("/api/chat", json={"message": "print(1)", **mode}).json()
            assert chat["provider"] == "offline"
            assert (
                client.post(
                    "/api/code-quality/analyze", json={"code": "print(1)", **mode}
                ).status_code
                == 200
            )
        assert not calls
        chat = client.post(
            "/api/chat", json={"message": "print(1)", "use_cloud": True}
        ).json()
        assert chat["provider"] == "offline"
        assert "Processed locally" in chat["reply"]
        assert len(calls) == 1
        fallback = client.post(
            "/api/code-quality/analyze", json={"code": "print(1)", "use_cloud": True}
        ).json()
        assert fallback["recommendation_provider"] == "Local"
        assert len(calls) == 2
        assert "unused-test-value" not in str(fallback)
        assert "unused-test-value" not in client.get("/api/health").text
