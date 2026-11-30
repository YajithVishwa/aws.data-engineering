"""Build the GitHub Pages site in docs/: one page per lab and a code viewer page per repo file.

Usage:  .venv\\Scripts\\python.exe scripts\\site\\build_site.py
"""

import html
import json
import posixpath
import re
import shutil
import subprocess
from pathlib import Path

import yaml
from markdown_it import MarkdownIt
from mdit_py_plugins.anchors import anchors_plugin
from mdit_py_plugins.tasklists import tasklists_plugin
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name, get_lexer_for_filename
from pygments.util import ClassNotFound

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
CONFIG = yaml.safe_load((Path(__file__).with_name("labs.yaml")).read_text(encoding="utf-8"))
REPO = CONFIG["repo"]
BRANCH = CONFIG["branch"]
LABS = CONFIG["labs"]

LEXER_ALIASES = {"ps1": "powershell", "env": "bash", "example": "bash", "yml": "yaml", "jsonl": "json"}
LANG_NAMES = {
    ".py": "Python",
    ".ps1": "PowerShell",
    ".sql": "SQL",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".md": "Markdown",
    ".txt": "Text",
    ".json": "JSON",
    ".example": "Env",
}

ICON_MOON = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>'
)
BRAND_MARK = (
    '<span class="brand-mark"><svg width="16" height="16" viewBox="0 0 32 32" aria-hidden="true">'
    '<path d="M5 23h22M5 16h15M5 9h9" stroke="#fff" stroke-width="4" stroke-linecap="round"/></svg></span>'
)
FAVICON = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' "
    "height='32' rx='7' fill='%230f766e'/%3E%3Cpath d='M8 21h16M8 16h11M8 11h7' stroke='white' stroke-width='3' "
    "stroke-linecap='round'/%3E%3C/svg%3E"
)


def esc(text):
    return html.escape(str(text), quote=True)


def lab_page(num):
    return f"labs/lab-{num:02d}.html"


def code_page(path):
    return f"code/{path}.html"


def rel(from_page, to_page):
    return posixpath.relpath(to_page, posixpath.dirname(from_page) or ".")


def list_files():
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    files = []
    for path in sorted(set(out.splitlines())):
        if any(path.startswith(x) or path.endswith(x) for x in CONFIG["exclude"]):
            continue
        full = ROOT / path
        if not full.is_file():
            continue
        data = full.read_bytes()
        if b"\x00" in data:
            continue
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        files.append(path)
    return files


def expand(entries, files):
    result = []
    for entry in entries:
        matches = [f for f in files if f.startswith(entry)] if entry.endswith("/") else [entry]
        for match in matches:
            if match not in files:
                raise SystemExit(f"labs.yaml lists a file that does not exist: {match}")
            if match not in result:
                result.append(match)
    return result


def get_lexer(path, lang=None):
    try:
        if lang:
            return get_lexer_by_name(LEXER_ALIASES.get(lang, lang))
        ext = path.rsplit(".", 1)[-1].lower()
        if ext in LEXER_ALIASES:
            return get_lexer_by_name(LEXER_ALIASES[ext])
        return get_lexer_for_filename(path)
    except ClassNotFound:
        return TextLexer()


