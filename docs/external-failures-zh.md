# 外部语料的 706 个失败包

在相同的 28,437 条原始记录、4,560 个包和十种格式上重新验收。原先失败的 706 个包中，
704 个现已通过全部适用检查，2 个仍被 CLIFF 的 ICU 规则拒绝。没有新增失败包。
严格验收返回 1。两次修复后全量运行的明细摘要完全一致，真实翻译调用为零。

[原报告](../benchmark/external-v1/report.md) · [复测报告](../benchmark/external-v1.1/report.md) ·
[逐包原因](../benchmark/external-v1.1/failures.csv) · [两例诊断](../benchmark/external-v1.1/diagnosis.json)

## 失败包如何计数

每个包在每种格式至多计一次。只统计原文、编辑或回填有失败的组合。未执行的编辑不计通过。
原来只有 Fluent 失败的包有 663 个，只有 Android 失败的有 29 个，二者共同失败的有 12 个。
另有 2 个包在 CLIFF 和 Fluent 中同时失败。故清单有 720 行，涉及 706 个不同的包。

| 格式与根因 | 原失败包 | 复测仍失败 | 修复位置 |
|---|---:|---:|---|
| Fluent 首尾空白 | 359 | 0 | 导出消息和注释时保护空白，导入时解码 |
| Fluent 多行文本 | 318 | 0 | 整个值写成带 Unicode 转义的单个字符串表达式，注释按字段编码 |
| Android 注释含连续连字符 | 31 | 0 | 只在注释的带标记 JSON 字符串中转义连字符 |
| Android 注释以连字符结尾 | 10 | 0 | 同上，防止与 XML 注释结束符冲突 |
| CLIFF 原文含孤立右花括号 | 2 | 2 | 修正校验位置，保留拒绝 |

## CLIFF 两例的证据链

[CLIFF 1.1 字符串规则](https://github.com/cliff-format/cliff/blob/d82afc0115f055e1d41d604a07f3889d87fa448d/spec/cliff-1.1.0.md#L242-L270)允许在字符串中书写花括号。
[第 14 节](https://github.com/cliff-format/cliff/blob/d82afc0115f055e1d41d604a07f3889d87fa448d/spec/cliff-1.1.0.md#L1023-L1042)同时要求校验任何含花括号字符串的配对。
即使没有完整 ICU 表达式，也不能跳过这条规则。规范没有定义可在解码后得到单个右花括号并豁免该检查的字符串转义。
额外插入反斜杠会改变原文，违反精确回读要求。这是 1.1 对任意自由文本的表示限制。
本轮没有改动规范、原文、参考译文或通过条件。

对 [BMELD 固定版 CSV](https://github.com/XL2248/CPCC/blob/34c9d87e877539e182e76e4d36f5a342dead2670/BMELD_data/test_sent_emo.csv)
先核对整文件 SHA-256，再读原始行字节，核对记录序号、英文列、生成条目和解析结果。
两个可疑字符在原始 CSV 中均为字节 0x7D。序列化后重新解析并逐字比较，原文没有漂移，
再次序列化与初次输出完全一致。字节偏移从 0 起算，CSV 和 CLIFF 行号从 1 起算。

| 包及条目 | 对话与轮次 | CSV 序号 / 行号 / 字节偏移 | 裸文件 / 回填 / 原生上下文中的原文字段行 |
|---|---|---|---|
| `screen-04126 / u014` | `167-13` | 1638 / 1556 / 5 | 75 / 88 / 90 |
| `screen-04202 / u004` | `243-3` | 2412 / 2262 / 47 | 25 / 28 / 30 |

- `167-13` 的英文首字符是 `}`。只移除该字符后，英文和中文都与同包前一轮完全重复。
  [原始 MELD 测试表](https://github.com/declare-lab/MELD/blob/master/data/MELD/test_sent_emo.csv#L1562-L1565)
  中序号 1637 和 1638 的说话人、内容不同。需要复核这一轮的分段与翻译，不能直接删除字符后用作正确答案。
- `243-3` 的英文中含 `H3CF1F3&\blur3}`，形似字幕样式标记残片。
  [MELD 对应轮次](https://github.com/declare-lab/MELD/blob/master/data/MELD/test_sent_emo.csv#L2268-L2272)
  无该残片，但英文措辞和分段也不同。现有证据能确认残片进入了 BMELD 英文列，不能确认具体由哪一步加工引入。
- 诊断工具仅在内存副本中分别移除上述两个片段，保留其他字符和全部译文。
  两个包重跑十种格式都通过。这项实验只验证结构原因，不计入主结果，也不证明对译质量。
- Python 库曾把错误定位在 `<u014>` 和 `<u004>` 的标识行，裸文件分别是 74 和 24。
  现按字段首行定位，三种投影的结果都与独立参考校验器 `tools/cliff_validator.py` 一致。
  该修复只改变诊断位置，未放宽 ICU 规则。

## Fluent 与 Android 的证据

Fluent 原导出器将源注释和文本原样插入物理行，导入器又对每行执行 `strip()`。
原文检查中有 357 包因边缘空白漂移，另有 239 包含换行。
其中 237 包触发语法错误，2 包的缩进行通过了旧语法初检，回读时却丢失了后续内容。
回填另有 151 包出现多行语法错误、3 包发生空白漂移。回填与原文失败有重叠。
修复遵循 [Fluent 的字符串表达式规则](https://projectfluent.org/fluent/guide/special.html)。
本任务验证的是字面文本交付，不执行 ICU 插值。新验收用 Fluent 官方解析器检查消息结构，
用运行库求值，再逐项比较顺序、标识符和完整文本。源注释另行精确比较。

Android 原导出器把原文直接写入 XML 注释。[XML 1.0 第 2.5 节](https://www.w3.org/TR/xml/#sec-comments)
禁止注释内出现连续连字符，注释正文结尾也不能紧接一个连字符。41 包都在原文阶段报错，
其中 18 包同时在回填阶段报错。修复对不安全的元数据使用 `cliff-json:` 标记的 JSON 字符串，
只对该标记解码。保留 XML 元素正文，避免把注释中的实体当成已解码文本。
新增 libxml2 独立解析，禁用错误恢复、网络和实体解析。未使用 Android AAPT2 编译器。

## 复现与审计

原始实验对应 cliff-test `ef866c2aa5e7` 和 cliff-python `80719ec`。复测使用 cliff-test `b4724ea49ab3` 和
cliff-python `9f77111`。库的包版本仍为 0.2.1，复现时以提交号为准。
在独立的相邻仓库目录中分别使用上述版本，按[使用说明](external-zh.md)准备同一份缓存和词表。
运行原版本的 `accept external verify` 保存修复前目录，再运行修复后版本。下面是本次实际路径。

~~~sh
python -m clarion accept external verify --out results/failure-review-verified --jobs 6 --require-clean
python -m tools.diagnose_external --before results/failure-review-before --after results/failure-review-verified
~~~

第一条命令在摘要一致时仍因 2 包失败返回 1。第二条命令重算归因表及两项诊断，结果与提交的证据一致时返回 0。
原文、复核清单和重叠清单的完整字节在两次验收中一致。除 Fluent、Android 外，其余八种格式所有包的
提示词摘要、用量和检查结果全部一致。历史 Luna 小样继续使用当时的 Fluent 模式回放，未改写原始结果。
原文件和逐条明细在本地保存，公开的逐包清单不含原文或参考译文。
