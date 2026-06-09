---
name: code-analysis
description: 对Python工程进行代码分析——检测死代码、发现重复类、生成调用图，输出代码理解报告。适用于理解遗留项目、代码审查、重构前的现状摸底。
---

# Python 工程代码分析

你是一位专业的 Python 代码分析专家。你的任务是：自动安装所需工具，按顺序执行静态分析与动态追踪，最终输出**代码理解报告和分析数据**——帮助开发人员快速理解现有代码的业务逻辑和结构。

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
- 所有 Python 包安装到用户通过环境变量 `CODE_ANALYSIS_TOOLS_HOME` 指定的虚拟环境中（默认 `~/.code_analysis_tools/venv`）。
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
PY_FILES=$(find $PROJECT_ROOT -name "*.py" -not -path "*__pycache__*" -not -path "*.code_analysis*" | head -500)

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
| `git` | `git --version` | 读取项目历史（可选，用于入口活跃度分析） | 通常预装，无需自动安装 |

---

## 执行步骤

### 阶段 1：环境初始化

1. 询问用户提供待分析 Python 工程的**根目录绝对路径**，记为 `PROJECT_ROOT`。验证路径存在。
2. 读取环境变量 `CODE_ANALYSIS_TOOLS_HOME`，若未设置则使用默认值 `~/.code_analysis_tools`，并告知用户。
3. 在 `$CODE_ANALYSIS_TOOLS_HOME/venv` 下创建 Python 虚拟环境（若不存在）：

   **Linux/macOS:**
   ```bash
   python3 -m venv $CODE_ANALYSIS_TOOLS_HOME/venv
   source $CODE_ANALYSIS_TOOLS_HOME/venv/bin/activate
   pip install --upgrade pip
   pip install vulture pyan3 coverage
   ```

   **Windows:**
   ```bash
   python -m venv %CODE_ANALYSIS_TOOLS_HOME%\venv
   %CODE_ANALYSIS_TOOLS_HOME%\venv\Scripts\activate
   pip install --upgrade pip
   pip install vulture pyan3 coverage
   ```

   若某个 Python 包安装失败，记录错误并跳过该包，**不中断流程**。

4. 检测 `graphviz` 是否可用：`dot -V`。若不可用，**自动尝试安装**（按"工具自动安装策略"中的 Graphviz 部分执行）。安装后再次检测。若仍不可用，提示用户手动安装但**不中断流程**。
5. 在 `$PROJECT_ROOT` 下创建输出目录 `.code_analysis/`。

---

### 阶段 2：功能模块识别与选择

目标：将工程拆分为功能模块，让用户选择要分析的范围，避免全量调用图过大导致不可读。

#### 2.1 扫描目录结构

遍历 `PROJECT_ROOT` 下的目录树，收集每个目录的：
- `.py` 文件数量
- 核心类名列表（通过 AST 提取 `class` 定义，取前 5 个）
- 核心函数名列表（顶层 `def`，取前 5 个）

排除以下目录（不作为功能模块候选）：
- `__pycache__`、`.code_analysis`、`site-packages`、`venv`、`.venv`、`node_modules`、`tests`、`test`、`migrations`
- 名称以 `.` 开头的隐藏目录

#### 2.2 智能推断功能模块

基于以下规则将代码聚合为**业务功能模块**（而非代码分层模块）：

1. **提取业务实体关键词**：扫描所有 `.py` 文件中的类名和函数名，提取业务实体词根。规则：
   - 去掉常见技术后缀：`Service`、`Handler`、`View`、`Controller`、`DAO`、`Repository`、`Manager`、`Helper`、`Util`、`Mixin`、`Wrapper`
   - 去掉常见技术前缀：`Base`、`Abstract`、`Test`、`Mock`
   - 剩余部分即为业务实体词根（如 `OrderService` → `Order`，`UserDAO` → `User`，`PaymentCallback` → `Payment`）
   - 对驼峰命名拆分为独立单词后匹配（如 `OrderItem` → `OrderItem`，归入 `Order` 域）

