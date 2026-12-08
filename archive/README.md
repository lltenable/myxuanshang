# 归档说明

这里是历史排查过程中产生的一次性诊断脚本，**不参与运行，也不在测试集里**。
保留是为了以后遇到同类问题时能翻回当初怎么量、怎么试的（`git log` 也能查到每次的用途）。

## 内容

| 前缀 | 说明 |
|---|---|
| `diag_*.py` | 12-07~12-08 排查期间的逐项试验：HUD 判定、红字掩码、字模解码、聊天输入、切图、登录态等 |
| `test_gpu_*.py` / `test_paddle*.py` | 早期比较 PaddleOCR / RapidOCR / ORT provider 的试验脚本，结论已固化进 `ocr_gpu.py` 与 `ocr.py` |
| `ocr_paddle_compare.py` / `ocr_paddle_gpu_compare.py` | 识别方案对比（结论：图匹配 100%/0.05s，PP-OCR 98.31%/0.33s） |
| `patch_rapidocr_cuda.py` | 一次性补丁：把 rapidocr 包内 config.yaml 的 use_cuda 打开 |
| `fix_login.py` | 掉线后手动点「强制登录」的一次性脚本 |
| `batch_test.py` | **旧调度器**（`MAX_ACTIVE=5` / `DRAIN_AT=4`），已由 `tracker_run.py`（`DRAIN_AT=3`）取代，两套参数不可混用 |

## 根目录保留的诊断脚本

只有 6 个，是「分段验证」用的，各自只跑一段流程：

```
diag_accept_only.py     接取：开榜 → 筛候选 → 接单 → 榜单行数前后对比
diag_battle_only.py     战斗：传送 → 落地 → 采样进度变化
diag_delivery_only.py   交付：打开 NPC 面板 → 数黄色按钮 → 连点 → 报提交数量
diag_scene_jump.py      跳转：只测场景切换判定 + 真传送
diag_scene_switch.py    跳转：只打印每帧判定，不点击
diag_new_npc.py         新 NPC 链接校准：确认链接是否发出、落在哪一行
```

需要恢复某个归档脚本：`git mv archive/xxx.py .`
