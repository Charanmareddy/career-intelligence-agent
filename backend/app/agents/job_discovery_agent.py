"""
Job Discovery & Compatibility Agent
===================================
Specialized agent node responsible for scanning job boards (via MCP),
benchmarking compatibility with candidate's structured resume, and ranking top matches.
"""

import logging
from typing import Dict, Any, List, Optional
from app.agents.state import CareerAgentState
from app.mcp.client_manager import mcp_client_manager
from app.db.session import get_db_context
from app.db.repositories.resume_repo import ResumeRepository
from app.services.job_matching.matcher import job_matcher
from app.schemas.job_matching import ExtractedJobRequirements
from app.schemas.structured_resume import (
    StructuredResume,
    ContactInformation,
    SkillsInventory,
    WorkExperienceItem,
    ProjectItem,
    EducationItem,
    CertificationItem,
)

logger = logging.getLogger(__name__)


def _to_structured_resume(data: Dict[str, Any]) -> StructuredResume:
    """Converts a dictionary profile into a validated StructuredResume object."""
    try:
        return StructuredResume.model_validate(data)
    except Exception:
        # Construct defensively from flexible dictionary format
        raw_contact = data.get("contact_info", {})
        contact = ContactInformation(
            full_name=raw_contact.get("full_name") or raw_contact.get("name") or "Candidate",
            email=raw_contact.get("email"),
            phone=raw_contact.get("phone"),
            location=raw_contact.get("location"),
            linkedin_url=raw_contact.get("linkedin_url") or raw_contact.get("linkedin"),
            github_url=raw_contact.get("github_url") or raw_contact.get("github"),
            portfolio_url=raw_contact.get("portfolio_url") or raw_contact.get("portfolio"),
        )

        raw_skills = data.get("skills", {})
        skills = SkillsInventory(
            languages=raw_skills.get("languages", []),
            frameworks_and_libraries=raw_skills.get("frameworks_and_libraries", []) or raw_skills.get("frameworks", []),
            databases=raw_skills.get("databases", []),
            cloud_and_devops=raw_skills.get("cloud_and_devops", []),
            ai_ml_tools=raw_skills.get("ai_ml_tools", []) or raw_skills.get("ai_tools", []),
            developer_tools=raw_skills.get("developer_tools", []) or raw_skills.get("technical_skills", []) or raw_skills.get("tools_and_platforms", []),
            soft_skills=raw_skills.get("soft_skills", []),
        )

        work_exp = []
        for we in data.get("work_experience", []):
            work_exp.append(WorkExperienceItem(
                job_title=we.get("job_title", "Engineer"),
                company=we.get("company", "Company"),
                location=we.get("location"),
                start_date=we.get("start_date") or we.get("duration"),
                end_date=we.get("end_date"),
                responsibilities_and_achievements=we.get("responsibilities_and_achievements", []) or we.get("responsibilities", []),
                technologies_used=we.get("technologies_used", []) or we.get("technologies", []),
            ))

        projects = []
        for p in data.get("projects", []):
            projects.append(ProjectItem(
                project_title=p.get("project_title") or p.get("name") or "Project",
                description=p.get("description", ""),
                technologies_used=p.get("technologies_used", []) or p.get("technologies", []),
                key_outcomes=p.get("key_outcomes", []) or p.get("outcomes", []),
            ))

        education = []
        for ed in data.get("education", []):
            education.append(EducationItem(
                institution=ed.get("institution", "University"),
                degree=ed.get("degree", "Degree"),
                field_of_study=ed.get("field_of_study", "Computer Science"),
                graduation_year=str(ed.get("graduation_year", "")),
            ))

        certifications = []
        for c in data.get("certifications", []):
            certifications.append(CertificationItem(
                name=c.get("name", "Certification"),
                issuing_organization=c.get("issuing_organization") or c.get("issuer") or "Organization",
            ))

        return StructuredResume(
            contact_info=contact,
            professional_summary=data.get("professional_summary"),
            skills=skills,
            work_experience=work_exp,
            projects=projects,
            education=education,
            certifications=certifications,
        )