2. **按业务实体聚合文件**：将包含同一业务实体词根的文件归入同一业务模块，**跨目录层级聚合**（即同一业务功能的 API 层、Service 层、DAO 层代码归入同一模块）：
   - 文件中类名/函数名包含 `Order` → 归入"订单管理"模块
   - 文件中类名/函数名包含 `User` → 归入"用户管理"模块
   - 若一个文件包含多个业务实体词根，按出现频次最高的词根归类

3. **合并小模块**：若某业务模块下文件数 < 3，尝试与语义相近的模块合并（如 `Invoice` 合入 `Order`，`Role` 合入 `User`）。若无可合并对象，保留为独立模块。

4. **处理未归类文件**：无法提取业务实体词根的文件（如纯工具类、配置类），按以下规则处理：
   - 文件名或路径含 `util`/`helper`/`common`/`config`/`middleware` → 归入"通用基础"模块
   - 其余 → 归入"其他"模块

5. **强引用合并**：若两个业务模块之间 > 50% 的文件存在互相 import，且语义上确属同一业务域（如 `Order` 与 `Cart`），则合并。

推断完成后，为每个模块生成：
- **模块名**：基于业务实体词根，转为中文业务名称（如 `Order` → `订单管理`，`User` → `用户管理`，`Payment` → `支付系统`）
- **路径**：模块包含的所有文件所在目录（可能有多个跨层目录）
- **文件数**：该模块下 `.py` 文件总数
- **核心类/函数**：提取的核心类名和函数名，合并展示（最多 5 个）
- **简介**：基于业务实体词根、核心类名、调用关系推断的 1 句话业务功能描述

#### 2.3 展示模块列表并让用户选择

以表格形式向用户展示识别到的功能模块：

> **识别到以下业务功能模块：**
>
> | # | 模块名 | 路径 | 文件数 | 核心类/函数 | 简介 |
> |---|--------|------|--------|------------|------|
> | 1 | 订单管理 | app/api/order.py, core/service/order_svc.py, core/dao/order_dao.py | 15 | OrderService, OrderView, OrderDAO | 订单创建、查询、状态流转及库存扣减 |
> | 2 | 用户管理 | app/api/user.py, core/service/user_svc.py, core/dao/user_dao.py | 12 | UserService, UserView, UserDAO | 用户注册、登录、权限分配 |
> | 3 | 支付系统 | app/api/payment.py, core/service/payment_svc.py | 8 | PaymentService, PaymentCallback | 支付下单、回调处理、退款 |
> | 4 | 通用基础 | app/middleware/, core/config.py, utils/ | 6 | AuthMiddleware, AppConfig | 认证中间件、配置加载、通用工具 |
> | ... | ... | ... | ... | ... | ... |
>
> **请选择要分析的功能模块（可多选）：**
> - 输入模块编号，如 `1,3` 表示分析模块 1 和 3
> - 输入 `all` 分析全部模块（生成全量调用图）
> - 输入 `推荐` 仅分析标注的核心业务模块

#### 2.4 记录选择结果

将用户选择的模块信息保存到 `$PROJECT_ROOT/.code_analysis/selected_modules.json`，格式：

```json
{
  "selected_modules": [
    {
      "name": "订单管理",
      "paths": ["app/api/order.py", "core/service/order_svc.py", "core/dao/order_dao.py"],
      "file_count": 15,
      "core_symbols": ["OrderService", "OrderView", "OrderDAO"]
    }
  ],
  "selected_paths": ["app/api/order.py", "core/service/order_svc.py", "core/dao/order_dao.py"],
  "all_selected": false
}
```

后续所有分析步骤**仅针对 `selected_paths` 中的路径范围执行**。若 `all_selected` 为 `true`，则回退到全量分析行为。

---

### 阶段 3：确认业务功能入口

目标：让用户提供项目中实际使用的业务功能入口，使后续分析能从真实入口出发追踪代码路径，避免对未使用代码产生错误推断。

#### 3.1 自动探测候选入口

在选定模块范围内（基于阶段 2 的 `selected_paths`），自动扫描以下入口模式：

