"""Standalone, printable reports with no network resources or executable content."""

from collections import Counter
from html import escape

from . import __version__
from .reports import check_cancelled, output, timestamp

LABELS = {
    "compare": ("文件夹核对报告", "Folder comparison"),
    "snapshot": ("文件清单报告", "File inventory"),
    "verify": ("清单复查报告", "Manifest verification"),
    "duplicates": ("重复文件报告", "Duplicate files"),
    "missing": ("缺失", "Missing"),
    "changed": ("内容不同", "Changed"),
    "extra": ("仅备份有", "Extra"),
    "same": ("一致", "Match"),
    "unverified": ("未验证", "Unchecked"),
    "recorded": ("已校验", "Hashed"),
    "duplicate": ("重复", "Duplicate"),
}

STYLE = """
*{box-sizing:border-box}body{margin:auto;background:#f5f8fa;color:#182b3c;
font:15px/1.5 system-ui,sans-serif;max-width:1080px;padding:4vw}
header{color:#00796d;font-weight:700}h1{margin:12px 0 6px;font-size:28px}
small,footer{color:#51687a}main{background:white;border:1px solid #dce5e9;
border-radius:14px;margin:20px 0;overflow:hidden}
details{padding:13px 16px;border-bottom:1px solid #e8eef1;overflow-wrap:anywhere}
summary{cursor:pointer}summary:hover{color:#00796d}b{display:inline-block;
padding:3px 8px;margin-right:8px;border-radius:6px;background:#e2f5ef;color:#00685e}
.missing{background:#ffeaed;color:#b2223b}.extra{background:#e6f0ff;color:#295db4}
.unverified,.duplicate{background:#f2eafc;color:#7041a6}
.changed{background:#fff0da;color:#995000}code{font-size:13px;white-space:pre-wrap}
p{margin:10px 0}.name{white-space:pre-wrap}footer{font-size:12px}
@media print{body{background:white;padding:0}details{break-inside:avoid}}
"""


def safe(value):
    return escape(str(value).encode("utf-8", "backslashreplace").decode("utf-8"))


def save_html(path, result, replace=False, *, cancel=None, rows=None, chinese=False):
    def tr(zh, en):
        return zh if chinese else en

    def title(key):
        return tr(*LABELS[key])

    records = result.rows if rows is None else rows
    filtered = rows is not None
    with output(path, result, replace, cancel=cancel) as stream:
        write = stream.write
        lang = "zh-CN" if chinese else "en"
        write(f'<!doctype html><html lang="{lang}"><meta charset="utf-8">')
        write('<meta name="viewport" content="width=device-width, initial-scale=1">')
        write(
            """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">"""
        )
        write(f"<title>CopyCheck · {title(result.mode)}</title><style>{STYLE}</style>")
        write(f"<header>CopyCheck {__version__} · SHA-256</header><h1>{title(result.mode)}</h1>")
        write(f"<small>{tr('导出时间', 'Exported')} {timestamp()} · ")
        write(tr("筛选结果", "Filtered rows") if filtered else tr("全部结果", "All results"))
        write(f" · {len(records):,} / {len(result.rows):,}</small>")
        counts = Counter()
        for row in records:
            check_cancelled(cancel)
            counts[row.status] += 1
        if counts:
            write(
                "<p>"
                + " ".join(
                    f'<b class="{status}">{title(status)} {count:,}</b>'
                    for status, count in counts.items()
                )
                + "</p>"
            )
        if result.mode == "duplicates":
            write(
                f"<p>{tr('整次扫描', 'Full scan')} · {len(result.groups):,} {tr('组', 'groups')} · "
            )
            write(f"{tr('重复内容', 'Repeated content')} {result.repeated_bytes:,} B · ")
            write(f"{tr('最小文件', 'Minimum size')} {result.min_bytes:,} B</p>")
            write(
                tr(
                    "重复字节数不代表可释放空间。",
                    "Repeated bytes do not estimate free disk space.",
                )
            )
        if result.source.ignore_system:
            write(f"<p>{tr('已排除常见系统杂项', 'Common system files excluded')}</p>")
        if result.exit_code == 2:
            write(f'<p><b class="unverified">{tr("本次核对不完整", "Incomplete check")}</b></p>')
        if records:
            write(
                f"<p>{tr('点击文件查看大小和校验值。', 'Expand a path for sizes and checksums.')}</p><main>"
            )
        else:
            write(f"<p>{tr('没有可列出的结果。', 'No rows to display.')}</p>")
        for row in records:
            check_cancelled(cancel)
            badge = title(row.status)
            if row.group:
                badge += f" #{row.group.number} · {len(row.group.paths)} {tr('份', 'copies')}"
            write(f'<details><summary><b class="{row.status}">{badge}</b>')
            write(f'<span class="name">{safe(row.path)}</span></summary>')
            left = {"verify": tr("校验清单", "Manifest"), "duplicates": tr("文件", "File")}.get(
                result.mode, tr("原文件", "Source")
            )
            for label, entry in ((left, row.left), (tr("备份", "Backup"), row.right)):
                if entry:
                    write(f"<p>{label}")
                    if entry.size is not None:
                        write(f" · {entry.size:,} B")
                    if entry.digest:
                        write(f"<br><code>{safe(entry.digest)}</code>")
                    if entry.error:
                        write(f"<br>{safe(entry.error)}")
                    write("</p>")
            if row.candidate:
                write(
                    f"<p>{tr('可能改名或移动', 'Possible move')} · {safe(row.candidate)} ({row.candidate_count})</p>"
                )
            write("</details>\n")
        if records:
            write("</main>")
        write(
            "<footer>"
            + tr(
                "本报告包含相对路径，请妥善保管。",
                "This report contains relative paths. Keep it private.",
            )
            + "</footer></html>\n"
        )
