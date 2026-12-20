"""Load a read-only JSON export into the same repositories used by the tools."""

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from tracepilot.events.in_memory import InMemoryEventRepository
from tracepilot.events.record import EventRecord
from tracepilot.production.in_memory import InMemoryProductionRepository
from tracepilot.production.record import ProductionRecord
from tracepilot.telemetry.in_memory import InMemoryTelemetryRepository


class TelemetryReading(BaseModel):
    """Last known update for one line. A null timestamp means no telemetry."""

    model_config = ConfigDict(strict=True, extra="forbid")

    line_id: int = Field(gt=0)
    last_updated_at: AwareDatetime | None


class Snapshot(BaseModel):
    """One export with optional reference time and three independent sources."""

    model_config = ConfigDict(strict=True, extra="forbid")

    current_time: AwareDatetime | None = None
    telemetry: list[TelemetryReading]
    production: list[ProductionRecord]
    events: list[EventRecord]


@dataclass(frozen=True)
class LocalData:
    """Indexed local data. Every line in the export is known to all three tools."""

    current_time: datetime | None
    line_ids: frozenset[int]
    telemetry: InMemoryTelemetryRepository
    production: InMemoryProductionRepository
    events: InMemoryEventRepository


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject ambiguous objects before a JSON decoder can discard duplicates."""
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("В объекте JSON повторяется имя поля.")
    return fields


def load_snapshot(path: Path | None) -> LocalData:
    """Validate a JSON export before starting the conversation.

    Args:
        path: UTF-8 JSON file with observations, or None for empty repositories.

    Returns:
        Read-only repositories with empty results for missing observations.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the schema, line identifiers or timestamps are invalid.
        DuplicateProductionRecordError: If a line repeats a production minute.
    """
    if path is None:
        snapshot = Snapshot(telemetry=[], production=[], events=[])
    else:
        raw = path.read_bytes()
        # Pydantic's JSON mode parses ISO timestamps even under strict=True.
        # The preflight also checks nested objects for duplicate keys.
        json.loads(raw, object_pairs_hook=_unique_fields)
        snapshot = Snapshot.model_validate_json(raw)
    updates: dict[int, datetime | None] = {}
    for reading in snapshot.telemetry:
        if reading.line_id in updates:
            raise ValueError(f"Повтор телеметрии для линии {reading.line_id}.")
        updates[reading.line_id] = reading.last_updated_at

    for record in snapshot.production:
        updates.setdefault(record.line_id, None)
    for event in snapshot.events:
        updates.setdefault(event.line_id, None)

    production: dict[int, list[ProductionRecord]] = {key: [] for key in updates}
    events: dict[int, list[EventRecord]] = {key: [] for key in updates}
    for record in snapshot.production:
        production[record.line_id].append(record)
    for event in snapshot.events:
        events[event.line_id].append(event)

    return LocalData(
        current_time=snapshot.current_time,
        line_ids=frozenset(updates),
        telemetry=InMemoryTelemetryRepository(updates),
        production=InMemoryProductionRepository(production),
        events=InMemoryEventRepository(events),
    )