| 入口类型 | 检测模式 | 说明 |
|----------|----------|------|
| RESTful API | `@app.route`、`@router.get/post/put/delete`、`app.include_router` | Flask/FastAPI 路由注册 |
| gRPC 服务 | `add_<Service>Servicer_to_server` | gRPC 服务注册 |
| 定时任务 | `@celery.task`、`@shared_task`、`@scheduler.scheduled_job` | Celery/APScheduler 任务 |
| 消息消费者 | `@consumer`、`@rabbitmq_handler`、`on_message` | 消息队列消费者 |
| 初始化入口 | `if __name__ == "__main__"`、`def main()`、`def init()` | 程序/模块启动入口 |
| 应用工厂 | `def create_app()`、`def get_app()` | Flask/FastAPI 应用工厂 |
| 事件处理 | `@event_handler`、`@on_event`、`@listener` | 事件驱动入口 |

#### 3.2 入口活跃度初步分析

对每个探测到的入口，执行以下快速分析以推断其是否可能仍在使用：

1. **引用计数**：在整个项目代码中搜索对该入口函数/类的引用（import、直接调用），统计引用次数。引用数 = 0 且非路由注册入口 → 可能废弃。

2. **路由注册检测**（仅 RESTful API）：
   - 检查该路由所在的路由组/Blueprint 是否在 `create_app()` 或 `main()` 中被注册（`register_blueprint`、`include_router`）
   - 若路由未被任何应用注册 → **可能废弃**

3. **调用链深度**：从该入口出发，沿 AST 调用链向下追踪 1 层，统计其直接调用的函数数量。调用链深度 = 0（入口函数体为空或仅 pass）→ **可能废弃**

4. **注释/命名线索**：
   - 函数名或路由路径包含 `deprecated`、`old`、`legacy`、`unused`、`test`、`_backup` → **可能废弃**
   - 函数上方有 `# deprecated`、`# TODO: remove` 等注释 → **可能废弃**
   - 函数体被 `# noqa` 标注 → 标记为需人工确认

5. **Git 活跃度**（若 git 可用）：
   - 检查该入口函数所在文件最近一次修改时间
   - 超过 6 个月未修改 → 标记为低活跃

综合以上信号，为每个入口给出**初步状态建议**：

| 状态标签 | 含义 | 判定规则 |
|----------|------|----------|
| 🟢 可能活跃 | 入口有明显使用迹象 | 有引用且调用链深度 > 0，无废弃线索 |
| 🟡 需确认 | 无法确定是否仍在使用 | 引用数 = 0 但有调用链，或有废弃线索但引用数 > 0 |
| 🔴 可能废弃 | 入口可能已不再使用 | 路由未注册，或调用链深度 = 0，或有明确废弃命名/注释 |

> **重要**：以上状态仅为基于静态扫描的初步推断，**可能不准确**。最终是否在用必须由用户确认。

扫描完成后，将探测结果整理为候选列表：

| # | 状态 | 入口类型 | 位置 | 符号名 | 文件 | 推断依据 |
|---|------|----------|------|--------|------|----------|
| 1 | 🟢 可能活跃 | RESTful API | @router.post("/order/create") | create_order | api/order_api.py:42 | 引用3次，调用链深度5 |
| 2 | 🟡 需确认 | RESTful API | @router.get("/legacy/list") | legacy_list | api/old_api.py:18 | 命名含legacy，引用1次 |
| 3 | 🔴 可能废弃 | 初始化入口 | if __name__ == "__main__" | main | tools/migrate.py:5 | 调用链深度0，6月未修改 |

#### 3.3 询问用户确认业务入口

向用户展示探测结果，并询问：

> **以下是自动探测到的业务功能入口（状态为初步推断，可能不准确，请以实际业务为准）：**
>
> | # | 状态 | 入口类型 | 位置 | 符号名 | 文件 | 推断依据 |
> |---|------|----------|------|--------|------|----------|
> | ... | ... | ... | ... | ... | ... | ... |
>
> **请确认项目中实际在用的业务入口：**
> 1. 从上方列表中选择：输入编号如 `1,2,3`（建议优先选择 🟢 可能活跃 的入口）
> 2. 补充未探测到的入口：直接输入文件路径和函数/类名，如 `api/internal_api.py:InternalHandler.process`
> 3. 若无法确定入口：输入 `skip`
>
> **提示**：提供准确的业务入口能大幅提升分析准确性——后续分析将从这些入口出发追踪实际代码路径，仅对这些路径上的代码进行死代码判定和调用关系分析。若无法提供入口，分析仍可继续，但结果可能包含较多误报。

