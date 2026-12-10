# Повторный запуск на GVIF

Вариант из шести утверждений отличается от исходного в строках 004 и 005. Точные входы сохранены в inputs.jsonl. Обоснования и опорные фрагменты для последующей сверки находятся в reference_draft.jsonl. Строки со статусом draft_for_review не являются подтверждением независимой проверки участником.

Из корня проекта:

```bash
d=experiments/gvif_revision
mkdir -p outputs/repeat
for m in baseline agent; do
  python run.py --method "$m" --input "$d/inputs.jsonl" --output "outputs/repeat/$m.jsonl" --log "outputs/repeat/${m}_trace.jsonl"
  python scripts/score.py --gold "$d/reference_draft.jsonl" --pred "outputs/repeat/$m.jsonl"
done
```

Метрики scores.json пересчитываются из сохранённых ответов той же командой score.py с --pred experiments/gvif_revision/baseline.jsonl или agent.jsonl.
