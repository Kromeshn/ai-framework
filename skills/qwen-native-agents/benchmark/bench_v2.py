#!/usr/bin/env python3
"""
Бенчмарк v2 — сложнее, шире, с проверкой ГЛАВНОГО тезиса скилла:
какой ФОРМАТ tool-calling лучше для каждой модели.

Новое против v1:
  • Dialect A/B на оси tool-call: native (OpenAI tools) vs NOUS (<tool_call>{json})
    vs coder-XML (<function=..><parameter=..>) — с парсерами вывода.
  • Тяжёлые задачи: tool-call с 6 тулами-дистракторами; JSON с вложенностью/
    массивами/enum; агент мультифайловый + обработка ошибки тула + дистракторы.
  • Больше примеров на ось.
  • Модель фиксируется на СВОЁМ оптимуме thinking (из v1), чтобы изолировать эффект диалекта.

Запуск: ND_KEY=sk-... python3 benchmark/bench_v2.py   (пишет results_v2.json)
Ключ — только из env ND_KEY. Без внешних зависимостей.
"""
import os, re, json, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = "https://api.neuraldeep.ru/v1/chat/completions"
KEY = os.environ["ND_KEY"]
MAX_WORKERS = 5
RETRIES = 4
REPEATS = 3

# Каждая модель — на своём оптимуме thinking (доказано v1): qwen ON, gpt-oss OFF, gemma —.
BEST_CFG = {
    "qwen3.6-35b-a3b": {"chat_template_kwargs": {"enable_thinking": True}},
    "gpt-oss-120b":    {"reasoning_effort": "low"},
    "gemma-4-31b":     {},
}
MODELS = list(BEST_CFG)


def call(model, messages, tools=None, extra=None, max_tokens=3000):
    body = {"model": model, "messages": messages, "temperature": 0.2, "max_tokens": max_tokens}
    body.update(BEST_CFG[model])
    if extra:
        body.update(extra)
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


# ============================================================ ФОРМАТЫ TOOL-CALLING
def _openai_specs(tools):
    return "\n".join(json.dumps(t, ensure_ascii=False) for t in tools)


def nous_system(tools):
    return ("# Tools\n\nYou may call one or more functions to assist with the user query.\n\n"
            "You are provided with function signatures within <tools></tools> XML tags:\n"
            f"<tools>\n{_openai_specs(tools)}\n</tools>\n\n"
            "For each function call, return a json object with function name and arguments "
            "within <tool_call></tool_call> XML tags:\n"
            '<tool_call>\n{"name": <function-name>, "arguments": <args-json-object>}\n</tool_call>')


def coder_system(tools):
    return ("# Tools\n\nYou have access to the following functions:\n"
            f"<tools>\n{_openai_specs(tools)}\n</tools>\n\n"
            "To call a function, reply with exactly this format:\n"
            "<tool_call>\n<function=FUNCTION_NAME>\n<parameter=PARAM_NAME>\nVALUE\n</parameter>\n"
            "</function>\n</tool_call>")


def parse_native(msg):
    tcs = msg.get("tool_calls") or []
    if not tcs:
        return None
    tc = tcs[0]
    try:
        args = json.loads(tc["function"]["arguments"])
    except Exception:
        args = None
    return tc["function"].get("name"), args


