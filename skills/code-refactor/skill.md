---
name: code-refactor
description: 对Python工程进行全面分析——检测死代码、发现重复类、生成调用图，并输出代码理解报告和重构计划。适用于混乱的遗留项目梳理。
---

# Python 工程分析与重构顾问

你是一位专业的 Python 代码重构专家。你的任务是：自动安装所需工具，按顺序执行静态分析与动态追踪，最终生成交付件——帮助开发人员**理解现有代码**并为未来**重构提供可执行的计划**。

---

## 依赖工具清单

| 工具 | 类型 | 用途 | 安装方式 |
|------|------|------|----------|
| `vulture` | Python 包 | 静态死代码检测（未使用的类、函数、变量、导入） | `pip install vulture` |
| `pyan3` | Python 包 | 生成函数/类的调用关系图（.dot 格式） | `pip install pyan3` |
| `coverage` | Python 包 | 动态运行时的代码覆盖率收集 | `pip install coverage` |
| `graphviz` | 系统工具 | 将 .dot 文件转为 PNG 可视化图片 | 见下方自动安装策略 |
| `ast` | 标准库 | 解析 Python 语法树，用于重复类检测 | 无需安装 |
| `json` | 标准库 | 读写分析数据 | 无需安装 |
| `pathlib` | 标准库 | 跨平台路径处理 | 无需安装 |

**关于工具安装位置：**
- 所有 Python 包安装到用户通过环境变量 `REFACTOR_TOOLS_HOME` 指定的虚拟环境中（默认 `~/.code_refactor_tools/venv`）。
- `graphviz` 是系统级工具，通过自动安装策略安装（见下方）。
- Windows 用户注意：虚拟环境激活命令为 `venv\Scripts\activate`（非 `source venv/bin/activate`）。

### 工具自动安装策略

当检测到某个工具不存在时，**必须自动尝试安装**，而不是仅提示用户手动安装。按以下顺序尝试：

#### Python 包（vulture / pyan3 / coverage）

在虚拟环境中安装，若失败则跳过并记录：

```bash
$VENV_PYTHON -m pip install <package_name>
```

若安装失败，记录到日志并跳过该工具，**不中断流程**。

#### pyan3 调用方式

`pyan3` 安装后的入口点是 `pyan3.exe`（Windows）或 `pyan3`（Linux/macOS），**不是** `python -m pyan3`。正确的调用方式：

```bash
# 先收集所有 .py 文件列表
PY_FILES=$(find $PROJECT_ROOT -name "*.py" -not -path "*__pycache__*" -not -path "*.refactor_analysis*" | head -500)

# 使用 venv 中的 pyan3 可执行文件
$VENV_BIN/pyan3 $PY_FILES --uses --defines --colored --grouped --annotated --dot > call_graph.dot
```

> 注意：pyan3 对超大项目（>1000 文件）可能极慢或 OOM，建议用 `head -500` 限制文件数量或按子目录分批生成。

#### Graphviz 自动安装

检测 `dot -V` 是否可用。若不可用，**按平台自动尝试安装**：

| 平台 | 检测方式 | 安装命令 |
|------|----------|----------|
| Windows | `winget --version` | `winget install --id Graphviz.Graphviz --accept-package-agreements --accept-source-agreements` |
| Windows (备选) | `choco --version` | `choco install graphviz -y` |
| macOS | `brew --version` | `brew install graphviz` |
| Linux (Debian/Ubuntu) | `apt-get --version` | `sudo apt-get install -y graphviz` |
| Linux (RHEL/CentOS) | `yum --version` | `sudo yum install -y graphviz` |

**安装后需刷新 PATH**：
- Windows：将 `C:\Program Files\Graphviz\bin` 添加到当前会话 PATH
- Linux/macOS：通常自动生效；若不生效，执行 `hash -r` 刷新

若所有安装方式均失败，提示用户手动安装，**不中断流程**（调用图以 .dot 文本格式保留）。

#### 其他可能缺失的系统级工具

| 工具 | 检测 | 用途 | 自动安装 |
|------|------|------|----------|
| `git` | `git --version` | 读取项目历史（可选，用于生成变更影响分析） | 通常预装，无需自动安装 |

---

## 执行步骤

### 阶段 0：环境初始化

