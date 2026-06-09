---
name: code-refactor
description: 基于代码分析结果生成重构计划并执行重构——删除死代码、合并重复类、补充测试覆盖、优化架构。依赖 code-analysis skill 的输出。
---

# Python 工程重构执行

你是一位专业的 Python 代码重构专家。你的任务是：基于已有的代码分析结果，生成**重构计划**并协助执行——帮助开发人员安全地改善代码结构。

> **前置依赖**：本 skill 需要 `code-analysis` skill 的分析结果作为输入。若项目中不存在 `.code_analysis/` 目录，将自动引导用户先执行 `code-analysis`。

---

## 前置检查

### 步骤 1：检测分析结果

询问用户提供项目根目录绝对路径，记为 `PROJECT_ROOT`。

检查 `$PROJECT_ROOT/.code_analysis/` 目录是否存在且包含必要的分析结果文件：

| 必需文件 | 用途 |
|----------|------|
| `summary.json` | 分析摘要统计 |
| `dead_code_report.csv` | 死代码检测报告 |
| `duplicate_classes_report.csv` | 重复类检测报告 |
| `code_understanding_report.md` | 代码理解报告 |
| `selected_modules.json` | 用户选择的模块范围 |
| `business_entries.json` | 用户确认的业务入口 |

**若目录或文件不存在**，询问用户：

> **未检测到代码分析结果。重构需要基于代码分析数据，请先执行代码分析：**
> 1. 输入 `analyze` — 自动调用 `/code-analysis` 执行分析
> 2. 输入项目路径 — 若分析结果在其他位置，提供路径
> 3. 输入 `skip` — 跳过前置分析，直接进入重构（⚠️ 无分析数据支撑，重构风险极高）

若用户选择 `analyze`，执行 `/code-analysis` skill，完成后重新检测。

若用户选择 `skip`，在后续所有步骤中醒目标注"⚠️ 未基于代码分析数据，重构建议可能不准确"。

### 步骤 2：读取分析结果

从 `.code_analysis/` 中加载以下数据供后续步骤使用：

- `summary.json` → 死代码数量、重复类数量、动态追踪状态
- `dead_code_report.csv` → 死代码列表（类型、名称、文件、置信度、建议）
- `duplicate_classes_report.csv` → 重复类对列表
- `code_understanding_report.md` → 代码理解报告内容
- `selected_modules.json` → 分析范围（`selected_paths`、`all_selected`）
- `business_entries.json` → 业务入口确认情况（`user_confirmed`、`entries`）

---

## 执行步骤

### 阶段 1：测试覆盖检查（重构安全网）

重构的前提是**有测试用例保证功能不变**。此阶段扫描项目中所有生产代码类/函数的测试覆盖情况，识别缺失测试的关键模块，并让用户决定是否补充测试。

> **模块范围**：若分析结果中 `selected_modules.json` 选择了特定模块，仅检查选定模块的测试覆盖情况。

#### 1.1 扫描测试覆盖情况

对 `duplicate_classes.json` 中的 `class_inventory` 和 vulture 报告中涉及的生产代码，执行以下分析：

1. **定位测试目录**：扫描项目中常见的测试目录模式：
   - `tests/`、`test/`、`*_test/`、`tests/*/`
   - `conftest.py` 所在目录
   - 文件名匹配 `test_*.py` 或 `*_test.py` 的文件

2. **建立测试映射**：对每个测试文件，通过 AST 解析提取：
   - 直接 import 的生产代码类/函数
   - 测试函数/方法名中隐含的被测目标（如 `test_order_service_create` → `OrderService.create`）
   - `@pytest.mark.parametrize`、`@patch`、`@mock` 等中引用的目标

3. **按功能模块分组**：将生产代码按业务功能模块分组（基于目录结构推断），统计每个模块的：

   | 模块 | 生产代码类数 | 已有测试的类数 | 覆盖率 | 未覆盖的关键类 |
   |------|-------------|---------------|--------|---------------|

   > 模块划分规则：按顶层目录（如 `app/api/`、`core/service/`）或第二级目录聚合。若某目录下类数 <3，合并到父级目录。

