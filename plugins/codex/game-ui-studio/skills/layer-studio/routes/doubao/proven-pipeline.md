# 默认参数与死路清单

以下操作仅限生成素材。尺寸门仅作过程检查，回贴按主流程执行 UI Reference Regression。

## 键控与后处理默认值（asset_post.py）

- 键色：实测裁片角点 (3,3) 色显式传入；模型"纯色"底带噪，自动检测会失败。
- tol 60 / soft 90（必须 tol < soft）；随后 alpha < 140 置 0 去残边。
- 残色清理：品红主导像素（r > g+30 且 b > g+30）改色为邻近基色（取样主体边缘/纸面/框色）；绿底同理处理绿主导。
- 半透墨迹类主体（印章等）接近品红时改用绿底生成；印章内部透明是正确结果（透底）。
- 顺序：键控 → 阈值 → 改色 → 紧裁 → 均匀缩放到目标控件尺寸（--resize 作用于紧裁后内容）→ 原坐标回贴。
- 紧裁生成图须写 source_size 和 x/y，省略 source_size 时按整画布检查。

## 背景对齐

生成的大面积纸面或册页错位时，单独生成不含灯具等杂物的透明素材，按实测外接框等比回贴。

## 决策门阈值

- 等尺寸集合 trim 互差 ≤5%；trim 宽高比与目标槽位差 ≤5%。
- 超出 → 重生成该子集（≤2 轮）或改为逐个生成；不拉伸掩盖。
- 一次性透明表 grounding 宽高比 = 目标槽位宽高比；等尺寸集合 ≤2 对象单独请求加硬表述。

## 测量前置（新绘多元素）

- 新绘多元素必须先视觉测量产出 slots.json（box/宽高比/样式），grounding 宽高=测得槽位宽高（归一化）；未测量不得凭估坐标下点。
- 透明优先 image_gen transparent:true；假透明/缺失改纯色底兜底；拆后归一到 slots 并记录重采样。详见 [measure-grounded](measure-grounded.md)。
- 归一回贴按 slots 的 anchor/align 计算偏移（默认 center+fit），记录锚点/对齐/重采样；不得默认左上角硬贴或悄悄拉伸。

## 死路清单（不要重试）

1. image_edit 请求真 alpha：返回 RGB 假透明（黑底/棋盘格）。
2. 整幅多资产同画布生成 + region split：漂移/缩放/相邻粘连切边。
3. 小对象整幅单独生成：模型可能整体删空。
4. 紧裁图缺少 source_size 会被当作整画布素材。
5. chroma_key 不传 --color 自动检测噪纯色底：报 Border not dominant。
6. chroma_key CLI 用 -o：正确为 --out。
7. split_assets regions 用 x/y/w/h：正确为 {"regions":[{"id","name","box":[x0,y0,x1,y1]}]}；box 留透明边距，相邻区域边距不得重叠。
8. split_assets / pack_layers 输出目录非空：换新目录。