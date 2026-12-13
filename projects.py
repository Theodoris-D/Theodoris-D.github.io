#!/usr/bin/env python3
"""Project registry for the site. projects.json is the single source of truth.

Usage (from the repository root):
  python3 projects.py                 rebuild every generated part of the site
  python3 projects.py list            show projects, order and visibility
  python3 projects.py hide SLUG       hide a project everywhere (page kept, noindex)
  python3 projects.py show SLUG       show it again
  python3 projects.py move SLUG POS   move a project to position POS (1 = first)
  python3 projects.py new SLUG "Title"  scaffold projects/SLUG.html + .md, hidden until you run show
  python3 projects.py delete SLUG     remove the entry and its two files (git history keeps them)

What the build regenerates (between <!-- projects:... --> markers, or in known spots):
  index.html   work intro (counts, letters) and the project cards
  index.md     the Work section
  llms.txt     the project lines
  sitemap.xml  the project URLs
  projects/*.html   top project nav, breadcrumb letter, "Next / Back" links, noindex on hidden pages
  education/*.html  links to hidden or deleted projects are commented out, restored when shown
Letters (Α, Β, Γ, ...) follow the order of visible projects.
Edit card text, teaser, llms line or Markdown block in projects.json, then run the build.
"""
import json, re, sys, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "projects.json"
LETTERS = "ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ"
NOINDEX = '<meta name="robots" content="noindex"><!-- projects:hidden -->'


def load():
    return json.loads(DB.read_text())


def save(ps):
    DB.write_text(json.dumps(ps, ensure_ascii=False, indent=2) + "\n")


def find(ps, slug):
    for i, p in enumerate(ps):
        if p["slug"] == slug:
            return i
    sys.exit(f"unknown project: {slug}  (known: {', '.join(p['slug'] for p in ps)})")


def region(text, name, body, path):
    pat = re.compile(rf"(<!-- projects:{name}start -->\n).*?(<!-- projects:{name}end -->)", re.S)
    if not pat.search(text):
        sys.exit(f"markers projects:{name}start/end missing in {path}")
    return pat.sub(lambda m: m.group(1) + body + m.group(2), text, count=1)


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def card(p, letter):
    c = p["card"]
    lines = [
        '<article class="card">',
        f'<p class="card-top"><span class="letter-sm" aria-hidden="true">{letter}</span><span class="kicker">{c["kicker"]}</span></p>',
        f'<h3><a href="projects/{p["slug"]}.html">{p["title"]}</a></h3>',
        f'<p class="card-text">{c["summary"]}</p>',
        f'<p class="{c.get("big_class", "big")}">{c["big"]}</p>',
        *[f'<p class="card-text">{d}</p>' for d in c.get("details", [])],
        f'<p class="limit">{c["limit"]}</p>',
        f'<a class="read-more" href="projects/{p["slug"]}.html">Case study →</a>',
        "</article>",
    ]
    return "\n".join(lines)


def build():
    ps = load()
    vis = [p for p in ps if p.get("visible", True)]
    letter = {p["slug"]: LETTERS[i] for i, p in enumerate(vis)}
    hidden = {p["slug"] for p in ps} - set(letter)

    # index.html
    path = ROOT / "index.html"
    t = path.read_text()
    n_int = sum(p.get("kind") == "internship" for p in vis)
    n_proj = len(vis) - n_int
    parts = [plural(n_proj, "project")] if n_proj else []
    if n_int:
        parts.append(plural(n_int, "research internship"))
    intro = (f'<p>{" · ".join(parts)} · each with its own case study</p>\n'
             f'<p class="note">αʹ βʹ γʹ δʹ are 1, 2, 3, 4 in Greek numerals; '
             f'{" ".join(letter.values())} number the projects the same way.</p>\n')
    t = region(t, "intro:", intro, path)
    t = region(t, "cards:", "\n".join(card(p, letter[p["slug"]]) for p in vis) + "\n", path)
    path.write_text(t)

    # index.md, llms.txt
    path = ROOT / "index.md"
    path.write_text(region(path.read_text(), "", "\n\n".join(p["markdown"] for p in vis) + "\n", path))
    path = ROOT / "llms.txt"
    body = "".join(f'- [{p["llms"]["title"]}](/projects/{p["slug"]}.md): {p["llms"]["text"]}\n' for p in vis)
    path.write_text(region(path.read_text(), "", body, path))

    # sitemap.xml (keep existing lastmod dates)
    path = ROOT / "sitemap.xml"
    t = path.read_text()
    old = dict(re.findall(r"/projects/([\w-]+)\.html</loc><lastmod>([^<]+)</lastmod>", t))
    today = datetime.date.today().isoformat()
    body = "".join(f'  <url><loc>https://theodoris-d.github.io/projects/{p["slug"]}.html</loc>'
                   f'<lastmod>{old.get(p["slug"], today)}</lastmod></url>\n' for p in vis)
    path.write_text(region(t, "", body, path))

    # project pages
    for i, p in enumerate(ps):
        path = ROOT / "projects" / f'{p["slug"]}.html'
        if not path.exists():
            print(f"warning: missing page {path.name}")
            continue
        t = path.read_text()
        me = p["slug"]
        nav = "\n".join(
            f'<a href="{q["slug"]}.html"{" aria-current=\"page\"" if q["slug"] == me else ""}>'
            f'<span class="n" aria-hidden="true">{letter[q["slug"]]}</span>{q["nav_label"]}</a>' for q in vis)
        t = re.sub(r'(<nav class="nav" aria-label="Projects">\n).*?(\n</nav>)',
                   lambda m: m.group(1) + nav + m.group(2), t, count=1, flags=re.S)
        crumb = f'{letter[me]} · {p["title"]}' if me in letter else p["title"]
        t = re.sub(r'(<p class="crumbs">.*?&nbsp;/&nbsp; ).*?(</p>)',
                   lambda m: m.group(1) + crumb + m.group(2), t, count=1)
        links = next_links(vis, me)
        nxt = "\n".join(
            f'<a href="{q["slug"]}.html"><span class="kicker">{label} · {letter[q["slug"]]}</span>'
            f'<strong>{q["title"]}</strong><span class="muted">{q["teaser"]}</span></a>' for label, q in links)
        t = re.sub(r'(<nav class="next" aria-label="Other projects">\n).*?(\n</nav>)',
                   lambda m: m.group(1) + nxt + m.group(2), t, count=1, flags=re.S)
        t = t.replace(NOINDEX + "\n", "")
        if me in hidden:
            t = re.sub(r'(<meta name="viewport"[^>]*>\n)', lambda m: m.group(1) + NOINDEX + "\n", t, count=1)
        path.write_text(t)

    # education pages: comment out links to hidden projects, restore visible ones
    for path in sorted((ROOT / "education").glob("*.html")):
        t = path.read_text()
        t = re.sub(r'<!--projects:hidden (<a [^>]*href="\.\./projects/([\w-]+)\.html"[^>]*>.*?</a>) -->',
                   lambda m: m.group(0) if m.group(2) not in letter else m.group(1), t)
        t = re.sub(r'(?<!<!--projects:hidden )(<a [^>]*href="\.\./projects/([\w-]+)\.html"[^>]*>.*?</a>)',
                   lambda m: f'<!--projects:hidden {m.group(1)} -->' if m.group(2) not in letter else m.group(1), t)
        path.write_text(t)

    print("visible:", ", ".join(f'{letter[p["slug"]]} {p["slug"]}' for p in vis))
    if hidden:
        print("hidden: ", ", ".join(sorted(hidden)))


