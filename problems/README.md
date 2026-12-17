# 题库格式说明（v2 多知识点 + 哈希分片）

题目按教材目录组织，但不再按章节拆题文件。一道题可以属于多个知识点（知识点 = 原有小节，如 `1.2`），题目按 id 哈希分到 `shards/q_00.json` ~ `q_11.json`，每片约 150 题；知识点倒排索引写入 `kp_index.json`，写入时同步更新，服务读取时懒加载（首次访问才读文件，不在启动时加载）。

## 目录结构

```
problems/
├── taxonomy.json      # 章节 + 知识点（小节）分类表，含 aliases
├── manifest.json      # 分片数、next_id、各分片题数、更新时间
├── kp_index.json      # 知识点 id -> 题目 id 列表
├── shards/
│   ├── q_00.json
│   └── ...
└── README.md
```

## taxonomy.json

```json
{
  "version": 2,
  "title": "概率论与数理统计题库",
  "chapters": [
    {
      "chapter_id": "ch01",
      "number": 1,
      "title": "随机事件与概率",
      "knowledge_points": [
        {"id": "1.1", "title": "随机事件的概念", "aliases": []},
        {"id": "1.2", "title": "事件的关系与运算", "aliases": []}
      ]
    }
  ]
}
```

## 题目字段（shards/q_NN.json 中 questions[]）

```json
{
  "id": "ch01-q0001",
  "knowledge_points": ["1.2", "2.1"],
  "type": "single_choice",
  "difficulty": 3,
  "prompt": "题干（支持 Markdown + LaTeX）",
  "options": {"A": "选项内容", "B": "选项内容"},
  "answer": "A",
  "analysis": "解析",
  "stats": {"attempts": 0, "correct": 0, "last_attempt_at": null},
  "deleted": false,
  "created_at": "2026-12-17T21:00:00",
  "updated_at": "2026-12-17T21:00:00",
  "source": "Mufumoca/math",
  "topic": "细分类备注（可选）"
}
```

- `knowledge_points`：必填，1~6 个知识点 id（默认 1~4 个，第一个为主知识点）；章节归属由知识点反查；
- `id`：题目唯一 id；新题用 `q00001` 递增（`manifest.json` 的 `next_id`）；
- `type`：`single_choice` / `multiple_choice` / `true_false` / `fill_blank` / `short_answer`；
- `answer`：单选为选项键字符串；多选为键数组；判断为布尔；填空为字符串或字符串数组；解答为参考文本；
- `options`：仅选择题有；非选择题不写该字段；
- `deleted`：软删除标记，默认查询、抽题、预览都排除；`DELETE /api/problems/<id>` 只置为 `true`；
- `stats`：作答统计，`record_attempt` 更新、`reset_state` 清零；
- `source`：题目来源（原始题库为 `Mufumoca/math`，手动添加/导入题为 `null`）。

## 读写方式

- 代码统一通过 `prosta/problem_bank.py` 读写，不要直接改分片文件；写入会重写对应分片，并原子更新 `kp_index.json`、`manifest.json`；
- 筛选时知识点多选为“题目知识点与所选集合有交集”，章节筛选是“任一知识点属于该章”；可叠加题型、难度、关键词（题干/答案/解析/知识点标题与别名）；
- 预览弹窗支持按知识点多选筛选、手动添加题目（知识点多选、题型、难度、题干、选项、答案、解析）与软删除。
