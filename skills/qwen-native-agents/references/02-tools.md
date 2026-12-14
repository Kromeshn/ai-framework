# 02 · Инструменты: нейминг, описания, схемы

## Нейминг (wire-names, которые видит модель)

Из `qwen-code/packages/core/src/tools/tool-names.ts`:

| Действие | wire name (что видит модель) | display |
|---|---|---|
| Правка файла | `edit` | Edit |
| Запись файла | `write_file` | WriteFile |
| Чтение файла | `read_file` | ReadFile |
| Поиск по содержимому | `grep_search` | Grep |
| Поиск по маске | `glob` | Glob |
| Shell | `run_shell_command` | Shell |
| Задачи/TODO | `todo_write` | TodoList |
| Список каталога | `list_directory` | ListFiles |
| Суб-агент | `agent` | Agent |
| Память | `save_memory` | SaveMemory |
| Веб | `web_fetch` | WebFetch |
| Вопрос пользователю | `ask_user_question` | AskUserQuestion |

**Соглашение:** `snake_case`, «глагол + существительное», лаконично. В системном промпте имена подставляются шаблоном `${ToolNames.X}`, т.е. модель видит именно машинное имя (`read_file`, `run_shell_command`, …).

Есть таблица легаси-миграции (`search_file_content` → `grep_search`) — если переименовываешь тул, оставляй алиас, потому что модель могла обучаться на старом имени.

## Схема параметров: строгий OpenAI JSON-schema

Qwen-Agent валидирует схему жёстко (`qwen_agent/tools/base.py:62-97`, `is_tool_schema`):
- Верхний уровень — ровно `{name, description, parameters}`.
- `parameters` — ровно `{type, properties, required}`, причём `type == "object"`.
- У каждого свойства — свой `type` и `description`.

```python
# qwen_agent/tools/amap_weather.py — канонический пример
@register_tool('amap_weather')
class AmapWeather(BaseTool):
    description = '获取对应城市的天气数据'
    parameters = {
        'type': 'object',
        'properties': {
            'location': {
                'description': '城市/区具体名称，如`北京市海淀区`请描述为`海淀区`',
                'type': 'string',
            }
        },
        'required': ['location'],
    }
```

`function`-представление (то, что уходит в промпт), `base.py`:
```python
{'name': self.name, 'description': self.description, 'parameters': self.parameters}
```

## Формат описаний (как в qwen-code)

Описание = человекочитаемый параграф + Markdown-заголовки `**...**` + списки + JSON-schema, у каждого параметра своё `description`.

**read_file** (`qwen-code/.../tools/read-file.ts:568`):
> "Reads and returns the content of a specified file. The file_path argument MUST be an absolute path. Always construct it by combining the project root with the file's relative path... If the file is large, the content will be truncated... Handles text, images (PNG, JPG, GIF, WEBP, SVG, BMP), PDF files, and Jupyter notebooks (.ipynb)..."

**run_shell_command** (`.../tools/shell.ts:4868-4917`):
> "Executes a given shell command ... in a subprocess with optional timeout, ensuring proper handling and security measures. IMPORTANT: This tool is for terminal operations like git, npm, docker, etc. DO NOT use it for file operations..."

Внутри описания — few-shot прямо XML-тегами:
```
<good-example>
pytest /foo/bar/tests
</good-example>
<bad-example>
cd /foo/bar && pytest tests
</bad-example>
```

Схема параметров shell (`shell.ts:4954-4983`): `command` (required, string), `is_background` (bool), `timeout` (number, max 600000), `description` («Brief description of the command for the user. Be specific and concise. Ideally a single sentence... No line breaks.»), `directory` (absolute path).

## Правила описаний (практика)

1. **Первая фраза** — что делает инструмент, одним предложением.
2. **Жёсткие ограничения — капсом:** `MUST`, `DO NOT`, `IMPORTANT:` (Qwen на это реагирует).
3. **Указывай, когда НЕ использовать** («DO NOT use it for file operations») — снижает ошибочные вызовы.
4. **Клади few-shot прямо в описание** через `<good-example>`/`<bad-example>`.
5. **Абсолютные пути**, «no line breaks», лимиты — прописывай явно в `description` параметра.
6. **Три уровня имени** (Qwen-Agent): `name`/`name_for_model` (машинное), `name_for_human` (для UI), `args_format` (формат аргументов).

## Регистрация (Qwen-Agent)

```python
# qwen_agent/tools/base.py
TOOL_REGISTRY = {}

def register_tool(name, allow_overwrite=False):
    # имя должно быть уникальным; cls.name должно совпадать с name из декоратора
    ...
```
Базовый класс `BaseTool` с абстрактным `call(self, params, **kwargs)`. Для доступа к файлам — `BaseToolWithFileAccess` (`file_access=True`).

Готовый образец — [`../examples/tool-definition.py`](../examples/tool-definition.py).
