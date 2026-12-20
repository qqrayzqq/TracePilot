# Как TracePilot проверил линию 3

В этом диалоге работала локальная Qwen 3.5 9B через LiteLLM и Google ADK. Измерения синтетические. Числа фиксированы снимком. Порядок проверок и формулировки зависят от модели.

> Вы — Проверь линию 3 за последние 24 часа.
>
> TracePilot — Какой обычно выпуск в час и сколько единиц в час показывает панель?
>
> Вы — Норма 100 единиц в час, на панели 65.

## Весь путь в семи шагах

| Шаг | Что получает функция | Что получается |
| --- | --- | --- |
| 1. `load_snapshot` | Путь к файлу | `LocalData` с записями всех линий в памяти |
| 2. `process_message` | Фразу про линию 3 и текущую сессию | `IntakeResponse` с черновиком и вопросом |
| 3. Снова `process_message` | Ответ про 100 и 65, ту же сессию | `IntakeResponse` с полным черновиком |
| 4. `draft_to_investigation` | Полный черновик | `Investigation` с четырьмя числами |
| 5. `build_tool_registry` внутри `run_diagnosis` | Расследование, время и репозитории | Словарь доступных функций |
| 6. `ToolExecutor.execute` | Имя функции, выбранной моделью | `ToolCallRecord` с результатом. В этом запуске шаг повторился дважды |
| 7. `_checked_report` | Историю проверок и текст модели | Строку для терминала |

Для первого чтения достаточно этой таблицы. Дальше можно открыть нужный шаг и сверить значения прямо в отладчике.

```mermaid
sequenceDiagram
  participant cli as TracePilot
  participant adk as ADK
  participant llm as Qwen
  participant tools as Инструменты
  participant db as Репозитории
  cli->>db: Загрузить data.json один раз
  cli->>adk: Линия 3 за сутки
  adk->>llm: Запрос со схемой IntakeResponse
  llm-->>adk: Черновик и вопрос
  adk-->>cli: Событие с текстом JSON
  cli->>adk: Норма 100, панель 65
  adk->>llm: Диалог с уточнением
  llm-->>adk: Заполненный черновик
  adk-->>cli: Событие с текстом JSON
  cli->>adk: Новая сессия диагностики
  adk->>llm: Параметры и описания проверок
  llm-->>adk: Два вызова инструментов
  adk->>tools: Выполнить каждую проверку
  tools->>db: Прочитать данные линии 3
  db-->>tools: Записи и время обновления
  tools->>cli: Уведомить через on_record
  tools-->>adk: Словари с результатами
  adk->>llm: Передать оба результата
  llm-->>adk: Текст гипотезы
  adk-->>cli: Финальное событие
```

На схеме ADK включает адаптер LiteLLM. Одной стрелкой показана обработка двух проверок. Каждая даёт собственную запись в истории.

## 1. [main.py](../main.py) и [snapshot.py](../tracepilot/snapshot.py) · откуда взялись данные

При `uv run main.py` Python вызывает `run()`. Переменная `args.data` равна `None`. Выражение `args.data or Path(__file__).with_name("data.json")` выбирает файл рядом с программой. Если передать `--data examples/snapshot.json`, Python возьмёт указанный файл. В старом запуске `--demo A` буква была значением аргумента `--demo`. В текущем парсере такого аргумента уже нет.

Внутри `load_snapshot(path)` выполняются четыре шага.

1. `path.read_bytes()` возвращает байты файла. `json.loads(..., object_pairs_hook=_unique_fields)` проверяет повторы ключей в каждом JSON-объекте, пока их ещё видно. Иначе второе значение одного ключа могло бы незаметно заменить первое.
2. `Snapshot.model_validate_json(raw)` читает те же байты в строгом режиме Pydantic. Создаёт `Snapshot` с полями `current_time`, `telemetry`, `production` и `events`. Время из строки с суффиксом Z становится объектом `datetime` с часовым поясом UTC. Пустые списки разрешены. Лишние поля запрещены.
3. `TelemetryReading` хранит номер линии и время последнего обновления или `None`. [ProductionRecord](../tracepilot/production/record.py) хранит начало одной минуты и целое число выпущенных изделий, включая ноль. Валидатор приводит время к UTC и проверяет начало минуты. [EventRecord](../tracepilot/events/record.py) хранит момент события, код и сообщение. У события допустимы секунды. Повтор телеметрии одной линии и повтор производственной минуты одной линии отклоняются.
4. Загрузчик группирует объекты по `line_id`. В [репозитории производства](../tracepilot/production/in_memory.py) списки сортируются по времени. Возвращается `LocalData` с тремя репозиториями, множеством известных линий и временем снимка. Модель на этом этапе ещё не вызывалась.

