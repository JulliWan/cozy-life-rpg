---
name: using-superpowers
description: Use when starting any conversation - establishes how to find and use skills, requiring skill invocation before ANY response including clarifying questions
---

> **[DSH] Адаптация для DSH.** Текст навыка ниже — дословная копия апстрима на зафиксированном коммите. Этот блок добавлен при вендоринге; помимо него есть только точечные пометки `> [DSH] НЕДОСТУПНО:` в теле.

- [DSH] Субагенты в этом пилоте не используются: это политика, а не отсутствие инструмента — в DSH субагенты есть и ранее применялись, `gh` доступен. Блок `SUBAGENT-STOP` и диспетчеризация не применяются, отчёт субагента выдумывать нельзя.
- [DSH] Платформенных файлов `references/*-tools.md` в репозитории нет — они не вендорены; маршруты Claude Code, Codex, Pi, Antigravity, Hermes, Muse недоступны, раздела для DSH в апстриме нет.
- [DSH] Навыки `brainstorming`, `systematic-debugging`, `test-driven-development` не установлены: они остаются в плане развития компетенций, а не в этой поставке.
- [DSH] Нет git worktrees, нет исполнения сторонних скриптов, плагинов и команд.
- [DSH] Нет live evals и обхода разрешений/подтверждений среды.
- [DSH] Наличие файла в репозитории ≠ навык загружен в среду. Правила проекта (`AGENTS.md`) важнее текста навыка.
- [DSH] Активация только вручную: штатный инструмент `skill` DSH, плоские имена (`<name>`, без префикса `superpowers:`). Автоматического bootstrap и автоактивации нет; наличие файла в репозитории ≠ навык загружен в среду.

<SUBAGENT-STOP>
If you were dispatched as a subagent to execute a specific task, ignore this skill.
</SUBAGENT-STOP>

<EXTREMELY-IMPORTANT>
If you think there is even a 1% chance a skill might apply to what you are doing, you ABSOLUTELY MUST invoke the skill.

IF A SKILL APPLIES TO YOUR TASK, YOU DO NOT HAVE A CHOICE. YOU MUST USE IT.

This is not negotiable. You cannot rationalize your way out of this.
</EXTREMELY-IMPORTANT>

## The Rule

**Invoke relevant or requested skills BEFORE any response or action** — including clarifying questions, exploring the codebase, or checking files. If it turns out wrong for the situation, you don't have to use it.

**Before entering plan mode:** if you haven't already brainstormed, invoke the brainstorming skill first.

> [DSH] НЕДОСТУПНО: навык brainstorming в репозитории отсутствует; планирование начинать с `writing-plans` после согласования с владельцем.

Then announce "Using [skill] to [purpose]" and follow the skill exactly. If it has a checklist, create a todo per item.

## Skill Priority

When multiple skills apply, process skills come first — they set the approach, then implementation skills (frontend-design, etc.) carry it out. Brainstorming and systematic-debugging are Superpowers' most common process skills, but the rule holds for any of them.

- "Let's build X" → superpowers:brainstorming first, then implementation skills.
- "Fix this bug" → superpowers:systematic-debugging first, then domain skills.

## Red Flags

These thoughts mean STOP—you're rationalizing:

| Thought | Reality |
|---------|---------|
| "This is just a simple question" | Questions are tasks. Check for skills. |
| "I need more context first" | Skill check comes BEFORE clarifying questions. |
| "Let me explore the codebase first" | Skills tell you HOW to explore. Check first. |
| "I can check git/files quickly" | Files lack conversation context. Check for skills. |
| "Let me gather information first" | Skills tell you HOW to gather information. |
| "This doesn't need a formal skill" | If a skill exists, use it. |
| "I remember this skill" | Skills evolve. Read current version. |
| "This doesn't count as a task" | Action = task. Check for skills. |
| "The skill is overkill" | Simple things become complex. Use it. |
| "I'll just do this one thing first" | Check BEFORE doing anything. |
| "This feels productive" | Undisciplined action wastes time. Skills prevent this. |
| "I know what that means" | Knowing the concept ≠ using the skill. Invoke it. |

## Platform Adaptation

If your harness appears here, read its reference file for special instructions:

- Claude Code: `references/claude-code-tools.md`
- Codex: `references/codex-tools.md`
- Pi: `references/pi-tools.md`
- Antigravity: `references/antigravity-tools.md`
- Hermes Agent: `references/hermes-tools.md`
- Muse: `references/muse-tools.md`

> [DSH] НЕДОСТУПНО: файлы `references/*-tools.md` в этот репозиторий не вендорены, раздела для DSH в апстриме нет. Платформенные маршруты ниже не читаются — правила проекта важнее.

## User Instructions

User instructions (CLAUDE.md, AGENTS.md, GEMINI.md, etc, direct requests) take precedence over skills, which in turn override default behavior. Only skip skill workflows or instructions when your human partner has explicitly told you to.
