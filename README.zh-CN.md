<p align="center"><img src="copycheck/logo.png" width="78" alt=""></p>

<h1 align="center">CopyCheck 文件备份核对工具</h1>

<p align="center">
  <a href="https://github.com/jianjiang998-lab/CopyCheck/releases/latest"><strong>下载桌面版</strong></a> ·
  <a href="README.md">English</a> ·
  <a href="#命令行">命令行</a>
</p>

把照片、视频或工作资料复制到新硬盘后，选中两边的文件夹，CopyCheck 会逐个读取文件，核对相对路径、大小和 SHA-256。即使大小相同，内容发生变化也能查出来。也可以只选一个文件夹，找出改名或分散在不同目录中的重复文件。全程在本机运行，无需联网、账号或 AI 模型。

![CopyCheck 的原文件夹和备份文件夹拖放区](assets/home-zh.png)

## 第一次使用

1. 在 [下载页](https://github.com/jianjiang998-lab/CopyCheck/releases/latest) 选择对应系统的压缩包，完整解压。Mac 通用包选择 `universal2`，苹果芯片 Mac 也可以选择体积更小的 `arm64`，解压后打开 `CopyCheck.app`。Windows x64 打开文件夹中的 `CopyCheck.exe`，Linux x64 在解压目录执行 `./CopyCheck/CopyCheck`。
2. 点击 **试用示例**。程序会临时创建两组文件并实际核对。双击 `Documents/Notes.txt`，可以看到两个同为 9 字节的文件有不同的校验值。再看 `Packing list.txt`，它在另一边换了位置。
3. 点击 **退出示例**，选择或拖入自己的两个文件夹。两边应选择对应的根目录，例如都选“照片”。先暂停同步和修改，确认云端占位文件已下载。
4. 点击 **开始核对**。可以按状态筛选、搜索路径、点击表头排序。双击一行查看校验值和文件位置。**导出 CSV** 会包含全部记录。

桌面包已包含运行环境。Windows 版没有发行者证书。也可以直接[从源码运行](#从源码运行)。

### Mac 首次打开

目前的 Mac 包使用临时签名，尚未经过 Apple 公证。建议从本仓库的 [Releases](https://github.com/jianjiang998-lab/CopyCheck/releases) 下载。

1. 在终端输入 `shasum -a 256`，再加一个空格，把下载的 ZIP 文件拖进终端，按回车。
2. 将结果与同一版本 `SHA256SUMS.txt` 中对应文件名的校验值逐字比较。校验值一致只能说明文件与发布记录相符，无法证明软件安全。
3. 如果校验不一致，或系统提示文件损坏、会危害电脑，请停止打开。如果只是无法验证开发者，且你信任来源，可以参考 [Apple 官方说明](https://support.apple.com/zh-cn/102445)。无需关闭系统安全保护。

## 怎样看结果

![按状态筛选和查看备份差异](assets/desktop-zh.png)

如果结果中既有一致的文件，也有需要检查的文件，点击 **待查看** 就能暂时隐藏一致项。按 `⌘ F`（Windows 和 Linux 使用 `Ctrl F`）搜索路径，按 `Esc` 清除筛选。选中一行按回车或点击行尾箭头打开详情。正在核对或导出时，`Esc` 会请求停止任务。

| 状态 | 含义 |
| --- | --- |
| 一致 | 两边的相对路径、字节数和 SHA-256 均相同。 |
| 缺失 | 备份中缺少这个路径。 |
| 内容不同 | 路径相同，但文件内容发生变化。 |
| 仅备份有 | 只有备份里有这个路径。 |
| 未验证 | 无法读取、扫描期间有变动，或遇到链接和特殊文件。双击查看具体原因，处理后再核对。 |

如果缺失文件和备份多出的文件内容一致，程序会标出“可能改名或移动”。两条记录都会保留。有多个候选时，在详情里可以选择任意候选并查看位置。CSV 会列出首个候选和总数。程序只读核对，补拷、改名和删除由你决定。

## 只导出要处理的文件

比如想补拷照片，先点 **缺失**，再从 **全部类型** 选择 **图片**。还可以输入一段文件夹名，点击表头排序。类型按扩展名识别，只影响显示和报告，不改变实际核对范围。

- **更多导出** 可以按当前顺序把筛选后的列表存为 CSV 或 HTML，也可以导出完整 HTML。用浏览器离线打开 HTML，展开一行即可查看大小和校验值。报告可能包含私人文件名和移动提示，分享前请检查。
- 扫描中可点击 **暂停**，保留当前窗口，稍后点击 **继续**。程序在下一个检查点暂停，等待磁盘响应时可能稍有延迟。暂停时也能停止任务。停止或退出后需重新扫描。

## 在单个文件夹里查重

![查重示例按文件内容分为四组](assets/duplicates-zh.png)

1. 选择 **查找重复**，拖入一个文件夹。也可以先点 **试用示例**。
2. 默认检查所有非空文件。只想整理大视频时，可把大小下限调到 100 MB，再点 **开始查重**。程序先按大小分组，只对可能重复的文件计算 SHA-256。名称和扩展名不同也能匹配。
3. 结果按每组的重复内容量从大到小排列。双击文件可查看同组的其他位置。只列出重复项和未验证项，程序不会移动或删除文件。

同组文件按保留一份计算。例如，三份内容相同的 10 MB 文件会计为 20 MB 重复内容。能识别为同一个文件的硬链接只计一次。受压缩、共享存储块等影响，重复内容量不等于实际可释放空间。部分副本可能是有意保留的备份。查重不会生成完整清单。

## 拔掉原硬盘后再复查

对比完成后点击 **保存原文件清单**，也可单独用 **创建清单** 扫描原文件夹。把 JSON 文件保存在本次核对范围之外，最好另存一份到其他设备。以后选择 **按清单复查**，导入 JSON 并选择当前备份目录即可。

清单记录的是原文件夹的状态，即使两边存在差异也以原文件为准。原文件夹为空或包含未验证项目时，不能生成完整清单。清单保存相对路径、大小、校验值、忽略设置和创建时间。它可以检测意外编辑，不能证明文件来源或恢复文件内容。文件名涉及个人信息时，请妥善保管清单和报告。

## 核对范围

- 对比文件夹时，如果原件和备份通过硬链接共享同一个文件，修改其中一边也会影响另一边。程序会将这类文件标为“未验证”。清单只保存内容校验信息，按清单复查时无法判断两边是否共享文件。
- 核对与创建清单默认包括隐藏文件和空文件。勾选 **忽略系统杂项** 后，仅跳过 `.DS_Store`、`Thumbs.db` 和 `desktop.ini`，忽略名称大小写。按清单复查时沿用原设置。
- 相对路径区分大小写。不同文件系统的 Unicode 表示差异可能产生一对缺失和新增记录。核对范围不含空目录、权限、修改时间、资源分支、扩展属性和备用数据流。
- 每次读取 1 MiB 数据。索引占用的内存随文件数增长。扫描时检查文件身份、大小和时间，汇总后再核对一次文件信息，发现变化会标为“未验证”。如果最后复查时目录发生变化，会再检查一次。扫描无法冻结整个文件系统。核对期间如果有人写入，建议停止写入后再跑一次。
- 报告和清单须保存在扫描目录外。大文件导出会在后台运行。如果在写入完成前停止导出，原报告会保留。CSV 使用带 BOM 的 UTF-8 编码，可能被表格程序解释为公式的单元格会添加单引号。后续复查使用 JSON。
- 删除原件前，请确认所有差异、未验证项和忽略规则，并试着从备份恢复重要文件。

## 命令行

在源码根目录使用 Python 3.11 或更高版本。命令行只依赖标准库。请为每次导出选择新的文件名。

```sh
python -m copycheck compare "/原盘/照片" "/备份盘/照片" --csv review.csv
python -m copycheck snapshot "/原盘/照片" --manifest photos.json
python -m copycheck verify photos.json "/备份盘/照片" --review-only --html changes.html
python -m copycheck duplicates "/下载" --min-bytes 1000000 --csv copies.csv --html copies.html
```

所有模式都支持 `--csv`、`--html` 和仅打印汇总的 `--quiet`。`compare` 和 `verify` 的 `--review-only` 会从两种报告中排除一致项，`compare --manifest` 仍会保存完整的原文件清单。`compare`、`snapshot` 和 `duplicates` 都支持 `--ignore-system`。查重的 `--min-bytes` 是包含边界的正整数字节数，默认值为 1。

退出码 `0` 表示完全一致、清单创建成功或未发现重复，`1` 表示发现差异或重复，`2` 表示核对不完整、输入无效或导出失败，`130` 表示用户中断。命令行拒绝覆盖已有文件。

## 从源码运行

### 在 Mac 或 Linux 上开发

建议使用 Python 3.11。在仓库根目录运行 `make` 可以查看命令。日常开发、测试和本机打包无需 Apple 开发者会员。只研究核对算法时，直接运行 `make test-core`，无需安装界面依赖。

```sh
make setup
make run
make test
make package
```

`make setup` 首次联网安装依赖，使用项目内的 `.venv`，可用 `make setup PYTHON=python3.11` 指定解释器。改完代码后，运行 `make run` 查看界面，关闭窗口后运行 `make test` 做完整测试和示例自检。只有需要生成桌面包时才用 `make package`。打包命令不会提交公证或发布文件。

想了解代码，可以从 **试用示例** 开始。先看 `copycheck/example.py` 生成了哪些文件，再看 `copycheck/engine.py` 怎样发现差异。修改核对逻辑时，在 `tests/test_engine.py` 里先用临时目录复现问题。界面和导出分别见 `copycheck/gui.py`、`copycheck/reports.py` 和 `copycheck/html_report.py`，界面测试在 `tests/test_gui.py`。

### 直接使用 Python

如未安装 Make，也可以使用 Python 3.11 或更高版本。Windows 将下面的 `source` 一行换成 `.venv\Scripts\activate`。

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