В файле для линии 3 есть такая запись.

```json
{"line_id":3,"last_updated_at":"2026-12-20T11:20:00Z"}
```

Она сообщает время обновления. Причину расхождения с панелью из неё узнать нельзя.

## 2. [cli/dialogue.py](../tracepilot/cli/dialogue.py) · первый вопрос

`asyncio.run(chat(source))` запускает цикл. Внутри `collect_investigation()` создаёт [агента сбора параметров](../tracepilot/agents/intake/agent.py), `InMemoryRunner` и сессию. Фабрика [create_local_model()](../tracepilot/agents/local_model.py) настраивает локальную модель. `output_schema=IntakeResponse` задаёт ожидаемую структуру ответа.

`input()` возвращает строку Python. Пустая строка пропускается, команда «выход» завершает чат. Наше сообщение уходит в [process_message(runner, session, message)](../tracepilot/agents/intake/service.py). Мы используем тот же runner при уточнении, поскольку он владеет хранилищем сессий в памяти. По `session.user_id` и `session.id` ADK находит нужную историю в этом хранилище.

## 3. [responses.py](../tracepilot/agents/responses.py) · что такое Content, Part и Event

`run_turn()` оформляет вход в формате ADK.

```python
content = types.Content(
    role="user",
    parts=[types.Part.from_text(text=message)],
)
```

Здесь `Content` — одно сообщение, `parts` — упорядоченный список его частей. У входящего вопроса одна часть с полем `text`. У ответа модели в этом же списке могут быть вызовы функций.

`runner.run_async(...)` возвращает асинхронный генератор. Цикл `async for event in events` ждёт очередное событие. `Event` описывает шаг исполнения. У него есть автор, признаки ошибки или промежуточного ответа и, если есть содержимое, `content`. Событие ADK и событие производственного журнала `EventRecord` относятся к разным процессам.

`final_text(event)` сначала проверяет ошибку. Затем пропускает промежуточные события и события без содержимого. В финальном сообщении склеивает видимые текстовые части в порядке списка. Служебные части с `thought=True` исключает. `run_turn()` дочитывает поток и возвращает последний подходящий текст. Если такого текста нет, возбуждает `AgentResponseError`. Контекстный менеджер `aclosing` закрывает поток и при исключении.

## 4. [intake/service.py](../tracepilot/agents/intake/service.py) · в какой строке JSON становится моделью

Вот содержимое `part.text` первого ответа в записанном запуске. Для Python на этой границе это **строка** с текстом JSON.

```json
{
  "draft": {
    "line_id": 3,
    "period_hours": 24,
    "baseline_units_per_hour": null,
    "dashboard_units_per_hour": null
  },
  "clarification_question": "Какова обычная производительность линии в час и сколько единиц было произведено за эти 24 часа?"
}
```

```python
answer = await run_turn(runner, session, message)
response = IntakeResponse.model_validate_json(answer)
```

Вторая строка сразу создаёт [IntakeResponse](../tracepilot/agents/intake/response.py). Вложенное поле `response.draft` имеет тип [InvestigationDraft](../tracepilot/investigation/draft.py). Значение JSON `null` стало Python `None`. Строгие ограничения допускают положительные номер линии, период и норму, а для панели также ноль.

- `draft.missing_fields` перебирает значения словаря и выбирает только поля со значением `None`. Здесь это норма и показание панели.
- `draft.is_complete` вычисляет `not self.missing_fields`. Сейчас это `False`. Обе функции с `@property` вычисляются при обращении и не создают дополнительных полей в `model_dump()`.
- `IntakeResponse.validate_consistency()` требует вопрос при пропусках и запрещает его при полном черновике. Так мы замечаем противоречивый JSON. Валидатор не знает, действительно ли модель правильно поняла исходную фразу.
- [clarification()](../tracepilot/cli/presentation.py) проверяет формулировку. Обрати внимание на разницу между JSON и текстом в консоли. В JSON агент спросил про общий выпуск за сутки, хотя нам нужно показание панели за час. Поле панели пустое, а про панель в вопросе ничего нет. Поэтому Python вывел «Какой обычно выпуск в час и сколько единиц в час показывает панель?». Эта же функция заменяет технические имена в вопросах.

