---
name: layer-studio
description: 把游戏 UI、网页、应用截图或插画拆成可独立编辑的图层，支持多页共享工程、跨页素材去重、统一回贴预览、先生图再拆层、提取透明素材、拆分图素、按槽位重绘回贴、导出 PNG、SVG、OpenRaster、交互预览和供交互原型使用的制作包。按当前 Agent 的生图和编辑能力选择工具，支持 Codex、Antigravity、豆包及其他 Agent 的原生工具或插件。
---

# Layer Studio

以本文件所在目录为根解析脚本与文档，实际执行时使用绝对脚本路径，素材和结果写入独立任务目录。按 UTF-8 读写 JSON。检查 Python 和 Pillow，不自动安装依赖。

## 第一级：确定任务

- 已有透明素材的拆表、回贴、合成、原像素裁切或纯几何文字重建只运行本地步骤，跳过工具路由。
- 有平面图或要求先生图再拆层时保留原图，逐项标记原像素、生成式重建、新绘、原生文字或矢量。要求像素完全一致时仅使用可核实的原像素，说明遮挡限制。
- 从零制作可编辑设计时可分层生成背景、主体与文字。先验证一个代表元素再扩展。

### 多页面默认使用共享工程

涉及多个页面、状态或弹窗时先读[多页面共享工程](references/shared-project.md)。一次整理 project.json，按内容复用 PNG 和字体，逐页设置独立图层实例。使用同一预览入口调整，默认只构建共享工程。此时下文共用流程第 5、6 步改按共享工程文档执行。单页任务或用户明确要求独立包时保留原方式。

### 交给交互原型阶段

要制作交互原型时，优先交接回贴预览顶部的「导出原型制作包」。多页默认一次导出所需页面，保留逐页状态和版本映射。此操作捕获当前画布，包含未保存调整，不改变原配置。只保存 JSON 不会刷新旧的 composite.png、layers/ 或独立 HTML。当前配置与旧图并存时先重建预览。

没有新版预览入口时运行 `python scripts/pack_layers.py <当前配置> --base-dir <素材根目录> --out <新目录> --prototype`。交接新目录的 prototype.zip，含 layout/manifest.json、layout/preview.png、对应 assets/（含使用的字体）和 project-state.json。核对素材与字体的交付范围。浏览器与本地合成可能存在字体和采样差异，优先保留用户实际调整并导出的预览。

导出后视觉基准仍待确认。交接时说明页面、状态、画幅和动态元素 ID。后续由原型阶段结合交互方案一次确认最终预览。已有确认记录且版本不变时沿用。仅要求拆层时无需追加原型确认。

## 第二级：选择图像工具

仅在需要生成或编辑时选择路由。用户明确指定且可用的来源优先。其次查看当前会话实际能调用的工具、账号和素材交接能力；宿主名称只用于找到已知的调用方式。

- Antigravity 主会话 → [Codex 委派或 Google 原生生成](routes/antigravity.md)。
- 豆包工作，或明确具备豆包的 request_list 和 image_edit URL 接口 → [豆包工具](routes/doubao/index.md)。
- Codex 或具备相同 referenced_image_paths、transparent_background 接口的宿主 → [直接调用](routes/codex.md)。
- 其他办公、开发或创作 Agent → [按能力选择原生模型或已配置插件](routes/other-agents.md)，例如 Cindy Art。适用于本地、远程和托管会话，无须安装额外宿主。

### 来源不可用时

- **额度耗尽**：无论发生在哪条路径，都先告诉用户耗尽的来源和受影响的素材；有明确重置时间才告知。可列出已知可用的替代来源并询问是否切换。用户确认前暂停这些生图或改图项，连同同一批次中受同一额度影响的待提交请求一起暂停。没有回复就继续拆层、排版或打包等不依赖生图的工作。仅返回 429 或限频提示时，按原服务给出的等待时间处理；无法分辨是否额度耗尽时，先说明并等用户决定再切换。
- **已安装但未登录**：仅检测到 Codex 或 Antigravity 已安装，且用户没把它作为当前主会话入口、常用生图来源或本次指定工具时，直接跳过，继续查找当前 Agent 已可用的来源。无需请用户登录或询问其日常用哪个工具。若它是用户当前主用或本次指定的来源，说明登录缺口，让用户选择登录或切换。
- **缺少宿主或能力**：跳过不可用来源，查找当前 Agent 已就绪的原生模型或插件；若用户锁定了来源，先请用户决定是否更换。

