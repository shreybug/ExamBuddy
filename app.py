import base64
from dataclasses import replace
import os
import tempfile
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types
import streamlit as st

from auth_component import mount_auth_bridge
from auth_service import (
    DEFAULT_SUBJECT,
    UserSession,
    create_guest_session,
    deserialize_guest_workspace,
    empty_subject_record,
    format_auth_error,
    has_meaningful_guest_data,
    normalize_checklist,
    serialize_workspace_for_guest,
    user_from_auth_payload,
)
from firebase_config import get_firebase_config
from persistence import CloudPersistenceError, FirestoreRestClient

# 1. Load environment variables & Streamlit secrets
load_dotenv()

api_key = None
try:
    if "GEMINI_API_KEY" in st.secrets:
        api_key = st.secrets["GEMINI_API_KEY"]
    elif "GOOGLE_API_KEY" in st.secrets:
        api_key = st.secrets["GOOGLE_API_KEY"]
except Exception:
    pass

if not api_key:
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")

firebase_config = get_firebase_config()
firestore_client = FirestoreRestClient(project_id=firebase_config.get("projectId", ""))

# 2. Page Configuration
st.set_page_config(
    page_title="ExamBuddy",
    page_icon="logo.png" if os.path.exists("logo.png") else None,
    layout="wide",
    initial_sidebar_state="expanded",
)


def get_base64_image(image_path: str):
    if os.path.exists(image_path):
        with open(image_path, "rb") as img_file:
            return base64.b64encode(img_file.read()).decode()
    return None


SUPPORTED_FILE_TYPES = ["pdf", "png", "jpg", "jpeg"]
bg_base64 = get_base64_image("background.png") or get_base64_image("background.jpg")