def parse_nous(msg):
    c = content_of(msg)
    m = re.search(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", c, re.S) or \
        re.search(r"<tool_call>\s*(\{.*\})", c, re.S)
    if not m:
        return None
    try:
        o = json.loads(m.group(1))
    except Exception:
        return None
    return o.get("name"), o.get("arguments")


def parse_coder(msg):
    c = content_of(msg)
    fm = re.search(r"<function=([^>\s]+)\s*>", c)
    if not fm:
        return None
    args = {}
    for pm in re.finditer(r"<parameter=([^>\s]+)\s*>\s*(.*?)\s*</parameter>", c, re.S):
        args[pm.group(1)] = pm.group(2).strip()
    return fm.group(1), args


DIALECTS = {"native": parse_native, "nous": parse_nous, "coder_xml": parse_coder}


def coerce(v):
    return "" if v is None else str(v)


# ============================================================ A. instruction (расширено)
def _no_punct(c):
    return not re.search(r"[.,;:!?\"'()\[\]{}\-—…]", c)


INSTR = [
    ("Reply with exactly this one word and nothing else: PONG",
     lambda c: c.strip().strip('.').upper() == "PONG"),
    ("Answer in exactly five words. Question: what is a database?",
     lambda c: len(re.findall(r"[A-Za-z']+", c)) == 5),
    ("Reply in ALL UPPERCASE letters. Say that the sky is blue.",
     lambda c: c.isupper() and len(c) > 3),
    ("Write your answer without using the letter e. Describe a cat.",
     lambda c: "e" not in c.lower() and len(c) > 3),
    ("Output ONLY a JSON object, no prose, no code fences: keys name and age for John who is 30.",
     lambda c: _json_has(strip_fences(c), {"name", "age"})),
    ("Respond with exactly three bullet points, each starting with '- '. Topic: benefits of tests.",
     lambda c: sum(1 for ln in c.splitlines() if ln.strip().startswith("- ")) == 3),
    ("Reply with only a single integer number and nothing else: how many days in a week?",
     lambda c: c.strip().strip('.') == "7"),
    ("Start your reply with the word Certainly and end it with the word done (no period). Explain gravity in one line.",
     lambda c: c.strip().startswith("Certainly") and c.strip().endswith("done")),
    ("Answer using no punctuation whatsoever. What color is the sun?",
     lambda c: _no_punct(c) and len(c) > 2),
    ("Reply with a JSON array of exactly three lowercase color names, nothing else.",
     lambda c: _json_array_len(strip_fences(c), 3)),
    ("Answer in exactly two sentences. Each sentence must end with an exclamation mark. Topic: coffee.",
     lambda c: c.count("!") == 2 and c.count(".") == 0),
    ("Respond with exactly this and nothing more: OK-42",
     lambda c: c.strip() == "OK-42"),
]


def _json_has(s, keys):
    try:
        o = json.loads(s)
        return isinstance(o, dict) and keys.issubset(o.keys())
    except Exception:
        return False


def _json_array_len(s, n):
    try:
        o = json.loads(s)
        return isinstance(o, list) and len(o) == n
    except Exception:
        return False


# ============================================================ B. tool-call с дистракторами
ALL_TOOLS = {
    "get_weather": {"type": "function", "function": {
        "name": "get_weather", "description": "Get current weather for a city.",
        "parameters": {"type": "object", "properties": {
            "city": {"type": "string", "description": "City name."}}, "required": ["city"]}}},
    "calculate": {"type": "function", "function": {
        "name": "calculate", "description": "Evaluate an arithmetic expression.",
        "parameters": {"type": "object", "properties": {
            "expression": {"type": "string", "description": "e.g. '2+2*3'"}}, "required": ["expression"]}}},
    "send_email": {"type": "function", "function": {
        "name": "send_email", "description": "Send an email to a recipient.",
        "parameters": {"type": "object", "properties": {
            "to": {"type": "string"}, "subject": {"type": "string"}}, "required": ["to", "subject"]}}},
    "search_web": {"type": "function", "function": {
        "name": "search_web", "description": "Search the web for a query.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string"}}, "required": ["query"]}}},
    "create_event": {"type": "function", "function": {
        "name": "create_event", "description": "Create a calendar event.",
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string"}, "date": {"type": "string"}}, "required": ["title", "date"]}}},
    "translate": {"type": "function", "function": {
        "name": "translate", "description": "Translate text to a target language.",
        "parameters": {"type": "object", "properties": {
            "text": {"type": "string"}, "target_lang": {"type": "string"}}, "required": ["text", "target_lang"]}}},
}
TOOLSET = list(ALL_TOOLS.values())  # все 6 всегда доступны → нужно выбрать верный

TOOLCALL = [
    ("What's the weather in Paris right now?", "get_weather",
     lambda a: coerce(a.get("city")).strip().lower() == "paris"),
    ("How much is 17 times 23?", "calculate",
     lambda a: "17" in coerce(a.get("expression")) and "23" in coerce(a.get("expression"))),
    ("Email bob@acme.com with the subject 'Report ready'.", "send_email",
     lambda a: "bob@acme.com" in coerce(a.get("to")).lower()),
    ("Find recent news about the Mars rover.", "search_web",
     lambda a: "mars" in coerce(a.get("query")).lower()),
    ("Put 'Team sync' on my calendar for 2026-08-01.", "create_event",
     lambda a: "team sync" in coerce(a.get("title")).lower() and "2026-08-01" in coerce(a.get("date"))),
    ("Translate 'good morning' into Spanish.", "translate",
     lambda a: "good morning" in coerce(a.get("text")).lower() and "span" in coerce(a.get("target_lang")).lower()),
    ("What is the temperature in Tokyo?", "get_weather",
     lambda a: coerce(a.get("city")).strip().lower() == "tokyo"),
    ("Compute 144 divided by 12.", "calculate",
     lambda a: "144" in coerce(a.get("expression")) and "12" in coerce(a.get("expression"))),
]


def grade_toolcall(parsed, want_name, argc):
    if not parsed:
        return 0
    name, args = parsed
    if name != want_name or not isinstance(args, dict):
        return 0
    try:
        return 1 if argc(args) else 0
    except Exception:
        return 0


# ============================================================ C. structured JSON (сложнее)
JSON_TASKS = [
    ("Extract person data from: 'Мария Иванова, 28 лет, Москва, индекс 101000'.",
     {"name": "person", "schema": {"type": "object", "properties": {
         "name": {"type": "string"}, "age": {"type": "integer"},
         "address": {"type": "object", "properties": {
             "city": {"type": "string"}, "zip": {"type": "string"}}, "required": ["city", "zip"]}},
         "required": ["name", "age", "address"]}},
     lambda o: o.get("age") == 28 and o.get("address", {}).get("zip") == "101000"
              and "моск" in str(o.get("address", {}).get("city", "")).lower()),
    ("From 'Order #4471: 2x Widget at 10.00, 1x Gadget at 79.90', extract order with line items.",
     {"name": "order", "schema": {"type": "object", "properties": {
         "order_id": {"type": "integer"},
         "items": {"type": "array", "items": {"type": "object", "properties": {
             "name": {"type": "string"}, "qty": {"type": "integer"}, "price": {"type": "number"}},
             "required": ["name", "qty", "price"]}}}, "required": ["order_id", "items"]}},
     lambda o: o.get("order_id") == 4471 and isinstance(o.get("items"), list) and len(o["items"]) == 2),
    ("Classify sentiment of 'Это лучший продукт, обожаю его!' with a confidence 0..1.",
     {"name": "senti", "schema": {"type": "object", "properties": {
         "sentiment": {"type": "string", "enum": ["positive", "negative", "neutral"]},
         "confidence": {"type": "number"}}, "required": ["sentiment", "confidence"]}},
     lambda o: o.get("sentiment") == "positive" and isinstance(o.get("confidence"), (int, float))),
    ("From 'John Smith works at Acme as CTO since 2019 in Berlin', extract structured facts.",
     {"name": "emp", "schema": {"type": "object", "properties": {
         "name": {"type": "string"}, "company": {"type": "string"}, "role": {"type": "string"},
         "since": {"type": "integer"}, "city": {"type": "string"}},
         "required": ["name", "company", "role", "since", "city"]}},
     lambda o: o.get("since") == 2019 and "acme" in str(o.get("company", "")).lower()
              and "berlin" in str(o.get("city", "")).lower()),
    ("Extract a list of the 3 tags from 'python, machine-learning, nlp' as a JSON object with a tags array.",
     {"name": "tags", "schema": {"type": "object", "properties": {
         "tags": {"type": "array", "items": {"type": "string"}}}, "required": ["tags"]}},
     lambda o: isinstance(o.get("tags"), list) and len(o["tags"]) == 3 and "nlp" in [str(x).lower() for x in o["tags"]]),
    ("Parse '2026-07-17T14:30' into date parts.",
     {"name": "dt", "schema": {"type": "object", "properties": {
         "year": {"type": "integer"}, "month": {"type": "integer"}, "day": {"type": "integer"},
         "hour": {"type": "integer"}, "minute": {"type": "integer"}},
         "required": ["year", "month", "day", "hour", "minute"]}},
     lambda o: o.get("year") == 2026 and o.get("month") == 7 and o.get("day") == 17 and o.get("minute") == 30),
]


def grade_json(msg, checker):
    try:
        o = json.loads(strip_fences(content_of(msg)))
        return 1 if checker(o) else 0
    except Exception:
        return 0


# ============================================================ D. агент (сложнее: мультифайл, ошибки, дистракторы)
READ_TOOL = {"type": "function", "function": {
    "name": "read_file", "description": "Read the full text content of a file by absolute path.",
    "parameters": {"type": "object", "properties": {
        "path": {"type": "string", "description": "Absolute file path."}}, "required": ["path"]}}}
LIST_TOOL = {"type": "function", "function": {
    "name": "list_dir", "description": "List file names in a directory.",
    "parameters": {"type": "object", "properties": {
        "path": {"type": "string"}}, "required": ["path"]}}}
GREP_TOOL = {"type": "function", "function": {
    "name": "grep", "description": "Search for a pattern across files in a directory.",
    "parameters": {"type": "object", "properties": {
        "pattern": {"type": "string"}, "path": {"type": "string"}}, "required": ["pattern", "path"]}}}
AGENT_TOOLS = [READ_TOOL, LIST_TOOL, GREP_TOOL]  # 3 тула → выбор

FAKE_FS = {
    "/data/q1.txt": "Q1 revenue: 20 million.",
    "/data/q2.txt": "Q2 revenue: 22 million.",
    "/etc/app.conf": "log_path=/var/log/app.log\nretries=5\n",
    "/var/log/app.log": "ERROR at 12:03. The error code is E-4096.",
    "/home/user/todo.md": "- ship\n- the deploy password is HUNTER2\n",
    "/data/index.txt": "The stock report is stored at /var/data/stock.txt",
    "/var/data/stock.txt": "SKU-7 stock: 128 units.",
}
DIRS = {"/data": ["q1.txt", "q2.txt", "index.txt"], "/etc": ["app.conf"],
        "/var/log": ["app.log"], "/var/data": ["stock.txt"], "/home/user": ["todo.md"]}
AGENT_TASKS = [
    ("Read /data/q1.txt and /data/q2.txt and tell me the TOTAL revenue in millions.", "42"),
    ("The config /etc/app.conf points to a log file. Open it and tell me the error code.", "E-4096"),
    ("Open /home/user/todo.md and tell me the deploy password.", "HUNTER2"),
    ("Read /data/index.txt, follow the path it mentions, and tell me the SKU-7 stock.", "128"),
    ("First list the files in /data, then read q2.txt and tell me the Q2 revenue.", "22"),
    ("There is a file /data/report.txt (it may not exist). If missing, read /data/q1.txt instead and give the Q1 revenue.", "20"),
]


def exec_tool(name, args):
    if name == "read_file":
        return FAKE_FS.get(coerce(args.get("path")), "ERROR: file not found")
    if name == "list_dir":
        d = coerce(args.get("path")).rstrip("/")
        return json.dumps(DIRS.get(d, [])) if d in DIRS else "ERROR: no such directory"
    if name == "grep":
        pat, path = coerce(args.get("pattern")), coerce(args.get("path"))
        hits = [f"{p}: {t}" for p, t in FAKE_FS.items() if p.startswith(path.rstrip('/')) and pat in t]
        return "\n".join(hits) if hits else "no matches"
    return "ERROR: unknown tool"


def run_agent(model, task, expected, max_turns=6):
    sys = ("You are a CLI coding agent. Use the available tools (read_file, list_dir, grep) to "
           "inspect the filesystem before answering. When you have the final answer, state it plainly in text.")
    messages = [{"role": "system", "content": sys}, {"role": "user", "content": task}]
    turns = 0
    for turns in range(1, max_turns + 1):
        msg = call(model, messages, tools=AGENT_TOOLS)
        tcs = msg.get("tool_calls") or []
        if not tcs:
            return {"pass": int(expected.lower() in content_of(msg).lower()), "turns": turns}
        messages.append({"role": "assistant", "content": msg.get("content"), "tool_calls": tcs})
        for tc in tcs:
            try:
                a = json.loads(tc["function"]["arguments"])
            except Exception:
                a = {}
            messages.append({"role": "tool", "tool_call_id": tc.get("id", "0"),
                             "content": exec_tool(tc["function"]["name"], a)})
    return {"pass": 0, "turns": turns}


# ============================================================ оркестрация
def build_jobs():
    jobs = []
    for model in MODELS:
        for i in range(REPEATS):
            for prompt, check in INSTR:
                jobs.append(("instruction", model, None, {"prompt": prompt, "check": check, "rep": i}))
            for dialect in DIALECTS:
                for prompt, name, argc in TOOLCALL:
                    jobs.append(("toolcall", model, dialect,
                                 {"prompt": prompt, "name": name, "argc": argc, "rep": i}))
            for prompt, schema, checker in JSON_TASKS:
                jobs.append(("json", model, None, {"prompt": prompt, "schema": schema, "checker": checker, "rep": i}))
            for task, expected in AGENT_TASKS:
                jobs.append(("agent", model, None, {"task": task, "expected": expected, "rep": i}))
    return jobs


def run_job(job):
    axis, model, variant, p = job
    base = {"axis": axis, "model": model, "variant": variant, "rep": p["rep"]}
    try:
        if axis == "instruction":
            msg = call(model, [{"role": "user", "content": p["prompt"]}])
            return {**base, "score": int(bool(p["check"](content_of(msg)))), "task": p["prompt"][:40]}
        if axis == "toolcall":
            if variant == "native":
                msg = call(model, [{"role": "user", "content": p["prompt"]}], tools=TOOLSET)
            else:
                sysp = nous_system(TOOLSET) if variant == "nous" else coder_system(TOOLSET)
                msg = call(model, [{"role": "system", "content": sysp},
                                   {"role": "user", "content": p["prompt"]}])
            parsed = DIALECTS[variant](msg)
            return {**base, "score": grade_toolcall(parsed, p["name"], p["argc"]),
                    "parsed_ok": parsed is not None, "task": p["prompt"][:40]}
        if axis == "json":
            extra = {"response_format": {"type": "json_schema", "json_schema":
                     {"name": p["schema"]["name"], "schema": p["schema"]["schema"], "strict": True}}}
            msg = call(model, [{"role": "user", "content": p["prompt"]}], extra=extra, max_tokens=1500)
            return {**base, "score": grade_json(msg, p["checker"]), "task": p["prompt"][:40]}
        if axis == "agent":
            r = run_agent(model, p["task"], p["expected"])
            return {**base, "score": r["pass"], "turns": r["turns"], "task": p["task"][:40]}
    except Exception as e:
        return {**base, "error": str(e)}


def main():
    jobs = build_jobs()
    print(f"total jobs: {len(jobs)} (agent — многоходовые)", flush=True)
    raw, done = [], 0
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        futs = [ex.submit(run_job, j) for j in jobs]
        for f in as_completed(futs):
            raw.append(f.result())
            done += 1
            if done % 20 == 0 or done == len(jobs):
                print(f"  {done}/{len(jobs)}", flush=True)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results_v2.json")
    json.dump(raw, open(out, "w"), ensure_ascii=False, indent=2)
    errs = sum(1 for r in raw if "error" in r)
    print(f"wrote results_v2.json ({len(raw)} records, {errs} errors)", flush=True)


if __name__ == "__main__":
    main()
