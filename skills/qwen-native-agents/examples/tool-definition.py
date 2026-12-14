"""
Пример определения инструмента в родном диалекте Qwen (стиль Qwen-Agent).

Ключевое:
- имя тула — snake_case, регистрируется через @register_tool;
- parameters — строгий OpenAI JSON-schema: {type:"object", properties, required};
- у каждого свойства свои type и description;
- description тула: первая фраза = что делает; ограничения — капсом.

Схема валидируется в qwen_agent/tools/base.py::is_tool_schema — верхний уровень
ровно {name, description, parameters}, parameters ровно {type, properties, required}.
"""

from qwen_agent.tools.base import BaseTool, register_tool


@register_tool('get_weather')
class GetWeather(BaseTool):
    # Первая фраза — что делает. Ограничения формулируй явно.
    description = (
        'Get current weather for a city. '
        'IMPORTANT: pass the city name only, without country or region.'
    )
    parameters = {
        'type': 'object',
        'properties': {
            'city': {
                'type': 'string',
                'description': 'City name, e.g. "Berlin". No country suffix.',
            },
            'units': {
                'type': 'string',
                'enum': ['celsius', 'fahrenheit'],
                'description': 'Temperature units. Defaults to celsius.',
            },
        },
        'required': ['city'],
    }

    def call(self, params, **kwargs):
        # params приходит строкой JSON или dict; провалидируй и распарси.
        args = self._verify_json_format_args(params)
        city = args['city']
        units = args.get('units', 'celsius')
        # ... реальный вызов API ...
        return f'Weather in {city}: 21°, clear ({units}).'


# ---------------------------------------------------------------------------
# Та же сигнатура как "голый" OpenAI-JSON tool spec (для NOUS-блока <tools>):
#
# {
#   "type": "function",
#   "function": {
#     "name": "get_weather",
#     "description": "Get current weather for a city. IMPORTANT: pass the city name only...",
#     "parameters": {
#       "type": "object",
#       "properties": {
#         "city":  {"type": "string", "description": "City name, e.g. \"Berlin\". No country suffix."},
#         "units": {"type": "string", "enum": ["celsius","fahrenheit"], "description": "..."}
#       },
#       "required": ["city"]
#     }
#   }
# }
#
# В NOUS-формате этот объект кладётся построчно внутрь <tools>...</tools>
# в системном промпте. См. ../references/03-tool-calling.md
# ---------------------------------------------------------------------------