class Site:
    def __init__(self):
        self.files = list_files()
        self.file_set = set(self.files)
        self.by_name = {}
        for path in self.files:
            self.by_name.setdefault(posixpath.basename(path), []).append(path)
        self.brief_to_lab = {lab["brief"]: lab["num"] for lab in LABS}
        self.lab_files = {lab["num"]: expand(lab["files"], self.files) for lab in LABS}
        self.used_in = {}
        for lab in LABS:
            for path in [lab["brief"], *self.lab_files[lab["num"]]]:
                self.used_in.setdefault(path, []).append(lab["num"])
        self.md = self.make_markdown()

    def make_markdown(self):
        md = MarkdownIt("commonmark", {"html": False, "typographer": False, "highlight": self.highlight_block})
        md.enable("table")
        md.use(tasklists_plugin)
        md.use(anchors_plugin, min_level=2, max_level=3, permalink=False)
        md.add_render_rule("link_open", lambda _r, *args: self.render_link_open(*args))
        md.add_render_rule("code_inline", lambda _r, *args: self.render_code_inline(*args))
        return md

    def highlight_block(self, code, lang, _attrs):
        if not lang:
            return f'<pre class="hl"><code>{esc(code)}</code></pre>'
        body = highlight(code, get_lexer("", lang), HtmlFormatter(nowrap=True))
        return f'<pre class="hl"><code>{body}</code></pre>'

    def resolve(self, target, env):
        source, page = env["source"], env["page"]
        path, _, anchor = target.partition("#")
        repo_path = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
        suffix = f"#{anchor}" if anchor else ""
        if repo_path in self.brief_to_lab:
            return rel(page, lab_page(self.brief_to_lab[repo_path])) + suffix
        if repo_path in self.file_set:
            return rel(page, code_page(repo_path)) + suffix
        if any(f.startswith(repo_path + "/") for f in self.files):
            return rel(page, "code/index.html") + f"#{repo_path}/"
        return f"{REPO}/blob/{BRANCH}/{repo_path}"

    def render_link_open(self, tokens, idx, options, env):
        token = tokens[idx]
        href = token.attrGet("href") or ""
        if href and not re.match(r"^([a-z]+:|#|/)", href):
            token.attrSet("href", self.resolve(href, env))
        return self.md.renderer.renderToken(tokens, idx, options, env)

    def find_path(self, text):
        candidate = text.strip().replace("\\", "/").removeprefix("./").split(" ")[0]
        if candidate in self.file_set:
            return candidate
        matches = self.by_name.get(candidate, [])
        return matches[0] if len(matches) == 1 else None

    def render_code_inline(self, tokens, idx, _options, env):
        content = tokens[idx].content
        code = f"<code>{esc(content)}</code>"
        path = self.find_path(content)
        if path and path != env.get("self"):
            return f'<a class="file-ref" href="{esc(rel(env["page"], code_page(path)))}">{code}</a>'
        return code

    def render_markdown(self, text, source, page):
        env = {"source": source, "page": page, "self": source}
        tokens = self.md.parse(text, env)
        toc = [
            (tok.attrGet("id"), tokens[i + 1].content)
            for i, tok in enumerate(tokens)
            if tok.type == "heading_open" and tok.tag == "h2"
        ]
        return self.md.renderer.render(tokens, self.md.options, env), toc

    def layout(self, page, title, body, description, active):
        root = rel(page, "index.html").removesuffix("index.html") or "./"

        def nav(href, label, key):
            current = ' aria-current="page"' if key == active else ""
            return f'<a href="{root}{href}"{current}>{label}</a>'

        return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="icon" href="{FAVICON}">
<link rel="stylesheet" href="{root}assets/site.css">
<link rel="stylesheet" href="{root}assets/pygments.css">
<script>try{{var t=localStorage.getItem("retailflow-theme");if(t)document.documentElement.setAttribute("data-theme",t)}}catch(e){{}}</script>
</head>
<body>
<header class="nav">
  <div class="wrap wide">
    <a class="brand" href="{root}index.html">{BRAND_MARK}RetailFlow</a>
    <nav class="nav-links" aria-label="Site">
      {nav("index.html#architecture", "Architecture", "home")}
      {nav("labs/lab-00.html", "Labs", "labs")}
      {nav("code/index.html", "Code", "code")}
      <a href="{REPO}">GitHub</a>
    </nav>
    <button class="theme-btn" id="theme" type="button" aria-label="Toggle dark mode">{ICON_MOON}</button>
  </div>
</header>
{body}
<footer>
  <div class="wrap wide">
    <span>RetailFlow · AWS data engineering project for DEA-C01</span>
    <span><a href="{REPO}">Source on GitHub</a> · Synthetic data only, no real customers</span>
  </div>
