# marketing-content-workflow

[![CI](https://github.com/KDB1223/marketing-content-workflow/actions/workflows/ci.yml/badge.svg)](https://github.com/KDB1223/marketing-content-workflow/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

**把营销文案收成一条可审计的流水线：Brief → 提取 → 生成 → 风险检查 → 人工确认，并用离线量表打分。这个分数不是投放转化率。**

本地优先的 Python 包和 CLI。Brief 写清受众、卖点、渠道和转化目标。每一阶段只把结构化产物交给下一阶段。演示和 CI 用 `MockGenerator`，不需要 API key；需要时再接 OpenAI 兼容接口。

English overview: [README.md](README.md) · 动手手册：[docs/lab-zh.md](docs/lab-zh.md)

## 一分钟开始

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

产物在 `.mcw/runs/demo-sunscreen/`。Mock 写出的小红书变体 A 是这样的：

```text
夏天出油怕搓泥？看看澄光防晒乳 SPF50+

18-28 岁都市通勤族如果也被「夏天出油怕搓泥」卡住，可以先核对这几条事实。轻薄不油腻，上脸成膜快；SPF50+ PA++++；添加积雪草，舒缓晒后泛红。评论区扣「防晒」领取试用装说明。
【声明】防晒效果因人而异，长时间外出请及时补涂。
#小红书 #护肤
```

三条变体的离线总分都是 100，高风险项为 0。100 分的意思是：卖点原句在、渠道组件在、声明在、没有绝对化用语。分数文件里的原句是：

> 离线内容分只评估文案与 Brief 的一致性、渠道形态、合规风险和可读性。它不是真实投放转化率，也不能代替 A/B 实验或业务结果。

## 流水线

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

| 阶段 | 允许看到的输入 | 产物 |
| --- | --- | --- |
| extract | 只读 Brief，做确定性投影，不调用模型 | `extracted.json` |
| generate | 事实清单 + 记入档案的提示词模板 | `drafts.json`、`prompts.json` |
| risk_check | 文案正文 + 事实清单，规则固定 | `checklist.json` |
| confirm | 审阅人 JSON；不传就写 pending 存根 | `approval.json` |
| score | 与清单相同的输入，纯函数 | `scores.json`、`report.md` |

同一 run 可以续写。`examples/iterate.sh` 会在信用卡权益页上追加 v2，把审阅备注和确认文件写进 `versions.json`，再生成 `compare-v1-v2.md`。对照表里的加减分是内容分变化，页面上写明了不能把它当成转化提升。

`mcw score --run <id>` 会按存档正文重算。数字对不上时退出码为 1。

## 离线量表

权重：卖点准确 0.35，渠道适配 0.25，合规 0.25，可读性 0.15。`mcw score --fixtures` 复放八篇冻结稿，分数如下。

| 用例 | 卖点准确 | 渠道适配 | 合规 | 可读性 | 总分 |
| --- | ---: | ---: | ---: | ---: | ---: |
| clean-xiaohongshu | 100 | 100 | 100 | 100 | 100 |
| absolute-claim | 100 | 100 | 75 | 100 | 94 |
| missing-disclaimer | 100 | 100 | 75 | 100 | 94 |
| official-slang | 100 | 80 | 100 | 100 | 95 |
| partial-selling-point | 33 | 100 | 100 | 100 | 77 |
| missed-selling-points | 0 | 100 | 100 | 100 | 65 |
| dense-sentence | 100 | 100 | 100 | 85 | 98 |
| weibo-missing-hashtag | 100 | 85 | 100 | 100 | 96 |

`absolute-claim` 因为「全网第一」在合规上扣 25 分。`official-slang` 因为官网出现「家人们」，渠道适配扣 20 分。两行都只描述文案和 Brief 的差距。公式、`第一位` 这类例外，以及清单规则和分数维度的分工，写在 [docs/lab-zh.md](docs/lab-zh.md)。

## 命令

| 命令 | 作用 |
| --- | --- |
| `mcw run <brief> --mock` | 新建运行，版本 `v1` |
| `mcw run <brief> --mock --continue-run <id> --reviewer <姓名> --comment <备注> --approval <文件>` | 追加版本，并记录人工确认 |
| `mcw score --fixtures` | 复放量表；分数变化则退出码 1 |
| `mcw score --run <id> [--version v1]` | 重算某次存档 |
| `mcw score --brief <文件> --draft <文件>` | 给一篇纯文本打分 |
| `mcw compare <id> --left v1 --right v2` | 备注、分数和正文 diff |
| `mcw list-versions <id>` | 列出版本和审阅备注 |
| `mcw list-runs` | 列出已保存的运行、最新版本、确认状态和离线总分 |
| `mcw list-briefs [directory]` | 列出目录里的 Brief 文件、渠道和约束条数 |
| `mcw stats` | 按确认状态、Brief、后端和渠道汇总已存储的离线分 |
| `mcw failures` | 列出未满分、被驳回，或推荐稿含高风险项的已保存运行 |
| `mcw list-findings [run]` | 列出已保存清单里的发现，含全部草稿和全部严重级别 |
| `mcw list-drafts [run]` | 列出已保存的全部文案变体、离线总分和清单状态，含未推荐稿 |
| `mcw show [run]` | 打印已保存文案正文、离线维度分、清单发现和确认状态 |
| `mcw facts [run]` | 列出已保存的 extracted.json 事实清单，不重新抽取 |
| `mcw scores [run]` | 列出已保存的 scores.json 维度分，含未推荐稿，不重算 |
| `mcw approvals [run]` | 列出已保存的人工确认记录，含 pending 存根；只读，不改写确认，不是发布闸门，也不是转化率 |
| `mcw prompts [run]` | 列出已保存的 prompts.json 提示词；只读，不重新拼模板，也不是转化率 |
| `mcw reports [run]` | 列出已保存的 report.md 报告；只读，不重新渲染，也不是转化率 |

每个命令都可以加 `--json`。`--variants` 取 1 到 5。run id 只能是一段路径名。

`mcw list-runs` 只读 `.mcw/runs/` 下的 `manifest.json` 和 `versions.json`，不调用模型。行里的总分是推荐稿上已保存的离线内容分，不是投放转化率。`--json` 额外带上 `channel` 和 `channel_label`；索引里没有渠道时是 `unknown`。

`mcw list-briefs` 清点一个目录里的 Brief 文件（默认 `briefs/`）。它只读该目录的直接子文件，后缀是 `.yaml`、`.yml` 或 `.json`，并用和 `mcw run` 相同的 schema 校验。每一行给出 id、标题、渠道名，以及卖点、必含和禁称的条数。`--json` 里其余列表字段也是条数。解析或校验失败的文件记入 skipped，文本模式在 stderr 打印 `跳过无效 Brief 文件`，命令仍退出 0。`--channel` 接受规范渠道 id（`xiaohongshu`）、中文渠道名（`小红书`），或 `CHANNEL_ALIASES` 里的别名（例如 `xhs`）。`--id` 精确匹配 Brief.id。两个条件同时生效。没有命中时打印 `没有 Brief`，退出码仍是 0。它不调用模型，也不写入 `.mcw/runs`。这些条数是 Brief 里有几句话，不是离线内容分，也不是投放转化率。

`mcw stats` 读同样的两个文件，按每条运行的最新版本做汇总。除了全局的最小、最大和平均，它还按 Brief、后端、确认状态和渠道给出各组已存储的离线分。新运行会把规范渠道 id 和渠道名写进 `manifest.json` 和 `versions.json`。旧索引没有渠道时记为 `unknown`。它不调用模型，也不重算量表。这些数字仍是已保存的离线内容分，不是投放转化率。

`mcw failures` 只列出还需要复核的存档。最新版本在这些情况下会出现：推荐稿已保存的离线分缺失或低于 100、确认状态是 `rejected`，或该稿清单的 `passed` 为 false、或有高风险发现。`mcw failures <run> [--version v1]` 只看这一条。它先读 `manifest.json` 和 `versions.json`，再读该版本已保存的 `checklist.json` 和 `scores.json`，用来显示扣分维度和已经记下的发现。它不调用模型，也不重算量表。pending、总分 100、清单通过且没有高风险项的运行不会出现；别的变体分数更低，只要推荐稿是干净的，也不会因此被列出来。这些数字仍是已保存的离线内容分，不是投放转化率。

`mcw list-findings` 清点已经写进 `checklist.json` 的发现。默认扫描每条运行的最新版本，选版规则和 `mcw list-runs` 相同（版本号最大；并列时保留更靠后的那条）。`mcw list-findings <run> [--version v1]` 只读一个版本。它会走过该版本里的每一份草稿，不限于 `best_draft_id`，也会列出每一种严重级别，不限于 high。`--rule`、`--severity`、`--draft`、`--brief` 都是精确匹配。`--channel` 接受规范渠道 id（`xiaohongshu`）、中文渠道名（`小红书`），或 `CHANNEL_ALIASES` 里的别名（例如 `xhs`）。旧索引没有渠道时是 `unknown`，只匹配 `unknown`。这些条件同时生效。没有命中时打印 `没有发现`，退出码仍是 0。加载到的清单里本来就没有发现时，也是这一行。无效运行目录记入 skipped，文本模式在 stderr 打印 `跳过无效运行目录`，命令仍退出 0。有发现和没有发现的运行数在过滤之前就算好；`listed`、`by_rule`、`by_severity` 只统计过滤后剩下的行。它先读 `manifest.json` 和 `versions.json`，再读该版本的 `checklist.json`。它不调用模型，不重算风险规则，也不写文件。这些行是已保存的清单发现，不是投放转化率。

`mcw list-drafts` 清点选中版本里已经保存的每一份文案，包括没有被推荐的变体。默认扫描每条运行的最新版本，选版规则和 `mcw list-runs` 相同（版本号最大；并列时保留更靠后的那条）。`mcw list-drafts <run> [--version v1]` 只读一个版本。它先读 `manifest.json` 和 `versions.json`，再读该版本的 `drafts.json`，按文件顺序走过每一份草稿，不限于 `best_draft_id`。`scores.json` 和 `checklist.json` 能读到时，按草稿 id 拼上已保存的离线分和清单状态。分数或清单文件缺失、读不出来时，这一行仍然保留，对应字段留空。`drafts.json` 缺失或里面没有列表时，改用 `scores.json` 里的 `drafts`，再退到版本索引上的 `variant_scores`。不是对象的条目会跳过。`--draft`、`--variant`、`--brief` 都是精确匹配。`--channel` 接受规范渠道 id（`xiaohongshu`）、中文渠道名（`小红书`），或 `CHANNEL_ALIASES` 里的别名（例如 `xhs`）。旧索引没有渠道时是 `unknown`，只匹配 `unknown`。这些条件同时生效。没有命中时打印 `没有文案`，退出码仍是 0。加载到的版本里本来就没有文案时，也是这一行。无效运行目录记入 skipped，文本模式在 stderr 打印 `跳过无效运行目录`，命令仍退出 0。有文案和没有文案的运行数在过滤之前就算好；`listed`、推荐与否、`by_brief`、`by_channel`、`by_variant` 只统计过滤后剩下的行。它不调用模型，不重算量表，不重跑风险规则，也不写文件。行里的总分是已保存的离线内容分，不是投放转化率。

`mcw show` 是这份目录的正文视图。它打印已经保存的文案、已经保存的维度分、已经保存的清单发现，以及已经保存的确认结果，不会重新计算。默认扫描每条运行的最新版本，选版规则和 `mcw list-runs` 相同（版本号最大；并列时保留更靠后的那条）。`mcw show <run> [--version v1]` 只读一个版本。它先读 `manifest.json` 和 `versions.json`，再读该版本的 `drafts.json`，按文件顺序走过每一份草稿，不限于 `best_draft_id`。`scores.json` 和 `checklist.json` 能读到时，按草稿 id 拼上已保存的离线分、维度分和清单发现。确认状态来自版本索引（`approval_status`，以及已经记下的审阅人、备注和草稿 id），索引缺了某一项、而 `approval.json` 又能读到时，用文件里的值补上。分数、清单或确认文件缺失、读不出来时，这一行仍然保留，对应字段留空。`drafts.json` 缺失或里面没有列表时，回退和 `mcw list-drafts` 相同：先用 `scores.json` 里的 `drafts`，再退到版本索引上的 `variant_scores`。这种回退通常没有正文，`text` 留空，不会编一句文案。`--draft`、`--variant`、`--brief` 都是精确匹配。`--channel` 接受规范渠道 id（`xiaohongshu`）、中文渠道名（`小红书`），或 `CHANNEL_ALIASES` 里的别名（例如 `xhs`）。旧索引没有渠道时是 `unknown`，只匹配 `unknown`。这些条件同时生效。没有命中时打印 `没有文案`，退出码仍是 0。加载到的版本里本来就没有文案时，也是这一行。无效运行目录记入 skipped，文本模式在 stderr 打印 `跳过无效运行目录`，命令仍退出 0。有文案和没有文案的运行数在过滤之前就算好；`listed`、推荐与否、`by_brief`、`by_channel`、`by_variant` 只统计过滤后剩下的行。它不调用模型，不重算量表，不重跑风险规则，也不写文件。总分和维度分都是已保存的离线内容分，不是投放转化率。

`mcw facts` 清点选中版本里已经保存的事实清单，也就是生成器当时被允许使用的 `extracted.json`。它不打开 `briefs/` 里的原文。默认扫描每条运行的最新版本，选版规则和 `mcw list-runs` 相同（版本号最大；并列时保留更靠后的那条）。`mcw facts <run> [--version v1]` 只读一个版本。它先读 `manifest.json` 和 `versions.json`，再读该版本的 `extracted.json`。文件缺失、读不出来，或根节点不是对象时，这次运行仍然算在加载数里，记为没有事实清单，不会编一份。`extracted.json` 里的 `brief_id` 是非空字符串时，行上显示这一份；否则用索引里的 Brief id。`--brief` 精确匹配索引上的 Brief id，和 `mcw list-drafts` 用的是同一个字段。`--channel` 接受规范渠道 id（`xiaohongshu`）、中文渠道名（`小红书`），或 `CHANNEL_ALIASES` 里的别名（例如 `xhs`）。旧索引没有渠道时是 `unknown`，只匹配 `unknown`。这些条件同时生效。没有命中时打印 `没有事实清单`，退出码仍是 0。加载到的版本里本来就没有可用事实清单时，也是这一行。无效运行目录记入 skipped，文本模式在 stderr 打印 `跳过无效运行目录`，命令仍退出 0。有事实清单和没有事实清单的运行数在过滤之前就算好；`listed`、`by_brief`、`by_channel` 只统计过滤后剩下的行。它不调用模型，不重新抽取，不重算量表，不重跑风险规则，也不写文件。这些行是已保存的事实清单，不是重新抽取，不是离线内容分，也不是投放转化率。

`mcw scores` 清点选中版本里已经写进 `scores.json` 的维度分，包括没有被推荐的草稿。它只读存档，不是 `mcw score --run` 那种重算。默认扫描每条运行的最新版本，选版规则和 `mcw list-runs` 相同（版本号最大；并列时保留更靠后的那条）。`mcw scores <run> [--version v1]` 只读一个版本。它先读 `manifest.json` 和 `versions.json`，再读该版本的 `scores.json`，按文件顺序走过每一条草稿，不限于 `best_draft_id`。变体和角度优先用这条分数记录自己的字符串；缺了的字段先到 `drafts.json` 补，再到版本索引的 `variant_scores`，都没有就留空，不会编一个。`scores.json` 缺失、读不出来、根节点不是对象，或没有 `drafts` 列表时，这次运行仍然算在加载数里，不增加分数行。不是对象的条目会跳过。只有有限的整数或浮点数会原样抄下来；`overall` 不会用四个维度重算，维度也不会用正文重算。优先读每条上的 `score` 对象（`overall` 和 `dimensions.<key>.score`，四个键是卖点准确、渠道适配、合规、可读性）。没有 `score` 对象时，如果这些字段已经平铺在条目上，也按存下来的值读。`recommended` 为真，当且仅当草稿 id 等于版本索引上的 `best_draft_id`。`--draft`、`--variant`、`--brief` 都是精确匹配。`--brief` 匹配索引上的 Brief id，和 `mcw list-drafts` 用的是同一个字段。`--channel` 接受规范渠道 id（`xiaohongshu`）、中文渠道名（`小红书`），或 `CHANNEL_ALIASES` 里的别名（例如 `xhs`）。旧索引没有渠道时是 `unknown`，只匹配 `unknown`。这些条件同时生效。没有命中时打印 `没有分数`，退出码仍是 0。加载到的分数里本来就没有草稿行时，也是这一行。无效运行目录记入 skipped，文本模式在 stderr 打印 `跳过无效运行目录`，命令仍退出 0。有分数和没有分数的运行数在过滤之前就算好；`listed`、推荐与否、`by_brief`、`by_channel`、`by_variant` 只统计过滤后剩下的行。它不调用模型，不重算量表，不重跑风险规则，不为了打分去读 Brief 文件，也不写文件。这些数字是已保存的离线内容分，不是投放转化率。

`mcw approvals` 清点选中版本里已经保存的人工确认，包括 pending 存根。它只读版本索引和 `approval.json`，不会改写确认；记下一次决定仍是 `mcw run --approval` 的事。默认扫描每条运行的最新版本，选版规则和 `mcw list-runs` 相同（版本号最大；并列时保留更靠后的那条）。`mcw approvals <run> [--version v1]` 只读一个版本。它先读 `manifest.json` 和 `versions.json`，再读该版本的 `approval.json`。确认是版本级的，每个版本一行，不是每份草稿一行。`approval.json` 缺失、读不出来，或根节点不是对象时，这一行仍然保留，版本索引里已经是字符串的字段照实列出，其余留空。索引上的字符串优先，空字符串也算。`approval_reviewer`、`approval_comment`、`approved_draft_id` 优先于版本上的 reviewer、comment 和 draft id。`decided_at` 和确认来源优先用索引上已经记下的字符串，否则读 `approval.json`。pending 存根的 `source` 一般是 `stub`，审阅人 JSON 写进去时 `source` 是那个文件路径。pending 的 `decided_at` 通常是空的。`--status`、`--reviewer`、`--draft`、`--brief` 都是精确匹配。`--status` 按存下来的字符串匹配，不拒绝 pending、approved、rejected 以外的值。`--draft` 匹配 `approved_draft_id`。`--brief` 匹配索引上的 Brief id，和 `mcw list-drafts` 用的是同一个字段。`--channel` 接受规范渠道 id（`xiaohongshu`）、中文渠道名（`小红书`），或 `CHANNEL_ALIASES` 里的别名（例如 `xhs`）。旧索引没有渠道时是 `unknown`，只匹配 `unknown`。这些条件同时生效。没有命中时打印 `没有确认`，退出码仍是 0。存档是空的，或只剩无效目录时，也是这一行。无效运行目录记入 skipped，文本模式在 stderr 打印 `跳过无效运行目录`，命令仍退出 0。加载到的版本数在过滤之前就算好；`listed`、pending、approved、rejected、other、`by_brief`、`by_status`、`by_channel` 只统计过滤后剩下的行。状态缺失或不是这三个字符串时，不算进 pending、approved 或 rejected。它不调用模型，不改写确认，不重算量表，不重跑风险规则，不为了确认去读 Brief 文件，也不写文件。这些行是已保存的审阅记录，不是发布闸门，不是离线内容分，也不是投放转化率。

`mcw prompts` 清点选中版本里已经保存的提示词，也就是生成器当时记下的 `prompts.json`。审阅人不用打开 JSON 也能核对系统提示词和用户提示词。默认扫描每条运行的最新版本，选版规则和 `mcw list-runs` 相同（版本号最大；并列时保留更靠后的那条）。`mcw prompts <run> [--version v1]` 只读一个版本。它先读 `manifest.json` 和 `versions.json`，再读该版本的 `prompts.json`。每个版本一行，不是每份草稿一行。文件缺失、读不出来，或根节点不是对象时，这次运行仍然算在加载数里，记为没有提示词，不会编一份。根节点是对象时就算有提示词，哪怕有些字段是空的。`template_id`、`system`、`user`、`backend`、`model` 只在值是字符串时原样抄下。`backend` 和 `model` 优先用 `prompts.json`；那里不是字符串时，才用版本索引里已经记下的字符串，再退到 `manifest.json`，都没有就留空。`system`、`user`、`template_id`、`angles` 不会用 `templates.py` 或事实清单补。`angles` 是列表时只保留其中的字符串，顺序跟文件一致；缺了或不是列表就是空列表，`n_angles` 是这份列表的长度。`n_system_chars` 和 `n_user_chars` 是已保存的 `system`、`user` 字符串的字符数；字段不是字符串时留空，空字符串计为 0。续写时如果审阅备注不是「初稿」，档案里的 `user` 会带上当时写下的审阅意见；这条命令打印的是那一份已保存的文本，不会按 v1 或模板重新拼。`--brief` 精确匹配索引上的 Brief id，和 `mcw facts` 用的是同一个字段。`--template` 精确匹配已保存的 `template_id`。`--backend` 精确匹配已保存的 `backend`。`--channel` 接受规范渠道 id（`xiaohongshu`）、中文渠道名（`小红书`），或 `CHANNEL_ALIASES` 里的别名（例如 `xhs`）。旧索引没有渠道时是 `unknown`，只匹配 `unknown`。这些条件同时生效。没有命中时打印 `没有提示词`，退出码仍是 0。加载到的版本里本来就没有可用提示词，或存档是空的、只剩无效目录时，也是这一行。无效运行目录记入 skipped，文本模式在 stderr 打印 `跳过无效运行目录`，命令仍退出 0。有提示词和没有提示词的运行数在过滤之前就算好；`listed`、`by_brief`、`by_channel`、`by_template`、`by_backend` 只统计过滤后剩下的行。它不调用模型，不调用 `build_prompts()` 或 `prepare_generation()`，不重新抽取，不重算量表，不重跑风险规则，不去读 Brief 文件，也不写文件。这些行是生成器当时记下的提示词，不是重新拼出来的模板，不是离线内容分，也不是投放转化率。

`mcw reports` 清点选中版本里已经保存的 Markdown 报告，也就是当时写下的 `report.md`。审阅人不用打开文件也能读到这份报告。默认扫描每条运行的最新版本，选版规则和 `mcw list-runs` 相同（版本号最大；并列时保留更靠后的那条）。`mcw reports <run> [--version v1]` 只读一个版本。它先读 `manifest.json` 和 `versions.json`，再读该版本的 `report.md`。每个版本一行，不是每份草稿一行。文件缺失、读不出来，或路径不是普通文件时，这次运行仍然算在加载数里，记为没有报告，不会编一份，也不会调用 `render_report()`。能读到的 `report.md` 就算有报告，空文件也算。正文按 UTF-8 原样抄下，不删首尾空白，也不改写；文件末尾没有换行就保持没有。`n_chars` 是这份字符串的字符数，空文件是 0。它不解析 Markdown，不用 `scores.json`、`drafts.json`、`checklist.json` 或模板去补正文、分数、发现或确认。`backend` 和 `model` 只在版本索引或 `manifest.json` 里已经是字符串时抄下，索引优先，再退到 manifest，都没有就留空，不会从报告正文里现编。这一行不带离线总分。`--brief` 精确匹配索引上的 Brief id，和 `mcw facts` 用的是同一个字段。`--channel` 接受规范渠道 id（`xiaohongshu`）、中文渠道名（`小红书`），或 `CHANNEL_ALIASES` 里的别名（例如 `xhs`）。旧索引没有渠道时是 `unknown`，只匹配 `unknown`。这些条件同时生效。没有命中时打印 `没有报告`，退出码仍是 0。加载到的版本里本来就没有可用报告，或存档是空的、只剩无效目录时，也是这一行。无效运行目录记入 skipped，文本模式在 stderr 打印 `跳过无效运行目录`，命令仍退出 0。有报告和没有报告的运行数在过滤之前就算好；`listed`、`by_brief`、`by_channel`、`by_backend` 只统计过滤后剩下的行。它不调用模型，不调用 `render_report()`，不重新抽取，不重算量表，不重跑风险规则，不去读 Brief 文件，也不写文件。这些行是已保存的 Markdown 报告，不是重新渲染出来的报告，不是离线内容分重算，也不是投放转化率。

## 六则中文 Brief

| 文件 | 渠道 | 这条 Brief 在管什么 |
| --- | --- | --- |
| `briefs/sunscreen-xhs.yaml` | 小红书 | 防晒规格可以写，医疗级美白不能写 |
| `briefs/coffee-wechat.yaml` | 微信公众号 | 烘焙日期和配送，不写成保健品 |
| `briefs/fitness-douyin.yaml` | 抖音 | 短钩子，不承诺瘦 |
| `briefs/creditcard-official.yaml` | 官网 | 权益以费率表和审批为准 |
| `briefs/kidsnack-ecommerce.json` | 电商详情 | 年龄和过敏原；「配料表第一位」是原料顺序 |
| `briefs/notebook-weibo.yaml` | 微博 | 短帖，不写成学习效果承诺 |

字段是 `product`、`audience`、`channel`、`conversion`、`constraints`。`constraints` 里有 `must_include`、`must_avoid`、`forbidden_claims`、`regulatory_notes`。

## 目录

```text
briefs/                 示例 Brief
src/mcw/schema.py       YAML/JSON 校验
src/mcw/briefs_inventory.py  Brief 文件清点
src/mcw/stages/         extract / generate / risk_check / confirm
src/mcw/risk/rules.py   绝对化、夸大、声明、渠道形态
src/mcw/scoring/        量表和版本对照
src/mcw/llm/            MockGenerator 与 OpenAI 兼容客户端
src/mcw/fixtures/       mcw score --fixtures 的冻结稿
examples/               快速开始、续写、Python API
docs/lab-zh.md          量表实验
```

## 可选的在线模型

```bash
export MCW_LLM_API_KEY=sk-...
export MCW_LLM_BASE_URL=https://api.openai.com/v1
export MCW_LLM_MODEL=gpt-4o-mini
python3 -m mcw run briefs/coffee-wechat.yaml --run-id coffee-live
```

只要带了 `--mock`，就不会访问网络。密钥只放在 `Authorization` 头里，不写入提示词和 `.mcw/`。在线生成不保证逐字复现；量表仍然只看最终正文，所以打分可以复现。

`MockGenerator` 是给演示和 CI 用的确定性模板，卖点按原句填入。它不是文案质量的上限。更顺的句子交给兼容接口。

## 开发与许可

```bash
python3 -m pip install -e ".[dev]"
pytest -q
```

GitHub Actions 在 Python 3.11 和 3.12 上跑 pytest，再跑一遍 `mcw run --mock`、`mcw score --fixtures`、`mcw list-versions`、`mcw compare`、`mcw list-briefs`、`mcw list-runs`、`mcw stats`、`mcw failures`、`mcw list-findings`、`mcw list-drafts`、`mcw show`、`mcw facts`、`mcw scores`、`mcw approvals`、`mcw prompts` 和 `mcw reports`。贡献方式见 [CONTRIBUTING.md](CONTRIBUTING.md)。

[MIT](LICENSE)
