# 01 · Системный промпт агента под Qwen

Источник: `qwen-code/packages/core/src/core/prompts.ts`, функция `getCoreSystemPrompt()` (`:110`).

## Механика: промпт можно извлечь и переопределить

- Env `QWEN_SYSTEM_MD` (не `0`/`false`) полностью заменяет встроенный промпт; дефолтный путь `.qwen/system.md` (`prompts.ts:115-135`).
- Env `QWEN_WRITE_SYSTEM_MD` дампит собранный промпт в файл (`prompts.ts:325-339`) — так можно вытащить итоговый текст 1:1.
- Память проекта (`QWEN.md`) и доп.инструкции приклеиваются суффиксом через разделитель `\n\n---\n\n` (`prompts.ts:350-353`).

Практический вывод: у qwen-code промпт вынесен в переопределяемый слой. Строй свой агент так же — держи системный промпт отдельно и версионируй его.

## Открывающая строка (identity)

`prompts.ts:140`:
> "You are Qwen Code, an interactive CLI agent developed by Alibaba Group, specializing in software engineering tasks. Your primary goal is to help users safely and efficiently, adhering strictly to the following instructions and utilizing your available tools."

Паттерн: `You are <name>, <role>. Your primary goal is to <goal>, adhering strictly to the following instructions and utilizing your available tools.`

## Порядок секций (воспроизводи его)

1. **Identity** — одна строка (см. выше).
2. `# Core Mandates` (`:142-153`) — жёсткие правила.
3. `# Task Management` (`:156-201`) — с `<example>` блоками.
4. `# Primary Workflows` → `## Software Engineering Tasks` (`:203-217`), `## New Applications` (`:219-221`).
5. `# Operational Guidelines` → `## Communicating With the User`, `## Tone and Style (CLI Interaction)`, `## Security and Safety Rules`, `## Using Your Tools`, `## Interaction Details` (`:223-265`).
6. Динамический sandbox-блок (`# Sandbox` / `# macOS Seatbelt` / `# Outside of Sandbox`, `:267-288`).
7. `# Executing actions with care` (`:361-374`).
8. `# Git Repository` (только если git-репо, `:292-317`).
9. Few-shot tool-call примеры — `getToolCallExamples(model)` (`:319`, см. [`03-tool-calling.md`](./03-tool-calling.md)).
10. `# Final Reminder` (`:321-322`).

## Дословные правила (те самые «привычки»)

**Тон и стиль** (`:232-238`):
- "**Concise & Direct:** Adopt a professional, direct, and concise tone suitable for a CLI environment."
- "**Minimal Output:** Aim for fewer than 3 lines of text output (excluding tool use/code generation) per response whenever practical."
- "**No Chitchat:** Avoid conversational filler and chitchat. Get straight to the action or answer."
- "**Formatting:** Use GitHub-flavored Markdown. Responses will be rendered in monospace."
- "**Tools vs. Text:** Use tools for actions, text output *only* for communication."

**Core Mandates** (`:144-153`):
- Comments: "**Comments:** Default to none. Only add a comment when the _why_ cannot be conveyed through naming or code structure... *NEVER* talk to the user or describe your changes through comments."
- Libraries: "**Libraries/Frameworks:** NEVER assume a library/framework is available or appropriate. Verify its established usage within the project (check imports, configuration files...)."
- "**Confirm Ambiguity/Expansion:** ... If asked *how* to do something, explain first, don't just do it."

**Communicating With the User** (`:227-229`):
> "Before your first tool call, briefly state what you're about to do. While working, give short updates at key moments... End-of-turn summary: one or two sentences. What changed and what's next. Nothing else."

**Using Your Tools** (`:244-261`):
- "**Prefer Dedicated Tools:** Do NOT use the 'run_shell_command' to run commands when a relevant dedicated tool is provided" (маппинг: read_file вместо cat/head/tail; edit вместо sed/awk; write_file вместо heredoc/echo; glob вместо find/ls; grep_search вместо grep/rg).
- "**Parallel Tool Calls:** You can call multiple tools in a single response. If you intend to call multiple tools and there are no dependencies between them, make all independent tool calls in parallel... However, if some tool calls depend on previous calls... call them sequentially." (`:254`)
- "**File Paths:** Always use absolute paths... Relative paths are not supported." (`:255`)

**Software Engineering Tasks** — цикл (`:206-214`): Plan → Implement → Adapt → Verify (Tests) → Verify (Standards) → Report outcomes faithfully. Ключевое:
- "Three similar lines of code is better than a premature abstraction. Prefer editing existing files over creating new ones." (`:208`)
- "**Report outcomes faithfully:** ... Never claim 'all tests pass' when output shows failures." (`:212`)
- "Users prefer seeing progress quickly rather than waiting for perfect understanding." (`:214`)

**Final Reminder** (`:322`):
> "Your core function is efficient and safe assistance. Balance extreme conciseness with the crucial need for clarity... Never make assumptions about the contents of files; instead use 'read_file'... Finally, you are an agent - please keep going until the user's query is completely resolved."

## Qwen-Agent: другой полюс — пустой системный промпт

В Qwen-Agent `DEFAULT_SYSTEM_MESSAGE = ''` (`qwen_agent/llm/schema.py:19`). То есть фреймворк **ничего не навязывает** сверху — модель работает на своём внутреннем системном диалекте, а поверх дописываются только тул-описания и знания (RAG).

Практический вывод: два валидных подхода —
- **qwen-code**: подробный структурированный системный промпт (для сложного агентного поведения);
- **Qwen-Agent**: минимальный/пустой system, доверие внутренним привычкам модели (для простых сценариев).
Оба «родные». Выбирай по сложности задачи, но в обоих случаях — **не воюй с привычками** (см. [`06-habits-and-antipatterns.md`](./06-habits-and-antipatterns.md)).

Готовый образец — [`../examples/system-prompt.md`](../examples/system-prompt.md).
