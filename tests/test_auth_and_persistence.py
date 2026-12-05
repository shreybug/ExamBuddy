"""Unit and integration tests for ExamBuddy authentication and persistence."""

from __future__ import annotations

import json
import os
from pathlib import Path
import unittest
from urllib.parse import unquote

from auth_service import (
    DEFAULT_SUBJECT,
    UserSession,
    create_guest_session,
    deserialize_guest_workspace,
    empty_subject_record,
    format_auth_error,
    has_meaningful_guest_data,
    serialize_workspace_for_guest,
    user_from_auth_payload,
)
from firebase_config import get_firebase_config, is_firebase_configured
from persistence import (
    AuthTokenExpiredError,
    CloudPersistenceError,
    FirestoreRestClient,
    doc_to_dict,
    dict_to_firestore_fields,
    encode_subject_doc_id,
    from_firestore_value,
    to_firestore_value,
)


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict | None = None) -> None:
        self.status_code = status_code
        self._payload = payload
        self.ok = 200 <= status_code < 300
        self.text = json.dumps(payload) if payload is not None else ""

    def json(self) -> dict:
        return self._payload or {}


class _InMemoryFirestoreSession:
    """In-memory mock of Firestore REST API enforcing Bearer token & UID path checks."""

    def __init__(self, valid_tokens: dict[str, str]) -> None:
        self.valid_tokens = valid_tokens  # token -> uid
        self.docs: dict[str, dict] = {}
        self.requests_log: list[tuple[str, str]] = []

    def _extract_rel_path(self, url: str) -> str:
        marker = "/databases/(default)/documents/"
        idx = url.index(marker) + len(marker)
        return unquote(url[idx:].split("?", 1)[0])

    def _authorize(self, headers: dict, rel_path: str) -> int | None:
        auth_header = headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return 401
        token = auth_header.split(" ", 1)[1].strip()
        uid = self.valid_tokens.get(token)
        if not uid:
            return 401
        parts = rel_path.split("/")
        if len(parts) < 2 or parts[0] != "users" or parts[1] != uid:
            return 403
        return None

    def get(self, url: str, headers: dict, params=None, timeout=10) -> _FakeResponse:
        rel_path = self._extract_rel_path(url)
        self.requests_log.append(("GET", rel_path))
        err = self._authorize(headers, rel_path)
        if err:
            return _FakeResponse(err, {"error": {"message": "Unauthorized"}})

        # Collection list: users/{uid}/subjects
        if rel_path.endswith("/subjects"):
            prefix = rel_path + "/"
            docs = [doc for path, doc in self.docs.items() if path.startswith(prefix)]
            return _FakeResponse(200, {"documents": docs})

        if rel_path not in self.docs:
            return _FakeResponse(404, {"error": {"message": "Not found"}})
        return _FakeResponse(200, self.docs[rel_path])

    def patch(self, url: str, headers: dict, params=None, json=None, timeout=10) -> _FakeResponse:
        rel_path = self._extract_rel_path(url)
        self.requests_log.append(("PATCH", rel_path))
        err = self._authorize(headers, rel_path)
        if err:
            return _FakeResponse(err, {"error": {"message": "Unauthorized"}})

        existing = dict_to_firestore_fields(doc_to_dict(self.docs.get(rel_path)))
        merged_fields = dict(existing.get("fields", {}))
        merged_fields.update((json or {}).get("fields", {}))
        doc = {"name": rel_path, "fields": merged_fields}
        self.docs[rel_path] = doc
        return _FakeResponse(200, doc)

    def delete(self, url: str, headers: dict, timeout=10) -> _FakeResponse:
        rel_path = self._extract_rel_path(url)
        self.requests_log.append(("DELETE", rel_path))
        err = self._authorize(headers, rel_path)
        if err:
            return _FakeResponse(err, {"error": {"message": "Unauthorized"}})
        if rel_path not in self.docs:
            return _FakeResponse(404, {"error": {"message": "Not found"}})
        del self.docs[rel_path]
        return _FakeResponse(200, {})


class FirebaseConfigTests(unittest.TestCase):
    def test_reads_nested_firebase_secrets_and_validates(self) -> None:
        secrets = {
            "firebase": {
                "apiKey": "AIzaSyRealKey123",
                "authDomain": "exambuddy.firebaseapp.com",
                "projectId": "exambuddy-prod",
                "appId": "1:123:web:abc",
            }
        }
        cfg = get_firebase_config(secrets_obj=secrets)
        self.assertEqual(cfg["apiKey"], "AIzaSyRealKey123")
        self.assertEqual(cfg["projectId"], "exambuddy-prod")
        self.assertTrue(is_firebase_configured(cfg))

    def test_rejects_placeholders_and_empty_config(self) -> None:
        cfg = {
            "apiKey": "your_firebase_web_api_key",
            "authDomain": "your-project-id.firebaseapp.com",
            "projectId": "",
        }
        self.assertFalse(is_firebase_configured(cfg))