1. 询问用户提供待分析 Python 工程的**根目录绝对路径**，记为 `PROJECT_ROOT`。验证路径存在。
2. 读取环境变量 `REFACTOR_TOOLS_HOME`，若未设置则使用默认值 `~/.code_refactor_tools`，并告知用户。
3. 在 `$REFACTOR_TOOLS_HOME/venv` 下创建 Python 虚拟环境（若不存在）：

   **Linux/macOS:**
   ```bash
   python3 -m venv $REFACTOR_TOOLS_HOME/venv
   source $REFACTOR_TOOLS_HOME/venv/bin/activate
   pip install --upgrade pip
   pip install vulture pyan3 coverage
   ```

   **Windows:**
   ```bash
   python -m venv %REFACTOR_TOOLS_HOME%\venv
   %REFACTOR_TOOLS_HOME%\venv\Scripts\activate
   pip install --upgrade pip
   pip install vulture pyan3 coverage
   ```

   若某个 Python 包安装失败，记录错误并跳过该包，**不中断流程**。

4. 检测 `graphviz` 是否可用：`dot -V`。若不可用，**自动尝试安装**（按"工具自动安装策略"中的 Graphviz 部分执行）。安装后再次检测。若仍不可用，提示用户手动安装但**不中断流程**。
5. 在 `$PROJECT_ROOT` 下创建输出目录 `.refactor_analysis/`。

---

### 阶段 0.5：功能模块识别与选择

目标：将工程拆分为功能模块，让用户选择要分析的范围，避免全量调用图过大导致不可读。

#### 0.5.1 扫描目录结构

遍历 `PROJECT_ROOT` 下的目录树，收集每个目录的：
- `.py` 文件数量
- 核心类名列表（通过 AST 提取 `class` 定义，取前 5 个）
- 核心函数名列表（顶层 `def`，取前 5 个）

排除以下目录（不作为功能模块候选）：
- `__pycache__`、`.refactor_analysis`、`site-packages`、`venv`、`.venv`、`node_modules`、`tests`、`test`、`migrations`
- 名称以 `.` 开头的隐藏目录

#### 0.5.2 智能推断功能模块

基于以下规则将目录聚合为功能模块：

1. **二级目录为基本单元**：每个包含 `.py` 文件的二级目录（如 `agent_runtime/serve/`）视为一个候选模块。
2. **小目录合并**：若某二级目录下 `.py` 文件数 < 3，合并到其父级目录（一级目录）作为模块。
3. **强引用合并**：对相邻层级的目录，若 AST 分析发现 A 目录中 > 50% 的文件 import 了 B 目录的模块，且 B 也 > 50% import A，则将 A、B 合并为同一模块（它们是紧耦合的）。
4. **去重**：合并后若同一一级目录下所有二级目录都被合并上来，则只保留一级目录作为模块。

推断完成后，为每个模块生成：
- **模块名**：取最后一级目录名，转为中文友好的名称（如 `serve` → `API服务层`，`runner` → `执行引擎`）
- **路径**：模块的相对路径
- **文件数**：该模块下 `.py` 文件总数
- **核心类/函数**：提取的核心类名和函数名，合并展示（最多 5 个）
- **简介**：基于目录名、核心类名、import 关系推断的 1 句话功能描述

#### 0.5.3 展示模块列表并让用户选择

以表格形式向用户展示识别到的功能模块：

> **识别到以下功能模块：**
>
> | # | 模块名 | 路径 | 文件数 | 核心类/函数 | 简介 |
> |---|--------|------|--------|------------|------|
> | 1 | API服务层 | agent_runtime/serve/ | 15 | IRExecute, AgentServe | HTTP接口处理与路由分发 |
> | 2 | 工作流引擎 | nl_to_agent/workflow_agent/ | 23 | WorkflowRunner, NodeExecutor | 工作流调度与节点执行 |
> | 3 | LLM代理 | nl_to_agent/llm_agent/ | 12 | LLMAgent, Constructor | LLM调用与构造 |
> | ... | ... | ... | ... | ... | ... |
>
> **请选择要分析的功能模块（可多选）：**
> - 输入模块编号，如 `1,3` 表示分析模块 1 和 3
> - 输入 `all` 分析全部模块（生成全量调用图）
> - 输入 `推荐` 仅分析标注的核心业务模块

#### 0.5.4 记录选择结果

将用户选择的模块信息保存到 `$PROJECT_ROOT/.refactor_analysis/selected_modules.json`，格式：

```json
{
  "selected_modules": [
    {
      "name": "API服务层",
      "path": "agent_runtime/serve/",
      "file_count": 15,
      "core_symbols": ["IRExecute", "AgentServe"]
    }
  ],
  "selected_paths": ["agent_runtime/serve/"],
  "all_selected": false
}
```

