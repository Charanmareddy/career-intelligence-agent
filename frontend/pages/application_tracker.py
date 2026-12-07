"""
Application Tracker & Human-in-the-Loop Approval Center (Phase 2)
=================================================================
Allows candidates to inspect tailored resumes and cover letters drafted by
the Application Preparation Agent, export styled Word (.docx) files,
review audit trails, and explicitly approve or reject submissions.
"""

import streamlit as st
from frontend.api_client.client import api_client

st.set_page_config(page_title="Application Tracker | AI Career Agent", page_icon="📬", layout="wide")

st.markdown("# 📬 Application Tracker & Human Approval Gate")
st.markdown(
    "Review AI-drafted, strictly grounded application packages before anything is submitted. "
    "No external submission is ever permitted without your explicit approval token."
)

# ─────────────────────────────────────────────────────────────────────────────
# Status Filter & Refresh Controls
# ─────────────────────────────────────────────────────────────────────────────
col_f1, col_f2 = st.columns([3, 1])
with col_f1:
    status_choice = st.selectbox(
        "Filter by Application Status",
        options=["ALL", "AWAITING_APPROVAL", "SUBMITTED", "APPROVED", "REJECTED"],
        index=0,
    )
with col_f2:
    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("🔄 Refresh Applications", use_container_width=True):
        st.rerun()

apps_res = api_client.list_applications(status_filter=status_choice)

if "error" in apps_res:
    st.error(f"❌ Failed to load applications: {apps_res['error']}")
    st.stop()

applications = apps_res.get("applications", [])

if not applications:
    st.info(
        "📭 No applications found for this filter. "
        "Head to **Job Discovery Agent** to discover opportunities and click **Prepare Tailored Package**."
    )
    st.stop()

# ─────────────────────────────────────────────────────────────────────────────
# Summary Metrics
# ─────────────────────────────────────────────────────────────────────────────
m1, m2, m3, m4 = st.columns(4)
m1.metric("Total Shown", len(applications))
m2.metric("Awaiting Approval", sum(1 for a in applications if a["status"] == "AWAITING_APPROVAL"))
m3.metric("Submitted", sum(1 for a in applications if a["status"] == "SUBMITTED"))
m4.metric("Declined / Rejected", sum(1 for a in applications if a["status"] == "REJECTED"))

st.markdown("---")

# ─────────────────────────────────────────────────────────────────────────────
# Application List & Inspection Drawer
# ─────────────────────────────────────────────────────────────────────────────
STATUS_BADGE = {
    "AWAITING_APPROVAL": "🟡 AWAITING APPROVAL",
    "SUBMITTED": "🟢 SUBMITTED",
    "APPROVED": "🔵 APPROVED",
    "REJECTED": "🔴 REJECTED",
    "DRAFT": "⚪ DRAFT",
}

for app_item in applications:
    app_id = app_item["id"]
    badge = STATUS_BADGE.get(app_item["status"], app_item["status"])
    header = f"{badge} | **{app_item['job_title']}** — *{app_item['company']}* (`{app_id[:8]}...`)"

    with st.expander(header, expanded=(app_item["status"] == "AWAITING_APPROVAL")):
        details = api_client.get_application_details(app_id)
        if "error" in details:
            st.error(f"Could not load application details: {details['error']}")
            continue

        c1, c2, c3 = st.columns(3)
        c1.write(f"**Application ID:** `{details['id']}`")
        c2.write(f"**Location:** {details.get('location', 'Remote')}")
        c3.write(f"**Created:** {details.get('created_at', 'N/A')}")

        tab_resume, tab_cover, tab_audit = st.tabs([
            "📄 Tailored Resume (Grounded)",
            "✉️ Cover Letter",
            "🛡️ Audit Trail & Export",
        ])

        with tab_resume:
            md_content = details.get("tailored_resume_markdown") or "_No tailored resume generated._"
            st.markdown(md_content)

        with tab_cover:
            cl_content = details.get("cover_letter_text") or "_No cover letter generated._"
            st.text_area("Cover Letter Draft", value=cl_content, height=240, key=f"cl_{app_id}")

        with tab_audit:
            st.json(details.get("audit_trail", []))
            doc_col1, doc_col2 = st.columns([1, 2])
            with doc_col1:
                if st.button("📥 Generate & Prepare .DOCX", key=f"exp_{app_id}"):
                    exp_res = api_client.export_application_docx(app_id)
                    if "error" in exp_res:
                        st.error(exp_res["error"])
                    else:
                        st.success(f"Exported `{exp_res.get('filename')}` ({exp_res.get('file_size_bytes')} bytes)")
                        docx_bytes = api_client.download_application_docx_bytes(app_id)
                        if docx_bytes:
                            st.download_button(
                                label="⬇️ Download Word Document (.docx)",
                                data=docx_bytes,
                                file_name=exp_res.get("filename", "tailored_resume.docx"),
                                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                key=f"dl_{app_id}",
                            )

        # Human-in-the-Loop Gate Controls
        if details["status"] == "AWAITING_APPROVAL":
            st.markdown("---")
            st.markdown("#### 🔐 Human-in-the-Loop Authorization Gate")
            token_default = details.get("approval_token") or ""
            st.caption(f"Issued One-Time Approval Token: `{token_default}`")

            g1, g2 = st.columns([2, 1])
            with g1:
                entered_token = st.text_input(
                    "Confirm Approval Token to Authorize Submission",
                    value=token_default,
                    key=f"tok_{app_id}",
                )
            with g2:
                reject_reason = st.text_input(
                    "Rejection Note (if declining)",
                    value="Not aligned with current career target.",
                    key=f"rej_note_{app_id}",
                )

            b1, b2 = st.columns(2)
            with b1:
                if st.button("✅ Approve & Submit Application", type="primary", key=f"approve_{app_id}", use_container_width=True):
                    res = api_client.approve_application(app_id, entered_token.strip())
                    if "error" in res:
                        st.error(f"❌ Authorization Rejected: {res['error']}")
                    else:
                        st.success(f"🎉 Submitted! Receipt: `{res.get('confirmation_receipt')}`")
                        st.rerun()
            with b2:
                if st.button("🚫 Reject / Decline Draft", type="secondary", key=f"reject_{app_id}", use_container_width=True):
                    rej_res = api_client.reject_application(app_id, reason=reject_reason)
                    if "error" in rej_res:
                        st.error(f"Error: {rej_res['error']}")
                    else:
                        st.warning("Draft marked as REJECTED.")
                        st.rerun()
