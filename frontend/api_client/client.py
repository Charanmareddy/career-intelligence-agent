import requests
from typing import Dict, Any, Optional

BACKEND_URL = "http://localhost:8000"

class BackendAPIClient:
    def __init__(self, base_url: str = BACKEND_URL):
        self.base_url = base_url.rstrip("/")

    def get(self, endpoint: str, params: Optional[Dict[str, Any]] = None, timeout: int = 15) -> Dict[str, Any]:
        """Generic GET helper targeting the FastAPI backend."""
        path = endpoint if endpoint.startswith("/api/v1") else f"/api/v1{endpoint if endpoint.startswith('/') else '/' + endpoint}"
        url = f"{self.base_url}{path}"
        try:
            resp = requests.get(url, params=params, timeout=timeout)
            if resp.status_code == 200:
                return resp.json()
            return {"error": resp.json().get("detail", f"HTTP {resp.status_code}")}
        except Exception as e:
            return {"error": str(e)}

    def post(self, endpoint: str, json: Optional[Dict[str, Any]] = None, files: Optional[Dict[str, Any]] = None, timeout: int = 60) -> Dict[str, Any]:
        """Generic POST helper targeting the FastAPI backend."""
        path = endpoint if endpoint.startswith("/api/v1") else f"/api/v1{endpoint if endpoint.startswith('/') else '/' + endpoint}"
        url = f"{self.base_url}{path}"
        try:
            resp = requests.post(url, json=json, files=files, timeout=timeout)
            if resp.status_code == 200:
                return resp.json()
            return {"error": resp.json().get("detail", f"HTTP {resp.status_code}")}
        except Exception as e:
            return {"error": str(e)}

    def put(self, endpoint: str, json: Optional[Dict[str, Any]] = None, timeout: int = 30) -> Dict[str, Any]:
        """Generic PUT helper targeting the FastAPI backend."""
        path = endpoint if endpoint.startswith("/api/v1") else f"/api/v1{endpoint if endpoint.startswith('/') else '/' + endpoint}"
        url = f"{self.base_url}{path}"
        try:
            resp = requests.put(url, json=json, timeout=timeout)
            if resp.status_code == 200:
                return resp.json()
            return {"error": resp.json().get("detail", f"HTTP {resp.status_code}")}
        except Exception as e:
            return {"error": str(e)}

    def check_health(self) -> Dict[str, Any]:
        try:
            resp = requests.get(f"{self.base_url}/health", timeout=5)
            if resp.status_code == 200:
                return resp.json()
            return {"status": "unhealthy", "error": f"HTTP {resp.status_code}"}
        except Exception as e:
            return {"status": "unreachable", "error": str(e)}

    def get_supported_formats(self) -> Dict[str, Any]:
        return self.get("/resumes/supported-formats")

    def upload_resume(self, file_name: str, file_bytes: bytes, mime_type: str) -> Dict[str, Any]:
        files = {"file": (file_name, file_bytes, mime_type)}
        resp = requests.post(f"{self.base_url}/api/v1/resumes/upload", files=files, timeout=30)
        if resp.status_code != 200:
            error_detail = resp.json().get("detail", "Upload failed")
            raise RuntimeError(f"Error {resp.status_code}: {error_detail}")
        return resp.json()

    def extract_structured_resume(self, resume_id: str) -> Dict[str, Any]:
        resp = requests.post(f"{self.base_url}/api/v1/resumes/{resume_id}/extract-structure", timeout=60)
        if resp.status_code != 200:
            error_detail = resp.json().get("detail", "Structured extraction failed")
            raise RuntimeError(f"Error {resp.status_code}: {error_detail}")
        return resp.json()

    # ─────────────────────────────────────────────────────────────────────────
    # Phase 2 Agentic API Helpers
    # ─────────────────────────────────────────────────────────────────────────

    def discover_jobs(
        self,
        resume_id: Optional[str] = None,
        target_role: str = "AI Engineer",
        location: str = "Remote",
        remote_only: bool = False,
        limit: int = 5,
    ) -> Dict[str, Any]:
        payload = {
            "resume_id": resume_id,
            "target_role": target_role,
            "location": location,
            "remote_only": remote_only,
            "limit": limit,
        }
        return self.post("/agent/discover-jobs", json=payload, timeout=45)

    def prepare_application(
        self,
        resume_id: str,
        job_id: str,
        user_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload = {
            "resume_id": resume_id,
            "job_id": job_id,
            "user_id": user_id,
        }
        return self.post("/agent/prepare-application", json=payload, timeout=60)

    def approve_application(
        self,
        application_id: str,
        approval_token: str,
    ) -> Dict[str, Any]:
        payload = {
            "application_id": application_id,
            "approval_token": approval_token,
        }
        return self.post("/agent/approve-application", json=payload, timeout=30)

    def list_applications(self, status_filter: Optional[str] = None) -> Dict[str, Any]:
        params = {"status_filter": status_filter} if status_filter else None
        return self.get("/agent/applications", params=params, timeout=15)

    def get_application_details(self, application_id: str) -> Dict[str, Any]:
        return self.get(f"/agent/applications/{application_id}", timeout=15)

    def reject_application(self, application_id: str, reason: str = "Declined during review.") -> Dict[str, Any]:
        return self.post(f"/agent/applications/{application_id}/reject", json={"reason": reason}, timeout=15)

    def export_application_docx(self, application_id: str) -> Dict[str, Any]:
        return self.post(f"/agent/applications/{application_id}/export-docx", timeout=30)

    def download_application_docx_bytes(self, application_id: str) -> Optional[bytes]:
        try:
            resp = requests.get(f"{self.base_url}/api/v1/agent/applications/{application_id}/download-docx", timeout=30)
            if resp.status_code == 200:
                return resp.content
        except Exception:
            pass
        return None

    def list_notifications(self, limit: int = 30) -> Dict[str, Any]:
        return self.get("/agent/notifications", params={"limit": limit}, timeout=15)

    def mark_notification_sent(self, notification_id: str) -> Dict[str, Any]:
        return self.post(f"/agent/notifications/{notification_id}/mark-sent", timeout=15)

    def run_discovery_sweep(
        self,
        resume_id: Optional[str] = None,
        target_role: str = "AI Engineer",
        location: str = "Remote",
        min_alert_score: float = 70.0,
    ) -> Dict[str, Any]:
        payload = {
            "resume_id": resume_id,
            "target_role": target_role,
            "location": location,
            "min_alert_score": min_alert_score,
        }
        return self.post("/agent/discovery-sweep", json=payload, timeout=45)

    def get_sweep_history(self) -> Dict[str, Any]:
        return self.get("/agent/discovery-sweep/history", timeout=15)

    def list_resumes(self, limit: int = 50) -> Dict[str, Any]:
        return self.get("/resumes", params={"limit": limit}, timeout=15)

    def get_career_profile(self) -> Dict[str, Any]:
        return self.get("/agent/profile", timeout=15)

    def update_career_profile(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self.put("/agent/profile", json=payload, timeout=15)

    def get_dashboard_summary(self) -> Dict[str, Any]:
        return self.get("/agent/dashboard-summary", timeout=15)



# Alias for backward and forward compatibility
APIClient = BackendAPIClient
api_client = BackendAPIClient()