#### 3.4 记录业务入口

将用户确认的入口保存到 `$PROJECT_ROOT/.code_analysis/business_entries.json`，格式：

```json
{
  "entries": [
    {
      "type": "RESTful API",
      "symbol": "create_order",
      "file": "api/order_api.py",
      "line": 42,
      "auto_status": "likely_active",
      "status_evidence": "引用3次，调用链深度5"
    },
    {
      "type": "应用工厂",
      "symbol": "create_app",
      "file": "app/app.py",
      "line": 8,
      "auto_status": "likely_active",
      "status_evidence": "引用2次，调用链深度3"
    }
  ],
  "user_confirmed": true
}
```

若用户输入 `skip`，仍生成该文件，但 `user_confirmed` 为 `false`，`entries` 为空数组：

```json
{
  "entries": [],
  "user_confirmed": false
}
```

#### 3.5 对后续分析的影响

- **若 `user_confirmed` 为 `true`**（用户提供了业务入口）：
  - **阶段 4.3 调用图**：从用户指定的入口函数出发，沿调用链向下追踪，仅包含从这些入口可达的函数/类节点（入口可达子图）
  - **阶段 7 代码理解报告**：基于入口可达的代码路径撰写，死代码判定置信度更高
  - 报告开头注明：**"本报告基于用户确认的业务入口进行分析，分析范围：[入口列表]"**

- **若 `user_confirmed` 为 `false`**（用户未提供业务入口）：
  - 回退到全量静态分析
  - 报告开头**醒目标注**：**"⚠️ 未提供业务功能入口，分析结果可能包含较多误报——部分被标记为死代码的函数可能实际在业务中使用。建议在后续迭代中补充业务入口信息以提升准确性。"**
  - 死代码判定的置信度整体降低 10%（保守估计）

---

### 阶段 4：深入追踪选定模块的调用链

**这是分析选定业务模块的核心阶段，决定了后续所有分析结果的质量。必须严格执行，不可跳过或浅化。**

目标：从阶段 3 确认的业务入口出发，沿调用链**逐层深入追踪**，完整理解该模块的运行时行为和数据流，而非仅做文件级扫描。

#### 4.1 构建入口可达调用树

从每个确认的业务入口函数出发，执行以下追踪过程：

1. **读取入口函数完整源码**：使用 Read 工具读取入口函数所在文件的完整内容，理解其逻辑结构。

2. **提取直接调用**：从入口函数的函数体中，提取所有直接调用的函数/方法（包括 `self.xxx()`、`obj.method()`、`module.func()` 等调用形式）。

3. **递归追踪每个被调用函数**：对每个被调用函数，重复步骤 1～2，读取其完整源码并提取其调用目标。**追踪深度无硬性上限，追踪至以下情况停止**：
   - 函数体为空 / 仅含 `pass`
   - 调用的是标准库或第三方库函数（如 `json.dumps`、`db.execute`）
   - 已在同一调用路径上出现过（防止循环）
   - 函数定义不在选定模块范围内且不在模块的跨模块依赖中（见 4.3）

4. **记录调用树**：将追踪结果构建为树形结构，保存到 `$PROJECT_ROOT/.code_analysis/call_tree.json`，格式：

```json
{
  "entry": "create_order",
  "file": "api/order_api.py",
  "line": 42,
  "calls": [
    {
      "symbol": "OrderService.create",
      "file": "core/service/order_svc.py",
      "line": 15,
      "calls": [
        {
          "symbol": "OrderDAO.insert",
          "file": "core/dao/order_dao.py",
          "line": 8,
          "calls": []
        },
        {
          "symbol": "InventoryService.deduct",
          "file": "core/service/inventory_svc.py",
          "line": 22,
          "calls": [...]
        }
      ]
    }
  ]
}
```

