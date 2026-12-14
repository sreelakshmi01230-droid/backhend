import logging
from datetime import datetime, timezone
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

logger = logging.getLogger("nasson.langgraph")

AGENT_DEFINITIONS: list[dict[str, str]] = [
    {
        "id": "problem_identifier",
        "name": "Agent 1: Problem Identifier",
        "role": "Incident Intake & Root-Cause Classifier",
        "responsibility": (
            "Validates incoming operational disruption data, classifies root-cause category, "
            "and determines urgency level."
        ),
    },
    {
        "id": "impact_analyzer",
        "name": "Agent 2: Impact Analyzer",
        "role": "Passenger & SLA Impact Assessor",
        "responsibility": (
            "Evaluates affected passenger count, missed-connection risk, disruption window, "
            "and compensation/care eligibility."
        ),
    },
    {
        "id": "recovery_planner",
        "name": "Agent 3: Recovery Planner",
        "role": "Operational Recovery Strategist",
        "responsibility": (
            "Generates prioritized operational recovery actions (crew, equipment, gate, "
            "and schedule stabilization) to restore service."
        ),
    },
    {
        "id": "alternative_solutions",
        "name": "Agent 4: Alternative Solutions",
        "role": "Rebooking & Passenger Options Agent",
        "responsibility": (
            "Produces passenger-facing alternatives including rebooking, partner transfers, "
            "ground transport, meal/hotel vouchers, and refunds."
        ),
    },
    {
        "id": "communication_drafter",
        "name": "Agent 5: Communication Drafter",
        "role": "Multi-Channel Passenger Messaging Agent",
        "responsibility": (
            "Drafts clear, empathetic SMS, Email, and Push notifications tailored to the "
            "identified problem and available alternatives."
        ),
    },
    {
        "id": "dispatch_qa",
        "name": "Agent 6: Dispatch & QA",
        "role": "Compliance Reviewer & Delivery Orchestrator",
        "responsibility": (
            "Validates message completeness and policy compliance, logs audit metadata, "
            "and routes notifications in Test Mode or Live Mode."
        ),
    },
]


class RecoveryWorkflowState(TypedDict):
    incident: dict[str, Any]
    test_mode: bool
    problem_analysis: dict[str, Any]
    impact_assessment: dict[str, Any]
    recovery_suggestions: list[dict[str, Any]]
    alternative_solutions: list[dict[str, Any]]
    passenger_notifications: list[dict[str, Any]]
    qa_report: dict[str, Any]
    agent_logs: list[dict[str, Any]]
    errors: list[dict[str, Any]]
    status: str


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _run_agent_step(
    state: RecoveryWorkflowState,
    agent_id: str,
    agent_name: str,
    fn: Callable[[RecoveryWorkflowState], dict[str, Any]],
) -> dict[str, Any]:
    """Execute one agent node with uniform logging and error capture."""
    logs = list(state.get("agent_logs", []))
    errors = list(state.get("errors", []))
    logger.info("Starting %s (%s)", agent_name, agent_id)

    try:
        updates, summary = fn(state)
        logs.append(
            {
                "agent_id": agent_id,
                "agent_name": agent_name,
                "status": "completed",
                "summary": summary,
                "timestamp": _utc_now_iso(),
            }
        )
        logger.info("Completed %s: %s", agent_name, summary)
        return {**updates, "agent_logs": logs}
    except Exception as exc:
        logger.exception("Agent %s failed: %s", agent_name, exc)
        errors.append(
            {
                "agent_id": agent_id,
                "agent_name": agent_name,
                "error": str(exc),
                "timestamp": _utc_now_iso(),
            }
        )
        logs.append(
            {
                "agent_id": agent_id,
                "agent_name": agent_name,
                "status": "failed",
                "summary": str(exc),
                "timestamp": _utc_now_iso(),
            }
        )
        return {"agent_logs": logs, "errors": errors, "status": "failed"}


