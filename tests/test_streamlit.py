from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest
from app.streamlit_store import Store
from app.services.code_quality import analyze_code_quality

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = 'Test-only-streamlit-password!'


def test_store_account_isolation(tmp_path):
    store = Store('sqlite:///' + (tmp_path / 'streamlit.db').as_posix())
    token = store.register('Alice', PASSWORD)
    alice = store.user(token)
    bob = store.user(store.register('bob', PASSWORD))
    assert store.user(store.login('ALICE', PASSWORD))['id'] == alice['id']
    with pytest.raises(ValueError):
        store.login('alice', 'wrong-password')
    with pytest.raises(ValueError):
        store.register('ALICE', PASSWORD)
    store.save_exchange(alice['id'], 'chat-one', 'Question', 'Answer', 15)
    assert len(store.history(alice['id'], 'chat-one')) == 2
    assert store.list_chats(bob['id']) == []
    with pytest.raises(ValueError):
        store.history(bob['id'], 'chat-one')
    with pytest.raises(ValueError):
        store.save_exchange(bob['id'], 'chat-one', 'Question', 'Answer', 15)
    analysis = analyze_code_quality('print(1)\n')
    report_id = store.save_report(alice['id'], 'print(1)\n', analysis)
    assert store.report(alice['id'], report_id)['analysis']['quality_score'] == analysis['quality_score']
    assert store.list_reports(bob['id']) == []
    with pytest.raises(ValueError):
        store.report(bob['id'], report_id)
    store.logout(token)
    assert store.user(token) is None
    store.engine.dispose()


def test_streamlit_login_quality_syntax_and_logout(tmp_path):
    at = AppTest.from_file(str(ROOT / 'streamlit_app.py'), default_timeout=20)
    at.secrets['DATABASE_URL'] = 'sqlite:///' + (tmp_path / 'ui.db').as_posix()
    at.run()
    assert not at.exception
    at.radio[0].set_value('Create account').run()
    at.text_input[0].set_value('ui_tester')
    at.text_input[1].set_value(PASSWORD)
    at.text_input[2].set_value(PASSWORD)
    next(button for button in at.button if button.label == 'Create account').click().run()
    assert not at.exception
    assert at.title[0].value == 'AI Debugger'
    at.radio[0].set_value('Code Quality').run()
    at.text_area[0].set_value('def bad_function(cache=[]):\n    eval("1 + 1")\n    return cache\n')
    next(button for button in at.button if 'Generate quality report' in button.label).click().run()
    assert not at.exception
    assert any(metric.label == 'Quality score' for metric in at.metric)
    assert any('Report #1 saved' in message.value for message in at.success)
    assert any(metric.label == 'Detected issues' and int(metric.value) > 0 for metric in at.metric)
    at.radio[0].set_value('Syntax Checker').run()
    at.text_area[0].set_value('def broken(')
    next(button for button in at.button if button.label == 'Check syntax').click().run()
    assert not at.exception
    assert any('Line 1' in message.value for message in at.error)
    at.radio[0].set_value('History').run()
    next(button for button in at.button if button.label.startswith('Open report #1')).click().run()
    assert not at.exception
    assert at.title[0].value == 'Code Quality'
    at.button(key='logout').click().run()
    assert not at.exception
    assert not at.title
    assert at.text_input[0].label == 'Username'


def test_streamlit_reuses_local_accounts(tmp_path):
    from app import main, auth
    from app.services.code_quality import init_quality_db
    main.init_db()
    auth.init_auth_db()
    init_quality_db()
    with auth.connect() as con:
        con.execute('INSERT INTO users(username,password_hash,created_at) VALUES (?,?,0)',
                    ('legacy_user', auth.hash_password(PASSWORD)))
    store = Store('sqlite:///' + main.DB.as_posix())
    token = store.login('legacy_user', PASSWORD)
    assert store.user(token)['username'] == 'legacy_user'
    store.engine.dispose()
