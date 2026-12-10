# SZU Network Guardian

[![Build Windows EXE](https://github.com/Georgeupup/szu-network-guardian/actions/workflows/build-windows.yml/badge.svg)](https://github.com/Georgeupup/szu-network-guardian/actions/workflows/build-windows.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?logo=windows11&logoColor=white)](https://www.microsoft.com/windows)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

一个简洁、轻量的深圳大学校园网断线监控与自动重连工具。

支持新版教学/办公区深澜 SRun 认证、宿舍区 ePortal 认证、系统托盘、开机自启和安全凭据存储。

## 功能特性

- 简约的 Windows 图形界面
- 手动选择教学/办公区或宿舍区，避免校园网网关互通造成误判
- 提供实验性的自动顺序尝试模式，优先尝试教学区
- 定时检测直连网络状态，避免代理造成在线误判
- 可强制通过校园网物理网卡直连，绕过 Clash、Mihomo、V2Ray 等代理的 TUN/Fake-IP
- 教学/办公区优先核验 SRun 认证会话；即使百度等白名单网页可打开，认证失效也会立即重连
- 使用两个独立且不可缓存的外网请求复核网络，避免单个检测页造成假在线
- 教学/办公区使用 SRun challenge 加密认证
- 宿舍区使用 ePortal 认证接口
- 仅在断网时尝试登录，不会在联网正常时重复认证
- 认证成功后分阶段复查外网，避免过早报告失败
- 最小化或关闭窗口后进入系统托盘继续运行
- 托盘菜单支持打开界面、立即检测和退出
- 支持当前 Windows 用户开机自启，无需管理员权限
- 使用 Windows DPAPI 加密保存密码
- 界面仅保留最近 3 小时日志
- 完整日志按天保存，自动删除 7 天前的日志
- 支持 PyInstaller 单文件 EXE 和 GitHub Actions 自动构建

## 系统要求

- Windows 10 或 Windows 11
- 运行源码时需要 Python 3.10 或更高版本
- 已连接 `SZU_WLAN` 或深圳大学校园有线网络

> [!NOTE]
> 本程序负责网络链路建立后的校园网认证。如果关闭 Wi-Fi、拔出网线或在 Windows 中主动断开无线网络，请先恢复物理网络连接。建议为 `SZU_WLAN` 开启“自动连接”。

## 快速开始

### 方式一：下载 Release（推荐）

不需要安装 Python，适合大多数用户：

1. 打开 [Releases 页面](https://github.com/Georgeupup/szu-network-guardian/releases/latest)。
2. 下载最新版 `SZU-Network-Guardian-v*.exe`。
3. 双击 EXE 即可运行，无需安装。

Windows 正式版计划在接入 SignPath 后使用代码签名。接入前发布的 EXE（包括 v1.2.3）均未签名。详见 [Code Signing Policy](#code-signing-policy)。

### 首次使用

1. 输入校园网账号和统一身份认证密码。
2. 按电脑的实际位置选择区域：实验室电脑选择“教学 / 办公区”，宿舍电脑选择“宿舍区”。不建议长期无人值守的电脑使用实验性自动模式。
3. 设置检测间隔，推荐 3～5 分钟。
4. 根据需要勾选“开机自动启动”。
5. 使用代理软件时保持“检测和认证强制直连（推荐）”处于勾选状态。
6. 点击“开始守护”。
7. 最小化或关闭窗口，程序会进入系统托盘继续监控。

### 方式二：使用源码运行

```powershell
git clone https://github.com/Georgeupup/szu-network-guardian.git
cd szu-network-guardian
python -m pip install -r requirements.txt
python main.py
```

## 从另一台电脑通过 SSH 启动守护

守护程序运行在连接校园网的 Windows 主机上。客户端需要能访问该主机的 SSH 服务，并能以 Windows 用户身份登录。

1. 在另一台电脑的终端里连接 Windows 主机。将 `WindowsUser` 换成 Windows 登录账号，将 `WindowsHost` 换成可从客户端访问的主机名或 IP。`-t` 分配交互终端，便于输入凭据和用 Ctrl+C 停止守护。

   ```sh
   ssh -t WindowsUser@WindowsHost
   ```

2. 登录后，在 **Windows 主机的 PowerShell** 中运行以下命令。如果 SSH 登录后进入的是 `cmd.exe`，先输入 `powershell -NoProfile`。路径以 Windows 主机上的实际安装位置为准。

   ```powershell
   $guardianCli = 'C:\path\to\szu-network-guardian\dist\SZU-Network-Guardian-CLI.exe'
   & $guardianCli check --direct
   & $guardianCli run --zone office --interval 5 --direct
   ```

`check` 只检测外网连通性。`run` 在 SSH 会话前台持续守护，按 Ctrl+C 停止。如果需要持续守护，请保持 SSH 会话连接，并先退出桌面版，避免两个进程重复认证。

`--zone office` 表示教学／办公区，`dormitory` 表示宿舍区，`auto` 表示自动尝试。`--interval` 的单位是分钟。用 `--no-direct` 可关闭强制直连。省略这些参数时沿用当前 Windows 用户保存的设置。

使用保存过校园网凭据的 Windows 用户登录 SSH，命令行版会读取该用户通过 DPAPI 加密保存的凭据。首次使用或更换账号时，可交互输入账号和密码，输入只用于当前进程。

```powershell
& $guardianCli run --zone office --interval 5 --direct --prompt-credentials
```

也可以在另一台电脑直接运行一条 SSH 远程命令。将校园网账号填入 `--username`，把密码通过标准输入传给 `--password-stdin`。这两个参数必须一起使用，凭据只用于本次运行。

在客户端的 Bash 中执行以下命令。`read -s` 隐藏输入，`ssh -T` 保持标准输入管道可用。

```bash
IFS= read -r -s -p '校园网密码: ' campus_password; printf '\n'
printf '%s\n' "$campus_password" | ssh -T WindowsUser@WindowsHost 'C:\path\to\szu-network-guardian\dist\SZU-Network-Guardian-CLI.exe run --username CampusUser --password-stdin --zone office --interval 5 --direct'
unset campus_password
```

将 `WindowsUser@WindowsHost` 换成 Windows SSH 登录目标，将 `CampusUser` 换成校园网账号。命令保持前台运行，直到停止守护或结束 SSH 会话。

也可以在项目目录从源码运行 `python guardian_cli.py`，使用相同的 `check` 和 `run` 子命令。项目构建脚本和 GitHub Releases 同时提供命令行版 EXE。

## 构建 Windows EXE

双击 `build.bat`，或在 PowerShell 中运行：

```powershell
.\build.ps1
```

构建脚本会创建独立的 `.venv-build` 环境、执行自动化测试，并生成：

```text
dist\SZU-Network-Guardian-v1.2.3.exe
dist\SZU-Network-Guardian-CLI.exe
```

也可以在仓库的 [Actions 页面](https://github.com/Georgeupup/szu-network-guardian/actions/workflows/build-windows.yml) 手动运行 `Build Windows EXE`，然后下载构建产物。

> [!IMPORTANT]
> 请先把 EXE 移动到最终位置，再勾选“开机自动启动”。开机启动项会记录 EXE 的当前位置；移动文件后需要取消并重新勾选。

## 配置与日志

配置文件：

```text
%LOCALAPPDATA%\SZUNetworkGuardian\config.json
```

完整日志：

```text
%LOCALAPPDATA%\SZUNetworkGuardian\logs
```

日志使用 `guardian-YYYY-MM-DD.log` 命名。程序启动时和运行期间会自动清理 7 天前的日志。

## 与代理软件同时使用

程序默认勾选“检测和认证强制直连（推荐）”。开启后会：

1. 排除代理常用的 `198.18.0.0/15` Fake-IP 地址段。
2. 找到电脑真实的校园网有线或无线网卡。
3. 自动读取物理网卡通过 DHCP 获得的 DNS，并通过该网卡执行独立查询。
4. 将联网检测和校园网认证绑定到物理网卡，不经过系统代理或 TUN 虚拟网卡。

程序会优先使用与校园网 IPv4 地址属于同一物理网卡的 DNS。即使校园网调整 DNS 地址，也无需先连接外网或手动修改配置；当网卡未提供可用 DNS 时，程序才会依次尝试内置的校园网和公共 DNS 作为兜底。

电脑从睡眠或休眠恢复后，程序会识别系统暂停造成的时间间隔，重新建立网卡绑定、DNS 路由和 HTTP 会话，并立即进行一次网络检测。

正常日志会显示：

```text
网络连接正常（校园网直连）
```

教学/办公区每次检测还会先核验深澜认证会话。校园网注销后，即使百度首页等少数网页仍可访问，也会出现下面的日志并触发登录：

```text
检测到校园网认证已失效，正在重新认证…
正在使用教学 / 办公区认证…
```

如果直连模式提示找不到物理网卡，请先确认电脑仍连接校园有线网络或 `SZU_WLAN`。只有在未使用代理、且直连模式确实无法适配当前网络时，才建议取消勾选。

开机自启使用当前用户注册表项：

```text
HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run
```

## 认证接口

| 网络区域 | 认证方式 | 地址 |
| --- | --- | --- |
| 教学 / 办公区 | 深澜 SRun challenge 登录 | `https://net.szu.edu.cn` |
| 宿舍区 | ePortal 登录 | `http://172.30.255.42:801/eportal/portal/login/` |

教学区已经从旧版 Dr.COM 简单表单迁移到带 challenge 的 SRun 认证。相关实现集中在：

- `szu_guardian/srun.py`：SRun 加密和登录流程
- `szu_guardian/network.py`：区域识别、联网检测和重连流程
- `szu_guardian/monitor.py`：后台监控调度
- `szu_guardian/tray.py`：Windows 系统托盘

## 项目结构

```text
.
├── .github/workflows/       # Windows 自动构建
├── szu_guardian/
│   ├── local_log.py         # 本地日志与自动清理
│   ├── direct_network.py    # 物理网卡绑定与直连 DNS
│   ├── monitor.py           # 后台监控
│   ├── network.py           # 网络检测与认证入口
│   ├── srun.py              # SRun 协议实现
│   ├── startup.py           # Windows 开机自启
│   ├── storage.py           # DPAPI 配置存储
│   ├── tray.py              # 系统托盘
│   └── ui.py                # 图形界面
├── tests/                   # 自动化测试
├── build.ps1                # Windows 打包脚本
├── main.py                  # 程序入口
└── requirements.txt
```

<a name="code-signing-policy"></a>

## 代码签名 / Code Signing Policy

SignPath 接入后，Windows 正式版将使用以下签名服务和证书。

> Free code signing provided by SignPath.io, certificate by SignPath Foundation

- 提交者与审阅者（Committers and reviewers） [@Georgeupup](https://github.com/Georgeupup)
- 签名审批者（Signing approver） [@Georgeupup](https://github.com/Georgeupup)
- [隐私政策 / Privacy Policy](#privacy-policy)

<a name="privacy-policy"></a>

## 隐私与安全

> SZU Network Guardian makes the network requests listed below when you start monitoring, run a check, or use automatic monitoring. It sends campus credentials for campus network authentication only. It does not send telemetry or upload local settings or logs.

程序仅为校园网认证、联网检测和域名解析发起下列请求。检测和 DNS 请求不包含校园网账号或密码。联网服务和 DNS 解析器可看到请求的来源 IP。

点击“停止”可停止后续检测。取消勾选“开机自动启动”和“程序启动后自动监控”，再点击“保存设置”，即可关闭自动监控。

| 用途 | 地址 | 发送的信息 |
| --- | --- | --- |
| 教学 / 办公区 SRun 认证 | `https://net.szu.edu.cn` | 查询会话状态。登录时发送校园网账号、客户端 IP 和基于 challenge 生成的认证数据。当前实现不验证服务器的 TLS 证书。 |
| 宿舍区 ePortal 认证 | `http://172.30.255.42:801/eportal/portal/login/` | 通过未加密的 HTTP 查询参数发送校园网账号和密码。 |
| Microsoft 联网检测 | `http://www.msftconnecttest.com/connecttest.txt` | 请求固定的检测文本。[Microsoft 隐私声明](https://www.microsoft.com/zh-CN/privacy/privacystatement) |
| 百度联网检测 | `https://www.baidu.com/s` | 发送一次性随机搜索词以避免命中缓存。[百度隐私政策](https://privacy.baidu.com/policy/) |
| 常规 DNS | Windows 系统配置的 DNS，或直连模式下校园网网卡配置的 DNS | 查询认证和联网检测所需的域名。 |
| 直连模式 DNS 兜底 | `192.168.247.6`、`223.5.5.5`、`119.29.29.29`、`114.114.114.114`（UDP 53） | 网卡配置的 DNS 不可用或未能解析时，依次查询内置 DNS。[阿里云隐私政策](https://terms.aliyun.com/legal-agreement/terms/suit_bu1_ali_cloud/suit_bu1_ali_cloud202107091605_49213_4_12_19291.html) · [DNSPod 隐私声明](https://docs.dnspod.cn/account/privacy-policy/) · [114DNS 服务说明](https://www.114dns.com/faq.html) |

上表列出程序配置的请求目标。允许跟随 HTTP 重定向的请求还可能访问服务返回的跳转地址。

- 源码和构建产物不包含预设账号或密码。
- 运行日志保存在本机，按天记录并自动清理 7 天前的日志。认证失败时，异常信息可能包含请求地址，请在分享日志前删除账号、密码和认证参数。
- 密码通过 Windows DPAPI 加密，通常只能由保存它的同一 Windows 用户解密。
- 请勿把 `%LOCALAPPDATA%\SZUNetworkGuardian\config.json` 上传到公共仓库。

## Acknowledgements / 致谢

本项目在以下开源项目和公开技术资料的基础上完成，感谢原作者与贡献者：

- [ackness/szu-autoconnect](https://github.com/ackness/szu-autoconnect)：本项目最初参考的深圳大学校园网自动重连脚本，包括旧版 Dr.COM 登录思路和基础监控结构。
- [Sleepstars/SZU-login](https://github.com/Sleepstars/SZU-login)：提供新版深圳大学教学/办公区 SRun、宿舍区 ePortal 接口及登录流程的重要参考。
- [vidar-team/srun-login](https://github.com/vidar-team/srun-login)：SRun challenge、XXTEA/XEncode、校验和与自定义 Base64 流程的上游实现。
- E99p1ant 及上述项目的所有贡献者：感谢其在 SRun 协议实现与开源维护方面的工作。

`szu_guardian/srun.py` 包含基于 MIT 许可实现的 Python 移植。第三方归属和许可说明请参阅 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 贡献

欢迎提交 Issue 和 Pull Request。若学校调整认证方式，请附上脱敏后的响应格式或错误日志，切勿提交真实账号、密码或认证数据。

## 许可证

本项目采用 [MIT License](LICENSE)。

## 免责声明

本项目仅用于维护本人账号的正常校园网连接。请遵守学校网络管理规定；因认证接口变更、账号状态、网络环境或不当使用导致的问题，项目作者不承担责任。