class AuthServiceTests(unittest.TestCase):
    def test_guest_session_handles_missing_uid_email_and_photo(self) -> None:
        guest = create_guest_session()
        self.assertTrue(guest.is_guest)
        self.assertIsNone(guest.uid)
        self.assertIsNone(guest.email)
        self.assertIsNone(guest.photo_url)
        self.assertIsNone(guest.id_token)
        self.assertEqual(guest.initials, "G")
        public = guest.to_public_dict()
        self.assertTrue(public["isGuest"])
        self.assertIsNone(public["photoURL"])

    def test_google_payload_extraction_and_null_photo_fallback(self) -> None:
        user = user_from_auth_payload(
            {
                "isAuthenticated": True,
                "isGuest": False,
                "uid": "uid-google-123",
                "email": "ada.lovelace@gmail.com",
                "displayName": "Ada Lovelace",
                "photoURL": "",
                "idToken": "tok-123",
            }
        )
        self.assertIsNotNone(user)
        assert user is not None
        self.assertFalse(user.is_guest)
        self.assertEqual(user.uid, "uid-google-123")
        self.assertEqual(user.email, "ada.lovelace@gmail.com")
        self.assertEqual(user.display_name, "Ada Lovelace")
        self.assertIsNone(user.photo_url)
        self.assertEqual(user.initials, "AL")

    def test_error_mapping_covers_popup_network_and_domain(self) -> None:
        self.assertIn("closed", format_auth_error("auth/popup-closed-by-user").lower())
        self.assertIn("network", format_auth_error("auth/network-request-failed").lower())
        self.assertIn("domain", format_auth_error("auth/unauthorized-domain").lower())

    def test_guest_workspace_serialization_and_meaningful_detection(self) -> None:
        empty_subjects = {DEFAULT_SUBJECT: empty_subject_record(DEFAULT_SUBJECT)}
        empty_ws = serialize_workspace_for_guest(empty_subjects, DEFAULT_SUBJECT)
        self.assertFalse(has_meaningful_guest_data(empty_ws))

        empty_subjects[DEFAULT_SUBJECT]["chat_history"].append({"role": "user", "text": "Explain Fourier series"})
        empty_subjects[DEFAULT_SUBJECT]["checklist"]["chk1"] = True
        populated_ws = serialize_workspace_for_guest(empty_subjects, DEFAULT_SUBJECT)
        self.assertTrue(has_meaningful_guest_data(populated_ws))

        restored, cur = deserialize_guest_workspace(populated_ws)
        self.assertEqual(cur, DEFAULT_SUBJECT)
        self.assertEqual(len(restored[DEFAULT_SUBJECT]["chat_history"]), 1)
        self.assertTrue(restored[DEFAULT_SUBJECT]["checklist"]["chk1"])


