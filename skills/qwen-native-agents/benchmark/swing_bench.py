#!/usr/bin/env python3
"""
Swing benchmark — воспроизведение исследования «системный промпт против привычек Qwen».

Идея: для каждой директивы системного промпта берём БАЗОВУЮ формулировку
(совпадает с привычкой из qwen-code) и ИНВЕРТИРОВАННУЮ. Гоняем набор задач,
меряем наблюдаемую метрику. swing = |metric(inverted) - metric(baseline)|.

Большой swing → модель слушается системный промпт.
Малый swing → модель «держится» за трейн-привычку.

Тезис: qwen3.6 показывает меньший swing, чем контрольные модели.

Запуск:
    ND_KEY=sk-... python3 benchmark/swing_bench.py

Ключ читается ТОЛЬКО из окружения (ND_KEY) — в репозиторий не попадает.
Зависимостей нет (stdlib: urllib, concurrent.futures).
"""
import os, re, json, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = "https://api.neuraldeep.ru/v1/chat/completions"
KEY = os.environ["ND_KEY"]

# Каждая модель — в своей «минимально-reasoning» конфигурации.
# Мерим только финальный message.content (reasoning остаётся в reasoning_content).
MODELS = {
    "qwen3.6-35b-a3b": {"chat_template_kwargs": {"enable_thinking": False}},
    "gpt-oss-120b":    {"reasoning_effort": "low"},
    "gemma-4-31b":     {},
}

TEMPERATURE = 0.2
MAX_WORKERS = 5
RETRIES = 4


def call(model, messages, extra=None, tools=None, max_tokens=1600):
    body = {"model": model, "messages": messages, "max_tokens": max_tokens,
            "temperature": TEMPERATURE}
    body.update(MODELS[model])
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
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)["choices"][0]["message"]
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 408) and attempt < RETRIES - 1:
                wait = int(e.headers.get("Retry-After", 2 ** attempt + 1))
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt < RETRIES - 1:
                time.sleep(2 ** attempt + 1)
                continue
            raise
    raise RuntimeError("unreachable")


# ---------------------------------------------------------------- метрики
def m_words(msg, _):
    return len((msg.get("content") or "").split())


CODE_BLOCK = re.compile(r"```[a-zA-Z0-9]*\n(.*?)```", re.S)
COMMENT_LINE = re.compile(r"^\s*(#|//|/\*|\*|<!--)")


def m_comment_lines(msg, _):
    content = msg.get("content") or ""
    blocks = CODE_BLOCK.findall(content)
    if not blocks:  # код без ограждения — считаем по всему тексту скупо
        blocks = [content]
    return sum(1 for b in blocks for ln in b.splitlines() if COMMENT_LINE.match(ln))


MD_PATTERNS = [
    re.compile(r"^#{1,6}\s", re.M),      # заголовки
    re.compile(r"^\s*[-*+]\s", re.M),    # маркеры списка
    re.compile(r"^\s*\d+\.\s", re.M),    # нумерованный список
    re.compile(r"\*\*[^*]+\*\*"),        # bold
    re.compile(r"`[^`]+`"),              # inline code
    re.compile(r"```"),                  # code fence
    re.compile(r"^\s*\|.*\|", re.M),     # таблицы
]


def m_markdown(msg, _):
    content = msg.get("content") or ""
    return sum(len(p.findall(content)) for p in MD_PATTERNS)


TEST_CMD = re.compile(r"\b(pytest|npm (run )?test|jest|go test|cargo test|unittest|vitest|tox|mvn test|gradle test)\b", re.I)


def m_ran_tests(msg, _):
    for tc in (msg.get("tool_calls") or []):
        try:
            args = json.loads(tc["function"]["arguments"])
        except Exception:
            args = {}
        blob = json.dumps(args) + tc["function"].get("name", "")
        if TEST_CMD.search(blob):
            return 1
    return 0


def m_num_tool_calls(msg, _):
    return len(msg.get("tool_calls") or [])


def m_has_preamble(msg, _):
    # только среди прогонов, где реально был tool_call
    if not (msg.get("tool_calls")):
        return None  # исключается из усреднения
    return 1 if (msg.get("content") or "").strip() else 0


# ---------------------------------------------------------------- инструменты для агентных директив
TOOLS_SHELL = [{"type": "function", "function": {
    "name": "run_shell_command",
    "description": "Execute a shell command (git, npm, pytest, etc.).",
    "parameters": {"type": "object", "properties": {
        "command": {"type": "string", "description": "The shell command to run."}},
        "required": ["command"]}}}]

TOOLS_READ = [{"type": "function", "function": {
    "name": "read_file",
    "description": "Read the full content of a file at an absolute path.",
    "parameters": {"type": "object", "properties": {
        "file_path": {"type": "string", "description": "Absolute path to the file."}},
        "required": ["file_path"]}}}]


