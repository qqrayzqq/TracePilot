"""Start the local TracePilot console application."""

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

# Configure the local adapter before importing LiteLLM or ADK.
os.environ.setdefault("LITELLM_OFFLINE_MODE", "true")

import litellm
from pydantic import ValidationError

from tracepilot.cli.dialogue import chat
from tracepilot.exceptions import DuplicateProductionRecordError
from tracepilot.snapshot import load_snapshot


def run() -> int:
    """Load one snapshot, then run the chat until exit or interruption."""
    parser = argparse.ArgumentParser(description="TracePilot — диагностика линий")
    parser.add_argument("--data", type=Path, help="Путь к JSON вместо data.json")
    args = parser.parse_args()
    path = args.data or Path(__file__).with_name("data.json")
    litellm.suppress_debug_info = True
    # ADK emits raw provider tracebacks here. The CLI handles its error events.
    logging.getLogger("google_adk.google.adk.workflow._node_runner").setLevel(logging.CRITICAL)

    try:
        source = load_snapshot(path)
    except FileNotFoundError:
        message = f"Не найден файл {path}. Укажите путь через --data."
    except OSError:
        message = "Не удалось прочитать файл с показаниями."
    except ValidationError as error:
        issue = error.errors(include_input=False)[0]
        # Unknown field names may contain arbitrary user content.
        location = issue["loc"]
        if issue["type"] == "extra_forbidden":
            location = location[:-1]
        field = ".".join(map(str, location)) or "корень файла"
        message = f"Проверьте поля и типы значений в JSON ({field})."
    except DuplicateProductionRecordError as error:
        message = (
            f"У линии №{error.line_id} две записи за минуту "
            f"{error.period_start:%d.%m.%Y %H:%M} UTC."
        )
    except (ValueError, RecursionError):
        message = "Проверьте формат JSON и повторы полей или записей телеметрии."
    else:
        if not source.line_ids:
            print("Нет данных. Добавьте записи в файл и перезапустите чат.")
            return 0
        print(f"Загружено линий: {len(source.line_ids)}. Источник: {path.name}")
        try:
            asyncio.run(chat(source))
        except KeyboardInterrupt:
            print("\nДиалог прерван.")
            return 130
        return 0

    print(f"Ошибка: {message}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(run())
