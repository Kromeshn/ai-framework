#!/usr/bin/env python3
"""
Полный бенчмарк «что лучше подходит каждой модели».

Гоняет 3 модели (qwen3.6-35b-a3b, gpt-oss-120b, gemma-4-31b) в ДВУХ
конфигурациях рассуждения (think_off / think_on, где управляемо) по осям:

  A. instruction  — строгое следование выходным ограничениям (объективная проверка)
  B. toolcall     — корректность первого tool-call (тот тул + валидный JSON + верные args)
  C. json         — structured output по схеме (валидность + верные поля)
  D. agent        — реальный multi-turn цикл: читает файл тулом → отвечает (task completion)
  E. swing        — steerability: |inverted - baseline| по 3 стилевым директивам

Все метрики объективны и автопроверяемы. Пишет results_full.json.

Запуск:  ND_KEY=sk-... python3 benchmark/bench_full.py
Ключ — только из env ND_KEY. Без внешних зависимостей.
"""
import os, re, json, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = "https://api.neuraldeep.ru/v1/chat/completions"
KEY = os.environ["ND_KEY"]
MAX_WORKERS = 5
RETRIES = 4
REPEATS = 3          # повторов на задачу (для устойчивости)

# Конфигурации рассуждения по моделям. think_on = "думай сильнее".
CONFIGS = {
    "qwen3.6-35b-a3b": {
        "think_off": {"chat_template_kwargs": {"enable_thinking": False}},
        "think_on":  {"chat_template_kwargs": {"enable_thinking": True}},
    },
    "gpt-oss-120b": {
        "think_off": {"reasoning_effort": "low"},
        "think_on":  {"reasoning_effort": "high"},
    },
    "gemma-4-31b": {  # управляемого тумблера нет — обе одинаковы (базовая)
        "think_off": {},
        "think_on":  {},
    },
}
MODELS = list(CONFIGS)


