# 用当时的资料做一次判断

> 有人问，试点能不能推广到第二条分拣线。一个月后，有两篇报道和一份更新过的周报。怎样判断当时已有多少把握？

示例数据全部虚构。以下命令都在仓库根目录运行。默认数据库是当前目录的 `anchorline.sqlite3`，可用 `python -m anchorline --db 路径 子命令` 指定其他位置。仅做预览时无需建库。

## 先试一次

运行 `python -m anchorline.web`，打开终端显示的地址，选择 **证据时间线 → 试用模拟数据**。也可以从命令行核对[同一份输入](../examples/asof.json)。

```bash
python -m anchorline asof examples/asof.json
```

| 材料 | 4 月 30 日能否采用 | 理由 |
| --- | --- | --- |
| 试点周报初版 | 可用 | 4 月 12 日已公开，只覆盖一条线 |
| 行业简报转载 | 可用，与上一条同源 | 没有新增测量 |
| 周报新增的第二条线 | 仅供事后复盘 | 页面首发于四月，这段结果到 5 月 6 日才出现 |
| 未标版次的截图 | 尚待核实 | 找不到图表所用版本的公开日期 |

把截止日改到 **5 月 6 日**，再点 **检查材料**。可用材料从两项变为三项，截图仍待核实。三项都引用同一试点。修订版提供了一条新观测，不能把三篇材料当作三次独立复现。

**如何作答**　以四月底为界，记录支持第一条线已经试过，第二条线当时还缺少可核对的结果。只有一句“能不能推广”，可以确认有人提出这个问题。若想判断谁做过准确预测，还要找当时的原话、范围和期限。后来找到的答案可以改变今天的判断，不能替过去的提问者补一句断言。

### 换成自己的材料

时间线按同一时区的自然日比较，包含截止日当天。若需要分辨同一天的先后顺序，要另核对时分或原始版本记录。网页支持 1～24 项，命令行支持 1～300 项，可用 `asof -` 从标准输入读取 UTF-8 JSON。

| 字段 | 填法 |
| --- | --- |
| `cutoff` | 截止日，格式为 `YYYY-MM-DD` |
| `evidence` | 材料列表。每一行表示实际要引用的一条内容 |
| `id` | 便于识别的唯一名字。同一文档的不同版本分开命名 |
| `published` | 首次公开日期。无法确认用 `null` |
| `version` | 引用的段落、图表或数据公开的日期。用初版时再填一次首发日期。未知用 `null` |
| `why` | 说明核对日期和版本的依据，如存档或修订日志。空白就保留为待核实 |
| `family` | 同一批数据、同一份公告或同一实验填相同标记。未知时留空 |
| `url` | 命令行可选备注，程序不会访问这个链接 |

只要有一个日期确定晚于截止日，就列入 `hindsight`。其余缺日期或依据的材料进入 `unverified`。通过时间筛选的材料在 `eligible`，其中同源组在 `sharedSources`，未填来源的编号在 `unknownSources`。分组依赖手动标记，分到不同组也不能证明彼此独立。材料当时公开过，同样不能证明某个人当时看过。

## 在对话中使用三条提醒

打开 **试一句话**，或运行下列任一命令。

```bash
python -m anchorline check "如果回到试点当时，你会怎么判断？"
python -m anchorline check "这项技术已经见顶了吗？"
python -m anchorline check "两组研究者的观点一致，有多少独立证据？"
```

返回的 `refs` 最多列三条相关提示。文字匹配可能漏报或误报。暂停、只做文字处理、单纯转述和调整参数等场景有独立检查。只需提示时可以把下面一段写进本地助手的项目约定。

> 遇到回看旧判断、技术发展速度或他人观点重合的问题，先分清原话和今天的解释。只采用截止日前可以核实的材料，把后来结果单列。对加速、放缓和维持现状都给出依据。核对同一消息被引用了几次、增加了哪些观测，以及说话者采取了什么行动。指出哪一项后续观察会改变判断。只改文字或闲聊时不用展开。

