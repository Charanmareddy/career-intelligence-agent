"""
Milestone 10: Phase 2 Agentic API & End-to-End Persistence Test Suite
======================================================================
Tests all Phase 2 FastAPI endpoints (/api/v1/agent/*) and resume DB persistence:
1. Resume upload -> DB persistence & listing (/api/v1/resumes)
2. Autonomous job discovery & scoring (/api/v1/agent/discover-jobs)
3. Application preparation, detail inspection, .docx export, and approval/rejection gate
4. Autonomous background discovery sweep & notifications (/api/v1/agent/discovery-sweep, /notifications)
5. Career profile persistence (/api/v1/agent/profile) & dashboard summary (/api/v1/agent/dashboard-summary)
"""

import io
import fitz
import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from app.services.resume_analysis.extractor import extraction_service


def create_synthetic_pdf(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture(scope="module")
def api_client():
    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="module")
def persisted_resume_id(api_client):
    content = (
        "Aarav Nair\n"
        "AI Engineer\n"
        "aarav.nair@example.com | +91 9876543210 | Bengaluru\n\n"
        "Summary:\n"
        "AI Engineer skilled in Python, LLMs, LangChain, Generative AI, FastAPI, Docker, and PostgreSQL.\n\n"
        "Skills:\n"
        "Python, FastAPI, LangChain, LangGraph, Generative AI, LLMs, Vector Databases, Prompt Engineering, Docker\n\n"
        "Experience:\n"
        "AI Engineer at NeuralStack (2023 - Present)\n"
        "- Built RAG pipelines and FastAPI microservices handling 10k reqs/day.\n\n"
        "Projects:\n"
        "Career Intelligence Agent (Python, FastAPI, LangGraph)\n"
        "- Implemented ATS scoring and deterministic job matching.\n\n"
        "Education:\n"
        "B.E. in Artificial Intelligence and Data Science, SJCIT, 2023\n"
    )
    pdf_bytes = create_synthetic_pdf(content)
    res = api_client.post(
        "/api/v1/resumes/upload",
        files={"file": ("aarav_resume.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
    )
    assert res.status_code == 200
    resume_id = res.json()["resume_id"]

    synthetic_profile = extraction_service.create_synthetic_profile(
        name="Aarav Nair",
        title="AI Engineer",
        skills=["Python", "FastAPI", "LangChain", "LangGraph", "Generative AI", "LLMs", "Vector Databases", "Docker"],
    )
    with patch.object(extraction_service, "extract_from_text", return_value=synthetic_profile):
        ext_res = api_client.post(f"/api/v1/resumes/{resume_id}/extract-structure")
        assert ext_res.status_code == 200
    return resume_id


def test_resume_persisted_and_listed(api_client, persisted_resume_id):
    list_res = api_client.get("/api/v1/resumes")
    assert list_res.status_code == 200
    data = list_res.json()
    ids = [r["resume_id"] for r in data["resumes"]]
    assert persisted_resume_id in ids


def test_agent_discover_jobs_and_application_approval_flow(api_client, persisted_resume_id):
    # 1. Discover jobs
    disc_res = api_client.post(
        "/api/v1/agent/discover-jobs",
        json={"resume_id": persisted_resume_id, "target_role": "AI Engineer", "location": "Remote", "limit": 3},
    )
    assert disc_res.status_code == 200
    disc_data = disc_res.json()
    assert disc_data["count"] > 0
    selected_job_id = disc_data["selected_job_id"]
    assert selected_job_id is not None

    # 2. Prepare application package (must halt at AWAITING_APPROVAL)
    prep_res = api_client.post(
        "/api/v1/agent/prepare-application",
        json={"resume_id": persisted_resume_id, "job_id": selected_job_id},
    )
    assert prep_res.status_code == 200
    prep_data = prep_res.json()
    assert prep_data["status"] == "AWAITING_APPROVAL"
    app_id = prep_data["application_id"]
    token = prep_data["approval_token"]
    assert token.startswith("appr_")
    assert len(prep_data["tailored_resume_markdown"]) > 50
    assert len(prep_data["cover_letter_text"]) > 50

    # 3. Inspect full application details & export .docx
    detail_res = api_client.get(f"/api/v1/agent/applications/{app_id}")
    assert detail_res.status_code == 200
    assert detail_res.json()["status"] == "AWAITING_APPROVAL"

    export_res = api_client.post(f"/api/v1/agent/applications/{app_id}/export-docx")
    assert export_res.status_code == 200
    assert export_res.json()["status"] == "exported"
    assert export_res.json()["file_size_bytes"] > 0

    # 4. Reject forged token
    bad_approve = api_client.post(
        "/api/v1/agent/approve-application",
        json={"application_id": app_id, "approval_token": "appr_wrong_token"},
    )
    assert bad_approve.status_code == 403

    # 5. Approve with valid token
    good_approve = api_client.post(
        "/api/v1/agent/approve-application",
        json={"application_id": app_id, "approval_token": token},
    )
    assert good_approve.status_code == 200
    assert good_approve.json()["status"] == "SUBMITTED"
    assert good_approve.json()["confirmation_receipt"].startswith("REC-")


def test_agent_reject_application_flow(api_client, persisted_resume_id):
    disc_res = api_client.post(
        "/api/v1/agent/discover-jobs",
        json={"resume_id": persisted_resume_id, "target_role": "AI Engineer", "limit": 2},
    )
    job_id = disc_res.json()["selected_job_id"]
    prep_res = api_client.post(
        "/api/v1/agent/prepare-application",
        json={"resume_id": persisted_resume_id, "job_id": job_id},
    )
    app_id = prep_res.json()["application_id"]

    rej_res = api_client.post(
        f"/api/v1/agent/applications/{app_id}/reject",
        json={"reason": "Salary band mismatch"},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["status"] == "REJECTED"


def test_discovery_sweep_and_notifications(api_client, persisted_resume_id):
    sweep_res = api_client.post(
        "/api/v1/agent/discovery-sweep",
        json={
            "resume_id": persisted_resume_id,
            "target_role": "AI Engineer",
            "location": "Remote",
            "min_alert_score": 50.0,
        },
    )
    assert sweep_res.status_code == 200
    sweep_data = sweep_res.json()
    assert sweep_data["status"] == "completed"
    assert sweep_data["total_discovered"] > 0

    hist_res = api_client.get("/api/v1/agent/discovery-sweep/history")
    assert hist_res.status_code == 200
    assert len(hist_res.json()["history"]) >= 1

    notif_res = api_client.get("/api/v1/agent/notifications")
    assert notif_res.status_code == 200
    notifs = notif_res.json()["notifications"]
    assert len(notifs) >= 1

    first_id = notifs[0]["id"]
    ack_res = api_client.post(f"/api/v1/agent/notifications/{first_id}/mark-sent")
    assert ack_res.status_code == 200
    assert ack_res.json()["status"] == "SENT"


def test_profile_and_dashboard_summary(api_client):
    put_res = api_client.put(
        "/api/v1/agent/profile",
        json={
            "full_name": "Aarav Nair",
            "email": "aarav@example.com",
            "target_roles": ["AI Engineer", "ML Systems Engineer"],
            "preferred_locations": ["Remote", "Bengaluru"],
            "remote_only": True,
            "min_alert_score": 80.0,
            "notification_channel": "both",
        },
    )
    assert put_res.status_code == 200
    assert put_res.json()["full_name"] == "Aarav Nair"

    get_res = api_client.get("/api/v1/agent/profile")
    assert get_res.status_code == 200
    assert get_res.json()["preferences"]["min_alert_score"] == 80.0

    dash_res = api_client.get("/api/v1/agent/dashboard-summary")
    assert dash_res.status_code == 200
    dash = dash_res.json()
    assert "mcp_servers" in dash
    assert "job_discovery" in dash["mcp_servers"]
    assert "application_integration" in dash["mcp_servers"]
