import json
import logging
import sqlite3
from typing import Any

from agents.workflow import RecoveryWorkflowRunner
from services.notification_service import NotificationService

logger = logging.getLogger("nasson.recovery")


class RecoveryService:
    """Coordinates the six-agent LangGraph pipeline and persists recovery runs."""

    def __init__(self, runner: RecoveryWorkflowRunner | None = None) -> None:
        self._runner = runner or RecoveryWorkflowRunner()

    def run_recovery(
        self,
        db: sqlite3.Connection,
        user_id: int | None,
        incident_payload: dict[str, Any],
        test_mode: bool = True,
    ) -> dict[str, Any]:
        logger.info("Starting 6-agent recovery pipeline (test_mode=%s)", test_mode)
        result = self._runner.run(incident=incident_payload, test_mode=test_mode)

        if result.get("status") == "failed":
            errors = result.get("errors", [])
            message = errors[0]["error"] if errors else "Recovery pipeline failed."
            raise ValueError(message)

        problem = result["problem_analysis"]
        cursor = db.execute(
            """
            INSERT INTO recovery_incidents (
                user_id, route, incident_type, severity, delay_minutes,
                affected_passengers, test_mode, problem_analysis_json,
                impact_assessment_json, recovery_suggestions_json,
                alternative_solutions_json, qa_report_json, agent_logs_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                problem["route"],
                problem["incident_type"],
                problem["severity"],
                problem["delay_minutes"],
                problem["affected_passengers"],
                int(test_mode),
                json.dumps(problem),
                json.dumps(result["impact_assessment"]),
                json.dumps(result["recovery_suggestions"]),
                json.dumps(result["alternative_solutions"]),
                json.dumps(result["qa_report"]),
                json.dumps(result["agent_logs"]),
            ),
        )
        incident_id = cursor.lastrowid
        db.commit()

        saved_notifications = NotificationService.dispatch_notifications(
            db=db,
            incident_id=incident_id,
            notifications=result["passenger_notifications"],
            test_mode=test_mode,
        )

        return {
            "incident_id": incident_id,
            "status": result["status"],
            "test_mode": test_mode,
            "problem_analysis": problem,
            "impact_assessment": result["impact_assessment"],
            "recovery_suggestions": result["recovery_suggestions"],
            "alternative_solutions": result["alternative_solutions"],
            "passenger_notifications": saved_notifications,
            "qa_report": result["qa_report"],
            "agent_logs": result["agent_logs"],
        }

    @staticmethod
    def list_incidents(db: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
        rows = db.execute(
            "SELECT * FROM recovery_incidents ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            {
                "incident_id": row["id"],
                "route": row["route"],
                "incident_type": row["incident_type"],
                "severity": row["severity"],
                "delay_minutes": row["delay_minutes"],
                "affected_passengers": row["affected_passengers"],
                "test_mode": bool(row["test_mode"]),
                "problem_analysis": json.loads(row["problem_analysis_json"]),
                "impact_assessment": json.loads(row["impact_assessment_json"]),
                "recovery_suggestions": json.loads(row["recovery_suggestions_json"]),
                "alternative_solutions": json.loads(row["alternative_solutions_json"]),
                "qa_report": json.loads(row["qa_report_json"]),
                "agent_logs": json.loads(row["agent_logs_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]
