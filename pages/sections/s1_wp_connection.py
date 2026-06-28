"""sections/s1_wp_connection.py

Renders the WordPress connection check tab (Tab 0).
Authenticates against the client's WP site using stored credentials
and caches the result in st.session_state.wp_auth_status[client_id].

No gating required — this is always the first step.
"""

import streamlit as st
from utils.wp import authenticate


def render_wp_connection(client_id: str, client: dict) -> None:
    """Render WordPress connection check UI for the given client."""
    st.subheader("🔌 WordPress Connection")

    password = client.get("wp_app_password", "").strip()
    cached_auth = st.session_state.wp_auth_status.get(client_id)

    # ── No password stored for this client ───────────────────────────────────
    if not password:
        st.warning(
            "No WordPress password found for this client. "
            "Please add one in Client Manager, or click 'Continue Anyway' to skip."
        )
        if st.button("Continue Anyway", key="wp_no_password_bypass"):
            st.session_state.wp_auth_status[client_id] = {
                "ok": False,
                "message": "Skipped — no password stored",
                "bypassed": True,
                "token": "",
            }
            st.rerun()
        return

    # ── Cached result exists ──────────────────────────────────────────────────
    if cached_auth is not None:
        if cached_auth.get("bypassed"):
            st.info("ℹ️ WordPress connection check was skipped for this client.")
            if st.button("Re-test Connection", key="retest_wp_bypassed"):
                del st.session_state.wp_auth_status[client_id]
                st.rerun()

        elif cached_auth.get("ok"):
            st.success(
                f"✅ {cached_auth.get('message', 'Connected')} — "
                f"{client.get('wp_url', '')}"
            )
            _, btn_col = st.columns([4, 1])
            with btn_col:
                if st.button("Re-test", key="retest_wp"):
                    del st.session_state.wp_auth_status[client_id]
                    st.rerun()

        else:
            st.error(f"❌ {cached_auth.get('message', 'Unknown error')}")
            st.warning(
                "Fix WordPress credentials in Client Manager before planning this cluster."
            )
            col1, col2 = st.columns(2)
            with col1:
                if st.button("Retry", key="retry_wp"):
                    del st.session_state.wp_auth_status[client_id]
                    st.rerun()
            with col2:
                if st.button("Continue Anyway", key="wp_skip"):
                    st.session_state.wp_auth_status[client_id] = {
                        "ok": False,
                        "message": "Skipped after error",
                        "bypassed": True,
                        "token": "",
                    }
                    st.rerun()
        return

    # ── Password present, no cached result — show test button ─────────────────
    if st.button("🔌 Test WordPress Connection", key="run_wp_test"):
        with st.spinner("Testing WordPress connection..."):
            ok, token_or_error = authenticate(
                client.get("wp_url", ""),
                client.get("wp_username", ""),
                password,
            )
        if ok:
            st.session_state.wp_auth_status[client_id] = {
                "ok": True,
                "message": f"Connected as {client.get('wp_username', '')}",
                "bypassed": False,
                "token": token_or_error,
            }
        else:
            st.session_state.wp_auth_status[client_id] = {
                "ok": False,
                "message": token_or_error,
                "bypassed": False,
                "token": "",
            }
        st.rerun()
    else:
        st.info("Click above to verify your WordPress connection before planning.")