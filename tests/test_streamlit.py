from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_streamlit_workspace(tmp_path, monkeypatch):
    url = "sqlite:///" + (tmp_path / "workspace.db").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("CODEMEDIC_CLOUD", "0")
    root = Path(__file__).resolve().parents[1]
    app = AppTest.from_file(str(root / "streamlit_app.py"), default_timeout=20)
    app.secrets["DATABASE_URL"] = url
    app.run()
    assert not app.exception and not app.error
    app.radio[0].set_value("Create account").run()
    app.text_input[0].set_value("streamlit_test")
    for field in app.text_input[1:]:
        field.set_value("Isolated-test-123!")
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert not app.toggle[0].value
    app.chat_input[0].set_value("def f(x)\n    return x").run()
    assert not app.exception
    assert "def f(x):" in str(app.chat_message[1].markdown[0].value)
    app.radio(key="page").set_value("Code Quality").run()
    source = (root / "tests/shortest_path_input.txt").read_text(encoding="utf-8-sig")
    app.text_area(key="quality_source").set_value(source)
    next(b for b in app.button if "Generate quality" in b.label).click().run()
    assert not app.exception and not app.error
    report = app.session_state["quality_report"]
    assert "ways[v] = ways[u]" in report["analysis"]["repair"]["improved_code"]
    app.radio(key="page").set_value("History").run()
    app.button(key="report_1").click().run()
    assert not app.exception
    assert app.text_area(key="quality_source").value == source
    app.button(key="logout").click().run()
    assert not app.exception and app.text_input[0].label == "Username"
