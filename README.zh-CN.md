<p align="center"><img src="copycheck/logo.png" width="78" alt=""></p>

<h1 align="center">CopyCheck 文件备份核对工具</h1>

<p align="center">
  <a href="https://github.com/jianjiang998-lab/CopyCheck/releases/latest"><strong>下载桌面版</strong></a> ·
  <a href="README.md">English</a> ·
  <a href="#命令行">命令行</a>
</p>

把照片、视频或工作资料复制到新硬盘后，选中两边的文件夹，CopyCheck 会逐个读取文件，核对相对路径、大小和 SHA-256。即使大小相同，内容发生变化也能查出来。全程在本机运行，无需联网、账号或 AI 模型。

![CopyCheck 示例核对结果](assets/desktop-zh.png)

## 第一次使用

1. 在 [下载页](https://github.com/jianjiang998-lab/CopyCheck/releases/latest) 选择对应系统的压缩包，完整解压。Mac 通用包选择 `universal2`，苹果芯片 Mac 也可以选择体积更小的 `arm64`，解压后打开 `CopyCheck.app`。Windows x64 打开文件夹中的 `CopyCheck.exe`，Linux x64 在解压目录执行 `./CopyCheck/CopyCheck`。
2. 点击 **试用示例**。程序会临时创建两组文件并实际核对。双击 `Documents/Notes.txt`，可以看到两个同为 9 字节的文件有不同的校验值。再看 `Packing list.txt`，它在另一边换了位置。
3. 点击 **清空选择**，选择或拖入自己的两个文件夹。两边应选择对应的根目录，例如都选“照片”。先暂停同步和修改，确认云端占位文件已下载。
4. 点击 **开始核对**。可以按状态筛选、搜索路径、点击表头排序。双击一行查看校验值和文件位置。**导出 CSV** 会包含全部记录。

桌面包已包含运行环境。Mac 版使用本地临时签名，尚未经过 Apple 公证。Windows 版没有发行者证书。首次打开时系统可能提示确认。也可以按文末说明从源码运行。

## 怎样看结果

| 状态 | 含义 |
| --- | --- |
| 一致 | 两边的相对路径、字节数和 SHA-256 均相同。 |
| 缺失 | 备份中缺少这个路径。 |
| 内容不同 | 路径相同，但文件内容发生变化。 |
| 仅备份有 | 只有备份里有这个路径。 |
| 未验证 | 无法读取、扫描期间有变动，或遇到链接和特殊文件。双击查看具体原因，处理后再核对。 |

如果缺失文件和备份多出的文件内容一致，程序会标出“可能改名或移动”。两条记录都会保留。有多个候选时，在详情里可以选择任意候选并查看位置。CSV 会列出首个候选和总数。程序只读核对，补拷、改名和删除由你决定。

## 拔掉原硬盘后再复查

对比完成后点击 **保存原文件清单**，也可单独用 **创建清单** 扫描原文件夹。把 JSON 文件保存在本次核对范围之外，最好另存一份到其他设备。以后选择 **按清单复查**，导入 JSON 并选择当前备份目录即可。

清单记录的是原文件夹的状态，即使两边存在差异也以原文件为准。原文件夹为空或包含未验证项目时，不能生成完整清单。清单保存相对路径、大小、校验值、忽略设置和创建时间。它可以检测意外编辑，不能证明文件来源或恢复文件内容。文件名涉及个人信息时，请妥善保管清单和报告。

## 核对范围

- 对比文件夹时，如果原件和备份通过硬链接共享同一个文件，修改其中一边也会影响另一边。程序会将这类文件标为“未验证”。清单只保存内容校验信息，按清单复查时无法判断两边是否共享文件。
- 默认包括隐藏文件和空文件。勾选 **忽略系统杂项** 后，仅跳过 `.DS_Store`、`Thumbs.db` 和 `desktop.ini`，忽略名称大小写。按清单复查时沿用原设置。
- 相对路径区分大小写。不同文件系统的 Unicode 表示差异可能产生一对缺失和新增记录。核对范围不含空目录、权限、修改时间、资源分支、扩展属性和备用数据流。
- 每次读取 1 MiB 数据。索引占用的内存随文件数增长。扫描时检查文件身份、大小和时间，最后重新列出目录。如果最后复查时目录发生变化，会再检查一次。核对期间如果有人持续写入，建议停止写入后再跑一次。
- 报告和清单须保存在扫描目录外。大文件导出会在后台运行。如果在写入完成前停止导出，原报告会保留。CSV 使用带 BOM 的 UTF-8 编码，可能被表格程序解释为公式的单元格会添加单引号。后续复查使用 JSON。
- 删除原件前，请确认所有差异、未验证项和忽略规则，并试着从备份恢复重要文件。

## 命令行

在源码根目录使用 Python 3.11 或更高版本。命令行只依赖标准库。请为每次导出选择新的文件名。

```sh
python -m copycheck compare "/原盘/照片" "/备份盘/照片" --csv review.csv
python -m copycheck snapshot "/原盘/照片" --manifest photos.json
python -m copycheck verify photos.json "/备份盘/照片" --csv later.csv
```

`compare` 也支持 `--manifest`。`compare` 和 `snapshot` 可加 `--ignore-system`。`--quiet` 只显示汇总。退出码 `0` 表示完全一致或清单创建成功，`1` 表示发现差异，`2` 表示核对不完整、输入无效或导出失败，`130` 表示用户中断。命令行拒绝覆盖已有文件。

## 从源码运行

建议新建虚拟环境。Windows 使用 `.venv\Scripts\activate` 激活环境。

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install ".[desktop]"
python -m copycheck.gui
python -m unittest discover -s tests -v
```

如需打包，先运行 `python -m pip install ".[desktop,build]"`，再运行 `python build_desktop.py`。Mac 通用包需要 python.org 提供的 universal2 版 Python，打包命令为 `python build_desktop.py --universal2`。脚本会在当前系统构建桌面版，用打包后的程序跑一次示例自检，然后将压缩包写入 `dist/`。Linux 需要桌面环境和 Qt 使用的系统库。

欢迎在 [Issues](https://github.com/jianjiang998-lab/CopyCheck/issues) 提交系统版本、应用版本和能复现问题的虚构目录结构。请隐去个人文件名和清单内容。

[MIT 许可证](LICENSE) · [桌面版第三方组件](licenses/NOTICES.txt)
