# 游戏 UI：保留美术资产的拆层

本技能主要服务游戏 UI，而不是网页/APP 重构。复杂皮肤、装饰、雕花、纹理、插画不能用平面 CSS/矩形代替。默认导出独立透明 PNG 美术资产和组合文件；文字是否重建由用途决定。

## 图层规划

根据实际画面识别：场景背景、主面板底板、装饰边框、标题装饰、按钮皮肤、道具/技能图标、资源图标、血条底槽和填充、角色立绘、特效、文字与数值。用户没指定风格时先问一个简短风格问题；如只是能力试验且未答，说明示例假设后继续。不要将游戏 UI 默认生成成生产力仪表盘。

## 逐元素选路线

| 元素或要求 | 优先路线 |
| --- | --- |
| 必须保留定稿像素 | 直接裁切可用的矩形区域，或在原图上应用已有且已核验的蒙版。检查烘焙内容、边缘和遮挡。精确保留的范围以实际原像素为准。 |
| 图标、异形皮肤等，需要从现有效果图提取 | 用 当前路由的图像工具 提取。仅在路由支持批提时，位置分散、互不重叠的元素可在同画布原位批提，再按区域拆。复杂边框、相邻或遮挡的元素，以及批提中漂移、粘连或丢失的小件，改用单目标或单裁片编辑。 |
| 用户允许按现有风格新绘 | 可一次生成有足够间距的多元素透明图，再按实际区域与元素清单核对拆分。等尺寸按钮、页签等优先小批验证，并按 [槽位测量与回贴](slot-placement.md) 验收。 |
| 已有真实 alpha 的素材表 | 直接按核对后的区域拆分和命名。 |
| 规范文字与纯色几何 | 用可编辑的 text、rect、ellipse 或 line 表达。渐变、复杂皮肤、纹理、图标和装饰可保留为图片层。 |

在 manifest 的 notes 和报告中记录素材来源。模型提取、换底编辑、遮挡补全和去字补纹理均属于生成式重建。即使随后用确定性的色度键控去底，主体像素和半透明边缘也可能变化。原像素裁片仍可能带有烘焙背景或文字。文字层记录字体替代，美术字位图标注其可编辑范围。

## 经济的调用策略

1. 先保存完整的游戏 UI 效果图，然后视觉分析并测量真实尺寸。
2. 从定稿批提时要求模型维持原位置和比例。新绘透明素材表时，先确认同一张表上的元素样式相容，再给每个对象留出足够间距和可核对的区域。
3. 背景、复杂大面板、装饰框应按独立目标分别编辑。面板底板移除文字、图标和按钮，补全空白底纹；装饰框保留外观但内部真实透明。不要把一个带全部内容的截图作为“底板”再叠加提取图标，否则隐藏图标仍会看到原来的图标。
4. 请求真实 alpha。返回后实测尺寸、位置和边缘。透明素材表的背景应有 alpha=0，主体应有有效的非零 alpha。阴影与光效可以完全由半透明像素构成。切片脚本的 alpha 检查只做基础筛查，仍需目视核验透明背景和夹带内容。单张返回的几何或边缘异常时，按实际偏差修订对应元素。
5. 用 scripts/split_assets.py 按 主会话 识别的区域裁出透明 sprite，并生成全画布图层。该脚本不检测语义、不调用模型，区域由 主会话 视觉规划。不能宣传成独立于 主会话 的自动识别引擎。
6. 最后组装背景→面板→装饰→图标→文字。用图层开关确认元素能真正消失；检查透明孔洞、发光边缘、阴影归属、原背景残留及内容重复。

## 提取提示词骨架

`This is a GAME UI asset extraction edit, not a redesign. Input image 1 is the exact source. Keep ONLY [specific named assets] on the SAME full canvas at the SAME positions and scales. Preserve their original painted materials, silhouettes, gold filigree, texture, highlights and glow. Remove the scene, panel plates, text, slots and every other asset. Output real RGBA alpha transparency around and between the assets, including holes. No checkerboard, no colored matte, no white background. Do not rearrange into a new atlas or simplify into flat web UI.`

面板：`Keep only the main ornate panel including its border and interior texture. Remove all text, icons, slot cards, buttons and their shadows; reconstruct the now-empty interior. Keep the panel silhouette, exact canvas placement and art style. Everything outside the panel must have real alpha transparency.`

## split_assets 输入

```json
{"regions":[{"id":"sword","name":"道具 / 长剑","box":[300,400,510,650]}]}
```

`id` 使用唯一的英文字母、数字、连字符或下划线。`box` 使用源图像素，顺序为左、上、右、下，右和下不含。为有效软边预留透明边距，默认区域互不交叉。运行 `python scripts/split_assets.py extracted.png regions.json --out new-folder`。

- `sprites/` 保存区域裁片，可能含透明边距。
- `trim/` 保存按非零 alpha 外接框紧裁的素材，适合放进原型。浅色发光和半透明描边算入轮廓。若杂点明显撑大裁片，检查来源并调整提取或裁切区域。主体和光效需分别对齐时，单独规划对应图层。
- `full/` 保存按画布尺寸放置的透明层，用于整图叠放。可将 `layers.json` 并入 pack_layers 所需的 manifest。合并时把素材路径改为相对于最终 manifest 的路径。
- `sprites.json` 的 `content_bbox` 相对于导出的 `sprites/` 裁片，`canvas_bbox` 相对于放置后的整画布。两者均为可见像素外接框，右和下不含。原型可读取 `trim_src`，或用这两套坐标准确放置可见轮廓。

包围其他元素的边框可额外提供 `exclude_boxes`（源画布坐标），从其矩形区域排除内部元素，形成带孔的图层。涉及排除区域时，外包矩形可重叠。脚本检查明显可见像素是否重复归属，低透明边缘和排除框仍需目视核对，避免切断雕花、光效或阴影。

需要按目标槽位等比放置时，使用 [槽位测量与回贴](slot-placement.md) 中的 `--slots`。已有方案可继续使用 `target_box`，它将整个区域裁片映射到给定尺寸。先核实区域比例相容再使用，并查验输出报告的重采样记录。

本技能保持通用，不预设固定题材或画风；用户未指定风格时先确认目标风格，若要求沿用特定项目美术规范则按需读取对应独立风格技能。

## 交付

至少包含原始效果图、独立 PNG、图层清单、组合 SVG/ORA 与可操作预览。明确哪些只是矩形裁片，哪些是生成式重建。PNG 适合后续导入游戏引擎；当前输出并不包含经过验证的 Unity/Godot/Unreal 导入设置、九宫格切片参数、点击热区或动画状态。若用户需要九宫格，应另外标注安全边距并用缩放实测，不从文件名推断已完成。

不能声称任意复杂游戏 UI 能一次完美拆层；重叠、透明特效、烘焙文字和重复纹理最需要检查。输出是可编辑美术工作流原型，不是恢复原 PSD。