例如，两轮改进分别增加 12 个和 8 个合格样本。若第一轮用了 6 天，第二轮用了 2 天，单位时间的增量从每天 2 个变成 4 个。若第二轮用了 8 天，增量变成每天 1 个。还要看两轮是否用了相近的人力、设备、验收标准和任务难度。一次增量缩小，不能单独说明速度放缓。

## 给已有的库补装

新库已包含 `method_asof`、`method_pace`、`method_overlap`。旧库在第一次写入时就保留了自己的原始快照。升级程序无需清空数据库。用同一个数据库路径完成预览与提交。

```bash
python -m anchorline refine --defaults
```

先看 `changed`、`revision` 和[将要补装的方法原文](../anchorline/methods-v1.json)。若 `changed` 为空就无需提交。下面假定预览时的 `revision` 是 7，实际使用时换成自己的值。

```bash
python -m anchorline refine --defaults --commit --revision 7
python -m anchorline selftest
```

只补缺失的编号。已经手工修订、质疑、停用或归档的条目原样保留。若期间库有改动，先重新预览。若另有同名经验或关联冲突，检查提示并保留原记录。

## 试改一条方法，再决定是否保留

用一个尚不存在的 `demo.sqlite3` 演练。打开[交付状态示例](../examples/refine.json)，核对内容后再运行带 `--commit` 的命令。

```bash
python -m anchorline --db demo.sqlite3 refine examples/refine.json
python -m anchorline --db demo.sqlite3 refine examples/refine.json --commit
python -m anchorline --db demo.sqlite3 show method_delivery
python -m anchorline --db demo.sqlite3 check "这份公告能说明设备已交付吗？"
```

第一条只预演。第二条才在一个事务里追加候选和启用两个版本，库版本从 0 变到 2。第三条可以看到完整历史。第四条用来核对实际效果。

改自己的方法时，从 `list` 读取全库的 `revision` 和目标条目的 `rev`。在计划中用 `from` 填目标的 `rev`，新增时填 0。把 `item` 写完整，每批允许 1～6 条。编号使用 `method_` 加 2～45 位小写字母、数字或下划线，后缀首位用小写字母。

- 每条说明原因、依据、适用范围和例外。`positive`、`negative` 随方法保存。`hit`、`miss` 是另外两句测试，不存入数据库。两组反例都要包含容易误触的关键词。
- `refine` 只维护通用的助手经验。不能借它修改个人事实、原则、目标，或恢复停用条目。它会检查现有依赖、正反例、额外测试及内置独立场景。带 `method_` 前缀的方法需要走这条修订路径，普通 `apply` 仍可质疑、停用和回退。规则检查能验证是否出现提醒，无法验证一段建议本身是否正确。
- 未带 `--commit` 时不写入。提交失败时整批回滚。试用语句和时间线不会写入协作库。命令历史、手动保存的 JSON 与导出的明文备份仍可能含敏感内容，请自行保存在私人位置。

### 停用或回退

继续上面的例子。将下面内容保存为 `disable.local.json`，再运行 `python -m anchorline --db demo.sqlite3 apply disable.local.json`。

```json
{"revision":2,"action":"disable","id":"method_delivery","reason":"例句需要重做，先停止提醒。"}
```

此时库版本变为 3。确认要恢复旧版后，将下一段保存为 `restore.local.json`，运行 `python -m anchorline --db demo.sqlite3 apply restore.local.json`。

```json
{"revision":3,"action":"restore","id":"method_delivery","to":2,"reviewed":true,"reason":"已核对适用范围和例外，恢复第 2 版。"}
```

`to` 指这条记录自身的历史版本。回退会追加新版本，保留中间历史。用 `show method_delivery` 验证。如果只想提出疑问，可以把停用示例中的动作换成 `challenge`，暂时退出默认提醒。

[回到项目首页](../README.md)
