#!/usr/bin/env python3
"""results_v2 (агрегация runs_v2/*.json) → REPORT_V2.md.

Главное: какой ДИАЛЕКТ tool-calling лучше для каждой модели (native/nous/coder_xml),
плюс скоркарта усложнённых задач (instruction/json/agent)."""
import json, os, glob, statistics as st
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
files = sorted(glob.glob(os.path.join(HERE, "runs_v2", "*.json")))
if files:
    raw = []
    for fp in files:
        raw.extend(json.load(open(fp)))
    N_RUNS = len(files)
else:
    raw = json.load(open(os.path.join(HERE, "results_v2.json")))
    N_RUNS = 1

MODELS = ["qwen3.6-35b-a3b", "gpt-oss-120b", "gemma-4-31b"]
DIALECTS = ["native", "nous", "coder_xml"]
AXES = {"instruction": "Следование инструкциям (12 задач)",
        "json": "Structured JSON (вложенность/массивы/enum)",
        "agent": "Агент-цикл (мультифайл/ошибки/дистракторы)"}

tc_score = defaultdict(list)   # (model,dialect) -> [0/1]
tc_parse = defaultdict(list)   # (model,dialect) -> [0/1]
ax_score = defaultdict(list)   # (model,axis) -> [0/1]
agent_turns = defaultdict(list)
errors = 0
for r in raw:
    if "error" in r:
        errors += 1
        continue
    if r["axis"] == "toolcall":
        tc_score[(r["model"], r["variant"])].append(r["score"])
        tc_parse[(r["model"], r["variant"])].append(1 if r.get("parsed_ok") else 0)
    else:
        ax_score[(r["model"], r["axis"])].append(r["score"])
        if r["axis"] == "agent":
            agent_turns[r["model"]].append(r.get("turns", 0))


def pct(lst):
    return 100 * st.mean(lst) if lst else float("nan")


L = []
L.append("# Бенчмарк v2 — сложные задачи + сравнение диалектов tool-calling\n")
L.append(f"Агрегировано по **{N_RUNS} прогонам**, {len(raw)} записей, ошибок: {errors}. "
         "Каждая модель — на своём оптимуме thinking (qwen ON, gpt-oss OFF, gemma —).\n")

# --- Тест тезиса: диалекты ---
L.append("## Главное: какой формат tool-calling лучше (% верных вызовов)\n")
L.append("Проверка тезиса скилла «родной диалект». native = OpenAI `tools`; "
         "nous = `<tool_call>{json}`; coder_xml = `<function=..><parameter=..>`. "
         "8 задач с 6 тулами-дистракторами.\n")
L.append("| Модель | native | nous | coder_xml | лучший |")
L.append("|---|---|---|---|---|")
best_dialect = {}
for m in MODELS:
    vals = {d: pct(tc_score[(m, d)]) for d in DIALECTS}
    best = max(DIALECTS, key=lambda d: vals[d] if vals[d] == vals[d] else -1)
    best_dialect[m] = best
    row = [m] + [f"{vals[d]:.0f}" + (" ✅" if d == best else "") for d in DIALECTS] + [f"**{best}**"]
    L.append("| " + " | ".join(row) + " |")
L.append("")
L.append("### Доля синтаксически валидных вызовов (parsed_ok, %)\n")
L.append("Отдельно от корректности — просто «сумела ли модель выдать формат».\n")
L.append("| Модель | native | nous | coder_xml |")
L.append("|---|---|---|---|")
for m in MODELS:
    row = [m] + [f"{pct(tc_parse[(m, d)]):.0f}" for d in DIALECTS]
    L.append("| " + " | ".join(row) + " |")
L.append("")

# --- Скоркарта сложных задач ---
L.append("## Скоркарта усложнённых задач (% успеха)\n")
L.append("| Ось | " + " | ".join(MODELS) + " |")
L.append("|" + "---|" * (1 + len(MODELS)))
for ax, label in AXES.items():
    row = [label] + [f"{pct(ax_score[(m, ax)]):.0f}" for m in MODELS]
    L.append("| " + " | ".join(row) + " |")
row = ["Агент: ср. ходов"] + [f"{st.mean(agent_turns[m]):.1f}" if agent_turns[m] else "—" for m in MODELS]
L.append("| " + " | ".join(row) + " |")
L.append("")

# --- Выводы ---
L.append("## Выводы\n")
for m in MODELS:
    vals = {d: pct(tc_score[(m, d)]) for d in DIALECTS}
    nat, best = vals["native"], best_dialect[m]
    delta = vals[best] - nat
    verdict = ("нативный формат оптимален" if best == "native"
               else f"родной диалект `{best}` лучше native на {delta:+.0f} п.п.")
    L.append(f"- **{m}:** лучший диалог tool-call — `{best}` ({vals[best]:.0f}%); {verdict}.")
L.append("")

report = "\n".join(L)
open(os.path.join(HERE, "REPORT_V2.md"), "w").write(report)
print(report)
print(f"\nwrote REPORT_V2.md ({len(raw)} records, {errors} errors, {N_RUNS} runs)")
