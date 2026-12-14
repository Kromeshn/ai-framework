# 05 · Теги и разметка внутри промптов

Qwen обучен на конкретной XML-подобной разметке. Используй её — не изобретай свою.

## Каталог тегов

| Тег | Назначение | Источник |
|---|---|---|
| `<tools>...</tools>` | контейнер сигнатур инструментов в system-промпте | nous_fncall_prompt.py:254-266 |
| `<tool_call>...</tool_call>` | вызов инструмента моделью (JSON внутри) | nous / vl |
| `<tool_response>...</tool_response>` | результат инструмента (под ролью user) | nous_fncall_prompt.py:79-86 |
| `<code>...</code>` | код-параметр в SPECIAL_CODE_MODE | nous_fncall_prompt.py:270-289 |
| `<function=..>` / `<parameter=..>` | coder-XML формат вызова | prompts.ts:546-702 |
| `<example>...</example>` | few-shot пример (диалоги: `user:` / `model:`) | prompts.ts:164-201 |
| `<good-example>` / `<bad-example>` | контраст правильно/неправильно внутри описаний тулов | shell.ts |
| `<think>` / `<thinking>` | блок рассуждений | taggedThinkingParser.ts |
| `<system-reminder>` | системная вставка (не часть ввода пользователя) | prompts.ts:216 |
| `<persisted-output>` | маркер усечённого большого вывода | prompts.ts:217 |
| `✿FUNCTION✿ ✿ARGS✿ ✿RESULT✿ ✿RETURN✿` | legacy-маркеры вызова (Qwen1/2) | qwen_fncall_prompt.py:233-237 |

Chat-обёртка: `<|im_start|>` / `<|im_end|>` / `<|endoftext|>` — см. [`03-tool-calling.md`](./03-tool-calling.md).

## Few-shot: как оформлять

`prompts.ts:164-201`. Пример — внутри `<example>`, реплики маркируются `user:` и `model:`:
```
<example>
user: Refactor the auth module to use the new logger.
model: [reads files, makes edits...]
</example>
```

Внутри описаний инструментов контраст даётся так:
```
<good-example>
pytest /foo/bar/tests
</good-example>
<bad-example>
cd /foo/bar && pytest tests
</bad-example>
```

## `<system-reminder>` — важный паттерн

`prompts.ts:216` прямо объясняет модели:
> "Tool results and user messages may include `<system-reminder>` tags... They are NOT part of the user's provided input or the tool result."

Используй этот тег для инъекции контекста/напоминаний, которые не должны восприниматься как слова пользователя. Генераторы в qwen-code: `getPlanModeSystemReminder`, `getArenaSystemReminder`.

## Компрессия истории (строгий XML-конверт)

`getCompressionPrompt` (`prompts.ts:392-438`) — при сжатии контекста reasoning оборачивается в `<analysis>...</analysis>` (потом стрипается), а состояние — в `<state_snapshot>` с 9 под-секциями:
`<primary_request_and_intent>`, `<key_technical_concepts>`, `<files_and_code_sections>`, `<errors_and_fixes>`, `<problem_solving>`, `<all_user_messages>`, `<pending_tasks>`, `<current_work>`, `<next_step>`. Инструкции-комментарии внутри — как `<!-- ... -->`.

Если строишь свой механизм сжатия контекста для Qwen-агента — воспроизведи этот XML-конверт, а не свободный текст.

## RAG / знания (Qwen-Agent)

`assistant.py:27-49` — знания дописываются в **system**-промпт по шаблону:
```
# Knowledge Base

## The content from {source}:

​```
{content}
​```
```
(ZH-вариант: `# 知识库` / `## 来自 {source} 的内容：`.)

## Правило

Любой структурный элемент промпта (примеры, результаты тулов, рассуждения, снапшоты) — оборачивай в **тот тег, который модель видела на обучении**. Свободный текст там, где Qwen ждёт тег, — источник рассинхрона.