# 3. Custom CSS
st.markdown(
    """
<style>
    /* Global Matte Black Background */
    .stApp {
        background-color: #28282B !important;
        color: #FFFFFF !important;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
        font-size: 1.15rem !important;
    }

    [data-testid="stSidebar"] {
        background-color: rgba(32, 32, 35, 0.95) !important;
        backdrop-filter: blur(10px);
        border-right: 2px solid #38383D !important;
    }

    /* Top Navigation Bar */
    .top-navbar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 10px 18px;
        margin-bottom: 18px;
        background: rgba(32, 32, 35, 0.88);
        backdrop-filter: blur(10px);
        border: 1.5px solid #4B5563;
        border-radius: 14px;
        transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }
    .nav-brand {
        display: flex;
        align-items: center;
        gap: 10px;
        font-size: 1.35rem;
        font-weight: 800;
        color: #FFFFFF;
        letter-spacing: -0.3px;
    }

    /* Extra-Large Selected Subject Header */
    .subject-title {
        color: #FFFFFF !important;
        font-size: 3.2rem !important;
        font-weight: 850 !important;
        letter-spacing: -1px;
        margin-bottom: 0px !important;
        line-height: 1.1 !important;
        border-left: 6px solid #FF5722;
        padding-left: 14px;
    }

    /* General Typography */
    h1 {
        color: #FFFFFF !important;
        font-size: 2.5rem !important;
        font-weight: 800 !important;
    }
    h2 {
        color: #FFFFFF !important;
        font-size: 2.1rem !important;
        font-weight: 750 !important;
    }
    h3 {
        color: #FFE0B2 !important;
        font-size: 1.65rem !important;
        font-weight: 700 !important;
    }
    h4 {
        color: #FF8A65 !important;
        font-size: 1.35rem !important;
        font-weight: 650 !important;
    }
    p, span, label, li {
        font-size: 1.12rem !important;
        line-height: 1.6 !important;
    }
    .stCaption, [data-testid="stCaptionContainer"] p {
        font-size: 0.98rem !important;
        color: #FFE0B2 !important;
    }

    /* Glassmorphic Login Card */
    .login-card-header {
        margin-bottom: 16px;
    }

    /* Migration Banner */
    .migration-banner {
        background: rgba(255, 112, 67, 0.14);
        border: 1.5px solid #FF7043;
        border-radius: 12px;
        padding: 14px 18px;
        margin-bottom: 14px;
    }

    /* Interactive Workspace Cards */
    .interactive-card {
        background-color: rgba(50, 50, 54, 0.85);
        backdrop-filter: blur(8px);
        border: 2px solid #4B5563;
        border-radius: 14px;
        padding: 20px 24px;
        margin-bottom: 18px;
        transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }
    .interactive-card:hover,
    .interactive-card:focus-within {
        border-color: #9CA3AF;
        box-shadow: 0 4px 20px rgba(156, 163, 175, 0.2);
    }

    /* Status Badges */
    .status-badge-active {
        display: inline-block;
        padding: 6px 14px;
        border-radius: 20px;
        background-color: rgba(156, 163, 175, 0.2);
        color: #F3F4F6;
        border: 1.5px solid #9CA3AF;
        font-size: 0.95rem !important;
        font-weight: 700;
    }

    .status-badge-inactive {
        display: inline-block;
        padding: 6px 14px;
        border-radius: 20px;
        background-color: rgba(255, 255, 255, 0.08);
        color: #BDBDBD;
        border: 1.5px solid #4B5563;
        font-size: 0.95rem !important;
        font-weight: 600;
        transition: border-color 0.2s ease, color 0.2s ease;
    }
    .status-badge-inactive:hover,
    .status-badge-inactive:focus-visible {
        border-color: #9CA3AF;
        color: #E5E7EB;
    }

    /* Streamlit Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 12px;
        background-color: rgba(32, 32, 35, 0.85);
        backdrop-filter: blur(6px);
        padding: 10px;
        border-radius: 12px;
        border: 1.5px solid #4B5563;
        transition: border-color 0.2s ease;
    }
    .stTabs [data-baseweb="tab"],
    .stTabs [data-testid="stTab"] {
        border-radius: 8px !important;
        color: #FFE0B2 !important;
        padding: 8px 18px !important;
        font-size: 1.1rem !important;
        font-weight: 700;
        transition: background-color 0.2s ease, color 0.2s ease, box-shadow 0.2s ease;
    }
    .stTabs [data-baseweb="tab"]:focus-visible,
    .stTabs [data-testid="stTab"]:focus-visible {
        outline: 2px solid #9CA3AF !important;
        outline-offset: 2px;
    }
    .stTabs [aria-selected="true"] {
        background-color: #9CA3AF !important;
        color: #111827 !important;
        border: 1px solid #9CA3AF !important;
        box-shadow: 0 0 12px rgba(156, 163, 175, 0.35);
    }
    .stTabs [aria-selected="true"] p,
    .stTabs [aria-selected="true"] span {
        color: #111827 !important;
    }
    .stTabs [data-baseweb="tab-highlight"],
    .stTabs .react-aria-SelectionIndicator,
    .stTabs [data-testid="stTab"] .react-aria-SelectionIndicator {
        background-color: #9CA3AF !important;
        background: #9CA3AF !important;
    }

    /* Bordered Action & Download Buttons */
    .stButton>button,
    .stDownloadButton>button {
        background: rgba(52, 52, 56, 0.9) !important;
        color: #FFFFFF !important;
        border: 1.5px solid #4B5563 !important;
        border-radius: 10px !important;
        padding: 0.6rem 1.2rem !important;
        font-size: 1.08rem !important;
        font-weight: 650 !important;
        transition: border-color 0.2s ease, background-color 0.2s ease, box-shadow 0.2s ease, color 0.2s ease;
    }
    .stButton>button:hover,
    .stDownloadButton>button:hover {
        background: rgba(75, 85, 99, 0.45) !important;
        border-color: #9CA3AF !important;
        color: #FFFFFF !important;
        box-shadow: 0 0 14px rgba(156, 163, 175, 0.25) !important;
    }
    .stButton>button:focus,
    .stButton>button:focus-visible,
    .stDownloadButton>button:focus,
    .stDownloadButton>button:focus-visible {
        border-color: #9CA3AF !important;
        box-shadow: 0 0 0 2px rgba(156, 163, 175, 0.35) !important;
        outline: none !important;
    }

    /* Text Inputs, Selectboxes & Sidebar Containers */
    .stTextInput>div>div>input,
    .stSelectbox>div>div,
    [data-testid="stFileUploaderDropzone"],
    [data-testid="stExpander"] details {
        background-color: rgba(31, 31, 34, 0.9) !important;
        border: 1.5px solid #4B5563 !important;
        color: #FFFFFF !important;
        border-radius: 10px !important;
        transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }
    .stTextInput>div>div>input,
    .stSelectbox>div>div {
        font-size: 1.1rem !important;
        padding: 10px !important;
    }
    .stTextInput>div>div>input:hover,
    .stSelectbox>div>div:hover,
    [data-testid="stFileUploaderDropzone"]:hover,
    [data-testid="stExpander"] details:hover,
    .stTextInput>div>div>input:focus,
    .stTextInput>div>div>input:focus-visible,
    .stSelectbox>div>div:focus-within,
    [data-testid="stFileUploaderDropzone"]:focus-within,
    [data-testid="stExpander"] details:focus-within {
        border-color: #9CA3AF !important;
        box-shadow: 0 0 10px rgba(156, 163, 175, 0.25) !important;
        outline: none !important;
    }

    /* Chat Messages */
    [data-testid="stChatMessage"] {
        background-color: rgba(49, 49, 54, 0.88) !important;
        backdrop-filter: blur(8px);
        border: 1.5px solid #4B5563 !important;
        border-radius: 14px !important;
        padding: 16px !important;
        margin-bottom: 16px !important;
        font-size: 1.15rem !important;
        transition: border-color 0.2s ease;
    }

    /* Chat Input Terminal */
    [data-testid="stChatInput"],
    [data-testid="stChatInput"] > div {
        background-color: rgba(30, 30, 33, 0.95) !important;
        backdrop-filter: blur(10px);
        border: 1.5px solid #4B5563 !important;
        border-radius: 12px !important;
        box-shadow: none !important;
        transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }
    [data-testid="stChatInput"]:hover,
    [data-testid="stChatInput"]:focus-within,
    [data-testid="stChatInput"] > div:hover,
    [data-testid="stChatInput"] > div:focus-within {
        border-color: #9CA3AF !important;
        box-shadow: 0 0 12px rgba(156, 163, 175, 0.28) !important;
    }
    [data-testid="stChatInput"] textarea {
        font-size: 1.15rem !important;
        color: #FFFFFF !important;
    }
    [data-testid="stChatInput"] textarea:focus,
    [data-testid="stChatInput"] textarea:focus-visible {
        outline: none !important;
    }
</style>
""",
    unsafe_allow_html=True,
)


