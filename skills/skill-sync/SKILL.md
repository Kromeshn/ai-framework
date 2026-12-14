---
name: skill-sync
description: Синхронизация личного скилла по явной команде пользователя в Codex, Qwen Code и Antigravity CLI.
disable-model-invocation: true
---

# Синхронизация личного скилла

`/skill-sync <name>` копирует файлы скилла из `~/Documents/AI/ai-framework/skills/<name>/` в нативные каталоги Codex, Qwen Code и Antigravity CLI на рабочем Windows-хосте. Целевые каталоги заданы в [Sync-Skill.ps1](scripts/Sync-Skill.ps1). Для обновления самого скилла используется `/skill-sync skill-sync`.

1. Запусти скрипт из репозитория с `-Name <name>`. Если меняется источник, проверь копии до правки и перенеси в источник нужные самостоятельные изменения. Файлы, которые есть только в целевой копии, нужно разобрать до применения.
2. Проверь режим ручного вызова в источнике. В `SKILL.md` задай `disable-model-invocation: true` и сохрани доступность ручного вызова. В `agents/openai.yaml` задай `policy.allow_implicit_invocation: false`, сохраняя остальные поля.
3. Запусти ту же команду с `-Apply`. Скрипт скопирует изменившиеся и отсутствующие файлы и сверит SHA-256.

```powershell
& "$env:USERPROFILE/Documents/AI/ai-framework/skills/skill-sync/scripts/Sync-Skill.ps1" -Name subagent-review-loop
```
