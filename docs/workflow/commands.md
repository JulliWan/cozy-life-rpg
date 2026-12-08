# commands.md — проверенные команды протокола v0.2

Назначение: превратить правила [shift-handoff.md](shift-handoff.md) в команды, которые можно скопировать. Ничего не устанавливает, не меняет настройки и не пишет в чужие ветки: все команды ниже — чтение и вывод.

Пометки: **✅** — выполнено на этом репозитории 2026-12-08 (приведён фактический результат), **⚠️** — шаблон, не запускался (разрушающее или требующее прав действие), **🐛** — известная ловушка Windows.

Переменные для всех примеров:

```powershell
$R    = 'JulliWan/cozy-life-rpg'
$repo = '.'                        # путь к локальному клону
```

## 1. Актуальные refs (перед работой и перед каждой записью)

```powershell
git -C $repo fetch origin --prune
git -C $repo rev-parse origin/main                         # ✅ 615bf8ace4fe…
gh api "repos/$R/git/ref/heads/main" --jq .object.sha      # ✅ то же значение из API
gh pr list --repo $R --state open --json number,title,headRefName,baseRefName,updatedAt
```

Правило: значение из `fetch` и из API должно совпасть. Если не совпало — вы читаете разные моменты времени, повторите.

Ветки, которые нельзя трогать (`chatgpt/*`), видны как `headRefName` в списке PR — это дешёвый способ не перепутать свою ветку с чужой.

## 2. Чтение документа по ревизии: содержимое и blob SHA из одного источника

Требование протокола — фиксировать blob SHA **того же ответа**, из которого читался текст, а не отдельный запрос к «плавающей» ветке.

**Git (офлайн, по уже скачанному репозиторию):**

```powershell
git -C $repo rev-parse "${head}:docs/workflow/shift-handoff.md"   # ✅ b16cb7ec365b…
git -C $repo show    "${head}:docs/workflow/shift-handoff.md"     # ✅ тот же текст
```

**API (без клона, один ответ = sha + текст):**

```powershell
gh api "repos/$R/contents/docs/workflow/shift-handoff.md?ref=$head" --jq .sha
gh api "repos/$R/contents/docs/workflow/shift-handoff.md?ref=$head" --jq '.content|@base64d'
```

✅ Оба варианта дали один и тот же blob (`b16cb7ec…`). В запись START/HANDOFF идёт строка вида `docs/workflow/shift-handoff.md@1717f82…/b16cb7ec…`.

🐛 `"${head}:path"` — фигурные скобки обязательны: PowerShell читает `"$head:docs"` как переменную с областью видимости `$head:docs` и подставляет пустоту.
🐛 `--jq` с пробелами или вложенными кавычками ломается на разборе аргументов (`failed to parse jq expression`, или `gh` получает несколько аргументов). Безопасно: `--jq .sha`, `--jq '.content|@base64d'` (без пробелов), либо парсить JSON средствами PowerShell (раздел 4).
🐛 Кириллица из `gh` приходит в консольной кодировке; перед чтением:
```powershell
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
```

## 3. Что реально изменилось, включая удаления

```powershell
$base = '615bf8ace4fe33be96e6af1bb8501d05614cd663'
$head = '1717f823535cfa789e2735ebaabd60e31731b513'
git -C $repo diff --stat "$base..$head"
git -C $repo log --diff-filter=D --name-only --format='-- %h %s' "$base..$head"   # ✅ нашёл удаление docs/workflow/STATUS.md
```

✅ `git log --diff-filter=D` нашёл файл, который был добавлен и удалён внутри одной ветки. `git diff --diff-filter=D` его **не** показывает: в итоговом diff между `main` и веткой файла просто нет. Отсюда требование протокола: в PR указывать удаления отдельной строкой.

Для удалённого файла blob SHA берётся у родителя удаления:

```powershell
git -C $repo rev-parse "${head}^:docs/workflow/STATUS.md"   # ✅ fb0383bada4d… (blob на момент до удаления)
```

🐛 `git rev-parse` на несуществующем пути печатает **сам аргумент** в stdout и падает с кодом 128. Всегда проверяйте `$LASTEXITCODE` (или `git cat-file -e`), иначе в документ попадёт выдуманный SHA:
```powershell
git -C $repo cat-file -e "${head}:docs/workflow/STATUS.md" 2>$null; if ($LASTEXITCODE -ne 0) { 'нет такого пути в ревизии' }
```

## 4. Открытые задачи и claims

```powershell
gh issue list --repo $R --state open --json number,title,updatedAt                        # ✅ вернул #5, #6
(gh api "repos/$R/issues/comments?per_page=100" | ConvertFrom-Json) |
  Where-Object { $_.body -match '\[dsh/' } |
  ForEach-Object { "{0}`t{1}" -f $_.created_at, $_.html_url }                             # ✅ 3 записи
