#!/usr/bin/env python3
"""
extract_seo_data.py — 从渲染后的HTML中提取SEO相关数据，输出JSON。

用法:
    python extract_seo_data.py <html_file>
    python extract_seo_data.py <html_file> --pretty  # 美化输出
    python extract_seo_data.py <html_file> -o out.json

输出结构见 SKILL.md "Step 2: 运行提取脚本" 一节。

依赖：beautifulsoup4 (pip install beautifulsoup4 --break-system-packages)
"""

import argparse
import json
import re
import sys
from pathlib import Path

try:
    from bs4 import BeautifulSoup, Comment
except ImportError:
    print(
        "ERROR: beautifulsoup4 未安装。请运行：pip install beautifulsoup4 --break-system-packages",
        file=sys.stderr,
    )
    sys.exit(1)


# -----------------------------
# 工具函数
# -----------------------------
def safe_get(tag, attr, default=None):
    if tag is None:
        return default
    return tag.get(attr, default)


def text_len(s):
    """返回字符长度（中文/英文都按1字符计算）"""
    return len(s) if s else 0


def visual_width(s):
    """估算视觉宽度（中文≈2，英文≈1），用于估算搜索结果截断"""
    if not s:
        return 0
    width = 0
    for ch in s:
        if ord(ch) > 127:
            width += 2
        else:
            width += 1
    return width


# -----------------------------
# 主提取逻辑
# -----------------------------
def extract_meta(soup):
    """提取所有meta/head层级的SEO元数据"""
    head = soup.head if soup.head else soup
    result = {
        "title": None,
        "title_length": 0,
        "title_visual_width": 0,
        "description": None,
        "description_length": 0,
        "description_visual_width": 0,
        "keywords": None,
        "robots": None,
        "viewport": None,
        "charset": None,
        "html_lang": safe_get(soup.html, "lang"),
        "canonical": None,
        "hreflang": [],  # [{lang, href}]
        "open_graph": {},  # og:*
        "twitter": {},  # twitter:*
        "favicon": [],
        "amp_html": None,
        "alternate_media": [],  # rel=alternate with media query (WEB→M站)
        "all_meta": [],  # 兜底：所有meta原始记录
    }

    # title
    if head.title and head.title.string:
        title = head.title.string.strip()
        result["title"] = title
        result["title_length"] = text_len(title)
        result["title_visual_width"] = visual_width(title)

    # 处理所有meta标签
    for m in head.find_all("meta"):
        name = (m.get("name") or "").lower()
        prop = (m.get("property") or "").lower()
        http_equiv = (m.get("http-equiv") or "").lower()
        content = m.get("content", "")
        charset = m.get("charset")

        if charset:
            result["charset"] = charset
        if http_equiv == "content-type" and "charset=" in content.lower():
            match = re.search(r"charset=([\w-]+)", content, re.IGNORECASE)
            if match:
                result["charset"] = match.group(1)

        if name == "description":
            result["description"] = content
            result["description_length"] = text_len(content)
            result["description_visual_width"] = visual_width(content)
        elif name == "keywords":
            result["keywords"] = content
        elif name == "robots":
            result["robots"] = content
        elif name == "viewport":
            result["viewport"] = content
        elif prop.startswith("og:"):
            result["open_graph"][prop] = content
        elif name.startswith("twitter:"):
            result["twitter"][name] = content

        result["all_meta"].append(
            {"name": name or None, "property": prop or None, "content": content}
        )

    # link 标签
    for link in head.find_all("link"):
        rel = link.get("rel") or []
        rel = [r.lower() for r in rel] if isinstance(rel, list) else [rel.lower()]
        href = link.get("href", "")
        hreflang = link.get("hreflang")
        media = link.get("media")
        link_type = link.get("type", "")

        if "canonical" in rel:
            result["canonical"] = href
        if "alternate" in rel:
            if hreflang:
                result["hreflang"].append({"lang": hreflang, "href": href})
            elif media:
                result["alternate_media"].append({"media": media, "href": href})
            elif link_type == "text/html" and "amphtml" not in rel:
                pass  # 其他alternate
        if "icon" in rel or "shortcut" in rel:
            result["favicon"].append({"rel": " ".join(rel), "href": href})
        if "amphtml" in rel:
            result["amp_html"] = href

    return result


