# Пример: один и тот же вызов в разных форматах

Действие: запустить сервер командой `node server.js` в фоне.
Ссылки на исходники — в [`../references/03-tool-calling.md`](../references/03-tool-calling.md).

## NOUS (дефолт для Qwen3.x)

System-блок:
```
# Tools

You may call one or more functions to assist with the user query.

You are provided with function signatures within <tools></tools> XML tags:
<tools>
{"type": "function", "function": {"name": "run_shell_command", "description": "...", "parameters": {"type": "object", "properties": {"command": {"type": "string"}, "is_background": {"type": "boolean"}}, "required": ["command"]}}}
</tools>

For each function call, return a json object with function name and arguments within <tool_call></tool_call> XML tags:
<tool_call>
{"name": <function-name>, "arguments": <args-json-object>}
</tool_call>
```

Вызов модели:
```
<tool_call>
{"name": "run_shell_command", "arguments": {"command": "node server.js", "is_background": true}}
</tool_call>
```

Ответ инструмента (роль `user`):
```
<tool_response>
Server started on pid 4821.
</tool_response>
```

## qwen-coder (coder-модели)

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

## qwen-vl (vision-модели)

```
<tool_call>
{"name": "run_shell_command", "arguments": {"command": "node server.js", "is_background": true}}
</tool_call>
```

## general (псевдо-нотация)

```
[tool_call: run_shell_command for 'node server.js' with is_background: true because it must run in the background]
```

## legacy ✿ (Qwen1/2)

```
✿FUNCTION✿: run_shell_command
✿ARGS✿: {"command": "node server.js", "is_background": true}
✿RESULT✿: Server started on pid 4821.
✿RETURN✿: Сервер запущен (pid 4821).
```
Стоп-слова: `✿RESULT✿`, `✿RETURN✿`.

## ReAct (текстовый)

```
Question: Start the server.
Thought: I should run node server.js in the background.
Action: run_shell_command
Action Input: {"command": "node server.js", "is_background": true}
Observation: Server started on pid 4821.
Thought: I now know the final answer
Final Answer: Сервер запущен (pid 4821).
```
Стоп-слова: `Observation:`.
