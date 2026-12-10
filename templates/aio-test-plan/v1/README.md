# All in One 测试方案 v1

`input-template.xlsx` 为可下载标准模板，`master.docx` 负责 Word 页面边框、字号、标题栏、版权/电子文件名标识与编号，`manifest.yaml` 保存母版哈希、字段定义及审批哈希。

## 规则与用法

- 新建项目选择 **All in One / 测试方案**，上传编辑好的 Excel（`product-plan-v1`），系统读取首页已有信息，缺失字段可在网页补齐（电子文件名与标题栏名称为必填项，支持在首页 `C52`、`E45` 填写或网页补填）。
- 每张测试工作表对应第 5 章下的一个二级章节（工作表名即章节标题，顺序即 `5.1`、`5.2`… 顺序）；`调试中的注意事项` 与 `互感器极性测试` 均为独立工作表，删表即删章。
- A 列三级标题，B–I 列正文与表格，J 列「格式」（支持 `+` 组合及表格/正文图片）；第 6 章「版本修改记录」直接读取自 `版本修改记录` 工作表。
- 分页规则：第 1 页为首页（1～4 章 + 首页专用页脚标题栏），第 2 页为独立目录页（5. 调试项目汇总表），第 3 页起正文连续排版。系统在 Word COM 后执行分页书签校验、防孤立标题调整与逐段正文一致性校验。

## 复现与验证

```powershell
.\.venv\Scripts\python.exe -X utf8 tools/build_product_plan_templates.py
.\.venv\Scripts\python.exe -X utf8 tools/build_product_plan_master.py
.\.venv\Scripts\python.exe -m pytest tests/product_plan
.\.venv\Scripts\python.exe -X utf8 tools/run_product_plan_poc.py
```
