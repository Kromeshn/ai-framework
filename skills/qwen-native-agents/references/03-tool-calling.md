# 03 · Function calling: форматы, chat template, стоп-слова

Qwen понимает несколько диалектов вызова инструментов. Выбор зависит от **семейства модели** и бэкенда.

> **Измерено (см. [`../benchmark/REPORT_V2.md`](../benchmark/REPORT_V2.md), 1296 задач).** На OpenAI-совместимом API диалект почти не влияет: qwen — native 99% / NOUS 100% / coder-XML 100%; gemma — все 100%; gpt-oss — coder-XML 96% против native 90% (+6 п.п.). **Вывод: в прикладном коде бери нативный `tools` — сервер (vLLM/LiteLLM) сам разворачивает его в нужный диалект.** Форматы ниже важны для raw-инференса, конфигурации сервинга и отладки, а также если хочешь выжать +пару п.п. под конкретное семейство (gpt-oss → coder-XML).

## Дерево выбора

```
Qwen3.x general  → NOUS  (<tool_call> + JSON)          ← ДЕФОЛТ
Qwen-coder       → coder-XML (<function=..><parameter=..>)
Qwen-VL          → vl-JSON (JSON внутри <tool_call>)
Qwen1/2 legacy   → ✿FUNCTION✿/✿ARGS✿/✿RESULT✿/✿RETURN✿
Текстовый режим  → ReAct (Thought/Action/Observation)
```

В qwen-code стиль выбирается функцией `getToolCallExamples(model)` (`prompts.ts:802-838`) с env-override `QWEN_CODE_TOOL_CALL_STYLE` (`qwen-coder|qwen-vl|general`), иначе автодетект по имени модели:
- `/qwen[^-]*-coder/i` или `/coder-model/i` → coder;
- `/qwen[^-]*-vl/i` → vl;
- иначе → general.

В Qwen-Agent — через `generate_cfg['fncall_prompt_type']` (`nous` по умолчанию, либо `qwen`), `qwen_agent/llm/function_calling.py:27-37`.

---

## 1. NOUS (дефолт для Qwen3.x)

Системный блок, `Qwen-Agent/qwen_agent/llm/fncall_prompts/nous_fncall_prompt.py:254-266`:
```
# Tools

You may call one or more functions to assist with the user query.

You are provided with function signatures within <tools></tools> XML tags:
<tools>
{tool_descs}
</tools>

For each function call, return a json object with function name and arguments within <tool_call></tool_call> XML tags:
<tool_call>
{"name": <function-name>, "arguments": <args-json-object>}
</tool_call>
```
`{tool_descs}` — по одной OpenAI-JSON-сигнатуре на строку: `{'type': 'function', 'function': f}`.

**Вызов модели** сериализуется как:
```
<tool_call>
{"name": "run_shell_command", "arguments": {"command": "node server.js"}}
</tool_call>
```

**Результат тула** оборачивается в `<tool_response>` и подаётся под ролью **`user`** (не `function`!), `nous_fncall_prompt.py:79-86`:
```
<tool_response>
...результат...
</tool_response>
```

Спецрежим для кода (`SPECIAL_CODE_MODE=true`) — код выносится в отдельные `<code></code>` теги внутри `<tool_call>`.

---

## 2. coder-XML (qwen-coder модели)

`qwen-code/.../prompts.ts:546-702`. Стиль Hermes/Qwen:
```
<tool_call>
<function=run_shell_command>
<parameter=command>
node server.js
</parameter>
<parameter=is_background>
true
</parameter>
</function>
</tool_call>
```

## 3. vl-JSON (qwen-vl модели)

`prompts.ts:703-800`. JSON внутри `<tool_call>` (как NOUS, но подобран под VL):
```
<tool_call>
{"name": "run_shell_command", "arguments": {"command": "node server.js", "is_background": true}}
</tool_call>
```

## 4. general (псевдо-нотация)

`prompts.ts:470-544`. Квадратные скобки:
```
[tool_call: run_shell_command for 'node server.js' with is_background: true because it must run in the background]
```

## 5. Legacy ✿-формат (Qwen1/2)

`Qwen-Agent/.../qwen_fncall_prompt.py:233-273`. Спецтокены:
```
FN_NAME  = '✿FUNCTION✿'
FN_ARGS  = '✿ARGS✿'
FN_RESULT= '✿RESULT✿'
FN_EXIT  = '✿RETURN✿'
```
Системный шаблон:
```
# Tools

## You have access to the following tools:

{tool_descs}

## When you need to call a tool, please insert the following command in your reply...

✿FUNCTION✿: The tool to use, should be one of [{tool_names}]
✿ARGS✿: The input of the tool
✿RESULT✿: Tool results
✿RETURN✿: Reply based on tool results. Images need to be rendered as ![](url)
```
Есть параллельный вариант (`en_parallel`) — повтор `✿FUNCTION✿`/`✿ARGS✿` N раз, затем N `✿RESULT✿`.
Тонкость: `': '` после маркеров убирают перед догенерацией, т.к. может слипнуться в один токен (`qwen_fncall_prompt.py:84-93`).

## 6. ReAct (текстовый)

`Qwen-Agent/qwen_agent/agents/react_chat.py:29-47`:
```
Answer the following questions as best you can. You have access to the following tools:

{tool_descs}

Use the following format:

Question: the input question you must answer
Thought: you should always think about what to do
Action: the action to take, should be one of [{tool_names}]
Action Input: the input to the action
Observation: the result of the action
... (this Thought/Action/Action Input/Observation can be repeated zero or more times)
Thought: I now know the final answer
Final Answer: the final answer to the original input question

Begin!

Question: {query}
Thought: 
```

---

## Chat template (ChatML)

`Qwen-Agent/qwen_agent/utils/utils.py:508-549`:
```
<|im_start|>{role}
{content}<|im_end|>
```
Спецтокены: `<|im_start|>`, `<|im_end|>`, `<|endoftext|>` (`tokenization_qwen.py:29-31`).

**В проде** строй промпт через `tokenizer.apply_chat_template(messages, add_generation_prompt=True)` (`transformers_llm.py:91,107`), а не ручной склейкой — иначе легко разойтись с обучающим форматом.

## Стоп-слова (обязательно выставить)

| Формат | stop |
|---|---|
| NOUS | по закрывающему тегу (`</tool_call>`); спец-префикс стриминга `<tool_call>\n{"name": "` |
| ✿ (Qwen legacy) | `✿RESULT✿`, `✿RETURN✿` (добавляются автоматически в `stop`) |
| ReAct | `Observation:`, `Observation:\n` |

Роли сообщений в Qwen-Agent: `[user, assistant, system, function]`. Внутренняя роль результата тула = `function`, но при конвертации в OpenAI → `tool`, а в NOUS-препроцессинге вообще подаётся как `user` внутри `<tool_response>`.

Готовые образцы вызовов — [`../examples/tool-calling-formats.md`](../examples/tool-calling-formats.md).