def problem_identifier_agent(state: RecoveryWorkflowState) -> dict[str, Any]:
    def _execute(s: RecoveryWorkflowState):
        incident = s.get("incident") or {}
        route = str(incident.get("route") or "").strip()
        if not route:
            raise ValueError("Incident 'route' (e.g. flight or trip identifier) is required.")

        incident_type = str(incident.get("incident_type") or "delay").strip().lower()
        delay_minutes = max(0, int(incident.get("delay_minutes") or 0))
        affected = max(1, int(incident.get("affected_passengers") or 1))
        severity = str(incident.get("severity") or "").strip().lower()
        notes = str(incident.get("notes") or "").strip()

        if not severity:
            if incident_type == "cancellation" or delay_minutes >= 180:
                severity = "critical"
            elif delay_minutes >= 60 or affected >= 120:
                severity = "high"
            elif delay_minutes >= 20:
                severity = "medium"
            else:
                severity = "low"

        category_map = {
            "delay": "Schedule Disruption",
            "cancellation": "Service Cancellation",
            "gate_change": "Terminal / Gate Reassignment",
            "crew_shortage": "Crew Availability Constraint",
            "weather": "Weather / Airspace Restriction",
            "mechanical": "Equipment / Maintenance Issue",
        }
        category = category_map.get(incident_type, "Operational Disruption")

        analysis = {
            "route": route,
            "incident_type": incident_type,
            "category": category,
            "severity": severity,
            "delay_minutes": delay_minutes,
            "affected_passengers": affected,
            "problem_statement": (
                f"{category} on {route} ({delay_minutes} min delay, "
                f"{affected} passengers affected, severity: {severity})."
            ),
            "notes": notes,
        }
        return {"problem_analysis": analysis}, analysis["problem_statement"]

    return _run_agent_step(state, "problem_identifier", "Agent 1: Problem Identifier", _execute)


def impact_analyzer_agent(state: RecoveryWorkflowState) -> dict[str, Any]:
    def _execute(s: RecoveryWorkflowState):
        problem = s["problem_analysis"]
        delay = problem["delay_minutes"]
        affected = problem["affected_passengers"]
        severity = problem["severity"]
        incident_type = problem["incident_type"]

        connection_risk = "high" if (delay >= 60 or incident_type == "cancellation") else (
            "moderate" if delay >= 30 else "low"
        )
        care_tier = (
            "full_reaccommodation_and_care"
            if (incident_type == "cancellation" or delay >= 180)
            else ("meal_voucher_and_rebooking" if delay >= 90 else "standard_advisory")
        )
        estimated_missed_connections = (
            round(affected * 0.35) if connection_risk == "high"
            else (round(affected * 0.15) if connection_risk == "moderate" else 0)
        )

        assessment = {
            "severity": severity,
            "connection_risk": connection_risk,
            "estimated_missed_connections": estimated_missed_connections,
            "care_tier": care_tier,
            "sla_breach_risk": severity in {"high", "critical"},
        }
        summary = (
            f"Connection risk: {connection_risk}; est. missed connections: "
            f"{estimated_missed_connections}; care tier: {care_tier}."
        )
        return {"impact_assessment": assessment}, summary

    return _run_agent_step(state, "impact_analyzer", "Agent 2: Impact Analyzer", _execute)


def recovery_planner_agent(state: RecoveryWorkflowState) -> dict[str, Any]:
    def _execute(s: RecoveryWorkflowState):
        problem = s["problem_analysis"]
        impact = s["impact_assessment"]
        incident_type = problem["incident_type"]
        route = problem["route"]

        suggestions = []
        if incident_type in {"mechanical", "cancellation"}:
            suggestions.append(
                {
                    "priority": 1,
                    "action": f"Evaluate standby aircraft/vehicle swap for {route}.",
                    "owner": "Operations Control",
                    "eta_minutes": 45,
                }
            )
        if incident_type == "crew_shortage":
            suggestions.append(
                {
                    "priority": 1,
                    "action": f"Activate reserve crew pairing for {route}.",
                    "owner": "Crew Scheduling",
                    "eta_minutes": 35,
                }
            )
        if incident_type == "gate_change":
            suggestions.append(
                {
                    "priority": 1,
                    "action": f"Update terminal signage and gate-agent briefing for {route}.",
                    "owner": "Station Operations",
                    "eta_minutes": 10,
                }
            )
        if not suggestions:
            suggestions.append(
                {
                    "priority": 1,
                    "action": f"Prioritize turnaround slot and ground-handling dispatch for {route}.",
                    "owner": "Dispatch Desk",
                    "eta_minutes": 25,
                }
            )

        if impact["connection_risk"] in {"moderate", "high"}:
            suggestions.append(
                {
                    "priority": 2,
                    "action": "Pre-hold connecting departures or prepare automatic transfer manifest.",
                    "owner": "Hub Coordination",
                    "eta_minutes": 20,
                }
            )

        suggestions.append(
            {
                "priority": len(suggestions) + 1,
                "action": "Monitor recovery milestones every 15 minutes until normal ops resume.",
                "owner": "Control Center",
                "eta_minutes": 15,
            }
        )

        summary = f"Generated {len(suggestions)} operational recovery actions."
        return {"recovery_suggestions": suggestions}, summary

    return _run_agent_step(state, "recovery_planner", "Agent 3: Recovery Planner", _execute)


