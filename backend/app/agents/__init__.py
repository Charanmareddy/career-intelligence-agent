"""
LangGraph Multi-Agent Orchestration Layer
=========================================
Coordinates autonomous agents for proactive job discovery, deterministic compatibility matching,
anti-hallucination document preparation, and human-in-the-loop application submission.
"""

from app.agents.state import CareerAgentState, create_initial_state
from app.agents.orchestrator import orchestrator_node, route_orchestrator
from app.agents.job_discovery_agent import job_discovery_node
from app.agents.application_agent import application_prep_node, submission_gate_node
from app.agents.graph import build_career_agent_graph, career_agent_graph

__all__ = [
    "CareerAgentState",
    "create_initial_state",
    "orchestrator_node",
    "route_orchestrator",
    "job_discovery_node",
    "application_prep_node",
    "submission_gate_node",
    "build_career_agent_graph",
    "career_agent_graph",
]
