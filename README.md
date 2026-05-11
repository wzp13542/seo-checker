# seo-checker

A Claude skill for diagnosing SEO issues on rendered HTML pages. Designed for multi-version comparison (WEB vs M-site, or multi-language versions like ja vs zh).

## Features

- **Three-dimensional check** (28 items total):
  - Technical SEO (12 items): title, meta, canonical, hreflang, viewport, Open Graph, Twitter Card, SPA framework duplicate injection risk
  - Structured Data (6 items): JSON-LD existence, schema type matching, required fields, content consistency, **multi-language switching**, multi-type coexistence
  - Content Quality (6 items): H1 uniqueness, heading hierarchy, image alt, indexability, text/HTML ratio, internal links
  - Cross-version consistency (6 items): WEB vs M-site / multi-language comparison

- **Auto-handles Chrome view-source files**: The extractor auto-detects HTML files that are actually Chrome's "view-source:" saved pages, and decodes the real HTML before analysis.

- **Detects SPA framework hydration bugs**: Specifically catches Vue + vue-meta duplicate meta injection (the classic "canonical/og tags appear twice in DOM after hydration" bug) and similar React Helmet issues.

- **Hybrid architecture**:
  - `scripts/extract_seo_data.py` — deterministic HTML element extraction using BeautifulSoup
  - `SKILL.md` — guides Claude to analyze the extracted JSON and write the diagnostic report

## File Structure

```
seo-checker/
├── SKILL.md                    # Main skill instructions (Claude reads this)
└── scripts/
    └── extract_seo_data.py     # HTML element extractor (BeautifulSoup-based)
```

## Installation

### As a Claude skill

1. Download the `seo-checker.skill` file from the [Releases page](../../releases) (or zip the folder yourself with the same structure)
2. In Claude.ai: Settings → Capabilities → Skills → Upload

### Manual usage (without Claude)

```bash
pip install beautifulsoup4
python scripts/extract_seo_data.py path/to/page.html --pretty
```

The script outputs a JSON with all SEO-relevant data — meta tags, structured data, headings, images, links, indexability hints, text statistics, and framework hints.

## Usage in Claude

After installation, just upload your HTML file(s) and ask anything like:

- "看下这个页面 SEO 怎么样" (How's the SEO on this page?)
- "对比一下 WEB 和 M 站的 SEO" (Compare WEB vs M-site SEO)
- "帮我诊断下日语版和中文版的 SEO 一致性" (Diagnose JA vs ZH consistency)
- "Analyze this page's SEO and give me a fix list"

The skill produces a Markdown report with:
- Executive summary with 100-point score and tier ratings per dimension
- Per-page detailed analysis (current state + analysis + fix suggestion with code examples)
- Cross-version consistency comparison table
- **Prioritized fix roadmap** (🔴 must fix / 🟠 should fix / 🟡 nice to have)

## Output Report Sample

See [docs/sample-report.md](docs/sample-report.md) if available, or check the original conversation that produced this skill.

## License

MIT

## Acknowledgments

Created with [Claude](https://claude.ai) using the skill-creator framework.
