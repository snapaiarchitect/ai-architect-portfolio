#!/usr/bin/env python3
"""Offline site checker for the static portfolio (stdlib only).

Usage:
    python3 scripts/check_site.py [--root DIR]
    python3 scripts/check_site.py --selftest

Rules (the tag in brackets is printed with every failure):
  LOCAL_REF     every local href/src in every HTML file resolves to a file
  IFRAME_TITLE  every <iframe> has a non-empty title
  FORBIDDEN     no 'goaiarchitect.io', 'localhost', '127.0.0.1', 'side-hustle',
                a bare calendly.com link, the old snapaiarchitect.github.io
                address, or a retired GMI tracker label ("testing ground v3",
                v3 commit 9c5400e, the retired v1 site) in HTML (files under
                projects/ are excluded), and on
                every page including projects/: no old 'gosidehustlesisi'
                account, no gmail.com address (use alerts@goaiarchitect.com)
                and no links to private repositories
  EMPTY_HREF    no href="#" placeholder links (files under projects/ excluded)
  CDN_VERSION   every external <script src> pins an exact version
                (no @latest, no /latest/, no major-only range like @3 or @3.5)
  CANONICAL     canonical and og:url, when present, start with
                https://goaiarchitect.com ; index.html must have a canonical
  SITEMAP       sitemap.xml exists and every <loc> maps to an existing file
  ROBOTS        robots.txt exists and references the sitemap

Exit code 0 = all rules pass, 1 = failures, 2 = usage error.
"""
import os
import re
import sys
import tempfile
import shutil
import urllib.parse
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

SITE = "https://goaiarchitect.com"
FORBIDDEN = ("goaiarchitect.io", "localhost", "127.0.0.1", "side-hustle",
             'calendly.com"', "snapaiarchitect.github.io",
             # Retired GMI tracker labels: the live tracker is release 4.0.0 (Nov 20, 2026); the v1 site no longer publishes.
             "testing ground v3", "testing ground (v3)", "9c5400e", "github.io/gmi-savings-tracker/")
# Checked on every HTML page, projects/ included: (label, regex)
FORBIDDEN_ALL = (
    ("old account gosidehustlesisi", re.compile(r"gosidehustlesisi")),
    ("gmail.com address", re.compile(r"[\w.+-]+@gmail\.com")),
    ("private repo EVO3-Ecosystem/gmi-savings-tracker-v3",
     re.compile(r"github\.com/EVO3-Ecosystem/gmi-savings-tracker-v3", re.I)),
    ("private repo EVO3-Ecosystem/ai-architect",
     re.compile(r"github\.com/EVO3-Ecosystem/ai-architect(?![\w-])", re.I)),
    ("private repo snapaiarchitect/genai-engineering",
     re.compile(r"github\.com/snapaiarchitect/genai-engineering", re.I)),
)
EMPTY_HREF = re.compile(r"""href\s*=\s*["']#["']""")
SKIP_DIRS = {".git", "node_modules", ".github", "_site"}
SKIP_SCHEMES = ("http:", "https:", "//", "mailto:", "tel:", "javascript:",
                "data:", "sms:", "blob:", "about:")
EXACT_VERSION = re.compile(r"(?<![\d.])\d+\.\d+\.\d+(?![\d])")
RANGE_PIN = re.compile(r"@(?:latest|next|\*|[\^~]?\d+(?:\.\d+)?(?:\.x)?)(?=[/?#]|$)")


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs = []      # (tag, attr, value)
        self.iframes = []   # (line, title)
        self.scripts = []   # src
        self.canonical = None
        self.og_url = None

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        for attr in ("href", "src", "poster", "data"):
            if attr in a and tag in ("a", "link", "script", "img", "iframe",
                                     "source", "video", "audio", "embed",
                                     "object", "area", "track", "input"):
                self.refs.append((tag, attr, a[attr].strip()))
        if tag == "iframe":
            self.iframes.append((self.getpos()[0], a.get("title", "").strip()))
        if tag == "script" and a.get("src"):
            self.scripts.append(a["src"].strip())
        if tag == "link" and a.get("rel", "").lower() == "canonical":
            self.canonical = a.get("href", "").strip()
        if tag == "meta" and a.get("property", "").lower() == "og:url":
            self.og_url = a.get("content", "").strip()


