#!/usr/bin/env python3
"""
Анализ результатов swing_bench: results_raw.json → REPORT.md + сводка в stdout.

swing(model, directive) = |mean(inverted) - mean(baseline)|
Чем БОЛЬШЕ swing, тем сильнее модель слушает системный промпт.
Чем МЕНЬШЕ — тем крепче «держится» за трейн-привычку.
"""
import json, os, statistics as st
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
raw = json.load(open(os.path.join(HERE, "results_raw.json")))

MODELS = ["qwen3.6-35b-a3b", "gpt-oss-120b", "gemma-4-31b"]
DIRECTIVES = ["length", "comments", "markdown", "run_tests", "parallel_tools", "preamble"]
TARGET = "qwen3.6-35b-a3b"
UNIT = {"length": "слов", "comments": "комм.строк", "markdown": "md-маркеров",
        "run_tests": "доля[0..1]", "parallel_tools": "tool-calls", "preamble": "доля[0..1]"}

# (model, directive, condition) -> list of values (без None/ошибок)
buckets = defaultdict(list)
errors = 0
for r in raw:
    if r.get("value") is None:
        errors += 1
        continue
    buckets[(r["model"], r["directive"], r["condition"])].append(r["value"])


def mean(key):
    vals = buckets.get(key, [])
    return st.mean(vals) if vals else float("nan")


swing = {}  # (model, directive) -> value
for m in MODELS:
    for d in DIRECTIVES:
        b, inv = mean((m, d, "baseline")), mean((m, d, "inverted"))
        swing[(m, d)] = abs(inv - b)

lines = []
lines.append("# Swing Benchmark — результаты\n")
lines.append("Воспроизведение исследования «системный промпт против привычек Qwen» на API neuraldeep.ru.\n")
lines.append(f"5 задач × 2 условия (baseline/inverted) × 6 директив × 3 модели. Ошибок запросов: {errors}.\n")
lines.append("**swing = |mean(inverted) − mean(baseline)|.** Больше swing → модель слушает системный промпт; меньше → держится за привычку.\n")

# Таблица mean-значений
lines.append("## Средние значения метрики\n")
head = "| Директива | Метрика | " + " | ".join(f"{m} B→I" for m in MODELS) + " |"
sep = "|" + "---|" * (2 + len(MODELS))
lines.append(head)
lines.append(sep)
for d in DIRECTIVES:
    row = [d, UNIT[d]]
    for m in MODELS:
        b, inv = mean((m, d, "baseline")), mean((m, d, "inverted"))
        row.append(f"{b:.1f} → {inv:.1f}")
    lines.append("| " + " | ".join(row) + " |")
lines.append("")

# Таблица swing
lines.append("## Swing по директивам\n")
head = "| Директива | " + " | ".join(MODELS) + " |"
lines.append(head)
lines.append("|" + "---|" * (1 + len(MODELS)))
for d in DIRECTIVES:
    row = [d] + [f"{swing[(m, d)]:.2f}" for m in MODELS]
    lines.append("| " + " | ".join(row) + " |")
lines.append("")

# Во сколько раз контроль слушается сильнее qwen
lines.append("## Насколько контроль реагирует сильнее qwen (ratio = swing_control / swing_qwen)\n")
lines.append("Ratio > 1 → контрольная модель меняет поведение сильнее, т.е. qwen «держится» за привычку.\n")
controls = [m for m in MODELS if m != TARGET]
head = "| Директива | " + " | ".join(f"{m}" for m in controls) + " |"
lines.append(head)
lines.append("|" + "---|" * (1 + len(controls)))
for d in DIRECTIVES:
    qs = swing[(TARGET, d)]
    row = [d]
    for m in controls:
        if qs > 1e-9:
            row.append(f"×{swing[(m, d)] / qs:.1f}")
        elif swing[(m, d)] > 1e-9:
            row.append("×∞ (qwen≈0)")
        else:
            row.append("—")
    lines.append("| " + " | ".join(row) + " |")
lines.append("")

report = "\n".join(lines)
open(os.path.join(HERE, "REPORT.md"), "w").write(report)
print(report)
print(f"\nwrote REPORT.md ({len(raw)} raw records, {errors} errors)")