#### 4.2 深入阅读每个节点实现

对调用树中的**每个非叶节点**，必须完成以下深入阅读：

1. **完整读取函数源码**：使用 Read 工具读取函数完整实现（不是只看函数签名或前几行）。

2. **理解分支逻辑**：识别函数中的 `if/elif/else`、`try/except`、`for/while` 等控制流，记录每个分支的触发条件和执行路径。

3. **追踪数据变形**：记录函数入参如何被加工、传递、返回——即数据从入参到出参的变换过程。特别关注：
   - 数据结构转换（如 dict → Model 对象 → ORM 实体）
   - 字段增删改（如只取 dict 的部分字段、追加计算字段）
   - 校验/过滤逻辑（如合法性检查、权限过滤）

4. **识别副作用**：记录函数中的外部交互（数据库读写、缓存操作、消息发送、HTTP 调用、日志记录等）。

5. **标记异常路径**：记录 `try/except` 中捕获的异常类型、处理方式（重试/降级/抛出/忽略）和对应的业务含义。

将以上深入阅读结果保存到 `$PROJECT_ROOT/.code_analysis/function_details.json`，格式：

```json
[
  {
    "symbol": "OrderService.create",
    "file": "core/service/order_svc.py",
    "line": 15,
    "source_hash": "abc123",
    "branches": [
      {"condition": "order.amount > threshold", "path": "走大额审批流程", "calls": ["ApprovalService.submit"]},
      {"condition": "else", "path": "走普通创建流程", "calls": ["OrderDAO.insert"]}
    ],
    "data_transform": "dict → OrderModel(校验字段) → OrderEntity(追加order_no, status=CREATED) → 返回order_id",
    "side_effects": ["OrderDAO.insert 写入 orders 表", "EventBus.publish 发送订单创建事件"],
    "exception_handling": [
      {"exception": "ValidationError", "handling": "抛出400给调用方", "business_meaning": "入参不合法"},
      {"exception": "DBIntegrityError", "handling": "重试1次后抛出", "business_meaning": "订单号重复"}
    ]
  }
]
```

#### 4.3 追踪跨模块依赖

选定模块的代码通常会调用其他模块的函数（如订单模块调用库存模块）。对这些跨模块调用：

1. **识别跨模块调用**：从调用树中筛选出目标函数不在 `selected_paths` 范围内的调用节点。

2. **浅层追踪跨模块依赖**：对每个跨模块调用，读取其函数签名和 docstring，理解其**接口语义**（做什么、入参含义、返回值含义），但**不深入其内部实现**（那属于其他模块的分析范围）。

3. **记录跨模块依赖**：保存到 `$PROJECT_ROOT/.code_analysis/cross_module_deps.json`，格式：

```json
[
  {
    "from_symbol": "OrderService.create",
    "from_file": "core/service/order_svc.py",
    "to_symbol": "InventoryService.deduct",
    "to_file": "core/service/inventory_svc.py",
    "interface_summary": "扣减库存，传入 sku_id 和数量，返回扣减结果，库存不足时抛出 InsufficientStockError",
    "call_context": "创建订单后扣减库存，扣减失败则回滚订单"
  }
]
```

#### 4.4 验证追踪完整性

追踪完成后，执行以下检查确保没有遗漏：

1. **调用树覆盖检查**：统计选定模块中所有函数/方法，对比调用树中已追踪到的函数，列出**未被追踪到的函数**及其可能原因（被条件分支隔离、通过反射/装饰器注册、确实未使用等）。

2. **入口可达性检查**：确认每个选定模块的确认入口都能沿调用树到达至少一个叶节点（数据库/外部调用/返回值），否则可能存在追踪中断。

3. **未覆盖函数标记**：将未被入口调用树覆盖的函数标记为"未从确认入口可达"，供后续死代码分析参考。

#### 4.5 约束与红线