def extract_structured_data(soup):
    """提取JSON-LD / Microdata / RDFa"""
    result = {
        "json_ld": [],  # [{raw, parsed, types, error}]
        "json_ld_count": 0,
        "microdata_itemtypes": [],  # 简化：仅记录itemtype URL
        "rdfa_typeof": [],
    }

    # JSON-LD
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text() or ""
        raw = raw.strip()
        item = {"raw_preview": raw[:300] + ("..." if len(raw) > 300 else ""), "parsed": None, "types": [], "error": None}
        try:
            parsed = json.loads(raw)
            item["parsed"] = parsed

            # 提取@type
            def extract_types(obj, acc):
                if isinstance(obj, dict):
                    t = obj.get("@type")
                    if isinstance(t, str):
                        acc.append(t)
                    elif isinstance(t, list):
                        acc.extend([str(x) for x in t])
                    # @graph
                    if "@graph" in obj and isinstance(obj["@graph"], list):
                        for sub in obj["@graph"]:
                            extract_types(sub, acc)
                elif isinstance(obj, list):
                    for sub in obj:
                        extract_types(sub, acc)

            extract_types(parsed, item["types"])
        except json.JSONDecodeError as e:
            item["error"] = f"JSON parse error: {e}"

        result["json_ld"].append(item)

    result["json_ld_count"] = len(result["json_ld"])

    # Microdata
    for el in soup.find_all(attrs={"itemtype": True}):
        itemtype = el.get("itemtype")
        if itemtype and itemtype not in result["microdata_itemtypes"]:
            result["microdata_itemtypes"].append(itemtype)

    # RDFa
    for el in soup.find_all(attrs={"typeof": True}):
        typeof = el.get("typeof")
        if typeof and typeof not in result["rdfa_typeof"]:
            result["rdfa_typeof"].append(typeof)

    return result


def extract_headings(soup):
    """提取H1-H6层级结构"""
    body = soup.body if soup.body else soup
    result = {
        "h1": [],
        "h2": [],
        "h3": [],
        "h4": [],
        "h5": [],
        "h6": [],
        "order": [],  # 按出现顺序的层级序列 ['h1', 'h2', 'h2', 'h3', ...]
        "h1_count": 0,
        "level_gaps": [],  # 跳级记录，例如 h1→h3
    }

    for tag in body.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
        level = tag.name
        text = tag.get_text(strip=True)
        result[level].append(text)
        result["order"].append({"level": level, "text": text[:200]})

    result["h1_count"] = len(result["h1"])

    # 检测层级跳跃
    prev_level = 0
    for entry in result["order"]:
        cur = int(entry["level"][1])
        if prev_level and cur > prev_level + 1:
            result["level_gaps"].append(
                {"from": f"h{prev_level}", "to": entry["level"], "text": entry["text"][:80]}
            )
        prev_level = cur

    return result


def extract_images(soup):
    """提取所有图片及alt属性情况"""
    body = soup.body if soup.body else soup
    images = []
    for img in body.find_all("img"):
        images.append(
            {
                "src": img.get("src", ""),
                "alt": img.get("alt"),
                "has_alt_attr": img.has_attr("alt"),
                "loading": img.get("loading"),
                "width": img.get("width"),
                "height": img.get("height"),
            }
        )

    total = len(images)
    no_alt = sum(1 for i in images if not i["has_alt_attr"])
    empty_alt = sum(1 for i in images if i["has_alt_attr"] and not (i["alt"] or "").strip())
    has_lazy = sum(1 for i in images if i["loading"] == "lazy")

    return {
        "total": total,
        "no_alt_attr_count": no_alt,
        "empty_alt_count": empty_alt,
        "has_lazy_loading_count": has_lazy,
        "items": images[:50],  # 限制输出量
        "items_truncated": total > 50,
    }


