# marketing-content-workflow

[![CI](https://github.com/KDB1223/marketing-content-workflow/actions/workflows/ci.yml/badge.svg)](https://github.com/KDB1223/marketing-content-workflow/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

**Auditable Brief → extract → generate → risk-check → confirm for Chinese marketing copy, with an offline rubric that is not a conversion rate.**

A local-first Python package and CLI. The Brief is a structured contract (audience, selling points, channel, conversion goal). Each stage writes JSON the next stage is allowed to see. `MockGenerator` keeps demos and CI offline; an OpenAI-compatible client is optional.

中文说明：[README.zh-CN.md](README.zh-CN.md) · 实验手册：[docs/lab-zh.md](docs/lab-zh.md)

## Quickstart

```bash
python3 -m pip install -e ".[dev]"
python3 -m mcw run briefs/sunscreen-xhs.yaml --mock --run-id demo-sunscreen
python3 -m mcw score --fixtures
python3 -m mcw list-versions demo-sunscreen
python3 -m mcw list-briefs
python3 -m mcw list-runs
python3 -m mcw stats
python3 -m mcw failures
python3 -m mcw list-findings
python3 -m mcw list-drafts
python3 -m mcw show
python3 -m mcw facts
python3 -m mcw scores
python3 -m mcw approvals
python3 -m mcw prompts
python3 -m mcw reports
```

No API key. A run finishes in seconds and writes `.mcw/runs/demo-sunscreen/`:

```text
run_id: demo-sunscreen
version: v1
backend: mock
brief: 夏季防晒乳小红书种草 (sunscreen-xhs)
approval: pending
A | 痛点切入 | chars 144 | overall 100 | high 0
B | 卖点清单 | chars 131 | overall 100 | high 0
C | 场景故事 | chars 149 | overall 100 | high 0
best: v1-a
```

The number is an offline content score: consistency with the Brief, channel shape, compliance risk, and readability. A business conversion rate still comes from a live experiment. Every score file carries the same boundary:

> 离线内容分只评估文案与 Brief 的一致性、渠道形态、合规风险和可读性。它不是真实投放转化率，也不能代替 A/B 实验或业务结果。

## Workflow

```mermaid
flowchart LR
  B[Brief YAML / JSON] --> E[extract 事实清单]
  E --> G[generate 文案变体]
  G --> R[risk_check 合规清单]
  R --> C[confirm 人工确认 JSON]
  C --> A[".mcw/runs/run_id/"]
  A --> S[score 离线量表]
  S --> V[compare 版本对照]
```

| Stage | What it may use | Artifact |
| --- | --- | --- |
| extract | The Brief only. Deterministic projection, no model. | `extracted.json` |
| generate | The fact sheet and the recorded prompt template. | `drafts.json`, `prompts.json` |
| risk_check | Draft text plus fact sheet. Fixed rules. | `checklist.json` |
| confirm | A reviewer JSON file, or a pending stub. | `approval.json` |
| score | Same inputs as the checklist. Pure function. | `scores.json`, `report.md` |

Re-running `mcw score --run <id>` recomputes the rubric from the saved draft. A mismatch exits 1, so a silent edit to the score file does not pass CI.

`examples/iterate.sh` appends v2 with a reviewer comment and writes `compare-v1-v2.md`. The diff is a content-score delta. It is not lift.

## Offline rubric

Weights: 卖点准确 0.35, 渠道适配 0.25, 合规 0.25, 可读性 0.15. `mcw score --fixtures` replays eight frozen drafts. The recorded totals are:

| Fixture | 卖点准确 | 渠道适配 | 合规 | 可读性 | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| clean-xiaohongshu | 100 | 100 | 100 | 100 | 100 |
| absolute-claim | 100 | 100 | 75 | 100 | 94 |
| missing-disclaimer | 100 | 100 | 75 | 100 | 94 |
| official-slang | 100 | 80 | 100 | 100 | 95 |
| partial-selling-point | 33 | 100 | 100 | 100 | 77 |
| missed-selling-points | 0 | 100 | 100 | 100 | 65 |
| dense-sentence | 100 | 100 | 100 | 85 | 98 |
| weibo-missing-hashtag | 100 | 85 | 100 | 100 | 96 |

`absolute-claim` loses 25 compliance points for `全网第一`. `official-slang` loses 20 channel-fit points for `家人们` on an official page. Neither row is a prediction of clicks or approvals. The formula, exceptions (`第一位` is ingredient order, not a superlative), and the split between checklist rules and score dimensions are in [docs/lab-zh.md](docs/lab-zh.md).

## CLI

| Command | Purpose |
| --- | --- |
| `mcw run <brief> --mock` | New run, version `v1` |
| `mcw run <brief> --mock --continue-run <id> --reviewer <name> --comment <text> --approval <file>` | Next version plus a file-based decision |
| `mcw score --fixtures` | Replay the rubric. Exit 1 if a number moved |
| `mcw score --run <id> [--version v1]` | Recompute a saved run |
| `mcw score --brief <file> --draft <file>` | Score one text file |
| `mcw compare <id> --left v1 --right v2` | Side-by-side comments, scores, and a text diff |
| `mcw list-versions <id>` | Version index with reviewer comments |
| `mcw list-runs` | Saved runs: latest version, approval, and the stored offline score |
| `mcw list-briefs [directory]` | Brief files in a directory: channel and constraint counts |
| `mcw stats` | Stored offline scores rolled up by approval, Brief, backend, and channel |
| `mcw failures` | Saved runs that missed full credit, were rejected, or have a stored high-severity finding |
| `mcw list-findings [run]` | Stored checklist findings on every draft, at every severity |
| `mcw list-drafts [run]` | Stored drafts in the selected version, including ones that were not recommended |
| `mcw show [run]` | Stored draft text, dimension scores, findings, and approval |
| `mcw facts [run]` | Stored extract fact sheet (`extracted.json`) for the selected version |
| `mcw scores [run]` | Stored dimension scores in `scores.json`, including drafts that were not recommended |
| `mcw approvals [run]` | Stored confirmation records, including pending stubs; read-only, not a publish gate or a conversion rate |
| `mcw prompts [run]` | Stored prompt bundle in `prompts.json` for the selected version; read-only, not a rebuilt template or a conversion rate |
| `mcw reports [run]` | Stored Markdown report in `report.md` for the selected version; read-only, not a re-rendered report or a conversion rate |

`--json` is available on every command. `--variants` accepts 1–5. Run ids are a single path segment (`^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$`).

`mcw list-runs` only reads `manifest.json` and `versions.json` under `.mcw/runs/`. It does not call a model. The overall value is the stored offline content score of the recommended draft, not a conversion rate. JSON rows also include `channel` and `channel_label`; missing values are `unknown`.

`mcw list-briefs` inventories Brief files in a directory (default `briefs/`). It reads only that directory's direct children whose suffix is `.yaml`, `.yml`, or `.json`, and validates each file with the same loader as `mcw run`. A text row is the id, title, channel label, and the counts of selling points, must-include lines, and forbidden claims. `--json` reports the other list fields as counts too. A file that fails to parse or validate is skipped; text mode names it on stderr, and the command still exits 0. `--channel` matches a canonical id (`xiaohongshu`), the Chinese label (`小红书`), or an alias from `CHANNEL_ALIASES` such as `xhs`. `--id` matches `Brief.id`. The filters combine. A filter that matches nothing prints `没有 Brief` and exits 0. The command does not call a model and does not write `.mcw/runs`. The counts are how many strings the Brief carries. They are not an offline content score and not a conversion rate.

`mcw stats` reads those same two files and rolls up each saved run's latest version. Besides the global min/max/mean, it groups stored offline scores by Brief, backend, approval status, and channel. New runs record the canonical channel id and label on `manifest.json` and `versions.json`. An older index without a channel is counted as `unknown`. Stats does not call a model or recompute the rubric. The numbers are stored offline content scores, not conversion rates.

`mcw failures` lists the saved runs a reviewer still needs to look at. A latest version is included when the recommended draft's stored offline score is missing or below 100, when approval is `rejected`, or when that draft's stored checklist failed or has a high-severity finding. Pass `mcw failures <run> [--version v1]` to inspect one version. It reads `manifest.json` and `versions.json` first, then that version's `checklist.json` and `scores.json` for dimension drops and stored findings. It does not call a model or recompute the rubric. A pending run that already scored 100, with a passing checklist and no high finding, is left out, even if another variant scored lower. The numbers are stored offline content scores, not conversion rates.

`mcw list-findings` inventories findings already stored in `checklist.json`. The default scan is every saved run's latest version, chosen the same way as `mcw list-runs` (highest version number; ties keep the later index). `mcw list-findings <run> [--version v1]` reads one version. It walks every draft in that version, not only `best_draft_id`, and every severity, not only high. `--rule`, `--severity`, `--draft`, and `--brief` are exact matches. `--channel` matches a canonical id (`xiaohongshu`), the Chinese label (`小红书`), or an alias from `CHANNEL_ALIASES` such as `xhs`. An older index without a channel is `unknown` and only matches `unknown`. The filters combine. A filter that matches nothing prints `没有发现` and exits 0. The same line is printed when the loaded checklists contain no findings. Invalid run directories are skipped and named on stderr. Runs that loaded are counted before filters (`with_findings` / `without_findings`); `listed`, `by_rule`, and `by_severity` count only the rows that remain. It reads `manifest.json` and `versions.json` first, then that version's `checklist.json`. It does not call a model, recompute risk rules, or write files. The rows are stored checklist findings, not a conversion rate.

`mcw list-drafts` catalogs every stored draft in the selected version, including drafts that were not recommended. The default scan is every saved run's latest version, chosen the same way as `mcw list-runs` (highest version number; ties keep the later index). `mcw list-drafts <run> [--version v1]` reads one version. It reads `manifest.json` and `versions.json` first, then that version's `drafts.json`, and walks every draft in file order, not only `best_draft_id`. `scores.json` and `checklist.json` are joined by draft id when those files can be read. A missing or unreadable score or checklist file keeps the row and leaves those fields empty. If `drafts.json` is missing or has no list, the command uses the `drafts` list in `scores.json`, then `variant_scores` on the version index. Non-dict entries are skipped. `--draft`, `--variant`, and `--brief` are exact matches. `--channel` matches a canonical id (`xiaohongshu`), the Chinese label (`小红书`), or an alias from `CHANNEL_ALIASES` such as `xhs`. An older index without a channel is `unknown` and only matches `unknown`. The filters combine. A filter that matches nothing prints `没有文案` and exits 0. The same line is printed when the loaded versions contain no drafts. Invalid run directories are skipped and named on stderr. Loaded runs are counted before filters (`with_drafts` / `without_drafts`); `listed`, recommended versus not, `by_brief`, `by_channel`, and `by_variant` count only the rows that remain. It does not call a model, recompute the rubric, re-run risk rules, or write files. The overall value is the stored offline content score, not a conversion rate.

`mcw show` is the detail view for that catalog. It prints the stored draft text, the stored dimension scores, the stored checklist findings, and the stored approval. It does not recompute them. The default scan is every saved run's latest version, chosen the same way as `mcw list-runs` (highest version number; ties keep the later index). `mcw show <run> [--version v1]` reads one version. It reads `manifest.json` and `versions.json` first, then that version's `drafts.json`, and walks every draft in file order, not only `best_draft_id`. `scores.json` and `checklist.json` are joined by draft id when those files can be read. Approval comes from the version index (`approval_status`, plus reviewer, comment, and draft id when those are stored), and a field the index lacks is filled from `approval.json` when that file can be read. A missing or unreadable score, checklist, or approval file keeps the row and leaves those fields empty. If `drafts.json` is missing or has no list, the command uses the same fallback as `mcw list-drafts`: the `drafts` list in `scores.json`, then `variant_scores` on the version index. Text stays null on those fallbacks instead of inventing copy. `--draft`, `--variant`, and `--brief` are exact matches. `--channel` matches a canonical id (`xiaohongshu`), the Chinese label (`小红书`), or an alias from `CHANNEL_ALIASES` such as `xhs`. An older index without a channel is `unknown` and only matches `unknown`. The filters combine. A filter that matches nothing prints `没有文案` and exits 0. The same line is printed when the loaded versions contain no drafts. Invalid run directories are skipped and named on stderr. Loaded runs are counted before filters (`with_drafts` / `without_drafts`); `listed`, recommended versus not, `by_brief`, `by_channel`, and `by_variant` count only the rows that remain. It does not call a model, recompute the rubric, re-run risk rules, or write files. The overall value and the dimension scores are stored offline content scores, not conversion rates.

`mcw facts` inventories the fact sheet that was stored for the selected version. Generators may only use that sheet, not the raw Brief YAML, and this command is how you read it back without opening the artifact. The default scan is every saved run's latest version, chosen the same way as `mcw list-runs` (highest version number; ties keep the later index). `mcw facts <run> [--version v1]` reads one version. It reads `manifest.json` and `versions.json` first, then that version's `extracted.json`. It does not call a model, does not re-run `extract()`, does not load the original Brief from `briefs/`, does not recompute the rubric or risk rules, and does not write files. A missing, unreadable, or non-object `extracted.json` keeps the run in the loaded set and counts it as without facts; the command does not invent a fact sheet. `--brief` is an exact match on the Brief id stored in the run index, the same id `mcw list-drafts` uses. When `extracted.json` itself has a non-empty `brief_id` string, the row shows that stored id. `--channel` matches a canonical id (`xiaohongshu`), the Chinese label (`小红书`), or an alias from `CHANNEL_ALIASES` such as `xhs`. An older index without a channel is `unknown` and only matches `unknown`. The filters combine. A filter that matches nothing prints `没有事实清单` and exits 0. The same line is printed when no loaded version has a usable fact sheet. Invalid run directories are skipped and named on stderr. Loaded runs are counted before filters (`with_facts` / `without_facts`); `listed`, `by_brief`, and `by_channel` count only the rows that remain. The rows are the stored extract. They are not a re-extract, not an offline content score, and not a conversion rate.

`mcw scores` inventories the dimension scores already stored on each draft in the selected version. It is a read of `scores.json`, not a recompute: `mcw score --run` is the command that runs the rubric again. The default scan is every saved run's latest version, chosen the same way as `mcw list-runs` (highest version number; ties keep the later index). `mcw scores <run> [--version v1]` reads one version. It reads `manifest.json` and `versions.json` first, then that version's `scores.json`, and walks every draft entry in file order, not only `best_draft_id`. Variant and angle come from that entry when the strings are stored. A missing field is filled from `drafts.json`, then from `variant_scores` on the version index, and left empty when none of those sources has it. A missing, unreadable, or non-object `scores.json`, or a missing or non-list `drafts` field, keeps the run in the loaded set and adds no score rows. Non-dict entries are skipped. A number is copied only when it is a finite int or float. `overall` is not recomputed from the four dimensions, and no dimension is recomputed from the draft text. The preferred shape is the `score` object (`overall` plus `dimensions.<key>.score` for 卖点准确, 渠道适配, 合规, and 可读性). If `score` is missing, a flatter entry that already stores those fields is accepted as stored. `recommended` is true when the draft id equals `best_draft_id` on the version index. `--draft`, `--variant`, and `--brief` are exact matches. `--brief` matches the Brief id on the run index, the same id `mcw list-drafts` uses. `--channel` matches a canonical id (`xiaohongshu`), the Chinese label (`小红书`), or an alias from `CHANNEL_ALIASES` such as `xhs`. An older index without a channel is `unknown` and only matches `unknown`. The filters combine. A filter that matches nothing prints `没有分数` and exits 0. The same line is printed when the loaded scores contain no draft rows. Invalid run directories are skipped and named on stderr. Loaded runs are counted before filters (`with_scores` / `without_scores`); `listed`, recommended versus not, `by_brief`, `by_channel`, and `by_variant` count only the rows that remain. It does not call a model, recompute the rubric, re-run risk rules, load a Brief file for scoring, or write files. The numbers are stored offline content scores, not conversion rates.

`mcw approvals` inventories the human confirmation already stored for the selected version, including pending stubs. It reads the version index and `approval.json`. It does not rewrite a decision: `mcw run --approval` is what records one. The default scan is every saved run's latest version, chosen the same way as `mcw list-runs` (highest version number; ties keep the later index). `mcw approvals <run> [--version v1]` reads one version. It reads `manifest.json` and `versions.json` first, then that version's `approval.json`. There is one row per version. A missing, unreadable, or non-object `approval.json` keeps the version and fills whatever strings the index already stored; the other fields stay empty. Index strings win, including an empty string. `approval_reviewer`, `approval_comment`, and `approved_draft_id` are preferred over the version's reviewer, comment, and draft id. `decided_at` and the approval source come from `approval.json` when the index does not already store those strings. `source` is `stub` for the pending default, or the approval file path when a reviewer JSON was supplied. Pending decisions usually have no `decided_at`. `--status`, `--reviewer`, `--draft`, and `--brief` are exact matches. `--status` matches the stored string, including values other than pending, approved, and rejected. `--draft` matches `approved_draft_id`. `--brief` matches the Brief id on the run index. `--channel` matches a canonical id (`xiaohongshu`), the Chinese label (`小红书`), or an alias from `CHANNEL_ALIASES` such as `xhs`. An older index without a channel is `unknown` and only matches `unknown`. The filters combine. A filter that matches nothing prints `没有确认` and exits 0. The same line is printed when the store is empty or only junk directories. Invalid run directories are skipped and named on stderr. Loaded versions are counted before filters; `listed`, pending, approved, rejected, other, `by_brief`, `by_status`, and `by_channel` count only the rows that remain. A null or missing status is not counted as pending, approved, or rejected. It does not call a model, rewrite confirmation, recompute the rubric, re-run risk rules, load a Brief file, or write files. Confirmation is a stored review record. It is not a publish gate, not an offline content score, and not a conversion rate.

`mcw prompts` inventories the prompt bundle that was recorded for the selected version. Reviewers can read the system and user text the generator was given without opening `prompts.json`. The default scan is every saved run's latest version, chosen the same way as `mcw list-runs` (highest version number; ties keep the later index). `mcw prompts <run> [--version v1]` reads one version. It reads `manifest.json` and `versions.json` first, then that version's `prompts.json`. It does not call a model, does not call `build_prompts()` or `prepare_generation()`, does not load the Brief file, does not re-run extract, does not recompute the rubric or risk rules, and does not write files. A missing, unreadable, or non-object `prompts.json` keeps the run in the loaded set and counts it as without prompts; the command does not invent a prompt bundle. A JSON object counts as with prompts even when some fields are empty. `template_id`, `system`, `user`, `backend`, and `model` are copied only when the stored value is a string. `backend` and `model` prefer `prompts.json`; a missing string is filled from the version index, then the manifest, when those strings are already stored. `system`, `user`, `template_id`, and `angles` are never filled from the template module or from extracted facts. `angles` keeps only the string items of a list, in file order; a missing or non-list field is an empty list, and `n_angles` is that length. `n_system_chars` and `n_user_chars` are the character counts of the stored `system` and `user` strings; a null field stays null, and an empty string counts as 0. A later version created with a reviewer comment keeps the revision note that was appended to the stored `user` text. This command prints that stored text and does not rebuild it. A first draft, or a comment of 「初稿」, does not add that note. `--brief` is an exact match on the Brief id stored in the run index, the same id `mcw facts` uses. `--template` matches the stored `template_id`. `--backend` matches the stored `backend`. `--channel` matches a canonical id (`xiaohongshu`), the Chinese label (`小红书`), or an alias from `CHANNEL_ALIASES` such as `xhs`. An older index without a channel is `unknown` and only matches `unknown`. The filters combine. A filter that matches nothing prints `没有提示词` and exits 0. The same line is printed when no loaded version has a usable prompt sheet, or when the store is empty or only junk directories. Invalid run directories are skipped and named on stderr. Loaded runs are counted before filters (`with_prompts` / `without_prompts`); `listed`, `by_brief`, `by_channel`, `by_template`, and `by_backend` count only the rows that remain. The rows are the prompts that were recorded for the generator. They are not a rebuilt template, not an offline content score, and not a conversion rate.

`mcw reports` inventories the Markdown report already stored for the selected version. Reviewers can read that stored report without opening `report.md`. The default scan is every saved run's latest version, chosen the same way as `mcw list-runs` (highest version number; ties keep the later index). `mcw reports <run> [--version v1]` reads one version. It reads `manifest.json` and `versions.json` first, then that version's `report.md`. It does not call a model, does not call `render_report()`, does not rebuild the report from JSON artifacts, does not load the Brief file, does not re-run extract, does not recompute the rubric or risk rules, and does not write files. A missing file, an unreadable file, or a path that is not a regular file keeps the run in the loaded set and counts it as without reports; the command does not invent a report. A readable `report.md` counts as with reports even when the text is empty. The stored UTF-8 text is copied as stored, including a file that has no trailing newline. `n_chars` is the character length of that string, and an empty file counts as 0. The text is not stripped or rewritten, and the Markdown is not parsed to recompute scores, findings, or approval. `backend` and `model` are included only when those strings are already stored on the version index, then the manifest. They are not invented from the report text, and the row does not carry an overall score. `--brief` is an exact match on the Brief id stored in the run index, the same id `mcw facts` uses. `--channel` matches a canonical id (`xiaohongshu`), the Chinese label (`小红书`), or an alias from `CHANNEL_ALIASES` such as `xhs`. An older index without a channel is `unknown` and only matches `unknown`. The filters combine. A filter that matches nothing prints `没有报告` and exits 0. The same line is printed when no loaded version has a usable report, or when the store is empty or only junk directories. Invalid run directories are skipped and named on stderr. Loaded runs are counted before filters (`with_reports` / `without_reports`); `listed`, `by_brief`, `by_channel`, and `by_backend` count only the rows that remain. The rows are the stored Markdown report. They are not a re-rendered report, not an offline content score recompute, and not a conversion rate.

## Briefs

Six Chinese scenarios live in [`briefs/`](briefs/):

| File | Channel | Pressure |
| --- | --- | --- |
| `sunscreen-xhs.yaml` | 小红书 | Cosmetic claims, no medical whitening |
| `coffee-wechat.yaml` | 微信公众号 | Subscription facts, no health claims |
| `fitness-douyin.yaml` | 抖音 | Short hook, no weight-loss promise |
| `creditcard-official.yaml` | 官网 | Fee table, approval is not guaranteed |
| `kidsnack-ecommerce.json` | 电商详情 | Allergen line, `第一位` means first ingredient |
| `notebook-weibo.yaml` | 微博 | Short post, no study-effect promise |

The normalized fields are `product`, `audience`, `channel`, `conversion`, and `constraints` (`must_include`, `must_avoid`, `forbidden_claims`, `regulatory_notes`).

## Layout

```text
briefs/                 example Briefs
src/mcw/schema.py       YAML/JSON validation
src/mcw/briefs_inventory.py  inventory of Brief files
src/mcw/stages/         extract, generate, risk_check, confirm
src/mcw/risk/rules.py   absolute words, overclaim, disclaimer, channel heuristics
src/mcw/scoring/        rubric and version compare
src/mcw/llm/            MockGenerator and OpenAI-compatible client
src/mcw/fixtures/       frozen drafts for mcw score --fixtures
examples/               quickstart, iteration, Python API
docs/lab-zh.md          rubric lab
```

## Optional model backend

```bash
export MCW_LLM_API_KEY=sk-...
export MCW_LLM_BASE_URL=https://api.openai.com/v1   # any compatible /v1
export MCW_LLM_MODEL=gpt-4o-mini
python3 -m mcw run briefs/coffee-wechat.yaml --run-id coffee-live
```

`--mock` always wins, including when a key is present. The key is sent only as an `Authorization` header. Prompts and `.mcw/` artifacts do not store it. Online runs are not claimed to be deterministic; the rubric still is, because it scores the returned text.

`MockGenerator` is a deterministic template for demos and CI. It copies selling points verbatim so the rubric can be replayed. Fluent variation is the job of the compatible backend.

## Development

```bash
python3 -m pip install -e ".[dev]"
pytest -q
```

GitHub Actions runs pytest on Python 3.11 and 3.12, then `mcw run --mock`, `mcw score --fixtures`, `mcw list-versions`, `mcw compare`, `mcw list-briefs`, `mcw list-runs`, `mcw stats`, `mcw failures`, `mcw list-findings`, `mcw list-drafts`, `mcw show`, `mcw facts`, `mcw scores`, `mcw approvals`, `mcw prompts`, and `mcw reports`. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
