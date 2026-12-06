"""Streamlit v2 bidirectional component for Google OAuth (Firebase) and Guest Mode."""

from __future__ import annotations

from typing import Any

import streamlit as st

_AUTH_COMPONENT_CSS = """
:host, .eb-auth-root {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    color: #ffffff;
    box-sizing: border-box;
    width: 100%;
}

.eb-auth-root *, .eb-auth-root *::before, .eb-auth-root *::after {
    box-sizing: border-box;
}

/* --- Login Card Controls --- */
.eb-login-box {
    display: flex;
    flex-direction: column;
    gap: 14px;
    width: 100%;
}

.eb-status-row {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    padding: 14px;
    border-radius: 12px;
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(255, 138, 101, 0.35);
    color: #ffe0b2;
    font-size: 0.95rem;
    font-weight: 500;
}

.eb-spinner {
    width: 18px;
    height: 18px;
    border: 2.5px solid rgba(255, 138, 101, 0.25);
    border-top-color: #ff7043;
    border-radius: 50%;
    animation: eb-spin 0.8s linear infinite;
    flex-shrink: 0;
}

.eb-spinner-dark {
    border: 2.5px solid rgba(60, 64, 67, 0.2);
    border-top-color: #1f1f1f;
}

@keyframes eb-spin {
    to { transform: rotate(360deg); }
}

.eb-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    width: 100%;
    padding: 12px 18px;
    border-radius: 10px;
    font-size: 1rem;
    font-weight: 650;
    cursor: pointer;
    transition: border-color 0.2s ease, background-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
    border: 1.5px solid #4B5563;
    text-decoration: none;
    line-height: 1.25;
}

.eb-btn:disabled {
    opacity: 0.65;
    cursor: not-allowed;
}

.eb-btn:focus,
.eb-btn:focus-visible {
    border-color: #9CA3AF;
    box-shadow: 0 0 0 2px rgba(156, 163, 175, 0.35);
    outline: none;
}

.eb-btn-google {
    background: #ffffff;
    color: #1f1f1f;
    border-color: #4B5563;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.28);
}

.eb-btn-google:hover:not(:disabled) {
    background: #f8f9fa;
    border-color: #9CA3AF;
    box-shadow: 0 4px 16px rgba(156, 163, 175, 0.3);
    transform: translateY(-1px);
}

.eb-btn-guest {
    background: rgba(52, 52, 56, 0.95);
    color: #ffffff;
    border-color: #4B5563;
}

.eb-btn-guest:hover:not(:disabled) {
    background: rgba(75, 85, 99, 0.45);
    border-color: #9CA3AF;
    box-shadow: 0 0 14px rgba(156, 163, 175, 0.28);
}

.eb-divider {
    display: flex;
    align-items: center;
    gap: 12px;
    color: #ffb74d;
    font-size: 0.85rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    margin: 2px 0;
}

.eb-divider::before,
.eb-divider::after {
    content: "";
    flex: 1;
    height: 1px;
    background: rgba(255, 138, 101, 0.25);
}

.eb-hint {
    font-size: 0.84rem;
    color: #bdbdbd;
    text-align: center;
    margin-top: -4px;
    line-height: 1.4;
}

.eb-error {
    background: rgba(211, 47, 47, 0.16);
    border: 1px solid #ef5350;
    color: #ffcdd2;
    border-radius: 10px;
    padding: 10px 12px;
    font-size: 0.9rem;
    line-height: 1.45;
}

/* --- Top Navbar Profile Badge --- */
.eb-navbar-shell {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 10px;
    flex-wrap: wrap;
    width: 100%;
    padding: 4px 0;
}

.eb-profile-pill {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    background: rgba(45, 45, 49, 0.92);
    border: 1.5px solid #4B5563;
    border-radius: 999px;
    padding: 5px 14px 5px 6px;
    max-width: 100%;
    transition: border-color 0.2s ease;
}

.eb-profile-pill:hover {
    border-color: #9CA3AF;
}

.eb-profile-pill.is-guest {
    border-color: #4B5563;
    background: rgba(52, 46, 38, 0.9);
}

.eb-profile-pill.is-guest:hover {
    border-color: #9CA3AF;
}

.eb-avatar {
    width: 34px;
    height: 34px;
    border-radius: 50%;
    object-fit: cover;
    border: 1.5px solid #ff7043;
    flex-shrink: 0;
    display: block;
}

.eb-avatar-fallback {
    width: 34px;
    height: 34px;
    border-radius: 50%;
    background: linear-gradient(135deg, #ff5722, #ff8a65);
    color: #ffffff;
    font-size: 0.88rem;
    font-weight: 800;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    border: 1.5px solid rgba(255, 255, 255, 0.25);
}

.eb-avatar-fallback.is-guest {
    background: linear-gradient(135deg, #546e7a, #78909c);
}

.eb-user-meta {
    display: flex;
    flex-direction: column;
    min-width: 0;
    line-height: 1.2;
}

.eb-user-name {
    font-size: 0.92rem;
    font-weight: 700;
    color: #ffffff;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 180px;
}

.eb-user-sub {
    font-size: 0.76rem;
    color: #ffe0b2;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 190px;
}

.eb-nav-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
    padding: 8px 14px;
    border-radius: 999px;
    font-size: 0.88rem;
    font-weight: 650;
    cursor: pointer;
    border: 1.5px solid #4B5563;
    transition: border-color 0.2s ease, background-color 0.2s ease, box-shadow 0.2s ease;
    white-space: nowrap;
}

.eb-nav-btn:disabled {
    opacity: 0.65;
    cursor: not-allowed;
}

.eb-nav-btn:focus,
.eb-nav-btn:focus-visible {
    border-color: #9CA3AF;
    box-shadow: 0 0 0 2px rgba(156, 163, 175, 0.35);
    outline: none;
}

.eb-nav-btn-upgrade {
    background: #ffffff;
    color: #1f1f1f;
    border-color: #4B5563;
}

.eb-nav-btn-upgrade:hover:not(:disabled) {
    background: #f8f9fa;
    border-color: #9CA3AF;
    box-shadow: 0 2px 12px rgba(156, 163, 175, 0.3);
}

.eb-nav-btn-signout {
    background: rgba(52, 52, 56, 0.95);
    color: #ffffff;
    border-color: #4B5563;
}

.eb-nav-btn-signout:hover:not(:disabled) {
    background: rgba(75, 85, 99, 0.45);
    border-color: #9CA3AF;
    box-shadow: 0 0 12px rgba(156, 163, 175, 0.25);
}

.eb-nav-error {
    width: 100%;
    text-align: right;
    color: #ffcdd2;
    font-size: 0.82rem;
    margin-top: 2px;
}
"""