def extract_links(soup, current_host=None):
    """提取链接统计"""
    body = soup.body if soup.body else soup
    internal, external, nofollow, anchor_only, missing_text = 0, 0, 0, 0, 0
    bad_anchor_keywords = {"点这里", "更多", "more", "click here", "read more", "查看", "详情"}
    bad_anchors = []

    for a in body.find_all("a"):
        href = a.get("href", "")
        rel = a.get("rel") or []
        rel = [r.lower() for r in rel] if isinstance(rel, list) else [rel.lower()]
        text = a.get_text(strip=True)

        if "nofollow" in rel:
            nofollow += 1

        if not href or href.startswith("#"):
            anchor_only += 1
            continue

        if not text:
            missing_text += 1

        if text and text.strip().lower() in bad_anchor_keywords:
            bad_anchors.append({"text": text, "href": href[:100]})

        if href.startswith("http://") or href.startswith("https://") or href.startswith("//"):
            if current_host and current_host in href:
                internal += 1
            else:
                external += 1
        else:
            internal += 1

    return {
        "internal_count": internal,
        "external_count": external,
        "nofollow_count": nofollow,
        "anchor_only_count": anchor_only,
        "missing_text_count": missing_text,
        "bad_anchor_samples": bad_anchors[:10],
    }


def extract_indexability(soup):
    """检测可索引性问题：hidden内容、空骨架等"""
    body = soup.body if soup.body else soup
    result = {
        "iframe_count": len(body.find_all("iframe")),
        "noscript_count": len(body.find_all("noscript")),
        "hidden_inline_count": 0,  # style含display:none
        "aria_hidden_count": 0,
        "empty_app_root": False,  # SPA骨架检测
        "script_count": len(soup.find_all("script")),
    }

    # 内联display:none
    for el in body.find_all(style=True):
        style = el.get("style", "").lower().replace(" ", "")
        if "display:none" in style or "visibility:hidden" in style:
            result["hidden_inline_count"] += 1

    # aria-hidden=true
    result["aria_hidden_count"] = len(body.find_all(attrs={"aria-hidden": "true"}))

    # SPA空骨架：root/app元素文本极少
    for root_id in ["app", "root", "__next", "__nuxt"]:
        el = body.find(id=root_id)
        if el:
            inner_text = el.get_text(strip=True)
            if len(inner_text) < 100:
                result["empty_app_root"] = True
                result["empty_root_id"] = root_id
                break

    return result


def extract_text_stats(soup):
    """文本统计"""
    body = soup.body if soup.body else soup

    # 去除script/style
    for s in body(["script", "style", "noscript"]):
        s.extract()

    # 去除注释
    for c in body.find_all(string=lambda t: isinstance(t, Comment)):
        c.extract()

    visible_text = body.get_text(separator=" ", strip=True)
    visible_text = re.sub(r"\s+", " ", visible_text)
    text_len_chars = len(visible_text)

    html_len = len(str(soup))
    ratio = (text_len_chars / html_len * 100) if html_len else 0

    return {
        "visible_text_chars": text_len_chars,
        "html_size_chars": html_len,
        "text_to_html_ratio_percent": round(ratio, 2),
        "visible_text_preview": visible_text[:500] + ("..." if text_len_chars > 500 else ""),
    }


