# Codex 直接调用

所有请求和委派均须注明参考图仅作引导，目标素材须独立生成。不得直接裁取或仅移除参考图背景，去底、分割和紧裁只用于生成素材。回贴执行主流程的 UI Reference Regression 验收。

生图前读取可用的 imagegen 技能，按当前工具签名执行。先用 view_image 查看本地参考图。无参考时不传图片参数。用参考图引导生成或编辑已生成的素材时使用 referenced_image_paths，只有目标缺少本地路径时才用覆盖目标的最小 num_last_images_to_include，两者互斥。不要假定支持 mask、seed、指定输出路径或 PSD。

确认当前会话能调用内置 image_gen，再按任务提交。先按[来源不可用时的规则](../SKILL.md#来源不可用时)处理。额度耗尽先告知用户并等确认，确认后才使用[其他 Agent 与生图来源](other-agents.md)。仅作为备选探测且未登录的 Codex 可以直接跳过。若请求已在处理或结果不明，先跟踪原请求。调用内置 image_gen 时，背景使用 transparent_background=false，透明主体或素材表设为 true。每个独立输出一次请求。分散且互不遮挡的元素可同画布批量生成，漂移、粘连、丢件则改用单元素生成。透明失败先检查实际 alpha，再针对缺陷修订。保存返回原件到任务目录，使用 Pillow 复测。