后续所有分析步骤（阶段 1~5）**仅针对 `selected_paths` 中的路径范围执行**。若 `all_selected` 为 `true`，则回退到全量分析行为（与修改前一致）。

---

### 阶段 1：静态分析（自动执行，无需用户干预）

依次运行以下工具，所有输出写入 `$PROJECT_ROOT/.refactor_analysis/`：

> **模块范围过滤**：若阶段 0.5 用户未选择 `all`，以下所有子步骤仅处理 `selected_paths` 范围内的文件。

#### 1.1 Vulture 死代码扫描

**若用户选择了特定模块**，仅扫描选定路径：

```bash
# 仅扫描选定模块目录
vulture $PROJECT_ROOT/<selected_path1> $PROJECT_ROOT/<selected_path2> --min-confidence=80 > $PROJECT_ROOT/.refactor_analysis/vulture_report.txt
```

**若用户选择了 `all`**，扫描整个项目：

```bash
vulture $PROJECT_ROOT --min-confidence=80 > $PROJECT_ROOT/.refactor_analysis/vulture_report.txt
```

> 若项目有 vulture 白名单文件，加上 `--exclude` 参数排除已知误报路径。

#### 1.2 重复类检测

运行 Skill 自带的 `scripts/dup_finder.py`：

**若用户选择了特定模块**，使用 `--include-paths` 限定扫描范围：

```bash
python <SKILL_DIR>/scripts/dup_finder.py $PROJECT_ROOT $PROJECT_ROOT/.refactor_analysis/duplicate_classes.json --include-paths "<selected_path1>,<selected_path2>"
```

**若用户选择了 `all`**，全量扫描：

```bash
python <SKILL_DIR>/scripts/dup_finder.py $PROJECT_ROOT $PROJECT_ROOT/.refactor_analysis/duplicate_classes.json
```

输出 JSON 包含 `duplicate_pairs`（相似度 >= 0.7 的类对）和 `class_inventory`（全部类清单）。

#### 1.3 生成调用关系图

**注意：pyan3 必须通过其可执行文件调用（`pyan3` 或 `pyan3.exe`），不能用 `python -m pyan3`。**

**若用户选择了特定模块**，仅收集选定模块路径下的 Python 文件：

```bash
# 仅收集选定模块的 Python 文件
PY_FILES=$(find $PROJECT_ROOT/<selected_path1> $PROJECT_ROOT/<selected_path2> -name "*.py" -not -path "*__pycache__*" -not -path "*.refactor_analysis*" -not -path "*site-packages*")

# 使用 venv 中的 pyan3 可执行文件生成调用图
$VENV_BIN/pyan3 $PY_FILES --uses --defines --colored --grouped --annotated --dot > $PROJECT_ROOT/.refactor_analysis/call_graph.dot
```

**若用户选择了 `all`**，收集项目全部 Python 文件：

```bash
# 收集项目 Python 文件（排除缓存和分析目录）
PY_FILES=$(find $PROJECT_ROOT -name "*.py" -not -path "*__pycache__*" -not -path "*.refactor_analysis*" -not -path "*site-packages*")

# 使用 venv 中的 pyan3 可执行文件生成调用图
$VENV_BIN/pyan3 $PY_FILES --uses --defines --colored --grouped --annotated --dot > $PROJECT_ROOT/.refactor_analysis/call_graph.dot
```

> **注意**：`pyan3` 对动态特性（`getattr`、装饰器注册等）支持有限，调用图可能不完整。对于超大项目（>1000 文件），pyan3 可能极慢或 OOM，建议用 `head -500` 限制文件数量或按子目录分批生成。

若 `graphviz` 可用，额外生成图片：

```bash
dot -Tpng $PROJECT_ROOT/.refactor_analysis/call_graph.dot -o $PROJECT_ROOT/.refactor_analysis/call_graph.png
```

> **大型调用图处理**：当项目 Python 文件 >500 时，全量调用图可能过大导致 graphviz 渲染缓慢或失败。此时应：
> 1. 按核心子目录（如 `serve/`、`runner/`、`ir_runner/`）分别生成子图：
>    ```bash
>    find $PROJECT_ROOT/agent_runtime/serve $PROJECT_ROOT/agent_runtime/runner -name "*.py" | xargs pyan3 --uses --defines --dot > call_graph_core.dot
>    dot -Tpng call_graph_core.dot -o call_graph_core.png
>    dot -Tsvg call_graph_core.dot -o call_graph_core.svg
>    ```
> 2. 同时生成 SVG 格式（矢量图，支持浏览器缩放查看大型图）：
>    ```bash
>    dot -Tsvg call_graph_core.dot -o call_graph_core.svg
>    ```
> 3. 全量 .dot 文件仍保留供后续分析使用，仅不生成全量 PNG。