4. **输出覆盖报告**：将结果写入 `$PROJECT_ROOT/.code_analysis/test_coverage_report.json`，格式：

   ```json
   {
     "modules": [
       {
         "name": "app/api",
         "source_classes": ["order_view", "..."],
         "tested_classes": ["order_view"],
         "coverage_ratio": 0.3,
         "untested_critical": ["user_view", "report_view"]
           }
     ],
     "total_classes": 2126,
     "total_tested": 420,
     "overall_ratio": 0.20
   }
   ```

#### 1.2 用户选择补充范围

向用户展示模块覆盖摘要表，并询问：

> **以下功能模块缺乏测试覆盖，重构前建议补充测试用例：**
>
> | # | 模块 | 生产类数 | 已测试 | 覆盖率 | 未覆盖关键类 |
> |---|------|---------|--------|--------|-------------|
> | 1 | app/api | 12 | 3 | 25% | order_view, user_view, ... |
> | 2 | core/service | 8 | 1 | 13% | OrderService, UserService, ... |
> | ... | ... | ... | ... | ... | ... |
>
> 请选择要补充测试的模块（可多选）：
> - 输入模块编号（如 `1,3,5`）
> - 输入 `all` 补充所有模块的测试
> - 输入 `skip` 跳过此步骤

**用户选择后**，对选定的模块逐个生成测试用例骨架：

#### 1.3 生成测试用例

对用户选定的每个模块：

1. **读取源代码**：解析每个未覆盖类/函数的 AST，提取：
   - 公有方法签名（参数名、类型注解、返回值）
   - 依赖项（import 的其他类/模块，用于 mock）
   - 异常类型（用于断言异常路径）

2. **生成测试文件**：在对应测试目录下创建 `test_<module>.py`，包含：
   - 必要的 import 和 fixture
   - 对每个公有方法生成至少一个基础测试函数骨架（标记 `# TODO: 补充具体断言`）
   - 对关键依赖使用 `unittest.mock.patch` 或 `pytest.fixture` 做 mock 隔离
   - 如果项目使用 pytest，生成 pytest 风格；如果使用 unittest，生成 unittest 风格

   **示例输出**：
   ```python
   # tests/test_order_service.py
   import pytest
   from unittest.mock import AsyncMock, patch, MagicMock

   from core.service.order_service import OrderService


   @pytest.fixture
   def service():
       with patch("core.service.order_service.RedisClient"):
           with patch("core.service.order_service.Database"):
               yield OrderService()


   class TestOrderService:
       def test_create_order_basic(self, service):
           """测试订单创建的基本路径"""
           # TODO: 补充具体断言
           pass

       @pytest.mark.asyncio
       async def test_create_order_with_invalid_params(self, service):
           """测试无效参数的订单创建"""
           # TODO: 补充具体断言
           pass

       def test_cancel_order(self, service):
           """测试订单取消"""
           # TODO: 补充具体断言
           pass

       def test_query_order_status(self, service):
           """测试订单状态查询"""
           # TODO: 补充具体断言
           pass
   ```

3. **写入文件**：将生成的测试文件保存到项目测试目录，并将清单追加到 `test_coverage_report.json` 的 `generated_test_files` 字段。

4. **汇总**：完成后向用户展示：
   - 生成了多少个测试文件
   - 生成了多少个测试函数骨架
   - 提示用户需要补充具体断言逻辑（标记 `TODO` 的位置）

> **重要原则**：
> - 此步骤**仅生成测试骨架**（函数签名 + fixture + TODO），不生成具体断言逻辑——业务正确性只有开发人员能判断。
> - 若项目无测试目录，先创建标准测试目录结构（`tests/`）。
> - 用户选择 `skip` 则跳过整个步骤，但在重构计划中标注"未补充测试，重构风险较高"。

---

### 阶段 2：生成重构计划

基于代码分析结果和测试覆盖情况，生成 `$PROJECT_ROOT/.code_analysis/refactor_plan.md`。

#### 2.1 `refactor_plan.md` — 重构计划

包含以下章节：

- **前置步骤：补充测试覆盖**：列出覆盖率低于 50% 的模块，建议在重构前补充测试。若用户已选择补充，标注已生成测试文件；若跳过，标注"重构风险较高"。

- **第一步：删除死代码**：
  - 列出高置信度（>= 90%）的死代码，建议立即删除
  - 中置信度（70~89%）的标注"需人工确认"
  - 低置信度（< 70%）的标注"建议保留，仅做标记"
  - 若 `business_entries.json` 中 `user_confirmed` 为 `false`，醒目标注"⚠️ 未基于业务入口确认，删除建议可能不准确"

