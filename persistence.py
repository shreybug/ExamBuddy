"""Cloud Firestore REST persistence layer for authenticated ExamBuddy users.

All cloud data is scoped strictly under ``users/{uid}/...`` and authorized with the
user's Firebase Auth ID token so Firestore Security Rules enforce per-UID isolation.
Guest sessions (``is_guest=True``) are blocked from making any cloud writes or reads.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
from typing import Any, Mapping
from urllib.parse import quote

import requests

from auth_service import (
    DEFAULT_SUBJECT,
    UserSession,
    deserialize_guest_workspace,
    empty_subject_record,
    normalize_checklist,
)

FIRESTORE_API_BASE = "https://firestore.googleapis.com/v1"
DEFAULT_TIMEOUT_SECONDS = 12


class CloudPersistenceError(Exception):
    """Raised when Cloud Firestore persistence fails."""


class AuthTokenExpiredError(CloudPersistenceError):
    """Raised when Firebase returns 401/403 due to an expired or invalid ID token."""


def encode_subject_doc_id(subject_name: str) -> str:
    """Encode an arbitrary subject title into a valid Firestore document ID."""
    encoded = base64.urlsafe_b64encode(subject_name.encode("utf-8")).decode("ascii")
    return f"subj_{encoded.rstrip('=')}"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def to_firestore_value(value: Any) -> dict[str, Any]:
    """Convert a Python primitive/collection into a Firestore REST Value object."""
    if value is None:
        return {"nullValue": None}
    if isinstance(value, bool):
        return {"booleanValue": value}
    if isinstance(value, int):
        return {"integerValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    if isinstance(value, str):
        return {"stringValue": value}
    if isinstance(value, (list, tuple)):
        return {"arrayValue": {"values": [to_firestore_value(v) for v in value]}}
    if isinstance(value, Mapping):
        return {
            "mapValue": {
                "fields": {str(k): to_firestore_value(v) for k, v in value.items()}
            }
        }
    return {"stringValue": str(value)}


def from_firestore_value(fv: Mapping[str, Any]) -> Any:
    """Convert a Firestore REST Value object back into Python types."""
    if "nullValue" in fv:
        return None
    if "booleanValue" in fv:
        return bool(fv["booleanValue"])
    if "integerValue" in fv:
        return int(fv["integerValue"])
    if "doubleValue" in fv:
        return float(fv["doubleValue"])
    if "stringValue" in fv:
        return fv["stringValue"]
    if "timestampValue" in fv:
        return fv["timestampValue"]
    if "arrayValue" in fv:
        values = fv["arrayValue"].get("values", [])
        return [from_firestore_value(v) for v in values]
    if "mapValue" in fv:
        fields = fv["mapValue"].get("fields", {})
        return {k: from_firestore_value(v) for k, v in fields.items()}
    return None


def doc_to_dict(document: Mapping[str, Any] | None) -> dict[str, Any]:
    """Extract plain Python dictionary from a Firestore REST document payload."""
    if not document:
        return {}
    fields = document.get("fields") or {}
    return {k: from_firestore_value(v) for k, v in fields.items()}


def dict_to_firestore_fields(data: Mapping[str, Any]) -> dict[str, Any]:
    """Encode a flat/nested Python dictionary into Firestore REST document payload."""
    return {"fields": {str(k): to_firestore_value(v) for k, v in data.items()}}


class FirestoreRestClient:
    """Authenticated per-user Firestore REST client."""

    def __init__(
        self,
        project_id: str,
        session: requests.Session | None = None,
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self.project_id = (project_id or "").strip()
        self.session = session or requests.Session()
        self.timeout = timeout

    @property
    def is_ready(self) -> bool:
        return bool(self.project_id)

    def _doc_url(self, relative_path: str) -> str:
        clean_path = relative_path.lstrip("/")
        quoted_parts = "/".join(quote(part, safe="") for part in clean_path.split("/"))
        return f"{FIRESTORE_API_BASE}/projects/{quote(self.project_id, safe='')}/databases/(default)/documents/{quoted_parts}"

    def _require_cloud_user(self, user: UserSession | None) -> UserSession:
        if not self.is_ready:
            raise CloudPersistenceError("Firebase projectId is not configured.")
        if user is None or user.is_guest:
            raise CloudPersistenceError("Cloud persistence is disabled for Guest Mode sessions.")
        if not user.uid or not user.id_token:
            raise CloudPersistenceError("Authenticated Google uid and idToken are required for cloud persistence.")
        return user

    def _headers(self, user: UserSession) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {user.id_token}",
            "Content-Type": "application/json",
        }

    def _handle_response(self, resp: requests.Response, allow_not_found: bool = False) -> dict[str, Any] | None:
        if resp.status_code == 404 and allow_not_found:
            return None
        if resp.status_code in (401, 403):
            raise AuthTokenExpiredError(
                f"Firestore authorization failed ({resp.status_code}). Please refresh or sign in again."
            )
        if not resp.ok:
            detail = ""
            try:
                err_json = resp.json()
                detail = err_json.get("error", {}).get("message", "")
            except Exception:
                detail = resp.text[:200]
            raise CloudPersistenceError(f"Firestore error ({resp.status_code}): {detail or 'Request failed'}")
        if not resp.text:
            return {}
        return resp.json()

    def _get_doc(self, user: UserSession, path: str) -> dict[str, Any] | None:
        user = self._require_cloud_user(user)
        try:
            resp = self.session.get(
                self._doc_url(path),
                headers=self._headers(user),
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise CloudPersistenceError(f"Network error reading from cloud database: {exc}") from exc
        raw = self._handle_response(resp, allow_not_found=True)
        return doc_to_dict(raw) if raw is not None else None

    def _patch_doc(
        self,
        user: UserSession,
        path: str,
        data: Mapping[str, Any],
        update_fields: list[str] | None = None,
    ) -> dict[str, Any]:
        user = self._require_cloud_user(user)
        params: list[tuple[str, str]] = []
        if update_fields:
            params = [("updateMask.fieldPaths", f) for f in update_fields]
        try:
            resp = self.session.patch(
                self._doc_url(path),
                headers=self._headers(user),
                params=params,
                json=dict_to_firestore_fields(data),
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise CloudPersistenceError(f"Network error writing to cloud database: {exc}") from exc
        raw = self._handle_response(resp)
        return doc_to_dict(raw)

    def _delete_doc(self, user: UserSession, path: str) -> None:
        user = self._require_cloud_user(user)
        try:
            resp = self.session.delete(
                self._doc_url(path),
                headers=self._headers(user),
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise CloudPersistenceError(f"Network error deleting from cloud database: {exc}") from exc
        self._handle_response(resp, allow_not_found=True)

    def upsert_user_profile(self, user: UserSession) -> dict[str, Any]:
        """Create or update users/{uid} profile metadata."""
        user = self._require_cloud_user(user)
        path = f"users/{user.uid}"
        existing = self._get_doc(user, path)
        now = _utc_now_iso()
        profile_data = {
            "uid": user.uid,
            "email": user.email,
            "displayName": user.display_name,
            "photoURL": user.photo_url,
            "provider": user.provider,
            "lastLoginAt": now,
            "createdAt": (existing or {}).get("createdAt") or now,
        }
        return self._patch_doc(
            user,
            path,
            profile_data,
            update_fields=list(profile_data.keys()),
        )

    def get_settings(self, user: UserSession) -> dict[str, Any]:
        """Fetch users/{uid}/settings/preferences."""
        user = self._require_cloud_user(user)
        return self._get_doc(user, f"users/{user.uid}/settings/preferences") or {}

    def save_settings(self, user: UserSession, current_subject: str) -> dict[str, Any]:
        """Persist active workspace preferences under users/{uid}/settings/preferences."""
        user = self._require_cloud_user(user)
        payload = {
            "currentSubject": current_subject or DEFAULT_SUBJECT,
            "updatedAt": _utc_now_iso(),
        }
        return self._patch_doc(
            user,
            f"users/{user.uid}/settings/preferences",
            payload,
            update_fields=list(payload.keys()),
        )

    def list_subjects(self, user: UserSession) -> dict[str, dict[str, Any]]:
        """List all subject documents under users/{uid}/subjects."""
        user = self._require_cloud_user(user)
        collection_url = self._doc_url(f"users/{user.uid}/subjects")
        subjects: dict[str, dict[str, Any]] = {}
        page_token: str | None = None

        while True:
            params: dict[str, Any] = {"pageSize": 100}
            if page_token:
                params["pageToken"] = page_token
            try:
                resp = self.session.get(
                    collection_url,
                    headers=self._headers(user),
                    params=params,
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                raise CloudPersistenceError(f"Network error loading subjects: {exc}") from exc

            payload = self._handle_response(resp, allow_not_found=True)
            if not payload:
                break

            for doc in payload.get("documents", []):
                parsed = doc_to_dict(doc)
                subj_name = str(parsed.get("name") or "").strip()
                if not subj_name:
                    continue
                record = empty_subject_record(subj_name)
                raw_history = parsed.get("chatHistory") or []
                if isinstance(raw_history, list):
                    record["chat_history"] = [
                        {"role": str(m.get("role", "user")), "text": str(m.get("text", ""))}
                        for m in raw_history
                        if isinstance(m, Mapping) and m.get("text") is not None
                    ]
                record["checklist"] = normalize_checklist(parsed.get("checklist"))
                if isinstance(parsed.get("examProgress"), Mapping):
                    record["exam_progress"] = dict(parsed["examProgress"])
                if isinstance(parsed.get("scores"), list):
                    record["scores"] = list(parsed["scores"])
                if isinstance(parsed.get("savedFlashcards"), list):
                    record["saved_flashcards"] = list(parsed["savedFlashcards"])
                if isinstance(parsed.get("bookmarks"), list):
                    record["bookmarks"] = list(parsed["bookmarks"])
                subjects[subj_name] = record

            page_token = payload.get("nextPageToken")
            if not page_token:
                break

        return subjects

    def save_subject(self, user: UserSession, subject_name: str, subject_data: Mapping[str, Any]) -> dict[str, Any]:
        """Persist a single subject's chat history, checklist, and study metadata."""
        user = self._require_cloud_user(user)
        clean_name = subject_name.strip()
        doc_id = encode_subject_doc_id(clean_name)
        history = subject_data.get("chat_history") or []
        clean_history = [
            {"role": str(m.get("role", "user")), "text": str(m.get("text", ""))}
            for m in history
            if isinstance(m, Mapping)
        ]
        payload = {
            "uid": user.uid,
            "name": clean_name,
            "chatHistory": clean_history,
            "checklist": normalize_checklist(subject_data.get("checklist")),
            "examProgress": subject_data.get("exam_progress") or {},
            "scores": subject_data.get("scores") or [],
            "savedFlashcards": subject_data.get("saved_flashcards") or [],
            "bookmarks": subject_data.get("bookmarks") or [],
            "updatedAt": _utc_now_iso(),
        }
        return self._patch_doc(
            user,
            f"users/{user.uid}/subjects/{doc_id}",
            payload,
            update_fields=list(payload.keys()),
        )

    def delete_subject(self, user: UserSession, subject_name: str) -> None:
        """Delete a subject document from users/{uid}/subjects."""
        user = self._require_cloud_user(user)
        doc_id = encode_subject_doc_id(subject_name.strip())
        self._delete_doc(user, f"users/{user.uid}/subjects/{doc_id}")

    def load_workspace(self, user: UserSession) -> tuple[dict[str, dict[str, Any]], str]:
        """Load complete cloud workspace for an authenticated Gmail user."""
        user = self._require_cloud_user(user)
        self.upsert_user_profile(user)
        subjects = self.list_subjects(user)
        settings = self.get_settings(user)

        if not subjects:
            default_record = empty_subject_record(DEFAULT_SUBJECT)
            subjects[DEFAULT_SUBJECT] = default_record
            self.save_subject(user, DEFAULT_SUBJECT, default_record)
            self.save_settings(user, DEFAULT_SUBJECT)
            return subjects, DEFAULT_SUBJECT

        preferred = str(settings.get("currentSubject") or "").strip()
        current_subject = preferred if preferred in subjects else next(iter(subjects))
        return subjects, current_subject

    def migrate_guest_workspace(
        self,
        user: UserSession,
        guest_workspace_raw: Mapping[str, Any],
    ) -> tuple[dict[str, dict[str, Any]], str]:
        """Merge temporary guest progress into users/{uid}/... in Cloud Firestore."""
        user = self._require_cloud_user(user)
        self.upsert_user_profile(user)
        cloud_subjects = self.list_subjects(user)
        cloud_settings = self.get_settings(user)

        guest_subjects, guest_current = deserialize_guest_workspace(guest_workspace_raw)
        had_existing_cloud = len(cloud_subjects) > 0

        for subj_name, g_data in guest_subjects.items():
            g_has_content = bool(
                g_data["chat_history"]
                or any(g_data["checklist"].values())
                or g_data["scores"]
                or g_data["saved_flashcards"]
                or g_data["bookmarks"]
            )
            if subj_name not in cloud_subjects:
                # Skip empty default placeholder if user already has real cloud subjects
                if had_existing_cloud and subj_name == DEFAULT_SUBJECT and not g_has_content:
                    continue
                cloud_subjects[subj_name] = g_data
                self.save_subject(user, subj_name, g_data)
            else:
                c_data = cloud_subjects[subj_name]
                if g_data["chat_history"]:
                    if not c_data["chat_history"]:
                        c_data["chat_history"] = list(g_data["chat_history"])
                    elif c_data["chat_history"] != g_data["chat_history"]:
                        c_data["chat_history"] = list(c_data["chat_history"]) + list(g_data["chat_history"])
                c_data["checklist"] = {
                    k: bool(c_data["checklist"].get(k, False) or g_data["checklist"].get(k, False))
                    for k in ("chk1", "chk2", "chk3", "chk4")
                }
                for list_key in ("scores", "saved_flashcards", "bookmarks"):
                    for item in g_data.get(list_key, []):
                        if item not in c_data[list_key]:
                            c_data[list_key].append(item)
                if isinstance(g_data.get("exam_progress"), Mapping):
                    c_data["exam_progress"].update(g_data["exam_progress"])
                self.save_subject(user, subj_name, c_data)

        if not cloud_subjects:
            cloud_subjects[DEFAULT_SUBJECT] = empty_subject_record(DEFAULT_SUBJECT)
            self.save_subject(user, DEFAULT_SUBJECT, cloud_subjects[DEFAULT_SUBJECT])

        preferred = guest_current if guest_current in cloud_subjects else str(cloud_settings.get("currentSubject") or "")
        current_subject = preferred if preferred in cloud_subjects else next(iter(cloud_subjects))
        self.save_settings(user, current_subject)
        return cloud_subjects, current_subject
