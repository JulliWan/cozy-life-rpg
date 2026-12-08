# commands.md — проверенные команды протокола v0.2

Назначение: превратить правила [shift-handoff.md](shift-handoff.md) в команды, которые можно скопировать. Ничего не устанавливает и не меняет настройки; **единственное исключение** из «только чтение» — `git fetch`, он обновляет локальные remote-tracking refs (это и есть его назначение, раздел 1).

Пометки: **✅** — выполнено на этом репозитории 2026-12-08 (приведён фактический результат), **⚠️** — шаблон, не запускался, **🐛** — проверенная ловушка Windows.

```powershell
$R    = 'JulliWan/cozy-life-rpg'
$repo = '.'                        # путь к локальному клону
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)   # иначе кириллица из gh ломается
```

## 1. Актуальные refs

```powershell
git -C $repo fetch origin --prune                          # ✅ меняет только локальные refs, remote не трогает
git -C $repo rev-parse origin/main                         # ✅ 615bf8ace4fe…
gh api "repos/$R/git/ref/heads/main" --jq .object.sha      # ✅ то же значение из API
gh pr list --repo $R --state open --json number,title,headRefName,baseRefName,updatedAt
```

Значения из `fetch` и из API должны совпасть; расхождение означает, что вы читаете разные моменты времени.

## 2. Чтение документа по ревизии: содержимое и blob SHA из одного ответа

Требование протокола — фиксировать blob SHA **того же ответа**, из которого читался текст.

**API — один запрос, sha и текст вместе:**

```powershell
$path = 'docs/workflow/shift-handoff.md'; $sha = '1717f823535cfa789e2735ebaabd60e31731b513'
$j = gh api "repos/$R/contents/$path?ref=$sha" | ConvertFrom-Json
$j.sha                                                                   # ✅ b16cb7ec365b…
[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String(($j.content -replace "`n","")))   # ✅ «# Shift & Handoff v0.2»
```

**Git — тоже один источник (локальный object store), два вызова:**

```powershell
git -C $repo rev-parse "${sha}:$path"   # ✅ blob SHA
git -C $repo show    "${sha}:$path"     # ✅ тот же текст
```

В запись идёт строка `path@commit/blob`, например `docs/workflow/shift-handoff.md@1717f82…/b16cb7ec…`.

🐛 `"${sha}:path"` — фигурные скобки обязательны: `"$sha:docs"` PowerShell читает как переменную с областью видимости.
🐛 `--jq` с пробелами или вложенными кавычками ломает передачу аргументов. Либо фильтр без пробелов (`--jq .sha`, `--jq '.content|@base64d'`), либо разбор через `ConvertFrom-Json`, как выше.

## 3. Что реально изменилось, включая удаления

```powershell
$base = '615bf8ace4fe33be96e6af1bb8501d05614cd663'; $head = '1717f823535cfa789e2735ebaabd60e31731b513'
git -C $repo diff --stat "$base..$head"
git -C $repo log --diff-filter=D --name-only --format='-- %h %s' "$base..$head"   # ✅ нашёл удаление docs/workflow/STATUS.md
```

Разница принципиальная: `git diff --diff-filter=D` показывает только удаления, видимые **в итоговом diff** (файл, добавленный и удалённый внутри ветки, там не появится), а `git log --diff-filter=D` — все удаления в истории диапазона.

Для записи об удалении нужен blob на момент **до** удаления, то есть у родителя удаляющего коммита:

```powershell
$del = '1717f823535cfa789e2735ebaabd60e31731b513'          # коммит, который удалил файл
git -C $repo rev-parse "${del}^:docs/workflow/STATUS.md"   # ✅ fb0383bada4d…
```

В PR пишется `deleted: docs/workflow/STATUS.md@fb0383bada4d…` (путь + blob родителя), а не «файлов не менял».

🐛 `git rev-parse` на отсутствующем пути печатает сам аргумент в stdout и возвращает 128 — проверяйте код:
```powershell
git -C $repo cat-file -e "${del}^:docs/workflow/STATUS.md" 2>$null; if ($LASTEXITCODE -ne 0) { 'нет такого пути в ревизии' }
```

## 4. Открытые задачи и claims

Диагностическая выборка (быстро, но неполно) — только один маркер и первые 100 комментариев:

```powershell
(gh api "repos/$R/issues/comments?per_page=100" | ConvertFrom-Json) | Where-Object { $_.body -match '\[dsh/' } |
  ForEach-Object { "{0}`t{1}" -f $_.created_at, $_.html_url }