# 4. Session State Initialization & Persistence Helpers
def _init_session_defaults() -> None:
    defaults = {
        "user_session": None,
        "subjects": {},
        "current_subject": None,
        "last_action_nonce": 0,
        "guest_sync_version": 0,
        "clear_guest_nonce": 0,
        "pending_signout_nonce": 0,
        "pending_guest_migration": None,
        "persistence_error": None,
        "auth_notice": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


_init_session_defaults()


def _sync_checklist_widget_keys(subjects: dict) -> None:
    """Sync Streamlit checkbox widget keys from loaded subject checklist state."""
    for subj_name, subj_data in subjects.items():
        checklist = normalize_checklist(subj_data.get("checklist"))
        for chk_key, checked in checklist.items():
            st.session_state[f"{chk_key}_{subj_name}"] = bool(checked)


def _clear_workspace_session_state() -> None:
    """Reset active user & workspace data in st.session_state on sign-out."""
    st.session_state.user_session = None
    st.session_state.subjects = {}
    st.session_state.current_subject = None
    st.session_state.pending_guest_migration = None
    st.session_state.persistence_error = None
    st.session_state.guest_sync_version = 0


def _activate_google_session(user: UserSession) -> None:
    """Activate a signed-in Google session and load data strictly from users/{uid}/..."""
    st.session_state.user_session = user
    st.session_state.persistence_error = None
    try:
        subjects, current_subject = firestore_client.load_workspace(user)
    except CloudPersistenceError as exc:
        st.session_state.persistence_error = str(exc)
        subjects = {DEFAULT_SUBJECT: empty_subject_record(DEFAULT_SUBJECT)}
        current_subject = DEFAULT_SUBJECT

    st.session_state.subjects = subjects
    st.session_state.current_subject = current_subject
    _sync_checklist_widget_keys(subjects)


def _activate_guest_session(guest_workspace: dict | None) -> None:
    """Activate temporary local Guest Mode without touching Cloud Firestore."""
    st.session_state.user_session = create_guest_session()
    st.session_state.persistence_error = None
    st.session_state.pending_guest_migration = None
    subjects, current_subject = deserialize_guest_workspace(guest_workspace)
    st.session_state.subjects = subjects
    st.session_state.current_subject = current_subject
    st.session_state.guest_sync_version = max(1, st.session_state.guest_sync_version + 1)
    _sync_checklist_widget_keys(subjects)


def _persist_subject_state(user: UserSession, subject_name: str) -> None:
    """Persist subject data either to Cloud Firestore (Gmail) or guest localStorage (Guest)."""
    if user.is_guest:
        st.session_state.guest_sync_version += 1
        return

    try:
        firestore_client.save_subject(user, subject_name, st.session_state.subjects[subject_name])
        st.session_state.persistence_error = None
    except CloudPersistenceError as exc:
        st.session_state.persistence_error = str(exc)


def _persist_current_subject_preference(user: UserSession, current_subject: str) -> None:
    """Persist selected subject setting to Cloud Firestore or guest localStorage."""
    if user.is_guest:
        st.session_state.guest_sync_version += 1
        return

    try:
        firestore_client.save_settings(user, current_subject)
        st.session_state.persistence_error = None
    except CloudPersistenceError as exc:
        st.session_state.persistence_error = str(exc)


def _handle_bridge_events(bridge_result) -> None:
    """Process one-shot auth actions and automatic session restoration safely."""
    if bridge_result is None:
        return

    action = getattr(bridge_result, "action", None)
    auth_state = getattr(bridge_result, "auth", None)
    active_user: UserSession | None = st.session_state.user_session

    if isinstance(action, dict):
        nonce = int(action.get("nonce") or 0)
        if nonce > st.session_state.last_action_nonce:
            st.session_state.last_action_nonce = nonce
            action_type = action.get("type")

            if action_type == "google_login":
                user_payload = dict(action.get("user") or {})
                user_payload["isAuthenticated"] = True
                user_payload["isGuest"] = False
                new_user = user_from_auth_payload(user_payload)
                if new_user is not None:
                    st.session_state.pending_guest_migration = None
                    st.session_state.clear_guest_nonce += 1
                    _activate_google_session(new_user)
                    st.rerun()

            elif action_type == "guest_login":
                _activate_guest_session(action.get("guestWorkspace"))
                st.rerun()

            elif action_type == "guest_upgrade":
                user_payload = dict(action.get("user") or {})
                user_payload["isAuthenticated"] = True
                user_payload["isGuest"] = False
                new_user = user_from_auth_payload(user_payload)
                guest_ws = action.get("guestWorkspace")
                if new_user is not None:
                    _activate_google_session(new_user)
                    if has_meaningful_guest_data(guest_ws):
                        st.session_state.pending_guest_migration = guest_ws
                    else:
                        st.session_state.clear_guest_nonce += 1
                    st.rerun()

            elif action_type == "signout":
                _clear_workspace_session_state()
                st.rerun()

            elif action_type == "auth_error":
                st.session_state.auth_notice = format_auth_error(
                    action.get("errorCode"),
                    action.get("errorMessage"),
                )

    if isinstance(auth_state, dict) and auth_state.get("ready"):
        # Automatic session restoration on page refresh
        if active_user is None and auth_state.get("isAuthenticated"):
            restored_user = user_from_auth_payload(auth_state)
            if restored_user is not None:
                if restored_user.is_guest:
                    _activate_guest_session(auth_state.get("guestWorkspace"))
                else:
                    _activate_google_session(restored_user)
                st.rerun()

        # Sign-out / session end detected from auth bridge state
        elif active_user is not None and not auth_state.get("isAuthenticated"):
            _clear_workspace_session_state()
            st.rerun()

        # Silent ID token refresh while staying in the same Google session
        elif (
            active_user is not None
            and not active_user.is_guest
            and auth_state.get("isAuthenticated")
            and not auth_state.get("isGuest")
            and auth_state.get("uid") == active_user.uid
        ):
            fresh_token = auth_state.get("idToken")
            if fresh_token and fresh_token != active_user.id_token:
                st.session_state.user_session = replace(active_user, id_token=fresh_token)


# 5. Dual-Option Sign-In Screen
def render_login_screen() -> None:
    col_art, _, col_login = st.columns([1.5, 0.2, 1.3])

    with col_art:
        if os.path.exists("logo.png"):
            st.image("logo.png", width="stretch")

    with col_login:
        st.markdown("<br><br>", unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown(
                """
                <div class="login-card-header">
                    <h3 style="margin-top: 0; color: #FF8A65;">Enter Workspace</h3>
                    <p style="color: #FFE0B2; font-size: 1rem; margin-bottom: 0;">
                        Sign in with Google to save your subjects, AI chats & checklists across devices, or start immediately in Guest Mode.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            bridge_result = mount_auth_bridge(
                mode="login",
                firebase_config=firebase_config,
                clear_guest_nonce=st.session_state.clear_guest_nonce,
                pending_signout_nonce=st.session_state.pending_signout_nonce,
            )
            _handle_bridge_events(bridge_result)


if st.session_state.user_session is None:
    render_login_screen()
    st.stop()

active_user: UserSession = st.session_state.user_session

# 6. Apply background.png ONLY in the Logged-in Workspace
if bg_base64:
    st.markdown(
        f"""
    <style>
        .stApp {{
            background: linear-gradient(rgba(40, 40, 43, 0.88), rgba(40, 40, 43, 0.92)),
                        url("data:image/png;base64,{bg_base64}") no-repeat center center fixed !important;
            background-size: cover !important;
        }}
    </style>
    """,
        unsafe_allow_html=True,
    )

# 7. Top Navigation Bar with Active User Profile Badge & Sign Out
nav_left, nav_right = st.columns([1.4, 2.2])
with nav_left:
    st.markdown(
        """
        <div class="nav-brand" style="padding: 8px 4px;">
            <span>ExamBuddy</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

with nav_right:
    guest_payload = (
        serialize_workspace_for_guest(
            st.session_state.subjects,
            st.session_state.current_subject or DEFAULT_SUBJECT,
        )
        if active_user.is_guest
        else None
    )
    navbar_result = mount_auth_bridge(
        mode="navbar",
        firebase_config=firebase_config,
        user_dict=active_user.to_public_dict(),
        guest_sync_version=st.session_state.guest_sync_version,
        guest_workspace_to_save=guest_payload,
        clear_guest_nonce=st.session_state.clear_guest_nonce,
        pending_signout_nonce=st.session_state.pending_signout_nonce,
    )
    _handle_bridge_events(navbar_result)

# Refresh active_user reference after event handling
active_user = st.session_state.user_session
if active_user is None:
    st.stop()

# Optional Guest -> Google Migration Prompt
if st.session_state.pending_guest_migration and not active_user.is_guest:
    st.markdown(
        f"""
        <div class="migration-banner">
            <strong>Save your Guest Mode progress?</strong><br/>
            You are signed in as <code>{active_user.email or active_user.display_name}</code>.
            Would you like to merge your temporary guest subjects, chats, and revision checklists into your Google account?
        </div>
        """,
        unsafe_allow_html=True,
    )
    mig_col1, mig_col2, _ = st.columns([1.3, 1.3, 2.0])
    with mig_col1:
        if st.button("Migrate & Save to Cloud", width="stretch"):
            try:
                merged_subjects, merged_current = firestore_client.migrate_guest_workspace(
                    active_user,
                    st.session_state.pending_guest_migration,
                )
                st.session_state.subjects = merged_subjects
                st.session_state.current_subject = merged_current
                _sync_checklist_widget_keys(merged_subjects)
                st.session_state.pending_guest_migration = None
                st.session_state.clear_guest_nonce += 1
                st.session_state.persistence_error = None
                st.success("Guest progress migrated to your Google account!")
                st.rerun()
            except CloudPersistenceError as exc:
                st.error(f"Could not migrate guest progress: {exc}")
    with mig_col2:
        if st.button("Discard Guest Data", width="stretch"):
            st.session_state.pending_guest_migration = None
            st.session_state.clear_guest_nonce += 1
            st.rerun()

if st.session_state.persistence_error:
    st.warning(f"Cloud sync notice: {st.session_state.persistence_error}")

# 8. Gemini Client & Fallback Configuration
if not api_key:
    st.error("⚠️ **API Key Missing**: Please configure `GEMINI_API_KEY` in Streamlit Cloud Secrets or your `.env` file.")
    st.stop()

client = genai.Client(api_key=api_key)

MODELS_TO_TRY = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
    "gemini-3.1-flash-lite",
]


def generate_content_with_fallback(contents, system_instruction=None):
    last_error = None
    config = types.GenerateContentConfig(system_instruction=system_instruction) if system_instruction else None

    for model_name in MODELS_TO_TRY:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
            return response.text
        except Exception as e:
            last_error = e
            time.sleep(1)
            continue
    raise last_error


def upload_file_to_gemini(uploaded_file):
    file_ext = os.path.splitext(uploaded_file.name)[1].lower()
    if not file_ext:
        file_ext = ".pdf"

    with tempfile.NamedTemporaryFile(delete=False, suffix=file_ext) as tmp:
        tmp.write(uploaded_file.read())
        tmp_path = tmp.name

    gemini_file_ref = client.files.upload(file=tmp_path)
    os.remove(tmp_path)
    return gemini_file_ref


# 9. Session Subject State Setup
if not st.session_state.subjects:
    st.session_state.subjects = {DEFAULT_SUBJECT: empty_subject_record(DEFAULT_SUBJECT)}

if (
    not st.session_state.current_subject
    or st.session_state.current_subject not in st.session_state.subjects
):
    st.session_state.current_subject = next(iter(st.session_state.subjects))

current_subj = st.session_state.current_subject
current_data = st.session_state.subjects[current_subj]

SYSTEM_INSTRUCTION = """
You are ExamBuddy, an expert academic tutor, mentor, and examination trend analyst.

Behavioral Guidelines:
1. Always answer student questions, conceptual queries, derivations, code, and practice problems thoroughly and accurately.
2. If reference documents (syllabus, PYQs, exam images) are provided in the session, ground your analysis and predictions in those files.
3. If NO documents are attached or uploaded, answer freely using your comprehensive academic knowledge base and university curriculum standards.
4. Solve mathematical and engineering problems with clear, structured step-by-step logic.
"""

# 10. Sidebar Controls
with st.sidebar:
    if os.path.exists("logo.png"):
        st.image("logo.png", width=140)

    if active_user.is_guest:
        st.caption("Session: **Guest Mode** (temporary local storage)")
    else:
        st.caption(f"Signed in as **{active_user.display_name}**")
        if active_user.email:
            st.caption(f"`{active_user.email}`")

    if st.button("Exit Guest" if active_user.is_guest else "Sign Out", key="sidebar_signout", width="stretch"):
        st.session_state.pending_signout_nonce += 1
        st.session_state.clear_guest_nonce += 1
        _clear_workspace_session_state()
        st.rerun()

    st.divider()
    st.markdown("#### Select Subject")

    subject_list = list(st.session_state.subjects.keys())
    selected_subject = st.selectbox(
        "Current Subject",
        options=subject_list,
        index=subject_list.index(current_subj),
        label_visibility="collapsed",
    )
    if selected_subject != st.session_state.current_subject:
        st.session_state.current_subject = selected_subject
        _persist_current_subject_preference(active_user, selected_subject)
        st.rerun()

    with st.expander("+ Create New Subject"):
        new_name = st.text_input("Subject Title", placeholder="e.g., Data Structures")
        if st.button("Add Subject", width="stretch"):
            clean = new_name.strip()
            if clean and clean not in st.session_state.subjects:
                st.session_state.subjects[clean] = empty_subject_record(clean)
                st.session_state.current_subject = clean
                _sync_checklist_widget_keys({clean: st.session_state.subjects[clean]})
                _persist_subject_state(active_user, clean)
                _persist_current_subject_preference(active_user, clean)
                st.rerun()

    st.divider()
    st.markdown("#### Document Hub")

    uploaded_syllabus = st.file_uploader(
        "Official Syllabus (PDF, PNG, JPG)",
        type=SUPPORTED_FILE_TYPES,
        key=f"syllabus_{current_subj}",
    )

    uploaded_papers = st.file_uploader(
        "Previous Question Papers (PDFs / Images)",
        type=SUPPORTED_FILE_TYPES,
        accept_multiple_files=True,
        key=f"papers_{current_subj}",
    )

    if (uploaded_syllabus or uploaded_papers) and (
        not current_data["syllabus_refs"] and not current_data["paper_refs"]
    ):
        if st.button("Process & Index Documents", width="stretch"):
            with st.spinner("Processing documents & images..."):
                try:
                    if uploaded_syllabus:
                        current_data["syllabus_refs"] = [upload_file_to_gemini(uploaded_syllabus)]

                    if uploaded_papers:
                        p_refs = []
                        for p in uploaded_papers:
                            p_refs.append(upload_file_to_gemini(p))
                        current_data["paper_refs"] = p_refs

                    st.success("Documents & images synchronized!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Error: {e}")

# 11. Main Workspace Header & Controls
header_left, header_right = st.columns([2.5, 1])

with header_left:
    st.markdown(f'<div class="subject-title">{current_subj}</div>', unsafe_allow_html=True)
    session_label = "Guest Mode (unsaved after exit)" if active_user.is_guest else (active_user.email or active_user.display_name)
    st.caption(f"Active workspace session for **{session_label}**")

with header_right:
    s_badge = (
        '<span class="status-badge-active">Syllabus Active</span>'
        if current_data["syllabus_refs"]
        else '<span class="status-badge-inactive">No Syllabus</span>'
    )
    p_badge = (
        f'<span class="status-badge-active">{len(current_data["paper_refs"])} Files Loaded</span>'
        if current_data["paper_refs"]
        else '<span class="status-badge-inactive">0 Files Loaded</span>'
    )
    st.markdown(
        f"<div style='text-align:right; margin-top:15px;'>{s_badge} &nbsp; {p_badge}</div>",
        unsafe_allow_html=True,
    )

# 12. Interactive Tabs Workspace
tab_chat, tab_presets, tab_checklist, tab_export = st.tabs(
    [
        "Chat & Solutions",
        "One-Click Generator",
        "Revision Checklist",
        "Export Study Guide",
    ]
)


def run_gemini_query(prompt_text: str) -> None:
    all_docs = current_data["syllabus_refs"] + current_data["paper_refs"]
    conversation_contents = []

    for i, turn in enumerate(current_data["chat_history"]):
        if i == 0 and turn["role"] == "user":
            parts = all_docs + [turn["text"]]
        else:
            parts = [turn["text"]]

        conversation_contents.append(
            types.Content(
                role=turn["role"],
                parts=[types.Part.from_text(text=p) if isinstance(p, str) else p for p in parts],
            )
        )

    if not conversation_contents:
        first_turn_parts = all_docs + [prompt_text]
        conversation_contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=p) if isinstance(p, str) else p for p in first_turn_parts],
            )
        )
    else:
        conversation_contents.append(
            types.Content(role="user", parts=[types.Part.from_text(text=prompt_text)])
        )

    with st.spinner("ExamBuddy is thinking..."):
        try:
            response_text = generate_content_with_fallback(
                contents=conversation_contents,
                system_instruction=SYSTEM_INSTRUCTION,
            )
            current_data["chat_history"].append({"role": "user", "text": prompt_text})
            current_data["chat_history"].append({"role": "model", "text": response_text})
            _persist_subject_state(active_user, current_subj)
            st.rerun()
        except Exception as e:
            st.error(f"Error: {e}")


