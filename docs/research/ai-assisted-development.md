# Организация AI-assisted разработки нашей уютной кооперативной RPG

## Что я выяснил про Skills, Codex, ChatGPT и DSH

Да — идея сразу построить проект так, чтобы **GitHub был общей памятью проекта, а разные AI-агенты работали через один репозиторий**, технически здравая. Но есть важное уточнение: `skills`, плагины, MCP и `AGENTS.md` — это не одно и то же.

**Agent Skill** — это каталог с обязательным `SKILL.md`, где лежат метаданные и инструкции; рядом могут находиться `references/`, `scripts/`, `assets/` и другие ресурсы. Открытая спецификация требует как минимум `name` и `description` в YAML-frontmatter. Модель сначала видит только метаданные, а полный `SKILL.md` загружается лишь когда задача соответствует описанию — это и есть progressive disclosure. citeturn433500search7turn597238search1

В актуальном Codex repo-local skills располагаются в `.agents/skills/`, пользовательские — в `~/.agents/skills/`. OpenAI прямо показывает установку skills через `gh skill install` и поддерживает portable Agent Skills format. citeturn543775search0turn543775search8

`AGENTS.md` имеет другую задачу: это **постоянные правила конкретного репозитория** — архитектурные ограничения, команды тестирования, где искать документацию, что агенту разрешено и запрещено. Codex автоматически ищет такие файлы от корня репозитория к текущей директории и применяет более локальные инструкции поверх общих. citeturn107281search0turn543775search1

Плагины ChatGPT/Codex могут объединять skills, подключённые приложения и MCP-инструменты. MCP при этом предоставляет способности и доступ к внешним системам, а skill объясняет агенту **как пользоваться этими способностями для конкретного workflow**. Установка плагина не обходит права GitHub или других сервисов. citeturn107281search2turn107281search5

И ещё важное ограничение нашей текущей сессии: **у меня сейчас нет подключённого GitHub-инструмента с правом записи и нет DSH-инструмента**, поэтому я не могу отсюда честно создать репозиторий, ветку, установить skill или послать задачу DSH. GitHub-подключение обычного ChatGPT в официальной интеграции предназначено для чтения и анализа; прямые изменения репозитория выполняются через Codex. citeturn605700search0

С DSH я специально не стал предполагать, что именно ты имел в виду. Поиск показывает существующий **DeepSeek Harness (`dsh`)** — официальный open-source agent harness DeepSeek, сейчас находящийся в public/developer preview и умеющий работать с кодом, инструментами и плагинами. Есть также несколько независимых coding-обвязок вокруг него. Но пока ты не подтвердил, что под DSH подразумевал именно DeepSeek Harness, я буду считать это **возможным совпадением, а не фактом**. citeturn317006search1turn317006search3

## Как я предлагаю устроить GitHub

Для этой игры я рекомендую **отдельный приватный репозиторий**, а не ветку существующего проекта.

Отдельная ветка кажется проще только в первый день. Потом у игры появятся собственные issues, CI, assets, документация, release history, agent instructions, skills и доступы. В отдельном репозитории можно дать Codex и DSH доступ только к игре, не открывая им другие проекты. GitHub позволяет ограничивать доступ приложений конкретными репозиториями, а защищённые ветки могут требовать PR, проверки и успешный CI перед merge. citeturn605700search0turn107281search8

Я бы не создавал длинноживущую ветку `develop`. Для команды из **тебя + двух AI-агентов** она добавляет лишнее место для конфликтов.

Рабочая схема должна быть очень простой:

```text
main
  ↑
  ├── codex/issue-012-first-playable
  ├── dsh/issue-014-save-system
  └── kirill/issue-018-visual-direction
```

`main` — всегда рабочее состояние проекта.

Каждая задача начинается с GitHub Issue. Агент получает отдельную короткоживущую ветку. После работы создаётся Pull Request. Второй агент при необходимости делает review. **Merge делаешь ты либо агент только после твоего явного разрешения.**

GitHub branch protection может запретить прямой push в `main`, потребовать PR, review и status checks; `CODEOWNERS` позволяет автоматически назначать владельца на review. citeturn107281search7turn107281search10

Для двух агентов я бы применил правило:

