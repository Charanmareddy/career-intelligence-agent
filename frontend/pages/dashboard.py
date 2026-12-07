import streamlit as st
import sys
from pathlib import Path

# Add frontend dir to path for imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from api_client.client import api_client

st.title("🎯 AI Career Intelligence Agent")
st.caption("AI-Powered Career Progression & Multi-Agent Intelligence Platform — Phase 1 & Phase 2 Active")

health = api_client.check_health()
summary = api_client.get_dashboard_summary()

col1, col2, col3, col4 = st.columns(4)

with col1:
    if health.get("status") == "healthy":
        st.success("🟢 Backend API: Connected")
    else:
        st.warning("🟡 Backend API: Disconnected / Start FastAPI on :8000")

with col2:
    st.info(f"📦 {health.get('phase', 'Phase 2 Active')}")

with col3:
    if "error" not in summary:
        st.metric("Resumes / Active Jobs", f"{summary.get('resumes_count', 0)} / {summary.get('active_jobs_count', 0)}")
    else:
        st.metric("Active Mode", "Phase 2 Agentic")

with col4:
    if "error" not in summary:
        st.metric(
            "Pending Approvals / Alerts",
            f"{summary.get('applications_awaiting_approval', 0)} / {summary.get('notifications_pending', 0)}",
        )
    else:
        st.metric("Human Gate", "Enabled")

if "error" not in summary:
    st.markdown("---")
    st.subheader("🔌 Active MCP Tool Servers")
    mcp_servers = summary.get("mcp_servers", {})
    if mcp_servers:
        cols = st.columns(len(mcp_servers))
        for idx, (srv_name, tools) in enumerate(mcp_servers.items()):
            with cols[idx]:
                st.markdown(f"**`{srv_name}`**")
                for t in tools:
                    st.caption(f"• `{t}`")

st.markdown("---")
st.subheader("Platform Workflow Overview")
col_p1, col_p2 = st.columns(2)

with col_p1:
    st.markdown("""
    ### ⚡ Phase 1 — Core AI Intelligence Engine
    1. **Resume Analyzer**: Upload PDF/DOCX resumes, inspect text, and extract typed Gemini profiles.
    2. **ATS Readiness Scoring**: Deterministic 7-category mathematical evaluation.
    3. **Job Matcher**: Hybrid RapidFuzz JD-Resume matching & curated designation benchmarks.
    4. **Career Profile**: Persistent target roles, locations, and alert threshold settings.
    """)

with col_p2:
    st.markdown("""
    ### 🤖 Phase 2 — Agentic Career Workflows
    1. **Job Discovery Agent**: Autonomous job board scanning & deterministic compatibility ranking.
    2. **Grounded Application Prep**: Anti-hallucination tailored resume, cover letter, and `.docx` export.
    3. **Application Tracker & Gate**: Mandatory cryptographic human approval before any submission.
    4. **Notifications & Sweeps**: Real-time alerts & background discovery sweeps.
    """)