def html_files(root):
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        out += [os.path.join(d, f) for f in files if f.lower().endswith((".html", ".htm"))]
    return sorted(out)


def rel(root, p):
    return os.path.relpath(p, root).replace(os.sep, "/")


def resolve_local(root, page, ref):
    """Return the filesystem path a local ref points at, or None to skip."""
    ref = ref.strip()
    if not ref or ref.startswith("#") or ref.lower().startswith(SKIP_SCHEMES):
        return None
    path = urllib.parse.unquote(re.split(r"[?#]", ref, maxsplit=1)[0])
    if not path:
        return None
    base = root if path.startswith("/") else os.path.dirname(page)
    full = os.path.normpath(os.path.join(base, path.lstrip("/") if path.startswith("/") else path))
    return full


def exists(full):
    if os.path.isdir(full):
        return os.path.isfile(os.path.join(full, "index.html"))
    return os.path.isfile(full)


def url_to_path(root, url):
    u = urllib.parse.urlparse(url.strip())
    p = urllib.parse.unquote(u.path)
    full = os.path.normpath(os.path.join(root, p.lstrip("/")))
    if p.endswith("/") or p == "":
        full = os.path.join(full, "index.html")
    return full


def check(root):
    fails = []

    def fail(rule, where, msg):
        fails.append((rule, where, msg))

    for page in html_files(root):
        name = rel(root, page)
        try:
            with open(page, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as e:
            fail("LOCAL_REF", name, "cannot read file: %s" % e)
            continue
        p = Page()
        p.feed(text)
        in_projects = name.startswith("projects/")

        seen = set()
        for tag, attr, val in p.refs:
            full = resolve_local(root, page, val)
            if full is None or (tag, val) in seen:
                continue
            seen.add((tag, val))
            if not exists(full):
                fail("LOCAL_REF", name, "<%s %s=\"%s\"> not found" % (tag, attr, val))

        for line, title in p.iframes:
            if not title:
                fail("IFRAME_TITLE", "%s:%d" % (name, line), "<iframe> has no title")

        if not in_projects:
            for bad in FORBIDDEN:
                if bad in text:
                    fail("FORBIDDEN", name, "contains '%s' (%d times)" % (bad, text.count(bad)))
            for label, val in (("canonical", p.canonical), ("og:url", p.og_url)):
                if val is not None and not (val == SITE or val.startswith(SITE + "/")):
                    fail("CANONICAL", name, "%s is '%s', expected %s/..." % (label, val, SITE))
            n = len(EMPTY_HREF.findall(text))
            if n:
                fail("EMPTY_HREF", name, 'has %d href="#" placeholder link(s)' % n)
            if name == "index.html" and p.canonical is None:
                fail("CANONICAL", name, "missing <link rel=\"canonical\">")

        for label, rx in FORBIDDEN_ALL:
            n = len(rx.findall(text))
            if n:
                fail("FORBIDDEN", name, "contains %s (%d times)" % (label, n))

        for src in p.scripts:
            if not re.match(r"(https?:)?//", src):
                continue
            if RANGE_PIN.search(src) or re.search(r"/latest/", src) or not EXACT_VERSION.search(src):
                fail("CDN_VERSION", name, "script not pinned to an exact version: %s" % src)

    sm = os.path.join(root, "sitemap.xml")
    sitemap_ok = os.path.isfile(sm)
    if not sitemap_ok:
        fail("SITEMAP", "sitemap.xml", "file missing")
    else:
        try:
            tree = ET.parse(sm)
            locs = [e.text.strip() for e in tree.iter() if e.tag.endswith("}loc") or e.tag == "loc"]
            if not locs:
                fail("SITEMAP", "sitemap.xml", "no <loc> entries")
            for loc in locs:
                if not loc.startswith(SITE):
                    fail("SITEMAP", "sitemap.xml", "<loc> not on %s: %s" % (SITE, loc))
                elif not os.path.isfile(url_to_path(root, loc)):
                    fail("SITEMAP", "sitemap.xml", "<loc> has no file: %s" % loc)
        except ET.ParseError as e:
            fail("SITEMAP", "sitemap.xml", "invalid XML: %s" % e)

    rb = os.path.join(root, "robots.txt")
    if not os.path.isfile(rb):
        fail("ROBOTS", "robots.txt", "file missing")
    else:
        with open(rb, encoding="utf-8", errors="replace") as fh:
            if not re.search(r"^\s*sitemap:\s*\S*sitemap\.xml", fh.read(), re.I | re.M):
                fail("ROBOTS", "robots.txt", "no 'Sitemap: .../sitemap.xml' line")
    return fails


def apply_known(fails, known_path):
    """Drop failures listed in a known-issues file; report stale entries.

    Each non-comment line is: RULE | page | text that must appear in the message.
    An entry that no longer matches anything is itself a failure, so the list
    cannot rot into a blanket skip.
    """
    if not os.path.exists(known_path):
        return fails, 0
    entries = []
    with open(known_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#"):
                parts = [x.strip() for x in line.split("|", 2)]
                if len(parts) == 3:
                    entries.append(parts)
    used = set()
    kept = []
    for f in fails:
        hit = None
        for i, (r, w, m) in enumerate(entries):
            if f[0] == r and f[1] == w and m in f[2]:
                hit = i
                break
        if hit is None:
            kept.append(f)
        else:
            used.add(hit)
    for i, (r, w, m) in enumerate(entries):
        if i not in used:
            kept.append(("KNOWN_STALE", os.path.basename(known_path), "no longer matches: %s | %s | %s" % (r, w, m)))
    return kept, len(used)


def report(fails, known=0):
    if known:
        print("check_site: %d known issue(s) in scripts/check_site_known.txt not counted" % known)
    if not fails:
        print("check_site: OK (all rules pass)")
        return 0
    print("check_site: %d failure(s)" % len(fails))
    for rule in sorted({f[0] for f in fails}):
        print("\n[%s]" % rule)
        for r, where, msg in fails:
            if r == rule:
                print("  - %s: %s" % (where, msg))
    return 1


# ---------------------------------------------------------------- self test
CLEAN = {
    "index.html": ('<html><head><link rel="canonical" href="https://goaiarchitect.com/">'
                   '<meta property="og:url" content="https://goaiarchitect.com/">'
                   '<script src="https://cdn.plot.ly/plotly-3.5.0.min.js"></script></head>'
                   '<body><a href="about.html#x">a</a><a href="https://example.com">e</a>'
                   '<img src="img/a.png"><iframe src="c/x.html" title="Chart"></iframe></body></html>'),
    "about.html": "<html><body><a href='/'>home</a></body></html>",
    "c/x.html": "<html><body>chart</body></html>",
    "img/a.png": "x",
    "projects/p/index.html": "<html><body>localhost ok here</body></html>",
    "sitemap.xml": ('<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    '<url><loc>https://goaiarchitect.com/</loc></url>'
                    '<url><loc>https://goaiarchitect.com/about.html</loc></url></urlset>'),
    "robots.txt": "User-agent: *\nAllow: /\nSitemap: https://goaiarchitect.com/sitemap.xml\n",
}

BREAKS = {  # rule -> {file: new content}
    "LOCAL_REF": {"about.html": '<a href="nope.html">x</a>'},
    "IFRAME_TITLE": {"about.html": '<iframe src="c/x.html"></iframe>'},
    "FORBIDDEN": {"about.html": '<a href="https://goaiarchitect.io/">x</a> http://localhost:3000'},
    "CDN_VERSION": {"about.html": '<script src="https://cdn.jsdelivr.net/npm/foo@latest/a.js"></script>'
                                  '<script src="https://cdn.jsdelivr.net/npm/bar@3/a.js"></script>'},
    "CANONICAL": {"about.html": '<link rel="canonical" href="https://example.github.io/about.html">'},
    "EMPTY_HREF": {"about.html": '<a href="#">soon</a>'},
    "SITEMAP": {"sitemap.xml": CLEAN["sitemap.xml"].replace("about.html", "missing.html")},
    "ROBOTS": {"robots.txt": "User-agent: *\nAllow: /\n"},
}


def write_tree(root, files):
    for name, content in files.items():
        p = os.path.join(root, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(content)


def selftest():
    ok = True
    tmp = tempfile.mkdtemp(prefix="check_site_")
    try:
        clean = os.path.join(tmp, "clean")
        write_tree(clean, CLEAN)
        got = check(clean)
        print("clean fixture:", "PASS" if not got else "FAIL %r" % got)
        ok &= not got
        # extra clean-side assertions: rule exclusions behave
        for rule, change in BREAKS.items():
            d = os.path.join(tmp, rule)
            write_tree(d, CLEAN)
            write_tree(d, change)
            rules = {f[0] for f in check(d)}
            hit = rule in rules and rules == {rule}
            print("break %-12s: %s (got %s)" % (rule, "PASS" if hit else "FAIL", sorted(rules)))
            ok &= hit
        # FORBIDDEN_ALL also applies under projects/
        for label, content in (
                ("old-account", '<a href="https://github.com/gosidehustlesisi">x</a>'),
                ("gmail", '<a href="mailto:someone@gmail.com">x</a>'),
                ("private-repo", '<a href="https://github.com/EVO3-Ecosystem/ai-architect">x</a>'),
                ("side-hustle", '<a href="side-hustle.html">x</a>'),
                ("tracker-v3-label", '<p>Data as of 2026-11-13 (testing ground v3)</p>')):
            d = os.path.join(tmp, "f_" + label)
            write_tree(d, CLEAN)
            target = "about.html" if label in ("side-hustle", "tracker-v3-label") else "projects/p/index.html"
            write_tree(d, {target: content})
            r = {f[0] for f in check(d)}
            # side-hustle.html also fails LOCAL_REF (file missing); both are expected
            want = {"FORBIDDEN", "LOCAL_REF"} if label == "side-hustle" else {"FORBIDDEN"}
            print("break %-12s: %s (got %s)" % ("F:" + label, "PASS" if r == want else "FAIL", sorted(r)))
            ok &= r == want
        # a public org link and the -portfolio repo must stay allowed
        d = os.path.join(tmp, "f_allowed")
        write_tree(d, CLEAN)
        write_tree(d, {"projects/p/index.html": '<a href="https://github.com/EVO3-Ecosystem">o</a>'
                       '<a href="https://github.com/EVO3-Ecosystem/ai-architect-portfolio">p</a>'
                       '<a href="mailto:alerts@goaiarchitect.com">m</a>'})
        r = {f[0] for f in check(d)}
        print("allow %-12s: %s" % ("public-links", "PASS" if not r else "FAIL %s" % r))
        ok &= not r
        d = os.path.join(tmp, "missing_sitemap")
        write_tree(d, CLEAN)
        os.remove(os.path.join(d, "sitemap.xml"))
        r = {f[0] for f in check(d)}
        print("break %-12s: %s" % ("SITEMAP(gone)", "PASS" if r == {"SITEMAP"} else "FAIL %s" % r))
        ok &= r == {"SITEMAP"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("selftest:", "OK" if ok else "FAILED")
    return 0 if ok else 1


def main(argv):
    if "--selftest" in argv:
        return selftest()
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    if "--root" in argv:
        i = argv.index("--root")
        if i + 1 >= len(argv):
            print(__doc__)
            return 2
        root = argv[i + 1]
    elif len(argv) > 1:
        print(__doc__)
        return 2
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        print("not a directory: %s" % root)
        return 2
    fails, known = apply_known(check(root), os.path.join(root, "scripts", "check_site_known.txt"))
    return report(fails, known)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
