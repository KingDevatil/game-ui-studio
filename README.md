# Game UI Studio · 游戏 UI 工作台

> [!IMPORTANT]
> **个人非商业使用免费 · 商用须事先书面授权 · 禁止未经授权出售或转载到其他技能平台**
>
> 适用于插件、Skill、提示词、工作流、脚本及维护工具。商业游戏开发、企业内部商业研发、付费外包和商业服务均需先获授权。即使免费，也不得擅自上架其他 Skill 市场、插件商店或提示词库。欢迎分享仓库链接、在 GitHub 正常 Fork 或提交改进。
>
> 版权人保留所有权利。KingDevatil 可就其拥有或获授权的内容，自行在第三方商业平台上架、销售，或另行授权平台分发。此类上架不扩大其他用户的许可范围。
>
> **禁止在 Claude 中使用项目内容。** 适用于 Claude.ai、Claude Code、Claude API，以及通过第三方工具让 Claude 模型处理项目内容的情形，个人非商业使用也受此限制。
>
> [中文许可全文](LICENSE.zh-CN.md) · [English license](LICENSE) · [申请商业或分发授权](https://github.com/KingDevatil/game-ui-studio/issues/new?template=permission.md)
>
> 申请请说明用途、组件、期限及是否需要上架。请勿公开敏感信息。申请、署名或赞助均不代表已获授权。

从一张参考图、一份设计案或一个已有原型开始，制作游戏 UI 素材、搭建可交互页面，再用实际运行截图对照验收。工作台支持 Codex 和 Antigravity。

| 你想做什么 | 从这里开始 |
| --- | --- |
| 从设计案一路做到可运行、可验收的原型 | [双端插件](#plugins) |
| 只拆素材、改交互或检查视觉差异 | [三项核心 Skill](#skills) |
| 首次安装、同步本机修改、拉取更新或回退 | [同步维护工具](#maintenance) |

<a id="install"></a>

## 安装

仓库是公开的。通过 **Code → Download ZIP** 下载，或运行下面的命令克隆，无需登录 GitHub。安装时可以只选需要的 Skill，也可以安装带完整工作流入口的插件。

```sh
git clone https://github.com/KingDevatil/game-ui-studio.git
```

### 手动安装

1. 下载并解压仓库，或使用上面的命令克隆。
2. 按你的宿主和用途复制目录。下表的 `~` 表示当前用户的主目录，Windows 下对应 `%USERPROFILE%`。

   | 安装内容 | 从仓库复制 | 复制到 |
   | --- | --- | --- |
   | Codex 独立 Skill | `skills/` 下所需的技能目录 | `~/.codex/skills/` |
   | Antigravity 独立 Skill | `skills/` 下所需的技能目录 | `~/.gemini/config/skills/` |
   | Codex 工作台插件 | `plugins/codex/game-ui-studio/` | `~/.codex/plugins/game-ui-studio/` |
   | Antigravity 工作台插件 | `plugins/antigravity/game-ui-studio/` | `~/.gemini/config/plugins/game-ui-studio/` |

3. 安装独立 Skill 时，完整复制所选目录，包括 `SKILL.md` 和其中的资源。以 `layer-studio` 为例，Codex 中的最终路径是 `~/.codex/skills/layer-studio/SKILL.md`。安装插件时，复制插件目录的全部内容，包括隐藏清单。遇到同名目录时，先备份再整目录替换，避免覆盖本地修改或残留旧入口（如升级旧版 Antigravity 手动安装时，请整目录替换或删除旧 `skills/game-ui-pipeline/`，不要直接合并覆盖）。
4. 新开宿主会话，检查能否找到所装技能。可输入「使用 `layer-studio`，先告诉我需要提供哪些素材」。安装插件后，可从 `game-ui-studio` 入口开始。

### 让智能体自动安装

把下面这段话发给具有终端和文件访问能力的智能体。可以把「三项核心 Skill」改成你需要的技能名，或改成「工作台插件」。

```text
请从 https://github.com/KingDevatil/game-ui-studio 为我当前使用的宿主安装三项核心 Skill。
先读取 README 的安装说明，识别当前宿主及其个人 Skill 目录。如果无法识别，请问我使用哪个宿主。
从公开仓库下载或克隆，完整复制 skills/ 下的 layer-studio、interactive-prototype-studio
和 ui-reference-regression。若我指定安装工作台插件，请改为复制当前宿主对应的完整插件目录。
只安装我指定的内容。遇到已有不同内容的同名目录时，请先征得我的同意并备份再替换。
请实际执行安装。完成后核对 SKILL.md 或插件清单的位置，列出安装结果和路径，并告诉我如何在新会话中调用。
```

<a id="plugins"></a>

## 双端插件

插件负责把制作过程串起来。它根据已有材料选择起点，把上一阶段确认的原图、素材坐标和页面状态带到下一阶段。已有定稿时可以直接拆层，已有原型时也可以直接验收。

| 宿主 | 插件目录 | 工作流入口 | 默认安装位置 |
| --- | --- | --- | --- |
| Codex | [game-ui-studio](plugins/codex/game-ui-studio) | [`game-ui-studio`](plugins/codex/game-ui-studio/skills/game-ui-studio/SKILL.md) | `~/.codex/plugins/game-ui-studio/` |
| Antigravity | [game-ui-studio](plugins/antigravity/game-ui-studio) | [`game-ui-studio`](plugins/antigravity/game-ui-studio/skills/game-ui-studio/SKILL.md) | `~/.gemini/config/plugins/game-ui-studio/` |

安装后新开宿主会话，选择对应的工作流入口，附上设计案、参考图或已有工程。两端插件都内置下方三项 Skill。若宿主同时显示插件内和独立安装的同名技能，跨阶段任务可直接从上表的工作流入口开始。

### 多页面共用一套素材

把各页当前 manifest 路径写进 [project.json](skills/layer-studio/references/shared-project.md)，无需逐页生成自包含工程。相同内容的 PNG 和字体只存一份，布局、缩放、显隐和状态逐页独立。

```sh
python skills/layer-studio/scripts/pack_layers.py project.json --out workspace
python workspace/preview_server.py
```

也可运行 workspace 里的 open-preview.command 或 open-preview.cmd。点击左侧缩略图或顶部下拉框切页。左栏顶部图标可折叠导航，收起后仍可点击页码。点「共享素材」查看引用和节省空间。替换素材会提示受影响页面。需要独立分层文件时再单独打包该页。多页预览使用本地服务，原来的单页 HTML 仍可直接打开。

### 已经在 Layer Studio 调整过布局

1. 在回贴预览顶部点 **导出原型制作包**。多页可选择当前页、勾选页或全部页面。ZIP 包含点击时的配置、干净预览、原始素材、字体和交接记录。无需先保存。仅保存配置不会刷新旧合成图。
2. 把 ZIP 交给 `interactive-prototype-studio`。Agent 校验版本、展示预览，集中确认最终视觉基准、页面关系、控件行为和允许模拟的范围。可回复“全部按推荐方案执行”，也可单独修改。
3. 原型继承已调整的布局。验收按页面和状态使用用户确认的新版预览，沿用已确认的背景。原版设计图只辅助理解。换版后仅重新确认受影响部分。

旧项目可用当前配置重新打包，无需再拆图。将下列输入路径替换为实际路径，输出到新目录。浏览器导出与本地重建的字体和采样可能不同，确认时以展示的实际图片为准。

```sh
python skills/layer-studio/scripts/pack_layers.py manifest-edited.json --base-dir original-export --out new-export --prototype
python skills/interactive-prototype-studio/scripts/check_handoff.py unpacked-directory
```

第一条命令生成 `new-export/prototype.zip`。解包后用第二条命令校验。详见[交接流程](skills/interactive-prototype-studio/references/handoff.md)与[透明图验收](skills/ui-reference-regression/references/measurement.md)。

### 示例：从商城定稿到验收

> 以附件中的商城首页为布局基准，保留画幅和商品卡位置。独立生成商品图、价格标签和购买按钮，制作可点击原型。点击商品打开详情，购买成功后同步刷新余额和库存，余额不足时给出提示。最后对照首页和余额不足弹窗的两张参考图验收，交付可运行文件、素材和差异报告。

这个例子中，拆层阶段将独立生成的素材放回参考图对应位置，原型阶段让商品卡和弹窗共用同一份余额与库存，验收阶段分别进入首页和余额不足状态截图。若只提供首页参考图，弹窗可以验证交互，视觉还原度需等对应参考图补齐后再判定。

<a id="skills"></a>

## 三项核心 Skill

三项技能均可单独作为入口。单独安装 Layer Studio 时，回贴验收还需要安装 UI Reference Regression，并准备 Pillow 和 NumPy。下面用同一个商城页面说明各阶段需要的材料和可交付的结果。

### 1. [layer-studio](skills/layer-studio/SKILL.md) · 素材制作与拆层

生图与改图按当前 Agent 的可用能力选择。其他办公或开发 Agent 可使用已配置的原生图像工具或插件（例如 Cindy Art）。额度耗尽时会先告知用户，确认后才更换来源。见[图像工具接入与回退](skills/layer-studio/routes/other-agents.md)。

原始参考图仅用于视觉参考、布局测量、生图引导和验收比对。禁止整图铺底、裁切拼贴、蒙版抠取、去底或以其他方式复用参考图像素作为素材。UI 素材必须通过生图获得，只有规整的纯色文本和纯色简易图形可用 SVG、CSS、Canvas 等代码绘制。艺术字体和任何渐变色必须生图。

仅可复用有生成来源记录的独立素材，或对生成素材表进行拆分、去底、紧裁和回贴。整页效果图即使由模型生成，一旦用作参考图也不能直接取材。来源不明时重新生成，生图受限时列出缺件并继续不依赖它的工作。Layer Studio 的单页与多页回贴均按 [UI Reference Regression](skills/ui-reference-regression/SKILL.md) 验收。

- **提供**　参考图或设计说明、需生成的元素和目标布局。
- **交付**　按需导出透明 PNG、裁切素材目录 `trim/`、坐标清单 `sprites.json`、分层 SVG、OpenRaster 文件和交互预览。SVG 中嵌入的位图仍为位图。
- **示例**　“参考商城定稿生成商品卡底板、折扣角标和无字购买按钮底图，在按钮上叠加独立可编辑的纯色常规文字。输出透明 PNG、槽位坐标和回贴比对报告。”

### 2. [interactive-prototype-studio](skills/interactive-prototype-studio/SKILL.md) · 交互原型

根据设计案、参考图或已有工程制作和修改可运行原型。优先继承回贴配置与已核验的生成素材，沿用上述素材来源限制。文字、点击区域与交互状态独立管理。

- **提供**　页面布局、可用素材、操作流程和状态变化规则。有现成原型时附上运行入口。
- **交付**　可运行的单文件或完整资源包、操作说明和实测范围。需要快速切换测试状态时，可加入 GM 测试面板。
- **示例**　“用独立生成的商品卡素材搭建商城。购买后首页和详情弹窗同时更新库存，关闭弹窗保留滚动位置。提供可切换余额不足和售罄状态的测试入口。”

### 3. [ui-reference-regression](skills/ui-reference-regression/SKILL.md) · 参考图视觉验收

首次回贴用指定定稿比对同页同状态的实际合成图。用户调整布局并确认新版预览后，用它验收后续交付版本和原型运行截图。检查元素错位、控件遗漏、比例变形、文字裁切和状态颜色，也可追踪共享组件改动对其他页面的影响。

- **提供**　布局参考图、可运行版本、目标画幅和进入待验状态的操作步骤。
- **交付**　运行截图、叠图或局部对照图、问题位置与复核结论，列出警告和未验证项。只要求审查时保留原代码。
- **示例**　“按参考图尺寸打开余额不足弹窗，核对按钮位置、提示文字换行和遮罩范围。只输出差异证据和结论，不修改原型。”

<a id="maintenance"></a>

## 同步维护工具

发布前运行 `python -B tools/check_plugins.py`，只读检查三个技能、工作流模板、清单和插件内链接。浏览器交接测试使用 `python -B tools/test_handoff.py` 和 `python -B tools/test_shared_project.py`（设置 RUN_BROWSER_TESTS=1 运行多页浏览器测试），需要 Pillow、NumPy 和 Node Playwright，可通过 BROWSER_PATH 指向本机 Chromium 系浏览器。

用 [game-ui-studio-sync](tools/game-ui-studio-sync) 在一个窗口管理 Codex 和 Antigravity 的工作台插件与独立 Skill。可以先查看差异，再安装、更新或回退。

**第一次安装或想获取仓库最新版，选 `2 GitHub 更新`。改过仓库 `skills/` 或想从本地技能目录同步到工作台，选 `1 本地同步`。**

> [!WARNING]
> GitHub 更新会完整替换所选插件和同名独立技能目录，包括本机改动。需要保留的文件请先另存。预览和执行会分别读取默认分支的最新提交。两种同步方式都不会向 GitHub 推送文件。

### 首次安装（Windows / macOS）

1. 先运行 `python --version`（Windows）或 `python3 --version`（macOS）确认可用的 Python 3.9+。macOS 系统自带的 `/usr/bin/python3` 关联 Xcode 或 Command Line Tools，若未安装请先按系统提示安装 Command Line Tools 或另行安装 Python 3.9+。公开仓库支持免登录下载和[手动安装](#install)。如果要按下文使用维护菜单的 **GitHub 更新**，请另装 GitHub CLI。该功能通过 `gh api` 下载归档，首次使用时可运行 `gh auth login` 完成 CLI 认证，普通 GitHub 账号即可。仅使用本地同步时可以跳过 GitHub CLI。
2. 在本仓库点 **Code → Download ZIP**，解压到方便长期保留的位置。也可以克隆仓库。
3. 进入 `tools/game-ui-studio-sync`：Windows 双击 **维护菜单.cmd**，macOS 双击 **维护菜单.command**。
   - **执行权限**：若提示无权限运行，在当前工具目录的终端执行 `chmod +x ./*.command`（在仓库根目录执行时用 `chmod +x tools/game-ui-studio-sync/*.command`）。
   - **Gatekeeper 拦截**：若 macOS 提示无法打开或来自未验证开发者，请前往 **系统设置 → 隐私与安全性** 放行（macOS Sequoia 及更新版本不再保证右键“打开”必然生效）。
   输入编号后按回车，`0` 返回上级，在主菜单输入 `0` 退出。
4. 依次选 **2 GitHub 更新 → 1 双端插件和各自三项技能 → 1 预览差异**。核对提交号、目标目录和文件变动。只装一端时，在选择更新范围时改选 **2 Codex** 或 **3 Antigravity**。
5. 预览结束后仍在操作菜单，输入 **2 执行更新**，确认范围后输入 `Y`。看到成功提示后，重新打开对应宿主的会话。
6. 回到主菜单，选 **4 工具与检查 → 1 查看版本、配置与离线包** 核对安装结果。想从桌面直接打开菜单，选 **4 → 3 创建桌面菜单快捷方式**。

**离线安装**　若已有完整仓库副本，工具默认已读取仓库 `skills/`（`settings.json` 中的相对路径 `"../../skills"`）。进入 **1 本地同步 → 1 双端插件和各自三项技能 → 1 预览差异**，核对后输入 **2 执行更新**，即可同步双端插件和双端三项独立技能。若要改用其他目录，可选 **1 → 6 切换本次来源**。

### 日常维护怎么选

下表的编号从主菜单开始。选好范围后，**1 预览差异**，**2 执行更新**。预览不会替换已安装的插件或技能。

| 想做什么 | 菜单路径 | 会更新哪些内容 |
| --- | --- | --- |
| 同步双端插件和各自三项技能 | 本地同步 `1 → 1` | 两端插件和两端各三项独立技能 |
| 只更新 Codex 一端 | 本地同步 `1 → 2` | Codex 插件和三项独立技能 |
| 只更新 Antigravity 一端 | 本地同步 `1 → 3` | Antigravity 插件和三项独立技能 |
| 只同步两端三项独立技能 | 本地同步 `1 → 4` | 两端各三项独立技能，插件不变 |
| 同步独立技能（Antigravity 全量） | 本地同步 `1 → 5` | Antigravity 全部非系统独立技能与 Codex 三项独立技能，插件不变 |
| 从仓库更新两端 | GitHub 更新 `2 → 1` | 两端插件和两端各三项独立技能 |
| 从仓库只更新一端 | GitHub 更新 `2 → 2` 或 `2 → 3` | 分别更新 Codex 或 Antigravity 的插件及三项独立技能 |
| 从仓库只更新三项独立技能 | GitHub 更新 `2 → 4` | 两端独立技能，插件不变 |

本地同步默认读取仓库 `skills/` 目录（`settings.json` 中的 `"../../skills"`，相对工具目录解析）。全量同步只扫描包含 `SKILL.md` 的非隐藏一级目录镜像到 Antigravity，Codex 端仍只同步三项核心技能，不会卸载目标端其他技能。插件始终只打包三项核心技能和工作流入口。

#### 查看结果、备份与回退

- **看执行结果**　命令在当前窗口实时输出。选 **5 查看本次执行记录** 可回看最近 10 次命令，每次最多 500 行。关闭菜单后记录清空。
- **撤销最近一批更新**　选 **3 备份与回退 → 2 预览回退**。核对后在同一子菜单选 **3 回退上次更新**，工具会再次预览，输入 `Y` 确认。若更新后目标又被修改，工具会停止回退，保护新改动。
- **检查工具**　选 **4 工具与检查 → 2 运行维护工具自测**。测试在隔离目录执行。选 **4 → 5** 可直接阅读详细说明。

默认保留最近 **1 批**可验证的完整备份。成功更新或回退后才会清理过期备份，预览、无变化或失败不会清理。即使保留多批，菜单也只回退最近一次更新。离线 ZIP 单独保留。

### 快捷方式与配置

| 双击工具目录中的文件（Windows `.cmd` / macOS `.command`） | 用途 |
| --- | --- |
| `维护菜单.cmd` / `维护菜单.command` | 打开完整菜单，适合先预览再操作 |
| `预览差异.cmd` / `一键更新.cmd`（macOS 对应 `.command`） | 预览 / 直接执行本地双端同步（双端插件与双端三项独立技能） |
| `预览GitHub更新.cmd` / `从GitHub更新.cmd`（macOS 对应 `.command`） | 预览 / 直接执行 GitHub 双端更新 |
| `全量同步独立Skill.cmd` / `全量同步独立Skill.command` | 同步独立技能（Antigravity 全部非系统技能，Codex 三项核心技能），不更新插件 |
| `回退上次更新.cmd` / `回退上次更新.command` | 预览上次变动并确认回退 |

桌面上的 **游戏 UI 工作台维护菜单** 打开菜单，**更新游戏 UI 工作台** 直接执行本地双端同步（默认从仓库 `skills/` 更新双端插件与各自三项独立技能）。可分别通过 **4 → 3** 和 **4 → 4** 创建。移动工具目录后请重新创建快捷方式。

临时换来源用 **1 → 6**（本地技能目录）或 **2 → 5**（可信 GitHub 仓库地址），返回主菜单后失效。长期修改请编辑 [settings.json](tools/game-ui-studio-sync/settings.json) 中的 `source`、`github` 或 `keep_backups`（正整数）。不要在地址或配置里填写令牌。

`~` 表示当前用户的主目录。备份位于 `~/Tools/game-ui-studio-sync/backups/`，离线包位于 `~/Tools/game-ui-studio-sync/dist/`。

**更新维护工具本身**　菜单中的 GitHub 更新只拉取插件和技能。若要升级菜单或脚本，请在干净的仓库副本中运行 `git pull --ff-only`，或重新下载并解压仓库。保留自定义配置，避免覆盖备份和离线包。

更多命令行参数、安装路径和校验方式见 [同步维护工具使用说明](tools/game-ui-studio-sync/使用说明.md)。
