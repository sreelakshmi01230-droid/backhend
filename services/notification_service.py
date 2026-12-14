import logging
import sqlite3
from typing import Any

logger = logging.getLogger("nasson.notifications")


class NotificationService:
    """Handles passenger notification persistence, live dispatch, and test-mode simulation."""

    @staticmethod
    def dispatch_notifications(
        db: sqlite3.Connection,
        incident_id: int,
        notifications: list[dict[str, Any]],
        test_mode: bool = True,
    ) -> list[dict[str, Any]]:
        status = "test_simulated" if test_mode else "dispatched"
        saved: list[dict[str, Any]] = []

        for note in notifications:
            channel = str(note.get("channel", "SMS"))
            audience = str(note.get("audience", "Affected Passengers"))
            subject = str(note.get("subject", "Travel Update"))
            body = str(note.get("body", ""))

            if test_mode:
                logger.info("[TEST MODE] Simulated %s notification to %s: %s", channel, audience, subject)
            else:
                logger.info("[LIVE MODE] Dispatched %s notification to %s: %s", channel, audience, subject)

            cursor = db.execute(
                """
                INSERT INTO notifications (incident_id, channel, audience, subject, body, test_mode, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (incident_id, channel, audience, subject, body, int(test_mode), status),
            )
            row = db.execute(
                "SELECT * FROM notifications WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
            saved.append(NotificationService._serialize(row))

        db.commit()
        return saved

    @staticmethod
    def send_test_notification(
        db: sqlite3.Connection,
        route: str,
        channel: str = "SMS",
        message: str = "",
        audience: str | None = None,
    ) -> dict[str, Any]:
        subject = f"[TEST] {route} Passenger Advisory"
        body = message.strip() or (
            f"Test notification for {route}: All systems operational. "
            "No live passenger messages were sent."
        )
        target_audience = audience or f"Test Group ({route})"

        logger.info("[TEST MODE] Manual test %s notification for %s", channel, route)
        cursor = db.execute(
            """
            INSERT INTO notifications (incident_id, channel, audience, subject, body, test_mode, status)
            VALUES (?, ?, ?, ?, ?, 1, 'test_simulated')
            """,
            (None, channel, target_audience, subject, body),
        )
        db.commit()
        row = db.execute(
            "SELECT * FROM notifications WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        return NotificationService._serialize(row)

    @staticmethod
    def list_notifications(
        db: sqlite3.Connection,
        limit: int = 50,
        test_only: bool = False,
    ) -> list[dict[str, Any]]:
        if test_only:
            rows = db.execute(
                "SELECT * FROM notifications WHERE test_mode = 1 ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT * FROM notifications ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [NotificationService._serialize(row) for row in rows]

    @staticmethod
    def clear_test_notifications(db: sqlite3.Connection) -> int:
        cursor = db.execute("DELETE FROM notifications WHERE test_mode = 1")
        db.commit()
        return cursor.rowcount

    @staticmethod
    def _serialize(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "incident_id": row["incident_id"],
            "channel": row["channel"],
            "audience": row["audience"],
            "subject": row["subject"],
            "body": row["body"],
            "test_mode": bool(row["test_mode"]),
            "status": row["status"],
            "created_at": row["created_at"],
        }