## 5. [mapper.py](../tracepilot/investigation/mapper.py) · от уточнения к расследованию

В том же цикле отправляется «Норма 100 единиц в час, на панели 65». Модель видит историю и возвращает новый полный черновик. Значение `clarification_question` теперь равно `null`. В Python первое и второе сообщения не складываются через `dict.update()`. Модель заново возвращает все четыре поля, а Pydantic проверяет полученный объект.

`draft_to_investigation()` отклонит неполный черновик. При полном эти две формы вызова эквивалентны для нашего примера.

```python
investigation = Investigation(**draft.model_dump())

investigation = Investigation(
    line_id=3,
    period_hours=24,
    baseline_units_per_hour=100,
    dashboard_units_per_hour=65,
)
```

[Investigation](../tracepilot/investigation/model.py) — обычный класс Python. Для него уже известны все значения. Отдельная модель `InvestigationRequest` нужна только пути с готовым структурированным запросом. Чат идёт прямо от черновика к расследованию.

## 6. [cli/dialogue.py](../tracepilot/cli/dialogue.py) и [diagnostic/service.py](../tracepilot/agents/diagnostic/service.py) · переход к диагностике

`investigate()` проверяет, есть ли линия в `source.line_ids`. Номер 3 есть. Для снимка опорное время — 20 декабря 2026 года, 12:00 UTC. Без `current_time` программа берёт момент начала диагностики. [completed_minute_window()](../tracepilot/investigation/window.py) отбрасывает незавершённую минуту, вычитает 24 часа и возвращает границы в UTC.

`run_diagnosis()` создаёт [реестр](../tracepilot/execution/registry.py), [AgentContext](../tracepilot/execution/context.py), [ToolExecutor](../tracepilot/execution/executor.py) и [диагностического агента](../tracepilot/agents/diagnostic/agent.py). Для него открывается своя сессия. Историю вопросов ему пересказывать не нужно. Программа формирует из проверенных параметров английское сообщение. Вот его текст из запуска.

```text
On production line 3, over the last 24 hours, the dashboard reports 65 units per hour against a baseline of 100 units per hour. Reference time: 2026-12-20T12:00:00+00:00. Investigate and explain the possible cause.
```

Агент знает жалобу, время и доступные проверки. Значения счётчика и время последнего обновления он узнаёт только при вызове инструментов.

## 7. [diagnostic/agent.py](../tracepilot/agents/diagnostic/agent.py) · три события одного запуска

В этом прогоне `run_turn()` получил три диагностических события. В таблице показаны видимые части. Такую последовательность удалось наблюдать при локальном запуске. Число событий заранее не задано.

| Событие | Финальное | Видимые части в порядке поступления |
| --- | --- | --- |
| 1 | Нет | Текст «Проверю данные производства…», `FunctionCall(name="get_production_counter", args={})`, `FunctionCall(name="get_telemetry_freshness", args={})` |
| 2 | Нет | Два `FunctionResponse`. У каждого в `.response` находится словарь Python |
| 3 | Да | Текст с интерпретацией модели на русском языке |

Если взять `event.content.parts[0].text` в первом событии, получится обещание проверить. Во втором у первой части нет текста. Поэтому наш код проверяет событие целиком. Исполнение запрошенных функций организует ADK. Повторный запуск в цикле чтения событий удвоил бы проверки.

### Почему аргументы пустые

В `create_diagnostic_agent()` зарегистрирована обёртка `get_production_counter()`. Ей не нужны аргументы от модели. Внутри она вызывает `execute("get_production_counter")`. Далее срабатывают следующие методы.

1. `ToolExecutor.execute()` проверяет `context.calls_remaining` и присваивает номер начатой проверке. Пока история пуста, номер равен 1.
2. [execute_tool()](../tracepilot/execution/dispatcher.py) ищет имя в словаре. Переменная `tool` хранит вызываемый объект. Скобки в `tool()` запускают его.
3. В [build_tool_registry()](../tracepilot/execution/registry.py) мы ранее создали функцию через `lambda`. Это замыкание. Ему по-прежнему доступны `investigation`, `current_time` и нужный репозиторий. Здесь происходит вызов функции из пакета `production`, которая уже принимает четыре аргумента.