class FirestorePersistenceTests(unittest.TestCase):
    def test_firestore_value_round_trip_preserves_bool_and_int(self) -> None:
        sample = {
            "boolTrue": True,
            "boolFalse": False,
            "count": 42,
            "score": 98.5,
            "nothing": None,
            "nested": [{"role": "user", "text": "Hi"}],
        }
        encoded = {k: to_firestore_value(v) for k, v in sample.items()}
        self.assertIn("booleanValue", encoded["boolTrue"])
        self.assertIn("integerValue", encoded["count"])
        decoded = {k: from_firestore_value(v) for k, v in encoded.items()}
        self.assertEqual(decoded, sample)
        self.assertIs(type(decoded["boolTrue"]), bool)
        self.assertIs(type(decoded["count"]), int)

    def test_guest_cannot_write_or_read_cloud_database(self) -> None:
        fake_http = _InMemoryFirestoreSession({"tok-u1": "uid-1"})
        client = FirestoreRestClient(project_id="exambuddy-test", session=fake_http)
        guest = create_guest_session()

        with self.assertRaises(CloudPersistenceError):
            client.load_workspace(guest)
        with self.assertRaises(CloudPersistenceError):
            client.save_subject(guest, DEFAULT_SUBJECT, empty_subject_record(DEFAULT_SUBJECT))
        self.assertEqual(fake_http.requests_log, [])

    def test_gmail_login_logout_relogin_retains_all_data_and_isolates_uids(self) -> None:
        fake_http = _InMemoryFirestoreSession({"tok-u1": "uid-1", "tok-u2": "uid-2"})
        user1 = UserSession(
            uid="uid-1",
            email="student1@gmail.com",
            display_name="Student One",
            photo_url="https://lh3.googleusercontent.com/avatar1.png",
            id_token="tok-u1",
            is_guest=False,
            provider="google.com",
        )
        user2 = UserSession(
            uid="uid-2",
            email="student2@gmail.com",
            display_name="Student Two",
            photo_url=None,
            id_token="tok-u2",
            is_guest=False,
            provider="google.com",
        )

        # Device/Browser 1: user1 logs in and creates subject, chat, and checklist progress
        client_browser_1 = FirestoreRestClient(project_id="exambuddy-test", session=fake_http)
        subjects_1, cur_1 = client_browser_1.load_workspace(user1)
        self.assertEqual(cur_1, DEFAULT_SUBJECT)

        ds_record = empty_subject_record("Data Structures & Algorithms")
        ds_record["chat_history"] = [
            {"role": "user", "text": "Explain Dijkstra's algorithm"},
            {"role": "model", "text": "Dijkstra finds shortest paths using a priority queue."},
        ]
        ds_record["checklist"]["chk2"] = True
        client_browser_1.save_subject(user1, "Data Structures & Algorithms", ds_record)
        client_browser_1.save_settings(user1, "Data Structures & Algorithms")

        # User 2 logs in -> gets isolated workspace, cannot see User 1's subjects
        client_u2 = FirestoreRestClient(project_id="exambuddy-test", session=fake_http)
        subjects_2, _ = client_u2.load_workspace(user2)
        self.assertNotIn("Data Structures & Algorithms", subjects_2)

        # Simulated full logout -> fresh browser login for User 1
        client_browser_2 = FirestoreRestClient(project_id="exambuddy-test", session=fake_http)
        reloaded_subjects, reloaded_cur = client_browser_2.load_workspace(user1)
        self.assertEqual(reloaded_cur, "Data Structures & Algorithms")
        self.assertIn("Data Structures & Algorithms", reloaded_subjects)
        self.assertEqual(
            reloaded_subjects["Data Structures & Algorithms"]["chat_history"],
            ds_record["chat_history"],
        )
        self.assertTrue(reloaded_subjects["Data Structures & Algorithms"]["checklist"]["chk2"])

        # Expired/invalid token fails cleanly with AuthTokenExpiredError
        bad_user = UserSession(
            uid="uid-1",
            email="student1@gmail.com",
            display_name="Student One",
            photo_url=None,
            id_token="expired-token",
            is_guest=False,
            provider="google.com",
        )
        with self.assertRaises(AuthTokenExpiredError):
            client_browser_2.list_subjects(bad_user)

    def test_guest_to_google_migration_merges_without_losing_cloud_data(self) -> None:
        fake_http = _InMemoryFirestoreSession({"tok-u1": "uid-1"})
        client = FirestoreRestClient(project_id="exambuddy-test", session=fake_http)
        user1 = UserSession(
            uid="uid-1",
            email="student1@gmail.com",
            display_name="Student One",
            photo_url=None,
            id_token="tok-u1",
            is_guest=False,
            provider="google.com",
        )
        # Pre-existing cloud subject
        cloud_subj = empty_subject_record("Operating Systems")
        cloud_subj["chat_history"] = [{"role": "user", "text": "What is paging?"}]
        client.upsert_user_profile(user1)
        client.save_subject(user1, "Operating Systems", cloud_subj)

        # Guest session created a new subject and checked a box
        guest_ws = {
            "currentSubject": "Computer Networks",
            "subjects": {
                "Computer Networks": {
                    "name": "Computer Networks",
                    "chatHistory": [{"role": "user", "text": "Explain TCP 3-way handshake"}],
                    "checklist": {"chk1": True, "chk2": False, "chk3": False, "chk4": False},
                }
            },
        }
        merged_subjects, merged_cur = client.migrate_guest_workspace(user1, guest_ws)
        self.assertIn("Operating Systems", merged_subjects)
        self.assertIn("Computer Networks", merged_subjects)
        self.assertEqual(merged_cur, "Computer Networks")
        self.assertTrue(merged_subjects["Computer Networks"]["checklist"]["chk1"])

    def test_subject_doc_id_encoding_handles_special_chars(self) -> None:
        doc_id = encode_subject_doc_id("C++ / Algorithms & AI")
        self.assertNotIn("/", doc_id)
        self.assertTrue(doc_id.startswith("subj_"))

    def test_firestore_rules_enforce_uid_ownership(self) -> None:
        rules_text = Path("firestore.rules").read_text(encoding="utf-8")
        self.assertIn("allow read, write: if false;", rules_text)
        self.assertIn("request.auth != null && request.auth.uid == userId", rules_text)
        self.assertIn("match /users/{userId}", rules_text)


if __name__ == "__main__":
    unittest.main()