# TAB 1: Chat & Solutions
with tab_chat:
    st.markdown("##### Quick Action Presets")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Full Trend Report", width="stretch"):
            run_gemini_query("Generate a full Module-wise Weightage table, repeated theorems, and exam priorities.")
    with c2:
        if st.button("Syllabus Audit", width="stretch"):
            run_gemini_query("Compare syllabus units against the question papers and list overlooked vs heavily tested units.")

    st.markdown("<br>", unsafe_allow_html=True)

    avatar_path = "logo.png" if os.path.exists("logo.png") else None
    for message in current_data["chat_history"]:
        role_label = "assistant" if message["role"] == "model" else "user"
        avatar_to_show = avatar_path if role_label == "assistant" else None
        with st.chat_message(role_label, avatar=avatar_to_show):
            st.markdown(message["text"])

    user_query = st.chat_input("Ask ExamBuddy a question, request solutions, or practice problems...")
    if user_query:
        run_gemini_query(user_query)

# TAB 2: One-Click Generator
with tab_presets:
    st.markdown("### Interactive Practice & Generator Hub")
    st.caption("Generate targeted study material grounded in your uploaded papers or standard subject curriculum.")

    gen_col1, gen_col2 = st.columns(2)
    with gen_col1:
        st.markdown(
            """
        <div class="interactive-card">
            <h4>High-Yield Formula & Derivations Sheet</h4>
            <p style="color: #FFE0B2; font-size: 1rem;">Extracts and organizes all key formulas, proofs, and definitions.</p>
        </div>
        """,
            unsafe_allow_html=True,
        )
        if st.button("Generate Formula & Derivations Sheet", width="stretch"):
            run_gemini_query(
                "Extract and summarize all important recurring definitions, formulas, and derivations into a structured cheat sheet."
            )

    with gen_col2:
        st.markdown(
            """
        <div class="interactive-card">
            <h4>3-Mark Quick Review Questions</h4>
            <p style="color: #FFE0B2; font-size: 1rem;">Generates short concept-testing questions with step-by-step answers.</p>
        </div>
        """,
            unsafe_allow_html=True,
        )
        if st.button("Generate Short Concept Questions", width="stretch"):
            run_gemini_query("Generate 5 short 2-mark/3-mark questions from high-weightage topics with concise answers.")


