#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
公众号排版美化助手 - 轻量 Markdown -> 微信友好 HTML 转换器（v1.1.0）
纯标准库实现，无第三方依赖。全部使用行内 style（微信会剥离 <head><style>）。

v1.1.0 新增：
  --theme      5 套配色主题（green/blue/orange/ink/gray）
  批量转换     一次传入多个文件 + --outdir
  --check      排版体检（字数/段落/最长段落/阅读时长/建议）
  --digest     自动提取摘要，供「公众号一键发布助手」的 --digest 使用
  --cta        文末引导块（默认关闭，需用户显式传入文案）
"""
import sys
import os
import re
import argparse

# ---------------- 主题 ----------------
THEMES = {
    "green":  {"accent": "#1aad19", "quote_bg": "#f6fdf8", "title": "经典绿"},
    "blue":   {"accent": "#185fa5", "quote_bg": "#f2f7fd", "title": "商务蓝"},
    "orange": {"accent": "#d85a30", "quote_bg": "#fdf4ef", "title": "暖橙"},
    "ink":    {"accent": "#2c2c2a", "quote_bg": "#f5f5f3", "title": "墨黑"},
    "gray":   {"accent": "#5f5e5a", "quote_bg": "#f7f7f6", "title": "浅灰极简"},
}
CODE_BG = "#f5f5f5"


def build_styles(theme="green"):
    t = THEMES.get(theme, THEMES["green"])
    a, qb = t["accent"], t["quote_bg"]
    return {
        "head": {
            1: "font-size:20px;font-weight:bold;color:#222;border-left:4px solid %s;padding-left:10px;margin:22px 0 12px;" % a,
            2: "font-size:18px;font-weight:bold;color:%s;margin:18px 0 10px;" % a,
            3: "font-size:16px;font-weight:bold;color:#333;margin:16px 0 8px;",
        },
        "p": "font-size:16px;line-height:1.8;letter-spacing:0.5px;color:#333;margin:0 0 14px;",
        "quote": "border-left:4px solid %s;background:%s;padding:10px 14px;color:#555;margin:0 0 14px;" % (a, qb),
        "li": "font-size:16px;line-height:1.8;color:#333;margin:0 0 6px;",
        "hr": "border:none;border-top:1px solid #e5e5e5;margin:18px 0;",
        "code": "background:%s;padding:2px 6px;border-radius:4px;font-family:Consolas,monospace;font-size:14px;color:#c7254e;" % CODE_BG,
        "pre": "background:%s;padding:12px 14px;border-radius:6px;font-family:Consolas,monospace;font-size:14px;color:#333;overflow-x:auto;margin:0 0 14px;" % CODE_BG,
        "ul": "padding-left:22px;margin:0 0 14px;",
        "ol": "padding-left:22px;margin:0 0 14px;",
        "cta": "font-size:14px;line-height:1.7;color:#8a8a8a;text-align:center;margin:18px 0 0;",
    }


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def inline(s, S):
    s = esc(s)
    s = re.sub(r"`([^`]+?)`", r'<code style="%s">\1</code>' % S["code"], s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*(.+?)\*", r"<em>\1</em>", s)
    return s


def convert(text, S):
    lines = text.split("\n")
    out = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i].rstrip()

        # 代码块
        if line.strip().startswith("```"):
            buf = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1  # 跳过结束 ```
            code = "\n".join(buf)
            out.append('<pre style="%s"><code>%s</code></pre>' % (S["pre"], esc(code)))
            continue

        # 空行
        if not line.strip():
            i += 1
            continue

        # 分割线
        if re.match(r"^-{3,}$", line.strip()):
            out.append('<hr style="%s">' % S["hr"])
            i += 1
            continue

        # 标题
        m = re.match(r"^(#{1,3})\s+(.*)$", line)
        if m:
            lvl = len(m.group(1))
            out.append('<h%d style="%s">%s</h%d>' % (lvl, S["head"][lvl], inline(m.group(2), S), lvl))
            i += 1
            continue

        # 引用
        if line.lstrip().startswith(">"):
            buf = []
            while i < n and lines[i].lstrip().startswith(">"):
                buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append('<section style="%s">%s</section>' % (S["quote"], inline(" ".join(buf), S)))
            continue

        # 无序列表
        if re.match(r"^\s*[-*]\s+", line):
            buf = []
            while i < n and re.match(r"^\s*[-*]\s+", lines[i]):
                buf.append(re.sub(r"^\s*[-*]\s+", "", lines[i]))
                i += 1
            items = "".join('<li style="%s">%s</li>' % (S["li"], inline(b, S)) for b in buf)
            out.append('<ul style="%s">%s</ul>' % (S["ul"], items))
            continue

        # 有序列表
        if re.match(r"^\s*\d+\.\s+", line):
            buf = []
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                buf.append(re.sub(r"^\s*\d+\.\s+", "", lines[i]))
                i += 1
            items = "".join('<li style="%s">%s</li>' % (S["li"], inline(b, S)) for b in buf)
            out.append('<ol style="%s">%s</ol>' % (S["ol"], items))
            continue

        # 普通段落（合并连续非空非特殊行）
        buf = [line]
        i += 1
        while (i < n and lines[i].strip()
               and not lines[i].lstrip().startswith(">")
               and not re.match(r"^(#{1,3})\s+", lines[i])
               and not re.match(r"^\s*[-*]\s+", lines[i])
               and not re.match(r"^\s*\d+\.\s+", lines[i])
               and not lines[i].strip().startswith("```")
               and not re.match(r"^-{3,}$", lines[i].strip())):
            buf.append(lines[i])
            i += 1
        out.append('<p style="%s">%s</p>' % (S["p"], inline(" ".join(buf), S)))
    return "\n".join(out)


# ---------------- 排版体检 ----------------
def strip_tags(html):
    return re.sub(r"<[^>]+>", "", html)


def check(text, body):
    plain = strip_tags(body)
    cn = len(re.findall(r"[\u4e00-\u9fa5]", plain))
    total = len(re.sub(r"\s", "", plain))
    paras = [p for p in re.findall(r"<p style[^>]*>(.*?)</p>", body, re.S)]
    para_lens = [len(strip_tags(p)) for p in paras]
    longest = max(para_lens) if para_lens else 0
    heads = len(re.findall(r"<h[1-3] style", body))
    lis = len(re.findall(r"<li style", body))
    quotes = len(re.findall(r"<section style", body))
    minutes = max(1, round(total / 300)) if total else 0

    tips = []
    if longest > 120:
        tips.append("最长段落 %d 字（超过 120），建议拆成 2-3 段，手机阅读更舒服" % longest)
    if heads == 0:
        tips.append("全文没有小标题，建议每 300-500 字加一个 ## 二级标题")
    if lis == 0 and total > 400:
        tips.append("没有列表，涉及并列要点时建议改成 - 列表")
    if total < 300:
        tips.append("正文仅 %d 字，偏短；公众号图文建议 800 字以上" % total)
    if "![" not in text and "<img" not in body and total > 600:
        tips.append("全文无配图，建议每 400-600 字插一张图")
    if not tips:
        tips.append("结构良好，可直接发布")

    return {
        "总字数": total,
        "中文字数": cn,
        "段落数": len(para_lens),
        "最长段落字数": longest,
        "标题数": heads,
        "列表项数": lis,
        "引用块数": quotes,
        "预计阅读时长": "%d 分钟" % minutes,
        "建议": tips,
    }


def make_digest(body, n=80):
    m = re.search(r"<p style[^>]*>(.*?)</p>", body, re.S)
    if not m:
        return ""
    d = strip_tags(m.group(1)).strip()
    return d[:n] + ("…" if len(d) > n else "")


def wrap(body, title="公众号图文"):
    return ("<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>%s</title></head>\n<body style=\"padding:16px;max-width:680px;margin:0 auto;background:#fff;\">\n" % title
            + body + "\n</body>\n</html>")


def main():
    ap = argparse.ArgumentParser(description="轻量 Markdown -> 微信图文 HTML（v1.1.0，支持主题/批量/体检）")
    ap.add_argument("input", nargs="*", help="输入 .md / .txt 文件，可传多个批量转换")
    ap.add_argument("-t", "--text", help="直接传入文本")
    ap.add_argument("-o", "--output", help="输出 HTML 文件（单文件模式）")
    ap.add_argument("--outdir", help="批量模式输出目录")
    ap.add_argument("--body-only", action="store_true", help="只输出 <body> 内片段")
    ap.add_argument("--theme", default="green", help="配色主题：green/blue/orange/ink/gray（默认 green）")
    ap.add_argument("--list-themes", action="store_true", help="列出可用主题")
    ap.add_argument("--cta", help="文末引导文案（不传则不生成引导块）")
    ap.add_argument("--digest", nargs="?", const=80, type=int, metavar="N",
                    help="输出 N 字摘要（默认 80），可直接喂给发布助手的 --digest")
    ap.add_argument("--check", action="store_true", help="输出排版体检报告（不产出 HTML）")
    args = ap.parse_args()

    if args.list_themes:
        for k, v in THEMES.items():
            print("%-8s %s" % (k, v["title"]))
        return

    if args.theme not in THEMES:
        print("未知主题：%s；可用：%s" % (args.theme, "/".join(THEMES)), file=sys.stderr)
        sys.exit(2)

    S = build_styles(args.theme)

    # 收集输入源
    sources = []  # [(名称, 文本)]
    if args.text:
        sources.append(("stdin", args.text))
    elif args.input:
        for p in args.input:
            with open(p, "r", encoding="utf-8") as f:
                sources.append((p, f.read()))
    else:
        sources.append(("stdin", sys.stdin.read()))

    # 体检模式
    if args.check:
        for name, src in sources:
            body = convert(src, S)
            rep = check(src, body)
            print("=== 排版体检：%s ===" % name)
            for k, v in rep.items():
                if k == "建议":
                    print("  建议：")
                    for t in v:
                        print("    - %s" % t)
                else:
                    print("  %s：%s" % (k, v))
        return

    # 摘要模式
    if args.digest:
        for name, src in sources:
            print(make_digest(convert(src, S), args.digest))
        return

    # 转换模式
    for name, src in sources:
        body = convert(src, S)
        if args.cta:
            body += '\n<hr style="%s">\n<p style="%s">%s</p>' % (S["hr"], S["cta"], esc(args.cta))
        html = body if args.body_only else wrap(body)

        if args.outdir or len(sources) > 1:
            outdir = args.outdir or "."
            if not os.path.isdir(outdir):
                os.makedirs(outdir, exist_ok=True)
            base = os.path.splitext(os.path.basename(name))[0] or "article"
            path = os.path.join(outdir, base + ".html")
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
            print("已写出:", path)
        elif args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(html)
            print("已写出:", args.output)
        else:
            print(html)


if __name__ == "__main__":
    main()
