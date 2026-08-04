# -*- coding: utf-8 -*-
"""把兩份主要書面報告轉成與互動地圖同一套版面的 HTML,產出 web/report.html
與 web/validation.html。

markdown 原檔仍是唯一真相來源(GitHub 上直接可讀),本腳本只做呈現層:
套 `paper_template.html`、由 h2/h3 生目錄、把圖片段落包成 figure、
並把指到 progress_reports/ 的相對路徑改寫成 web/ 的相對路徑。
"""
from __future__ import annotations

import html
import re
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "progress_reports"
OUTDIR = ROOT / "web"
TEMPLATE = Path(__file__).with_name("paper_template.html")

PAGES = [
    {"src": DOCS / "CASE_STUDY.md", "out": "story.html", "page": "story",
     "eyebrow": "專案導讀 · 給第一次讀這份專案的人",
     "foot": "問題、判斷與限制的敘事版 · 原始 markdown 見 progress_reports/CASE_STUDY.md"},
    {"src": DOCS / "REPORT.md", "out": "report.html", "page": "report",
     "eyebrow": "GIS · 空間分析 · 選址最佳化",
     "foot": "Week 1–3 與 Phase 1 驗證全部成果 · 原始 markdown 見 progress_reports/REPORT.md"},
    {"src": DOCS / "P1_VALIDATION.md", "out": "validation.html", "page": "validation",
     "eyebrow": "Phase 1 · 外部效標與穩健性",
     "foot": "五個可證偽的檢定 · 原始 markdown 見 progress_reports/P1_VALIDATION.md"},
]

# markdown 內的相對路徑是相對於 progress_reports/,輸出在 web/ 要往上一層
LINK_REWRITE = {"P1_VALIDATION.md": "validation.html", "REPORT.md": "report.html",
                "CASE_STUDY.md": "story.html"}


def split_front(text: str) -> tuple[str, str, str]:
    """把 h1 標題與其後的引言區塊(> 開頭)抽出來,其餘為正文。"""
    lines = text.split("\n")
    first_h2 = next(i for i, ln in enumerate(lines) if ln.startswith("## "))
    front, body = lines[:first_h2], lines[first_h2:]
    title = next(ln[2:].strip() for ln in front if ln.startswith("# "))
    # 引言的每一行都是獨立敘述(不是為了寬度硬斷),各自成段
    lede = "\n\n".join(
        s for s in (re.sub(r"^>\s?", "", ln).strip() for ln in front
                    if ln.startswith(">")) if s)
    return title, lede, "\n".join(body)


BLOCK = re.compile(r"^(#{1,6} |[-*+] |\d+[.)] |\||>|-{3,}$|!\[|```|<)")
MARKER = re.compile(r"^[①-⑳・※]")


def _sep(prev: str, cur: str) -> str:
    """只有把兩個拉丁字詞接在一起時才需要空格,中文接點補空格會多出可見縫隙。"""
    a, b = prev[-1], cur[0]
    latin = a.isascii() and a.isalnum() and b.isascii() and b.isalnum()
    return " " if latin else ""


def unwrap(text: str) -> str:
    """把為了 markdown 可讀性而硬斷的行接回同一段。

    原檔每行約 80 字元,直接轉 HTML 會讓 760px 的欄位右緣參差不齊。接行時
    中文句尾不補空格(HTML 的換行本身會渲染成一個可見空格),其餘補空格。
    """
    out: list[str] = []
    fence = False
    for raw in text.split("\n"):
        line = raw.rstrip()
        if line.lstrip().startswith("```"):
            fence = not fence
            out.append(line)
            continue
        if fence:
            out.append(raw)
            continue
        prev = out[-1] if out else ""
        quoted = prev.startswith(">") and line.strip().startswith(">")
        cur = re.sub(r"^>\s?", "", line.strip()) if quoted else line.strip()
        cont = bool(prev.strip()) and cur and (quoted or not BLOCK.match(line))
        if cont and MARKER.match(cur):
            out[-1] = prev + "<br>"      # ①②… 是並列項,接成同一段但保留換行
            out.append(line)
        elif cont:
            out[-1] = prev + _sep(prev, cur) + cur
        else:
            out.append(line)
    return "\n".join(out)


def convert(md_text: str) -> str:
    return markdown.markdown(unwrap(md_text),
                             extensions=["tables", "fenced_code", "sane_lists"])


def rewrite_paths(doc: str) -> str:
    doc = doc.replace('src="figures/', 'src="../progress_reports/figures/')
    for src, dst in LINK_REWRITE.items():
        doc = doc.replace(f'href="{src}"', f'href="{dst}"')
    return doc


def add_anchors(doc: str) -> tuple[str, str]:
    """給 h2/h3 編號當 id,同時生出目錄。標題含中文,用序號比 slug 穩定。"""
    items: list[tuple[str, str, str]] = []

    def tag(m: re.Match) -> str:
        level, inner = m.group(1), m.group(2)
        sid = f"s{len(items)}"
        text = html.unescape(re.sub(r"<[^>]+>", "", inner)).strip()
        items.append((sid, text, level))
        return f'<h{level} id="{sid}">{inner}</h{level}>'

    doc = re.sub(r"<h([23])>(.*?)</h\1>", tag, doc, flags=re.S)
    toc = "\n".join(
        f'<a href="#{sid}"{" class=\"sub\"" if lv == "3" else ""}>{html.escape(t)}</a>'
        for sid, t, lv in items)
    return doc, toc


def wrap_figures(doc: str) -> str:
    """獨佔一段的圖片改成 figure,alt 當圖說。"""
    return re.sub(
        r'<p><img alt="([^"]*)" src="([^"]+)"\s*/?></p>',
        lambda m: f'<figure><img src="{m.group(2)}" alt="{m.group(1)}" loading="lazy">'
                  f'<figcaption>{m.group(1)}</figcaption></figure>',
        doc)


def wrap_tables(doc: str) -> str:
    """表格較寬,窄螢幕給它自己的橫向捲動容器,而不是撐破版面。"""
    return doc.replace("<table>", '<div class="tscroll"><table>') \
              .replace("</table>", "</table></div>")


def build(page: dict, template: str) -> Path:
    title, lede, body = split_front(page["src"].read_text(encoding="utf-8"))
    doc = wrap_tables(wrap_figures(rewrite_paths(convert(body))))
    doc, toc = add_anchors(doc)

    out = OUTDIR / page["out"]
    out.write_text(
        template.replace("__TITLE__", html.escape(title))
                .replace("__PAGE__", page["page"])
                .replace("__EYEBROW__", page["eyebrow"])
                .replace("__LEDE__", rewrite_paths(convert(lede)))
                .replace("__TOC__", toc)
                .replace("__BODY__", doc)
                .replace("__FOOTNOTE__", page["foot"]),
        encoding="utf-8")
    return out


def main() -> None:
    template = TEMPLATE.read_text(encoding="utf-8")
    OUTDIR.mkdir(parents=True, exist_ok=True)
    for page in PAGES:
        out = build(page, template)
        print(f"[written] {out}  {out.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