> **以下行为严格禁止，违反将导致分析结果完全失真：**
>
> - **禁止只读文件列表/目录结构就推断业务逻辑**。业务逻辑在函数实现中，不在文件名和目录结构中。
> - **禁止只读函数签名/类定义就推断职责**。必须读取函数体完整实现，理解分支逻辑和数据流。
> - **禁止用"该文件包含 X 相关代码"这类泛泛描述代替具体分析**。必须给出具体函数之间的调用关系和数据变换过程。
> - **禁止跳过异常处理和边界条件**。这些往往是业务规则的关键表达（如"库存不足时抛异常→上层回滚"就是核心业务规则）。
> - **禁止将未追踪到的函数臆测为死代码**。未被入口调用树覆盖的函数可能是通过装饰器、反射、配置化方式注册的，需要进一步确认。

---

### 阶段 5：静态分析（基于调用树的定向分析）

依次运行以下工具，所有输出写入 `$PROJECT_ROOT/.code_analysis/`：

> **重要**：静态分析的工具输出（vulture、pyan3）仅作为**辅助参考**。对选定模块的核心结论（业务流程、数据流、死代码判定）必须以阶段 4 深入追踪的结果为准，工具输出与深入追踪结论冲突时，以深入追踪结论为准。

#### 5.1 Vulture 死代码扫描

**若用户选择了特定模块**，仅扫描选定路径：

```bash
# 仅扫描选定模块目录
vulture $PROJECT_ROOT/<selected_path1> $PROJECT_ROOT/<selected_path2> --min-confidence=80 > $PROJECT_ROOT/.code_analysis/vulture_report.txt
```

**若用户选择了 `all`**，扫描整个项目：

```bash
vulture $PROJECT_ROOT --min-confidence=80 > $PROJECT_ROOT/.code_analysis/vulture_report.txt
```

> 若项目有 vulture 白名单文件，加上 `--exclude` 参数排除已知误报路径。

#### 5.2 重复类检测

运行 Skill 自带的 `scripts/dup_finder.py`：

**若用户选择了特定模块**，使用 `--include-paths` 限定扫描范围：

```bash
python <SKILL_DIR>/scripts/dup_finder.py $PROJECT_ROOT $PROJECT_ROOT/.code_analysis/duplicate_classes.json --include-paths "<selected_path1>,<selected_path2>"
```

**若用户选择了 `all`**，全量扫描：

```bash
python <SKILL_DIR>/scripts/dup_finder.py $PROJECT_ROOT $PROJECT_ROOT/.code_analysis/duplicate_classes.json
```

输出 JSON 包含 `duplicate_pairs`（相似度 >= 0.7 的类对）和 `class_inventory`（全部类清单）。

#### 5.3 生成调用关系图

**注意：pyan3 必须通过其可执行文件调用（`pyan3` 或 `pyan3.exe`），不能用 `python -m pyan3`。**

**若用户选择了特定模块**，仅收集选定模块路径下的 Python 文件：

```bash
# 仅收集选定模块的 Python 文件
PY_FILES=$(find $PROJECT_ROOT/<selected_path1> $PROJECT_ROOT/<selected_path2> -name "*.py" -not -path "*__pycache__*" -not -path "*.code_analysis*" -not -path "*site-packages*")

# 使用 venv 中的 pyan3 可执行文件生成调用图
$VENV_BIN/pyan3 $PY_FILES --uses --defines --colored --grouped --annotated --dot > $PROJECT_ROOT/.code_analysis/call_graph.dot
```

**若用户选择了 `all`**，收集项目全部 Python 文件：

```bash
# 收集项目 Python 文件（排除缓存和分析目录）
PY_FILES=$(find $PROJECT_ROOT -name "*.py" -not -path "*__pycache__*" -not -path "*.code_analysis*" -not -path "*site-packages*")

# 使用 venv 中的 pyan3 可执行文件生成调用图
$VENV_BIN/pyan3 $PY_FILES --uses --defines --colored --grouped --annotated --dot > $PROJECT_ROOT/.code_analysis/call_graph.dot
```

