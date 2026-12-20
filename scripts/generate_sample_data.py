"""Создать воспроизводимый синтетический снимок в новом JSON-файле."""

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

CURRENT_TIME = datetime(2026, 12, 20, 12, tzinfo=UTC)
HISTORY_START = CURRENT_TIME - timedelta(hours=48)
EXPORT_GAP_START = datetime(2026, 12, 19, 22, tzinfo=UTC)
MIDNIGHT = datetime(2026, 12, 20, tzinfo=UTC)
STOP_START = datetime(2026, 12, 19, 20, tzinfo=UTC)
LAST_PRODUCTION_UPDATE = CURRENT_TIME - timedelta(hours=3)


def timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def build_snapshot() -> dict:
    telemetry_ages_minutes = {
        1: 1,
        2: 2,
        3: 40,
        4: 1,
        5: 1,
        6: None,
        7: 180,
        8: None,
        9: 2,
        10: 5,
    }
    telemetry = []
    for line_id, age_minutes in telemetry_ages_minutes.items():
        last_updated_at = None
        if age_minutes is not None:
            last_updated_at = timestamp(
                CURRENT_TIME - timedelta(minutes=age_minutes)
            )
        telemetry.append({
            "line_id": line_id,
            "last_updated_at": last_updated_at,
        })

    production = []
    history_minutes = int((CURRENT_TIME - HISTORY_START).total_seconds() // 60)
    for line_id in range(1, 11):
        for minute_offset in range(history_minutes):
            period_start = HISTORY_START + timedelta(minutes=minute_offset)
            if line_id == 6:
                continue
            if line_id == 4 and EXPORT_GAP_START <= period_start < MIDNIGHT:
                continue
            if line_id == 7 and period_start >= LAST_PRODUCTION_UPDATE:
                continue
            if line_id == 10 and minute_offset % 10 == 0:
                continue

            # Цикл из трёх минут даёт ровно 100 единиц в час.
            produced_units = (1, 2, 2)[minute_offset % 3]
            if line_id == 1:
                produced_units = 2
            elif line_id == 2:
                produced_units = 1
            elif line_id == 5 and STOP_START <= period_start < MIDNIGHT:
                produced_units = 0
            elif line_id == 8:
                produced_units = (1, 1, 2)[minute_offset % 3]
            elif line_id == 9:
                produced_units = 1 if period_start < MIDNIGHT else 2
            production.append({
                "line_id": line_id,
                "period_start": timestamp(period_start),
                "produced_units": produced_units,
            })

    # Линия, возраст события в минутах, код и текст наблюдения.
    observations = [
        (
            1,
            1800,
            "SHIFT_NOTE",
            "Предыдущая смена передала журнал наблюдений.",
        ),
        (
            5,
            960,
            "STOP_RECORDED",
            "Оператор зарегистрировал остановку; минутный счётчик продолжает поступать.",
        ),
        (
            4,
            840,
            "EXPORT_GAP_START",
            "В выгрузке отсутствуют минутные записи начиная с 22:00 UTC.",
        ),
        (
            4,
            720,
            "EXPORT_RESUMED",
            "В выгрузке снова присутствуют минутные записи с 00:00 UTC.",
        ),
        (
            5,
            720,
            "START_RECORDED",
            "Оператор зарегистрировал запуск линии.",
        ),
        (
            9,
            720,
            "SPEED_SETTING",
            "Установленная скорость подачи изменена с 60 до 120 единиц в час.",
        ),
        (
            2,
            600,
            "SPEED_SETTING",
            "Оператор установил скорость подачи 60 единиц в час.",
        ),
        (
            7,
            180,
            "LAST_PACKET",
            "Зарегистрирован пакет телеметрии.",
        ),
        (
            8,
            120,
            "SHIFT_NOTE",
            "Записан выпуск продукции; отметка обновления телеметрии в выгрузке отсутствует.",
        ),
        (
            10,
            60,
            "EXPORT_NOTE",
            "При сверке выгрузки отмечены отдельные отсутствующие минутные записи.",
        ),
        (
            3,
            40,
            "PANEL_READING",
            "На панели отображается 65 единиц в час; "
            "заявленная оператором обычная скорость — 100.",
        ),
        (
            1,
            30,
            "SHIFT_NOTE",
            "Смена принята, показание локального счётчика записано.",
        ),
    ]
    events = []
    for line_id, age_minutes, code, message in observations:
        events.append({
            "line_id": line_id,
            "occurred_at": timestamp(
                CURRENT_TIME - timedelta(minutes=age_minutes)
            ),
            "code": code,
            "message": message,
        })
    events.sort(key=lambda event: (event["occurred_at"], event["line_id"]))
    return {
        "current_time": timestamp(CURRENT_TIME),
        "telemetry": telemetry,
        "production": production,
        "events": events,
    }


def write_snapshot(path: Path) -> None:
    snapshot = build_snapshot()
    # Исключительное создание защищает также цель символической ссылки.
    with path.open("x", encoding="utf-8") as output:
        current_time_json = json.dumps(snapshot["current_time"])
        output.write("{\n  \"current_time\": " + current_time_json + ",\n")
        sections = ("telemetry", "production", "events")
        for section_index, section_name in enumerate(sections):
            output.write("  " + json.dumps(section_name) + ": [\n")
            records = snapshot[section_name]
            for record_index, record in enumerate(records):
                record_json = json.dumps(
                    record, ensure_ascii=False, separators=(",", ":")
                )
                output.write("    " + record_json)
                is_last_record = record_index == len(records) - 1
                output.write("\n" if is_last_record else ",\n")
            is_last_section = section_index == len(sections) - 1
            output.write("  ]" + ("\n" if is_last_section else ",\n"))
        output.write("}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Явный путь к новому JSON-файлу UTF-8 в существующей папке",
    )
    args = parser.parse_args()
    try:
        write_snapshot(args.output)
    except FileExistsError:
        parser.error(f"Файл уже существует, перезапись запрещена: {args.output}")
    except OSError as error:
        parser.error(f"Не удалось записать файл {args.output}: {error.strerror}")


if __name__ == "__main__":
    main()
