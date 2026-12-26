"""Desktop strings. CSV status codes and the manifest format are language-neutral."""

from PySide6.QtCore import QLocale

chinese = QLocale.system().language() == QLocale.Language.Chinese

TEXT = {
    "compare": ("对比文件夹", "Compare folders"),
    "snapshot": ("创建清单", "Create manifest"),
    "verify": ("按清单复查", "Verify manifest"),
    "start_compare": ("开始核对", "Compare"),
    "start_snapshot": ("扫描并保存", "Scan && save"),
    "start_verify": ("开始复查", "Verify"),
    "repeat": ("重新核对", "Run again"),
    "cancel": ("停止", "Stop"),
    "cancelling": ("正在停止…", "Stopping…"),
    "cancelled": ("已停止核对", "Check stopped"),
    "offline": ("离线运行", "Offline"),
    "help": ("使用帮助", "Help"),
    "ignore": ("忽略系统杂项", "Skip system files"),
    "ignore_tip": (
        "仅忽略 .DS_Store、Thumbs.db 和 desktop.ini",
        "Skip only .DS_Store, Thumbs.db and desktop.ini",
    ),
    "ignore_manifest": ("沿用清单中的忽略规则", "Use manifest exclusions"),
    "source": ("原文件夹", "Source folder"),
    "backup": ("备份文件夹", "Backup folder"),
    "reference": ("校验清单", "Manifest"),
    "pick_folder": ("点选或拖入文件夹", "Choose or drop a folder"),
    "pick_manifest": ("点选或拖入 JSON 清单", "Choose or drop a JSON file"),
    "swap": ("交换两个文件夹", "Swap folders"),
    "clear": ("清空选择", "Clear selection"),
    "exit_demo": ("退出示例", "Exit example"),
    "choose_folder": ("选择文件夹", "Choose folder"),
    "choose_json": ("选择清单", "Choose manifest"),
    "replace_path": ("重新选择", "Change selection"),
    "remove_path": ("移除{name}", "Remove {name}"),
    "drag_folder": ("将文件夹拖到这里", "Drag a folder here"),
    "drag_json": ("将 JSON 清单拖到这里", "Drag a JSON manifest here"),
    "review": ("待查看", "Review"),
    "ready_compare": ("两个文件夹已就绪", "Both folders are ready"),
    "ready_snapshot": ("可以创建清单了", "Ready to create a manifest"),
    "ready_verify": ("可以复查备份了", "Ready to check your backup"),
    "ready_hint": (
        "核对时请暂停编辑和同步，确保云端文件已下载。",
        "Pause edits and syncing. Make sure cloud files are downloaded.",
    ),
    "next_pick": ("请选择{item}", "Choose the {item}"),
    "local": ("仅在本机运行", "On this device only"),
    "all_csv": (
        "导出全部结果，包括当前筛选隐藏的文件",
        "Export all results, including hidden rows",
    ),
    "filter_empty": (
        "尝试其他关键词，或清除筛选条件。",
        "Try another search or clear the filters.",
    ),
    "no_rows": ("所选位置没有可列出的文件。", "No files were found in the selected locations."),
    "search_hint": ("搜索相对路径", "Search relative paths"),
    "demo": ("试用示例", "Try an example"),
    "demo_live": ("示例文件", "Example files"),
    "initial_compare": ("核对文件备份", "Check your backup"),
    "initial_snapshot": ("创建文件校验清单", "Create a file manifest"),
    "initial_verify": ("按清单复查备份", "Check against a saved manifest"),
    "guide_compare": (
        "选择两个文件夹，检查备份中缺失、多出或内容不同的文件。",
        "Choose two folders to find missing, extra or changed files.",
    ),
    "guide_snapshot": (
        "选择原文件夹，将每个文件的相对路径、大小和 SHA-256 保存为 JSON。",
        "Save relative paths, file sizes and SHA-256 checksums in a JSON file.",
    ),
    "list_step": ("列出文件", "List files"),
    "hash_step": ("计算校验值", "Calculate checksums"),
    "finish_step": ("复查与汇总", "Review and summarize"),
    "scan_hint": (
        "文件数量较多时，准备工作可能需要一点时间。",
        "Large folders can take a moment to prepare.",
    ),
    "guide_verify": (
        "选择 JSON 校验清单和当前的备份文件夹，原文件可以不在这台电脑上。",
        "Choose a JSON manifest and a backup folder. The original can be offline.",
    ),
    "no_writes": ("只读核对 · SHA-256", "Read-only · SHA-256"),
    "scan": ("正在列出文件", "Listing files"),
    "hash": ("正在核对内容", "Reading files"),
    "recheck": ("正在检查扫描期间的变化", "Checking for changes during the scan"),
    "manifest": ("正在读取清单", "Reading manifest"),
    "finish": ("正在整理结果", "Finalizing"),
    "all": ("全部", "All"),
    "same": ("一致", "Match"),
    "missing": ("缺失", "Missing"),
    "extra": ("仅备份有", "Extra"),
    "changed": ("内容不同", "Changed"),
    "unverified": ("未验证", "Unchecked"),
    "recorded": ("已校验", "Hashed"),
    "path": ("相对路径", "Relative path"),
    "status": ("状态", "Status"),
    "original_size": ("原文件大小", "Source size"),
    "reference_size": ("清单大小", "Saved size"),
    "backup_size": ("备份大小", "Backup size"),
    "search": ("搜索路径", "Search paths"),
    "none": ("没有符合条件的文件", "No files match this filter"),
    "empty": ("没有可核对的原文件", "No source files to verify"),
    "clear_filter": ("清除筛选", "Clear filters"),
    "match": ("所有文件均一致", "All files match"),
    "issues": ("{n} 项需要查看", "{n} items to review"),
    "one_issue": ("1 项需要查看", "1 item to review"),
    "saved_ready": ("原文件校验完成", "Ready to save manifest"),
    "time": ("{n} 条路径   ·   {s} 秒", "{n} paths   ·   {s} s"),
    "skipped": ("已忽略 {n} 个系统文件", "{n} system files skipped"),
    "csv": ("导出 CSV", "Export CSV"),
    "save": ("保存原文件清单", "Save manifest"),
    "saving": ("正在保存文件", "Saving file"),
    "save_stopped": ("已停止保存", "Save cancelled"),
    "saved": ("已保存至", "Saved to"),
    "details": ("文件详情", "File details"),
    "detail_hint": ("双击文件查看详情", "Double-click a file for details"),
    "locate": ("显示位置", "Show in folder"),
    "moved": ("可能改名或移动", "Possible rename or move"),
    "multiple": (
        "找到 {n} 个内容相同的文件，可从下方列表选择。",
        "Choose from {n} files with identical content.",
    ),
    "close": ("关闭", "Close"),
    "copy": ("复制详情", "Copy details"),
    "copied": ("已复制", "Copied"),
    "unknown": ("无法完成核对", "Could not complete the check"),
    "bad_save": ("无法保存文件", "Could not save file"),
    "folder_required": ("请选择可用的本地文件夹。", "Choose an accessible local folder."),
    "manifest_required": (
        "请选择 CopyCheck 导出的 JSON 清单。",
        "Choose a JSON manifest exported by CopyCheck.",
    ),
    "root_changed": (
        "扫描期间文件夹已被替换，请重新选择。",
        "The folder was replaced. Select it again.",
    ),
    "output_changed": (
        "保存期间目标文件已被其他程序修改，请换一个文件名。",
        "The destination changed while saving. Choose a new name.",
    ),
    "shared": (
        "备份与原文件指向同一个文件。修改任一硬链接会同时影响两边，请建立独立副本。",
        "A hard link shares the source file. Edits affect both folders. Make an independent copy.",
    ),
    "overlap": (
        "请选两个彼此独立的文件夹，避免选择同一目录或子目录。",
        "Choose separate folders. They must not be identical or nested.",
    ),
    "invalid": ("清单格式不正确，请重新选择 CopyCheck 清单。", "Invalid CopyCheck manifest."),
    "corrupt": (
        "清单自身的校验失败，文件可能已被修改或损坏。",
        "Manifest checksum failed. The file may have been edited or damaged.",
    ),
    "version": ("这个版本的清单无法识别。", "Unrecognized manifest version."),
    "unreadable_root": (
        "无法读取根目录，请检查磁盘连接和读取权限。",
        "Cannot read folder. Check the connection and permissions.",
    ),
    "outside": ("请把结果保存到本次核对的文件夹之外。", "Save outside both scanned folders."),
    "unsafe_output": ("请选择其他文件名或保存位置。", "Choose another name or destination."),
    "incomplete": (
        "原文件为空或有未验证项，无法生成完整清单。",
        "Source is empty or has unchecked items. A complete manifest is unavailable.",
    ),
    "unsupported_path": (
        "该文件名无法安全写入跨平台清单。",
        "This name is unsupported in a portable manifest.",
    ),
    "unstable": (
        "扫描期间发生变化，请停止编辑后再试。",
        "Changed during the scan. Stop editing and retry.",
    ),
    "link": ("链接或重解析点，已跳过。", "Skipped symbolic link or reparse point."),
    "special": ("特殊文件，已跳过。", "Skipped special file."),
    "blocked": ("无法检查上级文件夹。", "Parent folder could not be checked."),
    "read": ("读取失败", "Read failed"),
    "missing_tip": ("备份中找不到这个相对路径。", "This relative path is missing from the backup."),
    "extra_tip": ("只在备份中找到这个相对路径。", "This relative path exists only in the backup."),
    "changed_tip": (
        "路径相同，文件大小或 SHA-256 不同。",
        "The path matches but the size or SHA-256 differs.",
    ),
    "same_tip": (
        "相对路径、文件大小和 SHA-256 均一致。",
        "Relative path, size and SHA-256 all match.",
    ),
    "unverified_tip": (
        "未能确认独立备份，请检查下方原因。",
        "An independent copy could not be verified. See the reason below.",
    ),
    "recorded_tip": ("已读取文件并生成 SHA-256。", "File read and SHA-256 computed."),
    "help_body": (
        (
            "对比文件夹\n选择同一级别的原文件夹与备份文件夹。程序只读取文件，按相对路径区分大小写，逐字节读取并计算 SHA-256。遇到差异，双击结果可查看位置和校验值。\n\n"
            "创建清单与复查\n把原文件的清单保存在核对范围外。今后选择清单和备份即可复查。清单只包含文件信息，不能用来恢复文件。CSV 导出包含全部结果。\n\n"
            "核对范围\n包含隐藏文件。空目录、权限、扩展属性和时间戳不参与内容比较。跨目录共享的硬链接、符号链接、特殊文件及读取失败的项目会标记为未验证。核对期间请暂停编辑和同步，并确保云端文件已下载。\n\n"
            "同内容的改名提示只是线索。删除原件前，请先确认所有差异、未验证项和忽略规则，并试着从备份恢复重要文件。"
        ),
        (
            "Compare folders\nSelect matching folder roots. CopyCheck reads files locally and compares case-sensitive relative paths, sizes and SHA-256 checksums. Double-click a row to inspect it.\n\n"
            "Create and verify manifests\nSave a source manifest outside the scanned folders. Later, select it and your backup. A manifest stores file information only and cannot restore files. CSV exports include all rows.\n\n"
            "Scope\nHidden files are included. Empty folders, permissions, extended attributes and timestamps are excluded from comparison. Shared hard links, symbolic links, special files and read failures are marked unchecked. Pause edits and syncing and download cloud files first.\n\n"
            "Move hints are candidates. Before removing originals, review differences, unchecked items and exclusions, and try restoring important files."
        ),
    ),
}


def t(key, **values):
    return TEXT[key][0 if chinese else 1].format(**values)
