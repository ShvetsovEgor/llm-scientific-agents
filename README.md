# SciAudit · проверка утверждений по научной статье

Проект проверяет 14 утверждений по двум публикациям: восемь по Xi и соавторам и шесть по GVIF. В [отчёте](reports/report.pdf) приведены анализ доказательств и отдельный эксперимент на исправленных формулировках GVIF. [Исходный Markdown](reports/report.md).

Для проверки доступны [разбор шести исходных утверждений](reports/gvif_review.md), [исправленные входы](experiments/gvif_revision/inputs.jsonl) и [результаты повторного запуска](experiments/gvif_revision/scores.json). Для исходных формулировок доступны 14 итоговых решений после перекрёстной проверки: восемь по Xi и шесть по GVIF.

## Разметка

| Этап | Xi (8 утверждений) | GVIF (6 утверждений) | Файлы |
|---|---|---|---|
| Самостоятельная разметка | participant_01 | participant_02 | [Вердикты, доказательства и обоснования](data/submission/manual.jsonl) |
| Проверка ответа обычной LLM по статье | participant_01 | participant_02 | [Ответ модели](data/submission/llm_raw.jsonl) · [Решение участника](data/submission/llm_corrected.jsonl) |
| Проверка ответа автономного агента по статье | participant_01 | participant_02 | [Ответ агента](data/submission/agent_raw.jsonl) · [Решение участника](data/submission/agent_corrected.jsonl) |
| Перекрёстная проверка | participant_02 | participant_01 | [14 проверок по источникам](data/submission/reviews.jsonl) · [14 согласованных решений](data/submission/final_annotations.jsonl) |

В `manual.jsonl` сохранены первоначальные вердикты, ссылки и обоснования автора. После сверки с `reviews.jsonl` и `final_annotations.jsonl` в каждой из 14 строк указаны другой участник в `reviewer_id` и статус `agreed`. В двух файлах `*_corrected.jsonl` проверяющий — студент, сверивший машинный ответ со статьёй. Отдельный эксперимент с повторным вызовом Qwen сохранён в [ответах модели](outputs/hybrid_predictions.jsonl) и [трассировке](logs/hybrid_trace.jsonl).

Для Xi общее время ручной разметки: 86 минут. Для проверок Qwen и агента 38–48 и 34–44 минут.

## Результаты

Из восьми утверждений итоговый разбор подтвердил шесть. Причинный вывод о планировании в BabyAI оказался сильнее данных, а таблица 8 опровергла утверждение о переносе экспериментов с REINFORCE++ на будущее. Qwen и автономный агент дали warranted во всех восьми случаях. После самопроверки Qwen сохранила вердикты и ссылки для каждого утверждения. У Qwen совпали 6 из 10 опорных идентификаторов, у агента — 7 из 10. Эти показатели относятся к автоматическим ответам по одной статье, Xi. Эталон согласован двумя участниками. [Расчёт всех метрик](outputs/scores.json) · [Проверка устойчивости на 16 вариантах](data/robustness/) · [Сведения о вкладе](reports/contributions.md).

На шести исходных утверждениях GVIF отдельно сравнены однопроходная Qwen и агент V1 из версии, зафиксированной до добавления этой статьи. Разобрать каждый из 12 ответов и повторить запуск можно по [материалам контрольного эксперимента](experiments/gvif_frozen/README.md).

## Как проверить и воспроизвести

Команды выполняются из корня распакованного проекта. Для проверки уже сохранённых данных повторный инференс не нужен.

```bash
python -m pip install -r requirements.txt
python scripts/check_submission.py
python -m unittest discover -s tests -v
python scripts/score.py --study --output outputs/recount.json
```

Для повторного инференса используется Qwen/Qwen1.5-0.5B-Chat с закреплённой ревизией. При первом запуске Transformers загружает веса. Для автономного запуска доступен параметр `--model-path` с локальной копией той же ревизии. Эксперимент выполнен в float32 на CPU. Следующие команды складывают новые результаты в отдельный каталог.

```bash
mkdir -p outputs/rerun
python run.py --method baseline --input data/submission/inputs.jsonl --output outputs/rerun/llm_raw.jsonl --log outputs/rerun/llm_trace.jsonl
python scripts/model_review.py --mode hybrid --drafts outputs/rerun/llm_raw.jsonl --out-dir outputs/rerun
python run.py --method agent --input data/submission/inputs.jsonl --output outputs/rerun/agent_raw.jsonl --log outputs/rerun/agent_trace.jsonl
python run.py --method agent --input data/robustness/inputs.jsonl --output outputs/rerun/variants.jsonl --log outputs/rerun/variant_trace.jsonl
python run.py --method agent_v2 --input data/submission/inputs.jsonl --output outputs/rerun/agent_v2.jsonl --log outputs/rerun/agent_v2_trace.jsonl
python scripts/model_review.py --mode independent --out-dir outputs/rerun
```

## Сравнение на статье GVIF

Шесть утверждений из *Generalizing Verifiable Instruction Following* (NeurIPS 2025, пул 25) размечены тремя способами. Ручная разметка сделана до запусков моделей. Агент V2 — DeepSeek через Yandex AI Studio: поиск, проверка достаточности фрагмента и отдельная перепроверка; при упоминании рисунка его кроп читает Qwen3.6. Чистый LLM — один проход Qwen1.5-0.5B по пяти блокам BM25, без второго вызова. Сырые ответы дописаны в [llm_raw.jsonl](data/submission/llm_raw.jsonl) и [agent_raw.jsonl](data/submission/agent_raw.jsonl) после восьми строк по статье Xi. Ручные вердикты лежат в [manual.jsonl](data/submission/manual.jsonl).

