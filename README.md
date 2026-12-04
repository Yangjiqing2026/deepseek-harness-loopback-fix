# DeepSeek Harness 启动失败 `fetch failed / ETIMEDOUT 127.0.0.1:<随机端口>`：根因是系统回环卡死，重置防火墙即可修复

> 一个真实排障案例。遇到相似症状可直接跳到「快速自检」和「修复」两节。
> 记录日期：2026-12-05

## TL;DR

- **症状**：DeepSeek Harness（Windows 桌面端）启动就弹 `fetch failed`，诊断日志报 `connect ETIMEDOUT 127.0.0.1:<每次都变的随机端口>`。
- **真正根因**：系统新建的回环监听端口无法被本机连上（WFP / 防火墙状态卡死）。应用启动时会临时开一个随机端口跑本地服务，主进程再去连它换登录凭证——连不上，于是崩溃。
- **修复**：管理员权限下把防火墙关 1 秒再打开，重置 WFP 回环状态，几秒钟搞定。
- **无关因素**：代理环境变量、WorkBuddy/其他安全软件、应用版本、重装、插件——全都不是原因。

## 环境

| 项目 | 值 |
|---|---|
| 系统 | Windows 10 Pro 21H2，Build 22000.2538 |
| 应用 | DeepSeek Harness 0.2.2-rc.5 (win-x64) |
| 故障端口 | 每次启动都变，60 秒内 7 次崩溃：`52978 → 53034 → 53051 → 53071 → 53087 → 53098 → 53119` |

## 症状

启动后弹窗 `fetch failed`，诊断日志（`%APPDATA%\@deepseek-ai\dsh-desktop\logs\crash-*-host.log`）关键行：

```
phase: startup
cause: connect ETIMEDOUT 127.0.0.1:53119
```

注意端口**每次都不同**，且落在系统临时端口范围（49152–65535）。这一点最容易把人带偏——它会让人以为是某个代理端口在动态刷新。

### 一份完整的崩溃日志样本（供对照）

路径：`%APPDATA%\@deepseek-ai\dsh-desktop\logs\crash-*-host.log`

```
time: 2026-12-04T16:01:28.668Z
source: host
phase: startup
app: @deepseek-ai/dsh-desktop 0.2.2-rc.5
platform: win32 x64
electron: 44.7.0
node: 24.21.0
locale: zh-CN
shell pid: 4228

--- error ---
[TypeError: fetch failed] {
  [cause]: Error: connect ETIMEDOUT 127.0.0.1:53119
      at TCPConnectWrap.afterConnect [as oncomplete] (node:net:2021:16) {
    errno: -4039,
    code: 'ETIMEDOUT',
    syscall: 'connect',
    address: '127.0.0.1',
    port: 53119
  }
}

--- renderer console (error level, oldest first) ---
(no error-level renderer console output was captured)

--- auxiliary diagnostics ---
Operation history is best effort. Without its completion marker below, it is unavailable or incomplete.
Recent operations are context only. Missing records do not establish that no changes occurred.

--- recent plugin operations (context, not proof of cause) ---
{"journal":null,"bytesRead":0,"filesRead":0,"truncated":false,"invalidRecords":0,"unavailableFiles":0,"cancelled":false,"outputRecordsOmitted":0,"records":[]}
--- operation history collection complete; consult omission counters above ---
```

对照要点：`phase: startup` + `[TypeError: fetch failed]` + `connect ETIMEDOUT 127.0.0.1:<随机端口>` 三条同时出现，且日志里没有 token 或账号信息——如果你自己的日志长得一样，基本可以确认是同一问题。

## 快速自检（30 秒，先确认再动手）

在本机起一个监听端口，再自己连自己。把下面代码存为 `loopback_test.py` 用 Python 运行：

```python
import socket, threading, time

result = {}

def server():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('127.0.0.1', 0))          # 端口 0 = 系统随机分配
    s.listen(1)
    result['port'] = s.getsockname()[1]
    try:
        conn, _ = s.accept()
        conn.sendall(b'OK')
        conn.close()
    except Exception:
        pass
    s.close()

t = threading.Thread(target=server, daemon=True)
t.start()
time.sleep(0.3)

c = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
c.settimeout(3)
t0 = time.time()
try:
    c.connect(('127.0.0.1', result['port']))
    print('RESULT: OK, recv=%r, elapsed=%.3fs' % (c.recv(10), time.time() - t0))
except Exception as e:
    print('RESULT: FAIL %s, elapsed=%.3fs' % (type(e).__name__, time.time() - t0))
c.close()
```

**判读：**

- 打印 `FAIL TimeoutError`（3 秒超时）→ 就是这个问题，继续往下修。
- 打印 `OK ...` → 回环是好的，你的症状另有原因，本案例不适用。

补充对照：如果连**已经存在**的服务端口（比如某个已监听的 9080）正常，但新建端口自连超时，那基本可以确诊。

## 修复

**以管理员身份**打开 CMD 或 PowerShell，执行：

```cmd
netsh advfirewall set allprofiles state off
timeout /t 1
netsh advfirewall set allprofiles state on
```

最后一条把防火墙**恢复启用**，不是关掉不管。

保存成 `fix-loopback.cmd` 方便复发时右键「以管理员身份运行」：

```bat
@echo off
netsh advfirewall set allprofiles state off
timeout /t 1 >nul
netsh advfirewall set allprofiles state on
echo Done. Firewall is ON again.
pause
```

## 验证

1. 再跑一次 `loopback_test.py`——应从 `FAIL TimeoutError` 变成 `OK`，耗时几毫秒。
2. 启动 DeepSeek Harness——不再弹 `fetch failed`。

本案例中：修复前自连 3 秒超时，修复后 0.001 秒完成握手；应用随即正常启动。

## 排障中走过的弯路（供参考，别再踩）

- **以为是代理**：崩溃端口每次都在变，一度认定为 WorkBuddy 沙箱代理端口轮换。但把代理环境变量全部清空后照样崩，彻底排除。端口会变是因为应用每次启动用 `port: 0` 让系统随机分配，不是代理。
- **以为是安全软件**：网上有「ESET/管家拦截回环」的案例，但卸载安全软件无效，机器上也没有装那些软件。
- **以为是应用坏了**：卸载重装无效，因为问题在系统层。
- **点弹窗上的「重启」按钮**：会用原来的环境重启，症状依旧。

## 参考

- [deepseek-ai/deepseek-harness Discussion #12139](https://github.com/deepseek-ai/deepseek-harness/discussions/12139) — 同类症状与排查思路，本案例的修复方法与其一致。该案例系统是 Windows Insider Build 26300，本案例是正式版 22000.2538，说明此问题不限于预览版。

---

*声明：这是个人排障记录，仅供遇到相同症状的人参考。修改防火墙设置请确保你有管理员权限，并理解自己在做什么。*
