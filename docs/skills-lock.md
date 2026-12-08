# Реестр Skills

Статусы на 2026-12-08:
- Superpowers — подключён в ChatGPT. DSH сообщил, что 15 оригинальных навыков в его каталоге отсутствуют; исследован возможный repo-local мост, но не установлен и не испытан ([Issue #5](https://github.com/JulliWan/cozy-life-rpg/issues/5#issuecomment-7510802520), [пилот #6](https://github.com/JulliWan/cozy-life-rpg/issues/6)). Codex не проверен.
- game-designer v1.0.0 — проверенная repo-local копия, предложена к принятию через PR; фактическое распознавание в Codex/DSH не проверено.
  - Источник: https://github.com/setcodes/gamedev-skills/tree/096c224aa498a789fa99d476583029fcb9f538e1/skills/game-designer
  - Ревизия: 096c224aa498a789fa99d476583029fcb9f538e1
  - Лицензия: MIT; оригинальный LICENSE сохранён.
  - Аудит 2026-12-08: прочитаны все 6 файлов каталога (SKILL.md, LICENSE, agents/openai.yaml, 3 references). Нет скриптов, hooks, обязательных MCP, команд установки или запросов секретов. Текстовый аудит не является гарантией безопасности; исполнение и загрузка в Codex/DSH не проверялись.
  - Дополнительная проверка 2026-12-08: все шесть blob SHA совпадают с upstream; имя и длина описания, относительные ссылки и наличие LICENSE проверены по [Agent Skills Specification](https://agentskills.io/specification). Это ограниченная статическая проверка, не запуск skills-ref и не поведенческий тест.
  - Назначение: engine-neutral геймдизайн, спецификации механик, прогрессия, playtests. Правила проекта имеют приоритет; предложения не становятся утверждёнными механиками.
- Superpowers, 6 навыков — repo-local текстовые копии, вендорены в PR #13 (база `main` `3b1969ec`). Загрузка: `executing-plans` — PASS на изолированном реальном файле 21 490 Б; остальные пять — NOT RUN; поведение на живой задаче и bootstrap — NOT RUN. Валидатор: `errors: 0`, `size-warning` на `executing-plans`/`writing-plans` — advisory, размеры апстримные.
  - Источник: https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7/skills
  - Ревизия: 22f0b463e7a5e579904dd6211a520321035526f7
  - Лицензия: MIT; оригинальный LICENSE сохранён в каждом каталоге.
  - Состав: `writing-plans`, `executing-plans`, `verification-before-completion`, `requesting-code-review` (+ `code-reviewer.md`), `receiving-code-review`, `using-superpowers`. `brainstorming`, `test-driven-development` и `systematic-debugging` не вендорены — остаются в плане развития компетенций.
  - Аудит 2026-12-08: прочитаны все вендоренные файлы (6 SKILL.md, `code-reviewer.md`, 6 LICENSE). Исполняемые ассеты (`scripts/`, hooks, плагины, `package.json`) не копировались; установки, CI и автозапуска нет. Текстовый аудит не является гарантией безопасности.
  - Отличия от апстрима: блок `> [DSH] Адаптация для DSH.` после frontmatter и точечные пометки `> [DSH] НЕДОСТУПНО:`; остальной текст дословный. Целостность — sha256 в `PROVENANCE.md`, сверяется `scripts/check-skills.py` (приходит из PR #12).
  - Статус загрузки: не проверялась. Отдельный эксперимент с тестовой фикстурой 19,5 КиБ проверял только механику загрузки, а не эти навыки.
  - Назначение: написание планов, inline-исполнение плана, доказательная верификация перед заявлением о готовности, запрос и приём код-ревью, bootstrap-правило выбора навыка.
- mblode/agent-skills (planning, tidy) — кандидаты, не установлены; https://github.com/mblode/agent-skills
- Godot / web-specific skills — отложены до выбора стека.

Перед подключением: проверить SKILL.md, supporting files, скрипты, hooks, сетевые обращения, MCP, лицензию, права и совместимость; зафиксировать полный commit SHA, путь, лицензию, дату аудита и решение владельца. Не запускать сторонние команды при аудите.

Проверенные repo-local skills для поддерживающих сред размещаются в .agents/skills/. Запись в реестре не означает установку.
