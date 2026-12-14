# Персональная методология Agentic Software Development

## Карта цикла в BB

*(жёлтый — Человек · фиолетовый — Neon · зелёный — Codex · голубой — Qwen / кросс-ревью; сплошные линии — управление от Бригадира, пунктир — артефакты)*

```mermaid
flowchart TD
    U["Человек · 4 точки контроля"]:::human
    M["Бригадир (Neon)<div style='font-size:11px;line-height:1.25;opacity:0.85;margin-top:2px;white-space:nowrap'>Спека · Doc Sync · Commit</div><div style='font-size:10px;line-height:1.2;opacity:0.65;margin-top:2px;white-space:nowrap'>human-discovery · /change-spec</div><div style='font-size:10px;line-height:1.2;opacity:0.65;white-space:nowrap'>/doc-sync · /git-commit</div>"]:::neonBoss
    U <--> M

    M --> S["1. Спайки<br/>(Codex)<div style='font-size:10px;line-height:1.2;opacity:0.65;margin-top:2px;white-space:nowrap'>проверка гипотез</div>"]:::codex
    M --> C["2. Кодер<br/>(Codex)<div style='font-size:10px;line-height:1.2;opacity:0.65;margin-top:2px;white-space:nowrap'>/dignified-python</div>"]:::codex
    M --> R["3. Ревьюер<br/>(Qwen / Neon)<div style='font-size:10px;line-height:1.2;opacity:0.65;margin-top:2px;white-space:nowrap'>/implementation-review · 1–2×</div>"]:::qwen
    M --> V["4. Валидатор<br/>(Codex)<div style='font-size:10px;line-height:1.2;opacity:0.65;margin-top:2px;white-space:nowrap'>/live-validation</div>"]:::codex

    CS[("Change Spec<br/>docs/*.md<div style='font-size:10px;line-height:1.2;opacity:0.7;margin-top:2px'>пишет Бригадир</div>")]:::artifact -.-> C
    CS -.-> R
    CS -.-> V

    C -.->|пишет| CODE[("Код и доки<br/>репозиторий")]:::artifact
    R -.->|ломает| CODE
    V -.->|гоняет| CODE

    linkStyle 0,1,2,3,4 stroke:#475569,stroke-width:1.2px
    linkStyle 5,6,7,8,9,10 stroke:#94a3b8,stroke-width:1px,stroke-dasharray:4 3

    classDef human fill:#fef3c7,stroke:#d97706,color:#111827,stroke-width:2px
    classDef neonBoss fill:#f3e8ff,stroke:#9333ea,color:#111827,stroke-width:2px
    classDef codex fill:#dcfce7,stroke:#16a34a,color:#111827
    classDef qwen fill:#e0f2fe,stroke:#0284c7,color:#111827
    classDef artifact fill:#f8fafc,stroke:#cbd5e1,color:#64748b,stroke-dasharray: 3 3
```

**Четыре точки контроля человека (все — в Главном треде `Neon`):**
1. **Change Spec** — утвердить спеку и спайки → отмашка в реализацию.
2. **Разбор ревью** — принять решение по 0–3 находкам (`🔴/🟡/⚪`) → отмашка на валидацию.
3. **Живая валидация** — проверить таблицу фактов `Live Validation` → отмашка на `Doc Sync`.
4. **Релиз** — явная команда на `Commit + Push`.

**Принципы цикла:**
- Код — правда о системе; `Change Spec` — правда о намерении и валидации (пишется до кода, норма: один шаг `ROADMAP` → одна спека → один коммит).
- Мелочи и понятные багфиксы идут мимо спеки — `Change Spec` нужен там, где цена недопонимания выше цены проработки.
- Чем позже всплывает пропущенное решение, тем оно дороже — спорные гипотезы проверяются спайками до кода.

---

## Жизненный цикл проекта