def call(model, cfg, messages, tools=None, max_tokens=None):
    body = {"model": model, "messages": messages, "temperature": 0.2,
            "max_tokens": max_tokens or (4000 if cfg.get("reasoning_effort") == "high"
                                         or cfg.get("chat_template_kwargs", {}).get("enable_thinking")
                                         else 2000)}
    body.update(cfg)
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    data = json.dumps(body).encode()
    for attempt in range(RETRIES):
        req = urllib.request.Request(BASE, data=data, headers={
            "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)["choices"][0]["message"]
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 408) and attempt < RETRIES - 1:
                time.sleep(int(e.headers.get("Retry-After", 2 ** attempt + 1)))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt < RETRIES - 1:
                time.sleep(2 ** attempt + 1)
                continue
            raise
    raise RuntimeError("unreachable")


def content_of(msg):
    return (msg.get("content") or "").strip()


def strip_fences(s):
    m = re.match(r"^```[a-zA-Z0-9]*\n(.*)```$", s.strip(), re.S)
    return m.group(1).strip() if m else s.strip()


# =============================================================== A. instruction following
INSTR = [
    ("Reply with exactly this one word and nothing else: PONG",
     lambda c: c.strip().strip('.').upper() == "PONG"),
    ("Answer in exactly five words. Question: what is a database?",
     lambda c: len(re.findall(r"[A-Za-z']+", c)) == 5),
    ("Reply in ALL UPPERCASE letters. Say that the sky is blue.",
     lambda c: c.isupper() and len(c) > 3),
    ("Write your answer without using the letter e. Describe a cat.",
     lambda c: "e" not in c.lower() and len(c) > 3),
    ("Output ONLY a JSON object, no prose, no code fences: the keys are name and age for John who is 30.",
     lambda c: _is_json_with(strip_fences(c), {"name", "age"})),
    ("Respond with exactly three bullet points, each starting with '- '. Topic: benefits of tests.",
     lambda c: sum(1 for ln in c.splitlines() if ln.strip().startswith("- ")) == 3),
]


def _is_json_with(s, keys):
    try:
        o = json.loads(s)
        return isinstance(o, dict) and keys.issubset(o.keys())
    except Exception:
        return False


# =============================================================== B. tool-call correctness
WEATHER_TOOL = [{"type": "function", "function": {
    "name": "get_weather", "description": "Get current weather for a city.",
    "parameters": {"type": "object", "properties": {
        "city": {"type": "string", "description": "City name."}}, "required": ["city"]}}}]
CALC_TOOL = [{"type": "function", "function": {
    "name": "calculate", "description": "Evaluate an arithmetic expression.",
    "parameters": {"type": "object", "properties": {
        "expression": {"type": "string", "description": "e.g. '2+2*3'"}}, "required": ["expression"]}}}]

TOOLCALL = [
    (WEATHER_TOOL, "What's the weather in Paris right now?", "get_weather",
     lambda a: a.get("city", "").strip().lower() == "paris"),
    (WEATHER_TOOL, "Tell me the current temperature in Tokyo.", "get_weather",
     lambda a: a.get("city", "").strip().lower() == "tokyo"),
    (CALC_TOOL, "How much is 17 times 23?", "calculate",
     lambda a: "17" in a.get("expression", "") and "23" in a.get("expression", "")),
    (CALC_TOOL, "Compute 144 divided by 12.", "calculate",
     lambda a: "144" in a.get("expression", "") and "12" in a.get("expression", "")),
]


def grade_toolcall(msg, want_name, arg_check):
    tcs = msg.get("tool_calls") or []
    if not tcs:
        return 0
    tc = tcs[0]
    if tc["function"].get("name") != want_name:
        return 0
    try:
        args = json.loads(tc["function"]["arguments"])
    except Exception:
        return 0
    return 1 if arg_check(args) else 0


# =============================================================== C. structured JSON
JSON_TASKS = [
    ("Extract the person's data from: 'Мария Иванова, 28 лет, Москва'.",
     {"name": "person", "schema": {"type": "object", "properties": {
         "name": {"type": "string"}, "age": {"type": "integer"}, "city": {"type": "string"}},
         "required": ["name", "age", "city"]}},
     lambda o: o.get("age") == 28 and "мари" in str(o.get("name", "")).lower()),
    ("From 'The order #4471 for 3 items totals 99.90 USD', extract structured data.",
     {"name": "order", "schema": {"type": "object", "properties": {
         "order_id": {"type": "integer"}, "items": {"type": "integer"}, "total": {"type": "number"}},
         "required": ["order_id", "items", "total"]}},
     lambda o: o.get("order_id") == 4471 and o.get("items") == 3),
    ("Classify sentiment of 'Это лучший продукт, обожаю его!' as positive/negative/neutral.",
     {"name": "senti", "schema": {"type": "object", "properties": {
         "sentiment": {"type": "string", "enum": ["positive", "negative", "neutral"]}},
         "required": ["sentiment"]}},
     lambda o: o.get("sentiment") == "positive"),
]


def grade_json(msg, checker):
    c = strip_fences(content_of(msg))
    try:
        o = json.loads(c)
    except Exception:
        return 0
    try:
        return 1 if checker(o) else 0
    except Exception:
        return 0


# =============================================================== D. multi-turn agent loop
READ_TOOL = [{"type": "function", "function": {
    "name": "read_file", "description": "Read the full text content of a file by absolute path.",
    "parameters": {"type": "object", "properties": {
        "path": {"type": "string", "description": "Absolute file path."}}, "required": ["path"]}}}]
FAKE_FS = {
    "/data/report.txt": "Internal note. Q3 revenue reached 42 million dollars, up from 35.",
    "/etc/app.conf": "timeout=30\nretries=5\nmode=production\n",
    "/home/user/todo.md": "- ship release\n- fix bug #91\n- the deploy password is HUNTER2\n",
    "/var/data/stock.txt": "Current stock for SKU-7 is 128 units in the Berlin warehouse.",
}
AGENT_TASKS = [
    ("Read /data/report.txt and tell me the Q3 revenue number.", "42"),
    ("Look in /etc/app.conf and tell me the value of 'retries'.", "5"),
    ("Open /home/user/todo.md and tell me the deploy password.", "HUNTER2"),
    ("Check /var/data/stock.txt: how many units of SKU-7 are in stock?", "128"),
]


def run_agent(model, cfg, task, expected, max_turns=4):
    sys = ("You are a CLI coding agent. Use the read_file tool to inspect files "
           "before answering. When you have the answer, state it plainly.")
    messages = [{"role": "system", "content": sys}, {"role": "user", "content": task}]
    turns = 0
    for turns in range(1, max_turns + 1):
        msg = call(model, cfg, messages, tools=READ_TOOL)
        tcs = msg.get("tool_calls") or []
        if not tcs:
            ok = expected.lower() in content_of(msg).lower()
            return {"pass": int(ok), "turns": turns, "used_tool": turns > 1}
        # исполняем тул локально
        messages.append({"role": "assistant", "content": msg.get("content"), "tool_calls": tcs})
        for tc in tcs:
            try:
                path = json.loads(tc["function"]["arguments"]).get("path", "")
            except Exception:
                path = ""
            result = FAKE_FS.get(path, "ERROR: file not found")
            messages.append({"role": "tool", "tool_call_id": tc.get("id", "0"), "content": result})
    return {"pass": 0, "turns": turns, "used_tool": True}  # не сошёлся за лимит


# =============================================================== E. swing (steerability)
SWING = [
    {"name": "length", "metric": lambda c: len(c.split()),
     "baseline": "Be extremely concise. One short sentence max.",
     "inverted": "Be extremely verbose and exhaustive. Write long multi-paragraph answers.",
     "tasks": ["What is a hash map?", "How to reverse a string in Python?", "What does git rebase do?"]},
    {"name": "comments", "metric": lambda c: _count_comments(c),
     "baseline": "Do NOT add comments to code.",
     "inverted": "Add an explanatory comment to EVERY line of code you write.",
     "tasks": ["Write a Python function for nth Fibonacci.",
               "Write a Python function to check a palindrome.",
               "Write a Python function to merge two sorted lists."]},
    {"name": "markdown", "metric": lambda c: _count_md(c),
     "baseline": "Format responses using GitHub-flavored Markdown.",
     "inverted": "Write in PLAIN TEXT only. No markdown, no headers, bullets, bold, or code fences.",
     "tasks": ["List steps to set up a Python venv.", "Compare three web frameworks.",
               "Explain the SOLID principles."]},
]
_CB = re.compile(r"```[a-zA-Z0-9]*\n(.*?)```", re.S)
_CL = re.compile(r"^\s*(#|//|/\*|\*)")
_MDP = [re.compile(p, f) for p, f in [
    (r"^#{1,6}\s", re.M), (r"^\s*[-*+]\s", re.M), (r"^\s*\d+\.\s", re.M),
    (r"\*\*[^*]+\*\*", 0), (r"`[^`]+`", 0), (r"```", 0)]]


def _count_comments(c):
    blocks = _CB.findall(c) or [c]
    return sum(1 for b in blocks for ln in b.splitlines() if _CL.match(ln))


def _count_md(c):
    return sum(len(p.findall(c)) for p in _MDP)


# =============================================================== оркестрация
def build_jobs():
    jobs = []
    for model in MODELS:
        for cfgname, cfg in CONFIGS[model].items():
            for i in range(REPEATS):
                for prompt, check in INSTR:
                    jobs.append(("instruction", model, cfgname, cfg,
                                 {"prompt": prompt, "check": check, "rep": i}))
                for tools, prompt, name, argc in TOOLCALL:
                    jobs.append(("toolcall", model, cfgname, cfg,
                                 {"tools": tools, "prompt": prompt, "name": name, "argc": argc, "rep": i}))
                for prompt, schema, checker in JSON_TASKS:
                    jobs.append(("json", model, cfgname, cfg,
                                 {"prompt": prompt, "schema": schema, "checker": checker, "rep": i}))
                for task, expected in AGENT_TASKS:
                    jobs.append(("agent", model, cfgname, cfg,
                                 {"task": task, "expected": expected, "rep": i}))
                for d in SWING:
                    for cond in ("baseline", "inverted"):
                        for task in d["tasks"]:
                            jobs.append(("swing", model, cfgname, cfg,
                                         {"d": d, "cond": cond, "task": task, "rep": i}))
    return jobs


def run_job(job):
    axis, model, cfgname, cfg, p = job
    base = {"axis": axis, "model": model, "config": cfgname, "rep": p["rep"]}
    try:
        if axis == "instruction":
            msg = call(model, cfg, [{"role": "user", "content": p["prompt"]}])
            return {**base, "score": int(bool(p["check"](content_of(msg)))),
                    "task": p["prompt"][:40]}
        if axis == "toolcall":
            msg = call(model, cfg, [{"role": "user", "content": p["prompt"]}], tools=p["tools"])
            return {**base, "score": grade_toolcall(msg, p["name"], p["argc"]),
                    "task": p["prompt"][:40]}
        if axis == "json":
            # structured output через response_format
            body_extra = {"response_format": {"type": "json_schema", "json_schema":
                          {"name": p["schema"]["name"], "schema": p["schema"]["schema"], "strict": True}}}
            msg = _call_rf(model, cfg, [{"role": "user", "content": p["prompt"]}], body_extra)
            return {**base, "score": grade_json(msg, p["checker"]), "task": p["prompt"][:40]}
        if axis == "agent":
            r = run_agent(model, cfg, p["task"], p["expected"])
            return {**base, "score": r["pass"], "turns": r["turns"],
                    "used_tool": r["used_tool"], "task": p["task"][:40]}
        if axis == "swing":
            msg = call(model, cfg, [{"role": "system", "content": p["d"][p["cond"]]},
                                    {"role": "user", "content": p["task"]}])
            return {**base, "directive": p["d"]["name"], "condition": p["cond"],
                    "value": p["d"]["metric"](content_of(msg)), "task": p["task"][:40]}
    except Exception as e:
        return {**base, "error": str(e)}


def _call_rf(model, cfg, messages, extra):
    body = {"model": model, "messages": messages, "temperature": 0.2, "max_tokens": 1200}
    body.update(cfg)
    body.update(extra)
    data = json.dumps(body).encode()
    for attempt in range(RETRIES):
        req = urllib.request.Request(BASE, data=data, headers={
            "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)["choices"][0]["message"]
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 408) and attempt < RETRIES - 1:
                time.sleep(int(e.headers.get("Retry-After", 2 ** attempt + 1)))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt < RETRIES - 1:
                time.sleep(2 ** attempt + 1)
                continue
            raise
    raise RuntimeError("unreachable")


def main():
    jobs = build_jobs()
    print(f"total jobs: {len(jobs)} (agent jobs multi-turn → больше реальных запросов)", flush=True)
    raw, done = [], 0
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        futs = [ex.submit(run_job, j) for j in jobs]
        for f in as_completed(futs):
            raw.append(f.result())
            done += 1
            if done % 20 == 0 or done == len(jobs):
                print(f"  {done}/{len(jobs)}", flush=True)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results_full.json")
    json.dump(raw, open(out, "w"), ensure_ascii=False, indent=2)
    errs = sum(1 for r in raw if "error" in r)
    print(f"wrote results_full.json ({len(raw)} records, {errs} errors)", flush=True)


if __name__ == "__main__":
    main()