# TAB 3: Revision Checklist
def _on_checklist_change(subj_name: str, chk_key: str) -> None:
    widget_key = f"{chk_key}_{subj_name}"
    subj_record = st.session_state.subjects.get(subj_name)
    user = st.session_state.user_session
    if subj_record is not None and user is not None:
        subj_record["checklist"][chk_key] = bool(st.session_state.get(widget_key, False))
        _persist_subject_state(user, subj_name)


with tab_checklist:
    st.markdown("### Interactive Study Tracker")
    st.caption("Mark off high-yield topics as you complete your revisions.")

    checklist_items = [
        ("chk1", "Review Module 1 core definitions and theorems"),
        ("chk2", "Practice high-frequency derivations identified in PYQs"),
        ("chk3", "Solve high-probability long-form questions"),
        ("chk4", "Self-test on out-of-syllabus or low-yield edge questions"),
    ]
    current_checklist = normalize_checklist(current_data.get("checklist"))
    for chk_key, label in checklist_items:
        widget_key = f"{chk_key}_{current_subj}"
        if widget_key not in st.session_state:
            st.session_state[widget_key] = current_checklist[chk_key]
        st.checkbox(
            label,
            key=widget_key,
            on_change=_on_checklist_change,
            args=(current_subj, chk_key),
        )

# TAB 4: Export Study Guide
with tab_export:
    st.markdown("### Download Study Notes")
    st.caption("Export your AI-generated weightage analysis and solutions as a Markdown file.")

    chat_text_export = f"# ExamBuddy Revision Guide: {current_subj}\n\n"
    for msg in current_data["chat_history"]:
        prefix = "### Student Query" if msg["role"] == "user" else "### ExamBuddy Analysis"
        chat_text_export += f"{prefix}\n\n{msg['text']}\n\n---\n\n"

    st.download_button(
        label="Download Study Guide (.md)",
        data=chat_text_export,
        file_name=f"{current_subj}_Study_Guide.md",
        mime="text/markdown",
        width="stretch",
    )
