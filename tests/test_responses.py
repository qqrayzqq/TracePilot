"""Offline event-stream and observer contract checks."""

import os
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

os.environ.setdefault("LITELLM_OFFLINE_MODE", "true")

from google.adk.agents.run_config import RunConfig
from google.adk.events import Event
from google.genai import types

from tracepilot.agents.diagnostic.agent import create_diagnostic_agent
from tracepilot.agents.diagnostic.service import _checked_report, run_diagnosis
from tracepilot.agents.responses import AgentResponseError, final_text, run_turn
from tracepilot.exceptions import ToolCallLimitExceededError
from tracepilot.execution.record import ToolCallRecord
from tracepilot.investigation.model import Investigation
from tracepilot.production.result import ProductionCounterResult


def event(*parts, **kwargs):
    return Event(author="agent", content=types.Content(parts=list(parts)), **kwargs)


class FakeRunner:
    def __init__(self, events):
        self.events = events
        self.consumed = 0
        self.options = None
        self.closed = False

    async def run_async(self, **kwargs):
        self.options = kwargs
        try:
            for item in self.events:
                self.consumed += 1
                if isinstance(item, Exception):
                    raise item
                yield item
        finally:
            self.closed = True


class ResponsesTest(unittest.IsolatedAsyncioTestCase):
    async def test_complete_stream_and_unchanged_message_and_config(self):
        runner = FakeRunner([
            event(types.Part(text="partial"), partial=True),
            event(types.Part(text="secret", thought=True)),
            event(types.Part(text="Первый")),
            event(types.Part(text="Итог"), types.Part(text="secret", thought=True),
                  types.Part(text="овый")),
            event(types.Part(text=" ")),
        ])
        config = RunConfig(max_llm_calls=8)
        message = "  Реальный\nтекст пользователя  "
        result = await run_turn(runner, SimpleNamespace(user_id="u", id="s"),
                                message, run_config=config)
        self.assertEqual(result, "Итоговый")
        self.assertEqual(runner.consumed, 5)
        self.assertEqual(runner.options["new_message"].parts[0].text, message)
        self.assertIs(runner.options["run_config"], config)

    async def test_late_errors_are_not_hidden(self):
        for failure in (event(error_code="failed"), RuntimeError("stream failed")):
            with self.subTest(failure=failure):
                runner = FakeRunner([event(types.Part(text="Ответ")), failure])
                with self.assertRaises(RuntimeError):
                    await run_turn(runner, SimpleNamespace(user_id="u", id="s"), "x")

    async def test_missing_text_and_default_config(self):
        runner = FakeRunner([event(types.Part(text="hidden", thought=True))])
        with self.assertRaisesRegex(RuntimeError, "нет ответа"):
            await run_turn(runner, SimpleNamespace(user_id="u", id="s"), "x",
                           missing_text_error="нет ответа")
        self.assertIsNone(runner.options["run_config"])

    async def test_error_event_closes_stream_and_hides_raw_error(self):
        runner = FakeRunner([event(error_code="Timeout", error_message="secret"),
                             event(types.Part(text="unreachable"))])
        with self.assertRaisesRegex(AgentResponseError, "не успел ответить") as raised:
            await run_turn(runner, SimpleNamespace(user_id="u", id="s"), "x")
        self.assertNotIn("Timeout", str(raised.exception))
        self.assertNotIn("secret", str(raised.exception))
        self.assertTrue(runner.closed)
        self.assertEqual(runner.consumed, 1)

    def test_function_call_is_not_final_text(self):
        self.assertIsNone(final_text(event(types.Part(
            function_call=types.FunctionCall(name="check", args={})))))


class ObserverTest(unittest.TestCase):
    @patch("tracepilot.agents.diagnostic.agent.create_local_model")
    @patch("tracepilot.agents.diagnostic.agent.Agent")
    def test_callback_once_with_original_record_and_no_replay(self, agent, model):
        executor = Mock()
        record = ToolCallRecord(call_number=1, tool_name="get_event_logs",
                                called_at=datetime.now(UTC), execution_error="failed")
        executor.execute.return_value = record
        observer = Mock()
        create_diagnostic_agent(executor, observer)
        tool = agent.call_args.kwargs["tools"][2]
        payload = tool()
        observer.assert_called_once_with(record)
        self.assertIs(observer.call_args.args[0], record)
        executor.execute.assert_called_once_with("get_event_logs")
        self.assertNotIn("called_at", payload)
        executor.execute.side_effect = ToolCallLimitExceededError(max_calls=5)
        self.assertIn("error", tool())
        observer.assert_called_once()

    @patch("tracepilot.agents.diagnostic.agent.create_local_model")
    @patch("tracepilot.agents.diagnostic.agent.Agent")
    def test_optional_callback(self, agent, model):
        executor = Mock()
        executor.execute.return_value = ToolCallRecord(
            call_number=1, tool_name="get_event_logs", called_at=datetime.now(UTC),
            execution_error="failed")
        create_diagnostic_agent(executor)
        agent.call_args.kwargs["tools"][2]()
        executor.execute.assert_called_once()