回退仅用于未完成的生图或改图项。原请求仍运行或结果不明时沿用原任务查询；确认不可用、未提交或已终止后再切换。遵守用户的来源选择和素材传输授权。所有适用图像来源都不可用时，继续已有素材能完成的拆层与打包，并说明缺口。每项请求仅提交一次，保存原始返回图、完整提示词和调用记录。路由返回本地文件、实际宽高、alpha 范围及来源，统一回到下面的流程。质量修订每元素最多两轮，仅重做有问题的部分。

## 共用流程

1. 查看输入和参考图，列出元素、遮挡、层序与编辑需求。按需读[游戏 UI](references/game-ui.md)或[普通 UI](references/ui-layers.md)。图像工具参数和批提限制以选中路由为准。
2. 优先原位提取。仅需精确定位、新绘或发现漂移时，按[槽位规范](references/slot-placement.md)测量目标。原位对齐可直接拆分。Grounding、色键、残边处理、连通域和专项对比按需启用。背景补全须去除对应前景及阴影，保留光线与透视。主体保留归属阴影、孔洞和软边。烘焙文字从底图移除，重建文字注明替代字体与不确定内容。
3. 在黑白底检查真透明、残边和缺件。按实际返回图写 regions.json，用相同 id 对应目标 slots.json。运行 python scripts/split_assets.py sheet.png regions.json --slots slots.json --out parts。无需回贴时省略 --slots。复用取 trim，整页合成取 full，核查 sprites.json 中的锚点与重采样。
4. 可选工具均在 scripts 下。独立连通域用 sheet_split.py sheet.png 名称一,名称二 parts（可配 --slots，槽位 id 对应自动生成的 s0,s1,...），按输出核查对象对应，碎片、粘连或错排歧义时改用手工 regions。纯色底用 chroma_key.py input.png --out alpha.png 或 asset_post.py input.png trim.png，成对对比用 compare_assets.py pairs.json pairs.png（支持 --bg light|dark|checker）。参数查各脚本 --help。
5. 按[数据格式](references/workflow.md)从底到顶写 manifest.json，素材路径相对清单。运行 python scripts/pack_layers.py manifest.json --out export，使用新目录。report.json 中 transparent_fraction 含半透明，fully_transparent_fraction 只计完全透明。
6. 对照原图复核 composite.png、位置、比例和遮挡，双击导出目录中的 open-preview.cmd（Windows）或运行 python preview_server.py 打开本地预览并拖动可见对象微调（未选中控件时滚轮/捏合缩放整张画布，选中控件时滚轮缩放该控件并记录 `scale` 参数；空白处/中键/空格+左键拖动平移，双击空白处或点缩放栏「适应 / 100%」复位），点选画布图层后侧栏自动定位到对应参数，重叠时从侧栏指定图层再拖，方向键微调、Ctrl+Z 撤销（预览黑白底切换仅作辅助检查，不替代独立素材核验）。控制面板支持「下载当前图片」导出透明 PNG，以及「上传布局参数」导入已保存的 JSON 恢复当前页面布局、「保存到当前配置」直接覆盖同目录的 manifest.json、「另存布局参数」下载副本、「还原默认配置」恢复初始布局（另有 manifest-default.json 备份）；也可将 manifest-edited.json（含各层 `scale` 参数）放到导出目录与 manifest.json 同级（或另存后配 `--base-dir <原导出目录>`），再运行打包命令输出到另一新目录以更新 PNG 和 ORA。交付 PNG、design.svg、design.ora、本地预览入口与独立 HTML、清单、报告与素材路径，注明来源、偏差、调用次数和未验证项。SVG 图片仍是位图，ORA 全为栅格，预览不自动保存，导出的 JSON 需配套素材。不要承诺 PSD 或未测试的软件兼容性。

## 下游交接（按需）

- 交接交互原型（如 `interactive-prototype-studio`）：优先提供共享制作包和当前配置。只有拆层结果时提供 `trim/` 紧裁素材与 `sprites.json`（`content_bbox` / `canvas_bbox`）防止透明留白变形；`full/` 仅用于整画布叠放。
- 交接视觉回归（如 `ui-reference-regression`）：已调整回贴时仅以用户确认的新版预览作为基准。未调整时按指定参考逐页交接。链式调用下游技能前须先读对方 `SKILL.md`。