```

Порядок `created_at` — серверное время GitHub, оно же основание тай-брейка в правиле 3. Свою заявку агент читает **после** публикации: только тогда у неё есть время, с которым можно сравнивать.

Пересечение по путям (заявленный scope против фактического diff):

```powershell
$glob  = @('docs/workflow/*','.github/*')
$files = git -C $repo diff --name-only "origin/main...$head"
foreach ($f in $files) { foreach ($p in $glob) { if ($f -like $p) { "OVERLAP: $f ~ $p" } } }   # ✅ 5 пересечений
```

🐛 `$glob` — массив; сравнение — `-like`, не `-match` (иначе `*` и `.` в шаблонах ведут себя как регэксп).
🐛 `"origin/main...$head"` — три точки и кавычки обязательны: без кавычек PowerShell разбирает `...` как элемент выражения.

## 5. Сверка PR перед ревью и merge

```powershell
gh pr view 4 --repo $R --json baseRefOid,headRefOid,mergeable --jq '[.baseRefOid,.headRefOid,.mergeable]|@tsv'   # ✅ base… head… MERGEABLE
gh pr view 4 --repo $R --json files --jq '.files|length'                                                          # ✅ 6
gh pr view 4 --repo $R --json commits --jq '.commits|length'
```

`mergeable: UNKNOWN` — GitHub ещё считает; повторить через несколько секунд, не принимать за «конфликтов нет».

## 6. Merge-гейт: ожидаемое интегрированное дерево

Важно: сравнение merge-результата с деревом **head** корректно только если проверенная комбинация уже включает актуальный base. Универсальная проверка — предсказанное дерево merge, посчитанное без выполнения merge:

```powershell
# при ревью записать:
$reviewed_base = '615bf8ace4fe33be96e6af1bb8501d05614cd663'
$reviewed_head = '1717f823535cfa789e2735ebaabd60e31731b513'
$reviewed_tree = git -C $repo merge-tree --write-tree $reviewed_base $reviewed_head   # ✅ 5c14cc03fd50…

# непосредственно перед merge:
(gh api "repos/$R/git/ref/heads/main" --jq .object.sha) -eq $reviewed_base          # base не сдвинулся
git -C $repo rev-parse "${reviewed_head}^{tree}"                                     # ✅ == $reviewed_tree
```

Смысл: `merge-tree --write-tree` считает дерево, которое получится при слиянии **текущего** base с текущим head. Если оно совпало с деревом, проверенным при ревью, — на `main` попадёт ровно проверенное содержимое, даже когда base ушёл вперёд. Если не совпало — комбинация новая, нужны повторные проверки, а не «мёржим как есть».

`--match-head-commit` защищает head, а не base; защита base — только этой парой проверок.

После merge (⚠️ шаблон, на реальном проекте не запускался):

```powershell
# gh api "repos/$R/git/commits/$merge_sha" --jq '[.tree.sha,(.parents|map(.sha)|join(","))]|@tsv'
# ожидаем: дерево == предсказанное, родители == [reviewed_base, reviewed_head]
```

## 7. Атрибуция: трейлеры

```powershell
git -C $repo log --format=%B "$reviewed_base..$reviewed_head" | Select-String -Pattern '^Agent: ' -AllMatches   # ✅ 1 совпадение
```

Добавление трейлера (⚠️ переписывает свой коммит, выполнять осознанно и до push):

```powershell
git -C $repo commit --amend -m "docs: …" -m "Agent: <agent/session>"
```

🐛 `Select-String` считает совпадения по строкам вывода, а не по коммитам: сравнивайте число коммитов и число трейлеров отдельно.

## 8. Не запускалось (шаблоны)

- **merge через CLI:** `gh pr merge <n> --squash --match-head-commit <head>` — только владелец/интегратор.
- **revert после ошибочного push:** `git revert <sha>` в отдельной ветке + PR; force push запрещён.
- **восстановление удалённой ветки:** только по разрешению владельца; наличие объектов в reflog не обещается.
- **создание/удаление меток и настройка защиты ветки:** не выполнялось; на этом тарифе недоступно (проверено 403).

## 9. Чек-лист из команд

Перед работой: раздел 1 → раздел 2 (blob SHA читаемых документов) → раздел 4 (claims, пересечения).
Перед записью: раздел 1 → раздел 2 (изменилось ли то, что читали).
Перед ревью: раздел 5 → раздел 3 (diff и удаления) → раздел 7 (трейлеры).
Перед merge: раздел 6 (base/head/предсказанное дерево) → после merge — post-merge проверка.
В HANDOFF: SHA из разделов 1 и 2, ссылки на commits/PR, фактические проверки из 3/5/7, что **не** запускалось.

## 10. Ограничения этого файла

- Все ✅ проверены на одном репозитории (`$R`) в Windows PowerShell 5.1 с `gh` и `git` в PATH; на другой ОС и в bash-подобных оболочках часть ловушек исчезает, часть меняется.
- Не проверялись: команды раздела 8, действия после merge, поведение `mergeable` при конкурентных пушах, работа при read-only токене.
- Файл не добавляет прав и не заменяет защиту ветки: правила остаются advisory, пока владелец не включит технические ограничения.
