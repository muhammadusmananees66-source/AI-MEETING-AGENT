"""
AI Meeting Assistant -- Streamlit client.

Talks to the FastAPI backend over HTTP only (see api_client.py). No business
logic lives here: every number shown comes from a real API response, and
if the backend hasn't produced a value yet, the UI says so explicitly
rather than inventing one.
"""

import time

import streamlit as st

import api_client
from api_client import APIError

st.set_page_config(page_title="AI Meeting Assistant", page_icon="\U0001F3A4", layout="wide")

POLL_INTERVAL_SECONDS = 3
POLL_TIMEOUT_SECONDS = 120


# --- Session state ----------------------------------------------------

def _init_state():
    st.session_state.setdefault("token", None)
    st.session_state.setdefault("user", None)


_init_state()


def _logout():
    st.session_state["token"] = None
    st.session_state["user"] = None


# --- Auth screens -----------------------------------------------------

def render_login():
    st.title("\U0001F3A4 AI Meeting Assistant")
    tab_login, tab_register = st.tabs(["Log in", "Register"])

    with tab_login:
        with st.form("login_form"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Log in", type="primary")
        if submitted:
            try:
                tokens = api_client.login(email, password)
                st.session_state["token"] = tokens["access_token"]
                st.session_state["user"] = api_client.get_current_user(tokens["access_token"])
                st.rerun()
            except APIError as e:
                st.error(f"Login failed: {e.detail}")
            except requests_connection_hint() as e:
                st.error(str(e))

    with tab_register:
        with st.form("register_form"):
            full_name = st.text_input("Full name")
            org_name = st.text_input("Organization name")
            reg_email = st.text_input("Email", key="reg_email")
            reg_password = st.text_input("Password", type="password", key="reg_password")
            reg_submitted = st.form_submit_button("Create account", type="primary")
        if reg_submitted:
            try:
                api_client.register(reg_email, reg_password, full_name, org_name)
                st.success("Account created. Switch to the Log in tab.")
            except APIError as e:
                st.error(f"Registration failed: {e.detail}")


def requests_connection_hint():
    """Lazily imports requests.ConnectionError so a dead backend shows a
    clear message instead of an unhandled traceback in the Streamlit UI."""
    import requests

    return requests.exceptions.ConnectionError


# --- Dashboard ----------------------------------------------------------

def render_dashboard(token: str):
    st.header("Dashboard")

    try:
        overview = api_client.get_analytics_overview(token)
    except APIError as e:
        st.error(f"Could not load analytics: {e.detail}")
        return

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total meetings", overview.get("total_meetings", 0))
    col2.metric("Completed", overview.get("completed_meetings", 0))
    col3.metric("Decisions captured", overview.get("total_decisions", 0))
    col4.metric("Action items", overview.get("total_action_items", 0))

    by_status = overview.get("meetings_by_status") or {}
    if by_status:
        st.subheader("Meetings by status")
        st.bar_chart(by_status)
    else:
        st.info("No production data available yet -- upload a meeting to populate this dashboard.")

    recurring_risks = overview.get("recurring_risks") or []
    if recurring_risks:
        st.subheader("Recurring risks")
        for risk in recurring_risks:
            st.write(f"- {risk}")

    not_yet_available = overview.get("not_yet_available") or []
    if not_yet_available:
        st.caption("Not yet available from the backend: " + ", ".join(not_yet_available))


# --- Upload -------------------------------------------------------------

def render_upload(token: str):
    st.header("Upload a meeting")
    title = st.text_input("Meeting title")
    audio_file = st.file_uploader("Audio file", type=["mp3", "wav", "m4a", "mp4"])

    if st.button("Upload", type="primary", disabled=not (title and audio_file)):
        try:
            result = api_client.upload_meeting(
                token,
                title=title,
                filename=audio_file.name,
                file_bytes=audio_file.getvalue(),
                content_type=audio_file.type or "audio/mpeg",
            )
        except APIError as e:
            st.error(f"Upload failed: {e.detail}")
            return

        st.success(f"Meeting uploaded ✓  meeting_id: {result['id']}")
        st.session_state["last_uploaded_id"] = result["id"]
        _poll_processing(token, result["id"])


def _poll_processing(token: str, meeting_id: str):
    """Polls the real GET /meetings/{id} endpoint and reflects actual
    backend status -- never a UI-only simulated progress bar."""
    status_box = st.empty()
    start = time.time()
    while time.time() - start < POLL_TIMEOUT_SECONDS:
        try:
            meeting = api_client.get_meeting(token, meeting_id)
        except APIError as e:
            status_box.error(f"Could not fetch status: {e.detail}")
            return
        current_status = meeting["status"]
        status_box.info(f"Status: **{current_status}**")
        if current_status in ("completed", "failed"):
            break
        time.sleep(POLL_INTERVAL_SECONDS)

    if meeting["status"] == "completed":
        status_box.success("Processing complete — view it under Meetings.")
    elif meeting["status"] == "failed":
        status_box.error(f"Processing failed: {meeting.get('failure_reason') or 'unknown reason'}")
    else:
        status_box.warning(
            f"Still {meeting['status']} after {POLL_TIMEOUT_SECONDS}s — check back under Meetings later."
        )


# --- Meeting list + detail ---------------------------------------------

def render_meetings(token: str):
    st.header("Meetings")
    try:
        meetings = api_client.list_meetings(token)
    except APIError as e:
        st.error(f"Could not load meetings: {e.detail}")
        return

    if not meetings:
        st.info("No meetings yet — use Upload to add one.")
        return

    titles = {f"{m['title']}  ({m['status']})  —  {m['id'][:8]}": m["id"] for m in meetings}
    selected_label = st.selectbox("Select a meeting", list(titles.keys()))
    if not selected_label:
        return

    meeting_id = titles[selected_label]
    try:
        detail = api_client.get_meeting(token, meeting_id)
    except APIError as e:
        st.error(f"Could not load meeting detail: {e.detail}")
        return

    st.subheader(detail["title"])
    st.caption(f"Status: {detail['status']}  |  Created: {detail.get('created_at', 'unknown')}")

    if detail["status"] == "failed":
        st.error(f"Processing failed: {detail.get('failure_reason') or 'unknown reason'}")

    tabs = st.tabs(["Summary", "Transcript", "Decisions & Actions", "Risks"])

    with tabs[0]:
        summary = detail.get("executive_summary")
        st.write(summary if summary else "_No summary available yet._")

    with tabs[1]:
        transcript = detail.get("transcript_text")
        if transcript:
            st.text_area("Transcript", transcript, height=300, label_visibility="collapsed")
        else:
            st.write("_No transcript available yet._")

    with tabs[2]:
        intelligence = detail.get("intelligence") or {}
        decisions = intelligence.get("decisions") or []
        action_items = intelligence.get("action_items") or []

        st.write("**Decisions**")
        if decisions:
            for d in decisions:
                st.write(f"- {d}")
        else:
            st.caption("None captured.")

        st.write("**Action items**")
        if action_items:
            for item in action_items:
                owner = item.get("owner") or "_unassigned_"
                due = item.get("due_date") or "_no deadline_"
                st.write(f"- {item.get('description', '')} — owner: {owner}, due: {due}")
        else:
            st.caption("None captured.")

    with tabs[3]:
        intelligence = detail.get("intelligence") or {}
        risks = intelligence.get("risks") or []
        open_questions = intelligence.get("open_questions") or []

        st.write("**Risks / blockers**")
        if risks:
            for r in risks:
                st.write(f"- {r}")
        else:
            st.caption("None captured.")

        st.write("**Open questions**")
        if open_questions:
            for q in open_questions:
                st.write(f"- {q}")
        else:
            st.caption("None captured.")


# --- System health ----------------------------------------------------

def render_system_health():
    st.header("System health")
    st.caption("Reflects the backend's own /health and /ready checks — not inferred from env vars alone.")

    try:
        live = api_client.check_health()
        st.success(f"API process: {live.get('status', 'unknown')}")
    except Exception as e:
        st.error(f"API process unreachable: {e}")
        return

    ready = api_client.check_ready()
    overall = ready.get("status", "unknown")
    (st.success if overall == "ready" else st.warning)(f"Readiness: {overall}")

    for key, value in ready.items():
        if key == "status":
            continue
        st.write(f"- **{key}**: {value}")


# --- Layout -------------------------------------------------------------

def render_app():
    with st.sidebar:
        st.title("AI Meeting Assistant")
        if st.session_state["user"]:
            st.caption(f"Signed in as {st.session_state['user']['email']}")
            page = st.radio("Navigate", ["Dashboard", "Upload", "Meetings", "System Health"])
            if st.button("Log out"):
                _logout()
                st.rerun()
        else:
            page = None

    if not st.session_state["token"]:
        render_login()
        return

    token = st.session_state["token"]
    if page == "Dashboard":
        render_dashboard(token)
    elif page == "Upload":
        render_upload(token)
    elif page == "Meetings":
        render_meetings(token)
    elif page == "System Health":
        render_system_health()


render_app()