```text
Codex написал код → DSH может его проверить.
DSH написал код → Codex может его проверить.
Автор PR не является единственным проверяющим собственного PR.
Кирилл принимает продуктовые и визуальные решения.
```

Не потому, что одному агенту нельзя доверять, а потому, что независимый контекст часто обнаруживает ложные предположения автора.

## Какую память проекта хранить в репозитории

Предыдущее исследование правильно разделило путь проекта на **Vision → core loop → prototype/first playable → technical skeleton → vertical slice → production**. Этот порядок я бы сохранил и не позволял coding-агентам преждевременно строить сложную архитектуру. fileciteturn0file0

На старте я бы создал только такой каркас:

```text
/
├── README.md
├── AGENTS.md
│
├── docs/
│   ├── vision.md
│   ├── design-pillars.md
│   ├── core-loop.md
│   ├── roadmap.md
│   ├── architecture.md
│   │
│   ├── decisions/
│   │   └── README.md
│   │
│   └── playtests/
│       └── README.md
│
├── .github/
│   ├── ISSUE_TEMPLATE/
│   │   └── agent-task.md
│   └── pull_request_template.md
│
└── .agents/
    └── skills/
```

Причём `architecture.md` сначала почти пустой. Мы **не выбираем Godot, PWA или другой runtime заранее** только ради того, чтобы было что туда написать.

`vision.md` отвечает «какое переживание мы создаём».

`design-pillars.md` — какие принципы нельзя случайно потерять.

`core-loop.md` — какую игровую гипотезу сейчас проверяем.

`roadmap.md` — текущая стадия, не календарь на год.

`decisions/` — короткие ADR/decision records.

Например:

```text
ADR-0003-no-streaks.md

Status: accepted

Decision:
В первом playable нет streak и наказания за пропуски.

Why:
Игра должна поддерживать жизнь, а не создавать долг.

Revisit when:
После первого двухнедельного playtest.
```

Это особенно полезно при работе с агентами: OpenAI рекомендует держать `AGENTS.md` коротким и ссылаться на проектные документы только когда они действительно относятся к задаче, а не заставлять модель перечитывать весь репозиторий перед каждым исправлением. citeturn107281search1

### Шаблон задачи для агента

Каждый Issue я бы формулировал примерно так:

```text
Goal
Игрок завершает одно реальное приключение и видит след этого события в комнате.

Why
Проверяем core-loop: real action → world change.

Scope
Только один Adventure.
Только local persistence.
Без аккаунтов.
Без XP.
Без backend.

Acceptance criteria
- пользователь проходит loop без developer tools;
- состояние сохраняется после перезапуска;
- существует automated check для persistence;
- manual playtest steps описаны в PR.

Do not
- добавлять progression system;
- менять выбранный visual direction;
- подключать networking;
- рефакторить несвязанные части проекта.
```

Вот это намного ценнее, чем огромный prompt «сделай нам RPG».

## Какие Skills реально стоит взять

Я просмотрел публичные Agent Skills и **не предлагаю устанавливать десятки штук**. OpenAI сейчас отдельно предупреждает, что слишком большое количество skills раздувает контекст и может ухудшать routing; skills рекомендуют делать узкими и использовать только для повторяющихся workflows. citeturn107281search1turn543775search4

Для старта я вижу всего несколько кандидатов:

| Skill | Сейчас | Почему |
|---|---|---|
| **Setcode `game-designer`** | **Да, кандидат №1** | Engine-neutral, Vision/GDD/core loop/playtest, не навязывает движок |
| **mblode `planning` + `tidy`** | **Да, после аудита** | Планирование implementation-задач и независимый review diff/PR |
| **mblode `ui-design`** | Только если выберем web/PWA | Ориентирован на React/Next/Tailwind |
| **Setcode `godot-gamedev`** | Только если выберем Godot | Специально требует сначала определить существующую версию и архитектуру |
| **fernforest `agent-skill-godot`** | Пока **нет** | Полезный, но завязан на дополнительные MCP и содержит жёсткие предположения о версии/пути |

### Game design

