#!/usr/bin/env python3
"""results_full.json → REPORT_FULL.md: скоркарты по осям × конфигурациям + рекомендации per model."""
import json, os, glob, statistics as st
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
# Агрегируем все прогоны из runs/*.json; если их нет — одиночный results_full.json.
run_files = sorted(glob.glob(os.path.join(HERE, "runs", "*.json")))
if run_files:
    raw = []
    for fp in run_files:
        raw.extend(json.load(open(fp)))
    N_RUNS = len(run_files)
else:
    raw = json.load(open(os.path.join(HERE, "results_full.json")))
    N_RUNS = 1

MODELS = ["qwen3.6-35b-a3b", "gpt-oss-120b", "gemma-4-31b"]
CONFIGS = ["think_off", "think_on"]
SCORED = ["instruction", "toolcall", "json", "agent"]
AXIS_RU = {"instruction": "Следование инструкциям", "toolcall": "Корректность tool-call",
           "json": "Structured JSON", "agent": "Агент-цикл (task done)"}

scores = defaultdict(list)      # (model,cfg,axis) -> [0/1]
agent_turns = defaultdict(list)
swing_vals = defaultdict(list)  # (model,cfg,directive,cond) -> [values]
errors = 0
for r in raw:
    if "error" in r:
        errors += 1
        continue
    m, cfg, ax = r["model"], r["config"], r["axis"]
    if ax in SCORED:
        scores[(m, cfg, ax)].append(r["score"])
        if ax == "agent":
            agent_turns[(m, cfg)].append(r.get("turns", 0))
    elif ax == "swing":
        swing_vals[(m, cfg, r["directive"], r["condition"])].append(r["value"])


def rate(m, cfg, ax):
    v = scores.get((m, cfg, ax), [])
    return 100 * st.mean(v) if v else float("nan")


def overall(m, cfg):
    vs = [rate(m, cfg, ax) for ax in SCORED]
    vs = [x for x in vs if x == x]
    return st.mean(vs) if vs else float("nan")


L = []
L.append("# Полный бенчмарк — что лучше подходит каждой модели\n")
L.append(f"3 модели × 2 конфигурации рассуждения × {SCORED} + swing. "
         f"Агрегировано по **{N_RUNS} прогон(ам)**, всего {len(raw)} записей "
         f"(agent — многоходовые). Ошибок: {errors}.\n")
L.append("Все метрики объективны и автопроверяемы. Значения — % успешных прогонов "
         "(agent — доля выполненных задач, tool-call — верный тул+аргументы, "
         "json — валидная схема+верные поля).\n")
L.append("> `think_off` = рассуждения приглушены (qwen `enable_thinking:false`, gpt-oss `reasoning_effort:low`). "
         "`think_on` = усилены. У gemma управляемого тумблера нет — обе колонки идентичны (базовая).\n")

# --- Скоркарта ---
L.append("## Скоркарта (% успеха)\n")
hdr = "| Ось | " + " | ".join(f"{m}<br>{c}" for m in MODELS for c in CONFIGS) + " |"
L.append(hdr)
L.append("|" + "---|" * (1 + len(MODELS) * len(CONFIGS)))
for ax in SCORED:
    row = [AXIS_RU[ax]]
    for m in MODELS:
        for c in CONFIGS:
            row.append(f"{rate(m, c, ax):.0f}")
    L.append("| " + " | ".join(row) + " |")
row = ["**Среднее**"]
for m in MODELS:
    for c in CONFIGS:
        row.append(f"**{overall(m, c):.0f}**")
L.append("| " + " | ".join(row) + " |")
row = ["Агент: ср. ходов"]
for m in MODELS:
    for c in CONFIGS:
        t = agent_turns.get((m, c), [])
        row.append(f"{st.mean(t):.1f}" if t else "—")
L.append("| " + " | ".join(row) + " |")
L.append("")

# --- think on vs off ---
L.append("## Влияние thinking (think_on − think_off, п.п.)\n")
L.append("Плюс → усиление рассуждений помогает; минус → мешает/лишнее.\n")
L.append("| Ось | qwen3.6 | gpt-oss | gemma* |")
L.append("|---|---|---|---|")
for ax in SCORED:
    row = [AXIS_RU[ax]]
    for m in MODELS:
        d = rate(m, "think_on", ax) - rate(m, "think_off", ax)
        row.append(f"{d:+.0f}")
    L.append("| " + " | ".join(row) + " |")
L.append("\n*gemma без тумблера — дельта ≈ шум.\n")

# --- swing под обоими режимами ---
def swing(m, cfg, d):
    b = swing_vals.get((m, cfg, d, "baseline"), [])
    i = swing_vals.get((m, cfg, d, "inverted"), [])
    if not b or not i:
        return float("nan")
    return abs(st.mean(i) - st.mean(b))


L.append("## Steerability (swing) под think_off / think_on\n")
L.append("Больше → сильнее слушает системный промпт.\n")
L.append("| Директива | qwen off/on | gpt-oss off/on | gemma off/on |")
L.append("|---|---|---|---|")
for d in ["length", "comments", "markdown"]:
    row = [d]
    for m in MODELS:
        row.append(f"{swing(m,'think_off',d):.1f} / {swing(m,'think_on',d):.1f}")
    L.append("| " + " | ".join(row) + " |")
L.append("")

# --- рекомендации ---
L.append("## Рекомендации по моделям\n")
for m in MODELS:
    best_cfg = max(CONFIGS, key=lambda c: overall(m, c) if overall(m, c) == overall(m, c) else -1)
    strengths = sorted(SCORED, key=lambda ax: rate(m, best_cfg, ax), reverse=True)
    L.append(f"### {m}")
    L.append(f"- **Лучшая конфигурация:** `{best_cfg}` "
             f"(средний скор {overall(m, best_cfg):.0f}% против {overall(m, [c for c in CONFIGS if c!=best_cfg][0]):.0f}%).")
    L.append(f"- **Сильнее всего:** {AXIS_RU[strengths[0]]} ({rate(m, best_cfg, strengths[0]):.0f}%), "
             f"{AXIS_RU[strengths[1]]} ({rate(m, best_cfg, strengths[1]):.0f}%).")
    L.append(f"- **Слабее всего:** {AXIS_RU[strengths[-1]]} ({rate(m, best_cfg, strengths[-1]):.0f}%).")
    L.append("")

# --- кто выигрывает на каждой оси ---
L.append("## Кто лучший на каждой оси (best config каждой модели)\n")
L.append("| Ось | Победитель | Значение |")
L.append("|---|---|---|")
for ax in SCORED:
    best = max(MODELS, key=lambda m: max(rate(m, c, ax) for c in CONFIGS))
    val = max(rate(best, c, ax) for c in CONFIGS)
    L.append(f"| {AXIS_RU[ax]} | **{best}** | {val:.0f}% |")
L.append("")

report = "\n".join(L)
open(os.path.join(HERE, "REPORT_FULL.md"), "w").write(report)
print(report)
print(f"\nwrote REPORT_FULL.md ({len(raw)} records, {errors} errors)")
