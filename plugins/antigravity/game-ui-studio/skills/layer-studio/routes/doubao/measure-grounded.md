# 视觉测量 → grounded 同步绘制 → 脚本拆

默认前置路线：**先测量再下点**。适用于"按效果图尺寸/样式新绘多元素"（风格级）；像素级一致仍走提取路线。

## 1 视觉测量（强制前置）

- Read 效果图；Pillow 实测画布宽高（不信任请求尺寸）。
- 逐元素给 bbox：视觉定位 + 裁片 Read 复核；规则网格（槽位/并列控件）可由网格推断中心与尺寸。
- 产出 `slots.json`：`[{"id","name","box":[x0,y0,x1,y1],"style":"<样式描述>","anchor":"center","align":"fit"}]`；box 为画布像素、右/下不含；anchor∈center/top-left/top-center/bottom-center/left-center/right-center；align∈fit(保持宽高比内接)/exact(按测得尺寸)；记录测量置信与不确定项。
- 样式描述从效果图提炼（材质/描边/厚度/配色），供同步绘制提示词沿用。

## 2 换算 grounding

- 中心X=(x0+x1)/2/W*1000；中心Y=(y0+y1)/2/H*1000；宽=(x1-x0)/W*1000；高=(y1-y0)/H*1000。
- **point 反算至像素后宽高比必须等于槽位宽高比**；等尺寸集合给相同宽高并加"必须等宽等高"硬表述；尺寸敏感/等尺寸硬控件 ≤2 对象/请求。
- 多元素同画布：一次 image_gen 请求内逐对象 `<point>中心X 中心Y 宽 高</point>`，标签数=对象数，不省略。

## 3 同画布同步绘制（透明优先 / 纯色兜底）

- 首选 `image_gen transparent:true` + grounding + 样式描述 → 真透明表；提示词写明"透明背景生成"。
- 返回验 alpha extrema(0,255) 与透明/半透比例；假透明或能力缺失 → 兜底：同 grounding 改纯绿 #00FF00（主体含绿换品红 #FF00FF）重生成，或对已有图 `image_edit` 换纯色底。
- 保存完整提示词与 grounding；单请求只提交一次。

## 4 脚本拆 + 归一

- 真 alpha 表 → `sheet_split`（连通域）/ `split_assets`（按返回图实测区域）；纯色底 → `chroma_key`/`asset_post` 键控+紧裁。
- 归一到 slots 测得尺寸（显式重采样并记录）；等尺寸互差/宽高比超 5% 触发决策门（重生成≤2 或换提取/SVG），不靠拉伸掩盖。

## 5 回贴锚点与对齐（强制）

- 回贴前按 slots 的 anchor/align 计算偏移，不得默认左上角硬贴（cx/cy 为 box 中心，w/h 为归一后素材尺寸）：
  - center：(cx−w/2, cy−h/2)；top-left：(x0,y0)；top-center：(cx−w/2, y0)；bottom-center：(cx−w/2, y1−h)；left-center：(x0, cy−h/2)；right-center：(x1−w, cy−h/2)。
  - align=fit：保持宽高比内接 box（默认，图标/皮肤居中）；另选 target_box 代替槽位：拉伸填满 box（仅确认比例等价或槽位即目标比例时）；exact：按测得像素尺寸不缩放。
- 图标/道具默认 center+fit；立绘/挂件常用 bottom-center；标题/按钮文字用原生 text 基线对齐，不走图片回贴。
- split_assets 的 target_box 为 fill/stretch 语义（记录 resampled=true）；锚点回贴用 split_assets.py --slots，格式以 ../../references/slot-placement.md 为准。
- 每层记录 anchor、align、resampled_to 与目标 box；manifest notes 标注"测量→grounded 新绘（风格级）"+锚点/对齐/重采样；与提取件/原像素裁片区分。
- 验证：composite 对照基图核对锚点对齐（图标居中槽位、底框孔位对齐、按钮皮肤与文字基线居中），错锚即修订。

## 与提取路线的边界

- 本路线=按测量新绘，风格级（验收=微小差距），不保证像素级一致。
- 像素级一致仍走"原图裁片→纯色底→键控→原坐标回贴"。
- **裁切框必须含全部边缘纹饰/倒角/投影并留余量**：提取前用更宽对照裁片 Read 复核真实 bbox（ ornaments 常超出目测主体框）；框外像素在裁切步即永久丢失，`image_edit`/键控/紧裁都无法补回。发现断口=测量误差，重裁重提，而非改键控参数。
- `image_edit` 不承诺 alpha，故本路线透明仅靠 image_gen；提取的透明靠确定性键控。