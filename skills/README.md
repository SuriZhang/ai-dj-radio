# Skills

The pipeline sends these files to the model as the system prompt (S1 planner, S5 writer, regression judge).
Each episode records the short hash of the text it used (`plan.skill_version`, `script.skill_version`),
and `radio regress` stores outputs under that hash, so a change to any file here is a new version.

| Folder | Used by | Source |
|---|---|---|
| `radio-show-planner/` | S1 `planner` role | `radio-host-research/skill/radio-show-planner/SKILL.md` (2026-12-01) |
| `ai-radio-host/` | S5 `writer` role | `radio-host-research/skill/ai-radio-host-single/SKILL.md` (2026-12-01, appendices inlined) + the 资料卡 section added for the knowledge show (integration plan §5.5) |
| `radio-show-evaluator/` | `judge` role in `radio regress` | `radio-host-research/skill/radio-show-evaluator/SKILL.md` (2026-12-01) |

The skills' own "输出格式" sections describe a Markdown layout for people. In the pipeline,
`radio/prompts.py` appends a short pipeline note that maps that layout to `plan.json` / `script.json`;
the skill text itself is not rewritten. Before switching any role to another model, run `radio regress`
(integration plan §7.5).
