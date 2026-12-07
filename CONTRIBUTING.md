# Contributing

Issues and pull requests are welcome. The useful change is one that keeps the pipeline auditable and the offline numbers reproducible.

## Setup

```bash
python3 -m pip install -e ".[dev]"
pytest -q
```

Python 3.10 or newer. Tests and `mcw score --fixtures` must pass without `MCW_LLM_API_KEY`.

## What to keep stable

- `extract` stays a deterministic projection of the Brief. Do not call a model inside it.
- Generators receive `ExtractedFacts`, not the raw YAML mapping.
- Risk-rule ids used by the rubric stay in `COMPLIANCE_RULES` or in the channel-fit counters. A new finding should not change two dimension scores unless `docs/lab-zh.md` says so.
- Fixture totals in `src/mcw/fixtures/cases.json` are a contract. If you change the rubric on purpose, update `expect`, the score tables in both READMEs, and the lab in the same change.
- The sentence stored as `OFFLINE_SCORE_NOTE` stays on score JSON, the Markdown report, and compare output.

## Add a Brief

1. Copy `briefs/sunscreen-xhs.yaml` or `briefs/kidsnack-ecommerce.json`.
2. Use a new `id`. Keep selling points literal, and keep risky words out of `pain_points` unless you want the checklist to fire.
3. Run `python3 -m mcw run briefs/<file> --mock --run-id <id>` and read `checklist.json`. `python3 -m mcw list-briefs` inventories the `briefs/` folder (channel, and counts of selling points, must-include lines, and forbidden claims) with the same schema loader. It does not call a model or write runs. `python3 -m mcw list-runs` lists every saved run under `.mcw/runs/` (latest version, approval, stored offline score) without calling a model. `python3 -m mcw stats` rolls up those same records by Brief, backend, approval status, and channel, including each group's stored offline-score min/max/mean. New runs record channel on the index; older indexes without a channel show as unknown. Stats still only reads `manifest.json` and `versions.json`, does not call a model or recompute the rubric, and the numbers are not conversion rates. `python3 -m mcw failures` lists only the latest versions that missed a full offline score, were rejected, or whose recommended draft has a stored checklist failure or high-severity finding. It reads those index files, then the saved checklist and scores for included rows, does not call a model or recompute the rubric, and the numbers are not conversion rates. `python3 -m mcw list-findings` inventories stored checklist findings for every draft in the selected version, including medium findings and findings on drafts that were not recommended. It reads the same index, then that version's `checklist.json`, does not call a model or recompute risk rules, and the rows are not conversion rates. `--rule`, `--severity`, `--draft`, `--brief`, and `--channel` filter together; a channel missing from an older index is `unknown`. Runs with and without findings are counted before those filters. `python3 -m mcw list-drafts` catalogs every stored draft in the selected version, including drafts that were not recommended. It reads the same index, then that version's `drafts.json`, and joins `scores.json` and `checklist.json` when they can be read. It does not call a model, recompute the rubric, or re-run risk rules, and the numbers are stored offline content scores, not conversion rates. `--draft`, `--variant`, `--brief`, and `--channel` filter together; a channel missing from an older index is `unknown`. Runs with and without drafts are counted before those filters. `python3 -m mcw show` prints the stored draft text for that same selection, with the stored dimension scores, checklist findings, and approval. It does not call a model, recompute the rubric, re-run risk rules, or write files, and the numbers are stored offline content scores, not conversion rates. When `drafts.json` has no usable list, text stays empty instead of inventing copy. `python3 -m mcw facts` inventories the stored extract fact sheet (`extracted.json`) for the selected version. It reads the same index, then that version's `extracted.json`. It does not call a model, re-run extract, load the Brief file, recompute the rubric, or write files. The rows are the fact sheet the generator could use. They are not a re-extract, not an offline content score, and not a conversion rate. `--brief` and `--channel` filter together; `--brief` matches the Brief id on the run index, and a channel missing from an older index is `unknown`. Runs with and without a usable fact sheet are counted before those filters. `python3 -m mcw scores` inventories the stored dimension scores in that version's `scores.json`, including drafts that were not recommended. It reads the same index, then `scores.json`. It does not call a model, recompute the rubric, re-run risk rules, load a Brief file, or write files. The numbers are the stored offline content scores, not a recompute and not a conversion rate. `--draft`, `--variant`, `--brief`, and `--channel` filter together; `--brief` matches the Brief id on the run index, and a channel missing from an older index is `unknown`. Runs with and without score rows are counted before those filters. `python3 -m mcw approvals` inventories the stored human confirmation for the selected version, including pending stubs. It reads the same index, then that version's `approval.json`. It does not call a model, rewrite confirmation, recompute the rubric, re-run risk rules, load a Brief file, or write files. The rows are the stored review record. They are not a publish gate, not an offline content score, and not a conversion rate. `--status`, `--reviewer`, `--draft`, `--brief`, and `--channel` filter together; `--status` matches the stored string, `--draft` matches `approved_draft_id`, `--brief` matches the Brief id on the run index, and a channel missing from an older index is `unknown`. Loaded versions are counted before those filters. `python3 -m mcw prompts` inventories the prompts recorded in that version's `prompts.json`. It reads the same index, then that version's `prompts.json`. It does not call a model, rebuild the template, load the Brief file, re-run extract, recompute the rubric, re-run risk rules, or write files. The rows are the prompts that were recorded for the generator. They are not a rebuilt template, not an offline content score, and not a conversion rate. `--template`, `--backend`, `--brief`, and `--channel` filter together; `--template` matches the stored `template_id`, `--backend` matches the stored backend, `--brief` matches the Brief id on the run index, and a channel missing from an older index is `unknown`. Runs with and without a usable prompt sheet are counted before those filters. `python3 -m mcw reports` inventories the Markdown report stored as `report.md` for the selected version. It reads the same index, then that version's `report.md`. It does not call a model, call `render_report()`, rebuild the report from JSON artifacts, load the Brief file, re-run extract, recompute the rubric, re-run risk rules, or write files. The rows are the stored Markdown. They are not a re-rendered report, not an offline content score, and not a conversion rate. `--brief` and `--channel` filter together; `--brief` matches the Brief id on the run index, and a channel missing from an older index is `unknown`. Runs with and without a usable report are counted before those filters.

Channel names can be Chinese (`小红书`, `抖音`, `微信公众号`, `官网`, `电商详情`, `微博`) or the English ids in `mcw.schema.CHANNEL_ALIASES`.

## Add a risk rule

Subclass is unnecessary. An object with `id` and `check(self, text, facts)` is enough. Follow the example in `docs/lab-zh.md`. Cover it with a unit test that asserts `rule_id`, `severity`, and `evidence`.

`第一位` / `第一时间` and `最近` / `最后` are intentional exceptions. Do not flag them as superlatives.

## Score changes

`mcw score --fixtures` exits 1 when a recorded number moves. Update the fixture `expect` values by rescoring, then update:

- `README.md`
- `README.zh-CN.md`
- `docs/lab-zh.md`

Include a test that pins any new penalty so the next change cannot drift silently.

## Commits

Prefer a short message that says what changed for a reviewer, for example `Score channel slang only in channel fit`. Do not commit `.mcw/` run output or API keys.

## License

By contributing you agree that your changes are released under the [MIT License](LICENSE).