> **注意**：`pyan3` 对动态特性（`getattr`、装饰器注册等）支持有限，调用图可能不完整。对于超大项目（>1000 文件），pyan3 可能极慢或 OOM，建议用 `head -500` 限制文件数量或按子目录分批生成。

若 `graphviz` 可用，额外生成图片：

```bash
dot -Tpng $PROJECT_ROOT/.code_analysis/call_graph.dot -o $PROJECT_ROOT/.code_analysis/call_graph.png
```

> **大型调用图处理**：当项目 Python 文件 >500 时，全量调用图可能过大导致 graphviz 渲染缓慢或失败。此时应：
> 1. 按核心子目录分别生成子图：
>    ```bash
>    find $PROJECT_ROOT/app/api $PROJECT_ROOT/core/service -name "*.py" | xargs pyan3 --uses --defines --dot > call_graph_core.dot
>    dot -Tpng call_graph_core.dot -o call_graph_core.png
>    dot -Tsvg call_graph_core.dot -o call_graph_core.svg
>    ```
> 2. 同时生成 SVG 格式（矢量图，支持浏览器缩放查看大型图）：
>    ```bash
>    dot -Tsvg call_graph_core.dot -o call_graph_core.svg
>    ```
> 3. 全量 .dot 文件仍保留供后续分析使用，仅不生成全量 PNG。

#### 5.4 扫描项目元信息

自动收集以下信息（用于后续生成代码理解报告），**仅扫描选定模块路径**（若用户选择了特定模块）：

- 入口点：扫描 `if __name__ == "__main__"`、Flask/FastAPI/Django 路由注册、Celery 任务等
- 配置文件：`.yaml`、`.json`、`.env`、`settings.py`、`config.py` 等
- 数据模型：SQLAlchemy `Model`、Django `Model`、Pydantic `BaseModel`、`dataclass` 等
- 外部依赖：`requirements.txt`、`pyproject.toml`、`setup.py` 中声明的第三方包

---

### 阶段 6：动态追踪（需用户提供业务场景）

#### 6.1 生成追踪脚本

将 Skill 自带的 `scripts/trace_decorator.py` 复制到 `$PROJECT_ROOT/trace_decorator.py`，并提示用户：

> **请按以下步骤操作：**
> 1. 在你的业务主入口（如 `main()`、Flask 启动脚本等）开头添加：
>    ```python
>    from trace_decorator import start_trace, stop_trace_and_save
>    start_trace("/path/to/your/project")  # 替换为实际工程根目录
>    ```
> 2. 在程序结束处（或请求处理完成后）添加：
>    ```python
>    stop_trace_and_save(".code_analysis/call_log.json")
>    ```
> 3. 运行 **2～5 个典型业务场景**（例如：核心 API 调用、定时任务触发、关键用户操作等）。
> 4. 完成后将生成的 `call_log.json` 确认放入 `$PROJECT_ROOT/.code_analysis/`。

#### 6.2 等待用户确认

询问用户："动态追踪是否已完成？是否已生成 `call_log.json`？"

- 若用户选择**跳过动态追踪**，则仅基于静态分析生成报告，并在报告中注明"未执行动态追踪，死代码判定置信度可能偏低"。
- 若用户确认完成，继续下一步。

---

### 阶段 7：合并分析结果

运行 Skill 自带的 `scripts/merge_reports.py`：

```bash
python <SKILL_DIR>/scripts/merge_reports.py $PROJECT_ROOT/.code_analysis/ --call-log $PROJECT_ROOT/.code_analysis/call_log.json
```

此脚本会：
- 对比 vulture 报告与动态调用记录，判定死代码置信度
- 为每对重复类推荐保留哪一个（优先保留被动态调用的；若都未调用，保留代码行数更多即更完整的）
- 生成 `dead_code_report.csv`、`duplicate_classes_report.csv`、`summary.json`

---

### 阶段 8：生成代码理解报告（核心输出）

在 `$PROJECT_ROOT/.code_analysis/` 下必须生成以下文件：

#### 8.1 `code_understanding_report.md` — 代码理解报告（最重要的交付件）

目标：让不熟悉项目的开发人员能够**快速理解现有代码的业务逻辑**。