[setcodes/gamedev-skills](https://github.com/setcodes/gamedev-skills) содержит независимый `skills/game-designer/SKILL.md`, лицензия MIT, версия skill `1.0.0`. Он специально разделяет engine-neutral дизайн и engine implementation и говорит не навязывать движок — это очень хорошо совпадает с нашей методологией. В репозитории отдельно есть `godot-gamedev`, но его можно подключить позже. citeturn784799search3turn784799search4

Точный путь:

```text
skills/game-designer/SKILL.md
```

Для Codex после проверки его можно разместить repo-local:

```text
.agents/skills/game-designer/SKILL.md
```

OpenAI документирует `.agents/skills/` как project scope для Codex. citeturn543775search0

### Planning, UI и review

[mblode/agent-skills](https://github.com/mblode/agent-skills) — MIT-репозиторий с активной историей изменений; на момент проверки GitHub показывал сотни commits. Среди skills есть `planning`, `tidy`, `product-design`, `ui-design`, `ui-verification`, `agents-md`. Сам репозиторий публикует установку для Codex и Claude Code через Skills CLI. citeturn433500search3turn433500search4

Для нас я бы **не ставил весь пакет**, а взял максимум:

```text
skills/planning/
skills/tidy/
```

И только при выборе PWA:

```text
skills/ui-design/
skills/ui-verification/
```

Причина проста: `ui-design` прямо ориентирован на React/Next/Tailwind, поэтому подключать его к потенциальному Godot-проекту сейчас было бы ошибкой. citeturn597238search5

### Godot

[setcodes/gamedev-skills → `godot-gamedev`](https://github.com/setcodes/gamedev-skills/tree/main/skills/godot-gamedev) выглядит сейчас аккуратнее для нашего потенциального Godot-пути: skill не предполагает конкретную версию, требует проверить `project.godot`, реальные файлы и установленный движок и запрещает молча обновлять engine version. Лицензия MIT. citeturn784799search5

[fernforestgames/agent-skill-godot](https://github.com/fernforestgames/agent-skill-godot) тоже реальный MIT-проект и имеет полезные проверки GDScript, но его `SKILL.md` требует отдельные `godot-docs` и `godot-editor` MCP, содержит пути вида `.claude/skills/...` и в просмотренной версии ориентируется на Godot 4.5. Это хороший пример того, почему **нельзя слепо устанавливать GitHub skill только потому, что название подходит**. citeturn433500search0turn433500search2

Есть и `danicat/skills` с Apache-2.0 `game-design`, недавно обновлявшийся и предназначенный для 2D design/GDD. Но значительная часть его companion workflow ориентирована на Ebitengine/Go, поэтому для нашего engine-neutral старта Setcode подходит лучше. citeturn784799search0turn784799search1

## Как безопасно подключать сторонние Skills

Вот здесь я бы был довольно консервативен.

Skill — это не просто справочная статья. Он может содержать инструкции агенту запускать `scripts/`, обращаться к MCP-серверам или выполнять shell-команды. Официальная спецификация прямо допускает executable code в skill-пакете, а OpenAI рекомендует проверять сам skill и supporting files **до** предоставления их агенту. citeturn433500search7turn107281search4

Для каждого внешнего skill я предлагаю один и тот же процесс:

```text
1. Открыть SKILL.md.
2. Проверить references/.
3. Проверить scripts/.
4. Проверить hooks/.
5. Проверить MCP dependencies.
6. Проверить license.
7. Проверить git history и свежесть.
8. Найти команды curl/wget/npm/pip/bash и сетевые обращения.
9. Проверить, не просит ли skill читать ~/.ssh, ~/.env, credentials,
   браузерные данные или другие репозитории.
10. Зафиксировать конкретный commit SHA.
11. Только после этого подключать.
```

**Никогда не устанавливать прямо с `main` как бесконечно обновляемую доверенную инструкцию.**

Для нашего проекта я бы завёл:

```text
docs/skills-lock.md
```

Например:

```text
game-designer
source: https://github.com/setcodes/gamedev-skills
path: skills/game-designer
revision: <full commit SHA>
license: MIT
audited: 2026-12-08
scripts: none / reviewed
approved-by: Kirill
```

Если мы захотим vendor-копию skill прямо в проекте, помещаем **проверенную конкретную ревизию** в `.agents/skills/` и сохраняем источник + SHA + лицензию.

Для GitHub Actions похожий принцип: `GITHUB_TOKEN` должен иметь минимально необходимые permissions; GitHub отдельно предупреждает о рисках workflows из PR и позволяет оставить токен read-only и требовать approval для внешних workflow runs. citeturn107281search9

То же относится к MCP. OpenAI прямо предупреждает, что подключение непроверенного MCP-сервера увеличивает риск prompt injection и что пользователь/администратор отвечает за проверку стороннего сервера. citeturn107281search6

Поэтому **никаких MCP-серверов с GitHub write + shell + filesystem full access «на всякий случай»**.

## Как разделить работу между мной, Codex и DSH

Я вижу здесь не трёх одинаковых программистов, а разные роли.

**Я в этом диалоге** держу продуктовую память: зачем существует игра, ощущения, игровой дизайн, архитектурные решения, декомпозицию, research, acceptance criteria и анализ результатов playtest. Я могу проектировать файлы, код и задачи, но в текущей сессии не имею GitHub write-доступа.

**Codex** после подключения GitHub разумно использовать как основного implementation agent. Codex официально умеет работать с репозиторием в sandbox, выполнять coding tasks и тесты и предлагать PR; `AGENTS.md` предназначен именно для передачи ему project-specific инструкций. citeturn107281search0turn605700search1

**DSH** я бы пока определил как второй coding/review agent, но только после подтверждения его личности и способов подключения. Если это действительно DeepSeek Harness, официальный проект заявляет coding, file operations, commands, tools и composable plugins, но сейчас он находится в preview, поэтому я бы не делал его единственной критической частью workflow. citeturn317006search1

Передача между агентами идёт **не через копирование чатов**, а через GitHub:

```text
Issue
↓
Acceptance criteria
↓
agent branch
↓
commits
↓
Pull Request
↓
CI
↓
review второго агента
↓
решение Кирилла
↓
main
```

Если Codex упёрся в задачу, мы не пишем DSH: «продолжи то, что делал Codex».

Мы передаём:

```text
Issue #27
PR #31
failed tests
current diff
acceptance criteria
known constraints
```

Так DSH получает **воспроизводимый контекст**, а не пересказ чужой беседы.

Это принципиально уменьшает потерю контекста.

## Минимальная конфигурация, с которой я бы действительно начал

Я бы пока вообще не строил огромную AI-инфраструктуру.

Наша первая версия процесса:

1. **Новый приватный GitHub repo.**
2. `main` защищён от прямых push.
3. `AGENTS.md`.
4. `docs/vision.md`.
5. `docs/design-pillars.md`.
6. `docs/core-loop.md`.
7. `docs/decisions/`.
8. Issue template с acceptance criteria.
9. Codex получает repo access.
10. Один проверенный engine-neutral skill — **`game-designer`**.
11. Возможно `planning` и `tidy` после ручного аудита.
12. DSH подключаем **после подтверждения, какой именно DSH у тебя**.
13. Godot/web-specific skills — только после выбора первого playable stack.

Я сознательно **не рекомендую сейчас Godot MCP, Supabase MCP, десятки skills, автоматические agent swarms, auto-merge и автономные CI fixes**. Все эти вещи существуют, но пока они будут создавать инфраструктуру быстрее, чем мы создаём игру.

Самое интересное здесь другое.

У нас может появиться настоящий **операционный центр проекта**, где GitHub — долговременная память, я — геймдизайн/архитектура/продюсирование, Codex — основной разработчик, DSH — второй разработчик и независимый проверяющий, а ты — **creative director и владелец продукта**.

И первая работа в этом репозитории будет не «создать player controller».

Она будет:

```text
Milestone: Prototype 0

Issue #1
Зафиксировать Game Vision.

Issue #2
Зафиксировать Design Pillars.

Issue #3
Определить одну гипотезу Core Loop.

Issue #4
Сделать самый дешёвый playable experiment.

Issue #5
Сыграть вдвоём с Юлианой.

Issue #6
Записать результаты playtest.

Gate:
если хочется снова открыть наш мир —
переходим к First Playable.
```

Это одновременно и профессиональная разработка игры, и достаточно лёгкий процесс, чтобы нам самим не надоело управлять разработкой раньше, чем появится сама игра.
