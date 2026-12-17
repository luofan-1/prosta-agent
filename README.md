# 概率论与数理统计教学智能体 Prosta Agent — 技术文档

## 1. 项目介绍

> 项目仓库：[prosta-agent](https://github.com/luofan-1/prosta-agent)

面向概率论与数理统计课程的教学辅导 Agent。

1. **分析**：读取章节熟悉度与作答历史，判断当前水平与目标难度
2. **出题**：从本地题库按章节、小节、题型、难度抽题
3. **引导**：学生求助时按规则给出最小必要提示，而不是直接给答案
4. **评分**：批改/记录作答后更新章节熟悉度 S、作答次数 n 和题目统计
5. **积累**：学生发来的新题、模型自己出的题都先写入题库，同时还有 pdf、图片导入题目的功能，扩大可练习的题量
6. **复盘**：通过掌握度查询和对话分析，给出整体学习情况与下一步建议

核心设计原则：

- **模型负责教学表达与判断对错，工具负责读写题库与学习状态**：模型不自行计算掌握度，S/n 变化统一走 `feedback.judge()`
- **按情况决定是否指导、如何指导**：结合熟练度、难度、思考时间、是否求助/坚持，选择 `let_try` 到 `give_answer` 的最小必要帮助，提示次数有限
- **数据驱动出题与复盘**：S/n、单题统计与历史记录决定目标难度、抽题权重，并支撑掌握程度分析
- **注重题目训练，题库持续增长**：以 [Mufumoca/math](https://github.com/Mufumoca/math) 为原始题源，新题（含发来的题与导入题）先入库再作答
- **状态本地持久化**：对话、附件、学习进度缓存，便于复盘

---

## 2. 教学功能总览

| 功能 | 触发方式 |
|---|---|
| 章节打分（熟悉度 S / 次数 n） | 每次记录作答 |
| 引导式提示决策 | 学生问题目/要提示/坚持要答案 |
| 目标难度与抽题 | 学生要练习题、模型主动出题 |
| 题目分析（单题统计、重复检测） | 作答记录、抽题权重 |
| 章节/整体掌握程度分析 | 学生问学习情况、模型主动复盘 |
| 题库管理与预览 | 侧边栏「题库预览」、网页搜索筛选 |
| 新题入库 | 学生直接发题、模型出题 |
| 题目批量导入 | 侧边栏「导入题目」上传图片/PDF |
| 答疑与附件阅读 | 对话框文字/图片/PDF |
| 重置学习进度 | 侧边栏按钮或 API |

---

## 3. 章节打分系统

### 3.1 状态模型

每章维护两个核心量，保存在 `state/mastery.json` 的 `chapters` 中：

- `S`：章节熟悉度，0~100，初始 **50**；
- `n`：该章已记录作答次数，初始 0；
- `last_attempt_at`：最近一次作答时间。

此外还保存：

- `attempts[]`：每次作答的完整快照（时间、题目 id、章节/小节、难度、结果、耗时、提示数、是否重复、S 前后变化）；
- `hint_counts{}`：当前处于“做错后待重试”的题目已用提示数（`wrong` 后保留，答对/看答案/超时后清除）。

### 3.2 目标难度

给定某章当前 S，目标难度由 `judge(S, n)`（`d=None` 模式）计算：

$$
\text{target\_difficulty}=\mathrm{clip}\left(\mathrm{round}\left(3+\frac{S-50}{16}\right),1,5\right)
$$

即 S=50 时目标难度 3；S 越高越偏向难题，越低越偏向基础题。`get_problem` 不传 `difficulty` 时即按此目标选难度（题库没有该难度时取最接近的可用难度）。

### 3.3 难度表与评分参数

> 本节及第 3.4、3.5 节出现的所有数值参数（初始 S、T_ref、G/L、阈值、评分系数、提示上限、重复窗口等）均定义在 `prosta/feedback_config.py` 中，调整规则只需修改该文件。

| d | 判断标准 | 答对增益系数 G | 失败扣分系数 L | 参考用时 T_ref |
|---|---|---:|---:|---:|
| 1 | 概念记忆 | 1.0 | 4.0 | 45s |
| 2 | 基础计算 | 1.5 | 3.0 | 75s |
| 3 | 综合应用 | 2.5 | 2.0 | 180s |
| 4 | 多步推理 | 3.5 | 1.0 | 300s |
| 5 | 高难/开放 | 5.0 | 0.5 | 450s |

### 3.4 一次作答如何改变 S

学生在对话里给出答案后，模型调用 `record_attempt(problem_id, outcome, t, hints)`。`outcome` 有四种：

- `correct`：在没看到答案的情况下做对
- `wrong`：做错但还没看到答案（之后还会继续尝试）
- `answer`：看了答案/讲解，或放弃（等价于不会）
- `timeout_answer`：超时并给出关键步骤后仍卡住，最终看了答案

`feedback.judge()` 的更新规则：

1. **学习率**：

   $$
   \eta=\mathrm{clip}\left(\frac{1}{1+n/15},0.35,1\right)
   $$

   练得越多单次影响越小，逐渐稳定。
2. **提示扣分**：在 `record_attempt` 时按“本次新增的提示数 `new_hints`”扣分，

   $$
   \text{hint\_penalty}=\min(S,\ 0.5\times \text{new\_hints})
   $$

   不乘 $\eta$；每题最多计 3 次。`tools.get_guidance` 只做决策不改 $S$，答对或看答案时一并结算。
3. **答对加分**（`outcome == "correct"`，先扣提示得到 $S_1=S-\text{hint\_penalty}$）：

   $$
   \Delta_+=\mathrm{clip}\left(G\cdot c_t\cdot c_h\cdot c_S\cdot c_{rep},\ 0,\ 8\right),\quad
   S_{\text{after}}=\mathrm{clip}(S_1+\eta\cdot\Delta_+,\ 0,\ 100)
   $$

   - $c_t$：耗时 $<0.4T_{\text{ref}}$ 记 0.6（太快可能蒙对，少加分），否则 1.0；
   - $c_h=0.7^h$：每题累计提示数 $h$；
   - $c_S=1+0.8\left(1-\frac{S_1}{100}\right)$：基础弱时答对奖励更多；
   - $c_{rep}$：重复题答对 $=0.2$；重复判定为“同题做过”或“10 分钟内做过同小节的题”。

4. **做错/看答案/超时扣分**：

   $$
   \Delta_-=\mathrm{clip}\left(L\cdot c_f\cdot c_S^-\cdot c_r,\ 0,\ 8\right),\quad
   S_{\text{after}}=\mathrm{clip}(S_1-\eta\cdot\Delta_-,\ 0,\ 100)
   $$

   - $c_f$：`wrong` $=0.5$、`timeout_answer` $=0.7$、`answer` $=1.0$；
   - $c_S^-=0.5+0.8\times\frac{S_1}{100}$：掌握越高，失败时扣得越多；
   - $c_r$：重复题失败 $=0.3$。

5. **边界与累计**：每次 `record_attempt` 都会把 `n` 加 1（`outcome=wrong` 也算一次），S 始终裁剪在 0~100。

`judge()` 返回完整结果：`p`（估计成功率）、`T_ref`、`target_difficulty`、`S_before`、`hint_penalty`、`outcome_delta`、`S_after`、`n_after`、`repeated`，`record_attempt` 把这些写进 `attempts[]`、更新题目 `stats` 并返回给模型用于后续讲解。

### 3.5 引导式教学（提示决策）

学生问题目、要提示或坚持要答案时，模型先调用：

```python
get_guidance(chapter_id, difficulty, t=已思考秒数, ask=True, insist=False, stalled=False)
```

`judge()` 引导模式先估计成功率：

$$
p=\frac{1}{1+\exp\left(-\left[\frac{S-50}{20}-0.8(d-3)\right]\right)}
$$

然后按优先级选动作：

| 条件 | action | 含义 |
|---|---|---|
| `insist=True` | `give_answer` | 学生坚持要答案 |
| `ask=False` | `let_try` | 没求助，先让学生自己做 |
| $t\ge1.5T_{\text{ref}}$ 且 `stalled=False` | `key_steps` | 超时先给关键步骤，要求再想 $0.5T_{\text{ref}}$ |
| $t\ge1.5T_{\text{ref}}$ 且 `stalled=True` | `give_answer` | 提示/超时后仍卡住，给完整解答 |
| $t\ge0.6T_{\text{ref}}$ | `give_answer` | 思考时间已够，给答案 |
| $d\ge4$ 且 $p<0.25$ | `key_steps` | 太难，只给关键步骤 |
| $d\le2$ 且 $p\ge0.6$ | `minimal_hint` | 基础题且水平够，只给最小提示并要求再想 $0.5T_{\text{ref}}$ |
| $3\le d\le4$ 且 $p\ge0.3$ | `step_hints` | 给分步提示 |
| 其他 | `minimal_hint` | 默认最小提示 |

同时返回 `min_think`（提示后建议再思考的秒数）和 `reason`，系统提示词要求模型严格按返回的 `action` 执行；学生在提示或第一次超时后仍卡住时，模型再次调用应传 `stalled=True`。详细规则见 `feedback_system.md`。

---

## 4. 题目抽取与题目分析

### 4.1 抽题策略（`get_problem`）

参数：`chapter_id`、`knowledge_points`（知识点 id 数组，可多选）、`difficulty`、`type`、`exclude_ids`、`count`（1~10）。

- `chapter_id` 匹配“任一知识点属于该章”的题；`knowledge_points` 匹配“与所选知识点有交集”的题；
- 未指定 `difficulty` 时按目标章节掌握度算目标难度，并在候选题目可用难度里取最接近的；
- 抽题权重：

  $$
  \text{weight}=\frac{1}{1+\text{attempts}}\times\left(1+\frac{\text{wrong}}{\text{attempts}}\right)
  $$

  （未做过时第二项取 1）

  即做题次数越少越容易被抽到，错过比例越高越优先；
- 用加权随机不放回抽取 `count` 道，返回每题完整字段（题干、选项、答案、解析、stats）。`exclude_ids` 可避免同一轮重复抽到同一题。

### 4.2 单题作答记录与统计（`record_attempt`）

- 校验题目存在、`outcome` 合法、$t\ge0$、$h\in[0,3]$；
- 题目可含多个知识点：把 `knowledge_points` 去重映射为涉及章节 `chapter_ids`，对每个章节分别调用 `judge()` 更新 S/n（同一章一次作答只计一次），写入 `state/mastery.json`；返回主知识点章节的 `mastery` 以及全部章节的 `masteries`；
- 同步更新题目对象里的 `stats`：`attempts`、`correct`、`last_attempt_at`（写回对应哈希分片）；
- 自动识别 `repeated`：本题之前做过，或 10 分钟内做过共享至少一个知识点的题（`state.attempts` 最近记录扫描）；
- `attempts[]` 记录 `knowledge_points`、`chapter_ids` 以及各章节的 `S_before/S_after`；
- `hint_counts` 维护当前题的累计提示数，避免模型重复传参时重复扣分。

这些数据构成“题目分析”的基础：

- **题目层面**：每题有 `attempts / correct / last_attempt_at`，可看出哪些题高频、哪些题反复错；
- **作答过程层面**：`attempts[]` 记录每次的时间、耗时、提示、结果、重复标记与 S 变化，可用于复盘某章是“不会”还是“粗心/超时”；
- **抽题层面**：历史统计直接反馈到下一次抽题权重。

### 4.3 整体掌握程度分析（`get_mastery`）

- `get_mastery()` 不传参数返回全部章节：`chapter_id`、`title`、`S`、`n`、`last_attempt_at`；
- 传 `chapter_id` 只返回该章；
- 模型在回答“分析学习情况/接下来学什么”类问题时调用 `get_mastery`，结合 `attempts` 中的历史表现给出薄弱章节、建议难度和复习顺序；前端欢迎页也提供「学习情况分析」快捷入口；
- 目前没有单独的统计图表页面，整体分析通过对话 + 掌握度数据完成；如需扩展，可直接读取 `state/mastery.json` 做看板。

### 4.4 新题先入库规则

系统提示词规定：**只有本轮通过 `get_problem` 或 `add_problem` 得到的 `problem_id` 才算合法题库题**。因此：

- 学生直接发来的文字题/图片题，模型必须先 `add_problem` 入库，再用返回的 `problem_id` 调 `get_guidance` / `record_attempt`；
- 模型自己出的练习题同样先入库；
- 禁止拿一个不相关的题库 id 去记录作答。

---

## 5. 题库系统

### 5.1 来源与构成

- 原始题库来自开源项目 **Mufumoca/math**（概率论与数理统计部分），按本项目的章节与知识点（小节）结构重新组织；
- 后续通过网页「导入题目」从 PDF/图片识别出的新题、以及模型与手动新增的题目也追加到同一题库；
- 分为 9 章（`ch01` ~ `ch09`），对应教材目录，每章再分若干知识点；题量随导入与新增持续增长。

### 5.2 题目属性

一道题可以涉及多个知识点（知识点 = 小节），支持跨章，不再强行归到单个小节；题目类型支持单选、多选、判断、填空、解答五种，每题带难度 1~5、题干（Markdown + LaTeX）、选项（选择题）、答案、解析和作答统计；删除采用软删除，默认不显示在预览和抽题中。

### 5.3 题库功能

- **抽题**：可按章节、知识点（多选）、难度、题型筛选并加权抽取，优先未做过的题和以前做错的题；未指定难度时按章节掌握度选择目标难度；
- **新题入库**：学生直接发来的题、模型自己出的题、手动添加和批量导入的题都会先入库，再用于作答记录与讲解；
- **预览与筛选**：侧边栏「题库预览」可按章节、知识点多选、题型、难度和关键词筛选，题卡展示全部知识点、题干、选项，答案与解析默认折叠；
- **手动添加**：「添加题目」表单填写知识点（可多选）、题型、难度、题干、选项（每行 `A. 内容`）、答案和解析；
- **软删除**：题卡上的「删除」只做标记，题目统计保留，可从数据恢复；
- **进度重置**：重置学习进度时同时清空所有题目的作答统计。

### 5.4 题目导入

侧边栏「导入题目」支持上传图片或 PDF：

1. 附件先缓存到服务端临时目录；
2. 模型识别题目内容——PDF 可按需抽取文字，扫描页或公式乱码时可自行渲染对应页看图；
3. 模型逐题选择 1~4 个知识点、题型和难度，并写入题干、选项、答案与解析，题目直接进入题库；
4. 导入弹窗实时显示模型思考与工具调用过程，完成后显示成功/失败数量，并删除临时缓存文件。

说明：部分历史题目在入库时把整段中文题干包进了公式环境，属于题库数据格式问题；预览端已将公式块左对齐并允许超宽滚动。

---

## 6. 答疑对话与附件

- 对话教学由系统提示词约束：章节/小节目录、难度标准、何时调用 `get_mastery / get_guidance / get_problem / record_attempt / add_problem`、提示最多 3 次且先给最小帮助、答后要求学生复述/继续等；
- 用户上传的图片直接作为多模态输入；PDF 走模型工具 `read_pdf`：
  - `read_pdf(filename, pages?, render?)`：按本轮白名单读取已缓存 PDF；
  - `render=false`：用 `pypdf` 按页抽文本（最多 50 页、总长 20000 字），空文本页会提示模型改用 `render=true`；
  - `render=true`：用 `pymupdf` 以 120 DPI 渲染指定页（每份最多 10 页，默认前 5 页），缓存到 `uploads/_rendered/<stem>_pN.png`；渲染结果由 `ai._run` 以一条带 `image_url` 的 user 消息回注给模型；
  - 本轮读过的页码/是否渲染记入 `context["reads"]`，普通对话写入 `conversation.json` 的 `pdf_reads`，下一轮重放历史时按记录重新抽文本/渲染；
  - 服务端会在本轮用户消息后附一行附件清单，提示模型先调用 `read_pdf` 再回答。
- 导入流程同样复用 `read_pdf`，因此扫描版 PDF 和“文字层公式乱码”的页都能由模型自行决定渲染哪几页。

---

## 7. 数据存储汇总

| 路径 | 内容 |
|---|---|
| `problems/taxonomy.json` | 章节 + 知识点（小节）分类表与别名 |
| `problems/manifest.json` | 分片数、`next_id`、各分片题数、更新时间 |
| `problems/kp_index.json` | 知识点 → 题目 id 倒排索引 |
| `problems/shards/q_NN.json` | 题目分片（按 id 哈希，约 150 题/片），含选项、答案、解析、stats、deleted |
| `state/mastery.json` | 章节 S/n、作答历史、提示计数 |
| `state/conversations/<id>/conversation.json` | 对话消息、附件引用、`pdf_reads` |
| `state/conversations/<id>/uploads/` | 上传的图片/PDF 与 `_rendered/` 渲染缓存 |
| `state/imports/<id>/uploads/` | 导入临时缓存（结束即删） |
| `state/logs/prosta_YYYYmmdd_HHMMSS.log` | 每次启动 `app.py` 新建的日志文件 |

---


# 附录：技术实现

## A.1 技术栈

| 类别 | 选型 |
|---|---|
| 模型接入 | OpenAI 兼容 SDK（`openai`），默认 `.env` 使用 `deepseek-flash`，开启 `thinking` 并流式返回 `reasoning_content` |
| Web 后端 | Flask，NDJSON 流式响应 |
| 前端 | 原生 HTML/CSS/JS；`marked` 渲染 Markdown，KaTeX（CDN）渲染公式；GitHub 风纯色界面 |
| 文件解析 | `pypdf`（PDF 文字层）、`pymupdf`（页数读取与页面渲染） |
| 配置 | `python-dotenv` |

`.env`：`PROSTA_API_KEY`、`PROSTA_BASE_URL`、`PROSTA_MODEL`、`PROSTA_SEARCH_API_KEY`（`web_search` 调博查 API）。

## A.2 目录结构

```
prosta/
├── app.py                  # Flask 入口、全部 HTTP API、日志初始化
├── cli.py                  # 原始命令行 demo
├── requirements.txt
├── README.md               # 本文档
├── problems/               # 题库与 README
├── prosta/
│   ├── ai.py               # 模型调用、流式、工具循环、图片回注
│   ├── prompt.py           # 系统提示词（动态读取章节目录）
│   ├── tools.py            # 8 个模型工具
│   ├── feedback.py         # 单一纯函数 judge()
│   ├── feedback_config.py  # 教学评分/引导/难度表的全部可调参数
│   ├── problem_bank.py     # 题库管理
│   ├── conversations.py    # 对话持久化、上传、PDF 元数据/文本/渲染
│   └── reset_state.py      # 重置学习进度与题目 stats
├── state/                  # 缓存数据，mastery.json / conversations / imports / logs
├── static/css/style.css
├── static/js/app.js
└── templates/index.html    # 网页 UI 主界面
```

## A.3 模型调用与工具循环（`prosta/ai.py`）

- `init_client(...)` 初始化 OpenAI 客户端与消息列表（system prompt + 历史）；
- `_stream_completion()` 流式请求，累计 `reasoning_content`、`content`、`tool_calls`，发出 `reasoning_delta` / `answer_delta`；
- `_run(..., tools=None, context=None)`：
  - 单次最多 `maxn_iter = 50` 轮工具循环；
  - 未授权工具硬拦截，返回错误文本而非执行；
  - 工具结果以 `role: tool` 追加；若工具向 `context["images"]` 登记了渲染页（`read_pdf render=true`），本轮所有 tool 消息之后追加一条带 `image_url` 的 user 消息；
  - `tool` 参数解析失败时目前降级为 `{}`（会表现为 `bad arguments`）。
- 事件：`reasoning_delta`、`answer_delta`、`tool_call`、`tool_result`，Web 层再补 `conversation` / `stage` / `done` / `error`。

## A.4 HTTP 接口（`app.py`）

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/` | 网页主界面 |
| POST | `/api/chat` | 同步对话 |
| POST | `/api/chat_stream` | 流式对话（NDJSON） |
| GET/POST | `/api/conversations` | 对话列表 / 新建 |
| GET/DELETE | `/api/conversations/<id>` | 读取 / 删除对话 |
| POST | `/api/conversations/<id>/uploads` | 上传图片/PDF（≤50MB） |
| GET | `/api/conversations/<id>/files/<name>` | 读取已上传文件 |
| GET | `/api/problems` | 题库预览/多知识点筛选/搜索/分页 |
| GET | `/api/problems/<id>` | 单题详情 |
| POST | `/api/problems` | 手动添加题目 |
| DELETE | `/api/problems/<id>` | 软删除题目 |
| POST | `/api/import_problems` | 后台导入题目（NDJSON） |
| POST | `/api/reset_chat` | 重置模型对话历史 |
| POST | `/api/reset_state` | 重置学习进度与题目 stats |

## A.5 运行与配置

通过 `.env` 文件添加环境变量
```.env
PROSTA_API_KEY="模型的 openai api key"
PROSTA_BASE_URL="模型的 base url"
PROSTA_MODEL="使用的模型, 如 deepseek-flash"
PROSTA_SEARCH_API_KEY="博查 api key"
```

```bash
python -m pip install -r requirements.txt
python -X utf8 app.py            # 默认 127.0.0.1:5000
python -X utf8 app.py --host 0.0.0.0 --port 8080
python -X utf8 cli.py            # 命令行 demo，:q 退出
```

- 每次启动 `app.py` 在 `state/logs/` 新建 `prosta_YYYYmmdd_HHMMSS.log`，同时输出到终端；
- 修改后端 `.py` 需重启；模板自动重载，静态 JS/CSS 强刷即可；Flask 开发服务器仅适合本机/内网。


## A.6 题库

### 存储结构（多知识点 + 哈希分片 + 倒排索引）

```
problems/
├── taxonomy.json      # 章节 + 知识点（小节）分类表，含 aliases
├── manifest.json      # 分片数（12）、next_id、各分片题数、更新时间
├── kp_index.json      # 知识点 id → 题目 id 列表（写入文件，懒加载）
├── shards/q_00.json ... q_11.json   # 题目按 id 哈希分片，每片约 150 题
└── README.md          # 字段与题型规范
```

`taxonomy.json` 每章含 `chapter_id`、`number`、`title`、`knowledge_points[{id,title,aliases}]`，知识点 `id` 沿用原小节编号（如 `1.2`）。题目只存 `knowledge_points`，章节归属由知识点反查。

题目字段：

| 字段 | 说明 |
|---|---|
| `id` | 题目唯一 id；新题 `q00001` 递增（`manifest.next_id`） |
| `knowledge_points` | 必填，1~6 个知识点 id；第一个视为主知识点 |
| `topic` | 细分类备注（可选） |
| `source` | 题目来源（原始题库为 `Mufumoca/math`，新题为 `null`） |
| `type` | 5 种题型之一 |
| `difficulty` | 1~5 |
| `prompt` | 题干，支持 Markdown + LaTeX |
| `options` | 仅选择题有，`{"A": "...", ...}` |
| `answer` | 单选键字符串 / 多选键数组 / 判断布尔 / 填空字符串或数组 / 解答参考文本 |
| `analysis` | 解析，可为空字符串 |
| `stats` | `attempts`、`correct`、`last_attempt_at` |
| `deleted` | 软删除标记，默认查询/抽题/预览排除 |
| `created_at` / `updated_at` | 创建与最后修改时间 |

所有读写统一走 `prosta/problem_bank.py`：首次访问才懒加载 taxonomy/manifest/kp_index 与分片；写入只重写受影响分片，并原子更新 `kp_index.json` 与 `manifest.json`。筛选时知识点多选为与所选集合有交集（OR），章节筛选为任一知识点属于该章。

### 题库工具

- `add_problem`：参数 `knowledge_points`（1~4 个知识点 id），校验题型/选项/答案格式，自动生成 id、初始化 `stats`，写入分片并更新 `kp_index.json` / `manifest.json`；
- `get_problem`：按 `chapter_id`、`knowledge_points`（多选）、`difficulty`、`type`、`exclude_ids`、`count` 筛选并加权抽题（见第 4 节）；
- `reset_state.reset_state()`：重置学习状态时清零所有题目 `stats`（仅 API 使用，不暴露给模型）。

### 题库 HTTP 接口

- `GET /api/problems`：返回题库分类（`chapters` 及每个知识点题数）与筛选后的题目分页；参数 `chapter_id`（all 或 `chXX`）、`knowledge_point`（可重复/逗号分隔，多选 OR）、`type`、`difficulty`（1~5）、`q`（在 id/题干/答案/解析/知识点 id 与标题中搜索）、`include_deleted`、`limit`（默认 50，最大 200）、`offset`；
- `GET /api/problems/<id>`：单题详情；
- `POST /api/problems`：手动添加题目（JSON：`knowledge_points`、`type`、`difficulty`、`prompt`、`options`、`answer`、`analysis`）；
- `DELETE /api/problems/<id>`：软删除（`deleted=true`，索引同步移除）。

### 导入流程实现

1. 上传图片/PDF 缓存到 `state/imports/<import_id>/uploads/`；
2. 构建本轮附件白名单 `context["pdfs"]`（文件名 → 本地路径、页数），PDF 不由服务端预先解析；
3. 模型工具限制为 `IMPORT_TOOLS = [read_pdf, add_problem]`，按固定英文提示词识别题目并逐题调用 `add_problem`；
   - `read_pdf` 默认抽文字层文本；`render=true` 时把指定页渲染成图片，在下一轮以 user 消息附给模型；
4. NDJSON 事件流把阶段信息、思维链、工具调用过程实时推给前端导入弹窗；
5. 统计 `add_problem` 的 `tool_result`：返回含 `id` 的 JSON 计成功，否则计失败；
6. `finally` 中删除 `state/imports/<import_id>/`，最后发送 `done {imported, failed, reply}` 或 `error`。

## A.7 引用项目

- [**Mufumoca/math**](https://github.com/Mufumoca/math)：本项目 `problems/` 题库的原始来源，概率论与数理统计部分的题目按本项目的章节与知识点结构重新整理；后续通过网页导入、手动添加或模型新增的题目不属于该原始题库。
