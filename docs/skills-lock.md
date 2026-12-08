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
- mblode/agent-skills (planning, tidy) — кандидаты, не установлены; https://github.com/mblode/agent-skills
- Godot / web-specific skills — отложены до выбора стека.

Перед подключением: проверить SKILL.md, supporting files, скрипты, hooks, сетевые обращения, MCP, лицензию, права и совместимость; зафиксировать полный commit SHA, путь, лицензию, дату аудита и решение владельца. Не запускать сторонние команды при аудите.

Проверенные repo-local skills для поддерживающих сред размещаются в .agents/skills/. Запись в реестре не означает установку.