_AUTH_COMPONENT_JS = """
const FIREBASE_APP_URL = "https://www.gstatic.com/firebasejs/11.6.0/firebase-app.js";
const FIREBASE_AUTH_URL = "https://www.gstatic.com/firebasejs/11.6.0/firebase-auth.js";

const GUEST_ACTIVE_KEY = "guest_exambuddy_active";
const GUEST_DATA_KEY = "guest_exambuddy_workspace";

const GOOGLE_G_SVG = `
<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" style="flex-shrink:0;">
  <path fill="#4285F4" d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"/>
  <path fill="#34A853" d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"/>
  <path fill="#FBBC05" d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"/>
  <path fill="#EA4335" d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"/>
</svg>
`;

function getRuntime() {
    if (!window.__ebAuthRuntime) {
        window.__ebAuthRuntime = {
            initialized: false,
            initializing: false,
            ready: false,
            firebaseConfigured: false,
            firebaseApp: null,
            auth: null,
            authMod: null,
            googleProvider: null,
            inFlight: false,
            inFlightLabel: "",
            errorCode: null,
            errorMessage: null,
            lastSentAuthJson: "",
            lastGuestSyncVersion: -1,
            lastClearGuestNonce: 0,
            lastPendingSignOutNonce: 0,
            latestComponent: null,
            latestData: null,
            currentFirebaseUser: null,
            renderFn: null,
        };
    }
    return window.__ebAuthRuntime;
}

function readGuestWorkspace() {
    try {
        const raw = window.localStorage.getItem(GUEST_DATA_KEY);
        if (!raw) return null;
        return JSON.parse(raw);
    } catch (_) {
        return null;
    }
}

function writeGuestWorkspace(workspace) {
    try {
        window.localStorage.setItem(GUEST_ACTIVE_KEY, "1");
        window.localStorage.setItem(GUEST_DATA_KEY, JSON.stringify(workspace || {}));
    } catch (_) {}
}

function isGuestActive() {
    try {
        return window.localStorage.getItem(GUEST_ACTIVE_KEY) === "1";
    } catch (_) {
        return false;
    }
}

function clearGuestStorage() {
    try {
        for (const store of [window.localStorage, window.sessionStorage]) {
            const toRemove = [];
            for (let i = 0; i < store.length; i += 1) {
                const k = store.key(i);
                if (k && k.startsWith("guest_")) {
                    toRemove.push(k);
                }
            }
            toRemove.forEach((k) => store.removeItem(k));
        }
    } catch (_) {}
}

function emitAuthState(snapshot) {
    const rt = getRuntime();
    if (!rt.latestComponent) return;
    const serialized = JSON.stringify(snapshot);
    if (serialized === rt.lastSentAuthJson) return;
    rt.lastSentAuthJson = serialized;
    rt.latestComponent.setStateValue("auth", snapshot);
}

function emitAction(actionPayload) {
    const rt = getRuntime();
    if (!rt.latestComponent) return;
    rt.latestComponent.setTriggerValue("action", actionPayload);
}

async function buildSnapshotFromUser(fbUser) {
    const rt = getRuntime();
    if (fbUser) {
        let idToken = null;
        try {
            idToken = await fbUser.getIdToken();
        } catch (_) {
            idToken = null;
        }
        return {
            ready: true,
            firebaseConfigured: rt.firebaseConfigured,
            isAuthenticated: true,
            isGuest: false,
            uid: fbUser.uid || null,
            email: fbUser.email || null,
            displayName: fbUser.displayName || null,
            photoURL: fbUser.photoURL || null,
            idToken,
            errorCode: null,
            errorMessage: null,
            guestWorkspace: null,
        };
    }

    if (isGuestActive()) {
        return {
            ready: true,
            firebaseConfigured: rt.firebaseConfigured,
            isAuthenticated: true,
            isGuest: true,
            uid: null,
            email: null,
            displayName: "Guest Mode",
            photoURL: null,
            idToken: null,
            errorCode: null,
            errorMessage: null,
            guestWorkspace: readGuestWorkspace(),
        };
    }

    return {
        ready: true,
        firebaseConfigured: rt.firebaseConfigured,
        isAuthenticated: false,
        isGuest: false,
        uid: null,
        email: null,
        displayName: null,
        photoURL: null,
        idToken: null,
        errorCode: rt.errorCode,
        errorMessage: rt.errorMessage,
        guestWorkspace: null,
    };
}

function hasValidFirebaseConfig(cfg) {
    if (!cfg || typeof cfg !== "object") return false;
    for (const key of ["apiKey", "authDomain", "projectId"]) {
        const val = String(cfg[key] || "").trim();
        if (!val || val.toLowerCase().startsWith("your_") || val.toLowerCase().startsWith("<your")) {
            return false;
        }
    }
    return true;
}

async function ensureFirebaseInitialized(firebaseConfig) {
    const rt = getRuntime();
    rt.firebaseConfigured = hasValidFirebaseConfig(firebaseConfig);

    if (!rt.firebaseConfigured) {
        rt.initialized = true;
        rt.ready = true;
        const snap = await buildSnapshotFromUser(null);
        emitAuthState(snap);
        if (rt.renderFn) rt.renderFn();
        return;
    }

    if (rt.initialized || rt.initializing) {
        return;
    }
    rt.initializing = true;

    let safetyTimer = setTimeout(async () => {
        if (!rt.ready) {
            rt.ready = true;
            rt.initializing = false;
            rt.errorCode = "network-timeout";
            rt.errorMessage = "Authentication check timed out. Try again or continue as Guest.";
            const snap = await buildSnapshotFromUser(null);
            emitAuthState(snap);
            if (rt.renderFn) rt.renderFn();
        }
    }, 6000);

    try {
        const appMod = await import(FIREBASE_APP_URL);
        const authMod = await import(FIREBASE_AUTH_URL);

        const apps = appMod.getApps();
        const fbApp = apps.length > 0 ? apps[0] : appMod.initializeApp(firebaseConfig);
        const auth = authMod.getAuth(fbApp);

        try {
            await authMod.setPersistence(auth, authMod.browserLocalPersistence);
        } catch (_) {}

        const provider = new authMod.GoogleAuthProvider();
        provider.addScope("email");
        provider.addScope("profile");
        provider.setCustomParameters({ prompt: "select_account" });

        rt.firebaseApp = fbApp;
        rt.auth = auth;
        rt.authMod = authMod;
        rt.googleProvider = provider;
        rt.initialized = true;

        // If Python requested sign-out before login screen mounted, complete it first
        const pendingNonce = Number(rt.latestData?.pendingSignOutNonce || 0);
        if (pendingNonce > rt.lastPendingSignOutNonce) {
            rt.lastPendingSignOutNonce = pendingNonce;
            clearGuestStorage();
            try {
                await authMod.signOut(auth);
            } catch (_) {}
        }

        authMod.onIdTokenChanged(auth, async (fbUser) => {
            clearTimeout(safetyTimer);
            rt.initializing = false;
            rt.ready = true;
            rt.currentFirebaseUser = fbUser || null;
            const snap = await buildSnapshotFromUser(fbUser);
            emitAuthState(snap);
            if (rt.renderFn) rt.renderFn();
        });
    } catch (err) {
        clearTimeout(safetyTimer);
        rt.initializing = false;
        rt.ready = true;
        rt.errorCode = err?.code || "auth/network-request-failed";
        rt.errorMessage = err?.message || "Failed to initialize Google Authentication.";
        const snap = await buildSnapshotFromUser(null);
        emitAuthState(snap);
        if (rt.renderFn) rt.renderFn();
    }
}

async function handleGoogleLogin({ isUpgrade = false } = {}) {
    const rt = getRuntime();
    if (rt.inFlight) return;

    rt.errorCode = null;
    rt.errorMessage = null;

    if (!rt.firebaseConfigured || !rt.auth || !rt.authMod || !rt.googleProvider) {
        rt.errorCode = "missing-config";
        rt.errorMessage = "Google Sign-In is not configured yet. Add Firebase credentials in .env or .streamlit/secrets.toml, or use Guest Mode.";
        if (rt.renderFn) rt.renderFn();
        emitAction({
            type: "auth_error",
            nonce: Date.now(),
            errorCode: rt.errorCode,
            errorMessage: rt.errorMessage,
        });
        return;
    }

    rt.inFlight = true;
    rt.inFlightLabel = "Signing in with Google...";
    if (rt.renderFn) rt.renderFn();

    try {
        const result = await rt.authMod.signInWithPopup(rt.auth, rt.googleProvider);
        const fbUser = result.user;
        const idToken = await fbUser.getIdToken();
        const guestWorkspace = isUpgrade ? readGuestWorkspace() : null;

        if (!isUpgrade) {
            clearGuestStorage();
        } else {
            try {
                window.localStorage.removeItem(GUEST_ACTIVE_KEY);
            } catch (_) {}
        }

        rt.currentFirebaseUser = fbUser;
        rt.inFlight = false;
        rt.inFlightLabel = "";
        rt.errorCode = null;
        rt.errorMessage = null;

        const userPayload = {
            uid: fbUser.uid,
            email: fbUser.email || null,
            displayName: fbUser.displayName || null,
            photoURL: fbUser.photoURL || null,
            idToken,
        };

        const snap = await buildSnapshotFromUser(fbUser);
        emitAuthState(snap);
        emitAction({
            type: isUpgrade ? "guest_upgrade" : "google_login",
            nonce: Date.now(),
            user: userPayload,
            guestWorkspace,
        });
    } catch (err) {
        rt.inFlight = false;
        rt.inFlightLabel = "";
        rt.errorCode = err?.code || "auth/unknown";
        rt.errorMessage = err?.message || "Google sign-in failed.";
        if (rt.renderFn) rt.renderFn();
        emitAction({
            type: "auth_error",
            nonce: Date.now(),
            errorCode: rt.errorCode,
            errorMessage: rt.errorMessage,
        });
    }
}

async function handleGuestLogin() {
    const rt = getRuntime();
    if (rt.inFlight) return;
    rt.errorCode = null;
    rt.errorMessage = null;

    let existing = readGuestWorkspace();
    if (!existing) {
        existing = {
            currentSubject: "General Engineering",
            subjects: {
                "General Engineering": {
                    name: "General Engineering",
                    chatHistory: [],
                    checklist: { chk1: false, chk2: false, chk3: false, chk4: false },
                },
            },
        };
    }
    writeGuestWorkspace(existing);

    const snap = {
        ready: true,
        firebaseConfigured: rt.firebaseConfigured,
        isAuthenticated: true,
        isGuest: true,
        uid: null,
        email: null,
        displayName: "Guest Mode",
        photoURL: null,
        idToken: null,
        errorCode: null,
        errorMessage: null,
        guestWorkspace: existing,
    };
    emitAuthState(snap);
    emitAction({
        type: "guest_login",
        nonce: Date.now(),
        guestWorkspace: existing,
    });
}

async function handleSignOut() {
    const rt = getRuntime();
    if (rt.inFlight) return;
    rt.inFlight = true;
    rt.inFlightLabel = "Signing out...";
    rt.errorCode = null;
    rt.errorMessage = null;
    if (rt.renderFn) rt.renderFn();

    clearGuestStorage();
    if (rt.auth && rt.authMod) {
        try {
            await rt.authMod.signOut(rt.auth);
        } catch (_) {}
    }

    rt.currentFirebaseUser = null;
    rt.lastGuestSyncVersion = -1;
    rt.inFlight = false;
    rt.inFlightLabel = "";

    const snap = await buildSnapshotFromUser(null);
    emitAction({
        type: "signout",
        nonce: Date.now(),
    });
    emitAuthState(snap);
    if (rt.renderFn) rt.renderFn();
}

function mapFriendlyError(code, fallbackMsg) {
    const table = {
        "auth/popup-closed-by-user": "Sign-in cancelled because the Google popup was closed.",
        "auth/cancelled-popup-request": "Popup request was cancelled. Please click Continue with Google once.",
        "auth/popup-blocked": "Popup blocked by browser. Allow popups for this site and try again.",
        "auth/network-request-failed": "Network error contacting Google. Check your connection or continue as Guest.",
        "auth/unauthorized-domain": "Unauthorized domain for Google OAuth. Add this domain in Firebase Console -> Authentication -> Settings -> Authorized domains.",
        "auth/operation-not-allowed": "Google Sign-In is disabled in Firebase Console. Enable Google under Authentication -> Sign-in method.",
        "auth/invalid-api-key": "Invalid Firebase API key. Check .env or .streamlit/secrets.toml.",
        "auth/user-disabled": "This Google account is disabled.",
        "network-timeout": "Authentication check timed out. Try again or continue as Guest.",
        "missing-config": "Google Sign-In is not configured yet. Add Firebase credentials in .env or .streamlit/secrets.toml, or continue as Guest.",
    };
    return table[code] || fallbackMsg || "Authentication failed. Please try again.";
}

function renderLoginUI(root, data) {
    const rt = getRuntime();
    root.innerHTML = "";

    const box = document.createElement("div");
    box.className = "eb-login-box";

    if (!rt.ready) {
        const status = document.createElement("div");
        status.className = "eb-status-row";
        const spin = document.createElement("div");
        spin.className = "eb-spinner";
        const txt = document.createElement("span");
        txt.textContent = "Checking active session...";
        status.appendChild(spin);
        status.appendChild(txt);
        box.appendChild(status);
        root.appendChild(box);
        return;
    }

    const googleBtn = document.createElement("button");
    googleBtn.type = "button";
    googleBtn.className = "eb-btn eb-btn-google";
    googleBtn.disabled = rt.inFlight;
    if (rt.inFlight) {
        const sp = document.createElement("div");
        sp.className = "eb-spinner eb-spinner-dark";
        const lbl = document.createElement("span");
        lbl.textContent = rt.inFlightLabel || "Signing in...";
        googleBtn.appendChild(sp);
        googleBtn.appendChild(lbl);
    } else {
        googleBtn.innerHTML = GOOGLE_G_SVG;
        const lbl = document.createElement("span");
        lbl.textContent = "Continue with Google";
        googleBtn.appendChild(lbl);
    }
    googleBtn.onclick = () => handleGoogleLogin({ isUpgrade: false });
    box.appendChild(googleBtn);

    const googleHint = document.createElement("div");
    googleHint.className = "eb-hint";
    googleHint.textContent = "Sync subjects, chat history & checklists across devices.";
    box.appendChild(googleHint);

    const divider = document.createElement("div");
    divider.className = "eb-divider";
    divider.textContent = "or";
    box.appendChild(divider);

    const guestBtn = document.createElement("button");
    guestBtn.type = "button";
    guestBtn.className = "eb-btn eb-btn-guest";
    guestBtn.disabled = rt.inFlight;
    guestBtn.textContent = "Continue as Guest";
    guestBtn.onclick = () => handleGuestLogin();
    box.appendChild(guestBtn);

    const guestHint = document.createElement("div");
    guestHint.className = "eb-hint";
    guestHint.textContent = "Instant access • Progress saved locally for this visit only.";
    box.appendChild(guestHint);

    if (rt.errorCode || rt.errorMessage) {
        const errBox = document.createElement("div");
        errBox.className = "eb-error";
        errBox.textContent = mapFriendlyError(rt.errorCode, rt.errorMessage);
        box.appendChild(errBox);
    }

    root.appendChild(box);
}

function renderNavbarUI(root, data) {
    const rt = getRuntime();
    root.innerHTML = "";

    const user = data?.user || {};
    const isGuest = Boolean(user.isGuest);

    const shell = document.createElement("div");
    shell.className = "eb-navbar-shell";

    const pill = document.createElement("div");
    pill.className = "eb-profile-pill" + (isGuest ? " is-guest" : "");

    const makeFallbackAvatar = () => {
        const fallback = document.createElement("div");
        fallback.className = "eb-avatar-fallback" + (isGuest ? " is-guest" : "");
        fallback.textContent = user.initials || (isGuest ? "G" : "U");
        return fallback;
    };

    if (!isGuest && user.photoURL) {
        const img = document.createElement("img");
        img.className = "eb-avatar";
        img.src = user.photoURL;
        img.alt = user.displayName || "User avatar";
        img.referrerPolicy = "no-referrer";
        img.onerror = () => {
            if (img.parentNode) {
                img.parentNode.replaceChild(makeFallbackAvatar(), img);
            }
        };
        pill.appendChild(img);
    } else {
        pill.appendChild(makeFallbackAvatar());
    }

    const meta = document.createElement("div");
    meta.className = "eb-user-meta";

    const nameEl = document.createElement("div");
    nameEl.className = "eb-user-name";
    nameEl.textContent = isGuest ? "Guest Mode" : (user.displayName || "Google User");

    const subEl = document.createElement("div");
    subEl.className = "eb-user-sub";
    subEl.textContent = isGuest ? "Temporary local session" : (user.email || "Cloud Synced");

    meta.appendChild(nameEl);
    meta.appendChild(subEl);
    pill.appendChild(meta);
    shell.appendChild(pill);

    if (isGuest) {
        const upgradeBtn = document.createElement("button");
        upgradeBtn.type = "button";
        upgradeBtn.className = "eb-nav-btn eb-nav-btn-upgrade";
        upgradeBtn.disabled = rt.inFlight;
        if (rt.inFlight) {
            const sp = document.createElement("div");
            sp.className = "eb-spinner eb-spinner-dark";
            const lbl = document.createElement("span");
            lbl.textContent = "Connecting...";
            upgradeBtn.appendChild(sp);
            upgradeBtn.appendChild(lbl);
        } else {
            upgradeBtn.innerHTML = GOOGLE_G_SVG;
            const lbl = document.createElement("span");
            lbl.textContent = "Sign in to save progress";
            upgradeBtn.appendChild(lbl);
        }
        upgradeBtn.onclick = () => handleGoogleLogin({ isUpgrade: true });
        shell.appendChild(upgradeBtn);
    }

    const signOutBtn = document.createElement("button");
    signOutBtn.type = "button";
    signOutBtn.className = "eb-nav-btn eb-nav-btn-signout";
    signOutBtn.disabled = rt.inFlight;
    signOutBtn.textContent = isGuest ? "Exit Guest" : "Sign Out";
    signOutBtn.onclick = () => handleSignOut();
    shell.appendChild(signOutBtn);

    if (rt.errorCode || rt.errorMessage) {
        const errLine = document.createElement("div");
        errLine.className = "eb-nav-error";
        errLine.textContent = mapFriendlyError(rt.errorCode, rt.errorMessage);
        shell.appendChild(errLine);
    }

    root.appendChild(shell);
}

export default function(component) {
    const { data, parentElement } = component;
    const rt = getRuntime();
    rt.latestComponent = component;
    rt.latestData = data || {};

    let root = parentElement.querySelector(".eb-auth-root");
    if (!root) {
        root = document.createElement("div");
        root.className = "eb-auth-root";
        parentElement.appendChild(root);
    }

    const render = () => {
        const mode = rt.latestData?.mode || "login";
        if (mode === "navbar") {
            renderNavbarUI(root, rt.latestData);
        } else {
            renderLoginUI(root, rt.latestData);
        }
    };
    rt.renderFn = render;

    // Handle one-shot clear_guest command
    const clearNonce = Number(data?.clearGuestNonce || 0);
    if (clearNonce > rt.lastClearGuestNonce) {
        rt.lastClearGuestNonce = clearNonce;
        clearGuestStorage();
    }

    // Handle guest workspace sync from Python -> localStorage under guest_ namespace
    const guestSyncVersion = Number(data?.guestSyncVersion || -1);
    if (data?.mode === "navbar" && data?.user?.isGuest && guestSyncVersion > rt.lastGuestSyncVersion) {
        rt.lastGuestSyncVersion = guestSyncVersion;
        if (data?.guestWorkspaceToSave) {
            writeGuestWorkspace(data.guestWorkspaceToSave);
        }
    }

    // Handle pending signout command requested from Python (e.g., sidebar button)
    const pendingSignOutNonce = Number(data?.pendingSignOutNonce || 0);
    if (rt.initialized && pendingSignOutNonce > rt.lastPendingSignOutNonce) {
        rt.lastPendingSignOutNonce = pendingSignOutNonce;
        clearGuestStorage();
        if (rt.auth && rt.authMod) {
            rt.authMod.signOut(rt.auth).catch(() => {});
        }
    }

    render();
    ensureFirebaseInitialized(data?.firebaseConfig || {});

    return () => {
        if (rt.renderFn === render) {
            rt.renderFn = null;
        }
    };
}
"""


