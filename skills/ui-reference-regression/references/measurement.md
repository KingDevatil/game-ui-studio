# 定量工具与规格

使用能导入 Pillow 和 NumPy 的 Python。命令中的脚本相对于技能根目录，图片、规格和输出放到项目可访问的工作目录。先保留未标注的原图。每轮使用新的输出目录，避免旧裁切混入。

```sh
python -X utf8 scripts/ref_compare.py grid --img ref.png --out grid.png --step 50
python -X utf8 scripts/ref_compare.py compare --ref ref.png --shot shot.png --spec spec.json --out run01
```

同一文件不能同时作为参考图和实测图。不同路径但文件内容完全一致时，检查报告中的 `evidence_warning`。自动分数只衡量画面，复核时须确认独立渲染的配置、版本和导出记录。缺证据记 UNVERIFIED，不得凭相同像素判通过。

网格支持 `--crop 100,50,400,300 --zoom 2`。规格始终使用原始参考图像素，左上角为原点。比较使用未叠网格的图片。无规格时仅生成全图对照，结论为 NO-SPEC。

## 回贴制作包、透明度与动态区域

先核对用户对具体预览及背景的确认。制作包项目用同一份记录进行网格与比较。示例为用户确认以白色为底的透明预览，在解包目录下运行并将脚本路径替换为实际位置。

```sh
python /path/to/ref_compare.py grid --img layout/preview.png --project-state project-state.json --background "#ffffff" --out grid.png
python /path/to/ref_compare.py compare --ref layout/preview.png --project-state project-state.json --background "#ffffff" --shot shot.png --spec spec.json --out run01
```

- 记录中的 screens 每项需要独立的 preview、manifest 相对路径、revision 和 sha256 摘要。确认后由 Agent 写入 baseline.status 为 confirmed、evidence 为实际回复依据、background 为合成色或 null。工具核对记录和输入内容，不能替用户授权。标准解包目录 layout/ 邻近的 project-state.json 会自动识别。多页工程自动识别 pages/页面ID/ 上方包根的记录，仍建议显式传入。每页清单相对路径 ../../assets/ 指向包内共享目录。共享图片或字体变化会阻止对应页面沿用旧基准，需按新版预览重新确认。普通散图无需传交接记录。
- 不透明图且无需合成时省略背景参数。任一输入含透明像素时须指定与实测一致的 #RRGGBB。工具先合成半透明像素，参考图全透明处没有颜色依据，排除像素比较。若实测为复杂背景，先取得同背景的完整预览并确认，不能用随意指定的纯色替代。
- 优先固定业务数据重现基准。仅对确实无法固定的区域在规格顶层写 `"exclude_boxes": [[x,y,w,h]]` 并记录理由。排除范围适用于对齐、差异热图、模板匹配及取色。整框无有效像素或取色跨越排除区时标记未核实。叠图、并排图保留完整画面，另查动态内容、遮挡、额外控件和状态联动。不可用排除框掩盖布局偏差。

## 可运行的规格示例

以下示例适用于至少 400×300 的参考图。按实际内容替换。

```json
{
  "layout": "内容居中，左右留白相等",
  "content_box": [0, 0, 400, 300],
  "tolerance": {"scale_pass": 0.06, "score_pass": 0.75, "search": 60},
  "elements": [
    {
      "name": "确认按钮",
      "box": [120, 220, 160, 48],
      "colors": [{"name": "底色", "at": [138, 244], "strict": true}],
      "note": "待确认状态，按钮可点击"
    },
    {
      "name": "数量",
      "box": [170, 130, 60, 30],
      "ignore_score": true,
      "colors": [{"name": "字色", "box": [170, 130, 60, 30]}],
      "note": "动态数字，人工核对基线与越界"
    }
  ]
}
```