</footer>
<script src="{root}assets/tree.js"></script>
<script src="{root}assets/site.js"></script>
</body>
</html>
"""

    def lab_sidebar(self, page, current, toc):
        items = []
        for lab in LABS:
            here = ' aria-current="page"' if lab["num"] == current else ""
            items.append(
                f'<li><a href="{rel(page, lab_page(lab["num"]))}"{here}><span class="n">{lab["num"]}</span>'
                f'<span class="t">{esc(lab["title"])}</span><span class="dot {lab["badge"]}"></span></a></li>'
            )
        toc_html = "".join(f'<li><a href="#{esc(anchor)}">{esc(text)}</a></li>' for anchor, text in toc)
        return f"""<details class="side" open>
  <summary>All labs and sections</summary>
  <nav aria-label="Labs">
    <h4>Labs</h4>
    <ol class="lab-list">{"".join(items)}</ol>
    <h4>On this page</h4>
    <ul class="toc"><li><a href="#files">Files</a></li>{toc_html}</ul>
  </nav>
</details>"""

    def file_list(self, page, paths):
        groups = {}
        for path in paths:
            groups.setdefault(posixpath.dirname(path) or ".", []).append(path)
        rows = []
        for folder, items in groups.items():
            links = "".join(
                f'<li><a href="{esc(rel(page, code_page(p)))}"><span class="ext">{esc(self.lang(p))}</span>'
                f"{esc(posixpath.basename(p))}</a></li>"
                for p in items
            )
            folder_link = rel(page, "code/index.html") + f"#{folder}/"
            rows.append(
                f'<div class="file-group"><a class="folder" href="{esc(folder_link)}">{esc(folder)}/</a>'
                f"<ul>{links}</ul></div>"
            )
        return "".join(rows)

    def lang(self, path):
        name = posixpath.basename(path)
        if "." not in name:
            return "Text"
        return LANG_NAMES.get("." + name.rsplit(".", 1)[-1].lower(), name.rsplit(".", 1)[-1].upper())

    def build_lab(self, index):
        lab = LABS[index]
        page = lab_page(lab["num"])
        text = (ROOT / lab["brief"]).read_text(encoding="utf-8")
        match = re.match(r"\s*#\s+(.+)\n", text)
        title = match.group(1).strip() if match else f"Lab {lab['num']} — {lab['title']}"
        if match:
            text = text[match.end() :]
        brief_html, toc = self.render_markdown(text, lab["brief"], page)
        chips = "".join(f'<span class="chip">{esc(s)}</span>' for s in lab["services"])
        chips += "".join(f'<span class="chip local">{esc(s)}</span>' for s in lab["local"])
        prev_lab = LABS[index - 1] if index > 0 else None
        next_lab = LABS[index + 1] if index + 1 < len(LABS) else None
        pager = '<nav class="pager" aria-label="Previous and next lab">'
        pager += (
            f'<a class="prev" href="{rel(page, lab_page(prev_lab["num"]))}"><small>Previous</small>'
            f'Lab {prev_lab["num"]} · {esc(prev_lab["title"])}</a>'
            if prev_lab
            else "<span></span>"
        )
        pager += (
            f'<a class="next" href="{rel(page, lab_page(next_lab["num"]))}"><small>Next</small>'
            f'Lab {next_lab["num"]} · {esc(next_lab["title"])}</a>'
            if next_lab
            else "<span></span>"
        )
        pager += "</nav>"
        brief_link = rel(page, code_page(lab["brief"]))
        body = f"""<div class="wrap wide doc">
{self.lab_sidebar(page, lab["num"], toc)}
<main class="doc-main">
  <nav class="crumbs" aria-label="Breadcrumb"><a href="../index.html">Home</a><span>/</span><a href="../index.html#labs">Labs</a><span>/</span>Lab {lab["num"]}</nav>
  <header class="lab-head">
    <div class="lab-top"><span class="lab-num big">{lab["num"]}</span><span class="badge {lab["badge"]}">{esc(lab["status"])}</span></div>
    <h1>{esc(title)}</h1>
    <p class="lead">{esc(lab["summary"])}</p>
    <div class="chips">{chips}</div>
  </header>
  <section class="files-card" id="files">
    <div class="files-head"><h2>Files</h2><a href="{esc(brief_link)}">Brief source</a></div>
    {self.file_list(page, self.lab_files[lab["num"]])}
  </section>
  <article class="prose">
{brief_html}
  </article>
  {pager}