```python
get_production_counter(
    line_id=investigation.line_id,             # 3
    period_hours=investigation.period_hours,   # 24
    current_time=current_time,                 # 20.12.2026 12:00 UTC
    repository=production_repository,
)
```

Смена линии в следующем расследовании даёт новое замыкание с новым `investigation`. Сами репозитории продолжают хранить все десять линий.

## 8. [production/tools.py](../tracepilot/production/tools.py) · кто посчитал 100 единиц в час

Вызов `repository.get_production_records()` выбирает отсортированный список линии 3. Два `bisect_left` находят индекс первой записи с началом не раньше 19 декабря 12:00 и индекс первой записи с началом не раньше 20 декабря 12:00. Срез `records[left:right]` берёт минуты от 12:00 первого дня до 11:59 второго. Минута, начинающаяся в 12:00 второго дня, относится к следующему интервалу.

[ProductionCounterResult](../tracepilot/production/result.py) проверяет порядок и выравнивание границ, допустимое количество минут и согласованность полей при ошибке. Результат за эти сутки выглядит так.

| Поле | Откуда оно взялось | Значение |
| --- | --- | --- |
| `received_records` | `len(records)` | 1440 |
| `observed_units` | Сумма минутных `produced_units` | 2400 |
| `expected_records` | Длительность окна в минутах | 1440 |
| `coverage_percent` | 1440 × 100 / 1440 | 100,0 |
| `observed_units_per_hour` | 2400 × 60 / 1440 | 100,0 |
| `status` | Все ожидаемые минуты получены | `success` |

Последние четыре поля вычисляются при обращении и входят в сериализацию благодаря `@computed_field`. Свойство `coverage_label` служит только для печати. При одной пропущенной минуте из 2160 оно покажет «<100%», даже если округление даёт 100,0.

## 9. [telemetry/tools.py](../tracepilot/telemetry/tools.py) и [events/tools.py](../tracepilot/events/tools.py) · две другие проверки

У второй запрошенной функции тот же путь до репозитория. `get_last_update(3)` вернул 11:20 UTC. Вычитание из 12:00 даёт 2400 секунд. Поле `age_minutes` делит их на 60. [TelemetryFreshnessResult](../tracepilot/telemetry/result.py) при успехе требует время и неотрицательный возраст. Отсутствие отметки даёт `no_data`, будущая отметка или сбой чтения дают `error`. Для одной отметки частичного покрытия нет.

Журнал в этом прогоне модель **не вызывала**. Если она выберет `get_event_logs`, [репозиторий](../tracepilot/events/in_memory.py) отфильтрует события линии по тому же полуоткрытому интервалу. [EventLogsResult](../tracepilot/events/result.py) проверит линию и время каждого события. Пустой кортеж означает, что записей не найдено. При сбое чтения будет `events=None` и сообщение об ошибке.

## 10. [execution/record.py](../tracepilot/execution/record.py) · где срабатывает on_record

После каждой начатой проверки исполнитель создаёт `ToolCallRecord` и добавляет его в `context.tool_call_history`. Для первой проверки `record.result` — это `ProductionCounterResult`. Для второй — `TelemetryFreshnessResult`. У обеих записей `execution_error=None`.

Проверка может вернуть результат со статусом `error`. Тогда объект результата существует. Если сама функция неожиданно выбросила исключение, диспетчер оборачивает его в `ToolExecutionError`, а исполнитель записывает `execution_error` и `result=None`. Валидатор требует ровно одно из этих двух полей. Поэтому до чтения `record.result.status` проверяем, есть ли результат.

```python
# cli/dialogue.py → run_diagnosis(...)
on_record=show_record

# diagnostic/service.py → создание агента
agent = create_diagnostic_agent(ToolExecutor(context), on_record=on_record)

# diagnostic/agent.py → внутри вложенной функции execute()
payload = record.model_dump(mode="json", exclude={"called_at"})
if on_record is not None:
    on_record(record)
return payload
```

