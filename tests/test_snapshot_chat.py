"""Offline checks for the JSON → tools → console path, without changing data.json."""

import io
import os
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

os.environ.setdefault("LITELLM_OFFLINE_MODE", "true")

from scripts.generate_sample_data import write_snapshot
from tracepilot.agents.intake.response import IntakeResponse
from tracepilot.agents.responses import AgentResponseError
from tracepilot.cli.dialogue import chat
from tracepilot.cli.presentation import clarification, format_age
from tracepilot.exceptions import ToolCallLimitExceededError
from tracepilot.execution.context import AgentContext
from tracepilot.execution.executor import ToolExecutor
from tracepilot.execution.registry import build_tool_registry
from tracepilot.investigation.mapper import draft_to_investigation
from tracepilot.investigation.model import Investigation
from tracepilot.snapshot import load_snapshot
from tracepilot.telemetry.tools import get_telemetry_freshness
from tracepilot.tool_status import ToolStatus


class SnapshotTest(unittest.TestCase):
    def test_duplicates_in_root_and_nested_readings_are_rejected(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "records.json"
            for duplicate in (
                '{"telemetry":[],"telemetry":[],"production":[],"events":[]}',
                '{"telemetry":[],"events":[],"production":[{"line_id":3,'
                '"period_start":"2026-12-19T13:00:00Z","produced_units":2,"produced_units":0}]}',
            ):
                with self.subTest(data=duplicate):
                    path.write_text(duplicate, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "повторяется"):
                        load_snapshot(path)

    def test_counter_and_budget_per_line(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.json"
            write_snapshot(path)
            with self.assertRaises(FileExistsError):
                write_snapshot(path)
            source = load_snapshot(path)

        self.assertEqual(source.line_ids, set(range(1, 11)))
        self.assertEqual(source.current_time, datetime(2026, 12, 20, 12, tzinfo=UTC))
        expected = [
            (1440, 2880, 1, 1), (1440, 1440, 2, 1), (1440, 2400, 40, 1),
            (1320, 2200, 1, 2), (1440, 2000, 1, 2), (0, None, None, 0),
            (1260, 2100, 180, 1), (1440, 1920, None, 1), (1440, 2160, 2, 1),
            (1296, 2160, 5, 1),
        ]
        for line, (minutes, units, age, count) in enumerate(expected, 1):
            with self.subTest(line=line):
                investigation = Investigation(line, 24, 100, 65)
                registry = build_tool_registry(
                    investigation, source.current_time, source.telemetry,
                    source.production, source.events,
                )
                context = AgentContext(investigation, registry, max_calls=3)
                executor = ToolExecutor(context)
                production = executor.execute("get_production_counter").result
                telemetry = executor.execute("get_telemetry_freshness").result
                logs = executor.execute("get_event_logs").result
                self.assertEqual(production.received_records, minutes)
                self.assertEqual(production.observed_units, units)
                self.assertEqual(telemetry.age_minutes, age)
                self.assertEqual(len(logs.events), count)
                with self.assertRaises(ToolCallLimitExceededError):
                    executor.execute("get_event_logs")
                self.assertEqual(context.calls_used, 3)

    def test_no_telemetry_and_failed_reads_differ(self):
        for failure in (TimeoutError, ConnectionError):
            repository = Mock()
            repository.get_last_update.side_effect = failure("private")
            result = get_telemetry_freshness(1, datetime.now(UTC), repository)
            self.assertEqual(result.status, ToolStatus.ERROR)
            self.assertIsNone(result.age_seconds)
            self.assertNotIn("private", result.error_message)

    def test_question_must_ask_for_dashboard_rate_instead_of_total(self):
        response = IntakeResponse.model_validate_json(
            '{"draft":{"line_id":3,"period_hours":24},'
            '"clarification_question":"Сколько единиц было произведено за сутки?"}'
        )
        self.assertIn("в час показывает панель", clarification(response))

    def test_invalid_input_is_not_silently_guessed(self):
        response = IntakeResponse.model_validate_json(
            '{"draft":{"line_id":3,"period_hours":24,"dashboard_units_per_hour":0},'
            '"clarification_question":"What is baseline_units_per_hour?"}'
        )
        self.assertEqual(response.draft.missing_fields, ["baseline_units_per_hour"])
        self.assertEqual(clarification(response), "Уточните, пожалуйста, обычный выпуск в час.")
        with self.assertRaises(ValueError):
            draft_to_investigation(response.draft)
        self.assertEqual(format_age(2400), "40 мин")
        self.assertEqual(format_age(0), "0 с")


class ChatTest(unittest.IsolatedAsyncioTestCase):
    async def test_next_case_after_failure_uses_same_source(self):
        source = load_snapshot(Path("examples/snapshot.json"))
        case = Investigation(74, 1, 120, 0)
        output = io.StringIO()
        with (
            patch("tracepilot.cli.dialogue.collect_investigation", side_effect=[case, case, None]),
            patch("tracepilot.cli.dialogue.run_diagnosis", side_effect=[AgentResponseError("Сбой"), "Готово"]) as run,
            redirect_stdout(output),
        ):
            await chat(source)
        self.assertIn("Сбой", output.getvalue())
        self.assertIn("Готово", output.getvalue())
        self.assertEqual(run.await_count, 2)
        for call in run.await_args_list:
            self.assertIs(call.kwargs["production"], source.production)
