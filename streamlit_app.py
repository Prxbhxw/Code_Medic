"""Run with: streamlit run streamlit_app.py"""

import ast
import json
import os
import time
import uuid
from pathlib import Path

import streamlit as st
from openai import (
    OpenAI,
    APIConnectionError,
    APITimeoutError,
    APIStatusError,
    RateLimitError,
)
from app.database import DATABASE_PATH
from app.main import SYSTEM, KNOWLEDGE, OFF_TOPIC, CODE_TERMS
from app.services.offline import chat_reply, review
from app.streamlit_store import Store

ROOT = Path(__file__).resolve().parent
st.set_page_config(
    page_title="CodeMedic AI",
    page_icon="🩺",
    layout="wide",
    initial_sidebar_state="expanded",
)


def setting(key, default=""):
    try:
        return str(st.secrets.get(key, os.getenv(key, default)))
    except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        return os.getenv(key, default)


@st.cache_resource(show_spinner=False)
def database(url):
    return Store(url)


st.markdown(
    """<style>
.stApp{background:radial-gradient(ellipse at 10% 90%,#2c355233,transparent 65%),#191d29}
[data-testid="stSidebar"]{background:#22283b;border-right:1px solid #3a415c}
.block-container{padding-top:2rem;padding-bottom:2rem;max-width:1600px}
h1,h2,h3{letter-spacing:-.6px}h1{font-size:2rem!important}
.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primary"]{background:linear-gradient(110deg,#b9adff,#9b8be4);border:1px solid #c8baff;color:#20213a}
[data-testid="stMetric"]{border:1px solid #424b68;border-radius:15px;padding:18px;background:#272e42}
[data-testid="stChatMessage"]{background:#2b3249;border-radius:16px;border:1px solid #414964}
.brand-label{font-size:27px;font-weight:750;letter-spacing:-.8px;color:#f6f2ff}
.brand-label span{color:#b9a7ff}.intro-copy{font-size:45px;line-height:1.15;font-weight:750;color:#eee9ff}
.subtle-copy{color:#aeb9d3;line-height:1.8;font-size:16px}
</style>""",
    unsafe_allow_html=True,
)

try:
    store = database(
        setting("DATABASE_URL").strip() or "sqlite:///" + DATABASE_PATH.as_posix()
    )
except Exception:
    st.error(
        "Could not connect to the account database. Check DATABASE_URL in your Streamlit secrets."
    )
    st.stop()


def authentication():
    st.markdown(
        '<div class="brand-label">&lt;/&gt; CodeMedic <span>AI</span></div>',
        unsafe_allow_html=True,
    )
    st.write("")
    intro, form_column = st.columns([1.15, 1], gap="large")
    with intro:
        st.markdown(
            '<p class="intro-copy">Less debugging.<br>More building.</p><p class="subtle-copy">Your debugging conversations, code checks, and quality reports in one personal workspace.</p>',
            unsafe_allow_html=True,
        )
        st.image(str(ROOT / "static/dashboard-art.svg"), width=310)
    with form_column:
        with st.container(border=True):
            mode = st.radio(
                "Account access",
                ["Log in", "Create account"],
                horizontal=True,
                label_visibility="collapsed",
            )
            st.subheader("Welcome back" if mode == "Log in" else "Create your account")
            with st.form("account_form", clear_on_submit=False):
                username = st.text_input(
                    "Username",
                    max_chars=32,
                    help="3–32 letters, numbers, or underscores.",
                )
                password = st.text_input("Password", type="password", max_chars=128)
                confirm = (
                    st.text_input("Confirm password", type="password", max_chars=128)
                    if mode == "Create account"
                    else None
                )
                submitted = st.form_submit_button(
                    mode, type="primary", use_container_width=True
                )
            if submitted:
                if mode == "Create account" and password != confirm:
                    st.error("Your passwords do not match.")
                else:
                    try:
                        with st.spinner("Opening your workspace…"):
                            token = (
                                store.register(username, password)
                                if mode == "Create account"
                                else store.login(username, password)
                            )
                        st.session_state.auth_token = token
                        st.rerun()
                    except (ValueError, RecursionError) as exc:
                        st.error(str(exc))
                    except Exception:
                        st.error("Could not open your account. Please try again.")
            st.caption(
                "Passwords are hashed. Your chats and reports belong to your account."
            )
            if mode == "Create account":
                st.caption(
                    "Choose a password of at least 8 characters. No email is required."
                )


