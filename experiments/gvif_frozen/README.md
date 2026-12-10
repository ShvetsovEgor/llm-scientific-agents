# Контрольная оценка Qwen на GVIF

Вариант V1 и однопроходный baseline взяты из коммита `0d8f060c647f23219ff91b35780cabe225d925b1`. В нём ещё нет статьи GVIF и её утверждений. Вход — шесть исходных записей GVIF из общего inputs.jsonl. Поиск, промпты, веса, грамматика вердиктов и настройки генерации одинаковы с зафиксированной версией каждого метода. Оба метода получают только текст утверждения и структурированную статью. Итоговые решения используются после запуска.

Оба метода выдали warranted шесть раз. У каждого 3/6 правильных вердиктов относительно тогдашнего эталона, точность ссылок 3/12, полнота 3/19, точное совпадение набора 0/6. На этой статье второй вызов не улучшил эти четыре показателя. Прогоны относятся к Qwen V1. V2 настраивался с использованием GVIF.

Входы этого каталога — снятые фразы 004 и 005, с «без ухудшения» и «всегда». В текущей сдаче эти две фразы заменены, и их вердикт в `final_annotations.jsonl` теперь warranted. Числа 3/6 нельзя пересчитывать по текущему итоговому файлу: модели отвечали на прежние фразы.

## Воспроизведение

Из корня Git-репозитория в окружении проекта:

```bash
d=experiments/gvif_frozen
tmpdir_run=$(mktemp -d)
git archive 0d8f060c647f23219ff91b35780cabe225d925b1 run.py src schemas | tar -xf - -C "$tmpdir_run"
mkdir -p "$tmpdir_run/data/papers"
cp data/papers/GVIF2025.json "$tmpdir_run/data/papers/"
for method in baseline agent; do
  python "$tmpdir_run/run.py" --method "$method" --input "$d/inputs.jsonl" --output "$tmpdir_run/$method.jsonl" --log "$tmpdir_run/${method}_trace.jsonl"
done
```

Пересчёт по сохранённым выходам из корня проекта:

```python
from pathlib import Path
from src.metrics import score
from src.paper_loader import read_jsonl

d = Path("experiments/gvif_frozen")
gold = read_jsonl(d / "gold.jsonl")
for method in ("baseline", "agent"):
    print(method, score(gold, read_jsonl(d / f"{method}.jsonl")))
```
