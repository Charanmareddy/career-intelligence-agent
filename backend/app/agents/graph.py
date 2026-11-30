"""
LangGraph Multi-Agent Workflow Definition
=========================================
Compiles the stateful multi-agent career graph with human-in-the-loop checkpointing.
"""

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver

from app.agents.state import CareerAgentState
from app.agents.orchestrator import orchestrator_node, route_orchestrator
from app.agents.job_discovery_agent import job_discovery_node
from app.agents.application_agent import application_prep_node, submission_gate_node


def build_career_agent_graph():
    """
    Constructs and compiles the Career Intelligence Agent StateGraph.
    """
    workflow = StateGraph(CareerAgentState)

    # 1. Register Agent Nodes
    workflow.add_node("orchestrator", orchestrator_node)
    workflow.add_node("job_discovery", job_discovery_node)
    workflow.add_node("application_prep", application_prep_node)
    workflow.add_node("submission_gate", submission_gate_node)

    # 2. Add Flow Edges
    workflow.add_edge(START, "orchestrator")

    # Conditional branching from Orchestrator
    workflow.add_conditional_edges(
        "orchestrator",
        route_orchestrator,
        {
            "job_discovery": "job_discovery",
            "application_prep": "application_prep",
            "submission_gate": "submission_gate",
            "__end__": END,
        }
    )

    # Sub-agents always return control to Orchestrator to decide next steps
    workflow.add_edge("job_discovery", "orchestrator")
    workflow.add_edge("application_prep", "orchestrator")
    workflow.add_edge("submission_gate", "orchestrator")

    # 3. Checkpointing for persistence and human pause/resume
    checkpointer = MemorySaver()
    return workflow.compile(checkpointer=checkpointer)


# Global compiled graph instance
career_agent_graph = build_career_agent_graph()
