# EasyEDA MCP Pro 简单功能验证

测试环境：立创EDA专业版 4.1.60；MCP 1.1.0；full profile；local-fix2 桥接扩展。
测试工程：MCP功能验证-20261001（c8f62e331c9741eca0f22495b865afb5）。保留供复查，未改正式设计。

| 功能 | 结果 |
|---|---|
| MCP 握手、连接、自检 | 通过；EDA版本识别、dispatcher hash自检被跳过 |
| API枚举、受控调用 | 通过 |
| 器件库搜索 | 通过，搜索NE555 |
| 建立工程、原理图、PCB | 实际创建成功；createBoard调用曾超时 |
| 原理图器件、文字、导线写入 | 通过，NE555 U1、MCP TEST ONLY、TEST_NET |
| 原理图器件、网络回读 | 通过 |
| 保存、画布截图与缩放 | 通过；截图目视确认U1、文字和导线 |
| BOM生成 | 通过，一条NE555记录 |
| BOM验证与供应商来源 | 工具能调用；料号被标为invalid，供应商报价结果为空，未证明采购数据可用 |
| BOM CSV导出 | 未通过，exported=false |
| ERC | 调用正常，报告悬空网络/引脚警告；测试电路并非完整电路 |
| PCB图层读取 | 通过 |
| PCB叠层 | 仅确认2个铜层，物理叠层信息不可用 |
| PCB走线、过孔写入及回读 | 通过，一条TEST_NET走线和一个过孔 |
| PCB直接放置器件 | 当前运行时不支持；需通过原理图导入 |
| 原理图同步PCB | 接口返回requested，但未观察到确认框，PCB器件仍为空；未验证成功 |
| PCB DRC | 调用正常，准确报告原理图与PCB网表不一致 |
| Gerber导出 | 通过，验证ZIP含GTL/GBL/GTO/GKO等真实文件；不是可生产设计 |
| 贴片坐标导出 | 返回文件，但csv扩展名下实际为XLSX；PCB无器件，未证明有效坐标内容 |
| PDF和Allegro网表导出 | 未通过，未收到有效导出载荷 |
| SPICE工作点仿真 | 不可用，本机未安装ngspice |
| 自动布局/布线、事务回滚及其他高级工作流 | 未测试，不以工具登记作为通过证据 |

原始工具响应：.tools/validation-results/*.json。
测试导出文件：test-gerbers.zip、test-pick-place.xlsx。
