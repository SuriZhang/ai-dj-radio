# radio/：v1 知识型音乐节目流水线

按 `radio-host-research/engineering/integration-plan.md` 和 `video-visual-design.md` 实现。旧的 `backend/` 先保留，M6 之后再删。

## 跑起来

```bash
pip install -r requirements.txt          # 另外需要 ffmpeg（带 libass）
python -m radio demo                     # 离线演示：假模型、假歌、假 TTS，出 final.mp3 + episode.mp4 + 发布包
python -m pytest                         # 测试（包括一次完整的离线出片）

# 真节目（M2 之后）
cp config/providers.example.yaml config/providers.yaml && cp .env.example .env   # 填 key
python -m radio new episodes/knowledge/ep001 --topic "..." --songs seeds.json
python -m radio run episodes/knowledge/ep001
python -m radio run episodes/knowledge/ep001 --from S5   # 改了写词 Skill，只重跑 S5 及之后
```

`RADIO_VIDEO_SCALE=0.25` 可以出小尺寸视频，调试时快很多。

## 每一步读什么、写什么

| 步骤 | 做什么 | 写出 |
|---|---|---|
| S1 | 策划（`planner` 角色 + radio-show-planner Skill） | `plan.json` |
| S2 | 歌曲核实：锁定身份和最早年份、找能放的音频（时长差 ≤5 秒）、同步歌词、封面、人声起止；不过的退回 S1 换歌 | `songs.json` |
| S3 | 资料卡（M1 只有 S2 核实过的元数据；M4 接检索和“两个来源”规则） | `cards.json` |
| S4 | 每首歌挑 2–3 条给写词 | `brief.json` |
| S5 | 写词（`writer` 角色 + ai-radio-host Skill），每段带 `card_refs` | `script.json` |
| S6 | 规则检查：未知标记、TTS 不友好、引用不在 brief 里、套话、时长、节目里提到 AI。不过的段单独重写，两轮还不过就改成沉默 | `checks.json` |
| S7 | 文本规范化 → 按长停顿和 300 字切块 → 中立标记翻成各家语法 → 合成（按文本哈希缓存） | `tts.json`、`tts/` |
| S8 | 摆放策略 → `timeline.json` → 分块渲染 → 两遍 EBU R128 标准化（-16 LUFS / -1 dBTP） | `timeline.json`、`final.mp3`、`chapters.json` |
| S8.5 | 画面时间线（只描述什么时候显示什么） | `visual.json` |
| S9 | 音频检查：时长、响度、真峰值、意外静音、人声上音乐是否压够 | `audio_checks.json` |
| S9.5 | 背景 + 标志物 + 封面 + 波形 + ASS 文字层 → ffmpeg | `episode.mp4` |
| S10 | 发布包：标题、简介（歌单、来源、AI 标注）、分段时间、SRT、封面、`ai_label` | `publish/` |

每一步只看文件，所以任何一步都能单独重跑。`state.json` 记每步状态和耗时，`cost.json` 按角色、按步骤记钱，超过 `budget.per_episode_usd` 就停下并说明是哪一步。

## 不写死服务商

代码里只出现角色（`planner`、`writer`、`researcher`、`extractor`、`checker`、`translator`、TTS 的 `host`），厂商和模型只写在 `config/providers.yaml`。现有适配器：Anthropic（官方 SDK，系统提示词走提示词缓存）、OpenAI 兼容（DeepSeek、通义、豆包、本地）、Fish / 豆包 3.0 / MiniMax TTS，以及全套离线假实现。

写词只用中立标记：`[pause:0.6]`、`[laugh]`、`[chuckle]`、`[sigh]`、`[breath]`、`[style:soft]`。`radio/providers/markers.py` 按 E7 对比表翻成各家语法；没有秒级停顿的（Fish、豆包），超过 1.5 秒的停顿会拆成两次请求，由混音插入精确的静音。

## 混音：换节目只改 `show.yaml`

三层：内容（`script.json`）→ 摆放（`radio/mix/placement.py`）→ 时间线（`timeline.json`）→ 渲染（`radio/mix/render.py`，不知道节目类型）。

现有策略：`over_intro`、`over_outro`、`split`、`standalone_bed`、`standalone_dry`、`silence`。加新策略就是在 `placement.py` 里加一个函数并用 `@strategy("名字")` 注册，渲染器和其他策略不用动。`shows/knowledge/show.music_first.yaml` 是同一份歌和稿子的“音乐优先”版本，测试里验证了只改配置、不改代码就能换风格。

歌曲永远完整播放：没有任何策略会剪歌。

## 现在还是假的（后面的里程碑）

- M2：MusicBrainz / yt-dlp / LRCLIB / Cover Art Archive 的真实后端（`music:` 配置项），50 首歌的准确率测试。云端容器连不上这些服务，需要在 Suri 的电脑上跑。
- M3：两个 Skill 放进 `skills/`（`radio/prompts.py` 已经会读 `skills/<名字>/SKILL.md` 并记版本哈希），第二个模型做替换测试和转述检查，接回归测试。
- M4：检索 Agent、两个来源规则、卡库、讲过账本。
- M5：真 TTS（Fish 默认），语音识别回读和发音词典。
- M6：选歌图游走（ListenBrainz / Discogs / Last.fm），B 站发布。
