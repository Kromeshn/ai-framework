# 04 · Thinking / reasoning режим

У Qwen3.x рассуждения представлены двумя способами. Важно понимать оба и как их включать.

## Два представления «мыслей»

**A. Отдельный канал `reasoning_content`.** Провайдер возвращает мысли отдельным полем, вне `content` (`Qwen-Agent/qwen_agent/llm/schema.py:135`: `reasoning_content: Optional[...]`). Так делают DashScope (`qwen_dashscope.py`) и OpenAI-совместимые эндпоинты (`oai.py`).

**B. Inline `<think>...</think>` внутри `content`.** Модель эмитит рассуждения тегами прямо в тексте. Управляется флагом `thought_in_content`.

qwen-code распознаёт inline-теги в `taggedThinkingParser.ts`:
- открывающие `<think>`, `<thinking>`; закрывающие `</think>`, `</thinking>` (case-insensitive, cross-matching разрешён намеренно);
- работает как тумблер `text` ↔ `thought`, стриминг-совместимо.

Срезание в Qwen-Agent (`base.py:878-881`):
```python
def _rm_think(text):
    if '</think>' in text:
        return text.split('</think>')[-1].lstrip('\n')
    return text
```

## Критично: тул-теги внутри `<think>` НЕ парсятся

`nous_fncall_prompt.py:126-147` — комментарий прямо гласит `# Do not parse <tool_call> in thought!!!`. Если модель «думает» про вызов внутри `<think>`, это НЕ вызов. Парсер ждёт закрытия `</think>`, и только текст после него анализируется на `<tool_call>`.

Отсюда правило:
- если модель отдаёт `<think>...</think>ответ` **внутри `content`** → ставь `thought_in_content=True`;
- если API уже разделил на `reasoning_content` + `content` → флаг **НЕ** ставь.

## Включение `enable_thinking` (по бэкендам)

Один и тот же параметр прокидывается по-разному (из примеров `Qwen-Agent/examples/assistant_qwen3.py`):

| Бэкенд | Как передать |
|---|---|
| DashScope native API | `'generate_cfg': {'enable_thinking': True}` |
| DashScope в OAI-режиме | `'generate_cfg': {'extra_body': {'enable_thinking': False}}` |
| vLLM / SGLang (OAI) | `'generate_cfg': {'extra_body': {'chat_template_kwargs': {'enable_thinking': False}}}` |

Почему так: OpenAI v1 не пускает нестандартные поля в тело — Qwen-Agent переносит их в `extra_body` (`oai.py:68-88`). vLLM/SGLang игнорируют top-level `enable_thinking`, поэтому переключатель идёт в `chat_template_kwargs` — иначе Qwen «не перестаёт эмитить `<think>`» (подтверждается и в qwen-code, `pipeline.ts:837-863`).

## qwen-code: DashScope-специфика

- Qwen управляется булевым `enable_thinking`, **а НЕ** tiered `reasoning_effort` (`dashscope.ts:215-221`). Команда `/effort` мапится на on/off.
- Для vision-моделей добавляется `preserve_thinking: true` (`dashscope.ts:226-232`).
- Гейт по имени модели: `model.startsWith('qwen') || model === 'coder-model'` (`pipeline.ts:830`).
- `coder-model` — дефолт QWEN_OAUTH, алиас Qwen 3.6 Plus (hybrid).

## Практика

1. Определи, отдаёт ли твой бэкенд `reasoning_content` отдельно или inline `<think>` — от этого зависит `thought_in_content`.
2. Прокинь `enable_thinking` способом под конкретный бэкенд (таблица выше). Не смешивай.
3. Никогда не ищи `<tool_call>` до закрытия `</think>`.
4. Для отображения пользователю отделяй reasoning от финального ответа (в Qwen-Agent — `qwen_agent/utils/output_beautify.py`).

## Рекомендация по режиму (подтверждено бенчмарком)

Наш прогон (см. [`../benchmark/REPORT_FULL.md`](../benchmark/REPORT_FULL.md); 3 независимых запуска, 1890 задач, n=9) показал: **оптимальный режим рассуждения зависит от модели**.

- **Qwen3.6 → thinking ON.** С включённым thinking корректность tool-call выросла 75→**100%**, следование инструкциям 69→**85%**, средний скор 86→**96%**. Для агентных задач Qwen без рассуждений недожимает — **держи `enable_thinking:true` для агентов**.
- **gpt-oss → thinking OFF / low effort.** High reasoning здесь *вредит* (tool-call 78→61%, агент 100→94%).
- Вывод для промптинга Qwen-агента: не отключай thinking «ради скорости/токенов» — на tool-calling и следовании инструкциям это прямая потеря качества.