def next_links(vis, me):
    """Next = following project (wraps). Second link = previous one ("Back"),
    or the one after next ("Then") for the first and last projects."""
    slugs = [p["slug"] for p in vis]
    n = len(vis)
    if n < 2:
        return []
    if me not in slugs:  # hidden page: point to the first two visible projects
        return [("Next", vis[0])] + ([("Then", vis[1])] if n > 1 else [])
    i = slugs.index(me)
    out = [("Next", vis[(i + 1) % n])]
    if n > 2:
        out.append(("Back", vis[i - 1]) if 0 < i < n - 1 else ("Then", vis[(i + 2) % n]))
    return out


def new(slug, title):
    ps = load()
    if any(p["slug"] == slug for p in ps):
        sys.exit(f"{slug} already exists")
    src = ROOT / "projects" / f'{ps[0]["slug"]}.html'
    t = src.read_text()
    head, _, rest = t.partition("<main")
    head = re.sub(r"<title>.*?</title>", f"<title>{title} · Theodoris Donval</title>", head)
    head = re.sub(r'(<meta name="description" content=")[^"]*', rf"\1TODO one-sentence description", head)
    head = re.sub(r'href="[\w-]+\.md"', f'href="{slug}.md"', head)
    head = re.sub(r'<script type="application/ld\+json">.*?</script>\n', "", head, flags=re.S)
    footer = rest[rest.index("</main>"):]
    footer = re.sub(r'href="[\w-]+\.md">this page', f'href="{slug}.md">this page', footer)
    main = ('<main id="main" class="wrap">\n'
            f'<p class="crumbs"><a href="../index.html#work">← Work</a> &nbsp;/&nbsp; {title}</p>\n\n'
            '<section class="case-hero" aria-labelledby="title">\n<div class="stack">\n'
            f'<p class="kicker">TODO date · context</p>\n<h1 id="title">{title}</h1>\n'
            '<p class="lede">TODO</p>\n</div>\n</section>\n\n'
            '<nav class="next" aria-label="Other projects">\n</nav>\n')
    (ROOT / "projects" / f"{slug}.html").write_text(head + main + footer)
    (ROOT / "projects" / f"{slug}.md").write_text(f"# {title}\nTODO date · context\n\nTODO\n")
    ps.append({"slug": slug, "visible": False, "kind": "project", "title": title,
               "nav_label": title, "teaser": "TODO keywords",
               "card": {"kicker": "TODO date · context", "summary": "TODO", "big": "TODO",
                        "big_class": "big", "details": ["TODO"], "limit": "TODO honest limit"},
               "llms": {"title": title, "text": "TODO one line"},
               "markdown": f"### {title} — [case study](projects/{slug}.md)\nTODO"})
    save(ps)
    print(f"created projects/{slug}.html, .md and a hidden entry; fill the TODOs, then: python3 projects.py show {slug}")


def main(argv):
    cmd = argv[0] if argv else "build"
    if cmd == "build":
        return build()
    ps = load()
    if cmd == "list":
        for k, p in enumerate(ps, 1):
            print(f'{k}. {"shown " if p.get("visible", True) else "HIDDEN"}  {p["slug"]:28} {p["title"]}')
        return
    if cmd in ("hide", "show"):
        ps[find(ps, argv[1])]["visible"] = cmd == "show"
    elif cmd == "move":
        p = ps.pop(find(ps, argv[1]))
        ps.insert(max(0, int(argv[2]) - 1), p)
    elif cmd == "new":
        return new(argv[1], argv[2])
    elif cmd == "delete":
        p = ps.pop(find(ps, argv[1]))
        for ext in ("html", "md"):
            (ROOT / "projects" / f'{p["slug"]}.{ext}').unlink(missing_ok=True)
    else:
        sys.exit(__doc__)
    save(ps)
    build()


if __name__ == "__main__":
    main(sys.argv[1:])
