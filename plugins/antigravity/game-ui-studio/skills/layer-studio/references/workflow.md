# 提示词与数据格式

## 分层生成提示词

背景：`Use the reference only for visual guidance. Generate a new complete clean background at the target canvas size, matching camera, lighting and colors. Exclude foreground objects, shadows cast by them and text. Do not reuse source pixels.`

主体：`Generate a new independent [subject] using the reference for style, scale and position only. Render contact shadows with partial alpha on a transparent RGBA canvas. Do not cut out or copy the source.`

透明失败时针对该输出明确修订；尺寸不一致时不要悄悄拉伸。只有确认比例和构图等价后才能显式重采样，且在 notes 记录。

## manifest.json

规整纯色文字可用一层均匀的纯色描边提高可读性。渐变填充、渐变描边、发光、立体字等效果必须生图。在 text 层设置 `stroke` 指定描边颜色。`stroke_width` 为向外扩展的像素宽度，默认为 1，设为 0 关闭描边。未指定颜色时不描边。

层按从底到顶排序。路径相对于 manifest 所在目录，不是 shell 当前目录。坐标使用画布像素；text 的 y 是文字基线。字体应填当前机器真实字体路径，导出 SVG 的字体在接收机器上可能替换。UI 还支持 rect、ellipse、line，见 [UI 拆层](ui-layers.md)。

```json
{
  "width": 1024,
  "height": 1024,
  "title": "产品海报",
  "notes": ["background: 生成返回 gen/plate.png", "subject: 生成返回 gen/subject.png，紧裁透明边距后回贴", "title: 规整纯色文字"],
  "layers": [
    {"id": "background", "name": "背景", "type": "image", "src": "background.png", "x": 0, "y": 0, "opacity": 1},
    {"id": "subject", "name": "主体与阴影", "type": "image", "src": "subject.png", "x": 0, "y": 0, "opacity": 1, "require_alpha": true},
    {"id": "title", "name": "标题", "type": "text", "text": "BLUE HOUR", "x": 100, "y": 170, "font_size": 72, "fill": "#20334b", "font_family": "Arial", "font_path": "C:/Windows/Fonts/arial.ttf"}
  ]
}
```

图像尺寸须与该层 source_size 一致，省略时默认为整画布。紧裁生成图填写实际宽高及裁片原点。x/y 表示图层偏移，scale 表示图层缩放倍率（默认 1，大于 0）。图层可使用 visible（默认 true）和 opacity（0–1）。文字仅支持单行，需多行时分成多个 text 图层。脚本复制图片和用于栅格化的字体，使 manifest 可重放。SVG 不嵌入字体。

`report.json` 记录 alpha 范围、输出尺寸和说明。`transparent_fraction` 统计所有 alpha 小于 255 的像素；`fully_transparent_fraction` 统计 alpha 为 0，`semi_transparent_fraction` 统计 0 与 255 之间的像素。`chroma_key.py`、`asset_post.py`、`sheet_split.py` 均与该三项口径保持一致（`asset_post.py` 顶层报告最终输出 PNG 的比例，并附阈值前后整画布统计）。打包时同时生成初始布局备份 `manifest-default.json`。在预览中点选画布图层后，侧栏会滚到该层参数。双击导出目录中的 `open-preview.cmd`（Windows）或 `open-preview.command`（macOS），或运行 `python preview_server.py` 打开本地预览。预览会读取同目录的 `manifest.json`，点「保存到当前配置」直接覆盖该文件，「还原默认配置」会把打包时的布局写回。Windows 项目预览的「打开项目目录」会在资源管理器中打开该导出目录。将本地预览入口作为可回写的项目预览交付。直接打开 `preview.html` 时，可点「另存布局参数」下载副本，并用「上传布局参数」把副本加载到项目预览。重打包从预览导出的 `manifest-edited.json` 时，如文件未放回原导出目录，可通过 `pack_layers.py --base-dir <原导出目录>` 解析相对素材与字体路径。用这些数据定位疑点，并在黑、白底上检查有效轮廓。ORA 打包包含 stack.xml、mergedimage.png、缩略图和真实逐层 PNG。PNG 合成及 ORA 中的文字是栅格化版本。SVG 保留 text。