- `box` 是整数 [x,y,宽,高]。元素默认必验，可用 `"required": false` 明确标为可选，不能把用户必验项改为可选。每个控件独立命名，重复项标明行列。量轮廓时保留少量稳定纹理或边缘，纯色内部无法定位边界。`layout`、`note`、字号、字体和业务条件由验收员核对。
- `colors` 里的 `at` 是绝对坐标，取邻近 3×3 均值。`box` 取距中位色最远的 12% 像素均值，仅作前景色估计。避开描边、渐变、透明边缘。未指定则没有自动色差检查。匹配不可靠时仍按对齐后参考原位采样，报告以「原位」和 `source: reference` 标记，几何保持待核实。原位严格色差超限会初判 FAIL，须先排除位移造成的取样偏差。取色框或点的邻域含画布补边时跳过该项并记录待核实。
- 元素可用 `search` 覆盖搜索半径。`ignore_score` 将动态项排除在全局锚点外，低置信度仍需人工定位。`strict_score` 使无可靠匹配或低于 score_warn 的候选初判 FAIL。勿对动态文字使用严格匹配。
- 默认按高度等比换算至参考画幅后比较绝对位置，等同 `--no-global`。同分辨率最可靠。可用 `--shot-crop x,y,w,h` 明确去除非内容区。`--fit width` 按宽等比换算。`--fit stretch` 只适合诊断，比例不同时必须核对原图。
- 仅在允许整体适配时追加一轮 `--adaptive --dx-range=-80,80`。先水平对齐再拟合等比缩放和平移，至少三个不同的可信中心且最大单轴跨度达到 max(16px, 参考短边 × 15%) 才估计缩放。`content_box` 仅限定对齐评分。非零 `--dx` 仅适用于 `--adaptive`，绝对位置模式拒绝手动偏移。保留首轮报告，不能用对齐消除真实居中错误。

## 默认初判

`tolerance` 只接受以下键与 `search`（默认 60 像素）。未知阈值键会报错。

| 检查 | PASS 范围 | WARN 边界 |
|---|---|---|
| 每轴位置 | max(4px, min(H × pos_h_pass, 对应边 × pos_el_pass))，默认 0.01、0.08 | max(10px, min(H × pos_h_warn, 对应边 × pos_el_warn))，默认 0.022、0.16 |
| 相对缩放绝对偏差 | scale_pass 0.06 | scale_warn 0.15 |
| 横纵缩放比偏离 1 的绝对值 | aspect_pass 0.03 | aspect_warn 0.07 |
| ΔE76 | deltaE_pass 12 | deltaE_warn 22 |
| 灰度相关系数 | score_pass 0.75 及以上 | score_warn 0.55 为重点复核线 |

H 是参考图高度。超出位置、缩放或变形的 WARN 边界初判 FAIL。色差超过 12 为 WARN，超过 22 时若取色点启用 strict 则初判 FAIL。可见状态错色、代码非预期拉伸等实际问题优先。相关系数低于 score_pass 时不采信候选几何，列 UNVERIFIED。完全相同的区域直接记录像素一致，只证明框内像素相同。小于 16px 的边只触发精度提示，不单独阻断通过。相关系数达到 score_pass 即可评估几何，仍须检查纹理、重复匹配和拟合退化。

模板以 2% 步长搜索约 ±20% 缩放并尝试单轴变化，属于离散估计。单轴形变搜索从参考尺寸和等比候选分别尝试最多 ±20% 的变化，更大形变可能只得到 UNVERIFIED。超出搜索范围、重复图案和字体渲染可能误配。实际轮廓、文字、交互、缺失元素及宽屏扩展区必须另查。

若按钮底板重绘或采用九切片、文字保持原比例，整框匹配可能跟随文字而误估底板宽度。分别在左右边缘量含背景的稳定角部，按两端外缘的坐标差核实宽度，另行检查文字基线与中心。不要凭整框的变形率判定合法延展失败。

## 如何读证据

- `report.md` 快速查看，`report.json` 保存阈值、候选、偏差和全屏待核实原因。退出码 0 表示自动 PASS/WARN，2 表示 FAIL 或参数错误，3 表示 UNVERIFIED/NO-SPEC。`required_pending` 统计含未验证事项的必验元素。仅有可选项待核实时，保留该项 UNVERIFIED，整体至少 WARN。真实 FAIL 和全屏待核实不因可选标记而豁免。先确认本次运行产生了有效报告。
- `overlay_50.png`、`side_by_side.png`、`diff_heat.png` 和 `annotated.png` 使用截图预处理后的坐标。另看原始截图中超出参考画布的部分。
- `crops/` 左右同坐标，可看偏移。`crops_matched/` 保留实际匹配尺寸，可看变形。`crops_normalized/` 将候选缩放到参考尺寸，只看内容。没有候选时回退到原位置。边缘外补黑，勿把补边认成实际 UI。

维护脚本后在技能目录执行 `python -B -X utf8 scripts/test_ref_compare.py`。