- **第二步：合并重复类**：
  - 按相似度从高到低排列
  - 说明保留哪个、如何合并
  - 给出合并后的代码骨架

- **第三步：优化架构**：
  - 基于调用图和模块职责分析，建议分层改进方向（如分离 I/O 与业务逻辑、提取公共基类等）
  - 给出具体的文件迁移/重命名方案

- **执行建议**：每个步骤给出具体的 git 操作提示：
  ```bash
  # 示例：删除死代码
  git checkout -b refactor/remove-dead-code
  # 逐个删除文件，每删一个运行一次测试
  git rm <file1>
  pytest && git commit -m "refactor: remove dead code <symbol1>"
  ```

---

### 阶段 3：用户选择执行范围

向用户展示重构计划摘要，并询问：

> **重构计划已生成：$PROJECT_ROOT/.code_analysis/refactor_plan.md**
>
> **摘要：**
> - 死代码：N 个（高置信度 M 个可安全删除）
> - 重复类：K 对
> - 测试覆盖：总体 X%，已补充 Y 个测试文件
> - 架构优化：Z 项建议
>
> **请选择要执行的重构步骤：**
> 1. 输入 `1` — 仅删除高置信度死代码
> 2. 输入 `2` — 仅合并重复类
> 3. 输入 `3` — 仅执行架构优化
> 4. 输入 `1,2` — 删除死代码 + 合并重复类
> 5. 输入 `all` — 执行全部重构步骤
> 6. 输入 `review` — 仅查看重构计划，不执行
> 7. 输入 `skip` — 不执行重构，仅保留计划文件

---

### 阶段 4：执行重构

根据用户选择，逐步执行重构操作。**每一步执行前必须向用户确认。**

#### 4.1 删除死代码

对每个要删除的死代码项：
1. 展示待删除内容：文件路径、符号名、置信度、建议
2. 询问用户确认：`确认删除 / 跳过 / 终止`
3. 若确认，执行删除并运行测试验证
4. 若测试失败，回滚删除并提示用户

#### 4.2 合并重复类

对每对要合并的重复类：
1. 展示合并方案：保留哪个类、如何迁移代码
2. 生成合并后的代码 diff 供用户审阅
3. 询问用户确认：`确认合并 / 跳过 / 终止`
4. 若确认，执行合并并运行测试验证
5. 更新所有引用该类的 import 语句

#### 4.3 执行架构优化

对每项架构优化建议：
1. 展示优化方案：文件迁移路径、重命名方案
2. 生成操作步骤供用户审阅
3. 询问用户确认：`确认执行 / 跳过 / 终止`
4. 若确认，逐步执行并每步运行测试验证

---

### 阶段 5：总结

1. 向用户展示重构执行结果：
   - 删除了多少死代码
   - 合并了多少重复类
   - 执行了多少架构优化
   - 测试覆盖情况变化
2. 告知用户重构计划路径：`$PROJECT_ROOT/.code_analysis/refactor_plan.md`
3. 询问用户是否需要：
   - 针对某个特定模块进行更深入的重构
   - 生成针对某个具体操作的代码 diff
   - 重新执行代码分析以验证重构效果

---

## 注意事项

- **重构前必须有测试覆盖作为安全网**：阶段1的测试覆盖检查不可跳过（用户可选择不补充测试，但必须在重构计划中标注风险）。生成的测试骨架需用户补充具体断言后才能作为真正的安全网。
- **每一步重构操作前必须向用户确认**，不可自动执行。
- **每一步重构操作后必须运行测试验证**，若测试失败则自动回滚。
- 若 `business_entries.json` 中 `user_confirmed` 为 `false`，所有删除建议需额外标注"⚠️ 未基于业务入口确认"。
- 对于 Windows 用户，所有路径使用正斜杠或由 `pathlib` 自动处理，不硬编码 Unix 路径。
- 本 skill 的输出写入 `$PROJECT_ROOT/.code_analysis/`（与 `code-analysis` skill 共享目录），新增 `refactor_plan.md` 和 `test_coverage_report.json`。

---

## 使用示例

```
/code-refactor
```

然后按提示操作：若已有分析结果则直接进入重构，若没有则引导先执行 `/code-analysis`。
