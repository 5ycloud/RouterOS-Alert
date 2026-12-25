# 第三方组件与许可声明

本公版包含以下第三方开源组件与公开数据。各组件版权与许可归其原作者/发布方所有，
下表仅作随包告知；商业再分发前请按对应官方文本复核条款。

| 组件 / 文件 | 来源 | 许可 / 说明 |
| --- | --- | --- |
| `echarts.min.js` | Apache ECharts | Apache License 2.0，文件头部含原始版权与许可声明；完整文本见 <https://www.apache.org/licenses/LICENSE-2.0> |
| `ip2region.xdb` | ip2region 开源项目离线 IP 归属地库 | Apache License 2.0（数据随库按原项目条款提供）；离线数据存在时效性与误差，仅供参考，不作为精确定位依据 |
| `xdbsearch.py` | ip2region 官方 Python binding（`util.py` + `searcher.py`）合并改写成自包含单文件 | Apache License 2.0；未引入第三方包依赖 |
| `world.json`、`china.json` | 公开 GeoJSON 地理边界数据（DataV.GeoAtlas 体系） | 仅用于态势地图边界绘制；边界与行政区划以官方发布为准；对外商业分发前须复核发布方最新再分发条款 |
| `geodata.py` | 本项目自编国家/城市近似中心点表 | 本项目自有；坐标为展示用近似值，非精确定位 |
| 阿里巴巴普惠体 3.0 | 阿里巴巴免费商用字体 | 未被本程序包内置；仅对外展示页使用时按阿里官方免费商用授权条款执行 |

## 我方自有部分

`server.py`、`report_generator.py`、`report_sender.py`、`data_cleanup.py`、`iploc.py`、
`geodata.py`、`setup_wizard.py`、`branding.json`、`public_config.json`、通用 Logo、
安装与运维脚本及说明文档，版权归芯越技术所有，适用根目录 `LICENSE`。

## 出厂凭证声明

本公版出厂**不含任何真实第三方平台凭证或 Webhook key**。`config.json` 与
`report_push_config.json` 全部凭证字段均为空；如需企业微信/其他通道推送，
须由部署方在自有平台自行新建机器人并填写新密钥。
