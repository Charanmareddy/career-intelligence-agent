"""
Job Discovery MCP Server
========================
Provides autonomous job discovery, search, filtering, and database indexing
tools conforming to the Model Context Protocol (MCP 2.x).
"""

import json
import uuid
import logging
from typing import Optional, List, Dict, Any
from mcp.server.mcpserver import MCPServer
from app.db.session import get_db_context
from app.db.repositories.job_repo import JobRepository

logger = logging.getLogger(__name__)

job_discovery_server = MCPServer("job-discovery-server")

# Standard industry benchmark templates for realistic job discovery simulation
SEED_JOB_TEMPLATES = [
    {
        "title": "AI Engineer (Generative AI & LLMs)",
        "company": "Cognitive Scale AI",
        "location": "Remote",
        "is_remote": True,
        "experience_years": 1.5,
        "mandatory_skills": ["Python", "LLMs", "Generative AI", "LangChain", "Vector Databases", "Prompt Engineering"],
        "preferred_skills": ["RAG", "PyTorch", "FastAPI", "Docker", "Document Processing"],
        "description": "Looking for an innovative AI Engineer to build generative AI workflows, RAG pipelines, and enterprise LLM integrations. Experience with Python, LangChain, embeddings, and API design required."
    },
    {
        "title": "Full Stack AI Applications Developer",
        "company": "Nexus Technologies",
        "location": "Bengaluru, India (Hybrid)",
        "is_remote": False,
        "experience_years": 2.0,
        "mandatory_skills": ["Python", "FastAPI", "React", "TypeScript", "PostgreSQL", "REST APIs"],
        "preferred_skills": ["TailwindCSS", "Docker", "LLM APIs", "Redis", "Celery"],
        "description": "Join our team to develop intelligent full-stack platforms powered by modern frontend technologies and robust Python backends."
    },
    {
        "title": "Backend Systems Engineer - Python",
        "company": "Apex Cloud Systems",
        "location": "Remote",
        "is_remote": True,
        "experience_years": 2.0,
        "mandatory_skills": ["Python", "FastAPI", "PostgreSQL", "AsyncIO", "Docker"],
        "preferred_skills": ["Redis", "RabbitMQ", "Microservices", "Kubernetes", "Pytest"],
        "description": "Seeking a Backend Engineer to design highly scalable distributed systems, async APIs, and database persistence layers."
    },
    {
        "title": "Data Scientist & Machine Learning Specialist",
        "company": "Quantix Intelligence",
        "location": "Remote",
        "is_remote": True,
        "experience_years": 2.0,
        "mandatory_skills": ["Python", "Scikit-Learn", "Pandas", "NumPy", "Machine Learning", "SQL"],
        "preferred_skills": ["Deep Learning", "TensorFlow", "PyTorch", "Model Evaluation", "MLOps"],
        "description": "Analyze multi-modal datasets, build predictive models, and deploy machine learning pipelines to production."
    },
    {
        "title": "Junior AI Engineer / Agentic Workflows",
        "company": "Aura AI Labs",
        "location": "Remote",
        "is_remote": True,
        "experience_years": 1.0,
        "mandatory_skills": ["Python", "AI Engineering", "LLM Integration", "Problem Solving", "Git"],
        "preferred_skills": ["FastAPI", "Streamlit", "Document Processing", "LangGraph"],
        "description": "Exciting entry-to-mid career opportunity to develop cutting-edge autonomous agents and LLM-assisted document intelligence tools."
    }
]