def alternative_solutions_agent(state: RecoveryWorkflowState) -> dict[str, Any]:
    def _execute(s: RecoveryWorkflowState):
        problem = s["problem_analysis"]
        impact = s["impact_assessment"]
        route = problem["route"]
        care_tier = impact["care_tier"]

        alternatives = [
            {
                "option_id": "rebook_next",
                "title": "Priority Rebooking on Next Departure",
                "description": f"Fee-free transfer from {route} to the next available departure.",
                "eligibility": "All affected passengers",
            }
        ]

        if care_tier in {"meal_voucher_and_rebooking", "full_reaccommodation_and_care"}:
            alternatives.append(
                {
                    "option_id": "meal_voucher",
                    "title": "Digital Meal & Refreshment Voucher",
                    "description": "Instant QR voucher issued to passenger mobile/email.",
                    "eligibility": "Delays >= 90 minutes or cancellations",
                }
            )

        if care_tier == "full_reaccommodation_and_care":
            alternatives.extend(
                [
                    {
                        "option_id": "partner_or_ground",
                        "title": "Partner Carrier or Ground Transport",
                        "description": "Reroute via partner service or shuttle for regional legs.",
                        "eligibility": "Passengers with urgent connections",
                    },
                    {
                        "option_id": "hotel_or_refund",
                        "title": "Overnight Hotel / Full Refund",
                        "description": "Complimentary hotel stay for overnight disruptions or 100% refund.",
                        "eligibility": "Cancelled or 180+ min delayed itineraries",
                    },
                ]
            )

        summary = f"Prepared {len(alternatives)} passenger alternative solutions."
        return {"alternative_solutions": alternatives}, summary

    return _run_agent_step(state, "alternative_solutions", "Agent 4: Alternative Solutions", _execute)


def communication_drafter_agent(state: RecoveryWorkflowState) -> dict[str, Any]:
    def _execute(s: RecoveryWorkflowState):
        problem = s["problem_analysis"]
        alternatives = s["alternative_solutions"]
        route = problem["route"]
        delay = problem["delay_minutes"]
        incident_type = problem["incident_type"]

        alt_titles = ", ".join(item["title"] for item in alternatives[:2])
        status_phrase = (
            f"has been cancelled"
            if incident_type == "cancellation"
            else f"is currently delayed by approximately {delay} minutes"
        )

        notifications = [
            {
                "channel": "SMS",
                "audience": f"Passengers on {route}",
                "subject": f"{route} Service Update",
                "body": (
                    f"Update for {route}: Your trip {status_phrase}. "
                    f"Available options: {alt_titles}. Check the app or reply HELP for rebooking."
                ),
            },
            {
                "channel": "Email",
                "audience": f"Passengers on {route}",
                "subject": f"Important Travel Update & Recovery Options for {route}",
                "body": (
                    f"Hello,\n\nWe apologize for the disruption on {route}, which {status_phrase}. "
                    f"Our operations team is actively working on recovery.\n\n"
                    f"Your available alternatives:\n"
                    + "\n".join(f"- {a['title']}: {a['description']}" for a in alternatives)
                    + "\n\nThank you for your patience."
                ),
            },
            {
                "channel": "Push",
                "audience": f"Mobile App Users ({route})",
                "subject": f"{route}: Action & Recovery Options Ready",
                "body": f"{route} {status_phrase}. Tap to view {len(alternatives)} recovery options.",
            },
        ]

        summary = f"Drafted {len(notifications)} passenger notifications (SMS, Email, Push)."
        return {"passenger_notifications": notifications}, summary

    return _run_agent_step(state, "communication_drafter", "Agent 5: Communication Drafter", _execute)