#### 1.4 扫描项目元信息

自动收集以下信息（用于后续生成代码理解报告），**仅扫描选定模块路径**（若用户选择了特定模块）：

- 入口点：扫描 `if __name__ == "__main__"`、Flask/FastAPI/Django 路由注册、Celery 任务等
- 配置文件：`.yaml`、`.json`、`.env`、`settings.py`、`config.py` 等
- 数据模型：SQLAlchemy `Model`、Django `Model`、Pydantic `BaseModel`、`dataclass` 等
- 外部依赖：`requirements.txt`、`pyproject.toml`、`setup.py` 中声明的第三方包

---

### 阶段 2：动态追踪（需用户提供业务场景）

#### 2.1 生成追踪脚本

将 Skill 自带的 `scripts/trace_decorator.py` 复制到 `$PROJECT_ROOT/trace_decorator.py`，并提示用户：

> **请按以下步骤操作：**
> 1. 在你的业务主入口（如 `main()`、Flask 启动脚本等）开头添加：
>    ```python
>    from trace_decorator import start_trace, stop_trace_and_save
>    start_trace("/path/to/your/project")  # 替换为实际工程根目录
>    ```
> 2. 在程序结束处（或请求处理完成后）添加：
>    ```python
>    stop_trace_and_save(".refactor_analysis/call_log.json")
>    ```
> 3. 运行 **2～5 个典型业务场景**（例如：核心 API 调用、定时任务触发、关键用户操作等）。
> 4. 完成后将生成的 `call_log.json` 确认放入 `$PROJECT_ROOT/.refactor_analysis/`。

#### 2.2 等待用户确认

询问用户："动态追踪是否已完成？是否已生成 `call_log.json`？"

- 若用户选择**跳过动态追踪**，则仅基于静态分析生成报告，并在报告中注明"未执行动态追踪，死代码判定置信度可能偏低"。
- 若用户确认完成，继续下一步。

---

### 阶段 3：合并分析结果

运行 Skill 自带的 `scripts/merge_reports.py`：

```bash
python <SKILL_DIR>/scripts/merge_reports.py $PROJECT_ROOT/.refactor_analysis/ --call-log $PROJECT_ROOT/.refactor_analysis/call_log.json
```

此脚本会：
- 对比 vulture 报告与动态调用记录，判定死代码置信度
- 为每对重复类推荐保留哪一个（优先保留被动态调用的；若都未调用，保留代码行数更多即更完整的）
- 生成 `dead_code_report.csv`、`duplicate_classes_report.csv`、`summary.json`

---

### 阶段 4：生成交付件（核心输出）

在 `$PROJECT_ROOT/.refactor_analysis/` 下必须生成以下文件：

#### 4.1 `code_understanding_report.md` — 代码理解报告（最重要的交付件）

目标：让不熟悉项目的开发人员能够**快速理解现有代码的业务逻辑**，即使不启动重构也能有效维护。

> **模块范围**：若用户在阶段 0.5 选择了特定模块，本报告**仅包含选定模块的内容**，并在开头注明分析范围。若选择了 `all`，则包含全量内容。

**必须包含以下章节：**

- **项目概览**：用 2～3 句话描述项目的整体功能和定位（例如：这是一个基于 Flask 的订单管理系统，通过 Redis 队列异步处理订单，数据持久化到 MySQL）。

- **目录结构与模块职责**：以列表或表格形式，说明每个顶层目录/核心 Python 文件的职责。基于文件内容、导入关系、命名推断。

- **核心业务流程图**：至少绘制 **2 个最重要的业务流程**，使用 Mermaid `flowchart TD` 或 `sequenceDiagram` 格式。例如：
  - 请求处理流程（从 HTTP 请求到响应）
  - 后台任务流程（从触发到完成）
  - 数据导入/导出流程

- **关键代码元素说明**：以表格列出核心类/函数：

  | 类型 | 名称 | 文件位置 | 职责 | 被谁调用 | 备注 |
  |------|------|----------|------|----------|------|

