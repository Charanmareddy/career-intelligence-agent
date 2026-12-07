"""
Autonomous Job Discovery & Compatibility Matcher (Phase 2)
==========================================================
Scans job boards and market databases via the Job Discovery MCP Server,
runs hybrid RapidFuzz ATS matching against candidate resume,
and lets candidates prepare tailored application drafts.
"""

import streamlit as st
from frontend.api_client.client import api_client

st.set_page_config(page_title="Job Discovery | AI Career Agent", page_icon="🔍", layout="wide")

st.markdown("# 🔍 Autonomous Job Discovery & Matching Agent")
st.markdown(
    "Proactively searches active positions, benchmarks compatibility using "
    "deterministic ATS scoring, and identifies top-tier career opportunities."
)

# Active resume context & stored resume lookup
active_resume_id = st.session_state.get("resume_id", "")
resumes_res = api_client.list_resumes()
stored_resumes = resumes_res.get("resumes", []) if isinstance(resumes_res, dict) else []

if not active_resume_id and stored_resumes:
    active_resume_id = stored_resumes[0]["resume_id"]
    st.session_state["resume_id"] = active_resume_id

if active_resume_id:
    st.info(f"📋 **Active Candidate Resume ID:** `{active_resume_id}` (Matches will be automatically benchmarked against this resume)")
else:
    st.warning("⚠️ No active resume detected in session. Upload one in the Resume Analyzer or enter a Resume ID below.")

# ─────────────────────────────────────────────────────────────────────────────
# Search Controls
# ─────────────────────────────────────────────────────────────────────────────
with st.container():
    col1, col2, col3 = st.columns([2, 1, 1])

    with col1:
        target_role = st.selectbox(
            "Target Role / Specialization",
            options=[
                "AI Engineer",
                "Full Stack AI Applications Developer",
                "Backend Systems Engineer - Python",
                "Data Scientist & Machine Learning Specialist",
                "Junior AI Engineer / Agentic Workflows",
                "Cloud & DevOps Engineer",
            ],
            index=0,
        )

    with col2:
        location_pref = st.selectbox(
            "Location Preference",
            options=["Remote", "Bengaluru, India", "Hyderabad, India", "Any Location"],
            index=0,
        )

    with col3:
        max_jobs = st.slider("Max Opportunities", min_value=1, max_value=10, value=5)

    c1, c2 = st.columns([2, 2])
    with c1:
        custom_resume_id = st.text_input("Resume ID (Optional)", value=active_resume_id)
    with c2:
        remote_only = st.checkbox("Remote Positions Only", value=True)

    run_search = st.button("🚀 Run Autonomous Discovery Agent", type="primary", use_container_width=True)

# ─────────────────────────────────────────────────────────────────────────────
# Search Execution
# ─────────────────────────────────────────────────────────────────────────────
if run_search:
    target_res_id = custom_resume_id.strip() or active_resume_id
    if target_res_id:
        st.session_state["resume_id"] = target_res_id

    with st.spinner(f"Agent scanning market for '{target_role}' opportunities and computing compatibility..."):
        res = api_client.discover_jobs(
            resume_id=target_res_id if target_res_id else None,
            target_role=target_role,
            location=location_pref,
            remote_only=remote_only,
            limit=max_jobs,
        )

        if "error" in res:
            st.error(f"❌ Discovery Error: {res['error']}")
        else:
            st.session_state["discovered_results"] = res
            st.success(f"✅ Found and benchmarked {res.get('count', 0)} matching opportunities!")

# ─────────────────────────────────────────────────────────────────────────────
# Results Display
# ─────────────────────────────────────────────────────────────────────────────
discovered_data = st.session_state.get("discovered_results")
if discovered_data:
    matches = discovered_data.get("matches", [])
    jobs = discovered_data.get("discovered_jobs", [])

    st.markdown("---")
    st.markdown(f"### 🎯 Top Career Opportunities for **{discovered_data.get('target_role', 'Specialist')}**")

    display_items = matches if matches else jobs

    for idx, item in enumerate(display_items):
        job_id = item.get("job_id") or item.get("id")
        title = item.get("title", "Position")
        company = item.get("company", "Company")
        location = item.get("location", "Remote")
        score = item.get("overall_match_score")
        tier = item.get("match_tier", "Evaluated")
        mandatory_rate = item.get("mandatory_skills_match_rate")

        with st.container():
            col_a, col_b = st.columns([3, 1])

            with col_a:
                st.markdown(f"#### {idx + 1}. **{title}** — *{company}*")
                badge_color = "green" if "Remote" in location else "blue"
                st.caption(f"📍 Location: `{location}` | Job ID: `{job_id}`")

                # Match Metrics (if scored)
                if score is not None:
                    metric_col1, metric_col2, metric_col3 = st.columns(3)
                    with metric_col1:
                        st.metric("Overall Match", f"{score:.1f}%")
                    with metric_col2:
                        st.metric("Match Tier", tier)
                    with metric_col3:
                        mand_pct = f"{mandatory_rate * 100:.0f}%" if mandatory_rate is not None else "N/A"
                        st.metric("Mandatory Skills", mand_pct)

                    # Skills Tags
                    matched_skills = item.get("matched_skills", [])
                    missing_skills = item.get("missing_skills", [])

                    if matched_skills:
                        st.markdown(
                            "**✅ Matched Skills:** " + " ".join([f"`{s}`" for s in matched_skills[:6]])
                        )
                    if missing_skills:
                        st.markdown(
                            "**⚠️ Missing / Gaps:** " + " ".join([f"`{s}`" for s in missing_skills[:4]])
                        )

            with col_b:
                st.markdown("<br>", unsafe_allow_html=True)
                prep_btn_key = f"prep_btn_{job_id}_{idx}"
                if st.button("📝 Prepare Tailored Package", key=prep_btn_key, use_container_width=True):
                    current_res_id = st.session_state.get("resume_id", "")
                    if not current_res_id:
                        st.error("Please provide or upload a Resume ID first!")
                    else:
                        with st.spinner("Drafting grounded resume, cover letter, and requesting approval token..."):
                            prep_res = api_client.prepare_application(
                                resume_id=current_res_id,
                                job_id=job_id,
                            )
                            if "error" in prep_res:
                                st.error(f"Error: {prep_res['error']}")
                            else:
                                st.success("✅ Application drafted! Token generated.")
                                st.info(f"**Approval Token:** `{prep_res.get('approval_token')}`")
                                st.markdown("👉 Head over to the **Application & Approval Center** to review and submit!")

            st.divider()
