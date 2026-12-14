# ai-framework

Персональный фреймворк Agentic Software Development: методология, скиллы и шаблоны проектных файлов.
Репозиторий хранит исходные версии скиллов. По явной команде [`/skill-sync`](skills/skill-sync/SKILL.md) копирует весь каталог скилла в нативные каталоги Codex, Qwen Code и Antigravity CLI и сверяет SHA-256.
Шаблонные `CLAUDE.md` и `AGENTS.md`
копируются в корень проекта, `project.gitignore` — туда же как `.gitignore`,
`_methodology.md` — в `docs/_methodology.md`.

## Layout

```
ai-framework/
├── skills/
│   └── <name>/SKILL.md      # Источник правды для скилла
├── global/
│   └── AGENTS.md            # Глобальные префы агента → ~/.codex/AGENTS.md, ~/.qoder/AGENTS.md
├── templates/
│   ├── CLAUDE.md            # Рыба проектного CLAUDE.md
│   ├── AGENTS.md            # Рыба, копия CLAUDE.md
│   └── project.gitignore    # Рыба .gitignore нового проекта
├── _methodology.md          # Методология: жизненный цикл, цикл изменения, артефакты
├── CLAUDE.md                # Инструкции агентам, работающим в этой репе
├── AGENTS.md                # То же для Codex
└── README.md                # Этот файл
```