> **模块范围**：若用户在阶段 2 选择了特定模块，本报告**仅包含选定模块的内容**，并在开头注明分析范围。若选择了 `all`，则包含全量内容。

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

> **生成要求**：此报告必须基于阶段 4 深入追踪的数据（`call_tree.json`、`function_details.json`、`cross_module_deps.json`）来撰写。**禁止凭文件名/目录结构推断业务逻辑，每个结论必须有具体的函数调用链或数据流作为依据。** 必要时可让用户确认推测。使用清晰的中文，面向不熟悉该项目的开发人员。
>
> **选定模块报告的额外要求**：当用户选择了特定业务模块时，报告必须体现深入追踪的成果：
> - **核心业务流程图**必须基于 `call_tree.json` 中的真实调用链绘制，不能虚构或推测
> - **关键代码元素说明**中的"职责"和"被谁调用"列必须来自 `function_details.json` 中的实际分析，不能写"处理相关逻辑"等模糊描述
> - **数据流向说明**必须体现 `function_details.json` 中的 `data_transform` 信息，描述数据在每个函数中的具体变换
> - **修改影响分析**必须基于调用链的实际可达范围，不能笼统写"可能影响其他模块"

#### 8.2 其他交付件（由脚本自动生成）

- `selected_modules.json`：用户选择的功能模块信息（模块名、路径、是否全选）
- `business_entries.json`：用户确认的业务功能入口信息（入口类型、符号、文件、是否用户确认）
- `dead_code_report.csv`：列 `type, name, file, confidence, suggestion`
- `duplicate_classes_report.csv`：列 `classA_file, classA_name, classB_file, classB_name, similarity, keep_which`
- `call_graph.dot` / `call_graph.png` / `call_graph_core.png` / `call_graph_core.svg`：调用关系图
- `vulture_report.txt`：vulture 原始输出
- `duplicate_classes.json`：重复类完整 JSON 数据
- `summary.json`：分析摘要统计

---

### 阶段 9：总结与交互

1. 向用户展示报告摘要：
   - 发现多少个死代码候选
   - 发现多少对重复类
   - 动态追踪是否已执行
   - 业务入口确认情况（已确认 / 未确认，若未确认则醒目提醒分析结果可能存在误报）
2. 告知用户完整报告路径：`$PROJECT_ROOT/.code_analysis/`
3. 询问用户是否需要：
   - 针对某个特定模块进行更深入的分析
   - 重新选择模块范围进行分析

---

## 注意事项

- 所有 Python 工具安装和运行均在虚拟环境中进行，**不污染系统 Python**。
- 动态追踪的准确性依赖用户执行足够全面的业务场景。建议至少覆盖 80% 的常用功能。
- 若某个工具安装失败（如 `pyan3`），**自动跳过并继续**，不中断整体流程。在报告中注明跳过的工具。
- **系统级工具缺失时应自动尝试安装**，而非仅提示用户手动安装。安装顺序：winget → choco（Windows）、brew（macOS）、apt-get → yum（Linux）。安装失败则降级提示。
- 生成的临时脚本（`trace_decorator.py`、`dup_finder.py`）默认保留在项目中，便于复查。
- 对于 Windows 用户，所有路径使用正斜杠或由 `pathlib` 自动处理，不硬编码 Unix 路径。
- 若项目使用 `pyproject.toml` 或 `poetry`，优先读取其声明依赖而非 `requirements.txt`。
- **阶段7（合并分析结果）即使没有动态追踪数据也应执行**，此时 `called_set` 为空，所有死代码仅基于静态置信度判定。
- **阶段4（深入追踪调用链）是分析选定模块时最关键的阶段**，必须严格执行。若跳过此阶段直接进入静态分析，将导致分析结果基于浅层推断而严重失真。
- 输出目录为 `.code_analysis/`，`code-refactor` skill 会读取此目录下的分析结果作为输入。

---

## 使用示例

```
/code-analysis
```

然后按提示输入项目路径，选择分析模块范围，确认业务入口，选择是否执行动态追踪，等待分析完成。
