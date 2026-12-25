# 外部语料的离线验收

原有 392 条主语料继续用于快速回归。原有 Luna Low 小样只有两份文档，能检验调用和评分流程，
无法说明哪种格式的译文质量更高。本轮从十个公开来源导入 28,437 条记录，测量十种格式的
原文回读、单次编辑、参考译文回填和提示词长度。全程未调用翻译模型。

[复测报告](../benchmark/external-v1.1/report.md) · [失败包归因](external-failures-zh.md) · [按领域拆分的结果](../benchmark/external-v1.1/summary.json) · [下载清单](../configs/external-v1.json)

## 复现

在仓库根目录使用 Python 3.11 以上版本。记录结果时使用 Python 3.13、
cliff-python 本地修复提交 `9f77111a067b9f1714c3e35376aa2d4cf14ab84f`
和 [CLIFF 规范](https://github.com/cliff-format/cliff/commit/d82afc0115f055e1d41d604a07f3889d87fa448d)。
按 [README](../README.md) 放置相邻仓库。先阅读下表中的上游使用条件。

~~~sh
python -m pip install -e ".[external]"
python -m clarion accept external fetch
python -m clarion accept external run --jobs 4
python -m clarion accept external verify --jobs 4
~~~

- `fetch` 只获取数据文件和 o200k_base 词表。缓存默认位于 `.clarion-cache/external-v1` 和
  `.clarion-cache/tokenizers`。20 个数据文件共 21,280,659 字节。下载或读取时都核对长度和
  SHA-256。已有文件校验失败则停止。GitHub 主地址不可用时，可按固定 blob 读取相同字节。
- `run` 和 `verify` 离线运行。默认分别写入 `results/external-v1.1-run` 和
  `results/external-v1.1-verify`。复跑时用 `--out` 指定新的空路径，程序不会覆盖已有目录。
  `--cache` 可指定独立的语料缓存。若更换分词表位置，需设置 `TIKTOKEN_CACHE_DIR`。
- `verify` 从原始文件重新计算报告和摘要，并核对四个本地明细文件的摘要。
  复现已知失败也能通过验证。要让任何损失阻止验收，加 `--require-clean`。
  复测有 2 个包至少一项失败，因此严格验收返回 1。缺少输入、版本不匹配或校验失败返回 2。
- `python tools/check.py` 中的回归测试用合成样例检查导入边界、失败记账和公开摘要，
  不会下载第三方内容。要独立验证全部外部数据，仍需运行上述 `verify`。
- 本轮只提交聚合表、代码和清单。`rows.jsonl` 记录来源行号或键、原文、参考译文、标注、组和包内 ID。
  `audit.jsonl` 记录每包的检查、提示词摘要和 token。`review.jsonl` 标记需复核的条目。
  `overlap.jsonl` 记录诗句和整诗的关联。明细和原始文本保留在本地，不要上传到公开仓库。
  本项目许可证不替代上游条件，开展商业使用、再分发或第三方处理前需逐项核实。

## 来源和证据

方向按实际取用的字段标记，中文统一用 zh-CN，英文统一用 en-US。语言标签不表示地域鉴定。
下表的作者说明和项目许可均指上游声明。条数是本次读取的结果。未对所有译文进行独立人工复核。

| 类别与方向 | 来源与取样 | 证据及限制 |
|---|---|---|
| 传统诗歌 · 中译英 | [PoetMT 论文](https://aclanthology.org/2025.emnlp-main.1678/) 和 [all_poems](https://github.com/andongBlue/PoetMT) 中的唐诗、宋词、元曲 | 作者提供专家英译。790 条中唐诗 15 条、元曲 3 条缺原文，纳入 772 首。检查发现 67 条英译含中文注释标记。项目的 MIT 标记不单独证明每篇译文可再分发。 |
| 古诗句 · 中译英 | [THUNLP CCPM](https://github.com/THUNLP-AIPoet/CCPM) 验证集 2,720 题 | 按正确选项取诗句。现代汉语释义保留在本地，干扰项不入样。无英文译文，仅用于结构测试和后续盲审。 |
| 古籍 · 中译英 | [古籍对照库](https://github.com/Lyrapower/earth-online-guide) 中《道德经》81 章、《庄子》33 章、《孙子兵法》13 篇 | 据上游来源说明，前两部取自 James Legge 1891 年译本，后一部取自 Lionel Giles 1910 年译本。上游标注文本集为 CC0。按章拼接双方段落，不假设逐句对应。 |
| 网络梗 · 中译英 | [B 站 Meme Translation Bench](https://huggingface.co/datasets/IndexTeam/Meme-Translation-Bench) 的 3,638 个用例 | 703 个词、857 个义项。[标注说明](https://github.com/bilibili/Index-Translate/blob/main/benchmarks/meme/README.md) 描述模型辅助和专家复核。分级候选只适用于义项。CC BY-NC 4.0。 |
| 专业术语 · 英译中 | [机器之心 AI 术语库](https://github.com/jiqizhixin/Artificial-Intelligence-Terminology-Database) 总表 2,442 行 | 专家参与编订。保留并列译名和缩写。只能核验术语，不能替代整句译文。CC BY-NC-SA 4.0。 |
| 医学论文 · 英译中 | [ParaMed](https://github.com/boxiangliu/ParaMed) 公开包的 NEJM 官方测试切分 2,102 对 | 来源为期刊双语文章，句对经自动对齐。保留上游分词标记，按行严格配对。此切分没有可恢复的文章 ID。原文及译文受期刊使用条件约束。 |
| 中文论文摘要 · 中译英 | [CSL 论文](https://aclanthology.org/2022.coling-1.344/) 及[标题生成测试集](https://github.com/ydli-ai/CSL) 中 1,000 篇摘要 | 仅导入中文摘要。标题与英文译文无关。无英译，保留为长文本压力测试。 |
| 日常对话 · 英译中 | [XDailyDialog](https://aclanthology.org/2023.acl-long.684/) 的 [test_human 文件](https://github.com/liuzeming01/XDailyDialog) | 996 段日常对话、7,716 轮。采用人工标注版，核对每段主题、动作、情绪序列、轮数，去掉分隔符周围的空格。语料为 CC BY-NC-SA 4.0。 |
| 影视剧情 · 英译中 | [CPCC 的 BMELD](https://github.com/XL2248/CPCC) 测试表，274 段、2,601 轮 | 取英语台词及人工中文译文，保留说话人和剧集索引。影视对白有剧本来源，不能代替日常对话。原剧文本另受权利限制。 |
| 游戏剧情 · 英译中 | [The Battle for Wesnoth](https://github.com/wesnoth/wesnoth) 的 [简中本地化](https://gettext.wesnoth.org/?lang=zh_CN&version=master&view=langs) | 取 did、ei、httt、low、nr、utbs 六个战役的 PO。仅保留已译、非模糊、非废弃、非复数的 `[message]` 共 5,319 条，排除 2,742 条其他记录。保留变量和标记。项目采用 GPL-2.0-or-later。 |

## 如何解释结果

1. 保留上游顺序和重复轮次。每首诗、每章古籍、每篇摘要、每段日常或影视对话单独成包。
   梗按词分组，游戏按首个来源文件分组。分组内最多 20 条，整段对话不拆。
   术语、古诗句和医学句对按原顺序每 20 条装包。这些人工分包没有作品级独立性。
2. 仅为重复检测做 Unicode NFKC、大小写折叠和空白合并。27,883 种规范化原文中，
   80 种有多种对译。与原 392 条主语料的规范化整条匹配数为 0。
   另外，取至少 6 个汉字的 CCPM 诗句，忽略非汉字，再查找整诗中是否包含该句。
   144 条诗句在 94 首整诗中出现。这项检查不能排除近义改写、异体字或模型训练污染。
3. 从同一份无译文的文档生成十种待译文件。两种提示共用相同资源，带上下文时另附领域、
   作者、说话人或文本类型等有限信息。释义、答案和参考译文独立存储。梗测试未附视频说明，
   本轮不复刻上游的语义评分。读回采用项目的严格方言，禁用剥离外层文本和自动修复。
   按顺序精确比较标识符与原文，双语格式还须保持译文为空。
4. 原文通过后，重新打开实际文件，在最后一条文本末尾追加 ` [v2]`，再写出并核对所有文本。
   编辑成功只覆盖这种改动。原文失败的包保留在总数内，不计为编辑通过。
   另对有参考译文的 2,721 包独立执行回填，按原有交付契约校验并逐项匹配译文和顺序。
   CLIFF 还需在保留上下文的情况下通过语义及再次序列化检查。
5. CLIFF 的 `screen-04126` 和 `screen-04202` 涉及 BMELD 的 `167-13` 和 `243-3`，
   均因孤立右花括号触发 ICU 检查。已修复 Fluent 的空白和多行问题、Android 注释的 XML 语法问题，
   并用 Fluent 官方运行库和 libxml2 分别复核文本。
   保留所有失败，不对某一种格式单独清洗输入。未用所有平台的原生构建器交叉验证。
   零失败只说明当前转换器在这些检查中保住了所测字段。

## 使用量和下一轮设计

按 `SHA-256("external/1/" + 包标识符)` 升序在每类取前 1、5 或 20 包，仅作预算情景。
全量遍历全部包。每包十种格式乘以裸文件和附简报两种输入。所有失败包也计入预算。
输入按 o200k_base 实际编码提示词，再加[上轮小样](../benchmark/luna-low-2026-12-25/report.md)
中无传输错误的 39 次调用的输入差额中位数。输出只用同一批记录的中位数作情景估算。
篇幅差异很大，单轮有参考译文的 54,420 个任务仅回填文件就占 31,775,578 token，
此数不含推理和无整句参考的任务。缓存、模型版本、并发和订阅额度均可能变化。

外部数据没有接入 `accept collect`。目前授权只包含本地测量。开展真实翻译前还有以下工作。

- [ ] 先核对使用授权和脚本残片，抽查对齐与译文质量。标注问题保留原始记录和修订记录。
- [x] 在同一批原文上验证 Fluent 和 Android 的适配器修复，保留两例 CLIFF 拒绝。
- [ ] 真实翻译时对每种格式同时公开全部输入的交付通过率，
      另列共同可用子集上的条件质量，防止筛掉难例后虚高。
- [ ] 冻结抽样、模型、最小有意义差异、检验功效与调用上限，单独取得真实调用确认。
      不用倒转同一对译来伪造双向独立样本。当前两个方向的领域分布不同。
- [ ] 诗歌和古籍按作品与关联片段、梗按词义及词族、聊天按对话、影视按剧集、
      游戏按战役分组。缺乏文章标识时，医学句对只给描述性结果。
      同一来源的重复或近重复文本留在同一划分。另备未公开、授权明确的留出材料。
- [ ] 文本对译可分领域报告 chrF++，术语检查可接受译名，梗按语境复核义项，
      诗歌另请双语评审盲评准确性、流畅度与诗意。公布分歧、失败和不确定性。
      证据不足时不做跨领域排名。