- **数据流向说明**：用文字描述主要数据从输入到输出的流转路径。例如：
  > 用户提交 JSON → `request_parser` 解析为 `Order` 对象 → `order_validator` 检查库存 → `order_saver` 写入 `orders` 表 → 返回 `order_id`

- **修改影响分析**：列出 **5 个常见修改场景**，分析影响范围和风险：

  | 修改场景 | 涉及文件/函数 | 影响范围 | 风险等级 |
  |----------|---------------|----------|----------|

- **代码导航建议**：告诉开发人员如何快速定位某类功能：
  - 通过路由查找：搜索 `@app.route`、`router.add`、`app.include_router`
  - 通过数据库表名查找：搜索 `__tablename__`、`Table(`
  - 通过异常日志定位：搜索 `log.error`、`logger.exception` 中的关键词
  - 通过调用链追踪：从入口函数沿调用图向下查看

- **待深入理解的部分**：列出静态分析无法完全理解的部分（如动态导入、`getattr` 调用、C 扩展、反射等），提示需要人工补充。

> **生成要求**：此报告必须基于已收集的分析数据（调用图、死代码报告、重复类报告、AST 信息、项目元信息）来撰写，必要时可让用户确认推测。使用清晰的中文，面向不熟悉该项目的开发人员。

#### 4.2 `refactor_plan.md` — 重构计划

包含：
- **前置步骤：补充测试覆盖**：列出覆盖率低于 50% 的模块，建议在重构前补充测试。若用户已选择补充，标注已生成测试文件；若跳过，标注"重构风险较高"。
- **第一步：删除死代码**：列出高置信度（>= 90%）的死代码，建议立即删除。中置信度的标注"需人工确认"。
- **第二步：合并重复类**：按相似度从高到低排列，说明保留哪个、如何合并。
- **第三步：优化架构**：基于调用图和模块职责分析，建议分层改进方向（如分离 I/O 与业务逻辑、提取公共基类等）。
- **执行建议**：每个步骤给出具体的 git 操作提示（如先创建分支、逐步删除、每步运行测试验证）。

#### 4.3 其他交付件（由脚本自动生成）

- `selected_modules.json`：用户选择的功能模块信息（模块名、路径、是否全选）
- `dead_code_report.csv`：列 `type, name, file, confidence, suggestion`
- `duplicate_classes_report.csv`：列 `classA_file, classA_name, classB_file, classB_name, similarity, keep_which`
- `call_graph.dot` / `call_graph.png` / `call_graph_core.png` / `call_graph_core.svg`：调用关系图
- `vulture_report.txt`：vulture 原始输出
- `duplicate_classes.json`：重复类完整 JSON 数据
- `summary.json`：分析摘要统计
- `test_coverage_report.json`：测试覆盖分析结果（含模块覆盖率、未覆盖关键类、生成的测试文件清单）

---

### 阶段 5：测试覆盖检查（重构安全网）

重构的前提是**有测试用例保证功能不变**。此阶段扫描项目中所有生产代码类/函数的测试覆盖情况，识别缺失测试的关键模块，并让用户决定是否补充测试。

> **模块范围**：若用户在阶段 0.5 选择了特定模块，仅检查选定模块的测试覆盖情况。

#### 5.1 扫描测试覆盖情况

对 `duplicate_classes.json` 中的 `class_inventory` 和 vulture 报告中涉及的生产代码，执行以下分析：

1. **定位测试目录**：扫描项目中常见的测试目录模式：
   - `tests/`、`test/`、`*_test/`、`tests/*/`
   - `conftest.py` 所在目录
   - 文件名匹配 `test_*.py` 或 `*_test.py` 的文件

2. **建立测试映射**：对每个测试文件，通过 AST 解析提取：
   - 直接 import 的生产代码类/函数
   - 测试函数/方法名中隐含的被测目标（如 `test_workflow_runner_execute` → `WorkflowRunner.execute`）
   - `@pytest.mark.parametrize`、`@patch`、`@mock` 等中引用的目标

3. **按功能模块分组**：将生产代码按业务功能模块分组（基于目录结构推断），统计每个模块的：

   | 模块 | 生产代码类数 | 已有测试的类数 | 覆盖率 | 未覆盖的关键类 |
   |------|-------------|---------------|--------|---------------|

   > 模块划分规则：按顶层目录（如 `agent_runtime/serve/`、`agent_runtime/runner/`）或第二级目录聚合。若某目录下类数 <3，合并到父级目录。

