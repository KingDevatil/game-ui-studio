# 多页面共享工程

多页、同页不同状态、共用弹窗均可作为项目中的独立条目。先盘点公共背景、控件、图标和字体，再处理页面独有素材。相同视觉元素尽量引用同一原始文件。已有可用素材时不要重复出图。用户只要单页或明确要求各自独立交付时保留单页方式。

## 输入和迁移

每页沿用 [manifest 格式](workflow.md)。每个页面的图层 ID 在页内唯一。新建下列 project.json，页面 ID 跨版本保持稳定，可用中文、字母、数字、下划线和短横线。manifest 相对索引文件，图层 src 和 font_path 相对各自的 manifest。绝对路径仅用于受信任的本机输入，不写入交接引用。

```json
{
  "title": "道具系统",
  "pages": [
    {"id":"bag", "page":"背包", "state":"默认", "manifest":"bag/manifest.json"},
    {"id":"bag-detail", "page":"背包", "state":"选中道具", "manifest":"detail/manifest.json"},
    {"id":"shop", "page":"商城", "state":"默认", "manifest":"shop/manifest.json"}
  ]
}
```

旧项目直接把每页当前配置列入索引，保留其相对素材路径。已导出的单页制作包可解包后引用各自的 layout/manifest.json。不要把旧合成图或已应用变换的 layers/ 当作原始素材。只在新目录构建，不改动旧工程。

- 仅将核验过生成来源的图片放入共享 assets/，参考图和验收裁片分开存放。回贴逐页执行主流程的 UI Reference Regression 验收。图片使用 PNG，保留实际像素尺寸，允许紧裁素材跨画幅复用。脚本写入 source_size。紧裁图片的 x、y 为裁片原点。由整画布改为紧裁图时按原变换补上裁切偏移乘以 scale，不能再套旧槽位。每个实例独立设置 x、y、scale、visible、opacity 和层序。
- 图片、字体各自按文件内容 SHA-256 去重，不依赖文件名。只合并完全相同的文件。透明边距、裁切位置或编码不同的图片不会自动合并。若仅位置不同，优先引用同一紧裁图，把位置写入图层。字体支持 TTF、OTF、TTC，交付前确认分发范围。
- 尺寸、状态、本地替代字体或版本不明时先核实。不要为了节省空间合并不同选中态、品质或分辨率的图片。

## 构建与编辑

在技能根目录运行，路径按实际项目替换。使用 Python 3.9+ 和 Pillow。

```sh
python scripts/pack_layers.py project.json --out workspace
python workspace/preview_server.py
```

共享工程仅保存一个 assets/、一份工程索引、统一预览工具，以及每页的 pages/页面ID/manifest.json 和初始配置。不要在页目录重复生成独立 HTML、SVG、ORA、整画布图层或制作包。用 open-preview.command（macOS）、open-preview.cmd（Windows）或上述服务启动，不能直接双击共享工程的 HTML。

- 点击左侧缩略图或顶部下拉框切换页面与状态。左栏顶部图标可收起或展开，折叠时可点击页码切换。桌面端同一标签页切页时记住折叠状态，窄屏默认收起。当前页高亮，橙点表示未保存的调整。缩略图按需渲染，不额外落盘。
- 切页保留当前标签页草稿，关闭前逐页保存。保存与还原只作用于当前页配置。调整后逐页检查比例、遮挡、隐藏层和文字。
- 「共享素材」显示实际引用页、实例次数和按原文件大小估算的去重节省量。替换前核对影响范围。确认后直接覆盖工程内的共享 PNG（需同尺寸）或字体，所有引用页同时变更，原输入文件不变。还原布局不会撤销素材替换。如果只改某个实例，应让它引用独立源文件后重建。素材替换后重新导出并确认受影响页面。
- 「导出原型制作包」支持当前页、勾选页和全部页面。优先一次导出全部所需页面。ZIP 仅含所选页面的索引、当前布局及干净预览、每个依赖一份、project-state.json。共享依赖的摘要出现在每个引用页的记录里。导出不代替确认。无需为各页再次生成独立 ZIP。

## 多页回贴实测图

首次回贴或有后续交付版本时，将待验工程的实际画布导出至工程外的新证据目录。浏览器操作过的页面从「导出原型制作包」取图，以免丢失未保存调整。若验收磁盘配置，可在技能根目录执行以下命令，路径替换为实际位置。

```sh
python scripts/pack_layers.py workspace/project.json --out evidence/run01/build --prototype
python -m zipfile -e evidence/run01/build/prototype.zip evidence/run01/actual
```

逐一按实际导出包的 project.json 核对页面与状态，用 `evidence/run01/actual/pages/<id>/preview.png` 作 `--shot`。不要覆盖基准包或写入原工程。基准为已确认制作包时，`--ref` 和 `--project-state` 都来自该基准包。新建基准当轮不得用同一配置自比。

## 按需生成交付物

在已保存的工程上，可用以下方式生成包含多页制作包的新版工程，或仅为某页生成自包含预览、分层 PNG、SVG 和 ORA。平时优先从预览直接导出，避免保留多份构建。

```sh
python scripts/pack_layers.py workspace/project.json --out rebuilt --prototype
python scripts/pack_layers.py workspace/pages/bag/manifest.json --out bag-standalone
```

命令行只读取保存到磁盘的版本。浏览器和 Pillow 的文字、采样可能不同。按用户确认的具体预览验收。对照上次同范围的解包目录，可在原型技能用 check_handoff.py 的 --previous 列出变化和依赖影响。