@st.cache_resource
def _get_auth_component():
    return st.components.v2.component(
        "exambuddy_auth_bridge",
        css=_AUTH_COMPONENT_CSS,
        js=_AUTH_COMPONENT_JS,
        isolate_styles=True,
    )


def _noop() -> None:
    return None


def mount_auth_bridge(
    *,
    mode: str,
    firebase_config: dict[str, str],
    user_dict: dict[str, Any] | None = None,
    guest_sync_version: int = 0,
    guest_workspace_to_save: dict[str, Any] | None = None,
    clear_guest_nonce: int = 0,
    pending_signout_nonce: int = 0,
) -> Any:
    """Mount the ExamBuddy auth & storage bridge component and return its state."""
    comp = _get_auth_component()
    return comp(
        key="exambuddy_auth_bridge",
        data={
            "mode": mode,
            "firebaseConfig": firebase_config,
            "user": user_dict,
            "guestSyncVersion": guest_sync_version,
            "guestWorkspaceToSave": guest_workspace_to_save,
            "clearGuestNonce": clear_guest_nonce,
            "pendingSignOutNonce": pending_signout_nonce,
        },
        default={"auth": None, "action": None},
        width="stretch",
        height="content",
        on_auth_change=_noop,
        on_action_change=_noop,
    )