```

Полная выборка: все открытые задачи, все агенты, все маркеры с учётом `RELEASE`/`ACK`:

```powershell
$all = gh api --paginate "repos/$R/issues?state=open&per_page=100" | ConvertFrom-Json
$issues = $all | Where-Object { -not $_.pull_request }        # ✅ 4 задачи, 4 PR (endpoint отдаёт и PR — их надо отфильтровать)
foreach ($i in $issues) {
  $cs = gh api --paginate "repos/$R/issues/$($i.number)/comments?per_page=100" | ConvertFrom-Json
  $claims = @($cs | Where-Object { $_.body -match '^\[[a-z0-9.-]+/' })   # ✅ #5:2, #6:2, #8:3, #9:0
  "$($i.number): claims=$($claims.Count)"
}
```

Порядок определяют поля из того же ответа: `created_at` (серверное время) и `id` (разрешает совпадение в одну секунду). Прочитанная заявка считается действующей, пока нет `RELEASE` или передачи с `ACK` от нового владельца.

Пересечение по путям — точная семантика git, а не `-like`:

```powershell
git -C $repo diff --name-only "origin/main...$head" -- ':(glob)docs/workflow/**'   # ✅ 3 файла
git -C $repo diff --name-only "origin/main...$head" -- ':(glob).github/**'         # ✅ 2 файла
```

🐛 `-like` из PowerShell — не git-glob (разные правила для `*`, `**`, `?`, `.`). Для **диагностики** он годится, для **решения** о пересечении — только `:(glob)` pathspec.

## 5. Сверка PR

```powershell
gh pr view 4 --repo $R --json baseRefOid,headRefOid,mergeable --jq '[.baseRefOid,.headRefOid,.mergeable]|@tsv'   # ✅ base… head… MERGEABLE
gh pr view 4 --repo $R --json files --jq '.files|length'                                                          # ✅ 6
gh pr view 4 --repo $R --json commits --jq '.commits|length'                                                      # ✅ 3
```

`mergeable: UNKNOWN` — GitHub ещё считает; повторить через несколько секунд, не принимать за «конфликтов нет».

## 6. Merge-гейт: проверяется предсказанное дерево, а не голова ветки

При ревью записать три значения:

```powershell
$reviewed_base = '615bf8ace4fe33be96e6af1bb8501d05614cd663'
$reviewed_head = '1717f823535cfa789e2735ebaabd60e31731b513'
$reviewed_tree = git -C $repo merge-tree --write-tree $reviewed_base $reviewed_head    # ✅ 5c14cc03fd50…, exit=0
```

Непосредственно перед merge — пересчитать на **live** значениях, а не сравнивать голову с головой:

```powershell
$live_base = gh api "repos/$R/git/ref/heads/main" --jq .object.sha                          # ✅
$live_head = gh pr view 7 --repo $R --json headRefOid --jq .headRefOid                      # ✅
$pred = git -C $repo merge-tree --write-tree $live_base $live_head
if ($LASTEXITCODE -ne 0) { 'КОНФЛИКТ: merge не проверен, останавливаемся' } else {
  if ($pred -eq $reviewed_tree) { 'на main попадёт ровно проверенное дерево' } else { 'комбинация изменилась — нужны повторные проверки' }
}
```

🐛 `merge-tree --write-tree` печатает OID дерева **и при конфликте**: на конфликтных ветках exit=1, а в stdout всё равно уходит дерево (`✅ проверено на синтетической паре веток: exit=1, три stage-записи 1/2/3`). Без проверки кода возврата легко сравнить конфликтное дерево с ожидаемым.

После merge (⚠️ шаблон, не запускался):

```powershell
# $merge — SHA коммита на main после интеграции
# gh api "repos/$R/commits/$merge" --jq '[.tree.sha,(.parents|length),(.parents|map(.sha)|join(","))]|@tsv'
```

Ожидания зависят от способа интеграции:

| Способ | ожидаемые parents | что сверять |
|---|---|---|
| squash | **1** (= `reviewed_base`) | `.tree.sha` == `$pred` |
| merge commit | **2** (= `reviewed_base`, `reviewed_head`) | `.tree.sha` == `$pred` |
| rebase | линейка поверх base | `.tree.sha` == `$pred`; head-SHA не сохраняется |

Совпадение дерева означает «на `main` попало проверенное содержимое». Оно **не** означает атомарности: между проверкой и merge возможен чужой push, поэтому сверка выполняется непосредственно перед merge и повторяется после, а `--match-head-commit` защищает только head.

## 7. Атрибуция: трейлер у каждого коммита

```powershell
foreach ($c in git -C $repo log --format='%H' "$reviewed_base..$reviewed_head") {
  $t = @(git -C $repo log -1 --format=%B $c | Select-String -Pattern '^Agent: ').Count
  "{0} trailer={1}" -f $c.Substring(0,8), $t      # ✅ 1717f823 trailer=1 · 918a8aca trailer=0 · a1794e7d trailer=0
}
```

Считать надо по коммитам: суммарное число совпадений скрывает коммиты без трейлера.

Добавление (⚠️ переписывает свой коммит; только до push): `git -C $repo commit --amend -m "…" -m "Agent: <agent/session>"`.

## 8. Что **не** запускалось и что изменилось в условиях

- `gh pr merge`, `git revert`, post-merge сверка, включение защиты ветки — шаблоны, не выполнялись.
- **Статус защиты изменился после перевода репозитория в public** (перепроверено 2026-12-08):
  ```powershell
  gh api "repos/$R/rulesets"                    # ✅ [] — rulesets читаются, ни одного не настроено
  gh api "repos/$R/branches/main/protection"    # ✅ 404 "Branch not protected"
  ```
  То есть ограничение тарифа снято: защита `main` **доступна и не включена**. Прежняя формулировка «недоступно на тарифе» устарела; корректно — «технической защиты нет, потому что она не включена».

## 9. Чек-лист

| Когда | Разделы |
|---|---|
| перед работой | 1 → 2 (blob SHA читаемых документов) → 4 (claims, пересечения) |
| перед записью | 1 → проверить, что читаемые документы не изменились |
| перед ревью | 5 → 3 (diff и удаления) → 7 (трейлеры по коммитам) |
| перед merge | 6 (live base/head → пересчёт дерева → exit code) |
| после merge | 6 (parents + дерево + фактический `main`) |
| в HANDOFF | SHA из 1 и 2, ссылки на commits/PR, фактические проверки из 3/5/6/7, что **не** запускалось |

## 10. Ограничения

- Все ✅ проверены на одном репозитории в Windows PowerShell 5.1 с `gh` и `git` 2.56 в PATH; на другой ОС часть ловушек исчезает, часть меняется.
- Не проверялись: `gh pr merge`, revert, post-merge сверка после squash и merge commit, поведение `mergeable` при конкурентных пушах, работа при read-only токене.
- `merge-tree --write-tree` проверен и на бесконфликтной паре (`5c14cc03…`, exit 0), и на конфликтной (exit 1) — но только на git 2.56.
- Файл не добавляет прав и не заменяет защиту ветки: правила остаются advisory, пока владелец не включит технические ограничения.