user = store.user(st.session_state.get("auth_token"))
if not user:
    st.session_state.pop("auth_token", None)
    authentication()
    st.stop()

if "chat_id" not in st.session_state:
    st.session_state.chat_id = str(uuid.uuid4())


def ai_reply(prompt, history=None, system=SYSTEM):
    if not use_cloud:
        return chat_reply(prompt)
    config = dict(
        api_key=key_value,
        base_url="https://api.groq.com/openai/v1" if groq else None,
        model=setting("GROQ_MODEL", "openai/gpt-oss-120b")
        if groq
        else setting("OPENAI_MODEL", "gpt-4o-mini"),
    )
    try:
        with OpenAI(
            api_key=config["api_key"],
            base_url=config["base_url"],
            timeout=35,
            max_retries=0,
        ) as client:
            result = client.chat.completions.create(
                model=config["model"],
                messages=[
                    {"role": "system", "content": system},
                    *(history or [])[-20:],
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                max_tokens=2600,
            )
        return (
            result.choices[0].message.content or ""
        ).strip() or "Please provide a minimal code example and the full error."
    except (
        APIConnectionError,
        APITimeoutError,
        APIStatusError,
        RateLimitError,
        ValueError,
    ):
        st.session_state.cloud_failed = True
        return "Cloud unavailable. Processed locally.\n\n" + chat_reply(prompt)


if "next_page" in st.session_state:
    st.session_state.page = st.session_state.pop("next_page")

with st.sidebar:
    st.markdown("### 🩺 CodeMedic AI")
    st.caption("Signed in as " + user["username"])
    if st.button("Log out", key="logout", use_container_width=True):
        store.logout(st.session_state.auth_token)
        st.session_state.clear()
        st.rerun()
    groq = setting("GROQ_API_KEY").strip()
    key_value = groq or setting("OPENAI_API_KEY").strip()
    available = bool(key_value) and setting("CODEMEDIC_CLOUD") == "1"
    if st.session_state.pop("cloud_failed", False):
        st.session_state.cloud_chat = False
    use_cloud = (
        st.toggle(
            "Use cloud API for chat",
            key="cloud_chat",
            disabled=not available,
            help="When enabled, your message and recent chat history go to the configured provider.",
        )
        and available
    )
    st.caption("Cloud chat enabled" if use_cloud else "Local · API off")
    page = st.radio(
        "Workspace",
        [
            "Python Debugger",
            "Syntax Checker",
            "Code Quality",
            "History",
            "Knowledge Base",
        ],
        key="page",
    )
    st.divider()
    if st.button("＋ New conversation", use_container_width=True):
        st.session_state.chat_id = str(uuid.uuid4())
        # A separate destination is applied before the radio renders on the next run.
        st.session_state.next_page = "Python Debugger"
        st.rerun()
    st.caption(
        "Use the arrow at the top to collapse this sidebar. Code editors can be resized vertically."
    )
    if not setting("DATABASE_URL"):
        st.caption(
            "Local SQLite storage. Set DATABASE_URL for persistent cloud accounts and history."
        )


def show_evidence(analysis):
    # Serialize data separately from trusted renderer code. A source snippet
    # containing a closing script tag must stay inert in the iframe.
    payload = json.dumps(
        {"repair": analysis["repair"], "total_issues": analysis["total_issues"]}
    ).replace("<", "\\u003c")
    css = (ROOT / "static/evidence.css").read_text(encoding="utf8")
    script = (ROOT / "static/evidence.js").read_text(encoding="utf8")
    html = f"""<!doctype html><meta charset="utf-8"><style>
    * {{box-sizing:border-box}} body {{margin:0;font-family:system-ui,sans-serif}} {css}
    </style><section id="repairEvidence"></section>
    <script type="application/json" id="data">{payload}</script>
    <script>{script}
    renderEvidence(JSON.parse(document.getElementById('data').textContent));</script>"""
    if hasattr(st, "iframe"):
        st.iframe(html, height=820)
    else:
        from streamlit.components.v1 import html as embed

        embed(html, height=820, scrolling=True)


def show_report(analysis, report_id=None):
    st.subheader("Your code quality report")
    st.caption(
        f"Report #{report_id}"
        if report_id
        else "Static analysis · Your code was not executed"
    )
    columns = st.columns(4)
    columns[0].metric(
        "Quality score",
        f"{analysis['quality_score']}/100",
        analysis["quality_grade"],
        delta_color="off",
    )
    columns[1].metric("Maintainability", analysis["maintainability_index"])
    columns[2].metric(
        "Complexity", analysis["complexity_metrics"].get("cyclomatic_complexity", 1)
    )
    columns[3].metric("Detected issues", analysis["total_issues"])
    if analysis.get("repair"):
        show_evidence(analysis)
        st.download_button(
            "Download proposed Python",
            analysis["repair"]["improved_code"],
            file_name="repaired.py",
        )
    with st.expander("Score breakdown and complexity estimates"):
        st.json(
            {
                "scoring_breakdown": analysis["scoring_breakdown"],
                "complexity_metrics": analysis["complexity_metrics"],
            }
        )
        st.caption(
            "Time and space complexity are heuristic estimates, not measured runtime benchmarks."
        )
    st.download_button(
        "Download quality report",
        json.dumps(analysis, indent=2),
        file_name=f"codemedic-quality-{report_id or 'report'}.json",
        mime="application/json",
        use_container_width=True,
    )
    severity = st.selectbox(
        "Filter issues",
        ["All", "Critical", "High", "Medium", "Low"],
        key="severity_filter",
    )
    issues = [
        item
        for item in analysis["detected_issues"]
        if severity == "All" or item["severity"] == severity
    ]
    if not issues:
        st.success("No issues found for this filter.")
    for i, issue in enumerate(issues):
        with st.expander(
            f"{issue['severity']} · Line {issue.get('line', '—')} · {issue['title']}",
            expanded=i < 3,
        ):
            st.write(issue.get("explanation", ""))
            st.write("**Why it matters:**", issue.get("why_problem", ""))
            st.write("**Suggested fix:**", issue.get("suggested_improvement", ""))
    recommendations = analysis.get("ai_recommendations") or [
        issue.get("suggested_improvement", "")
        for issue in analysis["detected_issues"][:4]
    ]
    if recommendations:
        st.subheader("Suggested improvements")
        for recommendation in recommendations:
            st.markdown("- " + recommendation)


st.title(page)
if page == "Python Debugger":
    history = store.history(user["id"], st.session_state.chat_id)
    if not history:
        st.caption(
            "Paste your code or an error message. Get a diagnosis, a focused fix, and verification steps."
        )
    for message in history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    with st.expander("Attach a source file (optional)"):
        attachment = st.file_uploader(
            "Source file",
            type=["py", "js", "ts", "java", "cpp", "c", "sql", "txt", "html", "css"],
            key="chat_file",
        )
    if prompt := st.chat_input(
        "Ask a coding question or paste your code…", max_chars=20000
    ):
        if attachment:
            if attachment.size > 50000:
                st.error("Use a source file smaller than 50 KB.")
                st.stop()
            prompt += (
                "\n\nAttached source:\n```\n"
                + attachment.getvalue().decode("utf-8", errors="replace")
                + "\n```"
            )
        with st.chat_message("user"):
            st.markdown(prompt)
        try:
            start = time.perf_counter()
            with st.spinner("Diagnosing your code…"):
                reply = (
                    "I specialize in software debugging and code repair. Please ask me about code, errors, or programming issues."
                    if OFF_TOPIC.search(prompt) and not CODE_TERMS.search(prompt)
                    else ai_reply(
                        prompt,
                        [{"role": m["role"], "content": m["content"]} for m in history],
                    )
                )
                store.save_exchange(
                    user["id"],
                    st.session_state.chat_id,
                    prompt,
                    reply,
                    round((time.perf_counter() - start) * 1000),
                )
            st.rerun()
        except (ValueError, RecursionError) as exc:
            st.error(str(exc))

elif page == "Syntax Checker":
    st.caption(
        "Python syntax checks run without executing your code. No API key is required."
    )
    source = st.text_area(
        "Python code",
        height=330,
        key="syntax_source",
        placeholder="def example():\n    return 42",
    )
    if st.button("Check syntax", type="primary", use_container_width=True):
        if not source.strip():
            st.warning("Paste Python code first.")
        else:
            st.session_state.syntax_checks = (
                st.session_state.get("syntax_checks", 0) + 1
            )
            try:
                ast.parse(source)
                st.success(
                    "Valid Python syntax. Runtime correctness still needs testing."
                )
            except SyntaxError as exc:
                st.error(f"{exc.msg} · Line {exc.lineno}, column {exc.offset}")
                if exc.text:
                    st.code(
                        exc.text.rstrip()
                        + "\n"
                        + " " * max(0, (exc.offset or 1) - 1)
                        + "^",
                        language="text",
                    )

elif page == "Code Quality":
    st.caption(
        "Python quality reports include a score, complexity, style, security findings, and suggested fixes. No API key is required."
    )
    generate = st.button(
        "✦ Generate quality report", type="primary", use_container_width=True
    )
    if "load_source" in st.session_state:
        st.session_state.quality_source = st.session_state.pop("load_source")
    source = st.text_area(
        "Python code to analyze",
        height=330,
        key="quality_source",
        placeholder="Paste your Python code here…",
    )
    if generate:
        if not source.strip():
            st.warning("Paste Python code before generating a report.")
        elif len(source) > 100000:
            st.error("Please limit the source to 100,000 characters.")
        else:
            try:
                with st.spinner("Checking quality, complexity, and security…"):
                    analysis = review(source)
                    report_id = store.save_report(user["id"], source, analysis)
                    st.session_state.quality_report = {
                        "id": report_id,
                        "analysis": analysis,
                        "source": source,
                    }
                st.success(
                    f"Report #{report_id} saved · {analysis['quality_score']}/100 · {analysis['quality_grade']}"
                )
            except (ValueError, RecursionError) as exc:
                st.error(str(exc))
    if report := st.session_state.get("quality_report"):
        show_report(report["analysis"], report["id"])

elif page == "History":
    chats_tab, reports_tab = st.tabs(["Conversations", "Quality reports"])
    with chats_tab:
        chats = store.list_chats(user["id"])
        if not chats:
            st.info("Your saved conversations will appear here.")
        for chat in chats:
            with st.expander(chat["title"]):
                for message in store.history(user["id"], chat["session_id"]):
                    with st.chat_message(message["role"]):
                        st.markdown(message["content"])
                if st.button(
                    "Continue conversation", key="continue_" + chat["session_id"]
                ):
                    st.session_state.chat_id = chat["session_id"]
                    st.session_state.next_page = "Python Debugger"
                    st.rerun()
    with reports_tab:
        saved = store.list_reports(user["id"])
        if not saved:
            st.info("Generate your first report in Code Quality.")
        for report in saved:
            if st.button(
                f"Open report #{report['id']} · {report['quality_score']}/100 · {str(report['created_at'])[:10]}",
                key=f"report_{report['id']}",
                use_container_width=True,
            ):
                st.session_state.quality_report = store.report(user["id"], report["id"])
                st.session_state.load_source = st.session_state.quality_report["source"]
                st.session_state.next_page = "Code Quality"
                st.rerun()

else:
    st.markdown(KNOWLEDGE)