def dispatch_qa_agent(state: RecoveryWorkflowState) -> dict[str, Any]:
    def _execute(s: RecoveryWorkflowState):
        notifications = s["passenger_notifications"]
        test_mode = bool(s.get("test_mode", True))
        issues = []

        for note in notifications:
            if not note.get("body") or not note.get("subject"):
                issues.append(f"Incomplete notification for channel {note.get('channel')}")

        if issues:
            raise ValueError("; ".join(issues))

        delivery_status = "test_simulated" if test_mode else "dispatched"
        enriched = [
            {
                **note,
                "test_mode": test_mode,
                "delivery_status": delivery_status,
            }
            for note in notifications
        ]

        qa_report = {
            "passed": True,
            "test_mode": test_mode,
            "delivery_status": delivery_status,
            "notifications_reviewed": len(enriched),
            "checked_at": _utc_now_iso(),
        }
        summary = (
            f"QA passed for {len(enriched)} notifications "
            f"(mode: {'TEST' if test_mode else 'LIVE'})."
        )
        return {
            "passenger_notifications": enriched,
            "qa_report": qa_report,
            "status": "completed",
        }, summary

    return _run_agent_step(state, "dispatch_qa", "Agent 6: Dispatch & QA", _execute)


def error_handler_node(state: RecoveryWorkflowState) -> dict[str, Any]:
    """Terminal error-handling node when any agent fails."""
    errors = state.get("errors", [])
    logger.error("Workflow terminated with %d error(s): %s", len(errors), errors)
    return {"status": "failed"}


def _route_after(next_node: str):
    def _router(state: RecoveryWorkflowState) -> str:
        if state.get("status") == "failed" or state.get("errors"):
            return "error_handler"
        return next_node

    return _router


def build_recovery_graph():
    """Construct and compile the 6-agent LangGraph StateGraph."""
    graph = StateGraph(RecoveryWorkflowState)

    graph.add_node("problem_identifier", problem_identifier_agent)
    graph.add_node("impact_analyzer", impact_analyzer_agent)
    graph.add_node("recovery_planner", recovery_planner_agent)
    graph.add_node("alternative_solutions", alternative_solutions_agent)
    graph.add_node("communication_drafter", communication_drafter_agent)
    graph.add_node("dispatch_qa", dispatch_qa_agent)
    graph.add_node("error_handler", error_handler_node)

    graph.add_edge(START, "problem_identifier")
    graph.add_conditional_edges(
        "problem_identifier",
        _route_after("impact_analyzer"),
        {"impact_analyzer": "impact_analyzer", "error_handler": "error_handler"},
    )
    graph.add_conditional_edges(
        "impact_analyzer",
        _route_after("recovery_planner"),
        {"recovery_planner": "recovery_planner", "error_handler": "error_handler"},
    )
    graph.add_conditional_edges(
        "recovery_planner",
        _route_after("alternative_solutions"),
        {"alternative_solutions": "alternative_solutions", "error_handler": "error_handler"},
    )
    graph.add_conditional_edges(
        "alternative_solutions",
        _route_after("communication_drafter"),
        {"communication_drafter": "communication_drafter", "error_handler": "error_handler"},
    )
    graph.add_conditional_edges(
        "communication_drafter",
        _route_after("dispatch_qa"),
        {"dispatch_qa": "dispatch_qa", "error_handler": "error_handler"},
    )
    graph.add_edge("dispatch_qa", END)
    graph.add_edge("error_handler", END)

    return graph.compile()


class RecoveryWorkflowRunner:
    """Facade around the compiled LangGraph six-agent recovery pipeline."""

    def __init__(self) -> None:
        self._graph = build_recovery_graph()

    def run(self, incident: dict[str, Any], test_mode: bool = True) -> RecoveryWorkflowState:
        initial_state: RecoveryWorkflowState = {
            "incident": incident,
            "test_mode": test_mode,
            "problem_analysis": {},
            "impact_assessment": {},
            "recovery_suggestions": [],
            "alternative_solutions": [],
            "passenger_notifications": [],
            "qa_report": {},
            "agent_logs": [],
            "errors": [],
            "status": "running",
        }
        return self._graph.invoke(initial_state)