</main>
</div>"""
        out = self.layout(page, f"Lab {lab['num']} · {lab['title']} · RetailFlow", body, lab["summary"], "labs")
        self.write(page, out)

    def build_code(self, path):
        page = code_page(path)
        text = (ROOT / path).read_text(encoding="utf-8")
        parts = path.split("/")
        crumbs = [f'<a href="{rel(page, "code/index.html")}">code</a>']
        for i in range(len(parts) - 1):
            folder = "/".join(parts[: i + 1])
            crumbs.append(f'<a href="{rel(page, "code/index.html")}#{esc(folder)}/">{esc(parts[i])}</a>')
        crumbs.append(f"<b>{esc(parts[-1])}</b>")
        lines = text.count("\n") + (0 if text.endswith("\n") or not text else 1)
        labs = self.used_in.get(path, [])
        lab_links = (
            "".join(f'<a class="chip" href="{rel(page, lab_page(n))}">Lab {n}</a>' for n in labs)
            or '<span class="muted">Shared</span>'
        )
        github = f"{REPO}/blob/{BRANCH}/{path}"
        if path.endswith(".md"):
            content, _ = self.render_markdown(text, path, page)
            if path in self.brief_to_lab:
                lab_url = rel(page, lab_page(self.brief_to_lab[path]))
                content = (
                    f'<p class="note">This is the lab brief. <a href="{lab_url}">Open the lab page</a></p>' + content
                )
            source = highlight(text, get_lexer(path), self.code_formatter())
            viewer = (
                f'<article class="prose">{content}</article>'
                f'<details class="raw"><summary>Markdown source</summary><div class="code-scroll">{source}</div></details>'
            )
        else:
            viewer = f'<div class="code-scroll">{highlight(text, get_lexer(path), self.code_formatter())}</div>'
        body = f"""<div class="wrap wide doc">
<details class="side" open>
  <summary>Browse files</summary>
  <nav aria-label="Files">
    <input class="tree-filter" type="search" placeholder="Filter files" aria-label="Filter files">
    <div class="tree" data-current="{esc(path)}"></div>
  </nav>
</details>
<main class="doc-main">
  <nav class="crumbs path" aria-label="Breadcrumb">{'<span>/</span>'.join(crumbs)}</nav>
  <div class="code-card">
    <div class="code-bar">
      <span class="ext">{esc(self.lang(path))}</span>
      <span class="muted">{lines} lines</span>
      <span class="used">{lab_links}</span>
      <a class="gh" href="{github}">View on GitHub</a>
    </div>
    {viewer}
  </div>
</main>
</div>"""
        out = self.layout(
            page, f"{parts[-1]} · RetailFlow code", body, f"Source of {path} in the RetailFlow project.", "code"
        )
        self.write(page, out)

    def code_formatter(self):
        return HtmlFormatter(linenos="table", lineanchors="L", anchorlinenos=True, cssclass="hl", wrapcode=True)

    def build_code_index(self):
        page = "code/index.html"
        by_lab = "".join(
            f'<li><a href="{rel(page, lab_page(lab["num"]))}"><span class="n">{lab["num"]}</span>{esc(lab["title"])}</a>'
            f'<span class="muted">{len(self.lab_files[lab["num"]])} files</span></li>'
            for lab in LABS
        )
        body = f"""<div class="wrap wide">
<main class="browse">
  <nav class="crumbs" aria-label="Breadcrumb"><a href="../index.html">Home</a><span>/</span>Code</nav>
  <h1>Code browser</h1>
  <p class="lead">Every template, script, job and query in the project ({len(self.files)} files). Pick a file to read it here with syntax highlighting, or start from a lab.</p>
  <div class="browse-grid">
    <section class="card">
      <input class="tree-filter" type="search" placeholder="Filter files, e.g. glue or .sql" aria-label="Filter files">
      <div class="tree open-all" data-current=""></div>
    </section>
    <aside class="card">
      <h3>Files by lab</h3>
      <ol class="by-lab">{by_lab}</ol>
    </aside>
  </div>