@job_discovery_server.tool()
async def search_jobs(
    query: str,
    location: str = "Remote",
    limit: int = 10,
    remote_only: bool = False
) -> str:
    """
    Searches for relevant jobs based on title, keywords, tech stack, or location.
    Queries the database and dynamically provisions matching industry postings if needed.
    Returns a JSON array of matching job records.
    """
    logger.info(f"MCP search_jobs invoked with query='{query}', location='{location}', limit={limit}")
    results: List[Dict[str, Any]] = []

    async with get_db_context() as session:
        repo = JobRepository(session)
        existing_jobs = await repo.list_active_jobs(limit=50)

        # Filter by keyword in title/description/company
        q_lower = query.lower()
        for job in existing_jobs:
            if remote_only and not job.is_remote:
                continue
            matches_title = q_lower in job.title.lower()
            matches_desc = q_lower in job.description.lower()
            matches_company = q_lower in job.company.lower()
            if matches_title or matches_desc or matches_company:
                reqs = job.requirements_json or {}
                results.append({
                    "id": job.id,
                    "title": job.title,
                    "company": job.company,
                    "location": job.location,
                    "is_remote": job.is_remote,
                    "mandatory_skills": reqs.get("mandatory_skills", []),
                    "preferred_skills": reqs.get("preferred_skills", []),
                    "experience_years": reqs.get("experience_years", 1.0),
                    "description_preview": job.description[:250] + "...",
                    "source": job.source,
                })

        # If database has fewer matches than desired limit, provision from seed templates
        if len(results) < limit:
            for tpl in SEED_JOB_TEMPLATES:
                if len(results) >= limit:
                    break
                if remote_only and not tpl["is_remote"]:
                    continue
                # Keyword check
                tpl_text = f"{tpl['title']} {tpl['description']} {' '.join(tpl['mandatory_skills'])}".lower()
                if any(term in tpl_text for term in q_lower.split() if len(term) > 2) or not q_lower.strip():
                    # Check if already added
                    if any(r["title"] == tpl["title"] and r["company"] == tpl["company"] for r in results):
                        continue
                    
                    reqs = {
                        "mandatory_skills": tpl["mandatory_skills"],
                        "preferred_skills": tpl["preferred_skills"],
                        "experience_years": tpl["experience_years"],
                        "education_requirement": "B.E./B.Tech or equivalent degree in CS/IT/AI/Data Science"
                    }
                    new_job = await repo.create_job(
                        title=tpl["title"],
                        company=tpl["company"],
                        description=tpl["description"],
                        requirements_json=reqs,
                        location=tpl["location"],
                        is_remote=tpl["is_remote"],
                        source="job_discovery_engine",
                        posting_url=f"https://careers.example.com/{uuid.uuid4().hex[:8]}"
                    )
                    results.append({
                        "id": new_job.id,
                        "title": new_job.title,
                        "company": new_job.company,
                        "location": new_job.location,
                        "is_remote": new_job.is_remote,
                        "mandatory_skills": tpl["mandatory_skills"],
                        "preferred_skills": tpl["preferred_skills"],
                        "experience_years": tpl["experience_years"],
                        "description_preview": new_job.description[:250] + "...",
                        "source": new_job.source,
                    })

    return json.dumps({"count": len(results), "jobs": results[:limit]}, indent=2)


@job_discovery_server.tool()
async def get_job_details(job_id: str) -> str:
    """
    Retrieves complete specifications, mandatory skills, preferred skills,
    and description for a specific job posting by ID.
    """
    async with get_db_context() as session:
        repo = JobRepository(session)
        job = await repo.get_by_id(job_id)
        if not job:
            return json.dumps({"error": f"Job posting with ID '{job_id}' was not found."}, indent=2)

        return json.dumps({
            "id": job.id,
            "title": job.title,
            "company": job.company,
            "location": job.location,
            "is_remote": job.is_remote,
            "description": job.description,
            "requirements": job.requirements_json,
            "source": job.source,
            "posting_url": job.posting_url,
            "active": job.active,
            "created_at": job.created_at.isoformat() if job.created_at else None,
        }, indent=2)


@job_discovery_server.tool()
async def save_discovered_job(
    title: str,
    company: str,
    description: str,
    mandatory_skills: list,
    preferred_skills: list,
    experience_years: float = 1.0,
    location: str = "Remote",
    is_remote: bool = True,
    source: str = "custom_discovery",
    posting_url: Optional[str] = None,
) -> str:
    """
    Saves and indexes a newly discovered job posting into the system database.
    """
    reqs = {
        "mandatory_skills": mandatory_skills,
        "preferred_skills": preferred_skills,
        "experience_years": experience_years,
    }
    async with get_db_context() as session:
        repo = JobRepository(session)
        job = await repo.create_job(
            title=title,
            company=company,
            description=description,
            requirements_json=reqs,
            location=location,
            is_remote=is_remote,
            source=source,
            posting_url=posting_url,
        )
        return json.dumps({
            "status": "created",
            "job_id": job.id,
            "title": job.title,
            "company": job.company,
        }, indent=2)


@job_discovery_server.tool()
async def list_active_jobs(limit: int = 20) -> str:
    """
    Lists active job postings currently available in the database.
    """
    async with get_db_context() as session:
        repo = JobRepository(session)
        jobs = await repo.list_active_jobs(limit=limit)
        items = [{
            "id": j.id,
            "title": j.title,
            "company": j.company,
            "location": j.location,
            "is_remote": j.is_remote,
            "created_at": j.created_at.isoformat() if j.created_at else None
        } for j in jobs]
        return json.dumps({"count": len(items), "jobs": items}, indent=2)
