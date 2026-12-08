# Кандидаты Skills / workflow — 2026-12-08

Предварительная разведка: метаданные GitHub и выборочное чтение README/SKILL.md. Это не полный аудит, не гарантия безопасности или совместимости, не разрешение на установку. Stars — снимок, не метрика качества.

| Репозиторий | Stars | Роль / оценка |
|---|---:|---|
| https://github.com/obra/superpowers | 334620 | Основной workflow, подключён в ChatGPT; не дублировать |
| https://github.com/mattpocock/skills | 342307 | handoff, triage, architecture; handoff прочитан, временный локальный файл не решает межагентную Git-синхронизацию, адаптировать принцип |
| https://github.com/github/spec-kit | 154433 | Спецификации, шаблоны, workflow; потенциально пересекается с Superpowers |
| https://github.com/Fission-AI/OpenSpec | 76651 | Управление изменениями спецификаций, компактный цикл proposal/spec/design/tasks; кандидат на сравнение |
| https://github.com/addyosmani/agent-skills | 123395 | инженерное качество, API, accessibility, performance, review; выбирать пробелы, не ставить всё |
| https://github.com/OthmanAdi/planning-with-files | 28425 | план/находки/прогресс, восстановление после очистки контекста; проверить DeepSeek Harness, Codex и hooks; не решает общие Git-гонки сам по себе |
| https://github.com/anthropics/skills | 205650 | каталог навыков, skill-creator и web testing; лицензии по отдельным skills |
| https://github.com/github/awesome-copilot | 41926 | каталог инструкций, skills и агентов; выборочная проверка |
| https://github.com/gamedev-skills/awesome-gamedev-agent-skills | 13861 | профильная библиотека и router, заявленные 79 навыков и проверки на движках; после выбора стека, не устанавливать целиком |
| https://github.com/github/gh-aw | 5805 | AI-автоматизация GitHub Actions: сводки, triage, review. Позднее; проверить разрешения, стоимость, актуальные security advisories |
| https://github.com/agentsmd/agents.md | 25913 | стандарт входного документа агента, уже используем |
| https://github.com/gsd-build/get-shit-done | 64070 | исторически популярный контекст/workflow; README сообщает перенос в https://github.com/open-gsd/gsd-core, не устанавливать из устаревшего repo |

Приоритет аудита: planning-with-files и Matt Pocock handoff/triage; затем сравнить OpenSpec и Spec Kit как возможный слой specs (выбрать максимум один при доказанной необходимости). Для каждого: точный SHA, лицензия, все релевантные инструкции/скрипты/hooks, права/сеть, совместимость среды, тест на синтетической задаче и критерий пользы. Не копировать большие наборы автоматически. Game Designer уже проверен отдельно в PR #2. Не утверждать, что репозитории установлены или проверены полностью.

## Независимое ревью DSH — решение для пилота
Подробные версии, зависимости и ограничения: [Issue #5, §4](https://github.com/JulliWan/cozy-life-rpg/issues/5#issuecomment-7510031589). DSH сообщил проверку четырёх исходников без запуска; короткие SHA — из его отчёта, не lock для установки.
- planning-with-files (99bab1f3, MIT): Markdown и hooks, task_plan/findings/progress. Нативный dsh-planning-with-files@1.0.4 найден; peer 0.1.5-rc.2 || 0.2.0-rc, semver DSH не подтверждён. Не ставить; контекст одного агента, не общая координация.
- Matt Pocock (b2fb4415, MIT): handoff пишет в локальный temp, triage требует конфиг. Переиспользовать принцип давности и suggested skills, не устанавливать.
- Spec Kit (09a20b19, MIT; Python/uv): отложить, пересечение с Superpowers.
- OpenSpec (7413e41a, MIT; npm/Node): кандидат после появления кода; не вместе со Spec Kit без необходимости.
- gh-aw (97760017, MIT; Actions, токены): инструмент автоматизации, не skill; отложить до решения прав, квоты и security review.
- GSD: старый repo архивный, новый open-gsd/gsd-core; не ставить сейчас.
Решение: на пилоте никаких новых внешних установок; проверить repo-local discovery Game Designer отдельно. Полный аудит и фиксация полного SHA перед будущим подключением обязательны.