</main>
</div>"""
        out = self.layout(
            page, "Code browser · RetailFlow", body, "Browse every file in the RetailFlow project.", "code"
        )
        self.write(page, out)

    def build_tree(self):
        data = {
            "files": self.files,
            "labs": {path: nums for path, nums in self.used_in.items() if path in self.file_set},
        }
        script = "window.RF_TREE = " + json.dumps(data, separators=(",", ":")) + ";\n"
        (DOCS / "assets" / "tree.js").write_text(script, encoding="utf-8", newline="\n")

    def style_defs(self, style, prefix):
        defs = HtmlFormatter(style=style).get_style_defs(prefix)
        return "\n".join(line for line in defs.splitlines() if line.startswith(prefix + " .") and "linenos" not in line)

    def build_pygments_css(self):
        light = self.style_defs("default", ".hl")
        dark_rules = self.style_defs("github-dark", ':root[data-theme="dark"] .hl')
        dark_media = self.style_defs("github-dark", ':root:not([data-theme="light"]) .hl')
        css = "\n".join(
            [
                light,
                dark_rules,
                "@media (prefers-color-scheme: dark) {",
                dark_media,
                "}",
                ".hl, .hl pre, .hl td, .hl span { background: transparent; }",
                "",
            ]
        )
        (DOCS / "assets" / "pygments.css").write_text(css, encoding="utf-8", newline="\n")

    def build_index_cards(self):
        index = DOCS / "index.html"
        text = index.read_text(encoding="utf-8")
        cards = []
        for lab in LABS:
            page = "index.html"
            links = []
            for entry in lab["files"][:2]:
                if entry.endswith("/"):
                    label = entry.rstrip("/").rsplit("/", 1)[-1] + "/"
                    href = f"code/index.html#{entry}"
                else:
                    label = posixpath.basename(entry)
                    href = code_page(entry)
                links.append(f'<a href="{esc(href)}">{esc(label)}</a>')
            chips = "".join(f'<span class="chip">{esc(s)}</span>' for s in lab["services"])
            chips += "".join(f'<span class="chip local">{esc(s)}</span>' for s in lab["local"])
            cards.append(
                f"""        <article class="lab" data-tags="{" ".join(lab["tags"])}">
          <div class="lab-top"><span class="lab-num">{lab["num"]}</span><h3><a href="{rel(page, lab_page(lab["num"]))}">{esc(lab["title"])}</a></h3><span class="badge {lab["badge"]}">{esc(lab["status"])}</span></div>
          <p>{esc(lab["summary"])}</p>
          <div class="chips">{chips}</div>
          <div class="files">{"".join(links)}<a class="open" href="{rel(page, lab_page(lab["num"]))}">Open lab →</a></div>
        </article>"""
            )
        start, end = "<!-- labs:start -->", "<!-- labs:end -->"
        before, rest = text.split(start, 1)
        _, after = rest.split(end, 1)
        text = before + start + "\n" + "\n\n".join(cards) + "\n        " + end + after
        index.write_text(text, encoding="utf-8", newline="\n")

    def write(self, page, content):
        out = DOCS / page
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(content, encoding="utf-8", newline="\n")

    def build(self):
        for folder in ("labs", "code"):
            shutil.rmtree(DOCS / folder, ignore_errors=True)
        (DOCS / "assets").mkdir(exist_ok=True)
        for i in range(len(LABS)):
            self.build_lab(i)
        for path in self.files:
            self.build_code(path)
        self.build_code_index()
        self.build_tree()
        self.build_pygments_css()
        self.build_index_cards()
        print(f"Built {len(LABS)} lab pages and {len(self.files)} code pages in {DOCS.relative_to(ROOT)}")


if __name__ == "__main__":
    Site().build()
