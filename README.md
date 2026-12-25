# 智膳 AI · 全场景健康膳食管家

> 面向家庭与个人的健康膳食决策系统：从一张包装/餐盘照片出发，完成识别、解释、画像约束、配餐执行与人工复核闭环。

> **📱 手机端可直接使用**：手机与电脑连接同一 Wi-Fi 后，访问 `http://电脑局域网IP:8000` 即可登录使用；手机与电脑共享同一套后端数据库，分析记录、健康画像、库存与配餐方案实时同步，不是只能在电脑上运行的演示页面。

智膳 AI 不是单一的食物热量查询工具，也不是通用聊天机器人。它把 **多模态识别、健康画像、RAG 证据检索、动态 Prompt、智能配餐 Agent 与后台人工审核** 组织成一条可执行、可追溯、可持续进化的健康决策链路。

用户拍一张包装照片或餐盘照片，系统会完成：

```text
图像上传
  → OCR / 视觉结构化
  → 配料与营养字段解析
  → GB 2760 等知识检索
  → 健康画像与家庭约束注入
  → 风险解释与配餐建议
  → 采购清单 / 烹饪路径
  → 后台审核与反馈回流
```

---

## 目录

- [1. 项目定位](#1-项目定位)
- [2. 核心能力](#2-核心能力)
- [3. 界面预览](#3-界面预览)
- [4. 技术架构](#4-技术架构)
- [5. 快速开始（Windows）](#5-快速开始windows)
- [6. 项目结构](#6-项目结构)
- [7. 配置说明](#7-配置说明)
- [8. 核心接口](#8-核心接口)
- [9. 数据与账号](#9-数据与账号)
- [10. 测试与验证](#10-测试与验证)
- [11. 手机访问与云端部署](#11-手机访问与云端部署)
- [12. 已知限制与免责声明](#12-已知限制与免责声明)
- [13. 后续优化计划](#13-后续优化计划)
- [14. 团队信息](#14-团队信息)

---

## 1. 项目定位

### 1.1 解决什么问题

传统健康膳食产品大多停留在“记录”层：搜索食物、输入份量、查看热量。用户真正需要的，是在具体生活情境下做出下一餐的决策：

- 这个包装食品的配料和添加剂，对我是否合适？
- 家里现有食材如何搭配，才能兼顾营养、慢病和口味？
- 老人、儿童、孕妇与慢病成员的约束，如何在同一顿饭里协调？
- 天气、时间、预算和临期库存变化时，方案如何调整？
- AI 给出的结论，依据是什么，错了由谁复核？

智膳 AI 将“记录工具”升级为“决策系统”：

| 场景 | 平台提供的能力 |
| --- | --- |
| 超市查看配料表 | 拍照得到结构化配料、添加剂与致敏原信息 |
| 看不懂营养成分表 | 保留原始数值与单位，给出每份换算与营养解读 |
| 想知道添加剂用途 | 知识库给出客观用途、适用范围与来源，不做“有毒/不安全”的绝对判断 |
| 家庭成员口味/慢病冲突 | 按成员画像生成建议，过敏原一票否决，慢病约束优先于口味 |
| 冰箱食材快过期 | 临期提醒 + 优先消耗 + 采购补充建议 |
| 不知道今天吃什么 | 结合天气、库存、时间、预算生成三餐方案与烹饪步骤 |
| 后台内容治理 | 知识审核、状态流转、审计日志、人工修正回流 |
| 比赛演示 | 真实 OCR、真实数据库、跨设备访问、SSE 流式输出、PWA |

### 1.2 平台边界

- 只读取包装上可见的文字与用户主动提供的信息，不做实验室检测；
- 不判断微生物、农残、重金属或非法添加；
- 不输出疾病诊断、处方或用药建议；
- 对无法核验的内容明确标注“未核验/仅供参考”；
- 高风险问题建议查看原标签或咨询专业人士。

---

## 2. 核心能力

### 2.1 多模态识包装 / 识饭菜

- 包装正面、配料表、营养成分表多角度识别；
- 餐盘图像识别与份量估算；
- 低质量图片给出重拍提示，而不是强行输出；
- 识别结果分为“原文、结构化字段、AI 解释”；
- 支持用户校正，校正样本进入后台反馈闭环。

### 2.2 健康画像

- 年龄、性别、身高、体重、活动量；
- 减脂、增肌、控糖、控钠、孕期营养等目标；
- 高血压、糖尿病、高尿酸、高血脂等慢病约束；
- 过敏原、忌口、宗教饮食等硬约束；
- 体检单上传与结构化解析；
- 家庭成员档案与共享库存；
- 画像变更后，风险解释与配餐实时重算；
- **新注册普通账号空状态引导**：进入健康画像且无慢病 / 目标 / 过敏约束时，约束控制台顶部显示「尚未建立健康约束」，并提供「快速填入演示画像（高血压 / 控糖 / 痛风 / 花生过敏）」「去上传体检单」「一键填充家庭演示库存」三个入口。填入后 3D 热区、评分、雷达、营养环和风险提示立即联动，无需刷新；
- **均衡基线**：无约束时健康评分徽章显示「均衡状态」，3D 人体不点亮风险热区、不显示过敏原红盾；评分文案为「均衡膳食基线 · 尚未建立健康约束」，不会出现冷冰冰的 0/9；
- 演示画像与家庭演示库存只写入当前登录的普通账号；库存按钮按食材名补齐缺失项，重复点击不会产生重复库存；
- 「保存并同步」统一 toast「健康画像已保存并同步」。

### 2.3 AI Agent 智能配餐

- 结合早中晚三餐、人数、天气、库存、临期、时间与预算；
- 输出菜品、食材、份量、步骤、替换建议；
- 过敏原一票否决；
- 慢病约束优先于口味偏好；
- 临期食材优先消耗；
- 生成采购清单并支持库存扣减；
- 约束无法满足时明确说明，不假装满足。

### 2.4 智膳智库

- 已发布且已核验的知识条目才进入 C 端；
- 覆盖食品添加剂、常见配料、营养术语、标签规则、食安科普、常见菜品；
- 支持关键词检索、分类浏览、详情阅读；
- 分类数量与总数动态取自后端 `total`，不在前端写死；
- 与后台知识库使用同一套状态口径。

### 2.5 冰箱库存与临期提醒

- 手动录入、拍照识别、语音/文本智能导入；
- 临期与过期提醒；
- SSE 实时推送；
- 配餐时优先消耗临期食材；
- 采购清单与库存联动。

### 2.6 家庭空间

- 家庭成员档案；
- 共享库存；
- 家庭防呆提醒；
- 陪伴式 AI 浮窗；
- 让健康管理从“个人自律”变成“家庭协同”。

### 2.7 后台数据中控与人工审核

- 知识库分类、来源、版本、适用范围管理；
- 已发布 / 待审核 / 已下架状态流转；
- 核验状态与发布状态分离；
- 批量审核、上下架；
- OCR 与 AI 结论人工修正；
- 审计日志；
- 审核样本回流，形成 Human-in-the-loop 数据飞轮。

### 2.8 企业版协同

- C 端侧边栏入口卡片文案为「进入企业版 · 智膳云供」+ `B端` 徽章 +「门店要货 · 供货配货 · 批次溯源」。点击后不直接跳整页登录页，而是在全屏深色半透明遮罩（`rgba(2,12,24,.74)` + 7px 背景模糊）之上弹出居中的约 520px 薄荷绿 / 深绿玻璃拟态模态。关闭模态只移除遮罩并恢复原页面，不发生路由跳转。`/supply/login` 保留为正式登录页 / 备用页；
- **入口按账号类型分权**：仅演示账号（`User.is_demo=1`）或管理员账号在 C 端看到「门店端演示 / 供货商端演示 / 指挥台演示」三个一键入口，并保留上次使用标记与底部折叠「使用企业账号登录」。新注册普通账号（`role=user`、`is_demo=0`）不显示任何演示角色按钮，入口直接展开企业账号登录与「输入企业邀请码绑定」表单，并给出门店 / 供货商自助注册链接，顶部固定提示「当前为个人普通账号，企业版仅对授权企业账号/邀请码开放；如需快速演示请切换演示账号」；普通账号仍可用已授权企业账号密码或有效 ST/SUP 邀请码进入对应工作台，但不能通过 C 端普通账号直接获得企业角色；
- **乡镇 B2B 发起方模式**：供货商在登录页自助注册企业账号后，自动创建自己的 `SupplySupplier` 并成为网络 Owner（`owner_user_id`），无需指挥台审批；注册即赠送一条 SUP 网络接入码和一条 ST 门店码，可在「门店协同」中继续生成 ST、审批 / 拒绝门店申请、移除绑定门店。门店自助注册后获得独立门店身份，输入 ST 码立即绑定；输入 SUP 码或搜索供货商则生成 `SupplyStoreApplication`，由供货商 Owner 同意 / 拒绝，拒绝可填写原因，门店可撤销后重新申请。注册只创建企业身份，不改写普通 C 端家庭账号；
- **指挥台降级为可选总部 / 连锁模式**：门店端、供货商端、指挥台仍为三个独立入口，但普通单店供货商与门店一对一协同不需要指挥台；只有总部、连锁或演示管理员才使用全局指挥台查看全量 KPI、双邀请码、网络与审计。供货商 Owner 只能生成 `ST-XXXX`（SUP 由平台 / 总部签发），避免绕过网络治理；所有新接口仍以 Token 身份为准，供货商不能管理其他网络的邀请码或审批其他网络的门店申请；
- **三角色严格隔离**：正式登录仍提供门店端、供货商端、指挥台三个独立入口，账号角色必须与入口一致；进入后账号身份由登录 Token、`User.supply_role`、`store_id` / `supplier_id` 与邀请码绑定关系共同决定。后端以 `SupplyScope` 收窄数据：指挥台看全局；供货商只看绑定网络的门店、需求与自有库存；门店只看本店 KPI、要货、签收与批次。`?role=` / `?store_id=` / `?supplier_id=` 只能与账号绑定一致，跨端、跨店、跨网络读写返回 `403` 并写入 `forbidden` 审计；未绑定门店提交要货返回 `409`；门店端不出现门店下拉或角色切换；
- **双邀请码体系**（`SupplyInvite`，不混用）：
  - 门店邀请码 `ST-XXXX`：供货商 Owner 或指挥台生成，门店输入后立即绑定到对应供货网络；
  - 供货商邀请码 `SUP-XXXX`：用于供货商网络接入；自注册供货商会自动生成，旧账号也可由平台 / 总部签发；
  - 门店输入 SUP 码或搜索供货商时只创建待审批申请，不绕过供货商同意；申请通过后核销 SUP 码并写绑定，过期 / 作废 / 次数用尽会被拒绝；
  - 两种码不能互用，错误类型直接拒绝并写入失败审计；默认 7 天有效，支持剩余时间、使用次数上限、一次性 / 多次开关、已用次数、复制、重置有效期 / 余量与作废；重置不更换邀请码，只恢复有效期或余量；作废后旧码立即失效，已绑定门店 / 网络不受影响；
- **供货商独立工作台**：`供货商概览` → `门店协同` → `待接单需求` → `备货 / 发货` → `物流与批次` → `供货商溯源`，另设旧账号兼容的 `绑定供货网络` 入口。`门店协同` 展示网络 Owner 身份、绑定门店、待审批申请、有效 ST 码与 SUP 接入码，支持复制 / 刷新 / 作废 ST、同意 / 拒绝申请、移除门店。待接单按加急 / 缺口置顶，支持单条 / 批量接单、AI 替代建议（如巴沙鱼柳 → 龙利鱼柳）、库存 / 缺口 / 建议量、临期优先和批量发货；
- **五段式履约**：`待接单 pending → 已接单 accepted → 配货中 allocating → 已发货 shipped → 已签收 received`。发货弹窗包含物流公司、物流单号、预计到达时间、批次号与备注；门店签收后状态与溯源链路同步；
- **全链路审计**：记录时间、用户 / 角色、门店 / 供货商、范围节点、操作类型、对象、结果、IP 与 UA；支持按范围 / 节点、角色、门店、操作类型、结果、日期与关键词筛选，并提供详情抽屉和 CSV 导出。登录、企业自助注册、看板 / 订单 / 批次查看、ST 直接绑定、SUP / 搜索申请、同意 / 拒绝 / 撤销绑定、解绑、接单、配货、发货、签收、邀请码重置 / 作废、库存效期维护和演示重置均入审计；演示基线固定为累计 49 条（今日 6 条、今日登录 5 条、绑定类 3 条、已作废邀请码 1 条），重置后恒回 49，指挥台只读查看不额外漂移；
- **指挥台看板**：加急 / 缺口使用珊瑚红 / 琥珀色标签，正常 / 已签收使用薄荷绿，临期批次琥珀色；KPI 同时给出今日 / 昨日同口径对比（今日要货 2 单 / 昨日 4 单、今日新增缺口 0 项、履约「今日 25% / 昨日 25%」= 已签收 2 / 累计 8 单、今日签收 0 单 / 昨日 2 单），按本地自然日动态生成近 7 日趋势；保留履约环图、全局 4 家门店 / 当前网络 3 家需求分布与待接单 2 / 已接单 1 / 配货中 2 / 已发货 1 / 已签收 2 状态分布，履约完成率与状态分布均按累计需求计算；
- **门店概览步进器**：五段进度与真实状态一致，只有实际到达的阶段才点亮，不会提前显示“已完成”；
- 页面路由均为 `/supply?view=...`：`overview`（按角色渲染）、`store`、`receipt`、`supplier`、`supplier-network`、`supplier-orders`、`supplier-fulfillment`、`supplier-logistics`、`supplier-bind`、`trace`、`command-invites`、`command-network`、`audit`；直接访问无权限的 `view` 会回退到该账号概览，服务端仍会再次校验；
- **家庭 / 企业双 Token 隔离**：C 端家庭会话始终保存在 `fsai_token` / `fsai_user`，企业演示与正式企业登录只写 `fsai_supply_token`。Axios 在 `/supply`、`/enterprise` 的业务接口上只使用企业 Token，在 C 端只使用家庭 Token；唯一例外是创建演示会话时读取家庭 Token 供后端校验账号类型，但成功后仍只写企业 Token，不修改家庭会话。企业 401 只清企业会话，家庭 401 只清家庭会话。因此进入门店 / 供货商 / 指挥台演示、顶部切换身份、企业演示重置，都不会把张三家庭改成「社区店店长」，也不会出现 1 位家人 / 0 库存 / 国赛演示权限报错；
- **前往家庭端（独立账号）**：企业版顶栏主入口与侧栏次入口统一为「前往家庭端（独立账号）」，点击先二次确认家庭端与企业端账号、Token、数据完全独立，再完成路由跳转并清理企业 Token，避免企业页面卸载时的轮询 401 把用户弹回企业登录页；C 端 3D 厨房恢复张三家庭、3 位家人、鸡胸肉 / 西兰花等演示库存、高血压 / 痛风 / 减脂控盐健康标签、三餐方案与菜谱库；
- 门户顶部不再有常驻三端切换，只显示当前身份徽章（如「当前：供货商端演示」）与小按钮「切换演示身份」；点击后重新弹出同一个角色速选浮窗，切换会重新签发该角色 demo Token 并整页重载，菜单、路由与数据全部刷新，不保留上一角色视图。首次打开浮窗推荐「指挥台演示」，之后记忆上次选择；
- **跨角色业务链快捷跳转**：指挥台加急 / 缺口预警与订单详情支持「以供货商视角处理」「以门店视角签收」。前者切到供货商演示并打开 `supplier-orders` 的目标订单；后者按订单所属门店选择对应的门店演示账号（城东 / 城西 / 社区店），切到 `receipt` 并打开同一订单详情。切换只换企业 Token，不重置订单状态、批次或审计，便于从要货连续演示到接单、发货、签收、溯源；
- 演示账号 / 管理员看到入口时，顶部固定提示「演示模式，正式版按账号与邀请码隔离」，角色区再提示「点击任一演示角色：当前为演示角色，不修改你的普通账号数据」；点击角色时另发一条同文案权限提示，并短暂停留约 0.6s 供阅读，再采用独立企业 Token 进入，仍保持一键操作。门店 / 供货商门户内没有角色切换器；正式账号不显示演示切换按钮。正式部署设 `SUPPLY_DEMO_MODE=0` 可关闭演示入口与演示会话接口；企业演示重置会同时重建三类角色共用的全局 4 家门店（当前华北优鲜网络绑定 3 家，华理百货为独立门店）、15 条供货库存、8 条要货、双邀请码、绑定关系、工作台状态与 49 条审计基线，但不会重置 C 端张三家庭的库存、画像、三餐与菜谱数据。
- **后端二次强制校验**：`POST /api/supply/auth/demo-session` 必须携带有效 Token，且账号必须 `is_demo=1` 或 `role=admin`，否则返回 `403`，由 supply 蓝图统一写入 `forbidden` 审计（记录账号、接口、失败结果与「普通账号尝试创建企业演示会话」原因）。前端隐藏按钮只是体验层，普通账号直接调用接口也无法创建演示角色会话。

### 2.9 体验与工程能力

- SSE 流式打字机输出；
- PWA 安装与离线提示；
- 响应式布局，手机/电脑双端可用；
- 一键启动脚本，兼容中文与空格路径；
- 模型不可用时规则降级；
- 密钥仅服务端保存，日志脱敏。

---

## 3. 界面预览

| 电脑端仪表盘 | 手机端仪表盘 |
| --- | --- |
| ![电脑端仪表盘](docs/images/dashboard-desktop.jpg) | ![手机端仪表盘](docs/images/dashboard-mobile.jpg) |

| 识别结果（电脑） | 识别结果（手机） |
| --- | --- |
| ![识别结果电脑端](docs/images/result-desktop.jpg) | ![识别结果手机端](docs/images/result-mobile.jpg) |

| 上传与识别 | 可打印报告 |
| --- | --- |
| ![上传页面](docs/images/analyze-mobile.jpg) | ![报告页面](docs/images/report-desktop.jpg) |

| 智膳智库 | 后台管理 |
| --- | --- |
| ![智膳智库](docs/images/knowledge-desktop.jpg) | ![后台管理](docs/images/admin-dashboard-desktop.jpg) |

| 新账号健康画像空状态 | 演示账号企业版入口（三角色） |
| --- | --- |
| ![新账号健康画像空状态](docs/images/health-empty-guide.jpg) | ![演示账号企业版入口](docs/images/enterprise-access-mask.jpg) |

| 普通账号企业版入口（无演示角色） |
| --- |
| ![普通账号企业版入口](docs/images/enterprise-personal-gate.jpg) |

| 企业版 · 指挥台全局看板 | 企业版 · 双邀请码管理 |
| --- | --- |
| ![企业版指挥台全局看板](docs/images/supply-overview-desktop.jpg) | ![企业版双邀请码管理](docs/images/supply-admin-invites-desktop.jpg) |

| 企业版 · 订单跨角色快捷跳转 |
| --- |
| ![企业版订单跨角色快捷跳转](docs/images/supply-order-handoff.jpg) |

| 企业版 · 供货网络绑定 | 企业版 · 审计日志 |
| --- | --- |
| ![企业版供货网络绑定](docs/images/supply-admin-network-desktop.jpg) | ![企业版审计日志](docs/images/supply-audit-desktop.jpg) |

| 企业版 · 供货商工作台 | 企业版 · 待接单与 AI 替代 |
| --- | --- |
| ![企业版供货商工作台](docs/images/supply-supplier-desktop.jpg) | ![企业版待接单与 AI 替代](docs/images/supply-supplier-orders-desktop.jpg) |

| 企业版 · 备货 / 发货 | 企业版 · 物流与批次 |
| --- | --- |
| ![企业版备货发货](docs/images/supply-supplier-fulfillment-desktop.jpg) | ![企业版物流与批次](docs/images/supply-supplier-logistics-desktop.jpg) |

| 企业版 · 门店概览步进器 | 企业版 · 配货签收 |
| --- | --- |
| ![企业版门店概览步进器](docs/images/supply-store-desktop.jpg) | ![企业版配货签收](docs/images/supply-receipt-desktop.jpg) |

| 企业版 · 供货商绑定入口 | 企业版 · 批次溯源（供货商） |
| --- | --- |
| ![企业版供货商绑定入口](docs/images/supply-binding-desktop.jpg) | ![企业版批次溯源](docs/images/supply-trace-desktop.jpg) |

| 企业版 · 本店溯源（门店端） | 企业版 · 协同权限说明 |
| --- | --- |
| ![企业版本店溯源](docs/images/supply-store-trace-desktop.jpg) | 三类角色由登录 Token、`SupplyScope` 与邀请码双重收窄；跨端 / 跨店 / 跨网络访问返回 403，并写入审计日志。 |

> 截图位于 `docs/images/`，由 `scripts/capture_docs_images.py` 基于当前构建重新生成。如果图片缺失，页面功能不受影响，可重新运行脚本补充。

---

## 4. 技术架构

### 4.1 总体分层

```text
┌────────────────────────────────────────────────────────────┐
│  体验层：Vue 3 + TypeScript + Vite + Pinia + Element Plus  │
│  响应式 / SSE 流式渲染 / ECharts / PWA                     │
└──────────────────────────────┬─────────────────────────────┘
                               │ REST / SSE / HTTPS
┌──────────────────────────────▼─────────────────────────────┐
│  API 层：Flask + SQLAlchemy + Waitress（当前可运行实现）    │
│  认证 / 识别 / 画像 / 配餐 / 知识 / 库存 / 后台 / 审计     │
└──────────────────────────────┬─────────────────────────────┘
                               │ 服务调用
┌──────────────────────────────▼─────────────────────────────┐
│  AI 能力层：模型网关 + RAG + Prompt 编排 + 输出校验        │
│  DeepSeek-chat（文本）/ Qwen-VL 系列（视觉）/ 规则引擎      │
└──────────────────────────────┬─────────────────────────────┘
                               │
┌──────────────────────────────▼─────────────────────────────┐
│  数据层：SQLite（开发）/ PostgreSQL（生产建议）             │
│  业务表 + 知识库 + 对象存储 + 审计日志 + 可选 Redis         │
└────────────────────────────────────────────────────────────┘
```

### 4.2 技术栈

| 模块 | 技术 |
| --- | --- |
| 前端框架 | Vue 3 `<script setup>` + TypeScript |
| 构建 | Vite |
| 状态管理 | Pinia |
| 路由 | Vue Router |
| UI 组件 | Element Plus |
| 图表 | ECharts |
| 网络 | Axios + Fetch / ReadableStream（SSE） |
| 后端 | Flask + SQLAlchemy + Waitress |
| 数据库 | SQLite（开发）/ PostgreSQL（生产建议） |
| 文本模型 | DeepSeek-chat（OpenAI 兼容接口） |
| 视觉模型 | Qwen-VL 系列（OpenAI 兼容接口，可切换） |
| 知识约束 | GB 2760、标签通则、营养学术语、平台审核知识 |
| 流式输出 | Server-Sent Events（SSE） |
| 部署 | Windows 一键启动 / Docker / Vercel + Render |

> 说明：当前仓库后端使用 Flask + Waitress，接口按 REST/SSE 契约组织；技术文档中的 FastAPI 为迁移目标，前端契约不依赖具体 WSGI/ASGI 框架。

### 4.3 AI 设计要点

- **文本侧 DeepSeek-chat**：中文理解、长文本解释、JSON 结构化输出、成本可控；
- **视觉侧 Qwen-VL 系列**：包装版面、配料表、营养成分表、表格与开放域视觉问答；
- **统一模型网关**：Base URL、API Key、模型名全部来自环境变量，业务层不绑定供应商；
- **RAG 防幻觉**：知识条目结构化，检索结果带来源，低置信拒答；
- **动态 Prompt**：注入健康画像、天气、库存、临期、时间、预算与约束；
- **输出校验**：JSON Schema + 业务规则 + 引用一致性三层校验；
- **降级策略**：模型超时/不可用时回退规则引擎与本地知识。

### 4.4 SSE 流式输出

识别结果与库存提醒使用 SSE：

```http
GET /api/analyze/dish/{id}/stream
Accept: text/event-stream
```

服务端关键响应头：

```http
Content-Type: text/event-stream
Cache-Control: no-cache
Connection: keep-alive
X-Accel-Buffering: no
```

前端使用 `fetch` + `ReadableStream` 按 `data:` 分帧渲染，形成打字机效果；流结束发送 `[DONE]`，异常时回退普通 JSON 请求。

---

## 5. 快速开始（Windows）

### 5.1 环境要求

- Windows 10/11；
- Python 3.11 或 3.12；
- 已构建的前端产物 `frontend/dist`（仓库已提供；重新构建需要 Node.js 18+）。

### 5.1.1 环境安装包

项目根目录的 `环境安装/` 已提供：

```text
环境安装/
├─ python-3.11.9-amd64.exe   Python 3.11 安装包（必须）
├─ node-v24.22.0-x64.msi     Node.js 24（可选，仅重建前端时需要）
└─ README.md                 安装说明
```

在其他电脑上首次运行：

1. 双击 `环境安装/python-3.11.9-amd64.exe`；
2. 勾选 **Add Python to PATH** 并完成安装；
3. 回到项目根目录双击 `start.bat`。

> 前端已包含 `frontend/dist`，只运行演示时无需安装 Node.js。首次启动会联网安装 Python 依赖。

### 5.2 一键启动

双击：

```text
start.bat
```

脚本会依次完成：

```text
检查 Python
  → 创建/复用 backend/.venv
  → 检查 .env
  → 安装/校验后端依赖
  → 初始化数据库与知识库
  → 启动后端并静态托管前端
  → 健康检查
  → 打开浏览器
```

访问：

```text
电脑：http://127.0.0.1:8000
手机：http://电脑局域网IP:8000
```

> 手机端与电脑端连接同一 Wi-Fi 即可使用。启动脚本会自动显示当前电脑的局域网访问地址，例如 `http://172.20.10.6:8000`。两端登录同一账号后，数据实时同步。

演示账号：

```text
用户名：demo
密码：demo123456
```

> 如果 `.env` 中修改了 `DEMO_PASSWORD`，以实际配置为准。

### 演示模式

登录演示账号后，点击顶部 **演示模式** 按钮，可一键刷新：

```text
近 14 天有起伏的检测记录（约 95 条）
健康画像（高血压 + 痛风约束、减脂控盐、花生过敏）
冰箱食材（鸡胸肉 2 天后到期、西兰花 3 天后到期，其余新鲜）
知识库状态（已发布 + 已核验）
```

重置只影响演示账号，不会删除其他账号的数据；重置完成后页面自动刷新。

### 5.3 重置演示数据

```text
start.bat --reset
```

会重新初始化数据库与种子数据。该操作会覆盖本地演示数据库，请勿在需要保留数据的环境执行。

### 5.4 手动启动

```powershell
# 1. 初始化数据库
.\backend\.venv\Scripts\python.exe .\backend\init_db.py

# 2. 启动后端
cd backend
.\.venv\Scripts\python.exe .\wsgi.py
```

默认端口 `8000`，前端由后端静态托管。

### 5.5 前端重新构建

```powershell
cd frontend
npm install
npm run build
```

构建输出到 `frontend/dist`，后端会自动读取最新产物。

### 5.6 停止服务

```text
双击 stop.bat
```

或结束占用 8000 端口的进程。

---

## 6. 项目结构

```text
zhishan-ai/
├─ backend/
│  ├─ app/
│  │  ├─ api/            # 认证、识别、画像、配餐、知识、后台等路由
│  │  ├─ models/         # SQLAlchemy 模型
│  │  ├─ services/       # AI、RAG、配餐、库存、审核等业务服务
│  │  ├─ utils/          # 响应、错误、校验、安全
│  │  ├─ data/           # 内置知识/菜品数据
│  │  └─ config.py
│  ├─ scripts/           # 数据导入、知识核对等脚本
│  ├─ init_db.py         # 数据库初始化与种子数据
│  ├─ requirements.txt
│  └─ wsgi.py
├─ frontend/
│  ├─ src/
│  │  ├─ api/            # Axios 封装与接口定义
│  │  ├─ components/     # 通用组件
│  │  ├─ layouts/        # 用户端/后台布局
│  │  ├─ router/         # 路由与守卫
│  │  ├─ stores/         # Pinia 状态
│  │  ├─ views/          # 页面
│  │  └─ styles/
│  ├─ public/
│  ├─ dist/              # 构建产物
│  └─ vite.config.ts
├─ data/
│  └─ food_safety.db     # 本地 SQLite 数据库
├─ docs/
│  └─ images/            # README 截图
├─ scripts/
│  └─ start.ps1          # 一键启动 PowerShell 主逻辑
├─ start.bat             # Windows 一键启动入口
├─ stop.bat
├─ Dockerfile
├─ docker-compose.yml
├─ .env.example
└─ README.md
```

---

## 7. 配置说明

复制 `.env.example` 为 `.env`，按需填写。**不要提交真实 API Key。**

### 7.1 应用

```ini
FLASK_ENV=development
SECRET_KEY=change-me
APP_HOST=0.0.0.0
APP_PORT=8000
SERVE_FRONTEND=1
```

### 7.2 文本模型

```ini
AI_PROVIDER=deepseek
AI_BASE_URL=https://api.deepseek.com/v1
AI_API_KEY=
AI_MODEL=deepseek-chat
AI_TIMEOUT=120
AI_TEMPERATURE=0.2
```

### 7.3 视觉模型

```ini
OCR_PROVIDER=vision
OCR_VISION_BASE_URL=
OCR_VISION_API_KEY=
OCR_VISION_MODEL=qwen-vl-max
```

> 视觉接口使用 OpenAI 兼容协议，模型名可按实际服务商调整。

### 7.4 演示账号

```ini
SEED_DEMO_ACCOUNT=1
DEMO_USERNAME=demo
DEMO_PASSWORD=demo123456
```

企业版三端独立演示账号（密码同上，均标记为演示账号）：

```text
门店端：store_demo / store_west / store_community
供货商端：supplier_demo
指挥台：demo（User.role = admin）
```

这些账号分别绑定 `store_id` / `supplier_id`，登录 Token 中不包含“可切换角色”的任意字段。正式部署建议：

```ini
SUPPLY_DEMO_MODE=0
```

关闭后 `/api/supply/auth/demo-session` 返回 `403`，前端不再展示「一键演示模式」入口，只允许账号密码 + 邀请码隔离。即使在 `SUPPLY_DEMO_MODE=1` 时，该接口也只允许演示账号 / 管理员调用；普通账号调用返回 `403` 并写审计。

正式乡镇客户不需要预置三个演示账号，也不需要指挥台：供货商与门店在 `/supply/login` 自助注册后即形成一对一直连网络；指挥台账号 `demo` 仅保留给总部、连锁或评委演示全局视图。

### 7.5 前端高德地图

“附近商超”使用高德 JS API 2.0 渲染真实地图，并通过 JS API 的 `PlaceSearch`、`Geocoder`、`CitySearch` 与步行/骑行/驾车插件获取周边 POI、定位和真实路线。Key 只放在前端环境变量中，不写死到组件：

```ini
# frontend/.env
# Web端(JS API) Key：地图、周边搜索、路线
VITE_AMAP_KEY=你的高德JS API Key
VITE_AMAP_SECURITY_CODE=你的高德安全密钥
# Web服务 Key：天气等 REST 接口（可选）
VITE_AMAP_REST_KEY=你的高德Web服务Key
```

- 高德 Key 分平台：地图/POI/路线使用 **Web端(JS API)** Key；天气等 REST 接口使用 **Web服务** Key，不要混用，否则会返回 `USERKEY_PLAT_NOMATCH`；
- `VITE_AMAP_REST_KEY` 留空时天气接口回退使用 `VITE_AMAP_KEY`；纯 JS API Key 场景建议单独配置 Web 服务 Key；
- 高德控制台需为 JS API Key 配置 `localhost`、`127.0.0.1` 与正式部署域名白名单；
- 如果 Key 开启了“安全密钥”，必须同时配置 `VITE_AMAP_SECURITY_CODE`；未开启可留空；
- 未配置 Key、Key 无效或高德返回错误时，页面只显示明确错误与“打开高德地图”入口，不会回退到演示门店；
- 浏览器定位不可用时依次降级为高德 IP 定位、全局城市中心；定位城市与全局城市不一致时会显示提示，不会静默修改全局天气城市。

### 7.6 其他可选配置

```ini
CORS_ORIGINS=http://localhost:8000,http://127.0.0.1:8000
LOGIN_CAPTCHA=0
MAX_CONTENT_LENGTH_MB=10
ASSISTANT_MODE=hybrid
RECIPE_AGENT_MODE=rules
```

未配置模型 Key 时：

- 识别可回退本地 OCR / 规则模式；
- 配餐可回退规则引擎；
- 页面仍可完成基本流程，但 AI 解释能力会下降。

---

## 8. 核心接口

### 8.1 认证

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/auth/login` | 登录 |
| POST | `/api/auth/register` | 注册 |
| GET | `/api/auth/me` | 当前用户 |
| PUT | `/api/auth/profile` | 更新昵称 |
| POST | `/api/auth/change-password` | 修改密码 |
| POST | `/api/auth/logout` | 退出登录 |

### 8.2 识别与分析

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/upload` | 上传图片 |
| POST | `/api/ocr` | OCR / 视觉结构化 |
| POST | `/api/analyze` | 配料、营养、风险分析 |
| GET | `/api/analyze/dish/{id}/stream` | 识别结果 SSE |
| GET | `/api/records` | 历史记录 |
| GET | `/api/records/{id}` | 记录详情 |

### 8.3 健康画像与配餐

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET/PUT | `/api/profile` | 健康画像 |
| POST | `/api/profile/parse-report` | 体检单解析 |
| GET/POST | `/api/plans` | 配餐方案 |
| POST | `/api/recipes/complete` | 完成一餐并扣减库存 |
| GET | `/api/shopping-list` | 采购清单 |

### 8.4 知识库

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/knowledge` | 已发布且已核验知识 |
| GET | `/api/knowledge/{id}` | 知识详情 |
| GET | `/api/dishes` | 常见菜品营养库 |

### 8.5 库存与家庭

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET/POST | `/api/pantry` | 库存列表与新增 |
| PUT/DELETE | `/api/pantry/{id}` | 更新/删除库存 |
| GET | `/api/pantry/stream` | 临期提醒 SSE |
| GET/POST | `/api/family` | 家庭成员 |

### 8.6 企业版供应链

三端通过独立登录接口签发 Token；请求中的 `role=store|supplier|admin`、`store_id`、`supplier_id` 只是与账号绑定的一致性断言，必须与 Token 身份一致，否则返回 `403` 并写入 `forbidden` 审计。后端不信任前端菜单或本地缓存；审计筛选角色使用独立参数 `audit_role`，避免覆盖作用域 `role`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/supply/auth/config` | 公开登录配置：`demo_mode` 与三端入口 |
| POST | `/api/supply/auth/register` | 公开企业自助注册：`portal=store|supplier`；供货商自动建网络并成为 Owner，门店自动建未绑定门店，注册后直接返回企业 Token |
| POST | `/api/supply/auth/login` | 三端独立登录，校验 `portal` 与账号角色一致；门店可带 ST 直接绑定或 SUP 提交申请，供货商可带 SUP 接入网络 |
| POST | `/api/supply/auth/demo-session` | 仅 `SUPPLY_DEMO_MODE=1` 且 Token 属于演示账号 / 管理员时可用，重新签发角色 Token；普通账号返回 `403` 并写 `forbidden` 审计；`store_id` 只用于从预置门店演示账号中定位目标门店，不会扩大数据权限 |
| GET | `/api/supply/session` | 当前 Token 的只读角色、门店、供货网络与可访问入口 |
| GET | `/api/supply/dashboard` | 按角色返回 KPI、趋势、状态分布、库存、要货、AI 洞察与协同信息 |
| GET | `/api/supply/ai-insights` | AI 缺口 / 加急 / 临期洞察与替代建议 |
| GET | `/api/supply/stores` | 当前作用域可见门店 |
| GET | `/api/supply/inventory` | 当前作用域库存 |
| PATCH | `/api/supply/inventory/{id}/expiry` | 供货商维护批次到期日，写审计 |
| GET/POST | `/api/supply/requests` | 查询 / 新建要货（新建仅门店，必须已绑定） |
| PUT/DELETE | `/api/supply/requests/{id}` | 门店修改 / 撤回待确认要货 |
| POST | `/api/supply/requests/{id}/accept` | 供货商接单（pending → accepted） |
| POST | `/api/supply/requests/batch-accept` | 批量接单 |
| POST | `/api/supply/requests/{id}/allocate` | 供货商确认配货（accepted → allocating） |
| POST | `/api/supply/requests/batch-allocate` | 批量确认普通需求 |
| POST | `/api/supply/requests/{id}/ship` | 供货商发货，必须提交物流公司与单号 |
| POST | `/api/supply/requests/batch-ship` | 批量发货，统一物流信息 |
| POST | `/api/supply/requests/{id}/receive` | 门店签收（shipped → received） |
| GET | `/api/supply/collaboration` | 邀请码 / 有效期 / 已绑定门店、本店绑定状态与最近申请 |
| POST | `/api/supply/collaboration/store/join` | 门店输入 `ST-XXXX` 立即绑定供货网络 |
| POST | `/api/supply/collaboration/store/apply` | 门店用 SUP 码或 `supplier_id` 提交绑定申请，等待供货商同意 |
| POST | `/api/supply/collaboration/store/application/cancel` | 门店撤销自己待确认的绑定申请 |
| GET | `/api/supply/suppliers/search` | 门店搜索可申请的供货网络，只返回公开联络信息 |
| GET | `/api/supply/store-applications` | 供货商 Owner 查看本网络申请；指挥台可看全局；状态可为 `all` / `pending` / `approved` / `rejected` / `cancelled` |
| POST | `/api/supply/store-applications/{id}/approve` | 供货商 Owner 同意申请，写绑定并核销 SUP（如有） |
| POST | `/api/supply/store-applications/{id}/reject` | 供货商 Owner 拒绝申请，可写拒绝原因 |
| POST | `/api/supply/collaboration/supplier/join` | 供货商输入 `SUP-XXXX` 进入独立工作台（旧账号兼容） |
| POST | `/api/supply/collaboration/join` | 旧版门店绑定入口，兼容保留 |
| DELETE | `/api/supply/collaboration/stores/{id}` | 指挥台 / 供货商 Owner 移除绑定门店 |
| GET/POST | `/api/supply/invites` | 指挥台查询全局双类型邀请码；供货商 Owner 查询 / 生成自己网络的 ST 码 |
| POST | `/api/supply/invites/{id}/refresh` | 重置邀请码有效期 / 余量，不换码；已作废码返回 `409` |
| POST | `/api/supply/invites/{id}/revoke` | 作废邀请码，写关键审计 |
| POST | `/api/supply/view-audit` | 记录订单 / 门店 / 批次查看，先校验作用域并做短时去重；指挥台只读查看不写 |
| GET | `/api/supply/audit-logs` | 审计日志，支持 `scope_type`、`audit_role`、门店、动作、结果、日期、关键词与分页，返回全局汇总 |
| POST | `/api/supply/demo-reset` | 指挥台演示管理员重置双邀请码、绑定、供货工作台、要货与 49 条审计基线 |

### 8.7 后台

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/admin/login` | 管理员登录 |
| GET | `/api/admin/dashboard` | 后台概览 |
| GET | `/api/admin/knowledge` | 知识库管理 |
| POST | `/api/admin/knowledge` | 新建知识 |
| PUT | `/api/admin/knowledge/{id}` | 更新知识 |
| POST | `/api/admin/knowledge/{id}/verify` | 审核通过 |
| POST | `/api/admin/knowledge/{id}/publish` | 发布/下架 |
| POST | `/api/admin/knowledge/{id}/enrich` | 菜品知识补全 |
| GET | `/api/admin/monitor` | 系统监控 |
| GET | `/api/admin/audit-logs` | 操作审计 |
| GET | `/api/admin/feedback` | 用户反馈 |

> 详细字段与响应结构以 `backend/app/api/` 与前端 `frontend/src/api/` 为准。

---

## 9. 数据与账号

### 9.1 数据库

默认：

```text
data/food_safety.db
```

初始化脚本：

```text
backend/init_db.py
```

种子数据包含：

- 知识库条目；
- 科普问答；
- 核查规则；
- 演示账号；
- 演示分析记录。

### 9.2 图片与文件

```text
uploads/
```

上传文件会做扩展名、MIME、大小与路径校验。

### 9.3 演示账号

```text
demo / demo123456
```

仅用于本地演示，请在真实部署环境修改密码与密钥。

### 9.4 知识库状态口径

C 端智膳智库只展示：

```text
status = published
verification_status = verified
```

后台状态分为：

```text
全部
已发布（published + verified）
待审核（草稿 + 已发布但未核验）
已下架（offline）
```

前后端使用同一套口径，避免“后台 128、C 端 167”的统计不一致。

### 9.5 可选：导入菜品营养库

```powershell
.\backend\.venv\Scripts\python.exe .\backend\scripts\import_dish_library.py
```

该脚本为**增量导入**，不会删除已有数据。

### 9.6 账号展示与昵称

- 左下角账号卡显示「头像首字母 + 昵称（未设置时回退用户名）」，不再只显示「普通账号」；
- 新注册且尚未设置昵称的账号显示 `新用户` 徽章与「普通账号 · 昵称待完善」；
- 账号下拉新增「设置昵称 / 修改昵称」，直达「设置 → 账号与安全」昵称编辑弹窗；
- 昵称保存复用 `PUT /api/auth/profile`，保存成功后账号卡与移动端抽屉立即更新。

---

## 10. 测试与验证

### 10.1 后端测试

```powershell
.\backend\.venv\Scripts\python.exe -m pytest
# 只验证企业版角色隔离、邀请码、解绑与加入协同：
.\backend\.venv\Scripts\python.exe -m pytest -q backend/tests/test_supply.py
```

`test_supply.py` 当前 **34 项用例**，覆盖：未登录拒绝；门店 / 供货商 / 指挥台作用域；跨店创建与越权配货 `403`；未绑定门店提交要货 `409`；`pending → accepted → allocating → shipped → received` 全链路；发货必须带物流公司与单号；批量接单 / 配货 / 发货；临期批次优先；ST/SUP 类型隔离、过期 / 次数上限 / 一次性、刷新与作废；审计角色 / 动作 / 结果筛选；一键演示会话（社区店 / 华北优鲜 / 指挥台）、指定门店演示账号与正式账号不可切换演示身份；**普通账号调用 demo-session 返回 `403` 并写入 forbidden 审计，未登录返回 `401`**；企业演示重置与三角色数据收窄，并校验张三家庭库存 / 健康画像不被企业重置清理；企业演示退出只注销企业 Token，家庭 Token 继续可用。新增直接协同用例覆盖：供货商自助注册即 Owner、自动生成 SUP + ST 且只能生成 ST；门店自助注册后用 ST 立即绑定并跑通要货 → 接单 → 配货 → 发货 → 签收；SUP / 搜索申请 → 门店撤销 → 重新申请 → 供货商同意 / 拒绝；其他网络供货商不能查看或审批申请；注册、申请、审批、撤销与履约全程审计；**演示重置只清理演示账号自己的门店 / 需求 / 库存 / 邀请码 / 审计，自注册供货网络、门店、ST 码与 Token 保持不变**。

或双击：

```text
run_tests.bat
```

### 10.2 前端构建检查

```powershell
cd frontend
npm run build
```

### 10.3 健康检查

```text
GET http://127.0.0.1:8000/api/health
```

### 10.4 手工验收清单

- [ ] 登录 / 注册 / 退出；
- [ ] 上传包装图片，完成 OCR 与识别；
- [ ] 查看配料、营养与风险解释；
- [ ] 建立健康画像并验证配餐约束；
- [ ] 生成三餐方案与采购清单；
- [ ] 库存临期提醒；
- [ ] 后台知识审核与状态流转；
- [ ] 审核操作写入审计日志；
- [ ] 手机与电脑访问同一账号数据一致；
- [ ] 模型不可用时规则降级可用；
- [ ] 供货商在登录页自助注册后自动成为网络 Owner，`门店协同` 能看到 ST / SUP 码、待审批申请和绑定门店；供货商只能生成 ST，不能生成 SUP；
- [ ] 门店自助注册后用 ST 立即绑定；用 SUP 或搜索供货商提交申请后显示待确认，可撤销；供货商同意后门店变为已绑定，拒绝时门店能看到原因；
- [ ] 其他供货网络不能审批该申请、不能读取该网络门店或订单；申请、审批、撤销、解绑均写入审计；
- [ ] 指挥台仍可生成 / 复制 / 刷新 / 作废 `ST-XXXX` 与 `SUP-XXXX`，作为可选总部 / 连锁模式；错误类型绑定被拒绝并写失败审计；
- [ ] 新普通账号点击企业版入口只看到企业账号登录 / 邀请码表单，三个演示角色不可见；直接调用 demo-session 返回 `403` 且审计新增 forbidden 记录；
- [ ] 未绑定门店显示 ST / SUP / 搜索三种绑定方式，不能提交要货；供货商端显示 `门店协同` 与旧账号 `绑定供货网络` 入口；
- [ ] 正确绑定后，供货商只看到绑定网络的门店、需求与库存，门店只看到本店数据；
- [ ] 门店提交 → 供货商待接单 → 接单 → 备货 → 发货（物流公司 / 单号 / 预计到达 / 批次）→ 门店签收 → 已完成；
- [ ] 批量接单 / 发货、加急与缺口置顶、巴沙鱼柳 → 龙利鱼柳替代建议、临期优先正常；
- [ ] 审计日志能按角色 / 门店 / 操作 / 结果 / 日期筛选，注册、绑定申请、同意 / 拒绝 / 撤销、解绑、发货、签收、作废邀请码均有记录；
- [ ] 指挥台 KPI 展示今日 / 昨日对比，状态分布与履约率口径一致；门店五段步进器不提前完成；
- [ ] 演示重置后全局 4 家门店（当前网络 3 家）、双邀请码、绑定、供货工作台、要货状态与 49 条审计基线恢复初始态，家庭端不受影响。

---

## 11. 手机访问与云端部署

### 11.1 手机访问（同一 Wi-Fi）

1. 确认电脑与手机连接同一 Wi-Fi；
2. 查看电脑局域网 IP：

```powershell
ipconfig
```

3. 手机访问：

```text
http://电脑局域网IP:8000
```

4. 如果无法访问，检查 Windows 防火墙是否允许 Python / 8000 端口。

不要使用：

```text
http://localhost:8000
http://127.0.0.1:8000
```

手机上的 `localhost` 指向手机自身。

### 11.2 Vercel（前端）

- Framework：Vite；
- Build Command：`npm run build`；
- Output Directory：`dist`；
- 环境变量：`VITE_API_BASE_URL=https://你的后端域名/api`；
- 配置 SPA 路由回退。

### 11.3 Render（后端）

- 启动命令：`python wsgi.py`（当前 Flask 实现）；
- 环境变量：`SECRET_KEY`、`AI_API_KEY`、`OCR_VISION_API_KEY`、`CORS_ORIGINS`；
- 健康检查：`/api/health`；
- 对 SSE 关闭代理缓冲；
- 生产数据库建议 PostgreSQL。

### 11.4 Docker（可选）

```powershell
docker compose up --build
```

具体端口与环境变量见 `docker-compose.yml`。

---

## 12. 已知限制与免责声明

### 12.1 已知限制

- 本地演示使用 SQLite，生产高并发建议 PostgreSQL；
- 模型输出存在不确定性，低置信场景需要人工复核；
- 图片质量、反光、遮挡会影响识别结果；
- 知识库覆盖范围有限，不能替代完整法规数据库；
- 云端部署需要自行配置域名、HTTPS、数据库与密钥；
- 当前前端构建产物与后端静态托管面向演示环境。

### 12.2 免责声明

本项目仅用于学习、比赛演示与健康饮食参考，不构成医疗诊断、治疗建议或食品安全检测结论。涉及疾病、用药、孕期、婴幼儿及特殊医学用途食品时，请咨询医生或注册营养师。食品标签与法规以官方发布文本为准。

---

## 13. 后续优化计划

- 扩展知识库覆盖与版本管理；
- 引入向量检索与混合检索，提高召回质量；
- 增加批量审核与审核工作台；
- 将 SQLite 迁移至 PostgreSQL，补充 Redis 缓存；
- 增加模型调用成本与延迟监控；
- 支持更多视觉模型与多语言标签；
- 完善离线评测集与 A/B 实验；
- 开放 API，接入机构知识库与营养师工作台。

---

## 14. 团队信息

| 项目 | 内容 |
| --- | --- |
| 团队名称 | 智膳 AI 团队 |
| 参赛项目 | 智膳 AI · 全场景健康膳食管家 |
| 项目负责人 | 赵帅然 |
| 团队成员 | 赵帅然、董子航、董海潇 |
| 团队分工 | 产品与需求分析、前端开发、后端与 AI 工程、测试与演示材料 |
| 联系方式 | 通过 GitHub Issues 联系 |

### 14.1 成员分工

| 成员 | 角色 | 主要职责 |
| --- | --- | --- |
| 赵帅然 | 项目负责人 / 产品与架构 | 需求分析、产品设计、系统架构、答辩统筹 |
| 董海潇| 前端开发 | Vue 3 页面、交互、SSE 流式渲染、响应式适配 |
| 董子航 | 后端与 AI 工程 | API、数据库、RAG、Prompt、模型接入与审核链路 |
| 赵帅然、董子航、董海潇 | 测试与运营 | 测试用例、数据核对、演示脚本与文档整理 |


---

**智膳 AI：让每一顿饭，都有证据、有情境、有执行路径。**
