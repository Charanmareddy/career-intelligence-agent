# AI Career Intelligence Agent

An enterprise-grade, production AI career platform built across two phases:
**Resume Analysis → ATS Scoring → Job Matching → Proactive Discovery → Notification → Application Preparation → Human Approval Gate → Tracking.**

---

## Architecture Overview

- **Presentation Layer**: Streamlit multi-page UI (`st.navigation`, `st.Page`) covering both Phase 1 Core Engine and Phase 2 Agentic Workflows.
- **API & Core Layer**: FastAPI (`/api/v1`) with Pydantic v2 schemas, lifespan-managed async database initialization, and REST endpoints for both deterministic workflows and multi-agent orchestration.
- **Persistence Layer**: SQLAlchemy 2.0 Async + Alembic migrations supporting PostgreSQL (`asyncpg`) with automatic resilient fallback to local SQLite (`aiosqlite`).
- **Tool Integration Layer (MCP 2.x)**: 4 Model Context Protocol servers (`job_discovery`, `document_generation`, `notification`, `application_integration`) managed via `MCPClientManager`.
- **Multi-Agent Orchestration**: LangGraph `StateGraph` (`orchestrator`, `job_discovery`, `application_prep`, `submission_gate`) with memory checkpointing and strict human-in-the-loop approval tokens (`appr_...`).
- **AI & Scoring Engine**: Official Google GenAI SDK (`google-genai`) with structured JSON outputs (`temperature=0.0`), deterministic 7-category weighted ATS scoring, and RapidFuzz hybrid JD matching.

---

## Milestone Status

### Phase 1 — Core AI Intelligence Engine (Complete)
- [x] **Milestone 1**: Project Foundation, Architecture Specifications (`docs/architecture/`), PDF/DOCX Parser, Secure Storage.
- [x] **Milestone 2**: Gemini Structured Information Extraction, Typed Pydantic Schemas, Post-Validation Sanitizer.
- [x] **Milestone 3**: Deterministic 7-Category ATS Readiness Scoring Engine & Evidence-Backed Recommendation Generator.
- [x] **Milestone 4**: Job Description Extraction & Hybrid JD-Resume Matching Engine.
- [x] **Milestone 5**: Benchmark Role Designation Matching.
- [x] **Milestone 6**: Phase 1 Evaluation Gate (`docs/phase_1_evaluation_report.md`).

### Phase 2 — Agentic Career Intelligence (Complete)
- [x] **Milestone 7**: Database Layer (`SQLAlchemy 2.0` Async ORM, 5 Repositories, `Alembic` migrations, automatic Postgres/SQLite fallback).
- [x] **Milestone 8**: FastMCP Tool Integration Layer (`job_discovery`, `document_generation`, `notification`, `application_integration`, `MCPClientManager`).
- [x] **Milestone 9**: LangGraph Multi-Agent Architecture (`CareerAgentState`, Orchestrator, Job Discovery Agent, Grounded Application Prep, Human-in-the-Loop Gate).
- [x] **Milestone 10**: Phase 2 REST API (`/api/v1/agent/*`), Background Discovery Scheduler, and Full Streamlit Phase 2 UI (`Job Discovery Agent`, `Application & Approval Center`, `Notifications & Sweeps`, `Career Profile`).
- [x] **81/81 Automated Tests Passing** across Phase 1 & Phase 2 (`pytest backend/tests -v --timeout=45`).

---

## Quickstart

### 1. Configure Environment
```bash
cp .env.example .env
# Add your GEMINI_API_KEY (and optional DATABASE_URL / REDIS_URL)
```

### 2. Run Full Test Suite
```powershell
$env:PYTHONPATH="backend"
pytest backend/tests -v --timeout=45
```

### 3. Start FastAPI Backend
```bash
uvicorn app.main:app --app-dir backend --reload --port 8000
```

### 4. Start Streamlit Frontend
```powershell
$env:PYTHONPATH="."
streamlit run frontend/streamlit_app.py
```