Время ручной разметки — записанные минуты. Время моделей — секунды прогона одного утверждения. Однократная загрузка весов Qwen в эти секунды не входит.

| Утверждение | Ручная | Агент V2 | Qwen 0.5B |
|---|---|---|---|
| GVIF2025_001 | warranted, 8 мин | overclaimed, 146 с | warranted, 7.0 с |
| GVIF2025_002 | warranted, 5 мин | warranted, 21 с | warranted, 9.1 с |
| GVIF2025_003 | contradicted, 10 мин | contradicted, 62 с | warranted, 9.7 с |
| GVIF2025_004 | warranted, 7 мин | warranted, 19 с | warranted, 8.4 с |
| GVIF2025_005 | warranted, 6 мин | warranted, 26 с | warranted, 5.9 с |
| GVIF2025_006 | warranted, 9 мин | insufficient, 93 с | warranted, 8.3 с |
| Всего | 45 мин | 6 мин 7 с | 48 с |

Таблица — один прогон на текущих фразах, включая пересказ §5 и §4.3 в 004 и 005. Агент V2 совпал с ручным вердиктом в 4 случаях из 6. На 003 он нашёл расхождение 54,7 и 53,7. На 004 сослался на средние 7 и 6,4 в b112, на 005 — на формулировку «comparably and often even better» в b060. На 001 поставил overclaimed, потому что в найденном фрагменте нет слов strict accuracy. На 006 не открыл таблицу 2 и оставил insufficient. Qwen на всех шести утверждениях ответила warranted и совпала в 5 случаях из 6. Минуты — время человека, секунды — один прогон. На другие статьи эти доли не переносятся.

По эталонным блокам на GVIF у агента V2 точность ссылок 6/7, полнота 6/19, точный набор 1/6. У одного прохода Qwen — 3/12, 3/19 и 0/6. На статье Xi оба режима Qwen дают вердикт 6/8; точность ссылок 6/16 у одного прохода и 7/16 у агента. Числители, разбор ошибок, правки в минутах и устойчивость 8 утверждений — в [reports/report.md](reports/report.md). Устойчивость агента Qwen: вердикт сохранён в 8/8 перефразировках и 8/8 сменах оформления, набор ссылок — в 4/8 и 5/8.

## Архитектура агента DeepSeek-v4 + Qwen V2

Проверяющая модель — `deepseek-v4.1-flash`. Кроп любого рисунка читает `qwen3.6-35b-a3b`. Цикл — [src/agent_v2.py](src/agent_v2.py), температуры и лимиты токенов — [src/yandex_client.py](src/yandex_client.py). Промпт рисунка общий: списывать только видимые подписи и сравнивать серии по направлению. Он не собран под графики одной статьи.

| Число | Значение | Где задано |
|---|---|---|
| Температура и токены планировщика | 0.2 и 700 | [settings.planner](src/yandex_client.py#L52) |
| Температура и токены проверки | 0 и 1500 | [settings.assessor](src/yandex_client.py#L53) |
| Температура и токены самопроверки | 0 и 1200 | [settings.self_check](src/yandex_client.py#L54) |
| Температура, токены и reasoning рисунка | 0, 1200, none | [settings.figure](src/yandex_client.py#L55) |
| Поисков на одно утверждение | 4 | [MAX_SEARCH_STEPS](src/agent_v2.py#L12) |
| Новых блоков за поиск | 4 | [BLOCKS_PER_SEARCH](src/agent_v2.py#L13) |
| Рисунков на одно утверждение | 2 | [MAX_FIGURE_READS](src/agent_v2.py#L14) |
| Символов одного фрагмента | 2500 | [EXCERPT_CHARS](src/agent_v2.py#L15) |

По [14 правилам](lectures/14-правил-проектирования-агента.md) у этой архитектуры выполняются пять пунктов.

- **1.** Успех задан до поиска: один из четырёх вердиктов и блоки статьи, либо `insufficient`.
- **3.** Утверждение целиком уходит в каждый вызов проверки. Планировщик выдаёт только поисковый запрос и сохраняет числа из утверждения.
- **5.** Ручной вердикт в запрос не передаётся. Ищет агент, сверяет человек.
- **8.** Числа, модели и условия, которых нет в переданных фрагментах, доказательством не считаются. Вердикт без найденного блока код заменяет на `insufficient`.
- **11.** Числа берутся из текста. Qwen по кропу говорит, какая серия выше и пересекаются ли линии. Новое число с картинки не входит в доказательство, пока оно не напечатано в текстовом блоке.

Ещё шесть правил закрыты не целиком: отдельные четыре оценки ответа (2), передача человеку внутри цикла (4), проверка, что текст статьи не диктует следующий запрос (6), запись всей системы в трассировке без отдельного подсчёта оборванных запусков (7), самопроверка той же моделью и только по цитатам (10), несколько допустимых путей без оценки первого сбоя (12). Проверенной уверенности на отложенных примерах нет (9). Правила эксперимента не были зафиксированы отдельным протоколом до прогонов (13).

Форма [start.html](start.html) позволяет повторить студенческую разметку по чистому набору входов. В [пилоте](experiments/pilot.zip) сохранена первая версия протокола вместе с её ответами. [Предварительные метрики](outputs/provisional_scores.json) относятся к первоначальному эксперименту. Актуальное сравнение трёх режимов находится в [scores.json](outputs/scores.json).

Шаблон и пять JSON-схем предоставлены курсом. [Репозиторий курса](https://github.com/mcpushka/project-repo/tree/314a311f80264c3e879ee80daeb5c84e8f63ba18) · [Описание источника и лицензии](data/source/NOTICE.md).