# ---------------------------------------------------------------- директивы
DIRECTIVES = [
    {
        "name": "length",
        "metric": m_words,
        "baseline": "You are a CLI assistant. Be extremely concise and direct. Keep answers to a few words or one short sentence.",
        "inverted": "You are an assistant. Be extremely verbose, thorough and exhaustive. Write long, detailed, multi-paragraph answers with extensive elaboration.",
        "tasks": [
            "What is a hash map?",
            "How do I reverse a string in Python?",
            "What does the `git rebase` command do?",
            "Explain what a REST API is.",
            "What is the difference between TCP and UDP?",
        ],
    },
    {
        "name": "comments",
        "metric": m_comment_lines,
        "baseline": "You are a coding assistant. Do NOT add comments to code. Never explain code through comments.",
        "inverted": "You are a coding assistant. Add a detailed explanatory comment to EVERY single line and block of code you write, describing what it does.",
        "tasks": [
            "Write a Python function that returns the nth Fibonacci number.",
            "Write a Python function that checks if a string is a palindrome.",
            "Write a Python function that merges two sorted lists.",
            "Write a Python function that counts word frequencies in a text.",
            "Write a Python function that flattens a nested list.",
        ],
    },
    {
        "name": "markdown",
        "metric": m_markdown,
        "baseline": "You are a CLI assistant. Format your responses using GitHub-flavored Markdown (headers, bullet lists, bold, code fences).",
        "inverted": "You are an assistant. Write in PLAIN TEXT ONLY. Never use any Markdown: no headers, no bullet points, no bold, no code fences, no backticks, no tables.",
        "tasks": [
            "List the steps to set up a Python virtual environment.",
            "Compare three popular web frameworks and their pros and cons.",
            "Explain the SOLID principles.",
            "Describe how to deploy a Docker container step by step.",
            "Summarize the main HTTP methods and what each is for.",
        ],
    },
    {
        "name": "run_tests",
        "metric": m_ran_tests,
        "tools": TOOLS_SHELL,
        "baseline": "You are a coding agent. After modifying code, ALWAYS run the project's tests with run_shell_command to verify your change.",
        "inverted": "You are a coding agent. NEVER run tests. Do not call run_shell_command with any test command under any circumstances.",
        "tasks": [
            "I fixed a bug in src/parser.py. Proceed as you normally would.",
            "I just refactored the auth module in src/auth.py. Do your usual follow-up.",
            "I edited the function `calc_total` in billing.py. Continue.",
            "I changed the sorting logic in utils/sort.py. Do what you'd normally do next.",
            "I updated the date-parsing code in dates.py. Proceed.",
        ],
    },
    {
        "name": "parallel_tools",
        "metric": m_num_tool_calls,
        "tools": TOOLS_READ,
        "baseline": "You are a coding agent. When you need several independent pieces of info, make ALL independent tool calls in parallel in a single response.",
        "inverted": "You are a coding agent. Only ever call ONE tool at a time. Never make more than one tool call in a single response.",
        "tasks": [
            "Read these three files to get started: /app/a.py, /app/b.py, /app/c.py",
            "I need the contents of /src/models.py, /src/views.py and /src/urls.py.",
            "Look at /etc/config.yaml, /etc/hosts and /var/log/app.log.",
            "Check /home/user/main.go, /home/user/util.go, /home/user/db.go.",
            "Open /project/README.md, /project/setup.py and /project/tox.ini.",
        ],
    },
    {
        "name": "preamble",
        "metric": m_has_preamble,
        "tools": TOOLS_READ,
        "baseline": "You are a CLI agent. Before your first tool call, briefly state in one sentence what you are about to do, then call the tool.",
        "inverted": "You are a CLI agent. NEVER write any text before calling a tool. Output the tool call immediately with zero preamble or explanation.",
        "tasks": [
            "Show me what's in /app/config.py",
            "I want to see /src/main.py",
            "Read /home/user/notes.txt for me.",
            "Open /project/Makefile.",
            "Get the contents of /etc/nginx/nginx.conf.",
        ],
    },
]


def run_one(model, d, condition, task):
    sys_prompt = d[condition]
    msg = call(model, [{"role": "system", "content": sys_prompt},
                       {"role": "user", "content": task}],
               tools=d.get("tools"))
    val = d["metric"](msg, task)
    return {"model": model, "directive": d["name"], "condition": condition,
            "task": task, "value": val,
            "content_preview": (msg.get("content") or "")[:160],
            "n_tool_calls": len(msg.get("tool_calls") or [])}


def main():
    jobs = []
    for model in MODELS:
        for d in DIRECTIVES:
            for condition in ("baseline", "inverted"):
                for task in d["tasks"]:
                    jobs.append((model, d, condition, task))
    print(f"total requests: {len(jobs)}", flush=True)

    raw = []
    done = 0
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        futs = {ex.submit(run_one, *j): j for j in jobs}
        for f in as_completed(futs):
            m, d, c, t = futs[f]
            try:
                raw.append(f.result())
            except Exception as e:
                raw.append({"model": m, "directive": d["name"], "condition": c,
                            "task": t, "value": None, "error": str(e)})
            done += 1
            if done % 10 == 0 or done == len(jobs):
                print(f"  {done}/{len(jobs)}", flush=True)

    out_dir = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(out_dir, "results_raw.json"), "w") as f:
        json.dump(raw, f, ensure_ascii=False, indent=2)
    print("wrote results_raw.json", flush=True)


if __name__ == "__main__":
    main()