def extract_technical(soup):
    """其他技术性标记，包括框架特征检测"""
    head = soup.head if soup.head else soup
    result = {
        "preload_count": 0,
        "preconnect_count": 0,
        "prefetch_count": 0,
        "dns_prefetch_count": 0,
        "manifest": None,
        "amp_attribute": "amp" in (soup.html.attrs if soup.html else {}) or "⚡" in (soup.html.attrs if soup.html else {}),
        "doctype": None,
        # 框架特征（用于判断SPA双重注入风险）
        "framework_hints": {
            "vue_meta_marked_tags": 0,  # 带 data-vue-meta="true" 的标签数
            "vue_meta_tags_detail": [], # 详细列表
            "react_helmet_marked": 0,   # 带 data-react-helmet 的
            "nuxt_root": bool(soup.find(id="__nuxt")),
            "next_root": bool(soup.find(id="__next")),
            "vue_root": bool(soup.find(id="app")),
        },
    }

    # doctype
    for item in soup.contents:
        if hasattr(item, "name") and item.name == "[document]":
            continue
        # bs4存doctype为Doctype类型
        if str(type(item).__name__) == "Doctype":
            result["doctype"] = str(item)
            break

    for link in head.find_all("link"):
        rel = link.get("rel") or []
        rel = [r.lower() for r in rel] if isinstance(rel, list) else [rel.lower()]
        if "preload" in rel:
            result["preload_count"] += 1
        if "preconnect" in rel:
            result["preconnect_count"] += 1
        if "prefetch" in rel:
            result["prefetch_count"] += 1
        if "dns-prefetch" in rel:
            result["dns_prefetch_count"] += 1
        if "manifest" in rel:
            result["manifest"] = link.get("href")

    # 检测 vue-meta 双重注入风险：扫描整个文档（不仅 head）
    for el in soup.find_all(attrs={"data-vue-meta": True}):
        if el.name == "html":
            continue  # html 上的 data-vue-meta 是配置，不是注入标签
        result["framework_hints"]["vue_meta_marked_tags"] += 1
        tag_info = {"tag": el.name}
        if el.name == "meta":
            tag_info["identifier"] = el.get("name") or el.get("property") or "?"
        elif el.name == "link":
            tag_info["identifier"] = el.get("rel", ["?"])[0] if isinstance(el.get("rel"), list) else el.get("rel", "?")
        elif el.name == "script":
            tag_info["identifier"] = el.get("type", "?")
        if len(result["framework_hints"]["vue_meta_tags_detail"]) < 20:
            result["framework_hints"]["vue_meta_tags_detail"].append(tag_info)

    # React Helmet
    result["framework_hints"]["react_helmet_marked"] = len(
        soup.find_all(attrs={"data-react-helmet": True})
    )

    return result


# -----------------------------
# view-source 格式识别与解码
# -----------------------------
def maybe_decode_view_source(raw_html):
    """
    Chrome 的"查看源代码"（view-source:）页面保存下来时，外层是
    Chrome 自己渲染的表格，真HTML被转义后塞在 <td class="line-content"> 里。
    本函数识别这种格式并还原回真实HTML。

    返回 (real_html, was_view_source)
    """
    if 'class="line-content"' not in raw_html:
        return raw_html, False
    if "<!-- saved from url=" not in raw_html and "view-source" not in raw_html[:500].lower():
        # 双重确认，避免误判
        if raw_html.count('class="line-content"') < 3:
            return raw_html, False

    soup = BeautifulSoup(raw_html, "html.parser")
    cells = soup.find_all("td", class_="line-content")
    if len(cells) < 3:
        return raw_html, False

    # 每个 cell 的 get_text() 就是该行的原始HTML字符
    # （BeautifulSoup 会自动把 &lt; 反转义为 <）
    decoded = "\n".join(cell.get_text() for cell in cells)
    return decoded, True


# -----------------------------
# 主入口
# -----------------------------
def analyze(html_path):
    raw = Path(html_path).read_text(encoding="utf-8", errors="replace")
    html, was_view_source = maybe_decode_view_source(raw)
    soup = BeautifulSoup(html, "html.parser")

    return {
        "source_file": str(html_path),
        "source_size_bytes": len(html.encode("utf-8")),
        "decoded_from_view_source": was_view_source,
        "meta": extract_meta(soup),
        "structured_data": extract_structured_data(soup),
        "headings": extract_headings(soup),
        "images": extract_images(soup),
        "links": extract_links(soup),
        "indexability": extract_indexability(soup),
        "text_stats": extract_text_stats(soup),
        "technical": extract_technical(soup),
    }


def main():
    parser = argparse.ArgumentParser(description="提取HTML中的SEO相关数据")
    parser.add_argument("html_file", help="HTML文件路径")
    parser.add_argument("-o", "--output", help="输出JSON文件路径（默认stdout）")
    parser.add_argument("--pretty", action="store_true", help="格式化JSON输出")
    args = parser.parse_args()

    if not Path(args.html_file).exists():
        print(f"ERROR: 文件不存在: {args.html_file}", file=sys.stderr)
        sys.exit(1)

    data = analyze(args.html_file)
    indent = 2 if args.pretty else None
    json_str = json.dumps(data, ensure_ascii=False, indent=indent)

    if args.output:
        Path(args.output).write_text(json_str, encoding="utf-8")
        print(f"✓ 已保存到 {args.output}", file=sys.stderr)
    else:
        print(json_str)


if __name__ == "__main__":
    main()