class ReportTest(unittest.TestCase):
    def test_complete_zero_is_checked_fact(self):
        start = datetime(2026, 12, 19, tzinfo=UTC)
        result = ProductionCounterResult(
            line_id=1, start_time=start, end_time=start + timedelta(hours=1),
            received_records=60, observed_units=0)
        context = SimpleNamespace(tool_call_history=[SimpleNamespace(result=result)])
        report = _checked_report(context, "Возможна остановка.")
        self.assertIn("0 ед.", report)
        self.assertIn("0 ед./ч", report)
        self.assertIn("Предположение модели:", report)
        self.assertNotIn("Предположение модели:", _checked_report(context, None))

    def test_nearly_complete_coverage_is_not_reported_as_complete(self):
        start = datetime(2026, 12, 19, tzinfo=UTC)
        result = ProductionCounterResult(
            line_id=1, start_time=start, end_time=start + timedelta(minutes=2160),
            received_records=2159, observed_units=10)
        report = _checked_report(SimpleNamespace(
            tool_call_history=[SimpleNamespace(result=result)]), "guess")
        self.assertIn("<100%", report)
        self.assertNotIn("100.0%", report)

    def test_failed_counter_differs_from_empty_counter(self):
        start = datetime(2026, 12, 19, tzinfo=UTC)
        def report(**kwargs):
            result = ProductionCounterResult(
                line_id=1, start_time=start, end_time=start + timedelta(hours=1),
                **kwargs)
            return _checked_report(SimpleNamespace(
                tool_call_history=[SimpleNamespace(result=result)]), "guess")
        self.assertIn("Не удалось прочитать", report(error_message="failed"))
        self.assertIn("Нет показаний", report(received_records=0))


class DiagnosisFallbackTest(unittest.IsolatedAsyncioTestCase):
    @patch("tracepilot.agents.diagnostic.service.run_turn")
    async def test_promise_without_checks_gets_only_one_followup(self, run_turn_mock):
        run_turn_mock.return_value = "Сейчас проверю."
        with self.assertRaisesRegex(AgentResponseError, "ни одной проверки"):
            await run_diagnosis(
                Investigation(3, 24, 100, 65),
                current_time=datetime.now(UTC),
                telemetry=Mock(),
                production=Mock(),
                events=Mock(),
            )
        self.assertEqual(run_turn_mock.await_count, 2)
        first, second = run_turn_mock.await_args_list
        self.assertIs(first.args[1], second.args[1])

    @patch("tracepilot.agents.diagnostic.service.build_tool_registry")
    @patch("tracepilot.agents.diagnostic.service.AgentContext")
    @patch("tracepilot.agents.diagnostic.service.create_diagnostic_agent")
    @patch("tracepilot.agents.diagnostic.service.InMemoryRunner")
    async def test_adk_error_after_useful_counter_returns_facts(
        self, runner_factory, agent_factory, context_factory, registry_factory
    ):
        start = datetime(2026, 12, 19, tzinfo=UTC)
        result = ProductionCounterResult(
            line_id=1, start_time=start, end_time=start + timedelta(hours=1),
            received_records=60, observed_units=0)
        context_factory.return_value = SimpleNamespace(
            tool_call_history=[SimpleNamespace(result=result)])
        runner = FakeRunner([event(error_code="Timeout")])
        runner.app_name = "tracepilot"
        runner.session_service = SimpleNamespace(create_session=AsyncMock(
            return_value=SimpleNamespace(user_id="u", id="s")))
        runner_factory.return_value.__aenter__.return_value = runner
        investigation = SimpleNamespace(line_id=1, period_hours=1,
                                       dashboard_units_per_hour=0,
                                       baseline_units_per_hour=100)
        observer = Mock()
        report = await run_diagnosis(
            investigation, current_time=start, telemetry=Mock(), production=Mock(),
            events=Mock(), on_record=observer)
        self.assertIn("0 ед./ч", report)
        self.assertIn("сбой ответа агента", report)
        self.assertNotIn("Предположение модели", report)
        self.assertTrue(runner.closed)
        self.assertIs(agent_factory.call_args.kwargs["on_record"], observer)


if __name__ == "__main__":
    unittest.main()
