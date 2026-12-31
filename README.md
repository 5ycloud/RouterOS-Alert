# 网络安全防护监控系统 · 开源版本

[![Platform](https://img.shields.io/badge/platform-Windows-0078D4?style=flat-square)](#版本适用性)
[![Python](https://img.shields.io/badge/python-3.8%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#零环境依赖部署前最高优先级)
[![Version](https://img.shields.io/badge/release-V2.0.0-2f9e44?style=flat-square)](#)
[![License](https://img.shields.io/badge/license-MIT-4c6ef5?style=flat-square)](LICENSE)
[![Database](https://img.shields.io/badge/database-SQLite-003B57?style=flat-square&logo=sqlite&logoColor=white)](#二配置文件单一数据源禁止双写)

把 RouterOS 防火墙安全日志从"平时纯靠人逐行读"变成"另一双网络安全防护之眼"：目的**让网络安全隐患看得见、看得清、定位清**，简化 IT 运维、提升网络安全防护处置效率。

> **一句话定位**：基于 RouterOS 日志监控、实时网络攻防态势动态分析与自动预告警拦截决策系统。

![攻击态势地图](docs/preview/01-态势地图.gif)



## 功能概览

| 模块 | 能力 |
| --- | --- |
| 攻击态势地图 | 全球 / 国内区域防火墙重点端口实时命中态势图，命中 IP 量化趋势看板；默认聚焦 Top 10 来源，放大后可查看全量 |
| 日志中心 | 支持多台 RouterOS 安全日志接入，实时、动态、直观的分析后台，快速定位 IP、端口与来源地址 |
| 后台运维管理 | 提供丰富的后台运维支撑项，方便快速打造属于个人及企业的安全防护监控平台 |
| 报告与推送 | 支持安全日志多端定时日 / 周 / 月报推送，形成 IT 人员安全日志常态化处置闭环 |
| 版本与更新 | 内置版本信息与更新检查，联网时可提示新版本并引导更新（GitHub 项目仓库） |

> 项目地址：<https://github.com/5ycloud/RouterOS-Alert>

## 目录

- [版本适用性](#版本适用性)
- [一、环境依赖（部署前最高优先级）](#零环境依赖部署前最高优先级)
- [二、一键快速安装部署](#一一键快速安装部署bat一键部署无需敲命令)
- [三、配置文件单一数据源（禁止双写）](#二配置文件单一数据源禁止双写)
- [四、RouterOS 侧接入](#三routeros-侧接入)
- [五、安全声明](#四安全声明)
- [六、目录速览](#五目录速览)
- [七、许可](#六许可)

---

## 版本适用性

| 操作系统 | 支持情况 | 说明 |
| --- | --- | --- |
| **Windows**（Windows Server 2025 / Windows 10 / 11） | ✅ 支持并验证 | 全部部署脚本、计划任务、服务守护与 .bat 均面向 Windows |
| Linux | ❌ 不适用 | 未提供、未验证，相关脚本与计划任务不适用 |
| macOS | ❌ 不适用 | 未提供、未验证，相关脚本与计划任务不适用 |

- 数据口径：仅支持 **IPv4**，不兼容 IPv6。
- 浏览器：建议使用 Chrome / Edge 最新版访问管理界面。

---

## 一、环境依赖（部署前最高优先级）

| 依赖 | 要求 | 验证命令 |
| --- | --- | --- |
| Python | 3.8 及以上（Windows），安装时勾选 Add Python to PATH | `python --version` |
| Pillow | 报告 PNG 生成必需；**缺失时图片静默跳过**，不报错 | `python -c "import PIL;print(PIL.__version__)"` |
| 离线归属地库 | `ip2region.xdb` 必须与程序同目录（已随包携带，离线可用） | `dir ip2region.xdb` |
| 端口 | UDP 514（syslog 接收）、TCP 18080（Web 管理），需防火墙放行；出厂重点监听端口仅 80 / 443 | `netstat -ano \| findstr ":18080"` |
| 权限 | 创建 Windows 计划任务与防火墙规则需管理员权限 | 右键管理员运行 `deploy-windows.ps1` |

安装 Pillow（如缺失）：

```bat
python -m pip install -r requirements.txt
```

> **部署路径性质：相对路径。** 主服务以 `BASE = __file__ 所在目录` 定位全部配置与数据库，BAT 用 `%~dp0`、PowerShell 用 `$PSScriptRoot`，**整个文件夹可整体搬迁到任意盘符与目录**，无需修改任何路径。`alerts.db` / `users.db` 由首次运行自动初始化，不随包携带、不入库。

---

## 二、一键快速安装部署（BAT 一键部署，无需敲命令）

1. 把本目录复制到目标机器任意位置。
2. 双击 **`首次安装配置.bat`**：**零交互**环境自检，显示部署目录、默认端口、端口占用、默认账号与 5 条前置条件；自检通过后**直接启动主服务**，浏览器打开 `http://127.0.0.1:18080`，默认账号 `root / root`（首次登录后请自行改密）。不询问、不写任何配置。服务停止后如需重启，再双击 `启动主服务.bat`。
3. 右键管理员运行 **`deploy-windows.ps1`**：注册计划任务与防火墙规则（可选）。
4. 登录 root 后：
   - 点导航「编辑界面」，从右侧抽屉直接改系统名称、栏目名称、版权、Logo、自身点位显示名；悬停任一编辑项会在页面高亮对应位置并提示生效范围；Logo 仅支持 PNG、≤2MB、≤1200×400（推荐 600×160 透明底），抽屉内有事前规格说明；
   - 进「后台运维管理」设置监听设备、重点端口（出厂 80/443）、公网出口 IP（服务启动自动自检本机出口，也可点「自动检测出口 IP」）、地图蓝点经纬度、TOP 档位（5/10/20）、会话与空闲超时、告警规则、报告目录与清理周期、企业微信推送；
   - 服务器联网时在「部署自检与归属地增强」点一次「联网补全离线归属地库」，把历史 IP 归属地固化到本地，此后离线可用。

> **角色权限**：`guest` 只读监控中心（免密）；`admin` 仅日志相关内容（默认密码 admin）；`root` 独占 `/admin`、后台配置与界面就地编辑（默认密码 root）。

---

## 三、配置文件单一数据源（禁止双写）

| 文件 | 负责内容 | 修改入口 |
| --- | --- | --- |
| `branding.json` | 系统名称、Logo alt、栏目名称、品牌主体与版权、自身点位显示名称与坐标、卡片说明 | 界面「编辑界面」（仅 root） |
| `public_config.json` | TOP 条数、8 级告警级别名、关键词规则、会话时长、空闲超时、报告目录与文件名前缀 | 后台「开源版本参数设置」（仅 root） |
| `config.json` | syslog/Web 端口、监听设备、公网出口 IP、重点端口、需确认规则与去重窗口、Webhook 地址 | 后台（仅 root；端口需重启） |
| `data_cleanup_config.json` | 日志与报告保留天数 | 后台（仅 root） |
| `report_push_config.json` | 企业微信机器人 Webhook 与各推送通道凭证 | 后台推送配置（留空＝不推送） |

所有写操作写前自动备份并记审计日志；后台支持恢复默认参数。

---

## 四、RouterOS 侧接入

在 RouterOS 上执行 `routeros-setup.rsc` 配置 syslog 转发到本机 UDP 514（或 `config.json` 设定的端口），并把日志 topic 设为 `info / warning / error / critical / account / firewall`。

排障脚本：`diagnose-port.ps1`、`diagnose-syslog.ps1`、`fix-python.ps1`、`diagnose.ps1`（均为相对路径、按自身目录定位）。

---

## 五、安全声明

- **零预置凭证**：`config.json`、`report_push_config.json` 中所有 Webhook / 密钥字段均为空，不预置任何企业微信 key 等推送凭证。
- **不携带业务数据**：不携带任何数据库文件，不携带真实运行期的归属地增强缓存（`iploc_enhance.json` 为空 `{}` 且不入库）。
- **密钥自理**：若你此前在旧环境使用过企业微信机器人并怀疑密钥泄露，请在企业微信后台**作废旧机器人并新建**，本系统不保存、不复用旧密钥。
- **权限可控**：仅 `root` 可修改后台配置与界面品牌，敏感操作须二次验证并记入审计日志。

---

## 六、目录速览

```text
首次安装配置.bat / 启动主服务.bat / 停止主服务.bat   安装自检与主服务启停
setup_wizard.py                    首次安装环境自检（零交互）
server.py                          主服务、页面、接口
report_generator.py                日报 / 周报 / 月报 HTML + PNG
report_sender.py                   报告推送通道
data_cleanup.py                    数据清理
iploc.py / xdbsearch.py / ip2region.xdb   离线归属地 + 在线增强兜底
geodata.py / world.json / china.json / echarts.min.js   地图与图表资源
branding.json / public_config.json / config.json / data_cleanup_config.json / report_push_config.json   单一配置源
docs/preview/                      产品预览图（动图 / 截图）
安装器.iss / 一键打包.bat / package_public.py   安装器与绿色包打包
LICENSE / THIRD_PARTY_NOTICES.md / requirements.txt   许可与依赖
```

---

## 七、许可

本项目自有部分适用 `LICENSE`（保留版权，允许部署与二次开发）；第三方组件见 `THIRD_PARTY_NOTICES.md`。