`on_record` — наш параметр для функции обратного вызова. Тип `Callable[[ToolCallRecord], None] | None` читается так — можно передать функцию, которая принимает одну запись и ничего полезного не возвращает, либо `None`. В этом запуске `on_record(record)` вызвал [show_record(record)](../tracepilot/cli/presentation.py). В терминале появилась строка «Проверка 1 из 5…». Без наблюдателя вычисления и возврат словаря сохранятся.

`called_at` фиксирует время выполнения на ноутбуке. Мы оставили его в истории и исключили из ответа модели, чтобы не смешать дату запуска с датой снимка. У каждого расследования свой лимит в пять начатых проверок. Отказ по лимиту не создаёт шестую запись. Лимит обращений к LLM задаётся отдельно. При первом текстовом ответе без единой проверки сервис один раз напоминает агенту о необходимости вызвать инструменты. Если история по-прежнему пуста, вывод отклоняется.

## 11. [responses.py](../tracepilot/agents/responses.py) · как результат вернулся к модели

Вторая часть второго диагностического события содержала следующий словарь в `part.function_response.response`. Запись приведена в синтаксисе Python.

```python
{
    "call_number": 2,
    "tool_name": "get_telemetry_freshness",
    "result": {
        "line_id": 3,
        "status": "success",
        "last_updated_at": "2026-12-20T11:20:00Z",
        "age_seconds": 2400,
        "error_message": None,
        "age_minutes": 40.0,
    },
    "execution_error": None,
}
```

| Выражение | Тип результата |
| --- | --- |
| `path.read_bytes()` | `bytes` с JSON из файла |
| `Snapshot.model_validate_json(raw)` | Объект `Snapshot` с вложенными моделями |
| `IntakeResponse.model_validate_json(answer)` | Объект `IntakeResponse` из строки JSON |
| `draft.model_dump()` | Словарь Python для конструктора |
| `record.model_dump(mode="json")` | Словарь с данными, пригодными для JSON. Например, время становится строкой |
| `record.model_dump_json()` | Строка JSON. Этот способ в обёртке не нужен |
| `run_turn(...)` после `await` | Строка. У агента сбора параметров в ней JSON, у диагноста — обычный текст |

Словарь возвращается из обёртки в ADK. Дальнейшую упаковку для следующего запроса к локальной модели выполняют ADK и LiteLLM. Наше наблюдение заканчивается на уровне событий ADK, сетевой пакет Ollama мы не перехватывали.

## 12. [diagnostic/service.py](../tracepilot/agents/diagnostic/service.py) · кому принадлежит вывод

`_checked_report()` берёт цифры из истории. На линии 3 за сутки получено 2400 единиц, средняя скорость совпала с нормой. Последняя отметка телеметрии была 40 минут назад. Модель предположила задержку панели и слишком уверенно назвала работу линии нормальной. У нас нет доказательств, что линия работала без перерывов, или что именно задержка объясняет 65 на панели. Среднее за сутки и текущее показание относятся к разным временным масштабам.

В отдельном запуске на линии 4 получили 2200 единиц за 1320 из 1440 минут. За 120 минут данных нет. В такой ветке Python показывает измеренные значения и предупреждение о пропуске. Гипотеза модели не заменяет отсутствующие измерения.

В запуске на линии 5 за те же сутки счётчик вернул 2000 единиц и полное покрытие. В файле есть 240 нулевых минут и два сообщения об остановке и запуске. Модель вызвала только счётчик и телеметрию. Счётчик передал сумму и покрытие, без поминутного ряда. Поэтому модель не видела, в какие часы выпуск был нулевым. Узнать об остановке она могла из журнала, если бы запросила его. Инструкция с просьбой прочитать журнал не гарантирует такого вызова.

После отчёта `chat()` снова вызывает `collect_investigation()`. У следующего расследования новые сессии, история и лимит. Набор наблюдений остаётся прежним до перезапуска.

### Где поставить первые три точки останова в PyCharm

1. В `intake/service.py` на `return IntakeResponse.model_validate_json(answer)` посмотри на `type(answer)` и саму строку.
2. В `cli/dialogue.py` на `if response.draft.is_complete` сравни `response.draft.model_dump()` и `response.draft.missing_fields` после первого и второго сообщений.
3. В `diagnostic/agent.py` на `on_record(record)` сравни `type(record)`, `type(record.result)` и `type(payload)`. Не вызывай в отладчике `executor.execute()` повторно, иначе потратишь ещё одну проверку.
