# PPT 原图保存

本修改增加平台 PPT 窗口原图存档。图片使用 get_ppt_list 返回的 pptimgurl 下载，保留原始字节，另存截图编号、回放时间、尺寸和 SHA-256。接口未列出的页面无法由本功能补出，平台截图也可能含桌面或重复页。

## 单独导出已上过的课程

scripts/export_ppt_images.py 使用现有 WebVPN 登录和 PPT 接口，独立于语音转写、OCR 和大模型摘要，不要求大模型 API key。

配置原项目所用 StuId、UISPsw 和 UIS_TOTP_SECRET 环境变量后，可运行以下命令。

python scripts/export_ppt_images.py --course-id 37530 --output ppt-images

只导出指定回放时，增加 --sub-ids 参数并用英文逗号分隔回放编号。未知回放编号会报错，避免静默漏选。

输出按课程编号、回放编号建立目录。每节课包含原图、manifest.json 和 index.html。打开 index.html 可浏览原图。失败页面会记录在清单中并让独立导出命令返回失败状态，重跑会补下失败图片。已保存文件会检查校验和，文件损坏会重新下载。

## 随 OCR 流程保存

将 PPT_IMAGE_DIR 环境变量设置为目标目录，例如 ppt-images。PPTPipeline 会在 OCR 去重及垃圾页过滤之前保存接口列出的全部图片，优先复用内存中的已下载图片。保存操作不修改已有 OCR 状态或摘要筛选逻辑。存档错误会记录警告，原转写流程继续执行。

曾经已经处理完成而不再进入 PPTPipeline 的回放，使用独立导出命令补存。已有 OCR 文字本身不能还原原图。

## GitHub Actions

新增工作流 Export PPT Images，输入 course_id 和可选的 sub_ids。工作流沿用仓库已有 STUID、UISPSW、UIS_TOTP_SECRET Secrets，仅安装下载图片所需依赖。图片作为 Actions artifact 保存 7 天，失败时也尝试上传已取得的部分。下载压缩包后解压，再打开各课次的 index.html。

这是独立导出工作流，不运行 ASR、OCR 或大模型摘要。工作流文件需要部署到仓库后才能从 Actions 页面使用。

## 验证范围

本地测试验证了原始字节不变、重复截图保留、非图片响应拒绝、失败重试、损坏文件重下载、缓存复用、清单不保存鉴权 URL，以及目录编号校验。修改版尚未实际登录学校平台完成下载验证。
