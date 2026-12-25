# 豆包工作

## 按当前能力选择模型

先读宿主提供的 doubao-creative-design 与 references/model-adapters.md，对照实时工具参数、账户可用模型和推荐默认值。生成和编辑分别核对。用户明确指定的可用版本优先，其次选宿主推荐且满足本次参考图、尺寸、透明能力的版本。若有多个等价选项，优先最新稳定版。版本可选且宿主默认合适时省略 model_version，必填时只传工具实际列出的标识。无可靠枚举时查询宿主，禁止猜测版本号。记录请求与实际返回版本，未披露则标未知。

支持原位多元素透明编辑时，先以少量分离对象试提，核对数量、位置、轮廓、透明度，通过则按共用流程继续。仅支持透明新绘不代表编辑能保留 alpha。能力未知时先做小样。单个失败只降级相关对象。新版本能力变化时重新评估。

## 旧接口示例，仅在实时签名匹配时使用

- 文生图用 `image_gen`（request_list：prompt / width / height / image_name），支持 `transparent: true` 直接生成透明底新素材。图生图/编辑用 `image_edit`，参考图通过 `image_reference_url_list` 传 **URL**（最多 10 张）；本地图片必须先用 `FileBatchUpload` 上传换取 URL，生成结果返回的 URL 可直接作为下一轮参考图。
- `image_edit` 无 mask、seed、输出路径、PSD 参数，且**不承诺抠图/透明底能力**。局部编辑、元素提取必须保持原图宽高比（优先直接传原图实测宽高）。
- `image_name` 用中文、5 字以内、与内容一致。工具同步调用，每个请求只提交一次。额度耗尽、未登录或返回结果不明时按[共用规则](../../SKILL.md#来源不可用时)处理；确认原调用失败后才针对错误修订。
- 查看图片：URL 结果先下载再 `Read`（Windows 用 `curl.exe -L -o <本地路径> "<url>"`，Linux/macOS 用 `curl -L -o <本地路径> "<url>"`）；尺寸用 Pillow 实测，不信任请求尺寸等于返回尺寸。
- 脚本依赖本机 Python + Pillow；缺失时征得用户同意后仅安装 pillow。

## 按需降级

- 批提粘连或丢件时，改用单裁片编辑。无真实透明再用纯色底与键控，有残边才清理。
- 重绘尺寸不稳时按[测量与定位](measure-grounded.md)处理，仅在当前模型支持时使用 point。可分离的透明表可按连通域拆分，复杂对象用人工框。精度存疑时生成对比图。
- 以下经验仅适用于遇到相同限制的任务，旧模型的失败记录不限制新模型。槽位按[共用规范](../../references/slot-placement.md)回贴。

## 工作方式

**路线矩阵**（默认参数与死路清单见 [默认参数与死路清单](proven-pipeline.md)）：

| 元素性质 | 路线 |
|---|---|
| 尽量贴近定稿，编辑结果属重建（插画、美术字、复杂图标） | 原图单元素裁切 → image_edit 换纯色底 → asset_post → 原坐标回贴 |
| 风格一致即可的皮肤（按钮/底板/页签/名牌/印章） | image_gen transparent:true 一次性多元素表 → sheet_split |
| 按测量新绘多元素（风格级） | 视觉测量 slots → grounded 同画布同步绘制（transparent 优先/纯色兜底）→ 脚本拆 → 归一回贴（见 [measure-grounded](measure-grounded.md)） |
| 等尺寸硬布局控件（并列页签/按钮） | 单独 ≤2 对象请求；漂移触发门后走提取或 SVG |
| 外部已给真 alpha 素材表 | 直接 sheet_split / split_assets，免键控 |
| 规范文字、纯几何、简单渐变 | 原生 text / rect / line 层，不生图 |

**一次性透明表**：**先视觉测量**（slots.json，见 [measure-grounded](measure-grounded.md)）再换算 grounding；逐对象 `<point>中心X 中心Y 宽 高</point>`（0–1000）；**point 反算至像素后宽高比应与目标一致**；等尺寸集合给相同宽高并加"必须等宽等高"硬表述；尺寸敏感集合 ≤2 对象单独请求；模型对描金皮肤有切角偏好，纯圆角需显式"禁止切角/花边轮廓"。

**提取路线**：从原图按元素 bbox 单元素裁片上传编辑，本降级分支避免整幅批提；纯色底用绿 #00FF00，主体含绿换品红 #FF00FF；半透墨迹类主体（印章）接近品红时改用绿底；背景大面积纸面/册页不守坐标时，提取其 alpha 后确定性贴回原坐标。键控与残边清理用 asset_post 默认参数。

**修订与决策门**：质量修订 ≤2 轮且每轮针对实测差异写明修正。门触发条件：等尺寸互差 >5%、trim 宽高比偏离槽位 >5%、假 alpha、边缘残留不可清理。触发后重生成该子集或换路线；**不靠拉伸掩盖漂移**，确认比例等价后才显式重采样并记录。

**文本**：按用途重建原生可编辑文字并从底图移除烘焙文字；美术字可保留透明图片但标注不可编辑文字内容；记录不确定识别与替代字体。

**脚本**：`asset_post.py source.png out_trim.png [--resize W H] [--recolor R G B] [--tol] [--soft] [--thresh] [--key]`；`sheet_split.py sheet.png name1,name2 out_dir`（name 可用中文，内部自动映射 ASCII id）；`compare_assets.py pairs.json out.png`；`chroma_key.py source.png --out out.png [--color] [--tol] [--soft]`；`split_assets.py source.png regions.json --out dir`；`pack_layers.py manifest.json --out dir`。

## 验证方法

- **逐张实测**：尺寸、alpha extrema（须同时含 0 与非 255）、透明/半透比例；半透比例异常高=主体接近键色，结果不可信。
- **边缘**：黑、白底查看边缘；对照原图查主体漂移与背景残留；残边按默认参数清理后复查。
- **尺寸门**：等尺寸集合 trim 互差 ≤5%；trim 宽高比与目标槽位差 ≤5%；超出即触发决策门。
- **合成目视**：composite.png 对照基图核对位置、比例、遮挡、灰态、素材映射；**回贴锚点/对齐**核对（按 slots 记录的 anchor/align，图标居中槽位、底框孔位、按钮皮肤与文字基线），错锚即修订。
- **对照图**：compare_assets.py 逐元素评估差距级别（微小/可见），可见差距须修订或换路线。
- **预览实测**：通过 open-preview.cmd（Windows）或 python preview_server.py 打开项目预览，实际操作图层开关、位置、文字编辑、保存与还原；导出按钮未实测须注明。
- **水印**：检查右下角可见标识；处理按"边界约束"。
- **记录**：report.json 逐层 alpha；保留原图对照；记录误差与未验证项目；没有执行的检查不得声称通过。

## 边界约束

- image_edit 不承诺 alpha/抠图；仅去底走专用去背景技能 `byted-mediakit-image` 或确定性键控；**不要重试死路清单**（见 proven-pipeline）。
- 生成式重建 ≠ 无损分割；一次性透明表为风格级（验收标准=微小差距），像素级一致仅提取路线能保证；不得将近似结果说成准确提取。
- 模型尺寸/宽高比/位置服从度是软性的；以实测+决策门拦截，成本上限 ≤2 轮重生成或换路线。
- 水印：先检查产物右下角可见标识。若当前宿主提供「AI 生成水印设置」入口（豆包 App 为图片「…」菜单；付费可去全部可见水印，免费保留品牌水印，移动端暂不支持），优先引导用户关闭后重新导出；办公模式等宿主以实际提供的入口为准，无该入口时如实说明。不做事后修复式去水印；必须使用带水印素材时在报告标注受影响图层。
- SVG 原生可编辑仅 text/rect/ellipse/line，图片为嵌入位图层；ORA 全栅格，未实际打开目标软件不得声称兼容；HTML 不自动保存、不导出修改后 ORA。
- 不承诺 PSD、Figma 原生矢量、无人值守一键服务。
- 复杂遮挡可重建；无法可靠分离的对象合并图层并说明原因；全部失败保留矩形裁片，不交付假透明。

## 关联技能（按需链式调用）

- 风格依据：用户要求沿用某项目 UI 风格时先读对应项目风格 skill（如 `project-game-ui`）再生图。
- 下游原型：读 `interactive-prototype-studio` 交接素材目录与 manifest；优先 trim/ 紧裁素材或 sprites.json 的 content_bbox/canvas_bbox 防透明边距变形；full/ 全画布层仅整画布叠放；纯几何/简单渐变/规范文字走矢量层，复杂皮肤/纹理/图标/插画走图片层。
- 下游验收：读 `ui-reference-regression` 对照复核；本技能原始效果图可作其参考图。
- 链式调用前必须先读对方 SKILL.md；只调用当前任务需要的环节。