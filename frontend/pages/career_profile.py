import streamlit as st
from frontend.api_client.client import api_client

st.set_page_config(page_title="Career Profile | AI Career Agent", page_icon="👤", layout="wide")

st.title("👤 Career Profile & Agent Preferences")
st.markdown(
    "Synchronize your persistent candidate profile, target roles, "
    "location constraints, and notification alert thresholds with the Phase 2 database."
)

profile = api_client.get_career_profile()
if "error" in profile:
    st.warning(f"Backend unreachable or profile unavailable: {profile['error']}")
    profile = {
        "full_name": "Candidate",
        "email": "candidate@careeragent.local",
        "preferences": {
            "target_roles": ["AI Engineer"],
            "preferred_locations": ["Remote"],
            "remote_only": True,
            "min_alert_score": 75.0,
            "notification_channel": "in_app",
        },
    }

prefs = profile.get("preferences", {})

with st.form("career_profile_form"):
    c1, c2 = st.columns(2)
    with c1:
        full_name = st.text_input("Full Name", value=profile.get("full_name", "Candidate"))
        target_roles_str = st.text_input(
            "Target Job Roles (comma-separated)",
            value=", ".join(prefs.get("target_roles", ["AI Engineer"])),
        )
        remote_only = st.checkbox("Remote Positions Only", value=bool(prefs.get("remote_only", True)))

    with c2:
        email = st.text_input("Notification Email", value=profile.get("email", "candidate@careeragent.local"))
        locations_str = st.text_input(
            "Preferred Locations (comma-separated)",
            value=", ".join(prefs.get("preferred_locations", ["Remote"])),
        )
        channel = st.selectbox(
            "Notification Channel",
            options=["in_app", "email", "both"],
            index=["in_app", "email", "both"].index(prefs.get("notification_channel", "in_app"))
            if prefs.get("notification_channel", "in_app") in ["in_app", "email", "both"]
            else 0,
        )

    min_alert_score = st.slider(
        "Minimum Compatibility Alert Threshold (%)",
        min_value=50,
        max_value=95,
        value=int(prefs.get("min_alert_score", 75)),
    )

    submitted = st.form_submit_button("💾 Save Career Preferences", type="primary", use_container_width=True)

if submitted:
    payload = {
        "full_name": full_name.strip() or "Candidate",
        "email": email.strip() or "candidate@careeragent.local",
        "target_roles": [r.strip() for r in target_roles_str.split(",") if r.strip()],
        "preferred_locations": [loc.strip() for loc in locations_str.split(",") if loc.strip()],
        "remote_only": remote_only,
        "min_alert_score": float(min_alert_score),
        "notification_channel": channel,
    }
    res = api_client.update_career_profile(payload)
    if "error" in res:
        st.error(f"❌ Failed to save profile: {res['error']}")
    else:
        st.success("✅ Career profile & autonomous discovery preferences saved to database!")