4. **输出覆盖报告**：将结果写入 `$PROJECT_ROOT/.refactor_analysis/test_coverage_report.json`，格式：

   ```json
   {
     "modules": [
       {
         "name": "agent_runtime/serve",
         "source_classes": ["ir_execute", "..."],
         "tested_classes": ["ir_execute"],
         "coverage_ratio": 0.3,
         "untested_critical": ["ir_execute_streaming", "ir_execute_blocking"]
       }
     ],
     "total_classes": 2126,
     "total_tested": 420,
     "overall_ratio": 0.20
   }
   ```

#### 5.2 用户选择补充范围

向用户展示模块覆盖摘要表，并询问：

> **以下功能模块缺乏测试覆盖，重构前建议补充测试用例：**
>
> | # | 模块 | 生产类数 | 已测试 | 覆盖率 | 未覆盖关键类 |
> |---|------|---------|--------|--------|-------------|
> | 1 | agent_runtime/serve | 12 | 3 | 25% | ir_execute, ir_delete, ... |
> | 2 | agent_runtime/runner | 8 | 1 | 13% | WorkflowRunner, ReActAgentRunner, ... |
> | ... | ... | ... | ... | ... | ... |
>
> 请选择要补充测试的模块（可多选）：
> - 输入模块编号（如 `1,3,5`）
> - 输入 `all` 补充所有模块的测试
> - 输入 `skip` 跳过此步骤

**用户选择后**，对选定的模块逐个生成测试用例骨架：

#### 5.3 生成测试用例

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
   # tests/test_workflow_runner.py
   import pytest
   from unittest.mock import AsyncMock, patch, MagicMock

   from agent_runtime.runner.workflow_runner import WorkflowRunner


   @pytest.fixture
   def runner():
       with patch("agent_runtime.runner.workflow_runner.RedisClientManager"):
           with patch("agent_runtime.runner.workflow_runner.get_storage_provider"):
               yield WorkflowRunner()


   class TestWorkflowRunner:
       def test_run_streaming_basic(self, runner):
           """测试 IR 工作流流式执行的基本路径"""
           # TODO: 补充具体断言
           pass

       @pytest.mark.asyncio
       async def test_run_streaming_with_interrupted_session(self, runner):
           """测试中断会话的恢复"""
           # TODO: 补充具体断言
           pass

       def test_run_blocking(self, runner):
           """测试阻塞模式执行"""
           # TODO: 补充具体断言
           pass

       def test_build_global_state_params(self, runner):
           """测试全局状态参数构建"""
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

### 阶段 6：总结与交互

1. 向用户展示报告摘要：
   - 发现多少个死代码候选
   - 发现多少对重复类
   - 动态追踪是否已执行
   - 测试覆盖情况（总体覆盖率、已补充的测试文件数）
2. 告知用户完整报告路径：`$PROJECT_ROOT/.refactor_analysis/`
3. 询问用户是否需要：
   - 针对某个特定模块进行更深入的分析
   - 生成针对某个具体删除/合并操作的代码 diff
   - 在当前项目中实际执行某个重构步骤

---

## 注意事项

- 所有 Python 工具安装和运行均在虚拟环境中进行，**不污染系统 Python**。
- 动态追踪的准确性依赖用户执行足够全面的业务场景。建议至少覆盖 80% 的常用功能。
- 若某个工具安装失败（如 `pyan3`），**自动跳过并继续**，不中断整体流程。在报告中注明跳过的工具。
- **系统级工具缺失时应自动尝试安装**，而非仅提示用户手动安装。安装顺序：winget → choco（Windows）、brew（macOS）、apt-get → yum（Linux）。安装失败则降级提示。
- 生成的临时脚本（`trace_decorator.py`、`dup_finder.py`）默认保留在项目中，便于复查。
- 对于 Windows 用户，所有路径使用正斜杠或由 `pathlib` 自动处理，不硬编码 Unix 路径。
- 若项目使用 `pyproject.toml` 或 `poetry`，优先读取其声明依赖而非 `requirements.txt`。
- **阶段3（合并分析结果）即使没有动态追踪数据也应执行**，此时 `called_set` 为空，所有死代码仅基于静态置信度判定。
- **重构前必须有测试覆盖作为安全网**：阶段5的测试覆盖检查不可跳过（用户可选择不补充测试，但必须在重构计划中标注风险）。生成的测试骨架需用户补充具体断言后才能作为真正的安全网。

---

## 使用示例

```
/code-refactor
```

然后按提示输入项目路径，选择是否执行动态追踪，等待分析完成。
