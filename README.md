# MAN 底盘价格情报系统 · 阶段 1 v0.1.0

## 交付边界，先读这一节
这是实际运行过的阶段 1 核心版本，不是全部四阶段的完成版。已交付源代码、Notebook、SQLite、真实文件解析、证据、差异、导出、测试和恢复演练。阶段 2 的正式可比检索/谈判 Brief、阶段 3 的机器学习训练发布、阶段 4 的情景和节省工作流尚未实现。预留表不是已实现功能。

默认本地单用户。没有外部 API、云 OCR、大模型、后台服务、自动邮件、自动下单或采购承诺。当前文件均为原生文本 PDF。全部事实待业务审核，启发式质量评分不代表准确率。

交付包含三份原始采购 PDF、数据库及原始解析全文，含商业敏感信息。请放在公司批准的本地目录，不上传公开代码仓库。未加密，不能据此宣称满足全部数据保护要求。外部草稿与内部数据分开，发送前仍须人工审核。

## 1. 安装（Windows，本机尚未实测）
推荐 Python 3.12 64 位。在解压后的 MAN_Price_Intelligence 目录打开 PowerShell：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-notebook.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
.\.venv\Scripts\python.exe -m jupyterlab
```

这些命令由你明确执行，不会由 Notebook 自动执行。安装会向所配置的软件包源下载依赖，但不上传 PDF。公司若要求离线安装，应由 IT 提供审核过的 wheel 包。

仅使用命令行可安装 requirements.txt。核心直接依赖版本已固定；Notebook 依赖版本为建议安装组合，未在当前环境安装验证。不是带哈希的全量传递依赖锁文件。当前实测环境见 outputs/runtime_environment.json。

## 2. 启动
打开根目录 MAN_Price_Intelligence.ipynb，选择 Python 内核，Run All。主 Notebook 有 18 个业务章节，13 个可执行单元；未实现阶段明确显示未启用，不伪装为按钮功能。

当前已用 Linux 干净 IPython 内核顺序执行 13 个单元，无单元错误。ipywidgets 不在测试环境，因此执行的是无控件降级路径。Windows、浏览器上传、按钮交互和上述完整依赖安装尚未验证。

无界面备用入口：
```powershell
.\.venv\Scripts\python.exe -m man_price --root . init
.\.venv\Scripts\python.exe -m man_price --root . update
.\.venv\Scripts\python.exe -m man_price --root . status
.\.venv\Scripts\python.exe -m man_price --root . export
.\.venv\Scripts\python.exe -m man_price --root . backup
```

## 3. 下次上传新 PDF
1. 把文件放进 data/incoming，或在 Notebook 中批量上传。
2. 文件夹框默认指向 incoming。点击“检查并更新”。也可填入另一个本地文件夹路径，只扫描当前层。
3. 查看本次新增、重复、失败、复核数量。文件哈希相同不会重复入库，改名也不增加样本。
4. 查看复核列表，核对证据页码、签署状态、项目、价格和商业条件。
5. 点击导出，或用命令行 export。
6. 点击备份，建议复制备份到公司批准的另一存储位置。

incoming 中原文件不删除；archive 使用 SHA-256 命名，保存原始字节。quarantine 是失败文件的副本及原因 JSON，原 incoming 文件保留。修复文件后重新导入；修复后哈希不同是新文件。解析器更新后对已有文档使用 reparse，不把同一文件当新车辆。

Notebook 关闭后不会监控或训练。当前没有后台服务。程序重启保留全部数据库内容。

## 4. 人工复核与修正
工作台选择文档，输入英文字段名、新值 JSON、原因、操作者。
- 字符串示例：`"已核实项目名称"`
- 金额示例：`10990000`，单位欧分，不能填 109900.00 欧元。
- 数量为正整数；内部采购订单号必须是 4500 开头的十位号码。
- 不要仅凭 Bestellunterlagen 标题把 business_status 改成已成交。

程序接口：
```python
system.db.override(document_id, 'project_name', '核实后的项目', '核对项目资料', 'James')
fields, parsed, parse_run_id = system.db.effective(document_id)
old_fields, _, _ = system.db.effective(document_id, as_of='2026-10-19T00:00:00+00:00')
system.reparse(document_id)
```

修正为追加记录，保存旧值、新值、原因、操作者和 UTC 时间。原始事实、证据、历史解析不覆盖。重新解析与人工值不同会新增 OVERRIDE_CONFLICT，人工值仍优先。effective() 是业务查询入口，prices 等底层表保留原始解析历史，不能直接把所有历史行相加。

本版字段复核不等于完整审批系统：没有问题关闭/签批工作流，配置字典的人工映射和套餐编辑界面尚未实现。不要通过 review_status 字符串假定已满足训练资格。

## 5. 项目与版本
MAN_document_number 和内部 4500 采购订单号分开。相同 MAN family 只提出同组候选，保留 revision 和审核状态；不同 family 不会仅因车型相同合并。

```python
system.link_project(document_id, case_id, '经内部项目资料核实', 'James')
from man_price.compare import compare_documents, compare_versions
comparison = compare_documents(system, document_a, document_b)
```

人工关联保存 case_link_events。可从事件恢复关联变化，但当前没有全库任意时点快照 UI。effective(as_of) 只实现字段/解析已知状态，不是完整双时态数据库。当前有效业务版本仍需人工确认，最高 revision 不自动等于有效合同。

## 6. 证据
```python
records = system.evidence(document_id, 'net_unit_price_cents')
image_path = system.render_evidence(records[0]['id'])
```

每条证据保留原文件、哈希、物理页、可识别的印刷页、原文、坐标、方法、解析器版本和复核状态。工作台“查看证据”用证据 ID 显示局部区域。无法定位区域时显示整页。跨页描述保存 description_pages，但当前裁剪主要显示代码所在页，完整跨页证据展示待增强。

## 7. 解析范围和限制
- 已验证：当前三份 2026 MAN 原生文本版式；金额、车型、MAN 编号、轴距、发动机描述、国家/技术/Technical Plus 载荷、净价/税额/含税价、数量、月份交期范围、付款和部分商业条款。
- 广告附页排除，不把服务月费当车辆价格；页脚日期不作交期。
- 未明确列出的金额保持缺失，不自动补零；报价没有明确净总价时不推导净总价。
- 识别扫描/混合页并标记 OCR_REQUIRED，未实现实际 OCR。
- 未知版式保留原文并进入复核，不保证自动字段可靠。
- 多车型或不同明确单价可阻止自动车辆-价格映射，但多车辆/多项目自动拆分未实现。同车型多项目也不能保证全部识别，必须人工核查。
- 不自动推断套餐父子、同义映射、特殊配置覆盖、法规合规或技术兼容性。
- 通用配置冲突规则库尚未实现；当前只包含明确 AdBlue 容量差异提示及同代码描述变化。
- 坐标边界针对当前 A4 MAN 版式，其他版式必须新增回归样本后扩展。
- 非标准货币、折扣、运费分项、全部技术字段、发票/AB 等版式尚未实现专用提取。

## 8. 导出
Excel 包含 Documents、Vehicles、Prices、Configurations、Configuration_Diff、Version_History、Equipment_Dictionary、Field_Evidence、Data_Quality、Manual_Review、Update_Log、Model_Evaluation。

金额列以 EUR 显示，SQLite/JSON 保持整数欧分；冻结表头、筛选、来源页码和金额来源注释已提供。Configuration_Diff 自动批量对比仅限最早 20 份文件，避免无限两两组合；其他文档用 compare_documents 显式选择。差异表示“仅 A 列明”，不是“B 没有”。

JSON/CSV 是业务数据导出，不是完整数据库备份。parsed_document_*.json 是内部原始解析证据，可能含原文件敏感全文，禁止作为对外报告。Excel/CSV 外部文本做公式注入防护；业务导出使用字段白名单，不导出银行/私人联系方式。不要把人工录入的敏感备注当作已自动脱敏。

internal_report_zh.html 可浏览器打印；external_draft_de_*.txt 是独立对外草稿，不含内部目标价和模型判断。没有自动发送功能。

## 9. 自动学习何时触发
本版只实现持久数据和配置来源积累。新增合格解析立即可查、可对比。没有正式价格训练代码，auto_train_enabled 为 false；config.example.yaml 是能力声明和未来参数示例，不是运行时配置加载器。修改其中的训练参数不会启用模型。

正式训练、验证、Champion/Challenger、回滚、预测区间、分布漂移和节省追踪均未实现。相关表为空。当前 3 份文件、3 个待核实项目组、0 个合格训练样本；没有伪造模型精度或节省。

## 10. 备份与恢复
```python
from man_price.backup import backup, restore
backup_file = backup(system, include_pdfs=True)
previous_backup = restore(system, backup_file, actor='James')
```

使用 SQLite backup API 保持数据库一致性。默认 ZIP 含数据库（包括人工修正/字典/审计）、配置文件及原始 PDF 清单和原始 PDF。include_pdfs=False 时不含 PDF，恢复目标必须已存在匹配哈希的原件，否则拒绝恢复。本版没有模型文件，未来模型备份需随阶段 3 扩展。

恢复先检查 ZIP 路径、数据库完整性、schema 和原件哈希，再自动备份当前状态，之后恢复数据库和原件。不删除其他业务 PDF。备份内配置文件用于留档，当前恢复不自动替换应用依赖或配置，避免执行未经审核的程序变更。只恢复本系统可信备份，不是任意 ZIP 导入工具。

已在隔离测试目录完成备份恢复演练。备份不加密，磁盘故障、断电、恢复过程强杀尚未测试。

## 11. 中断、故障和升级
- 普通文件失败：批次继续；查看 quarantine JSON。
- 正常内核中断：当前文件事务回滚，已完成文件保留，重跑去重。
- 强制结束进程：可能残留 data/database/operation.lock。先确认所有相关 Python/Jupyter 进程已停止，再手工移除该锁，重新启动。不要在另一个任务仍运行时删除锁。
- 缺依赖：在同一虚拟环境安装 requirements；Notebook 内核也必须指向该环境。
- 数据库锁：关闭其他实例，避免放在网络共享或同步盘中。
- 不要用新版压缩包直接覆盖 data。升级前完整备份，保留 data/archive、data/database、outputs、models。
- schema v1 初始化在 src/man_price/db.py。迁移历史在 schema_migrations；未来 schema 高于 1 时当前程序拒绝打开，不自动降级。尚无 v1 到 v2 迁移，不能宣称已验证跨版本升级。

## 12. 测试
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

40 项测试实际通过，详见 TEST_REPORT_zh.md 和 outputs/pytest_results.xml。测试使用临时目录，故障注入/空白 PDF/元数据变更仅为测试夹具，不进入交付正式数据库。真实文件期望值单独存于 tests/real_expectations.json，不硬编码进解析器。关键金额和页码与提供文档文本交叉核对，但尚未获得业务人员完整标注验收。

## 13. 下一批最有价值的文件
同一项目的早期报价、修订版、已签订单、AB、最终发票；供应商正式单项增减价；不同年份/车型/发动机/轴距样本；内部 4500 订单与 Auftrag/PSP 对照。扫描件、多车辆和其他版式请作为明确标注的解析扩展样本。

## 14. 能支持什么
支持原始事实查询、文件差异、证据定位、项目关联审核、配置语义变化提示和客观询问。不能支持官方配置价、供应商成本/利润、因果价格拆解、可靠目标价、实际节省、法律效力或法规合规结论。全部采购决定由人工负责。