```mermaid
flowchart LR
    D["<b>1. Дискавери</b><div style='font-size:14px;line-height:1.2;opacity:0.75;margin-top:3px;white-space:nowrap'>встречи · B0</div>"]:::human
    RD["<b>R&D · спайки</b><div style='font-size:14px;line-height:1.2;opacity:0.75;margin-top:3px;white-space:nowrap'>experiments-log</div>"]:::spike
    RM["<b>2. ROADMAP</b><div style='font-size:14px;line-height:1.2;opacity:0.75;margin-top:3px;white-space:nowrap'>target · вехи</div>"]:::doc
    CY["<b>3. Цикл</b><div style='font-size:14px;line-height:1.2;opacity:0.75;margin-top:3px;white-space:nowrap'>Spec → релиз</div>"]:::cycle
    PR["<b>4. Прод</b><div style='font-size:14px;line-height:1.2;opacity:0.75;margin-top:3px;white-space:nowrap'>метрики · идеи</div>"]:::prod
    BL["<b>_backlog</b><div style='font-size:14px;line-height:1.2;opacity:0.75;margin-top:3px;white-space:nowrap'>триггер</div>"]:::muted
    RIG["<b>ai-framework</b><div style='font-size:14px;line-height:1.2;opacity:0.75;margin-top:3px;white-space:nowrap'>сбой с агентом</div>"]:::muted

    D --> RD
    RD --> RM
    D --> RM
    RM --> CY
    CY --> PR
    PR --> BL
    BL --> RM
    PR --> RM
    CY -.-> RIG

    linkStyle 0,1,2,3,4,5,6,7 stroke:#475569,stroke-width:1.2px
    linkStyle 8 stroke:#94a3b8,stroke-width:1.2px,stroke-dasharray:4 3

    classDef human fill:#fef3c7,stroke:#d97706,color:#111827,stroke-width:1.5px
    classDef spike fill:#e0f2fe,stroke:#0284c7,color:#111827
    classDef doc fill:#f8fafc,stroke:#94a3b8,color:#111827
    classDef cycle fill:#f3e8ff,stroke:#9333ea,color:#111827,stroke-width:2px
    classDef prod fill:#dcfce7,stroke:#16a34a,color:#111827,stroke-width:1.5px
    classDef muted fill:#f8fafc,stroke:#cbd5e1,color:#475569,stroke-dasharray: 3 3
```

1. **Дискавери** — из встреч и бизнес-артефактов рождаются `B0-context.md` и `target-architecture.md`.
2. **R&D и спайки** — при неясном подходе гипотезы проверяются короткими экспериментами до боевого кода; выводы и закрытые ветки пишутся в `experiments-log.md`.
3. **ROADMAP** — крупные вехи с измеримым выходом и зависимостями.
4. **Циклы изменений** — по одному шагу `ROADMAP`, по схеме выше.
5. **Прод-наблюдение и `_backlog.md`** — эксплуатация приносит дефекты и идеи; отложенное паркуется с условием возврата и возвращается в `ROADMAP`, когда триггер сработал.

**Две петли улучшения:** продуктовая развивает сам проект; процессная фиксирует повторяющиеся сбои в работе с агентами прямо в обвязке ([Kromeshn/ai-framework](https://github.com/Kromeshn/ai-framework) — инструкции, методология, скиллы), чтобы одна и та же ошибка не повторялась в новых сессиях.

---

## Артефакты документации

```
AGENTS.md                    # Правила и контекст проекта для агентов
README.md                    # Входная дверь проекта
INSTALLATION.md              # Установка и деплой
docs/
├── B0-context.md            # Бизнес-контекст
├── target-architecture.md   # Целевая картина (временный)
├── L1-architecture.md       # Архитектура системы
├── ROADMAP.md               # Крупные вехи проекта
├── _backlog.md              # Парковка отложенного
├── _methodology.md          # Этот файл, gitignored
├── <feature>.md             # Change Spec цикла
├── _drafts/
│   └── experiments-log.md   # Реестр спайков (R&D), gitignored
├── Business artifacts/      # Сырьё дискавери, gitignored
├── Meeting Transcripts/     # Транскрипты, gitignored
├── Meeting Protocols/       # Протоколы встреч
└── Archive/                 # Закрытое и отжившее
```

### Постоянные (живут в `docs/`)

| Файл | Содержит | Форма | Когда обновляется |
| --- | --- | --- | --- |
| `B0-context.md` | Бизнес-контекст: цель, домен, правила, ограничения | Бизнес без реализации: ни функций, ни кода | При смене бизнес-целей или scope |
| `L1-architecture.md` | Архитектура системы: компоненты, внешние системы, потоки данных | Диаграммы композиции и потоков + таблицы эндпоинтов и зависимостей | При структурных изменениях (добавлен компонент, сменилась интеграция) |
| `ROADMAP.md` | Крупные вехи: что делаем, измеримый выход, зависимости, статусы | Таблица шагов: что делаем / выход / статус ✅ | При дискавери и пересмотре пути; ✅ шагу при закрытии цикла |
| `_backlog.md` | Парковка отложенного вне активного scope: риски, дефекты и идеи с условием возврата | Таблица: строка на пункт, суть + условие возврата | При осознанном откладывании; уходит в работу, когда условие возврата наступило |

### Временные

| Файл | Содержит | Когда обновляется |
| --- | --- | --- |
| `docs/<feature>.md` | `Change Spec` цикла; формат задаётся `/change-spec` | На проработке и по итогам спайков; после закрытия цикла переезжает в `docs/Archive/` |
| `docs/_drafts/experiments-log.md` | Реестр спайков R&D: гипотеза → замер → принято / закрыто и почему | После каждого спайка, чтобы новые сессии не повторяли закрытые ветки |
| `target-architecture.md` | Целевая архитектура на время сборки системы | По мере реализации вливается в `L1-architecture.md` и архивируется |
