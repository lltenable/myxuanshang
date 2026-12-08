# 魔力学堂 · 自动悬赏

雷电模拟器 4 号实例（`com.cocos.game`，Android 内容区 1600×900）里的赏金任务全自动脚本：
开榜 → 筛击杀类悬赏 → 接取 → 队伍频道链接传送 → 自动战斗 → 攒够 N 单回城交付 → 循环。

## 运行方式

```bat
cd C:\Users\Administrator\Desktop\自动悬赏

:: 验收入口（攒够 3 单排空，跑 2 批）
.venv\Scripts\python.exe -u tracker_run.py --verify-four --seconds 1800 --batches 2

:: 识别层离线自检（改代码后必跑，应 104/104）
.venv\Scripts\python.exe selftest.py

:: 离线回放（需要本地 probe/ 素材，应 100%）
.venv\Scripts\python.exe -u replay_verify.py
```

`batch_test.py` 是早期调度器（`MAX_ACTIVE=5` / `DRAIN_AT=4`），已由 `tracker_run.py`（`DRAIN_AT=3`）取代；
两套参数不可混用。

## 目录

| 路径 | 说明 |
|---|---|
| `bounty.py` | 设备与界面原语：截图、点击、聊天链接、面板交互、导航 |
| `tracker_run.py` | 主调度与验收入口 |
| `tracker_board.py` | 榜单接单、刷新判定 |
| `tracker_reader.py` | 追踪栏解析（怪物名、进度、NPC） |
| `tracker_delivery.py` | NPC 列表、交付按钮、退出判据 |
| `tracker_lib.py` | 怪物名裁片库（识别入口） |
| `vision.py` | 找图 / 找色 / 固定坐标 / 灰度互相关 |
| `ocr.py` / `ocr.ps1` | Windows.Media.Ocr（zh-Hans）封装 |
| `runlog.py` | 时间戳日志、步骤耗时、失败原因 |
| `templates/` | 锚点模板、裁片库、字模（**入库**） |
| `diag_*.py` / `test_*.py` | 现场诊断脚本与单测（保留作复现用） |

## 不入库的内容

体积过大且可由本机重新生成，已在 `.gitignore` 排除：

- `.venv/`（约 3.9 GB）
- `runs/`（约 896 MB，每轮证据截图与 events.jsonl）
- `probe/`（约 372 MB / 319 张原始帧，离线回放素材）
- 根目录 `*.png`：现场大帧与临时截图；正式模板在 `templates/`

## 文档

- **`项目总结-20261208.md`（最新，先读这个）** —— 当前状态、判据、识别方案、故障清单、待办
- `交接文档-20261208.md`（03:20，历史细节）
- `交接文档.md`（12-07 15:35，含硬性要求与已踩坑清单）
- `停工交接-20261207.md`（21:50，验收边界）
- `总结文档.md`（12-07 08:01，实测统计）
- `跨语言迁移.md`（移植接口说明）
- `archive/README.md`（归档的一次性脚本说明）

## 分段验证

三段（接取/战斗/交付）各自有独立脚本，先分别跑通再组合：

```bat
.venv\Scripts\python.exe diag_accept_only.py 1        :: 接取
.venv\Scripts\python.exe diag_battle_only.py yufeng 60 :: 战斗
.venv\Scripts\python.exe diag_delivery_only.py         :: 交付
.venv\Scripts\python.exe diag_scene_jump.py 6          :: 跳转（会真传送）
```
