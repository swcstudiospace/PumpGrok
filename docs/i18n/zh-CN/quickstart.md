# 快速开始（PumpDesk，简体中文）

[English](../../README.md) · [Español](../es/quickstart.md) · **简体中文**

PumpDesk 快速上手指南，每个宿主环境约需 60 秒。请先克隆仓库并检查指令目录树，所有宿主均基于同一套目录树运行：

```bash
git clone https://github.com/swcstudiospace/PumpDesk.git pumpdesk
cd pumpdesk
./scripts/check.sh
```

退出码为 0 说明指令目录树状态正常。

- **Grok Bot**：打开 [SETUP.md](../../SETUP.md) 并从上到下按步骤执行（克隆仓库、创建目录、配置 skills、十个席位、Trading Floor、注册 desk）。整个流程仅在本地写入目录和文件：不需要密钥，也不会发生真实交易。
- **Claude Code**：从 `.claude-plugin/marketplace.json` 添加插件市场，安装 `pumpgrok` 插件后打开仓库。desk 的 `agents/`、`skills/` 和 `rules/` 会通过插件清单自动加载。
- **Cursor**：直接打开仓库，`.cursor-plugin/` 清单会自动暴露 `skills/`、`agents/` 和 `rules/`。
- **Grok Build**：直接打开仓库，`.grok-plugin/` 清单会加载同一套目录树。
- **Muse**：将仓库作为工作区打开，让宿主从 `agents/` 和 `skills/` 启动 desk；下方的操作员 CLI 与 Muse 所调用的完全相同。

可选只读命令（无需密钥、零开销，直接打印参数结构）：

```bash
uv run pumpgrok tools market.price --help
uv run pumpgrok tools onchain.authorities --help
uv run pumpgrok tools onchain.priority_fee --help
uv run pumpgrok ticket next --help
uv run pumpgrok tools market.holders_snapshot --help
uv run pumpgrok paper buy --help
uv run pumpgrok scout pipeline --candidates --help
```

`pumpdesk` 是 `pumpgrok` 的别名，两者调用的是同一个操作员 CLI。

## 运行模式

desk 默认以 **research** 模式启动。**paper** 为模拟执行层：`pumpgrok run --mode paper --once --replay <dir>` 会基于已录制的数据集运行模拟盘适配器。在曲线读取器（curve reader）通过验证（Phase 4）之前，`pumpgrok paper buy|sell` 会拒绝执行并返回 `unavailable`，因此不会通过这些命令触发任何模拟成交。**live** 模式受准入门控保护：在全部九项实盘门控（live-gate）前置条件满足之前，`pumpgrok run --mode live` 会以退出码 3 退出（详见 [docs/LIVE_READINESS.md](../../docs/LIVE_READINESS.md)）。

desk 的工作文件存放在 `var/` 下（仅追加账本 `var/ledger.sqlite`、运行目录 `var/desk/`），而不放在指令目录树内。请始终使用 `pumpgrok ticket next|create|list` 分配和查看工单，切勿使用零散文件。

## 环境要求

- 能够加载 `agents/`、`skills/` 和 `rules/` 的宿主环境（参见宿主支持列表）。
- 通过 `uv` 运行的 Python 3.12（`uv sync` 会安装锁定版本的依赖；`scripts/check.sh` 仅依赖标准库）。
- 可选：通过 `PUMPGROK_RPC__ENDPOINTS` 指定私有 Solana RPC 地址（只读查询默认使用 `https://api.mainnet-beta.solana.com`）。

仓库中提交的 `uv.lock` 锁定了每一项依赖。只读查询调用的公共端点无需任何 API Key。

## 风险提示

desk 默认以模拟方式运行，实盘执行在全部九项前置条件满足之前均受门控拦截；在曲线读取器（curve reader）通过验证前，任何模拟盘命令都不会实际下单。请将私钥保存在目录树之外，并将本 desk 视为研究工具，而非交易执行信号。