async def job_discovery_node(state: CareerAgentState) -> Dict[str, Any]:
    """
    Autonomous node that searches active listings via the Job Discovery MCP Server
    and deterministically scores compatibility against candidate's profile.
    """
    query = state.get("target_role") or "Software Engineer"
    prefs = state.get("preferences") or {}
    location = prefs.get("location", "Remote")
    limit = prefs.get("limit", 5)
    remote_only = prefs.get("remote_only", False)

    logger.info(f"Job Discovery Node activated for role '{query}', location '{location}'")

    try:
        search_res = await mcp_client_manager.call_tool(
            "job_discovery",
            "search_jobs",
            {"query": query, "location": location, "limit": limit, "remote_only": remote_only}
        )
    except Exception as e:
        logger.error(f"MCP search_jobs failed: {e}")
        return {
            "errors": state.get("errors", []) + [f"Job search failed: {str(e)}"],
            "current_step": "JOB_DISCOVERY_ERROR",
        }

    discovered = search_res.get("jobs", []) if isinstance(search_res, dict) else []
    resume_id = state.get("resume_id")

    top_matches: List[Dict[str, Any]] = []

    # If resume_id is available, compute deterministic ATS match score for each discovered role
    if resume_id:
        async with get_db_context() as session:
            resume_repo = ResumeRepository(session)
            resume_record = await resume_repo.get_by_id(resume_id)

            if resume_record and resume_record.structured_data:
                structured_resume = _to_structured_resume(resume_record.structured_data)
                for job in discovered:
                    # Construct ExtractedJobRequirements
                    jd_reqs = ExtractedJobRequirements(
                        job_title=job.get("title", query),
                        company_name=job.get("company"),
                        experience_years_required=float(job.get("experience_years", 1.0)),
                        mandatory_skills=job.get("mandatory_skills", []),
                        preferred_skills=job.get("preferred_skills", []),
                        key_responsibilities=[job.get("description_preview", "")],
                    )

                    match_report = job_matcher.evaluate_job_match(
                        resume=structured_resume,
                        jd=jd_reqs,
                    )

                    top_matches.append({
                        "job_id": job["id"],
                        "title": job["title"],
                        "company": job["company"],
                        "location": job["location"],
                        "overall_match_score": match_report.overall_match_score,
                        "match_tier": match_report.match_tier,
                        "mandatory_skills_match_rate": match_report.mandatory_skills_match_rate,
                        "matched_skills": [s.requirement for s in match_report.matched_skills],
                        "missing_skills": [s.requirement for s in match_report.missing_skills],
                        "recommendations": getattr(match_report, "tailoring_recommendations", []),
                    })
                # Sort descending by match score
                top_matches.sort(key=lambda x: x["overall_match_score"], reverse=True)
            else:
                top_matches = discovered
    else:
        top_matches = discovered

    # Auto-select top matching job if user hasn't explicitly chosen one
    selected_job_id = state.get("selected_job_id")
    if not selected_job_id and top_matches:
        selected_job_id = top_matches[0].get("job_id") or top_matches[0].get("id")

    # Send in-app notification of discovery completion
    if top_matches:
        best_role = top_matches[0].get("title", "Position")
        best_company = top_matches[0].get("company", "Company")
        best_score = top_matches[0].get("overall_match_score")
        score_text = f" ({best_score:.1f}% match)" if best_score is not None else ""
        try:
            await mcp_client_manager.call_tool(
                "notification",
                "send_in_app_notification",
                {
                    "title": "Job Discovery Complete",
                    "message": f"Found {len(top_matches)} opportunities. Top match: {best_role} at {best_company}{score_text}.",
                    "user_id": state.get("user_id"),
                }
            )
        except Exception as e:
            logger.warning(f"Failed to send notification: {e}")

    return {
        "discovered_jobs": discovered,
        "top_matches": top_matches,
        "selected_job_id": selected_job_id,
        "current_step": "JOBS_DISCOVERED",
        "workflow_status": "MATCHES_EVALUATED",
    }
