# 网络安全防护监控系统 · 公开版

把 RouterOS 防火墙安全日志从"平时纯靠人逐行读"变成"另一双网络安全防护之眼"：目的**让网络安全隐患看得见、看得清、定位清**，简化IT运维、提升网络安全防护处置效率。

- 攻击态势地图：含全球、国内区域防火墙网络安全监控防护端口实时命中态势图与命中IP量化趋势图看板
- 日志中心：支持多RouterOS侧安全日志的后台接入，提供实时、动态且直观的管理分析后台，助力IT人员快速分析日志，定位IP，防范端口，实时分析排查日常网络存在的安全隐患
- 后台运维管理：提供丰富的后台运维支撑项，方便快速打造属于个人及企业的安全防护监控平台
- 报告与推送：支持实时的安全日志多端定时-日、周、月报的推送，形成IT人员安全日志常态化，提升网络安全防护处置效率

---

## 零、环境依赖（部署前最高优先级）

| 依赖 | 要求 | 验证命令 |
| --- | --- | --- |
| Python | 3.8 及以上，Windows，安装时勾选 Add Python to PATH | `python --version` |
| Pillow | 报告 PNG 生成必需；**缺失时图片静默跳过**，不报错 | `python -c "import PIL;print(PIL.__version__)"` |
| 离线归属地库 | `ip2region.xdb` 必须与程序同目录（已随包携带，离线可用） | `dir ip2region.xdb` |
| 端口 | UDP 514（syslog 接收）、TCP 18080（Web 管理），需防火墙放行；出厂重点监听端口仅 80 / 443 | `netstat -ano \| findstr ":18080"` |
| 权限 | 创建 Windows 计划任务与防火墙规则需管理员权限 | 右键管理员运行 `deploy-windows.ps1` |

安装 Pillow（如缺失）：

```bat
python -m pip install -r requirements.txt
```

**部署路径性质：相对路径。** 主服务以 `BASE = __file__ 所在目录` 定位全部配置与数据库，BAT 用 `%~dp0`、PowerShell 用 `$PSScriptRoot`，**整个文件夹可整体搬迁到任意盘符与目录**，无需修改任何路径。`alerts.db` / `users.db` 由首次运行自动初始化，不随包携带、不入库。

---

## 一、一键快速安装部署（BAT一键部署，无需敲命令）

1. 把本目录复制到目标机器任意位置。
2. 双击 **`首次安装配置.bat`**：**零交互**环境自检，显示部署目录、默认端口、端口占用、默认账号与 5 条前置条件；自检通过后**直接启动主服务**，浏览器打开 `http://127.0.0.1:18080`，默认账号 `root / root`（首次登录后请自行改密）。不询问、不写任何配置。服务停止后如需重启，再双击 `启动主服务.bat`。
3. 右键管理员运行 **`deploy-windows.ps1`**：注册计划任务与防火墙规则（可选）。
4. 登录 root 后：
   - 点导航「编辑界面」，从右侧抽屉直接改系统名称、栏目名称、版权、Logo、自身点位显示名；悬停任一编辑项会在页面高亮对应位置并提示生效范围；Logo 仅支持 PNG、≤2MB、≤1200×400（推荐 600×160 透明底），抽屉内有事前规格说明；
   - 进「后台运维管理」设置监听设备、重点端口（出厂 80/443）、公网出口 IP（服务启动自动自检本机出口，也可点「自动检测出口 IP」）、地图蓝点经纬度、TOP 档位（5/10/20）、会话与空闲超时、告警规则、报告目录与清理周期、企业微信推送；
   - 服务器联网时在「部署自检与归属地增强」点一次「联网补全离线归属地库」，把历史 IP 归属地固化到本地，此后离线可用。

> 角色权限：`guest` 只读监控中心（免密）；`admin` 仅日志相关内容 （默认密码admin）；`root` 独占 `/admin`、后台配置与界面就地编辑（默认密码root）。

---

## 二、配置文件单一数据源（禁止双写）

| 文件 | 负责内容 | 修改入口 |
| --- | --- | --- |
| `branding.json` | 系统名称、Logo alt、栏目名称、品牌主体与版权、自身点位显示名称与坐标、卡片说明 | 界面「编辑界面」（仅 root） |
| `public_config.json` | TOP 条数、8 级告警级别名、关键词规则、会话时长、空闲超时、报告目录与文件名前缀 | 后台「公版参数设置」（仅 root） |
| `config.json` | syslog/Web 端口、监听设备、公网出口 IP、重点端口、需确认规则与去重窗口、Webhook 地址 | 后台（仅 root；端口需重启） |
| `data_cleanup_config.json` | 日志与报告保留天数 | 后台（仅 root） |
| `report_push_config.json` | 企业微信机器人 Webhook 与各推送通道凭证 | 后台推送配置（留空=不推送） |

所有写操作写前自动备份并记审计日志；后台支持恢复默认参数。

---

## 三、RouterOS 侧接入

在 RouterOS 上执行 `routeros-setup.rsc` 配置 syslog 转发到本机 UDP 514（或 `config.json` 设定的端口），并把日志 topic 设为 `info / warning / error / critical / account / firewall`。
排障可用 `diagnose-port.ps1`、`diagnose-syslog.ps1`、`fix-python.ps1`、`diagnose.ps1`（均为相对路径、按自身目录定位）。

---

## 四、出厂安全声明

- 出厂**零真实凭证**：`config.json`、`report_push_config.json` 中所有 Webhook / 密钥字段均为空；不预置任何推送使用如企业微信 key等。
- 不携带数据库、不携带真实运行期归属地增强缓存（`iploc_enhance.json` 出厂为空 `{}` 且不入库）。
- 若你此前在旧环境使用过企业微信机器人并怀疑密钥泄露，请在企业微信后台**作废旧机器人并新建**，本系统不保存、不复用旧密钥。

---

## 五、目录速览

```text
setup_wizard.py / 首次安装配置.bat   首次安装环境自检（零交互）
启动主服务.bat / 停止主服务.bat       主服务启停
server.py                           主服务、页面、接口
report_generator.py                 日报/周报/月报 HTML + PNG
report_sender.py                    推送通道
data_cleanup.py                     数据清理
iploc.py / xdbsearch.py / ip2region.xdb   离线归属地 + 在线增强兜底
geodata.py / world.json / china.json / echarts.min.js   地图与图表资源
branding.json / public_config.json / config.json / data_cleanup_config.json / report_push_config.json   单一配置源
安装器.iss / 一键打包.bat            安装器与绿色包打包
LICENSE / THIRD_PARTY_NOTICES.md / requirements.txt     许可与依赖
```

## 六、许可

本项目自有部分适用 `LICENSE`（保留版权，允许部署与二次开发）；第三方组件见 `THIRD_PARTY_NOTICES.md`。
