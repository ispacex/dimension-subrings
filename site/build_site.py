# -*- coding: utf-8 -*-
"""
The static site on the D_5 problem: https://ispacex.github.io/d5/

    python3 site/build_site.py --paper PAPER_DIR --kernel KERNEL_DIR [OUT_DIR]   # default OUT_DIR: site/out/
    site/two_tier.sh OUT_DIR                                 # search index into the form ispacex's engine reads

PAPER_DIR holds the paper draft, d5.tex and d5-ru.tex (its source is kept elsewhere); both are
compiled here with pdflatex, so the PDFs on the site are always those of the sources read. These two are
the "lab notebook" (status markers, the tracker, how each run was made), and everything on the site that
links into the paper links into them. If PAPER_DIR also has d5-preprint.tex, the concise preprint (EN only,
its own numbering), it is compiled too, shown by preprint-viewer.html and offered on paper.html next to
the notebook; nothing links into it by label. Without it the build is as before. ARXIV_ID, once known,
adds the arXiv link.
KERNEL_DIR is a checkout of gitlab.com/ispacex/cflint-fast-core: its docs/analysis.md and
docs/analysis.ru.md become kernel.html, converted with pandoc. GitLab draws only the first 50
formulas of a page and hides every other one behind a "performance issues" box, and that document
has about three thousand; here KaTeX draws them all. The
runs and the timeline are written down in this file, in RUNS, FUNNELS and TIMELINE below: they are the
paper's numbers, and a change in the paper means a change here. The results (results.html) and the
status of every statement of the paper (blueprint.html, and the leanblueprint pages in blueprint/) are
in site/blueprint.toml, read and checked by site/blueprint.py (MATH-324). The
coverage maps are computed from the rules in cover2() and cover3(), which say which theorem or run
settles each (order, rank); nothing is computed anew. The output is a static site (HTML, inline
SVG, KaTeX from jsDelivr, the two PDFs) published from the public repository ispacex/d5 via GitHub
Pages; the code that makes it is this file and the page of the PDF viewer, site/viewer.html. The
definitions and main statements (definitions.html, and the clouds over marked words) are read from the
tracker's registry at build time (the public project D5, MATH-457), and the build needs the network
for them (EMBED_SET below).

Links into the paper. The drafts are compiled with hyperref's `destlabel`, so every \\label is a named
destination of the PDF under its own name (`thm:small`, `prop:reduction`, `sec:three`); sections
without a label keep hyperref's name (`section.N`); all sections of the drafts now have one. The viewer, viewer.html (EN, d5.pdf) and
ru/viewer.html (RU, d5-ru.pdf), pdf.js from cdnjs, opens at

    viewer.html#nameddest=thm:small        the statement with that label
    viewer.html#page=6                     a page
    viewer.html?file=d5-ru#nameddest=...   another PDF of paper/ (default: the page's language)

and the plain PDF takes the same fragments (paper/d5.pdf#nameddest=thm:small). In page texts a
reference is written [[label]] ("Thm. 5.4", linked to the viewer at the statement), [[label|#]]
(the number alone, "5.4", for prose: "теоремы [[thm:exp3plus|#]]"), [[label|text]] or [[label|##]] (the
number, not linked: inside another link); in code,
paper_link(label, lang, text). Numbers and pages come from the .aux of the build, never from this
file, and the build stops if a label is not in both drafts. Links to the code and data go to a
pinned commit of this repository through gh(path, text, symbol), which stops the build if the file
(or the declaration) is not there.

Two languages from one source, as in the site of the metalibrary (ispacex/meta-rapacious,
site/build_site.py, whose page shell this is): every text is written twice, side by side, as
t(ru, en); English pages at the root, Russian ones in ru/ under the same file names; hreflang
links to the twin, an EN/RU switch, a System/Light/Dark switch and one search index for both
languages in which every page names its `lang`.
"""
import datetime
import hashlib
import html
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

import blueprint  # site/blueprint.py

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent

args = sys.argv[1:]
DIRS = {}
# --blueprint BLUEPRINT_DIR (optional): the leanblueprint pages built by plasTeX from
# `site/blueprint.py src --paper PAPER_DIR BLUEPRINT_DIR` (BLUEPRINT_DIR/web/, find.html); they go to
# blueprint/ of the site. Without it blueprint.html has no link to them.
BLUEPRINT = None
if "--blueprint" in args:
    i = args.index("--blueprint")
    if i + 1 >= len(args):
        sys.exit("usage: build_site.py --paper PAPER_DIR --kernel KERNEL_DIR [--blueprint BLUEPRINT_DIR] [OUT_DIR]")
    BLUEPRINT = pathlib.Path(args[i + 1]).resolve()
    del args[i:i + 2]
for flag in ("--paper", "--kernel"):
    if flag not in args or args.index(flag) + 1 >= len(args):
        sys.exit("usage: build_site.py --paper PAPER_DIR --kernel KERNEL_DIR [--blueprint BLUEPRINT_DIR] [OUT_DIR]")
    i = args.index(flag)
    DIRS[flag] = pathlib.Path(args[i + 1]).resolve()
    del args[i:i + 2]
PAPER, KERNEL = DIRS["--paper"], DIRS["--kernel"]
OUT = pathlib.Path(args[0]) if args else HERE / "out"

LANGS = ("ru", "en")
SITE_TITLE = {"ru": "Метабелевы группы и смежные задачи", "en": "Metabelian groups and related problems"}
REPO = "https://github.com/ispacex/dimension-subrings"
PDF = {"en": "d5", "ru": "d5-ru"}  # paper/<name>.pdf of each language
NEWPAPER = "metabelian"  # paper/<name>.tex: the new paper (D5-53), compiled and linked if PAPER has it
PREPRINT = "d5-preprint"  # paper/<name>.tex: the concise preprint, compiled and shown only if PAPER has it
ARXIV_ID = None  # e.g. "2611.01234" once the preprint is on arXiv: paper.html then links to arxiv.org/abs/<id>


def git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True)


# Links to the code and data name a commit, so that what a number rests on stays where it was: the
# last commit that touched the code, the data or the Lean files (a commit of main when the site is
# built from main).
PIN = git("log", "-1", "--format=%H", "--", "compute", "groups", "notes", "scripts").stdout.strip()

# The kernel document comes from another repository (GitLab); its link names the commit read.
KERNEL_REPO = "https://gitlab.com/ispacex/cflint-fast-core"
KERNEL_DOC = {"en": "docs/analysis.md", "ru": "docs/analysis.ru.md"}
KERNEL_PIN = subprocess.run(["git", "-C", str(KERNEL), "log", "-1", "--format=%H", "--", *KERNEL_DOC.values()],
                            capture_output=True, text=True).stdout.strip()
# Paths in the document's code (`gpu/stdmono.py`, `results/c5/carrier/`) link to the repository at the
# commit the page is built from.
KERNEL_HEAD = subprocess.run(["git", "-C", str(KERNEL), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
KERNEL_FILES = set(subprocess.run(["git", "-C", str(KERNEL), "ls-tree", "-r", "--name-only", "HEAD"],
                                  capture_output=True, text=True).stdout.split())
if not KERNEL_PIN:
    sys.exit(f"{KERNEL}: not a checkout of cflint-fast-core with {' and '.join(KERNEL_DOC.values())}")


# Submodules whose files the site links to: the link goes to the submodule's own repository at the
# commit the submodule is pinned to at PIN (the submodule must be checked out: `git submodule update
# --init groups`).
SUBMODULES = {"groups": "https://github.com/ispacex/group-dimension"}


def gh(path, text, symbol=None):
    """A link to path (a file or a directory) of this repository at PIN; with symbol, to the line of
    the first `def symbol`/`theorem symbol`/... in the file. Stops the build if either is missing.
    A path inside a submodule (SUBMODULES) links to the submodule's repository at its pinned commit."""
    top, _, rest = path.partition("/")
    if top in SUBMODULES and rest:
        entry = git("ls-tree", PIN, top).stdout.split()  # <mode> commit <sha>\t<path>
        if len(entry) < 3 or entry[1] != "commit":
            sys.exit(f"gh(): {top} is not a submodule in {REPO} at {PIN[:7]}")
        repo, pin, rel = SUBMODULES[top], entry[2], rest

        def g(*a):
            return subprocess.run(["git", "-C", str(ROOT / top), *a], capture_output=True, text=True)
    else:
        repo, pin, rel, g = REPO, PIN, path, git
    kind = g("cat-file", "-t", f"{pin}:{rel}").stdout.strip()
    if kind not in ("blob", "tree"):
        sys.exit(f"gh(): {rel} is not in {repo} at {pin[:7]}"
                 + (f" (is the submodule {top} checked out?)" if repo != REPO else ""))
    href = f"{repo}/{'blob' if kind == 'blob' else 'tree'}/{pin}/{rel}"
    if symbol:
        lines = g("show", f"{pin}:{rel}").stdout.splitlines()
        pat = re.compile(r"^\s*(?:@\[[^\]]*\]\s*)?(?:private\s+|noncomputable\s+|protected\s+)*"
                         r"(?:theorem|lemma|def|abbrev|instance|structure|class)\s+" + re.escape(symbol) + r"(?![\w'])")
        at = [k for k, ln in enumerate(lines, 1) if pat.match(ln)]
        if not at:
            sys.exit(f"gh(): no declaration {symbol} in {rel} at {pin[:7]}")
        href += f"#L{at[0]}"
    return f'<a href="{href}">{text}</a>'

NAV = [("index.html", "Главная", "Home"), ("open.html", "Открытые вопросы", "Open questions"),
       ("kourovka.html", "Коуровская тетрадь", "Kourovka Notebook"),
       ("d5.html", "История D₅", "D₅ story"), ("coverage.html", "Карта покрытия", "Coverage map"),
       ("results.html", "Результаты", "Results"), ("definitions.html", "Определения", "Definitions"),
       ("blueprint.html", "Blueprint", "Blueprint"),
       ("computations.html", "Вычисления", "Computations"),
       ("kernel.html", "Быстрое ядро", "Fast kernel"),
       ("timeline.html", "Хронология", "Timeline"),
       ("ai.html", "ИИ в проекте", "AI in the project"),
       ("paper.html", "Статья", "Paper"), ("search.html", "Поиск", "Search")]

# Colours: as on the metalibrary site, plus three for the status of a result: computer (--cmp),
# paper (--ppr), both (--both), open (--amb). The SVG pictures use the same custom properties, so
# they follow the theme.
DARK = """--ink:#e6e9ee; --muted:#a3adb9; --line:#38414c; --bg:#14181d; --soft:#1c2128; --bad:#4a2620;
        --badink:#ffb4a2; --ok:#1f3a27; --amb:#4a3d1c; --acc:#7fb0ec; --sel:rgba(127,176,236,.2);
        --cmp:#2f6b45; --ppr:#2f5687; --both:#2c6a72; --open:#7a5d1e; --cellink:#f2f4f7;
        --veil:rgba(0,0,0,.6); --imgpad:6px; color-scheme:dark;"""
CSS = """
:root { --ink:#1f2933; --muted:#52606d; --line:#d9dee5; --bg:#ffffff; --soft:#f4f6f9;
        --bad:#fde8e4; --badink:#a33a1f; --ok:#e7f4ea; --amb:#fff3d6; --acc:#2e6db4; --sel:rgba(46,109,180,.12);
        --cmp:#9fd3ad; --ppr:#a9c6ec; --both:#98d4d6; --open:#f3d38a; --cellink:#1f2933;
        --veil:rgba(15,20,30,.35); --imgpad:0; color-scheme:light; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { """ + DARK + """ } }
:root[data-theme="dark"] { """ + DARK + """ }
"""
CSS += """* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font:16px/1.55 -apple-system, "Segoe UI", Roboto, "DejaVu Sans", sans-serif; }
header { border-bottom:1px solid var(--line); background:var(--soft); }
header .wrap { padding-top:.7rem; padding-bottom:.8rem; }
header .top { display:flex; flex-wrap:wrap; align-items:center; gap:.5rem 1rem; margin-bottom:.6rem; }
header .title { font-weight:600; color:var(--ink); text-decoration:none; }
header .tools { display:flex; align-items:center; gap:.6rem; margin-left:auto; }
.lang { display:inline-flex; border:1px solid var(--line); border-radius:6px; overflow:hidden; font-size:.85rem; line-height:1.6; }
.lang a, .lang strong { padding:0 .6em; text-decoration:none; }
.lang a { color:var(--acc); background:var(--bg); }
.lang strong { background:var(--acc); color:var(--bg); }
.lang > * + * { border-left:1px solid var(--line); }
.theme { display:inline-flex; border:1px solid var(--line); border-radius:6px; overflow:hidden; font-size:.85rem; line-height:1.6; }
.theme button { display:inline-flex; align-items:center; height:1.6em; margin:0; padding:0 .5em; border:0; border-radius:0;
        background:var(--bg); color:var(--muted); font:inherit; cursor:pointer; }
.theme button + button { border-left:1px solid var(--line); }
.theme button:hover { color:var(--acc); }
.theme button:focus-visible { outline:2px solid var(--acc); outline-offset:-2px; }
.theme button[aria-pressed="true"] { background:var(--acc); color:var(--bg); }
.theme svg { width:1em; height:1em; fill:none; stroke:currentColor; stroke-width:2; stroke-linecap:round; }
html:not(.js) .theme { display:none; }
#nav-palette, #nav-open { --p-bg:var(--bg); --p-fg:var(--ink); --p-line:var(--line); --p-sel:var(--sel);
        --p-mark:var(--acc); --p-veil:var(--veil); }
nav { display:flex; flex-wrap:wrap; gap:.4rem; }
nav a { color:var(--acc); text-decoration:none; white-space:nowrap; font-size:.92rem; line-height:1.5;
        padding:.15em .65em; border:1px solid var(--line); border-radius:6px; background:var(--bg); }
nav a:hover, nav a:focus-visible { border-color:var(--acc); }
nav a.cur { background:var(--acc); border-color:var(--acc); color:var(--bg); font-weight:600; }
@media (max-width:520px) { nav { gap:.3rem; } nav a { font-size:.85rem; padding:.1em .5em; } }
.wrap { max-width:1100px; margin:0 auto; padding:.9rem 16px; }
h1 { font-size:1.6rem; margin:.6rem 0 .8rem; } h2 { font-size:1.25rem; margin-top:2rem; }
a { color:var(--acc); } .muted { color:var(--muted); } small { color:var(--muted); }
.tw { overflow-x:auto; margin:1rem 0; border:1px solid var(--line); border-radius:6px; position:relative; }
table { border-collapse:collapse; width:100%; font-size:.9rem; font-variant-numeric:tabular-nums; }
th, td { border-bottom:1px solid var(--line); padding:.3rem .55rem; text-align:center; vertical-align:top; }
th { background:var(--soft); position:sticky; top:0; }
td.l, th.l { text-align:left; } td.r, th.r { text-align:right; }
.box { border-left:4px solid var(--acc); background:var(--soft); padding:.7rem 1rem; margin:1rem 0; border-radius:0 6px 6px 0; }
code { background:var(--soft); padding:0 .25em; border-radius:3px; }
footer { border-top:1px solid var(--line); margin-top:3rem; }
.tag { display:inline-block; font-size:.78rem; line-height:1.5; padding:0 .45em; border-radius:4px; white-space:nowrap;
       color:var(--cellink); border:1px solid var(--line); }
.tag.c { background:var(--cmp); } .tag.p { background:var(--ppr); } .tag.cp { background:var(--both); }
.tag.o { background:var(--open); } .tag.l { background:var(--soft); color:var(--ink); }
.tag.k { background:var(--soft); color:var(--ink); border:1px dashed var(--ink); }
.kstats { display:flex; flex-wrap:wrap; gap:.5rem; margin:1rem 0; }
.kstat { display:flex; flex-direction:column; min-width:7.5rem; padding:.4rem .7rem; border:1px solid var(--line); border-radius:6px;
        text-decoration:none; color:var(--ink); background:var(--soft); } .kstat:hover { border-color:var(--acc); }
.kstat .big { font-size:1.4rem; font-weight:600; font-variant-numeric:tabular-nums; } .kstat span + span { font-size:.85rem; color:var(--muted); }
.kctl { display:flex; flex-wrap:wrap; gap:.5rem; margin:1rem 0 .3rem; position:sticky; top:0; background:var(--bg); padding:.4rem 0; z-index:2; }
.kctl input { flex:1 1 18em; padding:.45em .6em; font-size:1em; border:1px solid var(--line); border-radius:6px; background:var(--bg); color:var(--ink); }
.kctl select { padding:.4em; font-size:.92em; border:1px solid var(--line); border-radius:6px; background:var(--bg); color:var(--ink); }
.kp { border:1px solid var(--line); border-radius:6px; padding:.6rem .9rem; margin:.7rem 0; }
.kp header { display:flex; flex-wrap:wrap; align-items:baseline; gap:.3rem .5rem; margin-bottom:.3rem; }
.kp .kn { font-weight:700; font-size:1.05rem; text-decoration:none; } .kp .ka { margin-left:auto; color:var(--muted); font-size:.88rem; font-style:italic; }
.kp p { margin:.35rem 0; } .kp .kst { overflow-x:auto; }
.kans, .knote { border-left:3px solid var(--line); padding:.1rem .7rem; margin:.5rem 0; font-size:.94rem; overflow-x:auto; }
.knote { border-left-color:var(--acc); background:var(--soft); } .kl { font-size:.8rem; color:var(--muted); text-transform:uppercase; letter-spacing:.03em; }
.kmark { color:var(--badink); font-weight:700; margin-right:.1em; }
.tag.kst-open { background:var(--open); } .tag.kst-partial { background:var(--ppr); } .tag.kst-solved { background:var(--cmp); }
.tag.kai-ok { background:var(--both); } .tag.kai-un { background:var(--bad); color:var(--badink); } .tag.kai-m { background:var(--soft); border:1px dashed var(--ink); }
.tag[class*="kn-"] { background:var(--soft); color:var(--acc); border:1px solid var(--acc); }
#kmore { padding:.4em 1.2em; font-size:1em; border:1px solid var(--acc); border-radius:6px; background:var(--bg); color:var(--acc); cursor:pointer; }
ul.klog { list-style:none; padding-left:0; } ul.klog .d { color:var(--muted); font-variant-numeric:tabular-nums; margin-right:.5em; }
figure.scene { margin:1rem 0; } figure.scene iframe { border:0; width:100%; max-width:640px; aspect-ratio:640/460; height:auto; display:block; }
figure.scene figcaption { font-size:.88rem; color:var(--muted); margin-top:.3rem; }
dl.terms dt { font-weight:600; margin-top:.8rem; } dl.terms dd { margin:.2rem 0 0 1.2rem; } dl.terms dd p { margin:.2rem 0; }
div.claim { margin:.9rem 0; } div.claim > p:first-child { margin-bottom:.2rem; } div.claim .st { margin-left:1.2rem; }
p.mt { font-size:.82rem; color:var(--muted); font-style:italic; margin:.15rem 0 0; }
.cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(15rem,1fr)); gap:.8rem; margin:1rem 0; }
.card { border:1px solid var(--line); border-radius:8px; padding:.7rem .9rem; background:var(--soft); }
.card h3 { margin:.1rem 0 .4rem; font-size:1rem; } .card .big { font-size:1.35rem; font-weight:600; }
.card p { margin:.3rem 0; font-size:.92rem; }
.fig { overflow-x:auto; margin:1rem 0; } .fig svg { display:block; max-width:100%; height:auto; }
svg text { fill:var(--ink); font:12px -apple-system, "Segoe UI", Roboto, "DejaVu Sans", sans-serif; }
svg .muted { fill:var(--muted); } svg .cell { stroke:var(--bg); stroke-width:2; }
svg .k-c { fill:var(--cmp); } svg .k-p { fill:var(--ppr); } svg .k-cp { fill:var(--both); } svg .k-o { fill:var(--open); }
svg .k-n { fill:var(--soft); } svg .k-x { fill:url(#hatch); } svg .hl { fill:none; stroke:var(--ink); stroke-width:1.5; }
svg .bar { fill:var(--acc); opacity:.75; } svg .bar0 { fill:var(--ok); } svg .axis { stroke:var(--line); }
svg .ct { fill:var(--cellink); font-size:11px; }
ol.tl { list-style:none; padding:0; border-left:2px solid var(--line); margin-left:.4rem; }
ol.tl li { position:relative; padding:0 0 .9rem 1.1rem; }
ol.tl li::before { content:""; position:absolute; left:-.42rem; top:.45rem; width:.7rem; height:.7rem; border-radius:50%;
       background:var(--acc); border:2px solid var(--bg); }
.kernel h2, .kernel h3, .kernel h4 { scroll-margin-top:1rem; } .kernel h4 { font-size:1rem; }
.kernel th, .kernel td { text-align:left; } .kernel .katex-display { overflow-x:auto; overflow-y:hidden; padding:.2rem 0; }
.kernel pre { background:var(--soft); padding:.6rem .8rem; border-radius:6px; overflow-x:auto; font-size:.88rem; }
.kernel pre code { padding:0; } .kernel blockquote { border-left:4px solid var(--line); margin:1rem 0; padding:0 1rem; color:var(--muted); }
aside.side { display:none; }
@media (min-width:1180px) {
  body.has-side .wrap { max-width:1420px; }
  main.has-side { display:grid; grid-template-columns:minmax(0,1fr) 250px; gap:2.2rem; align-items:start; }
  .has-side .toc-inline { display:none; }
  aside.side { display:block; position:sticky; top:1rem; max-height:calc(100vh - 2rem); overflow-y:auto; margin-top:1.2rem;
         font-size:.86rem; line-height:1.35; border-left:1px solid var(--line); padding:.2rem 0 .2rem .9rem; }
  aside.side p { margin:0 0 .5rem; color:var(--muted); font-weight:600; text-transform:uppercase; letter-spacing:.04em; font-size:.75rem; }
  aside.side ol { list-style:none; margin:0; padding:0; }
  aside.side li { margin:.18rem 0; }
  aside.side li.l2 { margin-top:.65rem; font-weight:600; }
  aside.side li.l3 { padding-left:.7rem; }
  aside.side a { color:var(--muted); text-decoration:none; display:block; border-left:2px solid transparent; margin-left:calc(-.9rem - 1px); padding-left:calc(.9rem - 1px); }
  aside.side li.l3 a { margin-left:calc(-1.6rem - 1px); padding-left:calc(1.6rem - 1px); }
  aside.side a:hover { color:var(--acc); }
  aside.side a.on { color:var(--acc); border-left-color:var(--acc); }
}
p.lead { font-size:1.05rem; }
.kernel .ref:target { background:var(--sel); border-radius:3px; } .kernel .ref { scroll-margin-top:1rem; }
ol.toc { list-style:none; padding-left:0; } ol.toc > li { margin:.55rem 0; } ol.toc ul { margin:.2rem 0 0; padding-left:1.4rem; }
ol.toc .stm { font-size:.88rem; margin:.15rem 0 0 1.4rem; } ol.toc .stm > span { white-space:nowrap; }
ol.toc .stm > span .muted { white-space:normal; }
ol.tl .d { font-weight:600; } ol.tl ul { margin:.2rem 0 0; padding-left:1.1rem; }
.bpf { margin:1rem 0 .4rem; display:grid; gap:.45rem; }
html:not(.js) .bpf { display:none; }
.bpf .fg { display:flex; flex-wrap:wrap; align-items:center; gap:.35rem; }
.bpf .fl { font-size:.85rem; color:var(--muted); font-weight:600; min-width:6.5rem; }
.bpf button { font:inherit; font-size:.85rem; line-height:1.5; padding:.1em .6em; border:1px solid var(--line); border-radius:999px;
        background:var(--bg); color:var(--ink); cursor:pointer; }
.bpf button:hover { border-color:var(--acc); }
.bpf button:focus-visible { outline:2px solid var(--acc); outline-offset:1px; }
.bpf button[aria-pressed="true"] { background:var(--acc); border-color:var(--acc); color:var(--bg); }
.bpf button .n { color:var(--muted); margin-left:.1em; font-variant-numeric:tabular-nums; }
.bpf button[aria-pressed="true"] .n { color:inherit; opacity:.85; }
.bpf button.zero:not([aria-pressed="true"]) { opacity:.5; }
.bpf .fs { display:flex; flex-wrap:wrap; align-items:center; gap:.6rem; font-size:.85rem; color:var(--muted); }
.bpf .fs button.all { border-radius:6px; }
.bpf .fs button.all:disabled { opacity:.5; cursor:default; }
@media (max-width:520px) { .bpf .fl { min-width:100%; } }
tr.bpf-hide { display:none; }
"""

KATEX = """<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/copy-tex.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"
 onload="renderMathInElement(document.body,{delimiters:[{left:'$$',right:'$$',display:true},{left:'$',right:'$',display:false}],
 macros:{'\\\\D':'\\\\Delta','\\\\Z':'\\\\mathbb{Z}'},ignoredTags:['script','noscript','style','textarea','pre','code','svg'],ignoredClasses:['knomath']})"></script>"""


def plain(s):
    """Text for <title>: no KaTeX there."""
    for a, b in (("\\gamma", "γ"), ("\\le", "≤"), ("_5", "₅"), ("_4", "₄"), ("_n", "ₙ"), ("^", ""), ("$", ""), ("\\", "")):
        s = s.replace(a, b)
    return s


PAGES = []  # (lang, file, title, body) of every page, for the search index
ORIGIN = "https://ispacex.github.io"
BASE = "/d5/"  # where GitHub Pages serves the site
SECTION = {"ru": "Метабелевы группы", "en": "Metabelian groups"}


def url(lang, fn):
    return BASE + ("ru/" if lang == "ru" else "") + ("" if fn == "index.html" else fn)


# Link previews (Telegram and the like): Open Graph tags on every page. The image is one card per
# language, site/og-<lang>.png, drawn by site/og_card.py (run it again when the title changes); the
# description is the page's first paragraph when it has no formulas, else the site's.
SITE_DESC = {"ru": "Размерные подгруппы метабелевых групп и смежные задачи теории групп; Коуровская тетрадь, "
                   "история задачи 20.84 (решена). Доказательства, вычисления, черновики статей.",
             "en": "Dimension subgroups of metabelian groups and related problems of group theory; the Kourovka "
                   "notebook, the story of Problem 20.84 (solved). Proofs, computations, paper drafts."}


def blurb(lang, body):
    m = re.search(r"<p>(.*?)</p>", body, re.S)
    text = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))) if m else ""
    text = " ".join(text.split())
    if len(text) < 60 or "$" in text or "\\" in text:
        return SITE_DESC[lang]
    return text if len(text) <= 200 else text[:200].rsplit(" ", 1)[0] + "…"


def og_tags(lang, fn, title, desc):
    d = html.escape(desc)
    return (f'\n<meta name="description" content="{d}">'
            f'\n<meta property="og:type" content="website">'
            f'\n<meta property="og:site_name" content="{html.escape(plain(SITE_TITLE[lang]))}">'
            f'\n<meta property="og:title" content="{html.escape(title)}">'
            f'\n<meta property="og:description" content="{d}">'
            f'\n<meta property="og:url" content="{ORIGIN}{url(lang, fn)}">'
            f'\n<meta property="og:locale" content="{"ru_RU" if lang == "ru" else "en_US"}">'
            f'\n<meta property="og:image" content="{ORIGIN}{BASE}og-{lang}.png">'
            f'\n<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
            f'\n<meta name="twitter:card" content="summary_large_image">')


PLACEHOLDER = {"ru": "Куда идём? например: 3^9, Тахара, ранг 5", "en": "Where to? for example: 3^9, Tahara, rank 5"}


def palette(lang):
    return (f'<script src="/sitesearch/palette.js" data-index="{BASE}nav-index.json" data-mount="header .pal" '
            f'data-search="{url(lang, "search.html")}" data-search-index="{BASE}search-index.json" '
            f'data-placeholder="{PLACEHOLDER[lang]}" data-symbols="true" defer></script>')


FOOTER = {
    "ru": """Размерные подгруппы метабелевых групп и смежные задачи; раньше&nbsp;— задача 20.84 Коуровской тетради (решена).
Состояние на {date}. Код и данные — <a href="{repo}">ispacex/dimension-subrings</a>.
Распределённые вычислительные мощности щедро предоставлены <a href="https://boinc.berkeley.edu/">BOINC</a>.
Проект поддержан программой <a href="https://www.anthropic.com/news/ai-for-science-program">Claude AI for Science</a> (Anthropic).<br>
Раздел <a href="https://ispacex.github.io/ru/math/">«Математика»</a> на ispacex.github.io.""",
    "en": """Dimension subgroups of metabelian groups and related problems; formerly Problem 20.84 of the Kourovka notebook (solved).
As of {date}. Code and data: <a href="{repo}">ispacex/dimension-subrings</a>.
Distributed computing power generously provided by <a href="https://boinc.berkeley.edu/">BOINC</a>.
The project is supported by the <a href="https://www.anthropic.com/news/ai-for-science-program">Claude AI for Science</a> program (Anthropic).<br>
Part of <a href="https://ispacex.github.io/math/">Mathematics</a> at ispacex.github.io.""",
}
CONTACT = {"ru": 'Связаться с нами: <a href="https://vissi.su">vissi.su</a>',
           "en": 'Contact: <a href="https://vissi.su">vissi.su</a>'}

THEME_KEY = "d5-theme"
THEME_HEAD = ("<script>(function(d){d.classList.add('js');try{var t=localStorage.getItem('" + THEME_KEY + "');"
              "if(t==='light'||t==='dark')d.setAttribute('data-theme',t)}catch(e){}})(document.documentElement)</script>")
THEME_BODY = """<script>(function(){var d=document.documentElement,K='""" + THEME_KEY + """',
b=document.querySelectorAll('.theme button');
function show(){var t=d.getAttribute('data-theme')||'system';
for(var i=0;i<b.length;i++)b[i].setAttribute('aria-pressed',b[i].getAttribute('data-t')===t?'true':'false')}
function set(t){if(t==='light'||t==='dark')d.setAttribute('data-theme',t);else{t='system';d.removeAttribute('data-theme')}show();return t}
for(var i=0;i<b.length;i++)b[i].addEventListener('click',function(){var t=set(this.getAttribute('data-t'));
try{if(t==='system')localStorage.removeItem(K);else localStorage.setItem(K,t)}catch(e){}});
addEventListener('storage',function(e){if(e.key===K)set(e.newValue)});show()})()</script>"""
THEMES = (("system", "как в системе", "system",
           '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/>'),
          ("light", "светлая", "light",
           '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4'
           'M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
          ("dark", "тёмная", "dark", '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>'))


def theme_switch(lang):
    li = 1 if lang == "ru" else 2
    word = "Тема" if lang == "ru" else "Theme"
    return (f'<span class="theme" role="group" aria-label="{word}">' + "".join(
        f'<button type="button" data-t="{th[0]}" aria-pressed="{"true" if th[0] == "system" else "false"}" '
        f'aria-label="{word}: {th[li]}" title="{word}: {th[li]}">'
        f'<svg viewBox="0 0 24 24" aria-hidden="true">{th[3]}</svg></button>' for th in THEMES) + "</span>")


# The filters of blueprint.html (MATH-316). Within a facet the chosen values are alternatives, the facets
# combine; none chosen in a facet = all. The count of a button is the number of rows it would show with
# the other facet as chosen. The choice is in the hash (#type=theorem,lemma&status=lean), so a filtered
# view can be linked; a hash that is not a choice (#b-thm-small: a row) is left alone.
BP_FILTER_JS = """<script>(function(){var bar=document.getElementById('bpf'),tb=document.getElementById('bpt');if(!bar||!tb)return;
var rows=[].slice.call(tb.tBodies[0].rows),groups=[].slice.call(bar.querySelectorAll('.fg')),all=bar.querySelector('.all'),
st=bar.querySelector('[role=status]'),of=bar.getAttribute('data-of'),F=groups.map(function(g){return g.getAttribute('data-f')}),sel={};
var none=document.createElement('p');none.className='muted';none.hidden=true;none.textContent='__NONE__';tb.parentNode.parentNode.insertBefore(none,tb.parentNode.nextSibling);
function dec(){var h=location.hash.slice(1);try{return decodeURIComponent(h)}catch(e){return h}}
function ok(r,skip){for(var i=0;i<F.length;i++){var f=F[i],s=sel[f];if(f!==skip&&s.length&&s.indexOf(r.getAttribute('data-'+f))<0)return false}return true}
function apply(){var n=0;rows.forEach(function(r){var v=ok(r);r.classList.toggle('bpf-hide',!v);n+=v});
groups.forEach(function(g){var f=g.getAttribute('data-f');[].forEach.call(g.querySelectorAll('button'),function(b){var v=b.getAttribute('data-v'),
c=rows.filter(function(r){return r.getAttribute('data-'+f)===v&&ok(r,f)}).length;b.setAttribute('aria-pressed',sel[f].indexOf(v)>=0?'true':'false');
b.querySelector('.n').textContent=c;b.classList.toggle('zero',!c)})});
var any=F.some(function(f){return sel[f].length});all.disabled=!any;none.hidden=n>0;tb.parentNode.hidden=!n;
st.textContent=any?'__SHOWN__ '+n+' '+of+' '+rows.length:''}
function hash(){return F.filter(function(f){return sel[f].length}).map(function(f){return f+'='+sel[f].join(',')}).join('&')}
function read(){var h=dec(),m={};F.forEach(function(f){sel[f]=[]});
if(!/^(type|status)=/.test(h))return;h.split('&').forEach(function(p){var kv=p.split('=');if(F.indexOf(kv[0])>=0)m[kv[0]]=(kv[1]||'').split(',').filter(Boolean)});
F.forEach(function(f){var vs=[].map.call(bar.querySelectorAll('[data-f="'+f+'"] button'),function(b){return b.getAttribute('data-v')});
sel[f]=(m[f]||[]).filter(function(v){return vs.indexOf(v)>=0})})}
function write(){var h=hash();if(history.replaceState)history.replaceState(null,'',h?'#'+h:location.pathname+location.search);else location.hash=h}
groups.forEach(function(g){var f=g.getAttribute('data-f');g.addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;
var v=b.getAttribute('data-v'),i=sel[f].indexOf(v);if(i<0)sel[f].push(v);else sel[f].splice(i,1);write();apply()})});
all.addEventListener('click',function(){F.forEach(function(f){sel[f]=[]});write();apply();bar.querySelector('button[data-v]').focus()});
window.addEventListener('hashchange',function(){var h=dec(),r=h&&document.getElementById(h);
if(/^(type|status)=/.test(h)||!h){read();apply()}else if(r&&r.classList.contains('bpf-hide')){F.forEach(function(f){sel[f]=[]});apply();r.scrollIntoView()}});
read();apply()})()</script>"""
# The contents on the right of a long page (as on ispacex.github.io/gap/findings.html): sticky, shown
# from 1180px on, the section being read marked as the page scrolls.
SIDE_JS = """<script>(function(){var a=document.querySelectorAll('aside.side a');if(!a.length||!('IntersectionObserver' in window))return;
var m={},h=[],cur=null;for(var i=0;i<a.length;i++){var id=decodeURIComponent(a[i].getAttribute('href').slice(1)),e=document.getElementById(id);if(e){m[id]=a[i];h.push(e)}}
function mark(id){if(cur)cur.classList.remove('on');cur=m[id]||null;if(cur){cur.classList.add('on');
var t=cur.closest('aside'),r=cur.getBoundingClientRect(),q=t.getBoundingClientRect();if(r.top<q.top||r.bottom>q.bottom)cur.scrollIntoView({block:'nearest'})}}
function pick(){var best=h[0];for(var i=0;i<h.length;i++){if(h[i].getBoundingClientRect().top<=window.innerHeight*0.25)best=h[i];else break}mark(best.id)}
var o=new IntersectionObserver(pick,{rootMargin:'0px 0px -70% 0px'});for(var i=0;i<h.length;i++)o.observe(h[i]);
addEventListener('scroll',function(){if(window.scrollY+window.innerHeight>=document.documentElement.scrollHeight-2)mark(h[h.length-1].id)},{passive:true});pick()})()</script>"""


# ---------------------------------------------------------------------------------------------
# kourovka.html (MATH-526): every problem of the Kourovka Notebook with its statement, status and who
# solved it, by people or with AI, in the manner of T. Tao's "AI contributions to Erdős problems".
# Two sources, both in site/:
#   kourovka-problems.json  made by site/kourovka.py from the Notebook's LaTeX (arXiv:1401.0300): the
#                           statements, authors, answers, the Notebook's own marks (* solved, # an
#                           unverified AI solution) and the AI flags read off the editors' comments;
#   kourovka.json           ours, by hand, weekly: notes on single problems (solutions not yet in the
#                           Notebook, the tools behind the AI solutions, our own work on 20.84), the AI
#                           groups, the search queries and the update log.
# The page is a search over the problems in the reader's browser (the data are one JSON file served next
# to it); check_kourovka() stops the build on a malformed note or one about a problem the Notebook lacks.

KOUROVKA = HERE / "kourovka.json"
KOUROVKA_PROBLEMS = HERE / "kourovka-problems.json"
KOUROVKA_URL = "https://arxiv.org/abs/1401.0300"
# The tracker's own files are in site/, which PIN does not follow: their links name the last commit
# that touched them (a commit of main when the site is built from main).
KOUROVKA_FILES = ("site/kourovka.py", "site/kourovka.json", "site/kourovka-problems.json")
KOUROVKA_PIN = git("log", "-1", "--format=%H", "--", *KOUROVKA_FILES).stdout.strip()


def kgh(path):
    if path not in KOUROVKA_FILES or not KOUROVKA_PIN:
        sys.exit(f"kgh(): {path} is not a tracker file, or no commit touches them")
    return f'<a href="{REPO}/blob/{KOUROVKA_PIN}/{path}">{path}</a>'
KOUROVKA_SITE = "https://kourovkanotebookorg.wordpress.com/"
NOTE_KINDS = {"recent": ("Решение вне тетради", "Solution not yet in the Notebook"),
              "ai": ("ИИ: подробности", "AI: details"), "self": ("Наша работа", "Our work"),
              "partial": ("Частичный результат", "Partial result"), "formal": ("Формализация", "Formalization"),
              "dispute": ("Оспорено", "Disputed"), "withdrawn": ("Отозвано", "Withdrawn"), "literature": ("Найдено в литературе", "Found in the literature")}


def check_kourovka(d, probs):
    bad = []
    nums = {p["n"] for p in probs["problems"]}
    for e in d["notes"]:
        p = e.get("problem", "?")
        if p not in nums:
            bad.append(f"note on {p}: no such problem in {probs['source']}")
        if e.get("kind") not in NOTE_KINDS:
            bad.append(f"note on {p}: kind {e.get('kind')!r} not in {', '.join(NOTE_KINDS)}")
        if not re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", e.get("date", "")):
            bad.append(f"note on {p}: date")
        if not all(e.get("text", {}).get(l) for l in LANGS):
            bad.append(f"note on {p}: text needs ru and en")
        if not e.get("sources") or not all(re.match(r"https://", x.get("url", "")) and x.get("text") for x in e["sources"]):
            bad.append(f"note on {p}: sources, each with text and an https URL")
    for g in d.get("ai_groups", []):
        if not (g.get("name") and all(g.get("system", {}).get(l) for l in LANGS) and g.get("sources")):
            bad.append(f"AI group {g.get('name')}: name, system (ru, en), sources")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d.get("checked", "")):
        bad.append("checked: the day of the last check")
    if bad:
        sys.exit("site/kourovka.json:\n  " + "\n  ".join(bad))


def kourovka_text(s):
    """Our own text: $...$ kept for KaTeX; [text](https://...) becomes a link."""
    s = html.escape(s, quote=False)
    return re.sub(r"\[([^\]]+)\]\((https://[^)\s]+)\)", lambda m: f'<a href="{html.escape(html.unescape(m[2]))}">{m[1]}</a>', s)


KOUROVKA_JS = r"""<script>
(function(){
var L=document.documentElement.lang==='ru'?'ru':'en', T=JSON.parse(document.getElementById('k-ui').textContent),
    NOTES=JSON.parse(document.getElementById('k-notes').textContent), DATA=null, ITEMS=[], shown=0, PAGE=40, list=[];
var $=function(id){return document.getElementById(id)};
function norm(s){return s.toLowerCase().replace(/<[^>]+>/g,' ').replace(/\\[a-z]+/gi,' ').replace(/[{}$^_]/g,' ')
  .normalize('NFD').replace(/[̀-ͯ]/g,'').replace(/\s+/g,' ')}
function ed(p){return T.ed[p.ed]||''}
function noteAI(p){return (NOTES[p.n]||[]).some(function(n){return n.ai})}
function nbAI(p){return p.ai.some(function(a){return a!=='ai_cited'})}
function human(p){return p.status==='solved'&&!nbAI(p)&&!noteAI(p)}
var NEWK={recent:1,partial:1,formal:1,ai:1,literature:1};
function rdate(p){var r=p.status!=='open'&&p.solved_on?p.solved_on.date:'';
  (NOTES[p.n]||[]).forEach(function(n){if(NEWK[n.kind]&&n.date>r)r=n.date});return r}
function when(p){var r=p.solved_on;if(!r)return '';var y=r.date.slice(0,4),d=r.date.length===7&&y>='2026'?T.months[+r.date.slice(5)-1]+' '+y:y;
  var esc=function(x){return x.replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;')};
  return ' <span class="muted kwhen" title="'+esc(T.solved_src[r.source]+': '+r.ref)+'">'+T.solved_on.replace('{d}',d)+'</span>'}
function badge(p){var s='<span class="tag kst-'+p.status+'">'+T.status[p.status]+'</span>'+when(p);
  if(p.ai.indexOf('ai_confirmed')>=0)s+=' <span class="tag kai-ok" title="'+T.ai_confirmed_t+'">'+T.ai_confirmed+'</span>';
  if(p.ai.indexOf('ai_unverified')>=0)s+=' <span class="tag kai-un" title="'+T.ai_unverified_t+'">♯ '+T.ai_unverified+'</span>';
  if(p.ai.indexOf('ai_cited')>=0)s+=' <span class="tag kai-m" title="'+T.ai_cited_t+'">'+T.ai_cited+'</span>';
  (NOTES[p.n]||[]).forEach(function(n){s+=' <span class="tag kn-'+n.kind+'">'+T.kinds[n.kind]+'</span>'});
  return s}
function card(p){
  var h='<article class="kp" id="p'+p.n+'"><header><a class="kn" href="#'+p.n+'">'+(p.mark?'<span class="kmark">'+p.mark+'</span>':'')+p.n+'</a> '
   +'<span class="muted">'+ed(p)+(p.archive?' · '+T.archive:'')+'</span> '+badge(p)+'<span class="ka">'+p.authors+'</span></header>'
   +'<div class="kst">'+p.statement+'</div>';
  if(p.archived_parts)h+='<details class="kans"><summary>'+T.archived_parts+'</summary>'+p.archived_parts.statement+p.archived_parts.answer+'</details>';
  if(p.answer)h+='<div class="kans"><div class="kl">'+(p.status==='open'?T.comments:T.answer)+'</div>'+p.answer+'</div>';
  (NOTES[p.n]||[]).forEach(function(n){h+='<div class="knote kn-'+n.kind+'"><div class="kl">'+T.kinds[n.kind]+' · '+n.date+'</div>'+n.html+'</div>'});
  return h+'</article>'}
function filt(){
  if(!DATA)return;
  var q=norm($('kq').value).trim(), st=$('kstatus').value, ai=$('kai').value, e=$('ked').value, so=$('ksort').value;
  var words=q?q.split(' '):[], exact=/^\d+\.\d+$/.test(q)?q:null;
  list=ITEMS.filter(function(it){var p=it.p;
    if(st&&p.status!==st)return false;
    if(ai==='any'&&!p.ai.length&&!NOTES[p.n])return false;
    if(ai==='ai_note'&&!(noteAI(p)&&!nbAI(p)))return false;
    if(ai==='ai_cited'&&p.ai.indexOf('ai_cited')<0)return false;
    if(ai==='ai_all'&&!p.ai.length&&!noteAI(p))return false;
    if(ai==='ai_confirmed'||ai==='ai_unverified'){if(p.ai.indexOf(ai)<0)return false}
    if(ai==='none'&&(nbAI(p)||noteAI(p)))return false;
    if(ai==='notes'&&!NOTES[p.n])return false;
    if(ai==='human'&&!human(p))return false;
    if(e&&String(p.ed)!==e)return false;
    if(so&&!it.r)return false;if(so==='2026'&&it.r<'2026')return false;
    if(exact)return p.n===exact||p.n.indexOf(exact+'.')===0;
    for(var i=0;i<words.length;i++)if(it.t.indexOf(words[i])<0)return false;
    return true});
  if(so)list.sort(function(a,b){return a.r<b.r?1:a.r>b.r?-1:0});
  shown=0;$('klist').innerHTML='';more();
  $('kcount').textContent=T.found.replace('{n}',list.length).replace('{all}',ITEMS.length);
  var u=new URLSearchParams();if($('kq').value)u.set('q',$('kq').value);if(st)u.set('status',st);if(ai)u.set('ai',ai);if(e)u.set('ed',e);if(so)u.set('sort',so);
  var h=location.hash&&decodeURIComponent(location.hash.slice(1))===$('kq').value?location.hash:'';
  history.replaceState(null,'',location.pathname+(u.toString()?'?'+u:'')+h)}
function render(el,n){n=n||0;if(window.renderMathInElement)renderMathInElement(el,{delimiters:[{left:'$$',right:'$$',display:true},{left:'$',right:'$',display:false}],
  macros:Object.assign({},DATA.macros),throwOnError:false,strict:false});else if(n<150)setTimeout(function(){render(el,n+1)},200)}
function more(){var box=document.createElement('div');box.innerHTML=list.slice(shown,shown+PAGE).map(function(it){return card(it.p)}).join('');
  shown+=PAGE;$('klist').appendChild(box);render(box);$('kmore').hidden=shown>=list.length}
function go(){var h=decodeURIComponent(location.hash.slice(1));if(/^\d+\.\d+$/.test(h)){$('kq').value=h;$('kstatus').value='';$('kai').value='';$('ked').value='';$('ksort').value='';filt()}}
fetch($('kourovka-app').dataset.src).then(function(r){return r.json()}).then(function(d){DATA=d;
  ITEMS=d.problems.map(function(p){var notes=(NOTES[p.n]||[]).map(function(n){return n.html}).join(' ');
    return {p:p,t:norm(p.n+' '+p.authors+' '+p.statement+' '+p.answer+' '+(p.archived_parts?p.archived_parts.answer:'')+' '+notes+' '+p.ai.join(' ')+(p.ai.length?' ai':'')),r:rdate(p)}});
  var c={open:0,partial:0,solved:0,ai_confirmed:0,ai_unverified:0,human:0,ai_note:0,new:0};
  d.problems.forEach(function(p){c[p.status]++;p.ai.forEach(function(a){if(a in c)c[a]++});if(human(p))c.human++;
    if(noteAI(p)&&!nbAI(p))c.ai_note++;if(rdate(p)>='2026')c.new++});
  Object.keys(c).forEach(function(k){var x=$('kc-'+k);if(x)x.textContent=c[k]});
  var u=new URLSearchParams(location.search);['q','status','ai','ed','sort'].forEach(function(k){if(u.get(k))$(k==='q'?'kq':'k'+k).value=u.get(k)});
  if(location.hash)go();else filt()});
var tm;$('kq').addEventListener('input',function(){clearTimeout(tm);tm=setTimeout(filt,120)});
['kstatus','kai','ked','ksort'].forEach(function(id){$(id).addEventListener('change',filt)});
$('kmore').addEventListener('click',more);window.addEventListener('hashchange',go);
document.querySelectorAll('[data-kset]').forEach(function(b){b.addEventListener('click',function(ev){ev.preventDefault();
  var s=JSON.parse(b.dataset.kset);$('kq').value='';$('kstatus').value=s.status||'';$('kai').value=s.ai||'';$('ked').value='';$('ksort').value=s.sort||'';
  history.replaceState(null,'',location.pathname);filt();$('kq').focus()})});
document.addEventListener('keydown',function(ev){if(ev.key==='/'&&document.activeElement.tagName!=='INPUT'){ev.preventDefault();$('kq').focus()}});
})();
</script>"""

EDITIONS = {1: 1965, 2: 1967, 3: 1969, 4: 1973, 5: 1976, 6: 1978, 7: 1980, 8: 1982, 9: 1984, 10: 1986, 11: 1990, 12: 1992,
            13: 1995, 14: 1999, 15: 2002, 16: 2006, 17: 2010, 18: 2014, 19: 2018, 20: 2022, 21: 2026}


def kourovka_page(lang):
    d = json.loads(KOUROVKA.read_text(encoding="utf-8"))
    probs = json.loads(KOUROVKA_PROBLEMS.read_text(encoding="utf-8"))
    check_kourovka(d, probs)
    li = 0 if lang == "ru" else 1

    def t(ru, en):
        return ru if lang == "ru" else en

    def src(xs):
        return "; ".join(f'<a href="{html.escape(x["url"])}">{kourovka_text(x["text"])}</a>' for x in xs)
    notes = {}
    for e in sorted(d["notes"], key=lambda e: e["date"], reverse=True):
        notes.setdefault(e["problem"], []).append({"kind": e["kind"], "date": e["date"], "ai": e["kind"] == "ai" or bool(e.get("ai")),
                                                   "html": f'<p>{kourovka_text(e["text"][lang])} ({src(e["sources"])})</p>'})
    ui = {"status": {"open": t("открыта", "open"), "partial": t("решена частично", "partly solved"), "solved": t("решена", "solved")},
          "ai_confirmed": t("ИИ, подтверждено", "AI, confirmed"), "ai_confirmed_t": t("Решение ИИ подтверждено математиком (по тетради)",
                                                                                     "AI solution confirmed by a mathematician (per the Notebook)"),
          "ai_unverified": t("ИИ, не проверено", "AI, unverified"), "ai_unverified_t": t("Решение ИИ ещё не проверено; задача считается открытой",
                                                                                       "AI solution not yet verified; the problem counts as open"),
          "ai_cited": t("упомянуто решение ИИ", "AI solution cited"),
          "ai_cited_t": t("В комментарии тетради упомянуто непроверенное решение ИИ (задача не помечена ♯)",
                          "The Notebook's comment cites an unverified AI solution (the problem is not marked ♯)"), "archive": t("архив", "Archive"),
          "answer": t("Ответ", "Answer"), "comments": t("Комментарии", "Comments"),
          "archived_parts": t("Решённые части (архив)", "Solved parts (Archive)"),
          "found": t("Найдено: {n} из {all}", "{n} of {all} problems"),
          "months": t(["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"],
                      ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]),
          "solved_on": t("решена: {d}", "solved {d}"),
          "solved_src": {"notebook": t("дата из текста тетради", "date from the Notebook's text"),
                         "arxiv-id": t("год и месяц из номера arXiv", "year and month from the arXiv id"),
                         "notebook-upload": t("месяц выкладки файла на сайте тетради", "month the file was uploaded to the Notebook's site"),
                         "zenodo": t("дата записи Zenodo", "date of the Zenodo record"),
                         "journal": t("год публикации", "year of publication"),
                         "note-source": t("дата источника нашей заметки", "date of the source of our note")},
          "kinds": {k: v[li] for k, v in NOTE_KINDS.items()},
          "ed": {str(k): t(f"{k}-й выпуск, {y}", f"issue {k}, {y}") for k, y in EDITIONS.items()}}
    opts_ed = "".join(f'<option value="{k}">{t(f"{k}-й выпуск ({y})", f"Issue {k} ({y})")}</option>' for k, y in EDITIONS.items())
    groups = "".join(f'<li><b>{kourovka_text(g["name"])}</b>: {kourovka_text(g["system"][lang])} ({src(g["sources"])})</li>'
                     for g in d.get("ai_groups", []))
    log = "".join(f'<li><span class="d">{x["date"]}</span> {kourovka_text(x[lang])}</li>' for x in reversed(d.get("log", [])))
    queries = "".join(f"<li><code>{html.escape(q)}</code></li>" for q in d.get("queries", []))
    pre = "" if lang == "en" else "../"

    def stat(k, label, kset):
        return (f'<a class="kstat" href="#" data-kset=\'{json.dumps(kset)}\'><span class="big" id="kc-{k}">…</span>'
                f'<span>{label}</span></a>')
    body = t(f"""
<div class="box"><p>Все задачи <a href="{KOUROVKA_URL}">Коуровской тетради</a> (нерешённые задачи теории групп, под ред.
Е.&nbsp;И.&nbsp;Хухро и В.&nbsp;Д.&nbsp;Мазурова) с формулировками, статусом и тем, кем решены: людьми или с участием ИИ.
По образцу страницы Т.&nbsp;Тао <a href="https://github.com/teorth/erdosproblems/wiki/AI-contributions-to-Erd%C5%91s-problems">«AI contributions
to Erdős problems»</a>. Формулировки, ответы и пометки&nbsp;— из исходника тетради ({html.escape(probs["source"])}): там с 2026&nbsp;г.
решения, предложенные ИИ, отмечены знаком ♯, пока их не подтвердит математик, и словами «AI solution confirmed by …» после проверки.
Сверх тетради&nbsp;— наши заметки со ссылкой на первоисточник: решения, ещё не вошедшие в тетрадь, и какие системы ИИ стоят
за решениями. Последняя проверка: <b>{d["checked"]}</b>, обновляется раз в неделю.</p></div>""", f"""
<div class="box"><p>Every problem of the <a href="{KOUROVKA_URL}">Kourovka Notebook</a> (unsolved problems in group theory, eds.
E.&nbsp;I.&nbsp;Khukhro and V.&nbsp;D.&nbsp;Mazurov), with its statement, its status and who solved it: people, or people with AI.
Modelled on T.&nbsp;Tao's <a href="https://github.com/teorth/erdosproblems/wiki/AI-contributions-to-Erd%C5%91s-problems">“AI contributions
to Erdős problems”</a>. Statements, answers and marks come from the Notebook's source ({html.escape(probs["source"])}): since 2026 it marks
a solution proposed by AI with ♯ until a mathematician confirms it, and with “AI solution confirmed by …” once checked. Beyond the
Notebook: our notes, each with a primary source: solutions not yet in the Notebook, and which AI systems are behind the solutions.
Last checked: <b>{d["checked"]}</b>; updated weekly.</p></div>""")
    body += ('<div class="kstats">' + stat("open", t("открыто", "open"), {"status": "open"})
             + stat("partial", t("частично", "partly solved"), {"status": "partial"})
             + stat("solved", t("решено", "solved"), {"status": "solved"})
             + stat("human", t("решено без ИИ (известного нам)", "solved without AI (as far as we know)"), {"ai": "human"})
             + stat("ai_confirmed", t("ИИ, подтверждено", "AI, confirmed"), {"ai": "ai_confirmed"})
             + stat("ai_unverified", t("♯ ИИ, не проверено", "♯ AI, unverified"), {"ai": "ai_unverified"})
             + stat("ai_note", t("ИИ без пометки в тетради", "AI, not marked in the Notebook"), {"ai": "ai_note"})
             + stat("new", t("решения и заявленные решения 2026 г.", "solutions and claimed solutions of 2026"), {"sort": "2026"}) + "</div>")
    body += f"""<div id="kourovka-app" data-src="{pre}kourovka-problems.json">
<div class="kctl"><input type="search" id="kq" placeholder="{t("номер (20.84), слова, автор…  нажмите /", "number (20.84), words, author…  press /")}" autocomplete="off" spellcheck="false" aria-label="{t("Поиск", "Search")}">
<select id="kstatus" aria-label="{t("Статус", "Status")}"><option value="">{t("любой статус", "any status")}</option><option value="open">{t("открытые", "open")}</option>
<option value="partial">{t("решённые частично", "partly solved")}</option><option value="solved">{t("решённые", "solved")}</option></select>
<select id="kai" aria-label="{t("ИИ", "AI")}"><option value="">{t("с ИИ и без", "with or without AI")}</option><option value="any">{t("с участием ИИ или с заметкой", "AI involved, or with a note")}</option>
<option value="ai_confirmed">{t("ИИ, подтверждено", "AI, confirmed")}</option><option value="ai_unverified">{t("♯ ИИ, не проверено", "♯ AI, unverified")}</option>
<option value="ai_all">{t("любое участие ИИ", "any AI involvement")}</option>
<option value="ai_note">{t("ИИ по нашим заметкам (тетрадь не отмечает)", "AI per our notes (not marked in the Notebook)")}</option>
<option value="ai_cited">{t("упомянуто непроверенное решение ИИ (без ♯)", "an unverified AI solution cited (no ♯)")}</option>
<option value="human">{t("решены без ИИ", "solved without AI")}</option><option value="none">{t("без ИИ", "no AI")}</option><option value="notes">{t("с нашей заметкой", "with our note")}</option></select>
<select id="ked" aria-label="{t("Выпуск", "Issue")}"><option value="">{t("все выпуски", "all issues")}</option>{opts_ed}</select>
<select id="ksort" aria-label="{t("Порядок", "Order")}"><option value="">{t("по номеру", "by number")}</option><option value="new">{t("недавние решения сверху", "recent solutions first")}</option><option value="2026">{t("решения 2026 г., новые сверху", "solutions of 2026, newest first")}</option></select></div>
<p id="kcount" class="muted" aria-live="polite">{t("Загрузка…", "Loading…")}</p>
<div id="klist" class="knomath"></div><p><button id="kmore" type="button" hidden>{t("Показать ещё", "Show more")}</button></p>
<noscript><p>{t("Для поиска нужен JavaScript; данные&nbsp;—", "The search needs JavaScript; the data:")} <a href="{pre}kourovka-problems.json">kourovka-problems.json</a>.</p></noscript></div>
<script type="application/json" id="k-ui">{json.dumps(ui, ensure_ascii=False).replace("</", "<\\/")}</script>
<script type="application/json" id="k-notes">{json.dumps(notes, ensure_ascii=False).replace("</", "<\\/")}</script>"""
    body += t("<h2>Кто стоит за решениями ИИ</h2>", "<h2>Who is behind the AI solutions</h2>") + (
        f"<ul>{groups}</ul>" if groups else t("<p>Пока не выяснено.</p>", "<p>Not yet established.</p>"))
    body += t(f"""<h2>Как ведётся</h2>
<p>Раз в неделю: свежий исходник тетради с arXiv разбирается заново ({kgh("site/kourovka.py")}), изменения статусов
попадают в журнал ниже; затем поиск по arXiv, <a href="{KOUROVKA_SITE}">сайту тетради</a>, блогам и MathOverflow по запросам ниже.
Заметка добавляется только после чтения первоисточника. Знаете о решении, которого здесь нет? Напишите в
<a href="{REPO}/issues">issues</a>. Данные: {kgh("site/kourovka.json")}, {kgh("site/kourovka-problems.json")}.
Формулировки&nbsp;— автоматическое преобразование LaTeX тетради; при расхождении верен PDF на arXiv.
Когда решена задача: из ответа тетради, по первой ссылке с датой&nbsp;— дата письма или препринта в тексте тетради, номер arXiv
(год и месяц), месяц выкладки файла на сайте тетради, дата записи Zenodo или год публикации (наведите на дату, чтобы увидеть источник); с 2026&nbsp;г.
показаны год и месяц, раньше&nbsp;— год; где для 2026&nbsp;г. известен только год, показан год. Задача, решённая по частям,&nbsp;— по дате последней части. Если даты в ответе нет, ничего не показано. Порядок «недавние решения сверху» оставляет задачи, у которых есть дата решения или наша заметка о решении, и ставит сверху самые поздние; кнопка «решения и заявленные решения 2026 г.» оставляет из них те, что датированы этим годом, включая ещё не проверенные и частичные.</p>
<details><summary>Поисковые запросы</summary><ul>{queries}</ul></details>
<h2>Журнал обновлений</h2><ul class="klog">{log}</ul>""", f"""<h2>How it is kept</h2>
<p>Weekly: the latest source of the Notebook is fetched from arXiv and parsed again ({kgh("site/kourovka.py")}), changes of
status go into the log below; then a search of arXiv, the <a href="{KOUROVKA_SITE}">Notebook's site</a>, blogs and MathOverflow with the
queries below. A note is added only after its primary source has been read. Know of a solution that is missing? Open an
<a href="{REPO}/issues">issue</a>. The data: {kgh("site/kourovka.json")}, {kgh("site/kourovka-problems.json")}.
The statements are converted from the Notebook's LaTeX automatically; where they differ, the PDF on arXiv is right.
When a problem was solved is read off the Notebook's answer, from the first reference that carries a date: the date of a letter
or preprint in the Notebook's text, the arXiv id (year and month), the month the file was uploaded to the Notebook's site, the date of a Zenodo record, or the
year of publication (hover over the date to see its source); from 2026 on the year and month are shown, before that the year;
where only the year of a 2026 solution is known, the year is shown. A problem solved in parts takes the date of its last part. Where the answer has no date, none is shown. The order “recent solutions first” keeps the problems that have a date of solution or a note of ours on a solution, latest first; the button “solutions and claimed solutions of 2026” keeps those dated this year, unverified and partial ones included.</p>
<details><summary>Search queries</summary><ul>{queries}</ul></details>
<h2>Update log</h2><ul class="klog">{log}</ul>""")
    body += KOUROVKA_JS
    return t("Коуровская тетрадь: кто решил и с чем", "The Kourovka Notebook: who solved what, and how"), body


def copy_kourovka():
    shutil.copy(KOUROVKA_PROBLEMS, OUT / "kourovka-problems.json")


def side_toc(lang, entries):
    """The <aside> of the right-hand contents; entries: (level 2 or 3, id, html) of the headings."""
    head = "На этой странице" if lang == "ru" else "On this page"
    items = "".join(f'<li class="l{lv}"><a href="#{i}">{h}</a></li>' for lv, i, h in entries)
    return f'<aside class="side" aria-label="{head}"><p>{head}</p><ol>{items}</ol></aside>'


def page(lang, fn, title, body, date, contact=False, side=None):
    body = expand_refs(body, lang)
    PAGES.append((lang, fn, title, body))
    li = 1 if lang == "ru" else 2
    nav = "".join(f'<a href="{n[0]}"{" class=cur aria-current=page" if n[0] == fn else ""}>{n[li]}</a>' for n in NAV)
    twin = {"en": f"ru/{fn}", "ru": f"../{fn}"}[lang]
    other = "en" if lang == "ru" else "ru"
    there = f'<a href="{twin}" hreflang="{other}" lang="{other}">{other.upper()}</a>'
    here = f'<strong lang="{lang}" aria-current="true">{lang.upper()}</strong>'
    switch = (f'<span class="lang" role="group" aria-label="{"Язык" if lang == "ru" else "Language"}">'
              + (here + there if lang == "en" else there + here) + "</span>")
    alt = "".join(f'\n<link rel="alternate" hreflang="{h}" href="{ORIGIN}{url(l, fn)}">'
                  for h, l in (("en", "en"), ("ru", "ru"), ("x-default", "en")))
    if lang == "ru":  # the PDFs are one set for both languages, at the root
        body = body.replace('href="paper/', 'href="../paper/')
    doc = f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
{THEME_HEAD}
<title>{html.escape(plain(title)) if plain(title) == plain(SITE_TITLE[lang]) else html.escape(plain(title)) + " — " + html.escape(plain(SITE_TITLE[lang]))}</title>{alt}{og_tags(lang, fn, plain(title) if fn == "index.html" else f"{plain(title)} — {plain(SITE_TITLE[lang])}", blurb(lang, body))}
<style>{CSS}</style>{KATEX}{embed_script(lang) if "data-kaiku-" in body else ""}</head>
<body{' class="has-side"' if side else ""}><header><div class="wrap"><div class="top"><a class="title" href="index.html">{SITE_TITLE[lang]}</a>
<div class="tools"><span class="pal"></span>{theme_switch(lang)}{switch}</div></div>
<nav aria-label="{"Разделы" if lang == "ru" else "Sections"}">{nav}</nav></div></header>
<main class="wrap{' has-side' if side else ""}">{'<div class="content">' if side else ""}<h1>{title}</h1>
{body}
{'</div>' + side_toc(lang, side) if side else ""}</main><footer><div class="wrap"><small>{FOOTER[lang].format(date=date[lang], repo=REPO)}</small>{f'<p><small>{CONTACT[lang]}</small></p>' if contact else ""}</div></footer>
{THEME_BODY}{SIDE_JS if side else ""}
{palette(lang)}
</body></html>"""
    d = OUT if lang == "en" else OUT / "ru"
    d.mkdir(parents=True, exist_ok=True)
    (d / fn).write_text(doc, encoding="utf-8")


PDFJS = "4.9.155"  # pdf.js on cdnjs, the version of the ship viewer of ispacex.github.io
VIEWER_TEXT = {  # (ru, en)
    "S_TOC": ("Содержание", "Contents"), "S_SEARCH": ("Поиск", "Search"), "S_PREV": ("Предыдущая страница", "Previous page"),
    "S_NEXT": ("Следующая страница", "Next page"), "S_PAGE": ("Страница", "Page"), "S_ZOUT": ("Мельче", "Zoom out"),
    "S_ZIN": ("Крупнее", "Zoom in"), "S_FIT": ("По ширине", "Fit width"), "S_DOWNLOAD": ("Скачать PDF", "Download the PDF"),
    "S_PANEL": ("Содержание и поиск", "Contents and search"), "S_SEARCH_PH": ("Поиск по тексту…", "Search the text…"),
    "S_SPREV": ("Предыдущее совпадение", "Previous match"), "S_SNEXT": ("Следующее совпадение", "Next match"),
    "S_LOADING": ("Загрузка PDF…", "Loading the PDF…"),
}
VIEWER_JS = {  # (ru, en), for the script
    "failed": ("Страница {n} не нарисовалась. Измените масштаб или прокрутите мимо и обратно.",
               "Page {n} did not render. Change the zoom, or scroll away and back."),
    "nodest": ("В этом PDF нет места «{d}».", "This PDF has no destination “{d}”."),
    "notoc": ("Оглавления нет", "No contents"), "searching": ("Поиск…", "Searching…"),
    "found": ("Найдено: {n}", "{n} matches"), "nothing": ("Ничего не найдено", "Nothing found"),
    "pageN": ("С. {n}", "P. {n}"),
    "loadfail": ('Не удалось открыть PDF. Скачать: <a href="{url}">{url}</a>', 'Could not open the PDF. Download it: <a href="{url}">{url}</a>'),
}


def viewer(lang, fn="viewer.html", folder="paper/", default=None, back="paper.html", what=None):
    """fn of a language: the template site/viewer.html with the texts, the theme and the PDF of that
    language filled in; viewer.html shows the paper (paper/), kernel-viewer.html the kernel document
    (kernel/). what: (ru, en) words for the title and the short back link. Not in the search index
    (it has no text of its own)."""
    li = 0 if lang == "ru" else 1
    default = default or PDF[lang]
    what = what or ("Черновик статьи", "Paper draft")
    other = "en" if lang == "ru" else "ru"
    twin = {"en": f"ru/{fn}", "ru": f"../{fn}"}[lang]
    alt = "".join(f'\n<link rel="alternate" hreflang="{h}" href="{ORIGIN}{url(l, fn)}">'
                  for h, l in (("en", "en"), ("ru", "ru"), ("x-default", "en")))
    here = f'<strong lang="{lang}" aria-current="true">{lang.upper()}</strong>'
    there = f'<a href="{twin}" hreflang="{other}" lang="{other}">{other.upper()}</a>'
    switch = (f'<span class="lang" role="group" aria-label="{"Язык" if lang == "ru" else "Language"}">'
              + (here + there if lang == "en" else there + here) + "</span>")
    paper_dir = folder if lang == "en" else "../" + folder
    title = what[li] + " — " + plain(SITE_TITLE[lang])
    fill = {"LANG": lang, "TITLE": html.escape(title), "ALT": alt + og_tags(lang, fn, title, SITE_DESC[lang]), "THEME_HEAD": THEME_HEAD, "THEME_BODY": THEME_BODY,
            "TOKENS": CSS.split("* { box-sizing")[0], "THEME_SWITCH": theme_switch(lang), "LANG_SWITCH": switch,
            "SITE": html.escape(plain(SITE_TITLE[lang])), "PAPER": what[li].split()[0],
            "BACK_HREF": back, "BACK_TITLE": (("К странице статьи", "Back to the paper page") if back == "paper.html"
                           else ("К странице документа", "Back to the document page"))[li],
            "PDF_HREF": paper_dir + default + ".pdf", "PAPER_DIR": paper_dir, "DEFAULT_FILE": default, "PDFJS": PDFJS,
            "STRINGS": json.dumps({k: v[li] for k, v in VIEWER_JS.items()}, ensure_ascii=False)}
    fill.update({k: v[li] for k, v in VIEWER_TEXT.items()})
    doc = (HERE / "viewer.html").read_text(encoding="utf-8")
    doc = re.sub(r"__([A-Z_]+?)__", lambda m: fill[m.group(1)] if m.group(1) in fill else m.group(0), doc)
    left = re.findall(r"__[A-Z_]+__", doc)
    if left:
        sys.exit(f"site/viewer.html: unfilled {sorted(set(left))}")
    d = OUT if lang == "en" else OUT / "ru"
    d.mkdir(parents=True, exist_ok=True)
    (d / fn).write_text(doc, encoding="utf-8")


def tex_text(s):
    """TeX of the pages as searchable bare text."""
    for a, b in (("\\gamma", "γ"), ("\\Delta", "Δ"), ("\\D", "Δ"), ("\\mathbb ", ""), ("\\le", "≤"),
                 ("\\ge", "≥"), ("\\subseteq", "⊆"), ("\\cong", "≅"), ("\\times", "×"), ("\\ne", "≠"),
                 ("\\cap", "∩"), ("\\Omega", "Ω"), ("\\,", " "), ("\\;", " ")):
        s = s.replace(a, b)
    s = re.sub(r"\\[a-zA-Z]+", "", s)
    s = re.sub(r"[_^]\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"[_^](\S)", r"\1", s)
    return re.sub(r"\s+", " ", s.replace("$", "").replace("{", "").replace("}", "")).strip()


def index_text(s):
    """A block of text for the search index: its formulas kept as the TeX they are, between their $
    (FORMAT.md of sitesearch). The engine folds \\pi, π and \\[Pi] to one spelling, matches a formula
    with its spaces gone and draws it in a result with KaTeX, so a formula flattened here — $\\pi_{49}$
    as π49 — would be found by nothing the reader types. Titles stay tex_text: the palette shows them
    as they are."""
    # The site's own KaTeX macros (KATEX above): the engine knows TeX, not this site.
    s = re.sub(r"\\D(?![A-Za-z])", r"\\Delta", s)
    s = re.sub(r"\\Z(?![A-Za-z])", r"\\mathbb{Z}", s)
    return re.sub(r"\s+", " ", s).strip()


def blocks_of(body):
    """The pieces of text of a page (FORMAT.md of sitesearch): paragraphs, list items, table rows,
    each with the heading above it. The SVG pictures are skipped."""
    from html.parser import HTMLParser
    out = []

    class P(HTMLParser):
        BLOCK = {"p", "li", "tr", "h2", "h3"}

        def __init__(self):
            super().__init__()
            self.buf, self.section, self.svg = [], "", 0

        def handle_starttag(self, tag, attrs):
            if tag in ("svg", "script", "style", "noscript"):
                self.svg += 1
            elif tag in self.BLOCK:
                self.flush()
            elif tag in ("td", "th") and self.buf:
                self.buf.append(" · ")

        def handle_endtag(self, tag):
            if tag in ("svg", "script", "style", "noscript"):
                self.svg -= 1
            elif tag in self.BLOCK:
                text = self.flush()
                if tag in ("h2", "h3"):
                    self.section = text
                elif text:
                    out.append({"text": text, "section": self.section} if self.section else text)

        def handle_data(self, data):
            if not self.svg:
                self.buf.append(data)

        def flush(self):
            text = index_text(html.unescape("".join(self.buf)))
            self.buf = []
            return text.strip(" ·")

    p = P()
    p.feed(body)
    return out


# The text of the paper itself goes into the search, not only its contents list: a number, a group or a
# word that is only in the draft (SmallGroup(512, 10 494 201)) is otherwise found by nothing. One page per
# language, the viewer of that draft; every paragraph links to the last named destination before it (a
# section or a numbered statement), so a hit opens the PDF there.
PAPER_TEXT = {"en": "Paper draft: full text", "ru": "Черновик статьи: полный текст"}
DISPLAY = r"equation|equation\*|align|align\*|gather|gather\*|multline|multline\*"


def paper_blocks(lang):
    r"""The blocks of the draft of a language for the search index (FORMAT.md of sitesearch): bare text,
    formulas kept as TeX between \( \) and \[ \], the section heading above, the anchor
    `nameddest=<label>` of the viewer."""
    P_ = PAPERS[lang]
    tex = (PAPER / f"{PDF[lang]}.tex").read_text(encoding="utf-8")
    names = dict(re.findall(r"\\newtheorem\{(\w+)\}(?:\[\w+\])?\{([^{}]*)\}", tex))
    body = tex[tex.index("\\begin{document}") + len("\\begin{document}"):tex.index("\\end{document}")]
    body = re.sub(r"(?<!\\)%[^\n]*", "", body)
    body = body.replace("\\begin{thebibliography}", "\n\n\\section*{" + ("Литература" if lang == "ru" else "References") + "}\n\n")
    body = re.sub(r"\\bibitem\{([^{}]*)\}", r"\n\n[\1] ", body)
    for cmd in ("maketitle", "tableofcontents", "end{thebibliography}"):
        body = body.replace("\\" + cmd, "")
    body = re.sub(r"\\begin\{abstract\}", "\n\n\\\\section*{" + ("Аннотация" if lang == "ru" else "Abstract") + "}\n\n", body)
    sections = iter([e for e in P_["toc"] if e[0] in ("section", "subsection")])

    def number(lab):
        return P_["labels"].get(lab, ("?",))[0] if lab in P_["labels"] else "?"

    def prose(t):
        t = re.sub(r"~?\\cite(\[[^\]]*\])?\{([^}]*)\}", lambda m: f" [{m.group(2)}{', ' + m.group(1)[1:-1] if m.group(1) else ''}]", t)
        t = re.sub(r"\\eqref\{([^{}]*)\}", lambda m: f"({number(m.group(1))})", t)
        t = re.sub(r"\\(?:ref|autoref|cref)\{([^{}]*)\}", lambda m: number(m.group(1)), t)
        t = re.sub(r"\\href\{[^{}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}", r"\1", t)
        t = re.sub(r"\\url\{([^{}]*)\}", r"\1", t)
        t = re.sub(r"\\begin\{(\w+)\}(?:\[((?:[^\[\]]|\{[^{}]*\})*)\])?",
                   lambda m: (names[m.group(1)] + (f" ({m.group(2)})" if m.group(2) else "") + ". ") if m.group(1) in names
                   else ("" if m.group(1) != "proof" else ("Доказательство. " if lang == "ru" else "Proof. ")), t)
        t = re.sub(r"\\end\{\w+\}", " ", t)
        t = re.sub(r"\\item(\[[^\]]*\])?", lambda m: " " + (m.group(1)[1:-1] + " " if m.group(1) else "• "), t)
        for a, b in (("---", "—"), ("--", "–"), ("~", " "), ("``", "“"), ("''", "”"), ("<<", "«"), (">>", "»"),
                     ("\\,", " "), ("\\ ", " "), ("\\\\", " "), ("\\&", "&"), ("\\%", "%"), ("\\#", "#"), ("\\_", "_")):
            t = t.replace(a, b)
        t = re.sub(r"\\S(?![A-Za-z])", "§", t)
        t = re.sub(r"\\(?:dots|ldots)(?![A-Za-z])", "…", t)
        t = re.sub(r"\\[A-Za-z]+\*?(?:\[[^\]]*\])?", "", t)   # \textbf, \emph, \noindent, \medskip: the word goes, the text stays
        return t.replace("{", "").replace("}", "")

    def clean(par):
        # Display formulas first, then inline ones; what lies between them is prose.
        par = re.sub(r"\\begin\{(" + DISPLAY + r")\}(.*?)\\end\{\1\}",
                     lambda m: " \\[" + re.sub(r"\\label\{[^{}]*\}|\\notag|\\nonumber", "", m.group(2)).replace("&", " ").replace("\\\\", " ") + "\\] ",
                     par, flags=re.S)
        out, k = [], 0
        for m in re.finditer(r"\\\[.*?\\\]|\$\$.*?\$\$|\\\(.*?\\\)|(?<!\\)\$(?:\\\$|[^$])+?\$", par, re.S):
            out.append(prose(par[k:m.start()]))
            f = m.group(0)
            f = f[2:-2] if f.startswith(("\\[", "$$", "\\(")) else f[1:-1]
            out.append(("\\[" + f.strip() + "\\]") if m.group(0).startswith(("\\[", "$$")) else ("\\(" + f.strip() + "\\)"))
            k = m.end()
        out.append(prose(par[k:]))
        return re.sub(r"\s+", " ", "".join(out)).strip()

    blocks, head, anchor = [], "", None
    for par in re.split(r"\n\s*\n", body):
        h = re.search(r"\\(sub)?section(\*)?\{((?:[^{}]|\{[^{}]*\})*)\}", par)
        if h:
            title = clean(h.group(3))
            if h.group(2):
                head, anchor = title, anchor
            else:
                e = next(sections)
                head, anchor = f"{e[1]}. {title}" if e[1] else title, e[4]
            par = par[:h.start()] + par[h.end():]
        labs = [l for l in re.findall(r"\\label\{([^{}]*)\}", par) if l in P_["labels"]]
        if labs:
            anchor = labs[0]
        par = re.sub(r"\\label\{[^{}]*\}", "", par)
        text = clean(par)
        if len(text) < 2:
            continue
        b = {"text": index_text(text), "section": index_text(head)} if head else {"text": index_text(text)}
        if anchor:
            b["anchor"] = "nameddest=" + anchor
        blocks.append(b)
    return blocks


def write_search(order):
    pages = []
    for lang, fn, title, body in PAGES:
        if fn == "search.html":
            continue
        pages.append({"url": url(lang, fn), "title": tex_text(title), "lang": lang,
                      "section": SECTION[lang], "order": order.get(fn, 9), "blocks": blocks_of(body)})
    for lang in LANGS:
        pages.append({"url": url(lang, "viewer.html"), "title": PAPER_TEXT[lang], "lang": lang,
                      "section": SECTION[lang], "order": order.get("paper.html", 9), "blocks": paper_blocks(lang)})
    (OUT / "search-index.json").write_text(json.dumps({"pages": pages}, ensure_ascii=False, separators=(",", ":")))
    nav = [{k: v for k, v in p.items() if k != "blocks"} for p in pages]
    (OUT / "nav-index.json").write_text(json.dumps({"pages": nav}, ensure_ascii=False, separators=(",", ":")))
    return sum(len(p["blocks"]) for p in pages)


def table(head, rows, ids=None, attrs=None, tid=None):
    """attrs: per row, extra attributes of its <tr> (as written); tid: the id of the <table>."""
    def cell(tag, c):
        if isinstance(c, tuple):
            return f'<{tag} class="{c[1]}">{c[0]}</{tag}>'
        return f"<{tag}>{c}</{tag}>"
    th = "".join(cell("th", h) for h in head)
    body = "".join("<tr" + (f' id="{ids[k]}"' if ids else "") + (f" {attrs[k]}" if attrs else "") + ">"
                   + "".join(cell("td", c) for c in r) + "</tr>"
                   for k, r in enumerate(rows))
    tid_attr = f' id="{tid}"' if tid else ""
    return (f'<div class="tw"><table{tid_attr}><thead><tr>{th}</tr></thead>'
            f'<tbody>{body}</tbody></table></div>')


def num(n, lang):
    """1396077 -> 1 396 077 (a thin space in both languages, as in the paper)."""
    return f"{n:,}".replace(",", "\u2009")


# ---------------------------------------------------------------------------------------------
# What is known. Status: "c" computer, "p" paper, "cp" computer + paper, "k" known (literature), "o" open, "l" Lean.
# Refs point to the paper draft (numbers of the version on the site) and to the code.

STATUS = {"c": ("компьютер", "computer"), "p": ("на бумаге", "paper"), "cp": ("компьютер + бумага", "computer + paper"),
          "k": ("известно", "known"), "o": ("открыто", "open"), "l": ("Lean", "Lean")}

# The rows of results.html, and the status of every statement of the paper, are in site/blueprint.toml
# (MATH-324): the blueprint pages and blueprint.html are built from the same data, and site/blueprint.py
# checks them against the paper and the Lean package. In a row, [[label]] is a link to the statement
# in the paper, {{lean:Name|text}} a link to the Lean declaration (at the pinned commit of groups/), and
# {{gh:path|text}}, {{gh:path|text|symbol}} a link to this repository at PIN (gh()); the other links go
# to what backs a number: a funnel or table of computations.html, open.html or timeline.html. One link
# per claim.
BP = blueprint.load()
if subprocess.run(["git", "-C", str(ROOT / "groups"), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() \
        != (git("ls-tree", PIN, "groups").stdout.split() or ["", "", ""])[2]:
    sys.exit("groups/ is not checked out at the commit pinned at PIN: git submodule update --init groups")
LEAN = blueprint.lean_index(ROOT / "groups")
GH_REF = re.compile(r"\{\{gh:([^|}]+)\|([^|}]*)(?:\|([^|}]*))?\}\}")


def lean_link(name, text):
    """A link to the Lean declaration name of a blueprint node, at the pinned commit of groups/."""
    if name not in LEAN:
        sys.exit(f"lean_link(): {name} is not a declaration of groups/")
    return gh("groups/" + LEAN[name][0], text, name.split(".")[-1])


def markup(s):
    """{{gh:...}} and {{lean:...}} of blueprint.toml -> the links."""
    s = GH_REF.sub(lambda m: gh(m.group(1), m.group(2), m.group(3)), s)
    return blueprint.LEAN_REF.sub(lambda m: lean_link(m.group(1), m.group(2)), s)


ROWS = [  # (status, ru, en, ref) of results.html: ref is a str or (ru, en)
    (r["status"], markup(r["ru"]), markup(r["en"]),
     markup(r["where"]) if "where" in r else (markup(r["where_ru"]), markup(r["where_en"])))
    for r in BP["results"]]

OPEN = [  # (id, ru, en, task, state): the id is the anchor on open.html; task is the D5 issue in the tracker;
    # state: "open", "likely" (probably answered elsewhere, not checked by us) or "closed" (answered, or moot)
    ("q-main", "<b>Решено</b> (Max Marchenko, Lean&nbsp;4: <a href=\"https://github.com/madoka-wizard/fifth-dimension-subgroup\">github.com/madoka-wizard/fifth-dimension-subgroup</a>; другое доказательство, как следствие классификации факторов размерных подгрупп,&nbsp;— A. Tursunbaev, <a href=\"https://arxiv.org/abs/2612.21283\">arXiv:2612.21283</a>): ответ «да». Ниже&nbsp;— состояние до решения. Сам вопрос 20.84: $D_5(Q)=1$ для всех конечных $2$-групп ступени $3$? Контрпример обязан иметь $D_4(Q)\\ne1$ и порядок $\\ge2^{13}$ (предложение [[prop:4096|#]]); у него $|\\Phi(Q)|\\ge32$ (предложение [[prop:phi16|#]]), так что при порядке $2^{13}$ он — кандидат ранга $\\le8$. (Для одного лишь $D_4\\ne\\gamma_4$ оценка $2^{11}$; наименьший известный пример имеет порядок $2^{38}$.)",
     "<b>Solved</b> (Max Marchenko, Lean&nbsp;4: <a href=\"https://github.com/madoka-wizard/fifth-dimension-subgroup\">github.com/madoka-wizard/fifth-dimension-subgroup</a>; another proof, as a corollary of a classification of dimension quotients: A. Tursunbaev, <a href=\"https://arxiv.org/abs/2612.21283\">arXiv:2612.21283</a>): the answer is yes. Below is the state before the solution. Problem 20.84 itself: is $D_5(Q)=1$ for all finite $2$-groups of class $3$? A counterexample must have $D_4(Q)\\ne1$ and order $\\ge2^{13}$ (Proposition [[prop:4096|#]]); it has $|\\Phi(Q)|\\ge32$ (Proposition [[prop:phi16|#]]), so at order $2^{13}$ it is a candidate of rank $\\le8$. (For $D_4\\ne\\gamma_4$ alone the bound is $2^{11}$; the smallest known example has order $2^{38}$.)", "D5-2", "closed"),
    ("q-tahara", "<b>Решено: да, бывает.</b> По теореме&nbsp;1.2 A. Tursunbaev (<a href=\"https://arxiv.org/abs/2612.21283\">arXiv:2612.21283</a>) факторы $D_5/\\gamma_5$&nbsp;— ровно абелевы группы $A$ с $6A=0$, в том числе есть конечная $3$-группа с $D_5/\\gamma_5\\cong\\mathbb Z/3$. Этот пример (§9 работы) мы проверили на бумаге (D5-54): три независимых прочтения&nbsp;— Kimi K3.1 Pro, GLM&nbsp;5.3 (Open Math OS) и рецензент-агент (Claude); лемма&nbsp;6.1 и переход к фактор-группе проверены только вручную, без Lean, а группа из §9 с параметрами, использованными при проверке, имеет порядок не меньше $3^{211110}$&nbsp;— слишком большой для проверки вычислением. Пример согласуется с нашими теоремами [[thm:g4nine|#]] и [[thm:exp3gen|#]]. Ниже&nbsp;— что было известно нам. Бывает ли $3$-кручение в $D_5/\\gamma_5$ (достигается ли оценка Тахары $6$)? Минимальный пример — порядка $\\ge3^{10}$, ступени $4$, с циклическим центром, с $\\gamma_2/\\gamma_3$ экспоненты $\\ge9$ (а значит, не меньше чем двумя инвариантами $\\ge9$ у $Q/\\gamma_2$) и циклической $\\gamma_4\\le Z(Q)$. Теперь $D_5=\\gamma_5$ всякий раз, когда $\\gamma_4^3\\subseteq\\gamma_5$ (теорема [[thm:g4cube|#]]) и даже когда $\\gamma_4^9\\subseteq\\gamma_5$ (теорема [[thm:g4nine|#]], с помощью компьютера), и всегда $D_5(Q)\\subseteq\\gamma_4(Q)^9$ при ступени $\\le4$ (следствие [[cor:g4nine|#]]); поэтому у минимального примера $\\gamma_4\\cong C_{3^k}$ с $k\\ge3$ и $D_5=\\Omega_1(\\gamma_4)$ (случай $\\gamma_4\\cong C_9$ замечания [[rem:g4c9|#]] закрыт), у $Q/\\gamma_2$ не меньше трёх инвариантов $\\ge9$ (теорема [[thm:g4mu|#]]), а второй по величине не меньше $27$. Открыто в общем случае (конец подраздела статьи «Группы с циклической $\\gamma_4$»; $s$ — число образующих): элементарные цепочки с $s\\ge6$ вне (T1) (кроме случаев замечания [[rem:g4k3|#]] и теоремы [[thm:g4elem|#]](2)); неэлементарные цепочки с $s\\ge5$ при $k=3$ и с $s\\ge4$ при каждом $k\\ge4$; при $s\\le3$ ничего не открыто (теорема [[thm:g4three|#]], на бумаге, при любом $k$). Закрытые случаи — теоремы [[thm:g4small|#]], [[thm:g4t0|#]], [[thm:g4elem|#]] и [[thm:g4three|#]].",
     "<b>Answered: yes, there is.</b> By Theorem&nbsp;1.2 of A. Tursunbaev (<a href=\"https://arxiv.org/abs/2612.21283\">arXiv:2612.21283</a>), the quotients $D_5/\\gamma_5$ are exactly the abelian groups $A$ with $6A=0$; in particular there is a finite $3$-group with $D_5/\\gamma_5\\cong\\mathbb Z/3$. We checked this example (§9 of that work) on paper (D5-54): three independent readings, by Kimi K3.1 Pro, GLM&nbsp;5.3 (Open Math OS) and a reviewer agent (Claude); Lemma&nbsp;6.1 and the passage to the quotient were checked by hand only, without Lean, and the §9 group with the parameters used in the check has order at least $3^{211110}$, too large to check by computation. The example is consistent with our Theorems [[thm:g4nine|#]] and [[thm:exp3gen|#]]. Below is what we knew. Is there $3$-torsion in $D_5/\\gamma_5$, i.e. is Tahara's bound $6$ attained? A minimal example has order $\\ge3^{10}$, class $4$, cyclic centre, $\\gamma_2/\\gamma_3$ of exponent $\\ge9$ (hence at least two invariants $\\ge9$ in $Q/\\gamma_2$) and $\\gamma_4\\le Z(Q)$ cyclic. Now $D_5=\\gamma_5$ whenever $\\gamma_4^3\\subseteq\\gamma_5$ (Theorem [[thm:g4cube|#]]), and even whenever $\\gamma_4^9\\subseteq\\gamma_5$ (Theorem [[thm:g4nine|#]], computer-assisted), and always $D_5(Q)\\subseteq\\gamma_4(Q)^9$ in class $\\le4$ (Corollary [[cor:g4nine|#]]); so a minimal example has $\\gamma_4\\cong C_{3^k}$ with $k\\ge3$ and $D_5=\\Omega_1(\\gamma_4)$ (the case $\\gamma_4\\cong C_9$ of Remark [[rem:g4c9|#]] is settled), at least three invariants $\\ge9$ in $Q/\\gamma_2$ (Theorem [[thm:g4mu|#]]), and the second largest of them at least $27$. Open in general (the end of the paper's subsection “Groups with $\\gamma_4$ cyclic”; $s$ is the number of generators): elementary chains with $s\\ge6$ outside (T1) (except the cases of Remark [[rem:g4k3|#]] and Theorem [[thm:g4elem|#]](2)); non-elementary chains with $s\\ge5$ for $k=3$ and with $s\\ge4$ for every $k\\ge4$; for $s\\le3$ nothing is open (Theorem [[thm:g4three|#]], on paper, for every $k$). The settled cases are Theorems [[thm:g4small|#]], [[thm:g4t0|#]], [[thm:g4elem|#]] and [[thm:g4three|#]].", "D5-4", "closed"),
    ("q-c9c9", "<b>Решено: не всегда.</b> У $3$-группы с $D_5\\ne\\gamma_5$ из работы A. Tursunbaev (<a href=\"https://arxiv.org/abs/2612.21283\">arXiv:2612.21283</a>, теорема&nbsp;1.2; проверено нами на бумаге, D5-54) по теореме [[thm:exp3gen|#]] группа $\\gamma_2/\\gamma_3$ имеет экспоненту $\\ge9$. Ниже&nbsp;— что было известно нам. Верно ли $D_5=\\gamma_5$ для конечных $3$-групп с $\\gamma_2/\\gamma_3$ экспоненты $\\ge9$ (для этого у $Q/\\gamma_2$ нужно не меньше двух инвариантов $\\ge9$, например $C_9\\times C_9\\times C_3$)? При экспоненте $3$ $D_5=\\gamma_5$ при любых инвариантах (теорема [[thm:exp3gen|#]]). При любой экспоненте это верно, если $\\gamma_4^3\\subseteq\\gamma_5$ (теорема [[thm:g4cube|#]]; теорема [[thm:exp3h9|#]] — её частный случай), если $\\gamma_4^9\\subseteq\\gamma_5$ (теорема [[thm:g4nine|#]], с помощью компьютера) и если у $Q/\\gamma_2$ не больше двух инвариантов больше $3$ (теорема [[thm:g4mu|#]], на бумаге); всегда $D_5\\subseteq\\gamma_4^9\\gamma_5$ (следствие [[cor:g4nine|#]]). Поэтому минимальный контрпример имеет ступень $4$, циклический центр и $\\gamma_4\\cong C_{3^k}$ с $k\\ge3$, $D_5=\\Omega_1(\\gamma_4)$, а у $Q/\\gamma_2$ не меньше трёх инвариантов $\\ge9$, второй по величине из которых не меньше $27$; случай $\\gamma_4\\cong C_9$ (замечание [[rem:g4c9|#]]) закрыт. Открыто в общем случае (конец подраздела статьи «Группы с циклической $\\gamma_4$»; $s$ — число образующих): элементарные цепочки с $s\\ge6$ вне (T1) (кроме случаев замечания [[rem:g4k3|#]] и теоремы [[thm:g4elem|#]](2)); неэлементарные цепочки с $s\\ge5$ при $k=3$ и с $s\\ge4$ при каждом $k\\ge4$; при $s\\le3$ ничего не открыто (теорема [[thm:g4three|#]], на бумаге, при любом $k$). Закрытые случаи — теоремы [[thm:g4small|#]], [[thm:g4t0|#]], [[thm:g4elem|#]] и [[thm:g4three|#]].",
     "<b>Answered: not always.</b> A $3$-group with $D_5\\ne\\gamma_5$ from the work of A. Tursunbaev (<a href=\"https://arxiv.org/abs/2612.21283\">arXiv:2612.21283</a>, Theorem&nbsp;1.2; checked by us on paper, D5-54) has, by Theorem [[thm:exp3gen|#]], $\\gamma_2/\\gamma_3$ of exponent $\\ge9$. Below is what we knew. Is $D_5=\\gamma_5$ for finite $3$-groups with $\\gamma_2/\\gamma_3$ of exponent $\\ge9$ (this needs at least two invariants $\\ge9$ in $Q/\\gamma_2$, e.g. $C_9\\times C_9\\times C_3$)? With exponent $3$, $D_5=\\gamma_5$ whatever the invariants (Theorem [[thm:exp3gen|#]]). With any exponent it holds if $\\gamma_4^3\\subseteq\\gamma_5$ (Theorem [[thm:g4cube|#]]; Theorem [[thm:exp3h9|#]] is a special case), if $\\gamma_4^9\\subseteq\\gamma_5$ (Theorem [[thm:g4nine|#]], computer-assisted), and if $Q/\\gamma_2$ has at most two invariants larger than $3$ (Theorem [[thm:g4mu|#]], on paper); always $D_5\\subseteq\\gamma_4^9\\gamma_5$ (Corollary [[cor:g4nine|#]]). So a minimal counterexample has class $4$, cyclic centre and $\\gamma_4\\cong C_{3^k}$ with $k\\ge3$, $D_5=\\Omega_1(\\gamma_4)$, and at least three invariants $\\ge9$ in $Q/\\gamma_2$, the second largest of them at least $27$; the case $\\gamma_4\\cong C_9$ (Remark [[rem:g4c9|#]]) is settled. Open in general (the end of the paper's subsection “Groups with $\\gamma_4$ cyclic”; $s$ is the number of generators): elementary chains with $s\\ge6$ outside (T1) (except the cases of Remark [[rem:g4k3|#]] and Theorem [[thm:g4elem|#]](2)); non-elementary chains with $s\\ge5$ for $k=3$ and with $s\\ge4$ for every $k\\ge4$; for $s\\le3$ nothing is open (Theorem [[thm:g4three|#]], on paper, for every $k$). The settled cases are Theorems [[thm:g4small|#]], [[thm:g4t0|#]], [[thm:g4elem|#]] and [[thm:g4three|#]].", "D5-49", "closed"),
    ("q-theoremc", "Групповой аналог теоремы C: $D_{2c-1}(G)=1$ для метабелевых групп ступени $\\le c$? Для нечётных простых ответ положительный при всех $c$ (Гупта, 1991). При $p=2$ случай $c=3$ следует из $D_5\\subseteq\\gamma_4$ (Max Marchenko), случай $c=4$&nbsp;— из оценки $D_7(G)\\subseteq\\gamma_5(G)$ для всех групп (A. Tursunbaev, <a href=\"https://arxiv.org/abs/2612.21283\">arXiv:2612.21283</a>, (1.2); не проверено нами). Случай $c=5$: <b>да, условно</b>&nbsp;— $D_9=1$ для метабелевых групп ступени $\\le5$ (новый черновик статьи, на <a href=\"index.html\">главной</a>; через доказательство леммы 2.1(i) A. Tursunbaev, прочитанное чуть сильнее её формулировки). Открыт случай $p=2$, $c\\ge6$.",
     "The group analogue of Theorem C: $D_{2c-1}(G)=1$ for metabelian groups of class $\\le c$? For odd primes the answer is yes for every $c$ (Gupta, 1991). For $p=2$, the case $c=3$ follows from $D_5\\subseteq\\gamma_4$ (Max Marchenko), and $c=4$ from the bound $D_7(G)\\subseteq\\gamma_5(G)$ for all groups (A. Tursunbaev, <a href=\"https://arxiv.org/abs/2612.21283\">arXiv:2612.21283</a>, (1.2); not checked by us). The case $c=5$: <b>yes, conditionally</b>: $D_9=1$ for metabelian groups of class $\\le5$ (the new paper draft, on the <a href=\"index.html\">home page</a>; via A. Tursunbaev's proof of his Lemma 2.1(i), read slightly more strongly than its statement). Open for $p=2$, $c\\ge6$.", "D5-53", "open"),
    ("q-gupta3", "Вопрос S. Gupta (2016): верно ли $D_5(G)=\\gamma_5(G)$ для конечных метабелевых $2$-групп с тремя образующими? Для двух образующих это её теорема, а у нас&nbsp;— $D_n=\\gamma_n$ при всех $n$ (новый черновик статьи, на <a href=\"index.html\">главной</a>). Для трёх образующих (там же, раздел «Three generators»): $D_n=\\gamma_n$ при всех $n$, если $G'$ циклическая; $D_5\\ne\\gamma_5$ возможно, только если $\\exp(G'/\\gamma_5)\\ge\\exp(G/G')$; при $G/G'\\cong C_4^3$ и $|G'|\\le32$, а также при $\\exp(G/G')=8$ и $G'/\\gamma_5\\cong C_8\\times C_2$ контрпримера нет (без теорем Hales, Gupta и Gupta–Kaur); поэтому контрпример имеет порядок $\\ge2^{12}$ (условно: по теоремам Hales, Gupta и Gupta–Kaur). Эти результаты предложили Kimi K3.1 Pro и GLM&nbsp;5.3 (Open Math OS), мы их проверили вместе с рецензентом-агентом (Claude). Открыто.",
     "S. Gupta's question (2016): is $D_5(G)=\\gamma_5(G)$ for finite metabelian $2$-groups on three generators? For two generators it is her theorem, and we have $D_n=\\gamma_n$ for all $n$ (the new paper draft, on the <a href=\"index.html\">home page</a>). For three generators (same draft, section “Three generators”): $D_n=\\gamma_n$ for all $n$ if $G'$ is cyclic; $D_5\\ne\\gamma_5$ is possible only if $\\exp(G'/\\gamma_5)\\ge\\exp(G/G')$; there is no counterexample with $G/G'\\cong C_4^3$ and $|G'|\\le32$, nor with $\\exp(G/G')=8$ and $G'/\\gamma_5\\cong C_8\\times C_2$ (without the theorems of Hales, Gupta and Gupta–Kaur); hence a counterexample has order $\\ge2^{12}$ (conditionally on theorems of Hales, Gupta and Gupta–Kaur). These results were proposed by Kimi K3.1 Pro and GLM&nbsp;5.3 (Open Math OS) and checked by us together with a reviewer agent (Claude). Open.", "D5-56", "open"),
    ("q-central", "<b>Потерял смысл:</b> это был шаг сведения задачи 20.84, а она решена. Центральные произведения со склейкой по собственной подгруппе, когда $\\sigma$ не является $2^{j+1}$-й степенью: $12$ из $212$ разложений кандидатов порядков $2^8$–$2^9$ ничем не покрыты. Проекцией на $H$ это в общем случае не сделать: у $D_8\\circ_{\\langle t\\rangle}M_{16}$ кольцевое равенство нарушено при $n=4,5$.",
     "<b>Moot:</b> this was a step of the reduction of Problem 20.84, which is now solved. Central products glued along a proper subgroup when $\\sigma$ is not a $2^{j+1}$-th power: $12$ of the $212$ splittings of candidates of orders $2^8$–$2^9$ are covered by nothing. A projection to $H$ cannot do it in general: for $D_8\\circ_{\\langle t\\rangle}M_{16}$ the ring equality fails at $n=4,5$.", "D5-8", "closed"),
]

# Definitions and main statements from the tracker's registry (MATH-316, MATH-457). The public project
# D5 of the tracker (math.kaiku.tech) keeps a register of terms and of the paper's claims (label, number,
# statement, status), each with its permanent tag (D5 page 911; the tags are in site/blueprint.toml); the
# set EMBED_SET puts a hand-picked list of them out: the 13 terms and 14 claims this site showed from the
# project MATH (its set no. 1) until MATH-457. The set is public data: CORS lets browsers read it only on
# this origin, but anyone may fetch it. They come in twice: the build reads the set (registry()) and writes its texts into
# definitions.html, so the page has them without scripts and in the search; and embed_script(), the
# tracker's script, opens the current text of a term or claim in a cloud over every mark
#     <span data-kaiku-term="candidate">…</span>    <span data-kaiku-claim="thm:g4cube">…</span>
# (term(), claim_mark()). A term is named by its word or a spelling of it (in D5 the words are English),
# a claim by its label. The texts are the registry's, in English, the language of D5, each checked
# against the paper when it was put into the set (MATH-316, MATH-455); the build
# checks only that a claim's number is the number of its label in the .aux and that every mark names an
# entry of the set: references inside the texts ("Lemma 5.2") are not checked, so a renumbering of the
# paper means a look at the registry. The site is then no longer a function of the commits alone: the
# build prints a hash of the set it read. kaiku.js is our tracker's own script, loaded without SRI on
# the pages with marks. SCENE is the anim
# scene of the MATH wiki page 899 (on the tracker SCENE_ORIGIN), one block per language (its embed id, the caption, the frame's
# title), shown in a frame the tracker serves only to this origin.
# The Russian pages show the registry's Russian translations of the texts (PM-1373): the build reads the
# set a second time with ?lang=ru (REGISTRY_RU) and the clouds ask for Russian (data-kaiku-lang="ru" on
# the script). The Russian texts of the set are people's translations; if one were a machine's, made by
# the tracker off the request, the first request after a text changes may answer "pending": the build then
# stops (run it again in a few minutes) rather than publish the English text or an outdated translation
# on a Russian page, and a machine-translated text carries the tracker's note, on the page as in the cloud.
EMBED_ORIGIN = "https://math.kaiku.tech"
EMBED_SET = "407041d4b2010d0b86f47ae87156e8256ffa27d241107ada"  # D5, set no. 2 "D5 site (ispacex.github.io/d5)"
SCENE_ORIGIN = "https://default.kaiku.tech"  # the scene stays on the MATH wiki (page 899)


def embed_script(lang):
    ask = ' data-kaiku-lang="ru"' if lang == "ru" else ""
    return f'<script src="{EMBED_ORIGIN}/embed/kaiku.js" data-kaiku-set="{EMBED_SET}"{ask} async></script>'


SCENE = {"ru": ("112e0a885b56ad8911a65c34f33c488546ef849be52dcc48",
                "Нижний центральный ряд, размерные подгруппы и вопрос $D_5\\subseteq\\gamma_4$",
                "Нижний центральный ряд, размерные подгруппы и вопрос D₅ ⊆ γ₄"),
         "en": ("f4a3fd83a334e687851eba849a1d7f995135c7b717054081",
                "The lower central series, dimension subgroups and the question $D_5\\subseteq\\gamma_4$",
                "The lower central series, dimension subgroups and the question D₅ ⊆ γ₄")}
OPEN_CLAIM = {"q-main": "q:main", "q-tahara": "oq:torsion", "q-theoremc": "oq:theoremc"}  # open.html id -> claim
CLAIM_STATUS = {"paper": "p", "computer": "c", "open": "o", "lean": "l"}
REGISTRY = {}  # the set as the tracker gives it, in English: {"terms": [...], "claims": [...]}, filled by main()
REGISTRY_RU = {}  # the same set with its texts in Russian (?lang=ru), filled by main()
# the Russian words of the set's terms (the registry translates the definitions, not the words), as the
# Russian page wrote them from the project MATH
TERM_RU = {"dimension subgroup": "Размерные подгруппы", "augmentation ideal": "аугментационный идеал",
           "lower central series": "Нижний центральный ряд", "commutator": "коммутатор",
           "Jennings subgroups": "подгруппы Дженнингса",
           "lower exponent-p central series": "нижний экспоненциально-$p$-центральный ряд",
           "p-covering group": "$p$-накрывающая группа", "multiplier": "мультипликатор",
           "nucleus": "ядро $p$-накрывающей группы", "immediate descendant": "непосредственный потомок",
           "candidate": "кандидат", "lower central type": "тип нижнего центрального ряда", "Problem 20.84": "Задача $D_5$"}


def registry(lang=None):
    """The set's terms and claims, read from the tracker as this site's origin reads them; the build stops
    if they cannot be read (a page of definitions without them would be published empty)."""
    req = urllib.request.Request(f"{EMBED_ORIGIN}/embed/data/{EMBED_SET}" + (f"?lang={lang}" if lang else ""),
                                 headers={"Origin": ORIGIN, "User-Agent": "d5-site-build"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except Exception as e:  # noqa: BLE001 -- any failure stops the build
        sys.exit(f"cannot read the registry set {EMBED_SET} from {EMBED_ORIGIN}: {e}")
    if data.get("kind") != "set" or not data.get("terms") or not data.get("claims"):
        sys.exit(f"the registry set {EMBED_SET} is empty or not a set")
    return data


def check_registry():
    """Every claim of the set is a label of both drafts, with the same number (an open question of §7 is
    numbered there "§7, item 2", the section being that of sec:open, and in the .aux "2"); every term has
    its Russian word in TERM_RU."""
    sec = paper_entry("sec:open", "en")[1]
    for c in REGISTRY["claims"]:
        number = paper_entry(c["label"], "en")[1]
        want = c["number"]
        m = re.fullmatch(r"§(\d+), (?:item|п\.) (\d+)", want or "")
        if (m.group(2) if m and m.group(1) == sec else want) != number:
            sys.exit(f"the registry gives {c['label']} the number {want!r}, the .aux of {PDF['en']}.tex {number!r}")
    for x in REGISTRY["terms"]:
        if x["name"] not in TERM_RU:
            sys.exit(f"the term {x['name']!r} has no Russian word: add it to TERM_RU")
    # the set as written is English (D5's own language), not a translation
    for kind, key in (("terms", "name"), ("claims", "label")):
        for x in REGISTRY[kind]:
            if x.get("translation") or x.get("machineTranslated") or x.get("lang") not in (None, "en"):
                sys.exit(f"the registry set gives {x[key]!r} as a translation ({x.get('translation')!r}, "
                         f"{x.get('lang')!r}), not as written in English")
    # the Russian set: the same entries in the same order, each translated and up to date
    for kind, key in (("terms", "name"), ("claims", "label")):
        en, ru = REGISTRY[kind], REGISTRY_RU.get(kind) or []
        if [x[key] for x in en] != [x[key] for x in ru]:
            sys.exit(f"the Russian registry set lists other {kind} than the English one")
        for x in ru:
            if x.get("translation") not in ("machine", "human") or x.get("lang") != "ru" or x.get("translationOutdated"):
                sys.exit(f"the Russian text of {x[key]!r} is {x.get('translation')!r}"
                         f"{' (outdated)' if x.get('translationOutdated') else ''}: the tracker translates it in the "
                         "background, build again in a few minutes")
            if (x.get("translation") == "machine" or x.get("machineTranslated")) and not x.get("translationNote"):
                sys.exit(f"the machine translation of {x[key]!r} comes without its note")


def registry_text(kind, i, lang):
    """The entry number i of the set in the page's language: (item, lang of its text, its note or "")."""
    if lang == "ru":
        x = REGISTRY_RU[kind][i]
        return x, "ru", x.get("translationNote") or ""  # check_registry: a Russian translation
    return REGISTRY[kind][i], "en", ""


def note(s):
    return f'<p class="mt">{html.escape(s, quote=False)}</p>' if s else ""


def fold(x):
    return re.sub(r"\s+", " ", x.strip()).lower()


def term(name, text=None):
    """A mark that opens the registry's term `name` (its word or a spelling of it) in a cloud; the build
    stops if the set has no such term."""
    if not any(fold(name) in [fold(x["name"])] + [fold(v) for v in x.get("variants", [])] for x in REGISTRY["terms"]):
        sys.exit(f"the site marks the term {name!r}, which is not in the registry set {EMBED_SET}")
    return f'<span data-kaiku-term="{html.escape(name)}">{text if text is not None else name}</span>'


def claim_mark(label, text):
    """A mark that opens the registry's claim with this label in a cloud; the build stops if the set has
    no such claim."""
    if label.lower() not in [c["label"].lower() for c in REGISTRY["claims"]]:
        sys.exit(f"the site marks the claim {label!r}, which is not in the registry set {EMBED_SET}")
    return f'<span data-kaiku-claim="{html.escape(label)}">{text}</span>'


def scene(lang):
    sid, caption, title = SCENE[lang]
    return (f'<figure class="scene"><iframe src="{SCENE_ORIGIN}/embed/anim/{sid}" width="640" height="460" '
            f'title="{html.escape(title)}" loading="lazy" allowfullscreen></iframe>'
            f'<figcaption>{caption}</figcaption></figure>')


def registry_md(s):
    """The Markdown of a registry text, as far as the set uses it: paragraphs, "1." and "-" lists; formulas
    stay as $...$ for KaTeX."""
    out = []
    for para in re.split(r"\n\s*\n", s.strip()):
        lines = [x.strip() for x in para.split("\n") if x.strip()]
        items = [re.match(r"(\d+\.|-)\s+(.*)", x) for x in lines]
        if all(items):
            tag_ = "ol" if items[0].group(1)[0].isdigit() else "ul"
            out.append(f"<{tag_}>" + "".join(f"<li>{html.escape(m.group(2), quote=False)}</li>" for m in items) + f"</{tag_}>")
        else:
            head = [x for x, m in zip(lines, items) if not m]
            rest = [m for m in items if m]
            if rest and lines[0] == head[0] and all(items[1:]):
                tag_ = "ol" if rest[0].group(1)[0].isdigit() else "ul"
                out.append(f"<p>{html.escape(head[0], quote=False)}</p><{tag_}>"
                           + "".join(f"<li>{html.escape(m.group(2), quote=False)}</li>" for m in rest) + f"</{tag_}>")
            elif rest:
                sys.exit(f"registry_md: a paragraph with list lines it cannot read: {para!r}")
            else:
                out.append("<p>" + html.escape(" ".join(lines), quote=False) + "</p>")
    return "".join(out)


# Funnels of the searches: (id, ru title, en title, [(ru, en, n)], ref). The last step is the number
# of groups with D_5 != 1 (resp. z in D_5): zero in every search so far.
FUNNELS = [
    ("f210", "Порядок $2^{10}$, ступень $3$", "Order $2^{10}$, class $3$", [
        ("родители порядка $2^9$ (ступень $2$–$3$, циклическая $\\gamma_3$)", "parents of order $2^9$ (class $2$–$3$, cyclic $\\gamma_3$)", 1422862),
        ("шаг-$1$ потомки (ANUPQ)", "step-$1$ descendants (ANUPQ)", 1819675),
        ("ступени $3$", "of class $3$", 88809),
        ("кандидаты: центр цикличен, $n\\in\\gamma_3\\cap M_5$", "candidates: cyclic centre, $n\\in\\gamma_3\\cap M_5$", 3400),
        ("$D_5\\ne1$", "$D_5\\ne1$", 0)], "[[prop:1024]]"),
    ("f211", "Порядок $2^{11}$, ранг $4$", "Order $2^{11}$, rank $4$", [
        ("вершины порядка $2^{10}$, ранг $4$", "vertices of order $2^{10}$, rank $4$", 946663 + 52181),
        ("оставлены отсечением как родители", "kept by the pruning as parents", 52181),
        ("кандидаты порядка $2^{11}$", "candidates of order $2^{11}$", 52568),
        ("$D_5\\ne1$", "$D_5\\ne1$", 0)], ("[[sec:computations]], «Дальнейшее»", "[[sec:computations]], “Next”")),
    ("f211r5", "Порядок $2^{11}$, ранг $5$", "Order $2^{11}$, rank $5$", [
        ("потомки порядка $2^{10}$, ранг $5$, проверенные фильтрами", "descendants of order $2^{10}$, rank $5$, tested by the filters", 206519 + 44633 + 5002747 + 12557380),
        ("оставлены как родители (отсечение, теорема B, правило Тахары)", "kept as parents (pruning, Theorem B, Tahara's rule)", 206519),
        ("кандидаты порядка $2^{11}$ (после правила Тахары)", "candidates of order $2^{11}$ (after Tahara's rule)", 824),
        ("$D_5\\ne1$", "$D_5\\ne1$", 0)], ("[[sec:computations]], «Дальнейшее»", "[[sec:computations]], “Next”")),
    ("f212r4", "Порядок $2^{12}$, ранг $4$", "Order $2^{12}$, rank $4$", [
        ("вершины порядка $2^{11}$, ранг $4$, оставленные как родители", "vertices of order $2^{11}$, rank $4$, kept as parents", 396037),
        ("кандидаты порядка $2^{12}$", "candidates of order $2^{12}$", 20250),
        ("$D_5\\ne1$", "$D_5\\ne1$", 0)], "[[prop:4096r4]]"),
    ("f212r56", "Порядок $2^{12}$, ранги $5$ и $6$", "Order $2^{12}$, ranks $5$ and $6$", [
        ("вершины порядка $2^{11}$, ранги $5$ и $6$, оставленные как родители", "vertices of order $2^{11}$, ranks $5$ and $6$, kept as parents", 32431268 + 43486027),
        ("кандидаты порядка $2^{12}$", "candidates of order $2^{12}$", 141507 + 1358),
        ("$D_5\\ne1$", "$D_5\\ne1$", 0)], "[[prop:4096r56]]"),
    ("f212r7", "Порядок $2^{12}$, ранг $7$", "Order $2^{12}$, rank $7$", [
        ("вершины порядка $2^{11}$, ранг $7$, оставленные как родители", "vertices of order $2^{11}$, rank $7$, kept as parents", 16113 + 19),
        ("кандидаты порядка $2^{12}$", "candidates of order $2^{12}$", 12),
        ("$D_5\\ne1$", "$D_5\\ne1$", 0)], "[[prop:4096r7]]"),
    ("f38", "Порядок $3^8$", "Order $3^8$", [
        ("все группы порядка $3^8$", "all groups of order $3^8$", 1396077),
        ("ранг $3$ или $4$, ступень $4$", "rank $3$ or $4$, class $4$", 62257),
        ("неметабелевы (все ранга $3$)", "non-metabelian (all of rank $3$)", 904),
        ("$z\\in Q''\\cap M_5$", "$z\\in Q''\\cap M_5$", 699),
        ("$z\\in D_5$", "$z\\in D_5$", 0)], "[[thm:3e9]]"),
    ("f39", "Порядок $3^9$, ранги $3$–$4$", "Order $3^9$, ranks $3$–$4$", [
        ("все группы порядка $3^8$", "all groups of order $3^8$", 1396077),
        ("родители: ранг $3$–$4$, ступень $3$–$4$", "parents: rank $3$–$4$, class $3$–$4$", 771597),
        ("проходят фильтр по $p$-накрытию", "pass the $p$-cover filter", 3986),
        ("шаг-$1$ потомки", "step-$1$ descendants", 305583),
        ("ступень $4$, $Q''\\ne1$, центр цикличен", "class $4$, $Q''\\ne1$, cyclic centre", 64362),
        ("кандидаты: $z\\in Q''\\cap M_5$", "candidates: $z\\in Q''\\cap M_5$", 62245),
        ("$z\\in D_5$", "$z\\in D_5$", 0)], "[[thm:3e9]]"),
]

RUNS = [  # (what ru, what en, groups, result ru, result en, cost ru, cost en, code)
    ("все $2$-группы порядков $8$–$128$", "all $2$-groups of orders $8$–$128$", 2665,
     "$D_n=\\gamma_n$ при всех $n$", "$D_n=\\gamma_n$ for all $n$", "", "", "compute"),
    ("группы порядка $2^8$ ступени $\\ge3$", "groups of order $2^8$ of class $\\ge3$", 24328,
     "$D_n=\\gamma_n$ при всех $n$", "$D_n=\\gamma_n$ for all $n$", "", "", "compute"),
    ("метабелевы группы порядка $2^9$ ступени $3$ (сито Дженнингса)", "metabelian groups of order $2^9$ of class $3$ (Jennings sieve)", 1587389,
     "после сита $2792$, у всех $D_4=D_5=1$", "$2792$ left by the sieve, all $D_4=D_5=1$", "", "", "compute"),
    ("порядок $2^{10}$, ступень $3$ (ANUPQ)", "order $2^{10}$, class $3$ (ANUPQ)", 3400,
     "у всех кандидатов $D_4=D_5=1$", "all candidates $D_4=D_5=1$", "$63$ + $21$ проц.-ч", "$63$ + $21$ CPU-h", "compute/pq1024"),
    ("порядок $2^{11}$, ранги $2$–$7$", "order $2^{11}$, ranks $2$–$7$", 17 + 586 + 52568 + 824 + 13 + 9,
     "у всех кандидатов $D_4=D_5=1$", "all candidates $D_4=D_5=1$", "$\\approx20$ проц.-ч (ранг $4$), $\\approx83$ (ранг $5$)", "$\\approx20$ CPU-h (rank $4$), $\\approx83$ (rank $5$)", "compute/pq2048"),
    ("все $3$-группы порядков $3^4$–$3^6$", "all $3$-groups of orders $3^4$–$3^6$", 586,
     "$D_n=\\gamma_n$ при всех $n$", "$D_n=\\gamma_n$ for all $n$", "", "", "compute"),
    ("порядок $3^7$, ступень $4$, после сита", "order $3^7$, class $4$, after the sieve", 1202,
     "$D_5=1$ двумя методами", "$D_5=1$ by two methods", "", "", "compute"),
    ("порядок $3^8$, неметабелевы ступени $4$", "order $3^8$, non-metabelian of class $4$", 699,
     "$z\\notin D_5$ у всех", "$z\\notin D_5$ in all", "$26$ мин", "$26$ min", "compute/magnus"),
    ("порядок $3^9$, ранги $3$–$4$", "order $3^9$, ranks $3$–$4$", 62245,
     "$z\\notin D_5$ у всех; копредставления перепроверены ANUPQ", "$z\\notin D_5$ in all; presentations rechecked with ANUPQ",
     "$3$ ч $21$ мин на $4$ ядрах", "$3$ h $21$ min on $4$ cores", "compute/magnus"),
    ("случайные группы с $Q/\\gamma_2$ экспоненты $3$, $3^{10}$–$3^{79}$", "random groups with $Q/\\gamma_2$ of exponent $3$, $3^{10}$–$3^{79}$", 169,
     "$D_5=1$ у всех (проверка теоремы [[thm:exp3|#]])", "$D_5=1$ in all (a check of Thm. [[thm:exp3|#]])", "$5$ мин", "$5$ min", "compute/magnus"),
    ("факторы групп рипсовского типа, $2^{40}$–$2^{107}$", "quotients of Rips-type groups, $2^{40}$–$2^{107}$", 14,
     "$D_5=1$; $D_4\\ne1$ в трёх", "$D_5=1$; $D_4\\ne1$ in three", "", "", "compute/magnus"),
    ("$2$-группы порядка $2^9$ ступени $3$ с циклическим центром, после сита (кандидаты для $D_4\\ne\\gamma_4$)", "$2$-groups of order $2^9$ of class $3$ with cyclic centre, after the sieve (candidates for $D_4\\ne\\gamma_4$)", 4421,
     "у всех $D_4=1$", "$D_4=1$ in all", "$16$ мин на $10$ ядрах", "$16$ min on $10$ cores", "compute/magnus"),
    ("родители порядка $2^9$ для $D_4\\ne\\gamma_4$ при порядке $2^{10}$ (у $1\\,253\\,329$ есть допустимые $U$)", "parents of order $2^9$ for $D_4\\ne\\gamma_4$ at order $2^{10}$ ($1\\,253\\,329$ with admissible $U$)", 10208630,
     "ни одной $U$ с $D_4\\ne1$", "no $U$ with $D_4\\ne1$", "$25$ ч на $8$ ядрах", "$25$ h on $8$ cores", "compute/pq1024"),
    ("факторы группы Рипса, $2^{38}$ и ниже (проверок, с повторениями)", "quotients of Rips's group, $2^{38}$ and below (checks, with repetitions)", 26147,
     "ни одного с $D_4\\ne1$ (выборка)", "none with $D_4\\ne1$ (a sample)", "$15$ мин на $8$ ядрах", "$15$ min on $8$ cores", "compute/magnus"),
    ("$3$-группы порядков $3^6$–$3^8$ ступени $\\ge5$, после сита для $3$-кручения", "$3$-groups of order $3^6$–$3^8$ and class $\\ge5$, after the sieve for $3$-torsion", 1035,
     "$D_{c+1}=1$ у всех", "$D_{c+1}=1$ in all", "$11$ мин на $10$ ядрах", "$11$ min on $10$ cores", "compute/magnus"),
    ("$3$-группы порядка $3^9$ ступени $\\ge5$, после сита для $3$-кручения", "$3$-groups of order $3^9$ and class $\\ge5$, after the sieve for $3$-torsion", 27547,
     "$D_{c+1}=1$ у всех", "$D_{c+1}=1$ in all", "$5$ ч $36$ мин на $10$ ядрах", "$5$ h $36$ min on $10$ cores", "compute/magnus"),
]

TIMELINE = [  # (iso date, [(ru, en)])
    ("2026-10-14", [
        ("Проверена формализация Ионина–Михайлова–Петрова в Lean (сборка, аксиомы).",
         "The Lean formalization of Ionin–Mikhailov–Petrov audited (build, axioms)."),
        ("Размерные подгруппы групп в Lean: $\\gamma_n\\subseteq D_n$, $D_2=\\gamma_2$, вопрос о $D_5$ сформулирован.",
         "Group dimension subgroups in Lean: $\\gamma_n\\subseteq D_n$, $D_2=\\gamma_2$, the $D_5$ question stated."),
        ("Черновик статьи: сведение к $2$-группам ступени $3$; где не переносится доказательство для колец Ли.",
         "Paper draft: the reduction to $2$-groups of class $3$; where the Lie-ring proof does not transfer.")]),
    ("2026-10-15", [
        ("Точное вычисление $D_n$ для малых $p$-групп: все $2$-группы до $2^7$, $2^8$ ступени $\\ge3$, метабелевы $2^9$ ступени $3$, $3$-группы до $3^6$.",
         "Exact computation of $D_n$ for small $p$-groups: all $2$-groups up to $2^7$, $2^8$ of class $\\ge3$, metabelian $2^9$ of class $3$, $3$-groups up to $3^6$."),
        ("Оценка Тахары сверена с оригиналом; нет $3$-кручения до $3^7$ (Гупта–Тахара).",
         "Tahara's bound checked against the original; no $3$-torsion up to $3^7$ (Gupta–Tahara)."),
        ("Усечённая алгебра Магнуса: факторы групп рипсовского типа, $D_4\\ne1$ при $2^{84}$, $2^{90}$, $2^{107}$ доказано, $D_5=1$.",
         "Truncated Magnus algebra: quotients of Rips-type groups, $D_4\\ne1$ at $2^{84}$, $2^{90}$, $2^{107}$ proved, $D_5=1$.")]),
    ("2026-10-16", [
        ("Порядок $2^{10}$ закрыт: лемма о минимальном контрпримере, ANUPQ, $3400$ кандидатов.",
         "Order $2^{10}$ closed: the minimal-counterexample lemma, ANUPQ, $3400$ candidates."),
        ("Отсечение без потерь в дереве $2$-групп для $2^{11}$; ранги $2$–$3$ и $\\ge8$ закрыты.",
         "Lossless pruning of the $2$-group tree for $2^{11}$; ranks $2$–$3$ and $\\ge8$ closed."),
        ("$2^{11}$, ранг $4$: $52\\,568$ кандидатов, у всех $D_4=D_5=1$.",
         "$2^{11}$, rank $4$: $52\\,568$ candidates, all with $D_4=D_5=1$."),
        ("$2^{11}$, ранг $7$: потомки шага $2$ группы $(\\mathbb Z/2)^7$ взяты из SmallGroups ($1\\,112$ групп); $9$ кандидатов, у всех $D_4=D_5=1$.",
         "$2^{11}$, rank $7$: the step-$2$ descendants of $(\\mathbb Z/2)^7$ taken from SmallGroups ($1\\,112$ groups); $9$ candidates, all with $D_4=D_5=1$.")]),
    ("2026-10-17", [
        ("Групповой аналог теоремы C: у группы плато $D_7=1$; первый поиск при $c=4$; при $c=5$ $D_7\\ne1$, но $D_8\\cap\\gamma_5=1$.",
         "The group analogue of Theorem C: $D_7=1$ for the plateau group; the first search at $c=4$; at $c=5$, $D_7\\ne1$ but $D_8\\cap\\gamma_5=1$."),
        ("Порядок $3^8$: полный перебор, $904$ неметабелевы группы, у всех $D_5=1$.",
         "Order $3^8$: the full scan, $904$ non-metabelian groups, $D_5=1$ in all."),
        ("Порядок $3^9$: фильтр по $p$-накрытию, $62\\,245$ кандидатов, у всех $D_5=1$; ранг $5$ исключён на бумаге.",
         "Order $3^9$: the $p$-cover filter, $62\\,245$ candidates, $D_5=1$ in all; rank $5$ excluded on paper."),
        ("На бумаге: $D_5=\\gamma_5$ при $Q/\\gamma_2$ экспоненты $3$; лемма о кольцах Ли; $P^{*\\prime\\prime}=1$. Две независимые построчные рецензии.",
         "On paper: $D_5=\\gamma_5$ for $Q/\\gamma_2$ of exponent $3$; the Lie-ring lemma; $P^{*\\prime\\prime}=1$. Two independent line-by-line reviews.")]),
    ("2026-10-18", [
        ("$2^{11}$, ранг $6$: $13$ кандидатов, у всех $D_4=D_5=1$.",
         "$2^{11}$, rank $6$: $13$ candidates, all with $D_4=D_5=1$."),
        ("На бумаге: $D_5=\\gamma_5$, если у $Q/\\gamma_2$ не больше одного инварианта больше $3$ (в том числе $C_9\\times C_3^{s-1}$); независимая рецензия ошибок не нашла.",
         "On paper: $D_5=\\gamma_5$ when $Q/\\gamma_2$ has at most one invariant larger than $3$ (including $C_9\\times C_3^{s-1}$); an independent review found no errors."),
        ("Литература: что на самом деле анонсировал Тахара (с. 173) и поиск его отдельной работы.",
         "References: what Tahara actually announced (p. 173), and the search for his separate paper."),
        ("Проверка вычислением для $C_9\\times C_3^{s-1}$ и $C_{27},C_{81}\\times C_3^{s-1}$: $2\\,057$ групп, $4\\,537$ элементов $z$, ни один не лежит в $D_5$.",
         "Computer check for $C_9\\times C_3^{s-1}$ and $C_{27},C_{81}\\times C_3^{s-1}$: $2\\,057$ groups, $4\\,537$ elements $z$, none in $D_5$."),
        ("Аудит ANUPQ (<a href=\"https://ispacex.github.io/gap/\">ispacex.github.io/gap</a>): шаг порождения для $3^9$ повторён на исправленной версии, результат совпал побайтно.",
         "ANUPQ audit (<a href=\"https://ispacex.github.io/gap/\">ispacex.github.io/gap</a>): the $3^9$ descendant step was repeated with the fixed version, and the result is byte-identical."),
        ("На бумаге: $D_n(H\\circ E)=D_n(H)$ для центральных произведений с $D_8$, $Q_8$ и $M_{2^{k+2}}$ (присоединение центрального квадратного корня); у всех $386$ кандидатов порядков $2^6$–$2^9$ условия выполнены. Две независимые рецензии.",
         "On paper: $D_n(H\\circ E)=D_n(H)$ for central products with $D_8$, $Q_8$ and $M_{2^{k+2}}$ (adjoining a central square root); all $386$ candidates of orders $2^6$–$2^9$ satisfy the conditions. Two independent reviews."),
        ("На бумаге: склейка по собственной подгруппе $Z(E)$ — лемма о центральном корне любой степени (лемма 5.9). Перебор разложений $386$ кандидатов: $20$ раскладываются, у каждого есть разложение, покрытое предложением 5.8. Независимая рецензия и пересчёт другим методом.",
         "On paper: gluing along a proper subgroup of $Z(E)$ — a lemma on central roots of any degree (Lemma 5.9). The splittings of the $386$ candidates: $20$ split, each has a splitting covered by Prop. 5.8. An independent review and a recount by another method."),
        ("Lean: лемма 5.9 (центральный корень любой степени) доказана в Lean, без <code>sorry</code>, только стандартные аксиомы; начата формализация остальных результатов «на бумаге».",
         "Lean: Lemma 5.9 (a central root of any degree) is proved in Lean, with no <code>sorry</code> and only the standard axioms; formalizing the other paper results has started."),
        ("Lean: предложение 5.8 доказано в Lean во всех случаях ($D_8$, $Q_8$, $M_{2^{k+2}}$), вместе с кольцевым утверждением $\\mathbb Z[H]\\cap\\Delta(Q)^n=\\Delta(H)^n$; $Q_8$ и $M_{2^{k+2}}$ сводятся к $D_8$ через одну надгруппу $(Q\\times\\mathbb Z)/\\langle(s,-2)\\rangle$.",
         "Lean: Prop. 5.8 is proved in Lean in all cases ($D_8$, $Q_8$, $M_{2^{k+2}}$), with the ring statement $\\mathbb Z[H]\\cap\\Delta(Q)^n=\\Delta(H)^n$; $Q_8$ and $M_{2^{k+2}}$ reduce to $D_8$ through one overgroup $(Q\\times\\mathbb Z)/\\langle(s,-2)\\rangle$."),
        ("Lean: сведение (предложение 2.1, замечание 2.3) доказано по модулю явных гипотез — теорем Пасси, Грюнберга и $D_3=\\gamma_3$: от ступени $\\le3$ к конечно порождённым группам и к конечным $2$-группам ступени $3$; для конечных групп теорема Грюнберга не нужна.",
         "Lean: the reduction (Prop. 2.1, Remark 2.3) is proved modulo explicit hypotheses — the theorems of Passi and Gruenberg and $D_3=\\gamma_3$: from class $\\le3$ to finitely generated groups and to finite $2$-groups of class $3$; for finite groups Gruenberg's theorem is not needed."),
        ("Lean: лемма 6.3 и предложение 6.5 ($[\\gamma_2,\\gamma_2]\\subseteq\\gamma_5$; неметабелева $p$-группа ступени $4$ ранга $d$ имеет порядок $\\ge p^{d+5}$) доказаны в Lean без гипотез; вместо кольца Ли — группа $G/\\gamma_5$ и тождество Холла — Витта.",
         "Lean: Lemma 6.3 and Prop. 6.5 ($[\\gamma_2,\\gamma_2]\\subseteq\\gamma_5$; a non-metabelian $p$-group of class $4$ and rank $d$ has order $\\ge p^{d+5}$) are proved in Lean with no hypotheses; instead of the Lie ring, the group $G/\\gamma_5$ and the Hall–Witt identity."),
        ("Lean: теоремы 6.6 и 6.8 ($D_5=\\gamma_5$ при $G/\\gamma_2\\cong C_{3^a}\\times C_3^{s-1}$) доказаны в Lean по модулю теоремы 6.1 Тахары, записанной явной гипотезой и сверенной со сканом; оба подслучая, включая строку $s$ условия (E).",
         "Lean: Theorems 6.6 and 6.8 ($D_5=\\gamma_5$ for $G/\\gamma_2\\cong C_{3^a}\\times C_3^{s-1}$) are proved in Lean modulo Tahara's Theorem 6.1, stated as an explicit hypothesis and checked against the scan; both subcases, including the row $s$ of condition (E).")]),
    ("2026-10-19", [
        ("Lean: теорема 6.1 Тахары (описание $D_5$ для конечных групп ступени $\\le4$) доказана в Lean, без <code>sorry</code>, только стандартные аксиомы; теоремы 6.6 и 6.8 теперь доказаны в Lean без гипотез. При формализации найдена опечатка в нашей записи условия (C₂) Тахары; исправлена до доказательства.",
         "Lean: Tahara's Theorem 6.1 (the description of $D_5$ for finite groups of class $\\le4$) is proved in Lean, with no <code>sorry</code> and only the standard axioms; Theorems 6.6 and 6.8 are now proved in Lean with no hypotheses. The formalization found a typo in our transcription of Tahara's condition (C₂); it was fixed before the proof.")]),
    ("2026-10-20", [
        ("$2^{11}$, ранг $5$: $824$ кандидата, у всех $D_4=D_5=1$ (около $83$ процессорных часов, часть — в BOINC). Порядок $2^{11}$ закрыт целиком: контрпример, если он есть, имеет порядок $\\ge2^{12}$ (предложение [[prop:2048|#]]).",
         "$2^{11}$, rank $5$: $824$ candidates, all with $D_4=D_5=1$ (about $83$ CPU-hours, part of them on BOINC). Order $2^{11}$ is settled: a counterexample, if any, has order $\\ge2^{12}$ (Prop. [[prop:2048|#]]).")]),
    ("2026-10-21", [
        ("Повтор на ANUPQ с исправлениями аудита: поиск $2^{10}$ (все $858$ кусков, $3400$ кандидатов и ответы решётки) и ранги $2$–$4$, $7$, $8$ порядка $2^{11}$ совпали со старыми прогонами полностью. Оговорка к порядкам $2^{10}$ и $2^{11}$ снята.",
         "A repeat with ANUPQ with the audit fixes: the $2^{10}$ search (all $858$ chunks, $3400$ candidates and the lattice answers) and ranks $2$–$4$, $7$, $8$ of order $2^{11}$ agree exactly with the old runs. The caveat on orders $2^{10}$ and $2^{11}$ is lifted.")]),
    ("2026-10-22", [
        ("Точный критерий нетерминальности $p$-групп типа $(d,2,1)$ (теорема [[thm:nonterm|#]]): доказан на бумаге при нечётном $p$ и элементарной $P/\\gamma_2$, проверен вычислением на $3^8$, $3^7$, $5^7$, $7^7$. Вопрос снят из открытых.",
         "An exact criterion for nonterminality of $p$-groups of type $(d,2,1)$ (Theorem [[thm:nonterm|#]]): proved on paper for odd $p$ and elementary $P/\\gamma_2$, checked by computer at $3^8$, $3^7$, $5^7$, $7^7$. The question is removed from the open ones."),
        ("В статье: явная алгебра Ли типа $(3,3,1,1)$ с $[M_2,M_2]\\ne0$ — над $\\mathbb F_p$ при любом нечётном $p$ (приложение A); полный разбор случая $a=2$ теоремы [[thm:exp3plus|#]] (приложение B).",
         "In the paper: an explicit Lie algebra of type $(3,3,1,1)$ with $[M_2,M_2]\\ne0$ over $\\mathbb F_p$ for every odd $p$ (Appendix A); the full case $a=2$ of Theorem [[thm:exp3plus|#]] (Appendix B).")]),
    ("2026-10-23", [
        ("Утверждение о кандидатах в предложении [[prop:rank8|#]] доказано элементарно: у всякого кандидата $|\\Phi(Q)|\\ge16$, то есть ранг $\\le\\log_2|Q|-4$. Классификация групп порядка $2^9$ ранга $8$ и вычисление их потомков больше не нужны (остаются как проверка). В Lean доказано, что у кандидата не бывает $|P_2(Q)|\\le8$; доказана и лемма [[lem:z4|#]]. Следствие: контрпример порядка $2^{12}$, если он есть, имеет ранг $\\le8$.",
         "The statement on candidates in Prop. [[prop:rank8|#]] now has an elementary proof: every candidate has $|\\Phi(Q)|\\ge16$, i.e. rank $\\le\\log_2|Q|-4$. The classification of the groups of order $2^9$ and rank $8$ and the computation of their descendants are no longer needed (they remain as checks). Lean proves that no candidate has $|P_2(Q)|\\le8$, and also proves Lemma [[lem:z4|#]]. Consequence: a counterexample of order $2^{12}$, if any, has rank $\\le8$."),
        ("Lean: теорема Дженнингса в нужном случае — $D_5(Q)\\le Q\\cap(1+\\Delta_{\\mathbb F_2}(Q)^5)\\le Q^8\\gamma_2^4\\gamma_3^2$ для конечных $2$-групп ступени $\\le3$ (через базис Дженнингса и ряд Лазара); лемма [[lem:mincex|#]](a)–(c) при $D_3=\\gamma_3$; утверждение о $D_5$ предложения [[prop:rank8|#]] в предположении $D_3=\\gamma_3$ и предложения [[prop:1024|#]].",
         "Lean: Jennings' theorem in the case needed — $D_5(Q)\\le Q\\cap(1+\\Delta_{\\mathbb F_2}(Q)^5)\\le Q^8\\gamma_2^4\\gamma_3^2$ for finite $2$-groups of class $\\le3$ (via the Jennings basis and the Lazard series); Lemma [[lem:mincex|#]](a)–(c) given $D_3=\\gamma_3$; the $D_5$ statement of Prop. [[prop:rank8|#]] given $D_3=\\gamma_3$ and Prop. [[prop:1024|#]]."),
        ("Lean-формализация переведена на Lean/Mathlib v4.35.0 с системой модулей и подана в реестр <a href=\"https://palomar-registry.org\">Palomar</a>: девять теорем (теоремы [[thm:exp3|#]] и [[thm:exp3plus|#]], лемма [[lem:z4|#]], два утверждения предложения [[prop:rank8|#]] о кандидатах, включение Дженнингса и три условных: предложение [[prop:reduction|#]], лемма [[lem:mincex|#]](a)–(c), утверждение о $D_5$ из предложения [[prop:rank8|#]]); механическая проверка пройдена, автоматическая (ИИ) проверка не выявила блокирующих проблем; запись зарегистрирована: <a href=\"https://palomar-registry.org/entry.html?id=PALOMAR-2026-10-23-000007&amp;version=1\">PALOMAR-2026-10-23-000007</a>.",
         "The Lean formalization has been ported to Lean/Mathlib v4.35.0 with the module system and submitted to the <a href=\"https://palomar-registry.org\">Palomar</a> registry: nine theorems (Theorems [[thm:exp3|#]] and [[thm:exp3plus|#]], Lemma [[lem:z4|#]], the two statements of Prop. [[prop:rank8|#]] on candidates, Jennings' inclusion, and three conditional ones: Prop. [[prop:reduction|#]], Lemma [[lem:mincex|#]](a)–(c), the $D_5$ statement of Prop. [[prop:rank8|#]]); the mechanical check passed and the automated (AI) review found no blocking problem; registered as <a href=\"https://palomar-registry.org/entry.html?id=PALOMAR-2026-10-23-000007&amp;version=1\">PALOMAR-2026-10-23-000007</a>."),
        ("Сертификаты для предложения [[prop:1024|#]]: каждая из $3400$ групп порядка $2^{10}$, заданная своим pc-представлением, снабжена конечным модулем и матрицами; Lean проверяет соотношения, обращение в нуль всех произведений четырёх $(g-1)$ и точность, откуда $D_4=D_5=1$ и порядок $2^{10}$. Сами $3400$ проверок выполняются скомпилированным кодом (<code>native_decide</code>), а не ядром; корректность самого проверяющего алгоритма (успешная проверка даёт точное представление, убивающее $\\Delta^4$) доказана в Lean и проверена ядром. Полнота списка — лемма [[lem:mincex|#]](d) и вычисление ANUPQ. " + gh("compute/cert1024", "Данные и скрипты") + ".",
         "Certificates for Prop. [[prop:1024|#]]: each of the $3400$ groups of order $2^{10}$, given by its pc presentation, comes with a finite module and matrices; Lean checks the relations, that all products of four $(g-1)$ vanish, and faithfulness, hence $D_4=D_5=1$ and order $2^{10}$. The $3400$ checks run as compiled code (<code>native_decide</code>), not in the kernel; the soundness of the checker (a passing check gives a faithful representation killing $\\Delta^4$) is proved in Lean and kernel-checked. The completeness of the list is Lemma [[lem:mincex|#]](d) and the ANUPQ computation. " + gh("compute/cert1024", "Data and scripts") + "."),
        ("Lean: теорема [[thm:pcover|#]] ($P^{*\\prime\\prime}=1$; для любого центрального расширения подгруппой экспоненты $p$, так как в Mathlib нет $p$-накрывающей группы), замечание [[rem:metab|#]], лемма [[lem:mincex|#]](d) (минимальный контрпример — непосредственный потомок шага $1$) и лемма [[lem:filter|#]] (фильтр родителей). Оставшиеся результаты «на бумаге» и классические гипотезы ($D_3=\\gamma_3$, теоремы Пасси и Грюнберга) — в плане формализации.",
         "Lean: Theorem [[thm:pcover|#]] ($P^{*\\prime\\prime}=1$; for every central extension by a subgroup of exponent $p$, since Mathlib has no $p$-covering group), Remark [[rem:metab|#]], Lemma [[lem:mincex|#]](d) (a minimal counterexample is an immediate descendant of step size $1$) and Lemma [[lem:filter|#]] (the filter on parents). The remaining paper results and the classical hypotheses ($D_3=\\gamma_3$, the theorems of Passi and Gruenberg) are next in the formalization plan."),
        ("Lean: $D_3(G)=\\gamma_3(G)$ для всякой группы (Хигман, Рис, Пасси). Для конечных групп — из формализованной теоремы 4.1 Тахары, в общем случае — через конечную порождённость и конечные факторы конечно порождённых групп ступени $\\le2$. Гипотеза $D_3=\\gamma_3$ снята из предложения [[prop:reduction|#]], замечания [[rem:bounded|#]], леммы [[lem:mincex|#]], предложения [[prop:rank8|#]] и вывода предложения [[prop:1024|#]] из сертификатов.",
         "Lean: $D_3(G)=\\gamma_3(G)$ for every group (Higman, Rees, Passi). For finite groups from the formalized Theorem 4.1 of Tahara, in general via finite generation and finite quotients of finitely generated groups of class $\\le2$. The hypothesis $D_3=\\gamma_3$ is dropped from Proposition [[prop:reduction|#]], Remark [[rem:bounded|#]], Lemma [[lem:mincex|#]], Proposition [[prop:rank8|#]] and the derivation of Proposition [[prop:1024|#]] from the certificates."),
        ("Lean: лемма [[lem:qpp|#]] — $D_{p+2}(Q)\\subseteq Q''\\cap M_{p+2}(Q)$, где $M_n=Q\\cap(1+\\Delta_{\\mathbb F_p}(Q)^n)$, для конечных $p$-групп ступени $\\le p+1$, $p$ нечётно; при $p=3$ и $D_5\\ne1$ отсюда $Q''\\ne1$ и $d(Q)\\ge3$. Теорема Гупты–Тахары ($D_{p+2}=\\gamma_{p+2}$ для метабелевых $p$-групп, $p$ нечётно) — явная гипотеза; формулировка сверена со сканом оригинала. " + gh("groups/GroupDimension/MetabelianOdd.lean", "Lean", "mem_of_mem_D_add_two") + ".",
         "Lean: Lemma [[lem:qpp|#]] — $D_{p+2}(Q)\\subseteq Q''\\cap M_{p+2}(Q)$, where $M_n=Q\\cap(1+\\Delta_{\\mathbb F_p}(Q)^n)$, for finite $p$-groups of class $\\le p+1$, $p$ odd; for $p=3$ and $D_5\\ne1$ this gives $Q''\\ne1$ and $d(Q)\\ge3$. Gupta–Tahara's theorem ($D_{p+2}=\\gamma_{p+2}$ for metabelian $p$-groups, $p$ odd) is an explicit hypothesis; its wording was checked against the scan of the original. " + gh("groups/GroupDimension/MetabelianOdd.lean", "Lean", "mem_of_mem_D_add_two") + ".")]),
    ("2026-10-24", [
        ("Lean: лемма [[lem:mincex3|#]] — минимальный контрпример при $p=3$: $3$-группа наименьшего порядка с $D_5\\ne\\gamma_5$ имеет класс $4$, $Q''\\ne1$, $d(Q)\\ge3$, циклический центр, $D_5(Q)=\\Omega_1(Z(Q))=\\langle z\\rangle$ порядка $3$ с $z\\in Q''\\cap M_5(Q)$, где $M_5=Q\\cap(1+\\Delta_{\\mathbb F_3}(Q)^5)$, и $P_c(Q)=\\langle z\\rangle$, т.е. $Q$ — непосредственный потомок шага $1$ группы $Q/\\langle z\\rangle$. Явные гипотезы: теорема Пасси $D_4^2\\subseteq\\gamma_4$ и теорема Гупты–Тахары ($D_{p+2}=\\gamma_{p+2}$ для метабелевых $p$-групп, $p$ нечётно). " + gh("groups/GroupDimension/MinimalThree.lean", "Lean", "minimal_three") + ".",
         "Lean: Lemma [[lem:mincex3|#]] — the minimal counterexample for $p=3$: a $3$-group of least order with $D_5\\ne\\gamma_5$ has class $4$, $Q''\\ne1$, $d(Q)\\ge3$, cyclic centre, $D_5(Q)=\\Omega_1(Z(Q))=\\langle z\\rangle$ of order $3$ with $z\\in Q''\\cap M_5(Q)$, where $M_5=Q\\cap(1+\\Delta_{\\mathbb F_3}(Q)^5)$, and $P_c(Q)=\\langle z\\rangle$, i.e. $Q$ is an immediate descendant of step size $1$ of $Q/\\langle z\\rangle$. Explicit hypotheses: Passi's $D_4^2\\subseteq\\gamma_4$ and Gupta–Tahara's theorem ($D_{p+2}=\\gamma_{p+2}$ for metabelian $p$-groups, $p$ odd). " + gh("groups/GroupDimension/MinimalThree.lean", "Lean", "minimal_three") + "."),
        ("Lean: теорема [[thm:nonterm|#]], «⇒»: если $P$ типа $(d,2,1)$ с элементарной абелевой $P/\\gamma_2$ ($p$ нечётно) нетерминальна в смысле леммы [[lem:ntQ|#]] (есть $Q$ с центральной подгруппой $\\langle z\\rangle$ порядка $p$, $Q/\\langle z\\rangle\\cong P$ и $\\gamma_4(Q)\\ne1$), то выполнены (N1)–(N3), а система (E)+(J) разрешима при $c=1$ для любого выбора $u,v,w,x_i$ и показателей. Без дополнительных гипотез; лемма [[lem:ntQ|#]] пока только на бумаге. " + gh("groups/GroupDimension/Nonterminal.lean", "Lean", "nonterminal_necessary") + ".",
         "Lean: Theorem [[thm:nonterm|#]], “⇒”: if a group $P$ of type $(d,2,1)$ with $P/\\gamma_2$ elementary abelian ($p$ odd) is nonterminal in the sense of Lemma [[lem:ntQ|#]] (some $Q$ has a central subgroup $\\langle z\\rangle$ of order $p$ with $Q/\\langle z\\rangle\\cong P$ and $\\gamma_4(Q)\\ne1$), then (N1)–(N3) hold and (E)+(J) has a solution with $c=1$, for every choice of $u,v,w,x_i$ and of the exponents. No extra hypotheses; Lemma [[lem:ntQ|#]] is still on paper only. " + gh("groups/GroupDimension/Nonterminal.lean", "Lean", "nonterminal_necessary") + "."),
        ("Lean: теорема [[thm:nonterm|#]], «⇐»: если $P$ ($p$ нечётно, $\\gamma_4=1$, $|\\gamma_3|=p$) порождена $x_1,\\dots,x_d$ с $|P/\\gamma_2|=p^d$, дана нормальная форма $u,v,w,x_i$, выполнено (N2) и система (E)+(J) разрешима при $c=1$, то $P$ нетерминальна в смысле леммы [[lem:ntQ|#]]. Вместе с «⇒» — критерий относительно данной нормальной формы. Группа $Q$ строится не pc-копредставлением, а присоединением $x_i$ по одному полупрямыми произведениями с $\\mathbb Z$ к $\\langle u,v,w,z\\rangle$; $z$-компонента нужного для этого тождества Якоби — это (J), а остальная часть выполнена в $P$. Лемма [[lem:ntQ|#]] пока только на бумаге. " + gh("groups/GroupDimension/NonterminalSufficient.lean", "Lean", "nonterminal_iff") + ".",
         "Lean: Theorem [[thm:nonterm|#]], “⇐”: if $P$ ($p$ odd, $\\gamma_4=1$, $|\\gamma_3|=p$) is generated by $x_1,\\dots,x_d$ with $|P/\\gamma_2|=p^d$, a normal form $u,v,w,x_i$ is given, (N2) holds and (E)+(J) has a solution with $c=1$, then $P$ is nonterminal in the sense of Lemma [[lem:ntQ|#]]. With “⇒” this is the criterion relative to a given normal form. The group $Q$ is built not by a pc-presentation but by adjoining the $x_i$ one at a time to $\\langle u,v,w,z\\rangle$ as semidirect products with $\\mathbb Z$; the Jacobi identity this needs has $z$-component (J), and its remaining part holds in $P$. Lemma [[lem:ntQ|#]] is still on paper only. " + gh("groups/GroupDimension/NonterminalSufficient.lean", "Lean", "nonterminal_iff") + "."),
        ("Lean: алгебра Ли приложения [[app:lie|#]] (замечание [[rem:lie|#]](2)): над любым коммутативным кольцом скобки $[e,k_i]=u_i$, $[k_1,k_2]=\\rho$, $[k_1,u_2]=t$, $[k_2,u_1]=-t$, $[e,\\rho]=2t$, $[e,t]=w$, $[u_1,u_2]=w$ задают алгебру Ли, порождённую $e,k_1,k_2$; над любым полем она имеет тип $(3,3,1,1)$ и $[\\gamma_2,\\gamma_2]\\ne0$. Значит, в аналоге леммы [[lem:lie|#]] для алгебр Ли условие на $\\gamma_2/\\gamma_3$ (не более двух образующих) точное: трёх уже недостаточно. " + gh("groups/GroupDimension/LieThreeThree.lean", "Lean", "exists_lie_three_three") + ".",
         "Lean: the Lie algebra of Appendix [[app:lie|#]] (Remark [[rem:lie|#]](2)): over any commutative ring the brackets $[e,k_i]=u_i$, $[k_1,k_2]=\\rho$, $[k_1,u_2]=t$, $[k_2,u_1]=-t$, $[e,\\rho]=2t$, $[e,t]=w$, $[u_1,u_2]=w$ define a Lie algebra generated by $e,k_1,k_2$; over any field it has type $(3,3,1,1)$ and $[\\gamma_2,\\gamma_2]\\ne0$. So in the Lie analogue of Lemma [[lem:lie|#]] the hypothesis on $\\gamma_2/\\gamma_3$ (at most two generators) is sharp: three do not suffice. " + gh("groups/GroupDimension/LieThreeThree.lean", "Lean", "exists_lie_three_three") + "."),
        ("Lean: теорема Грюнберга в том виде, в каком она используется в предложении [[prop:reduction|#]]: в конечно порождённой нильпотентной группе элемент, никакая нечётная степень которого не равна $1$, отделяется некоторой конечной $2$-фактор-группой. Попутно — финитная аппроксимируемость конечно порождённых нильпотентных групп (индукцией по ступени). Теперь предложение [[prop:reduction|#]] в Lean зависит от одной гипотезы — теоремы Пасси $D_4^2\\subseteq\\gamma_4$. " + gh("groups/GroupDimension/Gruenberg.lean", "Lean", "gruenbergResidualTwo") + ".",
         "Lean: Gruenberg's theorem in the form Proposition [[prop:reduction|#]] needs: in a finitely generated nilpotent group, an element none of whose odd powers is $1$ survives in some finite $2$-group quotient. Along the way, finitely generated nilpotent groups are residually finite (by induction on the class). Proposition [[prop:reduction|#]] in Lean now has one hypothesis, Passi's theorem $D_4^2\\subseteq\\gamma_4$. " + gh("groups/GroupDimension/Gruenberg.lean", "Lean", "gruenbergResidualTwo") + "."),
        ("Lean: теорема Пасси $D_4(G)^2\\subseteq\\gamma_4(G)$ для всякой группы. Доказательство идёт через отображение $\\psi_3$ Тахары, уже формализованное для его теоремы 6.1: для $g\\in D_4$ конечной $p$-группы ступени $\\le3$ условия Тахары дают $g=\\prod_{i\\lt j}[x_i^{d(i)},x_j]^{u_{ij}d(j)/d(i)}$, а отсюда $g^2=1$; общий случай — через силовские подгруппы, конечную порождённость и финитную аппроксимируемость. Теперь предложение [[prop:reduction|#]] и замечание [[rem:bounded|#]] доказаны в Lean без гипотез, а в лемме [[lem:mincex3|#]] осталась одна — теорема Гупты–Тахары. " + gh("groups/GroupDimension/Passi.lean", "Lean", "passiDFourSquare") + ".",
         "Lean: Passi's theorem $D_4(G)^2\\subseteq\\gamma_4(G)$ for every group. The proof goes through Tahara's map $\\psi_3$, already formalized for his Theorem 6.1: for $g\\in D_4$ of a finite $p$-group of class $\\le3$, Tahara's conditions give $g=\\prod_{i\\lt j}[x_i^{d(i)},x_j]^{u_{ij}d(j)/d(i)}$, and hence $g^2=1$; the general case goes through Sylow subgroups, finite generation and residual finiteness. Proposition [[prop:reduction|#]] and Remark [[rem:bounded|#]] are now proved in Lean without hypotheses, and Lemma [[lem:mincex3|#]] keeps one, Gupta–Tahara's theorem. " + gh("groups/GroupDimension/Passi.lean", "Lean", "passiDFourSquare") + "."),
        ("Группа Рипса по копредставлению Тахары 1978: $D_4=\\{1,y_1^{128}\\}$; все собственные подгруппы и все проверенные факторы имеют $D_4=1$, так что проверенные секции калибровки ниже $2^{38}$ не дают (секции $H/N$ не проверялись). " + gh("compute/magnus/README.md", "Код") + ".",
         "Rips's group from Tahara's 1978 presentation: $D_4=\\{1,y_1^{128}\\}$; every proper subgroup and every quotient checked has $D_4=1$, so the sections checked give no calibration below $2^{38}$ (proper sections $H/N$ not checked). " + gh("compute/magnus/README.md", "Code") + ".")]),
    ("2026-10-25", [
        ("$3$-группа Бартольди–Михайлова с $D_7\\ne\\gamma_7$: порядок $3^{494}$ снижен до $3^{493}$ (три фактора по центральным подгруппам порядка $3$, не содержащим $\\omega$); у этих трёх групп циклический центр, так что ни один их собственный фактор свидетеля не сохраняет. Подгруппы: довод BM не применим ни к какой секции $H/N$, в которой $\\omega$ выживает, при $\\Phi(Q)\\langle x_1,\\dots,x_4\\rangle\\le H<Q$, $Q=G$ или $G/\\langle u\\rangle$ (если $e_i^{3^{2i}}\\in\\gamma_2(H)N$ при всех $i$, то $\\omega\\in N$); прочие подгруппы, другие рассуждения и новые свидетели в факторах не проверялись. " + gh("compute/magnus/bm494/README.md", "Код") + ".",
         "The Bartholdi–Mikhailov $3$-group with $D_7\\ne\\gamma_7$: order $3^{494}$ brought down to $3^{493}$ (three quotients by central subgroups of order $3$ not containing $\\omega$); these three groups have cyclic centre, so none of their proper quotients keeps the witness. Subgroups: BM's argument applies to no section $H/N$ in which $\\omega$ survives, for $\\Phi(Q)\\langle x_1,\\dots,x_4\\rangle\\le H<Q$, $Q=G$ or $G/\\langle u\\rangle$ (if $e_i^{3^{2i}}\\in\\gamma_2(H)N$ for all $i$, then $\\omega\\in N$); other subgroups, other arguments, and new witnesses in quotients, not checked. " + gh("compute/magnus/bm494/README.md", "Code") + "."),
        ("$3$-группа с $3$-кручением в каком-либо $D_n/\\gamma_n$ имеет порядок $\\ge3^9$: сведение к примеру наименьшего порядка (циклический центр, цоколь в $D_{c+1}\\cap Q''\\cap M_{c+1}$) и перебор всех $3$-групп порядков $3^6$–$3^8$ ступени $\\ge5$; ступень $4$ — теорема о $D_5$ до $3^9$. " + gh("compute/magnus/README.md", "Код") + ".",
         "A $3$-group with $3$-torsion in some $D_n/\\gamma_n$ has order $\\ge3^9$: a reduction to a least-order example (cyclic centre, socle in $D_{c+1}\\cap Q''\\cap M_{c+1}$) and a run over all $3$-groups of order $3^6$–$3^8$ and class $\\ge5$; class $4$ is the $D_5$ theorem up to $3^9$. " + gh("compute/magnus/README.md", "Code") + "."),
        ("Та же оценка поднята до $3^{10}$: порядок $3^9$, ступень $\\ge5$. Пример наименьшего порядка — потомок шага $1$ группы порядка $3^8$; из $66\\,569$ родителей проверку на $p$-накрывающей проходят $4627$, у всех $27\\,547$ потомков, прошедших сито, $D_{c+1}=1$; шаг порождения повторён на исправленном ANUPQ с тем же результатом. " + gh("compute/magnus/README.md", "Код") + ".",
         "The same bound raised to $3^{10}$: order $3^9$, class $\\ge5$. A least-order example is a step-$1$ descendant of a group of order $3^8$; of $66\\,569$ parents $4627$ pass the $p$-cover test, and all $27\\,547$ descendants that pass the sieve have $D_{c+1}=1$; the descendant step was repeated with the fixed ANUPQ, with the same result. " + gh("compute/magnus/README.md", "Code") + ".")]),
    ("2026-10-27", [
        ("$2$-группа с $D_4\\ne\\gamma_4$ имеет порядок $\\ge2^{11}$ (наименьший известный пример — группа Рипса, $2^{38}$). Порядок $2^9$ — ситом по SmallGroups ($4\\,421$ кандидат), порядок $2^{10}$ — по всем $10\\,208\\,630$ родителям порядка $2^9$, где $n\\in D_4$ — линейное условие на $p$-накрывающей группе. " + gh("compute/pq1024/README.md", "Код") + ".",
         "A $2$-group with $D_4\\ne\\gamma_4$ has order $\\ge2^{11}$ (the smallest known example is Rips's group, $2^{38}$). Order $2^9$ by a sieve over SmallGroups ($4\\,421$ candidates), order $2^{10}$ by all $10\\,208\\,630$ parents of order $2^9$, with $n\\in D_4$ a linear condition on the $p$-covering group. " + gh("compute/pq1024/README.md", "Code") + ".")]),
    ("2026-11-07", [
        ("$3$-кручение: $D_5=\\gamma_5$ для всякой конечной $3$-группы, у которой $\\gamma_2/\\gamma_3$ имеет экспоненту $3$, при любых инвариантах $Q/\\gamma_2$ (теорема [[thm:exp3gen|#]]; теоремы [[thm:exp3|#]] и [[thm:exp3plus|#]] — её следствия). Доказано на бумаге и проверено независимой рецензией; в тот же день формально проверено в Lean вместе с теоремой 6.1 Тахары (" + gh("groups/GroupDimension/TaharaTheorem.lean", "Lean", "D_five_eq_gamma_five_of_exp_L1_three") + "). У минимального контрпримера теперь $\\exp(\\gamma_2/\\gamma_3)\\ge9$ (вместо «двух инвариантов $\\ge9$») и $\\gamma_4\\le Z$ циклична.",
         "$3$-torsion: $D_5=\\gamma_5$ for every finite $3$-group with $\\gamma_2/\\gamma_3$ of exponent $3$, whatever the invariants of $Q/\\gamma_2$ (Theorem [[thm:exp3gen|#]]; Theorems [[thm:exp3|#]] and [[thm:exp3plus|#]] are its corollaries). Proved on paper and checked by an independent review; formally verified in Lean the same day, together with Tahara's Theorem 6.1 (" + gh("groups/GroupDimension/TaharaTheorem.lean", "Lean", "D_five_eq_gamma_five_of_exp_L1_three") + "). A minimal counterexample now has $\\exp(\\gamma_2/\\gamma_3)\\ge9$ (instead of “two invariants $\\ge9$”) and $\\gamma_4\\le Z$ cyclic."),
        ("Новая версия записи <a href=\"https://palomar-registry.org/entry.html?id=PALOMAR-2026-10-23-000007&amp;version=2\">PALOMAR-2026-10-23-000007</a> зарегистрирована в реестре Palomar (версия 2, коммит <code>508a336</code> репозитория group-dimension): теперь десять теорем — добавлена теорема [[thm:exp3gen|#]]; предложение [[prop:reduction|#]] и лемма [[lem:mincex|#]](a)–(c) — без дополнительных гипотез, утверждение о $D_5$ из предложения [[prop:rank8|#]] — с явной гипотезой (предложение [[prop:1024|#]]). Механическая проверка пройдена, автоматическая (ИИ) проверка не выявила блокирующих проблем.",
         "A new version of the record <a href=\"https://palomar-registry.org/entry.html?id=PALOMAR-2026-10-23-000007&amp;version=2\">PALOMAR-2026-10-23-000007</a> is registered in the Palomar registry (version 2, commit <code>508a336</code> of group-dimension): ten theorems now, with Theorem [[thm:exp3gen|#]] added; Prop. [[prop:reduction|#]] and Lemma [[lem:mincex|#]](a)–(c) without additional hypotheses, the $D_5$ statement of Prop. [[prop:rank8|#]] with an explicit hypothesis (Prop. [[prop:1024|#]]). The mechanical check passed and the automated (AI) review found no blocking problem."),
        ("$3$-кручение (продолжение): $D_5=\\gamma_5$, если $G/\\gamma_2$ — конечная $3$-группа, $\\gamma_4^3\\subseteq\\gamma_5$ и $\\gamma_2^9\\subseteq\\gamma_4$ (теорема [[thm:exp3h9|#]]); $\\gamma_2/\\gamma_3$ и $\\gamma_3/\\gamma_4$ могут иметь экспоненту $9$, теорема [[thm:exp3gen|#]] — частный случай. Доказано на бумаге и проверено независимой рецензией. Следствие: у минимального контрпримера с $\\gamma_4\\cong C_3$ найдутся $x,y$ с $[x^9,y]\\notin\\gamma_4$. Из $100$ найденных ранее групп с $\\gamma_4\\cong C_3$ теорема покрывает $71$; в первом прогоне целевого поиска ($68$ групп с $\\gamma_4\\cong C_3$, из них $21$ с условием $\\gamma_2^9\\subseteq\\gamma_4$ и $47$ без него) ни один кандидат $z$ не лежит в $D_5$.",
         "$3$-torsion, continued: $D_5=\\gamma_5$ whenever $G/\\gamma_2$ is a finite $3$-group, $\\gamma_4^3\\subseteq\\gamma_5$ and $\\gamma_2^9\\subseteq\\gamma_4$ (Theorem [[thm:exp3h9|#]]); $\\gamma_2/\\gamma_3$ and $\\gamma_3/\\gamma_4$ may have exponent $9$, and Theorem [[thm:exp3gen|#]] is the special case. Proved on paper and checked by an independent review. Consequence: a minimal counterexample with $\\gamma_4\\cong C_3$ has $x,y$ with $[x^9,y]\\notin\\gamma_4$. Of the $100$ groups with $\\gamma_4\\cong C_3$ found earlier, the theorem covers $71$; in the first run of a targeted search ($68$ groups with $\\gamma_4\\cong C_3$, $21$ of them with $\\gamma_2^9\\subseteq\\gamma_4$ and $47$ without) no candidate $z$ lies in $D_5$."),
        ("Гупта–Тахара при $p=3$ доказана и формально проверена: $D_5=\\gamma_5$, если $G/\\gamma_2$ — конечная $p$-группа, $p$ нечётно, и $[\\gamma_2,\\gamma_2]\\subseteq\\gamma_5$ (теорема [[thm:gt3|#]]), через теорему 6.1 Тахары; метабелевость делает $\\gamma_2$ модулем над коммутативным кольцом $\\mathbb Z[G/\\gamma_2]$, и ограничение $\\exp(\\gamma_2/\\gamma_3)=3$ не нужно. Проверено независимой рецензией и в Lean, " + gh("groups/GroupDimension/GuptaTaharaThree.lean", "GuptaTaharaThree.lean", "D_five_eq_gamma_five_of_metabelian") + "; леммы [[lem:qpp|#]] (при $p=3$) и [[lem:mincex3|#]] больше не опираются на гипотезу.",
         "Gupta–Tahara at $p=3$ proved and formally verified: $D_5=\\gamma_5$ whenever $G/\\gamma_2$ is a finite $p$-group, $p$ odd, and $[\\gamma_2,\\gamma_2]\\subseteq\\gamma_5$ (Theorem [[thm:gt3|#]]), through Tahara's Theorem 6.1; metabelianity makes $\\gamma_2$ a module over the commutative ring $\\mathbb Z[G/\\gamma_2]$, and the restriction $\\exp(\\gamma_2/\\gamma_3)=3$ is not needed. Checked by an independent review and in Lean, " + gh("groups/GroupDimension/GuptaTaharaThree.lean", "GuptaTaharaThree.lean", "D_five_eq_gamma_five_of_metabelian") + "; Lemmas [[lem:qpp|#]] (at $p=3$) and [[lem:mincex3|#]] no longer rest on the hypothesis."),
        ("Теорема [[thm:exp3h9|#]] ($\\gamma_4^3\\subseteq\\gamma_5$, $\\gamma_2^9\\subseteq\\gamma_4$) формально проверена: " + gh("groups/GroupDimension/TaharaTheorem.lean", "TaharaTheorem.lean", "D_five_eq_gamma_five_of_g4_cube_g2_nine") + ", доказательство в " + gh("groups/GroupDimension/ExpNine.lean", "ExpNine.lean") + "; теорема [[thm:exp3gen|#]] теперь выводится из неё. Вычисления к ней пересчитаны: в $1189$ группах целевого поиска с $\\gamma_4\\cong C_3$ ($327$ с $\\gamma_2^9\\subseteq\\gamma_4$, $862$ без) ни один кандидат $z$ не лежит в $D_5$; решатель условий Тахары даёт $g=1$ во всех и содержателен в $847$; его отрицательные контроли (на $20$ прежних группах) замечают и снятие одного условия (B) или одного (F).",
         "Theorem [[thm:exp3h9|#]] ($\\gamma_4^3\\subseteq\\gamma_5$, $\\gamma_2^9\\subseteq\\gamma_4$) is formally verified: " + gh("groups/GroupDimension/TaharaTheorem.lean", "TaharaTheorem.lean", "D_five_eq_gamma_five_of_g4_cube_g2_nine") + ", proof in " + gh("groups/GroupDimension/ExpNine.lean", "ExpNine.lean") + "; Theorem [[thm:exp3gen|#]] is now derived from it. Its computations were redone: in the $1189$ groups of the targeted search with $\\gamma_4\\cong C_3$ ($327$ with $\\gamma_2^9\\subseteq\\gamma_4$, $862$ without) no candidate $z$ lies in $D_5$; the solver of Tahara's conditions gives $g=1$ in all of them and is non-vacuous in $847$; its negative controls (on $20$ earlier groups) also detect dropping (B) alone or (F) alone."),
        ("Версия 3 записи <a href=\"https://palomar-registry.org/entry.html?id=PALOMAR-2026-10-23-000007&amp;version=3\">PALOMAR-2026-10-23-000007</a> зарегистрирована в реестре Palomar (коммит <code>add1be7</code> репозитория group-dimension): теперь тринадцать теорем — добавлены теоремы [[thm:exp3h9|#]] и [[thm:gt3|#]] и, отдельным утверждением, теорема Гупты–Тахары при $p=3$ (конечные метабелевы $3$-группы). Механическая проверка пройдена, автоматическая (ИИ) проверка не выявила блокирующих проблем.",
         "Version 3 of the record <a href=\"https://palomar-registry.org/entry.html?id=PALOMAR-2026-10-23-000007&amp;version=3\">PALOMAR-2026-10-23-000007</a> is registered in the Palomar registry (commit <code>add1be7</code> of group-dimension): thirteen theorems now, with Theorems [[thm:exp3h9|#]] and [[thm:gt3|#]] added and, as a separate statement, Gupta–Tahara at $p=3$ (finite metabelian $3$-groups). The mechanical check passed and the automated (AI) review found no blocking problem."),
        ("$3$-группа Бартольди–Михайлова: $D_7(Q)=\\langle\\omega\\rangle$ для $Q=G$ ($3^{494}$) и каждого из трёх факторов $G/\\langle u\\rangle$ ($3^{493}$); значит, ни в какой подгруппе $H\\le Q$ нет других элементов $D_7$, и $\\omega\\in D_7$ проверено независимо от доказательства BM. Последний слой $\\mathbb Z[Q]/\\Delta^7$ посчитан полностью по модулю $3^{20}$ с сертификатом точности (около $232$ тыс. строк на $43{,}3$–$43{,}7$ тыс. столбцов, $17{,}5$–$20$ ч на $4$ ядрах). " + gh("compute/magnus/bm494/README.md", "Код") + ".",
         "The Bartholdi–Mikhailov $3$-group: $D_7(Q)=\\langle\\omega\\rangle$ for $Q=G$ ($3^{494}$) and for each of the three quotients $G/\\langle u\\rangle$ ($3^{493}$); so no subgroup $H\\le Q$ has other elements of $D_7$, and $\\omega\\in D_7$ is checked independently of BM's proof. The last layer of $\\mathbb Z[Q]/\\Delta^7$ was computed in full modulo $3^{20}$ with the precision certificate (about $232$ thousand rows by $43.3$–$43.7$ thousand columns, $17.5$–$20$ h on $4$ cores). " + gh("compute/magnus/bm494/README.md", "Code") + "."),
        ("$3$-кручение: $D_5=\\gamma_5$ всякий раз, когда $G/\\gamma_2$ — конечная $3$-группа и $\\gamma_4^3\\subseteq\\gamma_5$, без условий на экспоненты $\\gamma_2/\\gamma_3$ и $\\gamma_3/\\gamma_4$ (теорема [[thm:g4cube|#]]); теоремы [[thm:exp3gen|#]] и [[thm:exp3h9|#]] — её частные случаи. Строки условия (E) суммируются по всем $i$, и сумма членов $[R_i,Y_i]$ строк сокращается с $v$-частью по (F₂), так что условие $\\gamma_2^9\\subseteq\\gamma_4$ не нужно. Доказано на бумаге, проверено независимой рецензией и в тот же день формально проверено в Lean (" + gh("groups/GroupDimension/TaharaTheorem.lean", "TaharaTheorem.lean", "D_five_eq_gamma_five_of_g4_cube") + ", доказательство в " + gh("groups/GroupDimension/G4Cube.lean", "G4Cube.lean") + "; код Lean тоже прошёл независимую рецензию); теорема [[thm:exp3h9|#]] теперь выводится из неё. Следствие [[cor:g4cube|#]]: $D_5(Q)\\subseteq\\gamma_4(Q)^3$ для конечных $3$-групп ступени $\\le4$, поэтому у минимального контрпримера $\\gamma_4\\cong C_{3^k}$ с $k\\ge2$ и $D_5=\\Omega_1(\\gamma_4)$. Открыт случай $\\gamma_4\\cong C_9$ и выше (замечание [[rem:g4c9|#]]); там в $940$ случайных группах с $\\gamma_4\\cong C_9$ и циклическим центром $D_5=1$ по вычислению.",
         "$3$-torsion: $D_5=\\gamma_5$ whenever $G/\\gamma_2$ is a finite $3$-group and $\\gamma_4^3\\subseteq\\gamma_5$, with no condition on the exponents of $\\gamma_2/\\gamma_3$ and $\\gamma_3/\\gamma_4$ (Theorem [[thm:g4cube|#]]); Theorems [[thm:exp3gen|#]] and [[thm:exp3h9|#]] are special cases. The rows of condition (E) are summed over all $i$, and the terms $[R_i,Y_i]$ of the rows, summed, cancel against the $v$-part by (F₂), so the condition $\\gamma_2^9\\subseteq\\gamma_4$ is not needed. Proved on paper, checked by an independent review and formally verified in Lean the same day (" + gh("groups/GroupDimension/TaharaTheorem.lean", "TaharaTheorem.lean", "D_five_eq_gamma_five_of_g4_cube") + ", proof in " + gh("groups/GroupDimension/G4Cube.lean", "G4Cube.lean") + "; the Lean code was independently reviewed too); Theorem [[thm:exp3h9|#]] is now derived from it. Corollary [[cor:g4cube|#]]: $D_5(Q)\\subseteq\\gamma_4(Q)^3$ for finite $3$-groups of class $\\le4$, so a minimal counterexample has $\\gamma_4\\cong C_{3^k}$ with $k\\ge2$ and $D_5=\\Omega_1(\\gamma_4)$. Open is $\\gamma_4\\cong C_9$ and beyond (Remark [[rem:g4c9|#]]); there, in $940$ random groups with $\\gamma_4\\cong C_9$ and cyclic centre, $D_5=1$ by computation.")]),
    ("2026-12-04", [
        ("Порядок $2^{12}$, ранг $4$: $D_5=1$ (предложение [[prop:4096r4|#]]). Обход от $(\\mathbb Z/2)^4$ до родителей порядка $2^{11}$ с теми же правилами отсева и тремя новыми (не раскрывать вершины $2$-класса $2$ с не больше чем одним инвариантом $\\ge4$, решето по шагам, короткий тест на листьях) оставил $396\\,037$ родителей; над ними <a href=\"computations.html#f212r4\">$20\\,250$ кандидатов порядка $2^{12}$</a>, у всех $D_4=D_5=1$. Ранги $\\le3$ закрыты по Тахаре, так что контрпример порядка $2^{12}$ имеет ранг от $5$ до $8$. Около $200$ процессорных часов, $75$ из них на одну вершину порядка $2^8$. Оговорка: GAP-библиотека ANUPQ в этом переборе, как и в прогонах порядка $2^{11}$ на наших машинах, из релиза 3.3.2; выборка из $110$ кусков с исправленной библиотекой и прогон части в BOINC дали то же. Ранги $5$–$6$ считаются.",
         "Order $2^{12}$, rank $4$: $D_5=1$ (Proposition [[prop:4096r4|#]]). The walk from $(\\mathbb Z/2)^4$ to the parents of order $2^{11}$, with the same pruning rules and three new ones (vertices of $2$-class $2$ with at most one invariant $\\ge4$ are not expanded, a sieve over the steps, a short test on leaves), kept $396\\,037$ parents; over them there are <a href=\"computations.html#f212r4\">$20\\,250$ candidates of order $2^{12}$</a>, all with $D_4=D_5=1$. Ranks $\\le3$ are settled by Tahara, so a counterexample of order $2^{12}$ has rank $5$ to $8$. About $200$ CPU-hours, $75$ of them for one vertex of order $2^8$. A caveat: ANUPQ's GAP-side library in this search, as in the runs at order $2^{11}$ on our own machines, is that of release 3.3.2; a sample of $110$ pieces with the fixed library and a run of a part on BOINC agree. Ranks $5$–$6$ are being computed.")]),
    ("2026-12-06", [
        ("$3$-кручение, циклическая $\\gamma_4$ (новый подраздел статьи «Группы с циклической $\\gamma_4$» и приложение [[app:g4cyc|#]]): $D_5=\\gamma_5$, если $G/\\gamma_2$ — конечная $3$-группа и $\\gamma_4^9\\subseteq\\gamma_5$ (теорема [[thm:g4nine|#]], с помощью компьютера); тем самым закрыт случай $\\gamma_4\\cong C_9$ (замечание [[rem:g4c9|#]]). На бумаге: $D_5(Q)\\subseteq\\Omega_{\\mu-1}(\\gamma_4(Q))$, где $3^\\mu$ — третий по величине инвариант $Q_{ab}$, так что $D_5=\\gamma_5$, если не больше двух инвариантов больше $3$ (теорема [[thm:g4mu|#]]). Значит, у минимального контрпримера $\\gamma_4\\cong C_{3^k}$ с $k\\ge3$ и у $Q_{ab}$ не меньше трёх инвариантов $\\ge9$. Для $k\\ge3$ — частичные ответы ($s$ — число образующих): $s\\le4$ при $\\gamma_4^{27}=1$, $s\\le3$ при $\\gamma_4^{81}=1$, $s=3$ и цепочки глубины $\\le2$ при любом $k$ (теорема [[thm:g4small|#]]), элементарные цепочки при (T0) (на бумаге, теорема [[thm:g4t0|#]]), при (T1) и при $s\\le5$ (теорема [[thm:g4elem|#]]). Метод: остаток $\\mathcal R$ (предложение [[prop:remainder|#]]) — билинейная форма на конечной модели, которая сводится к блокам и проверяется точным перебором с отрицательными контролями; самый долгий перебор — $7\\,992\\,920$ представителей орбит при $s=5$ (" + gh("compute/magnus/case474", "код") + "). Для неэлементарных цепочек единого сведения у нас нет: модель содержит, с точностью до нильпотентного идеала, дикую задачу о парах матриц над $\\mathbb F_3$ (теорема [[thm:g4wild|#]]; это утверждение о модели, а не о группах). Текст статьи прошёл два круга независимой рецензии; каждый результат рецензирован отдельно.",
         "$3$-torsion, cyclic $\\gamma_4$ (a new subsection of the paper, “Groups with $\\gamma_4$ cyclic”, and Appendix [[app:g4cyc|#]]): $D_5=\\gamma_5$ whenever $G/\\gamma_2$ is a finite $3$-group and $\\gamma_4^9\\subseteq\\gamma_5$ (Theorem [[thm:g4nine|#]], computer-assisted); this settles the case $\\gamma_4\\cong C_9$ (Remark [[rem:g4c9|#]]). On paper: $D_5(Q)\\subseteq\\Omega_{\\mu-1}(\\gamma_4(Q))$, where $3^\\mu$ is the third largest invariant of $Q_{ab}$, so $D_5=\\gamma_5$ when at most two invariants are larger than $3$ (Theorem [[thm:g4mu|#]]). Hence a minimal counterexample has $\\gamma_4\\cong C_{3^k}$ with $k\\ge3$ and at least three invariants $\\ge9$ in $Q_{ab}$. For $k\\ge3$ there are partial answers ($s$ the number of generators): $s\\le4$ when $\\gamma_4^{27}=1$, $s\\le3$ when $\\gamma_4^{81}=1$, $s=3$ and chains of depth $\\le2$ for every $k$ (Theorem [[thm:g4small|#]]), elementary chains under (T0) (on paper, Theorem [[thm:g4t0|#]]), under (T1) and for $s\\le5$ (Theorem [[thm:g4elem|#]]). The method: the remainder $\\mathcal R$ (Proposition [[prop:remainder|#]]) is a bilinear form on a finite model, which is reduced to blocks and checked by exact enumeration with negative controls; the longest enumeration is over $7\\,992\\,920$ orbit representatives for $s=5$ (" + gh("compute/magnus/case474", "code") + "). For non-elementary chains we have no uniform reduction: up to a nilpotent ideal, the model contains the wild problem of pairs of matrices over $\\mathbb F_3$ (Theorem [[thm:g4wild|#]]; a statement about the model, not about groups). The text of the paper passed two rounds of independent review; each result was reviewed separately.")]),
    ("2026-12-15", [
        ("Порядок $2^{12}$, ранги $5$ и $6$: $D_5=1$ (предложение [[prop:4096r56|#]]). Тот же перебор, что для ранга $4$, с правилом Тахары на поддеревьях: вершина $2$-класса $\\ge2$, у абелианизации которой не больше одного инварианта $\\ge4$, отбрасывается вместе с поддеревом. Корневой шаг до порядка $2^{10}$ построен как орбиты $GL(d,2)$ на подпространствах мультипликатора ($62\\,503$ и $4\\,998$ групп, посчитаны на наших машинах); обход над ними шёл на BOINC ($1\\,122$ из $1\\,126$ кусков с двумя одинаковыми результатами; недостающие копии досчитаны у нас, четыре куска — один раз). Обход оставил $75{,}9$ млн родителей порядка $2^{11}$; над ними <a href=\"computations.html#f212r56\">$142\\,865$ кандидатов порядка $2^{12}$</a>, у всех $D_4=D_5=1$. Попутные кандидаты порядка $2^{11}$ ($824$ и $13$)&nbsp;— столько же, сколько дал перебор $2^{11}$. Значит, контрпример порядка $2^{12}$ имеет ранг $7$ или $8$.",
         "Order $2^{12}$, ranks $5$ and $6$: $D_5=1$ (Proposition [[prop:4096r56|#]]). The search of rank $4$, with Tahara's rule on subtrees: a vertex of $2$-class $\\ge2$ whose abelianization has at most one invariant $\\ge4$ is dropped with its subtree. The root step to order $2^{10}$ is built as orbits of $GL(d,2)$ on subspaces of the multiplicator ($62\\,503$ and $4\\,998$ groups, computed on our machines); the walk above them ran on BOINC ($1\\,122$ of $1\\,126$ pieces with two identical results; missing replicas computed by us, four pieces once). The walk kept $75.9$ million parents of order $2^{11}$; over them there are <a href=\"computations.html#f212r56\">$142\\,865$ candidates of order $2^{12}$</a>, all with $D_4=D_5=1$. The candidates of order $2^{11}$ met on the way ($824$ and $13$) are as many as the $2^{11}$ search found. So a counterexample of order $2^{12}$ has rank $7$ or $8$."),
        ("$3$-кручение, циклическая $\\gamma_4\\cong C_{3^k}$, три образующих: цепочки глубины $\\le5$ при любом $k$ (теорема [[thm:g4small|#]](5), с помощью компьютера), а значит, $D_5=1$ при $s\\le3$ и $\\gamma_4^{729}=1$. Сведение к парам решёток $L_0\\supseteq L_{\\rm top}$ (предложение [[prop:g4pairs|#]]) и к орбитам пар (лемма [[lem:g4pairorbits|#]]); перебор по орбитам — $751\\,184$, $6\\,988\\,713$ и $49\\,088\\,272$ проверок при глубине $3$, $4$, $5$, провалов нет, отрицательные контроли (на одной части перебора) срабатывают (" + gh("compute/magnus/case474", "код") + "). Статус 15.12: вытеснено теоремой [[thm:g4three|#]] (на бумаге, при любом $k$; перебор остался независимой проверкой).",
         "$3$-torsion, cyclic $\\gamma_4\\cong C_{3^k}$, three generators: chains of depth $\\le5$ for every $k$ (Theorem [[thm:g4small|#]](5), computer-assisted), hence $D_5=1$ for $s\\le3$ and $\\gamma_4^{729}=1$. Reduction to pairs of lattices $L_0\\supseteq L_{\\rm top}$ (Proposition [[prop:g4pairs|#]]) and to orbits of pairs (Lemma [[lem:g4pairorbits|#]]); the enumeration over orbits makes $751\\,184$, $6\\,988\\,713$ and $49\\,088\\,272$ checks at depth $3$, $4$, $5$, with no failures, and the negative controls (on one part of the enumeration) fail (" + gh("compute/magnus/case474", "code") + "). Status 15.12: superseded by Theorem [[thm:g4three|#]] (on paper, for every $k$; the enumeration remains an independent check)."),
        ("$3$-кручение, доказательство мономной гипотезы M′ при $s=3$ (теорема [[thm:g4three|#]], на бумаге): каждый моном остатка $\\mathcal R$ обращается в ноль отдельно, для всех $c$, $A$ и пар решёток $L_0\\supseteq L_{\\rm top}$; случай $s=3$ закрыт при любом $k$ — $D_5=1$ при $s\\le3$ и $\\gamma_4\\cong C_{3^k}$. Доказательство Kimi K3.1 Pro (Open Math OS), рецензия 703 — «верно» (MATH-474); независимые проверки — переборы пунктов (3) и (5) теоремы [[thm:g4small|#]]. Следствие (с помощью компьютера): $D_5=\\gamma_5$, если $G/\\gamma_2$ — конечная $3$-группа не более чем на трёх образующих (следствие [[cor:g4three|#]]). Вики 891 §24.9.",
         "$3$-torsion, the monomial conjecture M′ proved for $s=3$ (Theorem [[thm:g4three|#]], on paper): each monomial of the remainder $\\mathcal R$ vanishes separately, for all $c$, $A$ and pairs of lattices $L_0\\supseteq L_{\\rm top}$; the case $s=3$ is closed for every $k$ — $D_5=1$ for $s\\le3$ and $\\gamma_4\\cong C_{3^k}$. Proof by Kimi K3.1 Pro (Open Math OS), review 703 — «верно» (MATH-474); the enumerations of items (3) and (5) of Theorem [[thm:g4small|#]] remain as independent checks. Corollary (computer-assisted): $D_5=\\gamma_5$ whenever $G/\\gamma_2$ is a finite $3$-group on at most three generators (Corollary [[cor:g4three|#]]). Wiki 891 §24.9.")]),
    ("2026-12-16", [
        ("Порядок $2^{12}$, ранг $7$: $D_5=1$ (предложение [[prop:4096r7|#]]). Корневой шаг до $2^{10}$ — $32$ группы (орбиты $GL(7,2)$), обход над ними — $16\\,113$ родителей и <a href=\"computations.html#f212r7\">$12$ кандидатов порядка $2^{12}$</a>, у всех $D_4=D_5=1$. Из библиотеки правило Тахары оставляет одну группу, $(\\mathbb Z/4)^2\\times(\\mathbb Z/2)^5$; её потомки шага $2$ ($2^{52}$ допустимых подгрупп) ANUPQ не берёт, и их закрывает лемма [[lem:abq4|#]] (на бумаге): если $P_4(Q)=1$ и $Q/P_3(Q)$ абелева, то всякое центральное расширение $Q$ с помощью $C_2$ имеет ступень $\\le2$. Доказательство Kimi K3.1 Pro (Open Math OS), рецензия 703 — «верно» (MATH-834); для проверки эти $896$ потомков вычислены как орбиты $\\mathrm{Aut}$ на дополнениях к ядру (" + gh("compute/pq2048/stepnuc.g", "stepnuc.g") + "), кандидатов над ними нет. Значит, контрпример порядка $2^{12}$ имеет ранг $8$.",
         "Order $2^{12}$, rank $7$: $D_5=1$ (Proposition [[prop:4096r7|#]]). The root step to $2^{10}$ gives $32$ groups (orbits of $GL(7,2)$), the walk above them $16\\,113$ parents and <a href=\"computations.html#f212r7\">$12$ candidates of order $2^{12}$</a>, all with $D_4=D_5=1$. Of the library, Tahara's rule keeps one group, $(\\mathbb Z/4)^2\\times(\\mathbb Z/2)^5$; ANUPQ cannot take its step-$2$ descendants ($2^{52}$ allowable subgroups), and Lemma [[lem:abq4|#]] (on paper) settles them: if $P_4(Q)=1$ and $Q/P_3(Q)$ is abelian, every central extension of $Q$ by $C_2$ has class $\\le2$. Proof by Kimi K3.1 Pro (Open Math OS), review 703 — «верно» (MATH-834); as a check these $896$ descendants were computed as orbits of $\\mathrm{Aut}$ on the complements of the nucleus (" + gh("compute/pq2048/stepnuc.g", "stepnuc.g") + "), with no candidate over them. So a counterexample of order $2^{12}$ has rank $8$."),
        ("Порядок $2^{12}$ закрыт: $D_5=1$ для всех $2$-групп порядка $2^{12}$ ступени $3$ (предложение [[prop:4096|#]]), так что контрпример имеет порядок не меньше $2^{13}$. Последний ранг, $8$, закрыт без перебора: $D_5=1$ для всякой $2$-группы ступени $3$ с $|\\Phi(Q)|\\le16$ (предложение [[prop:phi16|#]], на бумаге; рецензия 703 — «верно», MATH-840). Если в абелианизации не больше одного инварианта $\\ge4$, работает следствие 19 Тахары; иначе $|\\gamma_2|=4$, абелианизация экспоненты $4$, и $M_5=Q^8=1$.",
         "Order $2^{12}$ settled: $D_5=1$ for all $2$-groups of order $2^{12}$ and class $3$ (Proposition [[prop:4096|#]]), so a counterexample has order at least $2^{13}$. The last rank, $8$, is settled without a search: $D_5=1$ for every $2$-group of class $3$ with $|\\Phi(Q)|\\le16$ (Proposition [[prop:phi16|#]], on paper; review 703 — correct, MATH-840). If the abelianization has at most one invariant $\\ge4$, Tahara's Corollary 19 applies; otherwise $|\\gamma_2|=4$, the abelianization has exponent $4$, and $M_5=Q^8=1$."),
        ("Задача 20.84 решена, ответ «да»: решение нашёл Max Marchenko, $D_5(G)\\subseteq\\gamma_4(G)$ для всякой группы, с полной формализацией в Lean&nbsp;4 (<a href=\"https://github.com/madoka-wizard/fifth-dimension-subgroup\">github.com/madoka-wizard/fifth-dimension-subgroup</a>). Мы собрали её и проверили аксиомы (только стандартные, без sorry). Другое доказательство, как следствие классификации факторов размерных подгрупп,&nbsp;— A. Tursunbaev, <a href=\"https://arxiv.org/abs/2612.21283\">arXiv:2612.21283</a>.",
         "Problem 20.84 solved, the answer is yes: the solution was found by Max Marchenko, $D_5(G)\\subseteq\\gamma_4(G)$ for every group, fully formalized in Lean&nbsp;4 (<a href=\"https://github.com/madoka-wizard/fifth-dimension-subgroup\">github.com/madoka-wizard/fifth-dimension-subgroup</a>). We built it and checked its axioms (only the standard ones, no sorry). Another proof, as a corollary of a classification of dimension quotients: A. Tursunbaev, <a href=\"https://arxiv.org/abs/2612.21283\">arXiv:2612.21283</a>."),
        ("Новое направление: размерные подгруппы метабелевых групп. Для метабелевых групп ступени $\\le5$ доказано $D_9=1$ (и для всех конечных $2$-групп ступени $\\le5$)&nbsp;— условно: через доказательство леммы 2.1(i) из работы A. Tursunbaev, прочитанное чуть сильнее её формулировки; в каждой метабелевой группе $[D_m(G),G]=\\gamma_{m+1}(G)$. Эти рассуждения сначала предложили Kimi K3.1 Pro и GLM&nbsp;5.3, мы их проверили; начат новый черновик статьи, старый отправлен в архив. Сайт переименован: «Метабелевы группы и смежные задачи».",
         "A new direction: dimension subgroups of metabelian groups. For metabelian groups of class $\\le5$ we prove $D_9=1$ (and for all finite $2$-groups of class $\\le5$), conditionally: via A. Tursunbaev's proof of his Lemma 2.1(i), read slightly more strongly than its statement; and $[D_m(G),G]=\\gamma_{m+1}(G)$ in every metabelian group. These arguments were first proposed by Kimi K3.1 Pro and GLM&nbsp;5.3 and checked by us; a new paper draft is started and the old one archived. The site is renamed “Metabelian groups and related problems”.")]),

    ("2026-12-17", [
        ("Пример A. Tursunbaev с $D_5/\\gamma_5\\cong\\mathbb Z/3$ проверен нами на бумаге (D5-54): три независимых прочтения, Kimi K3.1 Pro, GLM&nbsp;5.3 и рецензент-агент (Claude); вопросы о $3$-кручении на странице <a href=\"open.html\">«Открытые вопросы»</a> перенесены в решённые.",
         "A. Tursunbaev's example with $D_5/\\gamma_5\\cong\\mathbb Z/3$ checked by us on paper (D5-54): three independent readings, by Kimi K3.1 Pro, GLM&nbsp;5.3 and a reviewer agent (Claude); the $3$-torsion questions on the <a href=\"open.html\">Open questions</a> page moved to the answered ones."),
        ("Вопрос S. Gupta о метабелевых $2$-группах с тремя образующими (D5-56): $D_n=\\gamma_n$ при циклической $G'$, а контрпример для $D_5$ имеет порядок $\\ge2^{10}$ (условно). Новый раздел черновика статьи.",
         "S. Gupta's question on three-generator metabelian $2$-groups (D5-56): $D_n=\\gamma_n$ when $G'$ is cyclic, and a counterexample for $D_5$ has order $\\ge2^{10}$ (conditionally). A new section of the paper draft."),
        ("Вопрос S. Gupta (D5-56): случай порядка $2^{10}$ закрыт вручную, без перебора&nbsp;— при $G/G'\\cong C_4^3$ и $|G'|=16$ всегда $D_5=\\gamma_5$ (доказательство Kimi K3.1 Pro, проверено нами и рецензентом-агентом (Claude)). Контрпример имеет порядок $\\ge2^{11}$ (условно). Теорема добавлена в черновик статьи.",
         "S. Gupta's question (D5-56): the order-$2^{10}$ case is closed by hand, with no search: $G/G'\\cong C_4^3$ and $|G'|=16$ imply $D_5=\\gamma_5$ (proof by Kimi K3.1 Pro, checked by us and by a reviewer agent (Claude)). A counterexample has order $\\ge2^{11}$ (conditionally). The theorem is added to the paper draft."),
        ("Вопрос S. Gupta (D5-56): закрыт и порядок $2^{11}$, тоже вручную&nbsp;— при $G/G'\\cong C_4^3$ и $|G'|=32$, а также при $\\exp(G/G')=8$ и $G'/\\gamma_5\\cong C_8\\times C_2$ всегда $D_5=\\gamma_5$ (доказательство Kimi K3.1 Pro, проверено нами и рецензентом-агентом (Claude)). Контрпример имеет порядок $\\ge2^{12}$ (условно). Теоремы добавлены в черновик статьи.",
         "S. Gupta's question (D5-56): order $2^{11}$ is closed too, by hand: $G/G'\\cong C_4^3$ with $|G'|=32$, and $\\exp(G/G')=8$ with $G'/\\gamma_5\\cong C_8\\times C_2$, imply $D_5=\\gamma_5$ (proof by Kimi K3.1 Pro, checked by us and by a reviewer agent (Claude)). A counterexample has order $\\ge2^{12}$ (conditionally). The theorems are added to the paper draft.")]),
]


def cover2(n, d):
    """Status of 'D_5(Q)=1 for all 2-groups Q of order 2^n, rank d, class 3' (None: no such group)."""
    if d > n - 2:  # class 3 needs |gamma_2/gamma_3|, |gamma_3| >= 2
        return None
    if n <= 9:
        return "c", "[[prop:computer]]"
    if n == 10:
        return "cp", "[[prop:1024]]"
    if n == 11:
        return "cp", "[[prop:rank8]]" if d >= 8 else "[[prop:2048]]"
    if n == 12 and d <= 4:  # rank 4 by the search, <= 3 by Tahara
        return "cp", "[[prop:4096r4]]"
    if n == 12 and d in (5, 6):  # by the search (MATH-40)
        return "cp", "[[prop:4096r56]]"
    if n == 12 and d == 7:  # by the search, and lem:abq4 for the step-2 descendants of (Z/4)^2 x (Z/2)^5 (MATH-834)
        return "cp", "[[prop:4096r7]]"
    if d <= 3:  # Tahara, any order (rem:rank3)
        return "p", "[[rem:rank3]]"
    if n >= 12 and d >= n - 4:  # |Phi(Q)| <= 16: by hand (MATH-840)
        return "p", "[[prop:phi16]]"
    return "o", None


def cover3(n, d):
    """Status of 'D_5(Q)=gamma_5(Q) for all 3-groups Q of order 3^n and rank d'."""
    if d > n:
        return None
    if d == 1 or n <= 7 or d == 2 or n < d + 5:
        # cyclic; or Q/gamma_5 of class <= 4 is metabelian (Prop. 6.5: non-metabelian needs
        # order >= 3^(d+5); for d = 2, gamma_2/gamma_3 is cyclic) and Gupta-Tahara applies
        return "p", "[[prop:metab]] + [GT85]"
    if n == 8:
        return "cp", "[[thm:exp3]], [[thm:3e9]]"
    if n == 9:
        return "c", "[[thm:3e9]]"
    return "o", "[[thm:g4cube]]"  # open; the part with gamma_4^3 = 1 is proved


def grid(rows, cols, cover, p, lang, highlight=()):
    """A coverage map as inline SVG: rows = orders p^n, columns = ranks d."""
    t = (lambda ru, en: ru if lang == "ru" else en)
    cw, ch, left, top = 46, 30, 64, 34
    w, h = left + cw * len(cols) + 8, top + ch * len(rows) + 8
    s = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{t("Карта покрытия", "Coverage map")}">',
         ('<defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
          '<rect width="6" height="6" style="fill:var(--open)"/><line x1="0" y1="0" x2="0" y2="6" style="stroke:var(--ppr);stroke-width:3"/></pattern></defs>'
          if p == 3 else ""),  # one pattern per page: only the 3-group map is hatched
         f'<text x="{left + cw * len(cols) / 2}" y="12" text-anchor="middle" class="muted">{t("ранг", "rank")} $d$</text>'.replace("$d$", "d"),
         f'<text x="6" y="{top - 8}" class="muted">{t("порядок", "order")}</text>']
    for j, d in enumerate(cols):
        s.append(f'<text x="{left + cw * j + cw / 2}" y="{top - 8}" text-anchor="middle">{d}</text>')
    for i, n in enumerate(rows):
        y = top + ch * i
        s.append(f'<text x="{left - 8}" y="{y + ch / 2 + 4}" text-anchor="end">{p}<tspan dy="-6" font-size="9">{n}</tspan></text>')
        for j, d in enumerate(cols):
            x = left + cw * j
            c = cover(n, d)
            if c is None:
                s.append(f'<rect class="cell k-n" x="{x}" y="{y}" width="{cw}" height="{ch}" rx="3"/>')
                continue
            k, where = c
            kind = "x" if (k == "o" and p == 3) else k
            tip = f"{p}{str(n).translate(SUP)}, d = {d}: {STATUS[k][0 if lang == 'ru' else 1]}" + (f" ({refs_plain(where, lang)})" if where else "")
            if kind == "x":
                tip += t(" — доказан случай, когда $\\gamma_2/\\gamma_3$ имеет экспоненту $3$", " — the case of $\\gamma_2/\\gamma_3$ of exponent $3$ is proved").replace("$", "").replace("\\gamma_2", "γ₂").replace("\\gamma_3", "γ₃")
            lab = {"c": "C", "p": "P", "cp": "C+P", "o": "?", "x": "?"}[kind]
            cell = (f'<rect class="cell k-{kind}" x="{x}" y="{y}" width="{cw}" height="{ch}" rx="3"><title>{html.escape(tip)}</title></rect>'
                    f'<text class="ct" x="{x + cw / 2}" y="{y + ch / 2 + 4}" text-anchor="middle">{lab}</text>')
            first = PAPER_REF.search(where or "")
            if first:  # the cell opens the statement it rests on
                cell = f'<a href="{paper_href(first.group(1))}">{cell}</a>'
            s.append(cell)
            if (n, d) in highlight:
                s.append(f'<rect class="hl" x="{x + 1}" y="{y + 1}" width="{cw - 2}" height="{ch - 2}" rx="3"/>')
    s.append("</svg>")
    return '<div class="fig">' + "".join(s) + "</div>"


def legend(lang, three=False):
    t = (lambda ru, en: ru if lang == "ru" else en)
    items = [("c", "C", t("компьютер", "computer")), ("cp", "C+P", t("компьютер + бумага", "computer + paper")),
             ("p", "P", t("на бумаге", "paper")), ("o", "?", t("открыто", "open"))]
    out = " ".join(f'<span class="tag {k}">{lab}</span> {txt}' for k, lab, txt in items)
    if three:
        out = out.replace('<span class="tag o">?</span> ' + t("открыто", "open"),
                          '<span class="tag o" style="background:repeating-linear-gradient(45deg,var(--open) 0 4px,var(--ppr) 4px 7px)">?</span> '
                          + t("открыто; доказан случай, когда $\\gamma_2/\\gamma_3$ имеет экспоненту $3$ (теорема [[thm:exp3gen|#]])",
                              "open; the case of $\\gamma_2/\\gamma_3$ of exponent $3$ proved ([[thm:exp3gen]])"))
    return f"<p><small>{out}. {t('Пустые клетки: таких групп нет.', 'Empty cells: no such groups.')}</small></p>"


def funnel(steps, lang):
    """Horizontal bars on a log scale; the last step (the count of counterexamples) drawn as a mark."""
    import math
    li = 0 if lang == "ru" else 1
    w, lw, bh, gap = 760, 330, 20, 8
    big = max(n for *_, n in steps)
    h = (bh + gap) * len(steps) + 6
    s = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img">']
    for i, st in enumerate(steps):
        n = st[2]
        y = 4 + i * (bh + gap)
        label = svg_text(st[li])
        s.append(f'<text x="{lw - 8}" y="{y + bh / 2 + 4}" text-anchor="end">{html.escape(label)}</text>')
        if n == 0:
            s.append(f'<rect class="bar0" x="{lw}" y="{y}" width="{bh}" height="{bh}" rx="3"/>'
                     f'<text x="{lw + bh / 2}" y="{y + bh / 2 + 4}" text-anchor="middle">0</text>')
            continue
        bw = max(2, (w - lw - 90) * math.log10(n + 1) / math.log10(big + 1))
        s.append(f'<rect class="bar" x="{lw}" y="{y}" width="{bw:.1f}" height="{bh}" rx="3"/>'
                 f'<text x="{lw + bw + 6:.1f}" y="{y + bh / 2 + 4}">{num(n, lang)}</text>')
    s.append("</svg>")
    return '<div class="fig">' + "".join(s) + "</div>"


SUP = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")
SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def svg_text(s):
    """TeX of a short label for SVG, where there is no KaTeX: exponents and indices as Unicode."""
    for a, b in (("\\gamma", "γ"), ("\\ne", "≠"), ("\\in", "∈"), ("\\cap", "∩"), ("''", "″")):
        s = s.replace(a, b)
    s = re.sub(r"\^\{([0-9+-]+)\}", lambda m: m.group(1).translate(SUP), s)
    s = re.sub(r"\^([0-9])", lambda m: m.group(1).translate(SUP), s)
    s = re.sub(r"_\{?([0-9]+)\}?", lambda m: m.group(1).translate(SUB), s)
    return s.replace("$", "")


def ref(s, lang):
    """A reference of ROWS or FUNNELS: one string for both languages, or (ru, en)."""
    return s if isinstance(s, str) else s[0 if lang == "ru" else 1]


def tag(k, lang):
    return f'<span class="tag {k}">{STATUS[k][0 if lang == "ru" else 1]}</span>'


# ---------------------------------------------------------------------------------------------
# The paper

def braced(s, i):
    """s[i] == '{': the text up to the matching brace, and the index after it."""
    depth, j = 0, i
    while True:
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1


KERNEL_PDF = {"en": "analysis.pdf", "ru": "analysis-ru.pdf"}
# The document names the tasks of the internal tracker (MATH-43); the reader gets their public twins on the
# board of the project (https://math.kaiku.tech/board/D5). A MATH key missing here stops the build.
KERNEL_TASKS = {"MATH-41": "D5-2", "MATH-43": "D5-7", "MATH-144": "D5-9", "MATH-170": "D5-10", "MATH-171": "D5-11",
                "MATH-314": "D5-21"}
TASK_URL = "https://math.kaiku.tech/issue/"


def kernel_tasks(md):
    """MATH-n -> its D5 twin: a link in the text, the bare key in a heading (the contents link to it)."""
    unknown = sorted(set(re.findall(r"MATH-\d+", md)) - set(KERNEL_TASKS))
    if unknown:
        sys.exit(f"kernel document: no public twin for {unknown} (KERNEL_TASKS)")
    return "\n".join(re.sub(r"MATH-\d+", lambda m: KERNEL_TASKS[m.group(0)] if line.startswith("#")
                            else f"[{KERNEL_TASKS[m.group(0)]}]({TASK_URL}{KERNEL_TASKS[m.group(0)]})", line)
                     for line in md.split("\n"))  # kernel/<name> of each language
# Apple Symbols and Menlo are fonts of macOS; elsewhere (the tm runner, site/tm_build.sh) their places are
# taken by DejaVu Sans and DejaVu Sans Mono of TeX Live.
KERNEL_SYMBOLS, KERNEL_MONO = ("Apple Symbols", "Menlo") if sys.platform == "darwin" else ("DejaVu Sans", "DejaVu Sans Mono")
KERNEL_TEX_HEAD = r"""\directlua{luaotfload.add_fallback("fb", {"STIX Two Math:", "%s:", "%s:"})}
\setmainfont{STIX Two Text}[RawFeature={fallback=fb}]
\setmonofont{%s}[Scale=0.85,RawFeature={fallback=fb}]
""" % (KERNEL_SYMBOLS, KERNEL_MONO, KERNEL_MONO)
# Nothing of the PDF runs past the margin: a pandoc filter lets inline code break after / _ . - , =
# and an inline formula after a comma outside braces, and gives a table too wide for the page column
# widths (each column at least its longest word, the rest by how much text it has; set smaller if the
# words alone do not fit), so its cells wrap. Without it gfm tables are set at their natural width.
KERNEL_LUA = r"""-- Inline code may break after / _ . - , = ; a table too wide for the page gets column widths, so
-- its cells wrap: each column at least as wide as its longest word, the rest shared by how much
-- text a column has; a table whose words alone do not fit is set smaller.
local function split_code(el)
  local parts, pieces, last = {}, {}, 1
  local s = el.text
  for i = 1, #s do
    if s:sub(i, i):match("[/_%.%-,=]") and i - last >= 2 and i < #s then
      table.insert(pieces, s:sub(last, i)); last = i + 1
    end
  end
  table.insert(pieces, s:sub(last))
  if #pieces == 1 then return nil end
  for k, p in ipairs(pieces) do
    if k > 1 then table.insert(parts, pandoc.RawInline("latex", "\\allowbreak{}")) end
    table.insert(parts, pandoc.Code(p))
  end
  return parts
end

-- An inline formula may break after a comma outside braces (a list of numbers or of commutators).
local function math_breaks(m)
  if m.mathtype ~= "InlineMath" or m.text:find("\\left[^%a]") then return nil end
  local out, depth = {}, 0
  for i = 1, #m.text do
    local c = m.text:sub(i, i)
    table.insert(out, c)
    if c == "{" then depth = depth + 1 elseif c == "}" then depth = depth - 1
    elseif c == "," and depth == 0 and m.text:sub(i - 1, i - 1) ~= "\\" then table.insert(out, "\\allowbreak ") end
  end
  m.text = table.concat(out)
  return m
end

-- What a cell shows, roughly: a TeX command of a formula is one glyph; a break point of code splits a word.
local function shown(blocks)
  local b = pandoc.Blocks(blocks):walk {
    Math = function(m)
      local t = m.text:gsub("\\allowbreak ", "\1"):gsub("\\[%a]+", "x"):gsub("[{}%^_%s]", ""):gsub("\\.", "x"):gsub("\1", " ")
      return pandoc.Str(t)
    end,
    RawInline = function(r) if r.text == "\\allowbreak{}" then return pandoc.Space() end end,
  }
  return pandoc.utils.stringify(b)
end

local SIZES = {{"", 95}, {"\\small", 105}, {"\\footnotesize", 118}}  -- font, characters across the text

local function table_widths(tbl)
  local n = #tbl.colspecs
  local len, word = {}, {}
  for i = 1, n do len[i], word[i] = 0, 0 end
  local function visit(rows)
    for _, row in ipairs(rows) do
      local col = 1
      for _, cell in ipairs(row.cells) do
        if col <= n and (cell.col_span or 1) == 1 then
          local s = shown(cell.contents)
          len[col] = math.max(len[col], utf8.len(s) or #s)
          for w in s:gmatch("%S+") do word[col] = math.max(word[col], utf8.len(w) or #w) end
        end
        col = col + (cell.col_span or 1)
      end
    end
  end
  visit(tbl.head.rows)
  for _, b in ipairs(tbl.bodies) do visit(b.head); visit(b.body) end
  for i = 1, n do word[i] = math.min(word[i], 40) end
  local font, text
  for _, s in ipairs(SIZES) do
    font, text = s[1], s[2]
    local want, least = 0, 0
    for i = 1, n do want = want + len[i] + 3; least = least + word[i] + 3 end
    if font == "" and want <= text then return nil end
    if least <= text then break end
  end
  local w, least, extra = {}, 0, 0
  for i = 1, n do least = least + (word[i] + 3) / text; extra = extra + (len[i] - word[i]) end
  local rest = math.max(1 - least, 0)
  local total = 0
  for i = 1, n do
    w[i] = (word[i] + 3) / text + (extra > 0 and rest * (len[i] - word[i]) / extra or 0)
    total = total + w[i]
  end
  for i = 1, n do tbl.colspecs[i] = {tbl.colspecs[i][1], w[i] * 0.99 / math.max(total, 0.99)} end
  if font == "" then return tbl end
  return {pandoc.RawBlock("latex", "\\begingroup" .. font), tbl, pandoc.RawBlock("latex", "\\endgroup")}
end

-- A heading is left alone: its text is also the PDF bookmark, where \allowbreak would show.
return {{traverse = "topdown", Header = function(h) return h, false end, Code = split_code, Math = math_breaks},
        {Table = table_widths}}
"""


def kernel_tex(tex):
    """A formula KaTeX takes but LaTeX does not: x_\\mathbb Z wants braces, x_{\\mathbb Z}."""
    return re.sub(r"([_^])\s*(\\(?:mathbb|mathrm|mathfrak|mathcal|mathbf|operatorname|text|textstyle|bar|tilde|hat|overline)"
                  r"\s*(?:\{[^{}]*\}|\s*\\?[A-Za-z0-9]))", r"\1{\2}", tex)


def kernel_pdf(lang, md):
    """kernel/<KERNEL_PDF>: the same markdown through pandoc and LuaLaTeX (STIX Two, glyphs it lacks from
    STIX Two Math, Apple Symbols and Menlo, or DejaVu off macOS); the title is the document's own, the subtitle its commit."""
    title = re.match(r"# ([^\n]*)\n", md).group(1)
    body = md[len(title) + 3:]
    body = re.sub(r"\$\$(.+?)\$\$", lambda m: "$$" + kernel_tex(m.group(1)) + "$$", body, flags=re.S)
    body = re.sub(r"(?<![\\$])\$(?!\$)(.+?)(?<![\\$])\$", lambda m: "$" + kernel_tex(m.group(1)) + "$", body, flags=re.S)
    sub = f"{KERNEL_DOC[lang]}, ispacex/cflint-fast-core@{KERNEL_PIN[:7]}"
    yaml = lambda v: "'" + v.replace("'", "''") + "'"  # the title is markdown (it has a formula): YAML, not -M
    body = f"---\ntitle: {yaml(title)}\nsubtitle: {yaml(sub)}\nlang: {lang}\n---\n" + body
    dest = OUT / "kernel"
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        head = pathlib.Path(tmp) / "head.tex"
        head.write_text(KERNEL_TEX_HEAD)
        lua = pathlib.Path(tmp) / "wrap.lua"
        lua.write_text(KERNEL_LUA)
        run = subprocess.run(["pandoc", "-f", "gfm+tex_math_dollars", "-o", str(dest / KERNEL_PDF[lang]),
                              "--pdf-engine=lualatex", "--toc", "-H", str(head), "-V", "mathfont=STIX Two Math", "-V", "geometry:margin=2cm", "-V", "colorlinks",
                              "--lua-filter", str(lua)],
                             input=body, capture_output=True, text=True, cwd=tmp)
    if run.returncode:
        sys.exit(f"PDF of {KERNEL_DOC[lang]}: {run.stderr[-2000:]}")
    missing = sorted({l.split("There is no ")[1].split(" ")[0] for l in run.stderr.splitlines() if "Missing character" in l})
    if missing:
        print(f"PDF of {KERNEL_DOC[lang]}: no glyph for {' '.join(missing)}")


# What the document is about, for a reader who has not seen the repository. Written here, not taken from
# the document: it changes with the document's sections, so check it when §0 or §6 changes.
KERNEL_ABSTRACT = {
    "en": r"""<p class="lead">Everything the $D_5$ project computes comes down to one question: for an element $g$ of a group $G$,
does $g-1$ lie in $\Delta^n$, the $n$-th power of the augmentation ideal of $\mathbb Z[G]$, that is, is
$g\in D_n(G)$? The reference implementation answers it inside $\mathbb Z[G]$, with matrices of size $|G|-1$, so a level
costs about $|G|^3$ operations and groups of order beyond a few thousand are out of reach.</p>
<p>This document describes a faster way and what it was used for. For $G$ given by $d$ generators and relators,
$\mathbb Z[G]/\Delta^n$ is a quotient $A_n/J_n$ of the truncated free associative algebra, whose rank
$M=d+d^2+\dots+d^{n-1}$ does not depend on the order of $G$ (variant B, proved in §3). It agrees with the reference
everywhere both were run (§5), is 230–380 times faster on groups of order $3^7$, takes seconds on 2-groups of order up to
$2^{107}$, and applies to infinite groups, where a membership is certified through Quillen's theorem (§6.4).
§6 applies it to the open questions of the project: the plateau question of [IMP26, §3.3] (answered: $w\notin D_7$,
§6.5); the search for metabelian groups of class 4 and 5 with large $D_n$ (§6.6–6.10); what makes the presentation
(3.12) work and why its carrier relator buys exactly one level (§6.11–6.12); and a level-by-level method that avoids
the dense matrix for six generators (§6.13). Each result is marked <i>[on paper]</i> or <i>[computer]</i>; §7 compares
the method with the literature.</p>""",
    "ru": r"""<p class="lead">Всё, что считается в проекте о $D_5$, сводится к одному вопросу: лежит ли $g-1$ для элемента $g$ группы
$G$ в $\Delta^n$, $n$-й степени фундаментального идеала $\mathbb Z[G]$, то есть верно ли $g\in D_n(G)$? Эталонная
реализация отвечает на него внутри $\mathbb Z[G]$, матрицами размера $|G|-1$: уровень стоит порядка $|G|^3$ операций, и
группы порядка больше нескольких тысяч недоступны.</p>
<p>Этот документ описывает более быстрый способ и то, для чего он применён. Для $G$, заданной $d$ образующими и
соотношениями, $\mathbb Z[G]/\Delta^n$ — фактор $A_n/J_n$ усечённой свободной ассоциативной алгебры, ранг которой
$M=d+d^2+\dots+d^{n-1}$ не зависит от порядка $G$ (вариант B, доказательство в §3). Он совпадает с эталоном везде, где
считались оба (§5), в 230–380 раз быстрее на группах порядка $3^7$, считает за секунды 2-группы порядка до $2^{107}$ и
применим к бесконечным группам, где принадлежность подтверждается сертификатом по теореме Квиллена (§6.4).
В §6 он применён к открытым вопросам проекта: вопрос о плато [IMP26, §3.3] (ответ: $w\notin D_7$, §6.5); поиск
метабелевых групп ступени 4 и 5 с большим $D_n$ (§6.6–6.10); почему работает копредставление (3.12) и почему его
соотношение-носитель даёт ровно один уровень (§6.11–6.12); послойный метод без плотной матрицы для шести образующих
(§6.13). Каждый результат помечен <i>[на бумаге]</i> или <i>[компьютер]</i>; в §7 — сравнение с литературой.</p>""",
}


def kernel_anchors(body):
    """Section number -> heading id of the kernel document: "6.4" from "6.4. ...", "6.11(g)" from an
    "(g) ..." heading under 6.11."""
    ids, cur = {}, None
    for lv, i, h in re.findall(r'<h([234]) id="([^"]+)">(.*?)</h\1>', body):
        text = re.sub(r"<[^>]+>", "", h)
        if lv in "23" and (m := re.match(r"(\d+(?:\.\d+)*)\.\s", text)):
            cur = m.group(1)
            ids[cur] = i
        elif lv == "4" and cur and (m := re.match(r"\(([a-z])\)", text)):
            ids[f"{cur}({m.group(1)})"] = i
    return ids


def kernel_links(html_, ids):
    """§6.4, §6.11(g), §6.7–6.10 in the text become links to those sections. Not inside a heading, a link
    or code, and not a section of another paper ([IMP26, §3.3])."""
    ref = re.compile(r"§(\d+(?:\.\d+)*)(\([a-z]\))?(?:([–-])(\d+(?:\.\d+)*)(\([a-z]\))?)?")

    def one(num, sub):
        key = num.rstrip(".") + (sub or "")
        return key if key in ids else num.rstrip(".") if num.rstrip(".") in ids else None

    def link(m, text):
        if re.search(r"\[[A-Z][A-Za-z]*\d{2}[a-z]?,\s*$", text[:m.start()]):
            return m.group(0)
        a = one(m.group(1), m.group(2))
        out = f'<a href="#{ids[a]}">§{m.group(1)}{m.group(2) or ""}</a>' if a else f"§{m.group(1)}{m.group(2) or ''}"
        if m.group(4):
            b = one(m.group(4), m.group(5))
            tail = m.group(4) + (m.group(5) or "")
            out += m.group(3) + (f'<a href="#{ids[b]}">{tail}</a>' if b else tail)
        return out

    parts, skip = re.split(r"(<[^>]+>)", html_), 0
    for k, x in enumerate(parts):
        if x.startswith("<"):
            t = re.match(r"</?([a-zA-Z0-9]+)", x)
            if t and t.group(1).lower() in ("a", "h1", "h2", "h3", "h4", "code", "pre"):
                skip += -1 if x.startswith("</") else 1
        elif not skip and "§" in x:
            parts[k] = ref.sub(lambda m, x=x: link(m, x), x)
    return "".join(parts)


CITE = re.compile(r"\[([A-Z][A-Za-z]*\d{2}[a-z]?)(?=[\],])")


def kernel_entries(body):
    """The keys of the literature list (§7): a list entry of it that begins with, or names, `[KEY]`."""
    at = body.find('id="s7"')
    return set(re.findall(r"\[([A-Z][A-Za-z]*\d{2}[a-z]?)\]", re.sub(r"<[^>]+>", "", body[at:]))) if at >= 0 else set()


def kernel_cites(html_, keys, define=False):
    """[BM23], [IMP26, §3.3]: the key links to its entry in §7 (#ref-BM23). With define, the first
    `[KEY]` of §7 becomes that entry's anchor. Not inside a heading, a link or code. A key cited and
    not in the list stops the build: a citation must lead somewhere."""
    parts, skip, defined, in7 = re.split(r"(<[^>]+>)", html_), 0, set(), False
    for k, x in enumerate(parts):
        if x.startswith("<"):
            if define and 'id="s7"' in x:
                in7 = True
            t = re.match(r"</?([a-zA-Z0-9]+)", x)
            if t and t.group(1).lower() in ("a", "h1", "h2", "h3", "h4", "code", "pre"):
                skip += -1 if x.startswith("</") else 1
            continue
        if skip or "[" not in x:
            continue

        def one(m):
            key = m.group(1)
            if key not in keys:
                sys.exit(f"kernel document: [{key}] is cited but §7 has no entry for it")
            if in7 and key not in defined and x[m.end():m.end() + 1] == "]":
                defined.add(key)
                return f'<span class="ref" id="ref-{key}">[{key}</span>'
            return f'[<a class="cite" href="#ref-{key}">{key}</a>'
        parts[k] = CITE.sub(one, x)
    if define and defined != keys:
        sys.exit(f"kernel document: no anchor for {sorted(keys - defined)} in §7")
    return "".join(parts)


def kernel_source_links(body):
    """A repository path in <code> or <pre> (a file, a directory, or a file name that only one file has)
    becomes a link to it at KERNEL_HEAD; anything else in the code stays as it is."""
    dirs = {"/".join(f.split("/")[:k]) for f in KERNEL_FILES for k in range(1, f.count("/") + 1)}
    base = {}
    for f in KERNEL_FILES:
        base.setdefault(f.rsplit("/", 1)[-1], []).append(f)

    def target(tok):
        t = tok.rstrip("/")
        if t in KERNEL_FILES:
            return f"{KERNEL_REPO}/-/blob/{KERNEL_HEAD}/{t}"
        if t in dirs and "/" in tok:  # a bare `c` is more often a letter than the directory c/
            return f"{KERNEL_REPO}/-/tree/{KERNEL_HEAD}/{t}"
        if "/" not in t and "." in t and len(base.get(t, [])) == 1:
            return f"{KERNEL_REPO}/-/blob/{KERNEL_HEAD}/{base[t][0]}"
        return None

    def sub(text):
        def one(m):
            u = target(m.group(0))
            return f'<a href="{u}">{m.group(0)}</a>' if u else m.group(0)
        return re.sub(r"(?<![\w./-])[A-Za-z0-9_][\w.-]*(?:/[\w.-]+)*/?(?![\w/-])", one, text)

    parts, code, link = re.split(r"(<[^>]+>)", body), 0, 0
    for k, x in enumerate(parts):
        if x.startswith("<"):
            t = re.match(r"</?([a-zA-Z0-9]+)", x)
            name = t.group(1).lower() if t else ""
            d = -1 if x.startswith("</") else 1
            if name in ("code", "pre"):
                code += d
            elif name == "a":
                link += d
        elif code and not link:
            parts[k] = sub(x)
    return "".join(parts)


def kernel_doc(lang):
    """The body of kernel.html: the kernel document of cflint-fast-core (KERNEL_DOC) through pandoc.
    Its own title and EN/RU line are dropped (the page has both); formulas go back to $...$ and
    $$...$$ for the site's KaTeX; tables get the site's frame; a relative link points into the
    repository at KERNEL_PIN; a contents list of the sections goes on top (for narrow screens: on wide
    ones the sections and subsections are on the right, the side_toc() entries returned with the body)."""
    md = (KERNEL / KERNEL_DOC[lang]).read_text(encoding="utf-8")
    md = re.sub(r"^\*[^\n]*\]\(analysis(?:\.ru)?\.md\)[^\n]*\*\n", "", md, count=1, flags=re.M)
    md = kernel_tasks(md)
    kernel_pdf(lang, md)
    md = re.sub(r"\A# [^\n]*\n", "", md)
    run = subprocess.run(["pandoc", "-f", "gfm+tex_math_dollars", "-t", "html", "--mathjax", "--wrap=none"],
                         input=md, capture_output=True, text=True)
    if run.returncode:
        sys.exit(f"pandoc on {KERNEL_DOC[lang]}: {run.stderr}")
    body = run.stdout
    # A dollar of the prose (Modal's \$0.79) would pair with the next one into a formula: each goes in
    # a span of its own, a text node KaTeX's auto-render reads alone.
    body = "".join(x if re.match(r'<(?:span class="math|code|pre)', x) else x.replace("$", "<span>$</span>")
                   for x in re.split(r'(<span class="math (?:inline|display)">.*?</span>|<code>.*?</code>|<pre.*?</pre>)',
                                     body, flags=re.S))
    body = re.sub(r'<span class="math inline">\\\((.*?)\\\)</span>', r"$\1$", body, flags=re.S)
    body = re.sub(r'<span class="math display">\\\[(.*?)\\\]</span>', r"$$\1$$", body, flags=re.S)
    body = re.sub(r"<table>(.*?)</table>", r'<div class="tw"><table>\1</table></div>', body, flags=re.S)
    # A numbered section is addressed by its number (kernel.html#s6.11, #s6.11g), not by pandoc's id made
    # from its title: links from the tracker and elsewhere outlive a change of wording.
    for key, old in kernel_anchors(body).items():
        body = body.replace(f'id="{old}"', f'id="s{key.replace("(", "").replace(")", "")}"', 1)
    docs = f"{KERNEL_REPO}/-/blob/{KERNEL_PIN}/docs/"
    body = re.sub(r'href="(?!https?:|mailto:|#)([^"]+)"', lambda m: f'href="{docs}{m.group(1)}"', body)
    toc = "".join(f'<li><a href="#{a}">{h}</a></li>' for a, h in re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body))
    src = f'<a href="{KERNEL_REPO}/-/blob/{KERNEL_PIN}/{KERNEL_DOC[lang]}"><code>{KERNEL_DOC[lang]}</code></a>'
    repo = f'<a href="{KERNEL_REPO}">ispacex/cflint-fast-core</a>'
    pdf = ("" if lang == "en" else "../") + "kernel/"
    note = ({"ru": f"""<div class="box"><p>Документ {src} из {repo} (коммит <code>{KERNEL_PIN[:7]}</code>) как есть.
GitLab рисует на странице только первые 50 формул, а здесь их около трёх тысяч; тут их рисует KaTeX, все.</p>
<p>Читать в PDF: <a href="kernel-viewer.html"><b>по-русски</b></a>, <a href="../kernel-viewer.html" hreflang="en"><b>по-английски</b></a>;
скачать: <a href="{pdf}{KERNEL_PDF['ru']}" download>RU</a>, <a href="{pdf}{KERNEL_PDF['en']}" download>EN</a>.</p></div>""",
             "en": f"""<div class="box"><p>The document {src} of {repo} (commit <code>{KERNEL_PIN[:7]}</code>) as it is.
GitLab draws only the first 50 formulas of a page, and this one has about three thousand; here KaTeX draws all of them.</p>
<p>Read the PDF: <a href="kernel-viewer.html"><b>in English</b></a>, <a href="ru/kernel-viewer.html" hreflang="ru"><b>in Russian</b></a>;
download: <a href="{pdf}{KERNEL_PDF['en']}" download>EN</a>, <a href="{pdf}{KERNEL_PDF['ru']}" download>RU</a>.</p></div>"""}[lang])
    head = "Содержание" if lang == "ru" else "Contents"
    ids = kernel_anchors(body)
    keys = kernel_entries(body)
    body = kernel_source_links(kernel_cites(kernel_links(body, ids), keys, define=True))
    note = kernel_cites(kernel_links(KERNEL_ABSTRACT[lang], ids), keys) + note
    side = [(int(lv), i, h) for lv, i, h in re.findall(r'<h([23]) id="([^"]+)">(.*?)</h\1>', body)]
    return f'{note}<div class="toc-inline"><h2>{head}</h2><ol class="toc">{toc}</ol></div><div class="kernel">{body}</div>', side


def tex_inline(s):
    """A bit of LaTeX prose for HTML: math is left to KaTeX, a few text macros are translated."""
    s = re.sub(r"\\label\{[^}]*\}", "", s)
    s = re.sub(r"~?\\cite(\[[^\]]*\])?\{([^}]*)\}", lambda m: f" [{m.group(2)}{', ' + m.group(1)[1:-1] if m.group(1) else ''}]", s)
    for a, b in (("\\emph{", "<em>"), ("\\textbf{", "<b>"), ("\\textnormal{", "<span>")):
        while a in s:
            i = s.index(a)
            inner, j = braced(s, i + len(a) - 1)
            close = {"<em>": "</em>", "<b>": "</b>", "<span>": "</span>"}[b]
            s = s[:i] + b + inner + close + s[j:]
    for a, b in (("---", "—"), ("--", "–"), ("~", " "), ("``", "“"), ("''", "”"), ("<<", "«"), (">>", "»"),
                 ("\\,", " "), ("\\ ", " ")):
        s = s.replace(a, b)
    s = re.sub(r"\\S(?![A-Za-z])", "§", s)
    return s.strip()


def read_abstract(tex):
    s = tex.read_text(encoding="utf-8")
    a = s.index("\\begin{abstract}") + len("\\begin{abstract}")
    return tex_inline(s[a:s.index("\\end{abstract}")])


def groups(s, k=None):
    """The top-level {...} groups of s, in order (the first k): '{1}{The question}' -> ['1', 'The question']."""
    out, i = [], 0
    while k is None or len(out) < k:
        i = s.find("{", i)
        if i < 0:
            break
        g, i = braced(s, i)
        out.append(g)
    return out


# What a label names, by its prefix (the drafts keep to it): words for the links, full and short.
KINDS = {"thm": ("Теорема", "Теор.", "Theorem", "Thm."), "prop": ("Предложение", "Предл.", "Proposition", "Prop."),
         "lem": ("Лемма", "Лемма", "Lemma", "Lemma"), "cor": ("Следствие", "Следств.", "Corollary", "Cor."), "rem": ("Замечание", "Зам.", "Remark", "Rem."),
         "q": ("Вопрос", "Вопрос", "Question", "Question"), "sec": ("Раздел", "§", "Section", "§"),
         "section": ("Раздел", "§", "Section", "§"),
         "app": ("Приложение", "Прил.", "Appendix", "App."),
         "oq": ("Открытый вопрос", "вопрос", "Open question", "question")}


def read_aux(aux, tex):
    r"""Labels, named destinations and contents of one compiled draft, from its .aux.

    labels: label -> (number, page) for every label that names a destination of the PDF (destlabel
    renames the anchor of the first \label after it); toc: (level, number, title, page, dest) of the
    sections and subsections; titles: label -> the optional argument of its theorem environment."""
    rename = dict(re.findall(r"\\hyper@newdestlabel\{([^{}]*)\}\{([^{}]*)\}", aux))
    named = set(rename.values())
    labels = {}
    for m in re.finditer(r"\\newlabel\{([^{}]*)\}\{", aux):
        g = groups(braced(aux, m.end() - 1)[0])
        if m.group(1) in named and len(g) >= 4:
            labels[m.group(1)] = (g[0], int(g[1]))
    toc = []
    for m in re.finditer(r"\\contentsline \{(section|subsection)\}\{", aux):
        g = groups(aux[m.end() - 1:], 3)
        head, page, anchor = g[0], g[1], g[2]
        _, number, title = groups(head)[-3:]
        dest = rename.get(anchor, anchor)
        toc.append((m.group(1), number, title, int(page), dest))
        if dest == anchor and number:  # a section without a label: hyperref's name, section.N
            labels[dest] = (number, int(page))
    titles = {}
    for m in re.finditer(r"\\begin\{(theorem|proposition|lemma|corollary|remark|question)\}", tex):
        j = m.end()
        opt = ""
        if tex[j] == "[":  # the optional argument, brackets inside braces allowed
            depth, k = 0, j
            while True:
                c = tex[k]
                depth += c in "{["
                depth -= c in "}]"
                if depth == 0:
                    break
                k += 1
            opt, j = tex[j + 1:k], k + 1
        lab = re.match(r"\s*\\label\{([^{}]*)\}", tex[j:])
        if lab:
            titles[lab.group(1)] = opt
    return {"labels": labels, "toc": toc, "titles": titles}


PAPERS = {}  # lang -> read_aux() of its draft, filled by main()
PAPER_REF = re.compile(r"\[\[([A-Za-z0-9:._-]+)(?:\|([^\]]*))?\]\]")
USED = set()  # labels the pages link to


def paper_entry(label, lang):
    """(kind words, number, page) of a label, or stop the build: it must be in both drafts, with the
    same number."""
    for l in LANGS:
        if label not in PAPERS[l]["labels"]:
            sys.exit(f"the site links to [[{label}]], which is not a label of {PDF[l]}.tex "
                     f"(labels: {', '.join(sorted(PAPERS[l]['labels']))})")
    if PAPERS["ru"]["labels"][label][0] != PAPERS["en"]["labels"][label][0]:
        sys.exit(f"[[{label}]] has different numbers in the two drafts: {PAPERS['ru']['labels'][label][0]}, "
                 f"{PAPERS['en']['labels'][label][0]}")
    kind = re.split(r"[:.]", label)[0]
    if kind not in KINDS:
        sys.exit(f"[[{label}]]: unknown kind {kind!r} (known: {', '.join(KINDS)})")
    USED.add(label)
    number, pg = PAPERS[lang]["labels"][label]
    return KINDS[kind][:2] if lang == "ru" else KINDS[kind][2:], number, pg


def paper_href(label, viewer=""):
    """The viewer at the destination; viewer: the path of viewer.html from the page."""
    return f"{viewer}viewer.html#nameddest={label}"


def paper_text(label, lang, short=True):
    (full, abbr), number, pg = paper_entry(label, lang)
    word = abbr if short else full
    return f"{word}{number}" if word == "§" else f"{word}\u00a0{number}"


def paper_link(label, lang, text=None, viewer=""):
    """A link to the statement with this \\label in the paper of the page's language, opening the viewer
    at it; text: what the link says (default "Thm. 5.4"; "#" for the number alone)."""
    (full, abbr), number, pg = paper_entry(label, lang)
    if text is None:
        text = paper_text(label, lang)
    elif text == "#":
        text = number
    tip = (f"{full} {number}, с. {pg} черновика" if lang == "ru" else f"{full} {number}, p. {pg} of the draft")
    if full == "Раздел" or full == "Section":
        tip = (f"§{number}, с. {pg} черновика" if lang == "ru" else f"§{number}, p. {pg} of the draft")
    return f'<a class="pl" href="{paper_href(label, viewer)}" title="{html.escape(tip)}">{text}</a>'


def expand_refs(s, lang):
    """[[label]], [[label|#]], [[label|text]] -> paper_link(); [[label|##]] -> the number alone, not a link
    (inside the text of another link)."""
    return PAPER_REF.sub(lambda m: paper_entry(m.group(1), lang)[1] if m.group(2) == "##"
                         else paper_link(m.group(1), lang, m.group(2)), s)


def refs_plain(s, lang):
    """The references of s as plain text (for SVG titles, where there are no links)."""
    return PAPER_REF.sub(lambda m: paper_text(m.group(1), lang) if m.group(2) in (None, "") else
                         (paper_entry(m.group(1), lang)[1] if m.group(2) == "#" else m.group(2)), s)


def build_pdfs(dest):
    """Compile both drafts in a scratch copy of PAPER (twice, for the references), with every \\label a
    named destination (hyperref's destlabel, passed on the command line: the sources stay as they are),
    and the preprint if PAPER has it. Yields the name, the number of pages and read_aux() of each draft
    (None for the preprint: nothing links into it by label)."""
    names = list(PDF.values()) + [n for n in (PREPRINT, NEWPAPER) if (PAPER / f"{n}.tex").exists()]
    with tempfile.TemporaryDirectory() as tmp:
        for f in PAPER.glob("*.tex"):
            shutil.copy(f, tmp)
        for name in names:
            for _ in range(2):
                r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", f"-jobname={name}",
                                    f"\\PassOptionsToPackage{{destlabel}}{{hyperref}}\\input{{{name}.tex}}"],
                                   cwd=tmp, capture_output=True, text=True, errors="replace")
                if r.returncode:
                    sys.exit(f"pdflatex failed on {name}.tex:\n" + r.stdout[-2000:])
            log = (pathlib.Path(tmp) / (name + ".log")).read_text(errors="replace")
            if "undefined" in log and "Reference" in log:
                sys.exit(f"{name}.tex: undefined references")
            pages = re.search(r"Output written on .*?\((\d+) pages", log)
            shutil.copy(pathlib.Path(tmp) / (name + ".pdf"), dest / (name + ".pdf"))
            aux = read_aux((pathlib.Path(tmp) / (name + ".aux")).read_text(errors="replace"),
                           (PAPER / (name + ".tex")).read_text(encoding="utf-8")) if name not in (PREPRINT, NEWPAPER) else None
            yield name, int(pages.group(1)) if pages else None, aux


def paper_date():
    r = subprocess.run(["git", "-C", str(PAPER), "log", "-1", "--format=%cs", "--", "."], capture_output=True, text=True)
    return r.stdout.strip() or datetime.date.today().isoformat()


RU_MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря")


def fmt_date(iso):
    d = datetime.date.fromisoformat(iso)
    return {"ru": f"{d.day} {RU_MONTHS[d.month - 1]} {d.year}", "en": f"{d.day} {d.strftime('%B')} {d.year}"}


# ---------------------------------------------------------------------------------------------

def copy_blueprint(tex):
    """The leanblueprint pages of BLUEPRINT into blueprint/, after checking that they were made from this
    paper, these data and this groups/: their content.tex is the one blueprint.py writes now."""
    with tempfile.TemporaryDirectory() as tmp:
        blueprint.src(BP, LEAN, pathlib.Path(tmp), tex, git("ls-tree", PIN, "groups").stdout.split()[2])
        want = (pathlib.Path(tmp) / "src" / "content.tex").read_text()
    have = BLUEPRINT / "src" / "content.tex"
    if not have.exists() or have.read_text() != want:
        sys.exit(f"{BLUEPRINT}: not built from this paper, site/blueprint.toml and groups/ "
                 "(run site/blueprint.py src --paper ... again and plasTeX on it)")
    if not (BLUEPRINT / "web" / "index.html").exists() or not (BLUEPRINT / "web" / "dep_graph_document.html").exists():
        sys.exit(f"{BLUEPRINT}/web: no index.html or dep_graph_document.html (has plasTeX run?)")
    graph = (BLUEPRINT / "web" / "dep_graph_document.html").read_text()
    missing = [x for x in BP["nodes"] if f'"{x}"' not in graph]
    if missing:
        sys.exit(f"{BLUEPRINT}/web/dep_graph_document.html: no node for {', '.join(missing)}")
    shutil.copytree(BLUEPRINT / "web", OUT / "blueprint")
    (OUT / "blueprint" / "docs" / "find").mkdir(parents=True, exist_ok=True)
    shutil.copy(BLUEPRINT / "find.html", OUT / "blueprint" / "docs" / "find" / "index.html")


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "paper").mkdir(parents=True)
    pdfs = {}
    for name, n, aux in build_pdfs(OUT / "paper"):
        pdfs[name] = n
        if aux:
            PAPERS[next(l for l in LANGS if PDF[l] == name)] = aux
    tex = (PAPER / f"{PDF['en']}.tex").read_text()
    blueprint.check(BP, LEAN, tex)
    stmts, sections = blueprint.statements(tex)
    for label, st in list(stmts.items()) + list(sections.items()):
        aux = PAPERS["en"]["labels"].get(label, ("?",))[0]
        if st["number"] != aux:
            sys.exit(f"blueprint.py numbers {label} {st['number']}, the .aux of {PDF['en']}.tex {aux}")
    if BLUEPRINT:
        copy_blueprint(tex)
    REGISTRY.update(registry())
    REGISTRY_RU.update(registry("ru"))
    check_registry()
    print("registry set", EMBED_SET[:8], "read:", len(REGISTRY["terms"]), "terms,", len(REGISTRY["claims"]), "claims, sha256",
          hashlib.sha256(json.dumps([REGISTRY, REGISTRY_RU], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12],
          "(with the Russian texts)")
    pdate = paper_date()
    date = fmt_date(max(pdate, TIMELINE[-1][0]))
    paper = {lang: read_abstract(PAPER / f"{PDF[lang]}.tex") for lang in LANGS}
    for lang in LANGS:
        site(lang, date, paper, pdfs, fmt_date(pdate))
        viewer(lang)
        if PREPRINT in pdfs:
            viewer(lang, "preprint-viewer.html", "paper/", PREPRINT, "paper.html", ("Препринт", "Preprint"))
        viewer(lang, "kernel-viewer.html", "kernel/", KERNEL_PDF[lang][:-4], "kernel.html", ("Быстрое ядро", "Fast kernel"))
    nblocks = write_search({h: i for i, (h, _, _) in enumerate(NAV)})
    print("search index:", sum(1 for p in PAGES if p[1] != "search.html"), "pages,", nblocks, "blocks")
    for lang in LANGS:
        shutil.copy(HERE / f"og-{lang}.png", OUT / f"og-{lang}.png")
    copy_kourovka()
    (OUT / ".nojekyll").write_text("")
    print("site written to", OUT, "| paper of", pdate, "| pages:", pdfs, "| paper links:", len(USED), "labels",
          "| code at", PIN[:7])


def site(lang, date, paper, pdfs, pdate):
    def t(ru, en):
        return ru if lang == "ru" else en
    li = 0 if lang == "ru" else 1

    def P(fn, title, body, contact=False, side=None):
        page(lang, fn, title, body, date, contact, side)

    # ---------- summary ----------
    n2 = sum(1 for n in range(4, 14) for d in range(2, 12) if cover2(n, d) and cover2(n, d)[0] != "o")
    o2 = sum(1 for n in range(4, 14) for d in range(2, 12) if cover2(n, d) and cover2(n, d)[0] == "o")
    qmark = claim_mark("q:main", t("Верно ли $D_5(G)\\subseteq\\gamma_4(G)$ для всякой группы?",
                                   "Is $D_5(G)\\subseteq\\gamma_4(G)$ for every group?"))
    newpdf = (f' (<a href="paper/{NEWPAPER}.pdf">PDF</a>, {pdfs[NEWPAPER]} '
              + t("с.", "pp.") + ")") if pdfs.get(NEWPAPER) else ""
    P("index.html", t("Метабелевы группы и смежные задачи", "Metabelian groups and related problems"), t(f"""
<div class="box"><p>Мы занимаемся {term("dimension subgroup", "размерными подгруппами")} $D_n(G)=G\\cap(1+\\Delta^n)$ и {term("lower central series", "нижним центральным рядом")} $\\gamma_n(G)$,
прежде всего у метабелевых групп ($G''=1$), и смежными задачами теории групп. Раньше проект был посвящён задаче&nbsp;20.84 Коуровской тетради,
$D_5(G)\\subseteq\\gamma_4(G)$; она <b>решена</b>: решение нашёл Max Marchenko, с полной формализацией в Lean&nbsp;4
(<a href="https://github.com/madoka-wizard/fifth-dimension-subgroup">github.com/madoka-wizard/fifth-dimension-subgroup</a>), другое доказательство&nbsp;— A. Tursunbaev,
<a href="https://arxiv.org/abs/2612.21283">arXiv:2612.21283</a>. Наши результаты по ней, карты покрытия и черновик статьи в архиве&nbsp;— на странице <a href="d5.html">«История $D_5$»</a>.</p></div>
<h2>Сейчас в работе</h2>
<p><b>Метабелев аналог теоремы C.</b> Верно ли, что $D_{{2c-1}}(G)=1$ для всякой метабелевой группы ступени не выше $c$? Для метабелевых колец Ли это теорема C В. Ионина, Р. Михайлова, Т. Петрова (<a href="https://arxiv.org/abs/2610.02042">arXiv:2610.02042</a>).</p>
<ul>
<li>$c\\le4$&nbsp;— да для всех групп ($c=3$&nbsp;— задача 20.84, $c=4$&nbsp;— оценка $D_7\\subseteq\\gamma_5$ из работы A. Tursunbaev; не проверено нами).</li>
<li>$c=5$&nbsp;— <b>да, условно</b>: $D_9(G)=1$ для метабелевых групп ступени $\\le5$, и даже для всех конечных $2$-групп ступени $\\le5$. Доказательство опирается на доказательство леммы&nbsp;2.1(i) из работы A. Tursunbaev, прочитанное чуть сильнее её формулировки; это прочтение мы независимо не проверяли.</li>
<li>Для любого $m$: $[D_m(G),G]=\\gamma_{{m+1}}(G)$ в метабелевой группе; вместе с $D_n(G)^2\\subseteq\\gamma_n(G)$ (A. Tursunbaev) отсюда следует, что при ступени $\\le c$ группа $D_{{2c-1}}(G)$&nbsp;— центральная элементарная абелева $2$-группа.</li>
<li>$c\\ge6$&nbsp;— открыто. При $c=6$ контрпример требует не меньше трёх образующих, а если это $2$-группа,&nbsp;— порядка $\\ge2^{{12}}$ (условно).</li>
</ul>
<p><b>Три образующих.</b> Вопрос S. Gupta: верно ли $D_5=\\gamma_5$ для метабелевых $2$-групп с тремя образующими? Для двух образующих $D_n=\\gamma_n$ при всех $n$. Для трёх: так же при циклической $G'$, а контрпример для $D_5$ имеет порядок не меньше $2^{{12}}$ (условно; подробности&nbsp;— в <a href="open.html#q-gupta3">открытых вопросах</a>).</p>
<p>Центральность, рассуждение для ступени $5$ и прочтение леммы A. Tursunbaev сначала предложили Kimi K3.1 Pro и GLM&nbsp;5.3 (Open Math OS); мы их проверили.</p>
<p>Новый черновик статьи: «Dimension subgroups of metabelian groups of small class»{newpdf}. Все вопросы, над которыми мы работаем, со статусом&nbsp;— на странице <a href="open.html">«Открытые вопросы»</a>.</p>
<h2>Коуровская тетрадь</h2>
<p><a href="kourovka.html">Все задачи тетради</a> со статусами: кто решил и с чем, сначала недавние решения, в том числе найденные с помощью ИИ.</p>
""", f"""
<div class="box"><p>We work on {term("dimension subgroups")} $D_n(G)=G\\cap(1+\\Delta^n)$ and the {term("lower central series")} $\\gamma_n(G)$,
above all for metabelian groups ($G''=1$), and on related problems of group theory. The project began with Problem&nbsp;20.84 of the Kourovka notebook,
$D_5(G)\\subseteq\\gamma_4(G)$; it is <b>solved</b>: the solution was found by Max Marchenko, fully formalized in Lean&nbsp;4
(<a href="https://github.com/madoka-wizard/fifth-dimension-subgroup">github.com/madoka-wizard/fifth-dimension-subgroup</a>); another proof is due to A. Tursunbaev,
<a href="https://arxiv.org/abs/2612.21283">arXiv:2612.21283</a>. Our results on it, the coverage maps and the archived paper draft are on the <a href="d5.html">$D_5$ story</a> page.</p></div>
<h2>Work in progress</h2>
<p><b>The metabelian analogue of Theorem C.</b> Is $D_{{2c-1}}(G)=1$ for every metabelian group of class at most $c$? For metabelian Lie rings this is Theorem C of V. Ionin, R. Mikhailov, T. Petrov (<a href="https://arxiv.org/abs/2610.02042">arXiv:2610.02042</a>).</p>
<ul>
<li>$c\\le4$: yes for all groups ($c=3$ is Problem 20.84, $c=4$ is A. Tursunbaev's bound $D_7\\subseteq\\gamma_5$; not checked by us).</li>
<li>$c=5$: <b>yes, conditionally</b>: $D_9(G)=1$ for metabelian groups of class $\\le5$, and even for all finite $2$-groups of class $\\le5$. The proof uses A. Tursunbaev's proof of his Lemma&nbsp;2.1(i), read slightly more strongly than its printed statement; we have not checked that reading independently.</li>
<li>For every $m$: $[D_m(G),G]=\\gamma_{{m+1}}(G)$ in a metabelian group; with $D_n(G)^2\\subseteq\\gamma_n(G)$ (A. Tursunbaev) this makes $D_{{2c-1}}(G)$ a central elementary abelian $2$-group in class $\\le c$.</li>
<li>$c\\ge6$: open. For $c=6$ a counterexample needs at least three generators and, if it is a $2$-group, order $\\ge2^{{12}}$ (conditionally).</li>
</ul>
<p><b>Three generators.</b> S. Gupta's question: is $D_5=\\gamma_5$ for metabelian $2$-groups on three generators? On two generators $D_n=\\gamma_n$ for all $n$. On three: the same when $G'$ is cyclic, and a counterexample for $D_5$ has order at least $2^{{12}}$ (conditionally; details in the <a href="open.html#q-gupta3">open questions</a>).</p>
<p>The centrality statement, the class-$5$ argument and the reading of A. Tursunbaev's lemma were first proposed by Kimi K3.1 Pro and GLM&nbsp;5.3 (Open Math OS) and checked by us.</p>
<p>New paper draft: “Dimension subgroups of metabelian groups of small class”{newpdf}. Every question we work on, with its status, is on the <a href="open.html">Open questions</a> page.</p>
<h2>The Kourovka notebook</h2>
<p><a href="kourovka.html">Every problem of the notebook</a> with its status: who solved what and how, recent solutions first, including those found with AI.</p>
""") + t("""
<h2>Последнее</h2>""", """
<h2>Latest</h2>""") + "<ul>" + "".join(f"<li>{x[li]}</li>" for x in TIMELINE[-1][1][-1:]) + "</ul>" + t(
        '<p>Вся история&nbsp;— <a href="timeline.html">хронология</a>.</p>', '<p>The whole story is in the <a href="timeline.html">timeline</a>.</p>'), contact=True)

    P("d5.html", t("История задачи о $D_5$ (Коуровская тетрадь, 20.84)", "The $D_5$ problem (Kourovka notebook, 20.84): the story"), t(f"""
<div class="box"><p><b>Вопрос</b> (Коуровская тетрадь, задача 20.84). Пусть $\\Delta$&nbsp;— {term("augmentation ideal", "фундаментальный идеал")} $\\mathbb Z[G]$,
$D_n(G)=G\\cap(1+\\Delta^n)$&nbsp;— {term("dimension subgroup", "размерные подгруппы")}, $\\gamma_n(G)$&nbsp;— {term("lower central series", "нижний центральный ряд")}. Всегда $\\gamma_n\\subseteq D_n$,
и $D_n=\\gamma_n$ при $n\\le3$; при $n=4$ это неверно (Рипс). <b>{qmark}</b></p>
<p>Определения и основные утверждения статьи (из реестра трекера; подчёркнутые слова открываются при наведении или нажатии)&nbsp;— на странице <a href="definitions.html">«Определения»</a>.</p>
<p><b>Задача решена: ответ «да».</b> Решение нашёл Max Marchenko: $D_5(G)\\subseteq\\gamma_4(G)$ для всякой группы $G$, с полной формализацией в Lean&nbsp;4 (<a href="https://github.com/madoka-wizard/fifth-dimension-subgroup">github.com/madoka-wizard/fifth-dimension-subgroup</a>). Мы собрали формализацию и проверили аксиомы: только стандартные, без <code>sorry</code>. Другое доказательство, как следствие классификации факторов размерных подгрупп,&nbsp;— A. Tursunbaev, <a href="https://arxiv.org/abs/2612.21283">arXiv:2612.21283</a>.</p>
<p>Для колец Ли ответ «да» (Ионин, Михайлов, Петров, 2026, с формализацией в Lean). Ниже&nbsp;— наши частичные результаты, полученные до этого: что доказано, что посчитано.</p></div>
<div class="cards">
<div class="card"><h3>$2$-кручение: $D_5\\subseteq\\gamma_4$</h3><div class="big">до $2^{{10}}$</div>
<p>Верно для всякой конечной группы с силовской $2$-подгруппой порядка $\\le2^{{10}}$, в частности для всех групп порядка $<2048$.</p>
<p>Порядок $2^{{12}}$, ступень $3$: закрыт целиком, при всех рангах; контрпример, если он есть, имеет порядок $\\ge2^{{13}}$.</p></div>
<div class="card"><h3>$3$-кручение: $D_5=\\gamma_5$</h3><div class="big">до $3^9$</div>
<p>Нет $3$-кручения в $D_5/\\gamma_5$, если силовская $3$-подгруппа имеет порядок $\\le3^9$.</p>
<p>На бумаге — для всех групп, у которых $G/\\gamma_2$&nbsp;— конечная $3$-группа, у которой не больше двух инвариантов, больших $3$ (например, экспоненты $3$ или вида $C_9\\times C_9\\times C_3^{{s-2}}$), любого порядка.</p></div>
<div class="card"><h3>Кольца Ли и Lean</h3><div class="big">доказано</div>
<p>$D_5(L)\\subseteq\\gamma_4(L)$ для колец Ли; формализация проверена. Групповой вопрос сформулирован в Lean, а сведение к $2$-группам ступени $3$ там доказано.</p></div>
<div class="card"><h3>Контрпримеров</h3><div class="big">0</div>
<p>Ни в одной из посчитанных групп $D_5\\ne\\gamma_5$; везде $D_n=\\gamma_n$ при всех $n$. Больше ста тысяч кандидатов, все вычисления точные.</p></div>
</div>
<h2>Вопрос в одной сцене</h2>
{scene("ru")}
<h2>Карта покрытия: $2$-группы ступени $3$</h2>
<p>Клетка&nbsp;— все $2$-группы ступени $3$ данного порядка и ранга; закрыта, если для всех них $D_5=1$.
Клеток закрыто: {n2}, открыто: {o2}. Подробнее&nbsp;— <a href="coverage.html">карта покрытия</a>.</p>
""", f"""
<div class="box"><p><b>The question</b> (Kourovka notebook, Problem 20.84). Let $\\Delta$ be the {term("augmentation ideal")} of $\\mathbb Z[G]$,
$D_n(G)=G\\cap(1+\\Delta^n)$ the {term("dimension subgroups")} and $\\gamma_n(G)$ the {term("lower central series")}. Always $\\gamma_n\\subseteq D_n$,
and $D_n=\\gamma_n$ for $n\\le3$; for $n=4$ this fails (Rips). <b>{qmark}</b></p>
<p>Definitions and the main statements of the paper (from the tracker's registry; hover over or tap the underlined words) are on the <a href="definitions.html">Definitions</a> page.</p>
<p><b>The problem is solved: the answer is yes.</b> The solution was found by Max Marchenko: $D_5(G)\\subseteq\\gamma_4(G)$ for every group $G$, fully formalized in Lean&nbsp;4 (<a href="https://github.com/madoka-wizard/fifth-dimension-subgroup">github.com/madoka-wizard/fifth-dimension-subgroup</a>). We built the formalization and checked its axioms: only the standard ones, no <code>sorry</code>. Another proof, as a corollary of a classification of dimension quotients: A. Tursunbaev, <a href="https://arxiv.org/abs/2612.21283">arXiv:2612.21283</a>.</p>
<p>For Lie rings the answer is yes (Ionin, Mikhailov, Petrov, 2026, formalized in Lean). Below are our partial results, obtained before that: what is proved and what is computed.</p></div>
<div class="cards">
<div class="card"><h3>$2$-torsion: $D_5\\subseteq\\gamma_4$</h3><div class="big">up to $2^{{10}}$</div>
<p>True for every finite group whose Sylow $2$-subgroup has order $\\le2^{{10}}$, in particular for all groups of order $<2048$.</p>
<p>Order $2^{{12}}$, class $3$: settled for every rank; a counterexample, if any, has order $\\ge2^{{13}}$.</p></div>
<div class="card"><h3>$3$-torsion: $D_5=\\gamma_5$</h3><div class="big">up to $3^9$</div>
<p>No $3$-torsion in $D_5/\\gamma_5$ when the Sylow $3$-subgroup has order $\\le3^9$.</p>
<p>On paper for all groups whose $G/\\gamma_2$ is a finite $3$-group with at most two invariants larger than $3$ (e.g. of exponent $3$, or $C_9\\times C_9\\times C_3^{{s-2}}$), of any order.</p></div>
<div class="card"><h3>Lie rings and Lean</h3><div class="big">proved</div>
<p>$D_5(L)\\subseteq\\gamma_4(L)$ for Lie rings; the formalization audited. The group question is stated in Lean, and the reduction to $2$-groups of class $3$ is proved there.</p></div>
<div class="card"><h3>Counterexamples</h3><div class="big">0</div>
<p>No computed group has $D_5\\ne\\gamma_5$; in all of them $D_n=\\gamma_n$ for every $n$. Over a hundred thousand candidates, all computations exact.</p></div>
</div>
<h2>The question in one scene</h2>
{scene("en")}
<h2>Coverage map: $2$-groups of class $3$</h2>
<p>A cell stands for all $2$-groups of class $3$ of the given order and rank; it is closed when all of them have $D_5=1$.
{n2} cells are closed and {o2} open. More on the <a href="coverage.html">coverage map</a> page.</p>
""") + grid(range(4, 14), range(2, 12), cover2, 2, lang, highlight=()) + legend(lang) + t("""
<h2>Последнее</h2>""", """
<h2>Latest</h2>""") + "<ul>" + "".join(f"<li>{x[li]}</li>" for x in TIMELINE[-1][1]) + "</ul>" + t(f"""
<p>Черновик статьи (от {pdate['ru']}): <a href="viewer.html">по-русски</a>, <a href="../viewer.html" hreflang="en">по-английски</a>
(PDF: <a href="paper/d5-ru.pdf">RU</a>, <a href="paper/d5.pdf">EN</a>); вся история&nbsp;— <a href="timeline.html">хронология</a>.
Как мы применяем языковые модели и что доказал Kimi K3.1 Pro — на странице <a href="ai.html">«ИИ в проекте»</a>.</p>""", f"""
<p>The paper draft (of {pdate['en']}): <a href="viewer.html">English</a>, <a href="ru/viewer.html" hreflang="ru">Russian</a>
(PDF: <a href="paper/d5.pdf">EN</a>, <a href="paper/d5-ru.pdf">RU</a>); the whole story is in the <a href="timeline.html">timeline</a>.
How we use language models and what Kimi K3.1 Pro proved is on the <a href="ai.html">AI in the project</a> page.</p>"""), contact=True)

    # ---------- coverage ----------
    P("coverage.html", t("Карта покрытия", "Coverage map"), t("""
<p>Каждая клетка&nbsp;— все группы данного порядка и ранга (числа порождающих). Цвет говорит, чем закрыт вопрос для всех них:
вычислением, доказательством или обоими вместе. Наведите на клетку&nbsp;— появится ссылка на утверждение черновика; щелчок открывает это утверждение.</p>
<h2 id="c2">$2$-группы ступени $3$: $D_5(Q)=1$?</h2>
<p>Это и есть задача 20.84: по сведению (предложение [[prop:reduction|#]]) $D_5\\subseteq\\gamma_4$ для всех групп тогда и только тогда,
когда $D_5(Q)=1$ для всех конечных $2$-групп ступени $3$. Ступень $3$ требует $d\\le n-2$ при порядке $2^n$.
Порядок $2^{11}$ закрыт при всех рангах (предложение [[prop:2048|#]]); порядок $2^{12}$ закрыт при всех рангах (предложение [[prop:4096|#]]): ранги $\\le7$ перебором (предложения [[prop:4096r4|#]], [[prop:4096r56|#]] и [[prop:4096r7|#]]), ранги $\\ge8$ вручную (предложение [[prop:phi16|#]]: $D_5=1$ при $|\\Phi(Q)|\\le16$). Поэтому контрпример имеет порядок не меньше $2^{13}$; при порядке $2^{13}$ ранги $\\le3$ закрыты по Тахаре (замечание [[rem:rank3|#]]), ранги $\\ge9$ — предложением [[prop:phi16|#]]; открыты ранги $4$–$8$.</p>""", """
<p>Each cell stands for all groups of the given order and rank (number of generators). The colour says what settles the
question for all of them: a computation, a proof, or both. Hover over a cell for the statement of the draft it rests on; a click opens that statement.</p>
<h2 id="c2">$2$-groups of class $3$: is $D_5(Q)=1$?</h2>
<p>This is Problem 20.84 itself: by the reduction (Proposition [[prop:reduction|#]]), $D_5\\subseteq\\gamma_4$ for all groups if and only if
$D_5(Q)=1$ for every finite $2$-group of class $3$. Class $3$ forces $d\\le n-2$ at order $2^n$.
Order $2^{11}$ is settled for every rank (Proposition [[prop:2048|#]]); order $2^{12}$ is settled for every rank (Proposition [[prop:4096|#]]): ranks $\\le7$ by search (Propositions [[prop:4096r4|#]], [[prop:4096r56|#]] and [[prop:4096r7|#]]), ranks $\\ge8$ by hand (Proposition [[prop:phi16|#]]: $D_5=1$ when $|\\Phi(Q)|\\le16$). So a counterexample has order at least $2^{13}$; at order $2^{13}$ ranks $\\le3$ are settled by Tahara (Remark [[rem:rank3|#]]) and ranks $\\ge9$ by Proposition [[prop:phi16|#]]; ranks $4$–$8$ are open.</p>""")
      + grid(range(4, 14), range(2, 12), cover2, 2, lang, highlight=()) + legend(lang) + t("""
<ul>
<li>До $2^8$&nbsp;— решётка $\\Delta^n$ для всех групп; $2^9$&nbsp;— сито Дженнингса и решётка.</li>
<li>$2^{10}$&nbsp;— лемма о минимальном контрпримере: достаточно шаг-$1$ потомков групп порядка $2^9$ (ANUPQ), $3400$ """ + term("candidate", "кандидатов") + """.</li>
<li>$2^{11}$&nbsp;— то же с отсечением целых поддеревьев; кандидатов ранга $\\ge8$ нет: у всякого кандидата $|\\Phi(Q)|\\ge16$ (предложение [[prop:rank8|#]]).</li>
<li>$2^{12}$&nbsp;— ранги $\\le3$ по Тахаре (замечание [[rem:rank3|#]]), ранг $4$&nbsp;— тот же перебор до родителей порядка $2^{11}$, <a href="computations.html#f212r4">$20\\,250$ кандидатов</a>; ранги $5$ и $6$&nbsp;— тот же перебор с правилом Тахары на поддеревьях и корневым шагом до $2^{10}$ через орбиты $GL(d,2)$, <a href="computations.html#f212r56">$142\\,865$ кандидатов</a> (предложение [[prop:4096r56|#]]); ранг $7$&nbsp;— так же, <a href=\"computations.html#f212r7\">$12$ кандидатов</a>, потомки шага $2$ группы $(\\mathbb Z/4)^2\\times(\\mathbb Z/2)^5$ закрыты леммой [[lem:abq4|#]] (предложение [[prop:4096r7|#]]); ранги $\\ge8$&nbsp;— вручную: при $|\\Phi(Q)|\\le16$ либо работает следствие 19 Тахары, либо $|\\gamma_2|=4$ и $M_5=Q^8=1$ (предложение [[prop:phi16|#]]).</li>
</ul>
<h2 id="c3">$3$-группы: $D_5(Q)=\\gamma_5(Q)$?</h2>
<p>Это вопрос о $3$-кручении в $D_5/\\gamma_5$ (оценка Тахары: экспонента делит $6$). Клетки «на бумаге» закрыты так:
если $Q/\\gamma_5$ метабелева, то $D_5=\\gamma_5$ по Гупте–Тахаре, а неметабелева группа ступени $4$ ранга $d$ имеет порядок
$\\ge3^{d+5}$ (предложение [[prop:metab|#]]); при $d=2$ фактор $\\gamma_2/\\gamma_3$ цикличен. Остальное&nbsp;— перебор до $3^9$.
Открытые клетки заштрихованы: в них доказан случай, когда $\\gamma_2/\\gamma_3$ имеет экспоненту $3$ (теорема [[thm:exp3gen|#]]).</p>""", """
<ul>
<li>Up to $2^8$: the lattice $\\Delta^n$ for all groups; $2^9$: the Jennings sieve and the lattice.</li>
<li>$2^{10}$: the minimal-counterexample lemma reduces to step-$1$ descendants of groups of order $2^9$ (ANUPQ), $3400$ """ + term("candidate", "candidates") + """.</li>
<li>$2^{11}$: the same, with whole subtrees cut; there are no candidates of rank $\\ge8$: every candidate has $|\\Phi(Q)|\\ge16$ (Prop. [[prop:rank8|#]]).</li>
<li>$2^{12}$: ranks $\\le3$ by Tahara (Remark [[rem:rank3|#]]), rank $4$ by the same search up to parents of order $2^{11}$, <a href="computations.html#f212r4">$20\\,250$ candidates</a>; ranks $5$ and $6$ by the same search with Tahara's rule on subtrees and the root step to $2^{10}$ by orbits of $GL(d,2)$, <a href="computations.html#f212r56">$142\\,865$ candidates</a> (Prop. [[prop:4096r56|#]]); rank $7$ likewise, <a href=\"computations.html#f212r7\">$12$ candidates</a>, the step-$2$ descendants of $(\\mathbb Z/4)^2\\times(\\mathbb Z/2)^5$ settled by Lemma [[lem:abq4|#]] (Prop. [[prop:4096r7|#]]); ranks $\\ge8$ by hand: when $|\\Phi(Q)|\\le16$, either Tahara's Corollary 19 applies or $|\\gamma_2|=4$ and $M_5=Q^8=1$ (Prop. [[prop:phi16|#]]).</li>
</ul>
<h2 id="c3">$3$-groups: is $D_5(Q)=\\gamma_5(Q)$?</h2>
<p>This is the question of $3$-torsion in $D_5/\\gamma_5$ (Tahara: the exponent divides $6$). The “paper” cells are closed thus:
if $Q/\\gamma_5$ is metabelian, then $D_5=\\gamma_5$ by Gupta–Tahara, and a non-metabelian group of class $4$ and rank $d$
has order $\\ge3^{d+5}$ (Proposition [[prop:metab|#]]); for $d=2$ the factor $\\gamma_2/\\gamma_3$ is cyclic. The rest is the search up to $3^9$.
Open cells are hatched: there the case of $\\gamma_2/\\gamma_3$ of exponent $3$ is proved (Theorem [[thm:exp3gen|#]]).</p>""")
      + grid(range(4, 13), range(2, 9), cover3, 3, lang) + legend(lang, three=True))

    # ---------- results ----------
    rows = [(tag(k, lang), (r[li], "l"), (ref(where, lang), "l")) for k, *r, where in ROWS]
    rids = []  # row anchors, by the first label of the row: results.html#r-thm-small, #r-thm-small-2
    for *_, where in ROWS:  # (a row outside the paper: by its blueprint node, #r-own-ab399)
        w = ref(where, "en")
        m = PAPER_REF.search(w) or blueprint.ROW_NODE.search(w)
        if not m:
            sys.exit(f"results row without a [[label]] or a blueprint.html#b-... link: {w[:80]}")
        rid = "r-" + re.sub(r"[:.]", "-", m.group(1))
        rids.append(rid if rid not in rids else f"{rid}-{sum(1 for x in rids if x.startswith(rid))+1}")
    P("results.html", t("Результаты", "Results"), t(f"""
<p>Главные утверждения черновика с их статусом. Номера&nbsp;— по <a href="paper.html">версии статьи на этом сайте</a>;
ссылка на номер открывает статью на этом утверждении, ссылки в тексте ведут к вычислению, коду и данным (коммит
<a href="{REPO}/tree/{PIN}"><code>{PIN[:7]}</code></a>), файлам Lean и открытым вопросам.
<span class="tag c">компьютер</span>&nbsp;— проверено точным вычислением (решётки по модулю $p^E$ в форме Хауэлла или усечённая
алгебра Магнуса, с сертификатом точности); <span class="tag p">на бумаге</span>&nbsp;— доказано; <span class="tag l">Lean</span>&nbsp;— формально проверено; <span class="tag k">известно</span>&nbsp;— результат из литературы (формулировка сверена, доказательство нами не перепроверено).</p>""", f"""
<p>The main statements of the draft with their status. Numbers refer to the <a href="paper.html">version of the paper on this site</a>;
a number opens the paper at the statement, and the links in the text lead to the computation, the code and data (commit
<a href="{REPO}/tree/{PIN}"><code>{PIN[:7]}</code></a>), the Lean files and the open questions.
<span class="tag c">computer</span>: checked by an exact computation (lattices modulo $p^E$ in Howell form, or the truncated
Magnus algebra, with the exactness certificate); <span class="tag p">paper</span>: proved; <span class="tag l">Lean</span>: formally verified; <span class="tag k">known</span>: a result from the literature (statement checked, proof not rechecked by us).</p>""")
      + table([t("Статус", "Status"), (t("Утверждение", "Statement"), "l"), (t("Где", "Where"), "l")], rows, rids))

    # ---------- definitions (the registry's set, MATH-316) ----------
    defs = []
    for i, x0 in enumerate(REGISTRY["terms"]):
        x, xl, xn = registry_text("terms", i, lang)
        # the mark names the registry's (English) word; the Russian page shows the Russian word of TERM_RU
        word = TERM_RU[x0["name"]] if lang == "ru" else x0["name"]
        defs.append(f'<dt>{term(x0["name"], html.escape(word, quote=False))}</dt>'
                    f'<dd lang="{xl}">{registry_md(x["definition"])}{note(xn)}</dd>')
    defs = "".join(defs)
    claims, osec = [], paper_entry("sec:open", lang)[1]
    for i, c0 in enumerate(REGISTRY["claims"]):
        c, cl, cn = registry_text("claims", i, lang)
        (full, _), number, _pg = paper_entry(c["label"], lang)
        head = paper_link(c["label"], lang, f"{full} {number}" if not c["label"].startswith("oq:")
                          else t(f"Открытый вопрос §{osec}, п. {number}", f"Open question §{osec}, item {number}"))
        claims.append(f'<div class="claim" id="c-{re.sub(r"[:.]", "-", c["label"])}"><p><b>{head}</b> '
                      f'<span lang="{cl}">{claim_mark(c["label"], html.escape(c["title"] or ""))}</span> '
                      f'{tag(CLAIM_STATUS[c0["status"]], lang)}</p><div class="st" lang="{cl}">{registry_md(c["statement"])}{note(cn)}</div></div>')
    P("definitions.html", t("Определения и основные утверждения", "Definitions and main statements"), t("""
<p>Термины и утверждения статьи, как они записаны в реестре открытого проекта <a href="https://math.kaiku.tech/board/D5">D5</a> нашего трекера на момент сборки сайта;
у каждого есть постоянный тег (<a href="https://math.kaiku.tech/wiki/D5?page=911">список тегов</a>). Реестр ведётся по-английски;
здесь&nbsp;— его русские переводы (<a href="../definitions.html" hreflang="en">английская страница</a>&nbsp;— с оригиналами). Каждый текст
был сверен со статьёй (<a href="paper.html">версия на этом сайте</a>), когда его добавляли в реестр; при сборке проверяется,
что номера утверждений совпадают с номерами в статье. Подчёркнутое слово открывает (при наведении или нажатии) облако с текущей
записью реестра, тоже по-русски; так же размечены слова на других страницах сайта. Номер утверждения открывает статью на нём.</p>""", """
<p>Terms and statements of the paper as they are written in the register of the public project <a href="https://math.kaiku.tech/board/D5">D5</a> of our tracker when the site was
built; each has a permanent tag (<a href="https://math.kaiku.tech/wiki/D5?page=911">the list of tags</a>). Each text was checked against the paper (<a href="paper.html">the version on this site</a>) when it was added to the registry; the
build checks that the numbers of the statements are those of the paper. The registry is kept in English; the
<a href="ru/definitions.html" hreflang="ru">Russian page</a> shows its Russian translations. An underlined word opens (on hover or tap) a
cloud with the current registry entry; the number of a statement opens the paper at it.</p>""")
      + scene(lang)
      + t("<h2 id=\"terms\">Определения</h2>", "<h2 id=\"terms\">Definitions</h2>") + f'<dl class="terms">{defs}</dl>'
      + t("<h2 id=\"claims\">Основные утверждения и открытые вопросы</h2>", "<h2 id=\"claims\">Main statements and open questions</h2>")
      + t("<p>Статус: <span class=\"tag p\">на бумаге</span>&nbsp;— доказано, <span class=\"tag c\">компьютер</span>&nbsp;— с помощью компьютера, "
          "<span class=\"tag o\">открыто</span>&nbsp;— вопрос открыт, <span class=\"tag l\">Lean</span>&nbsp;— формально проверено; подробнее о том, что формально проверено в Lean&nbsp;— на странице <a href=\"blueprint.html\">Blueprint</a>.</p>",
          "<p>Status: <span class=\"tag p\">paper</span>: proved; <span class=\"tag c\">computer</span>: computer-assisted; "
          "<span class=\"tag o\">open</span>: an open question; <span class=\"tag l\">Lean</span>: formally verified; more on what is formally verified in Lean is on the <a href=\"blueprint.html\">Blueprint</a> page.</p>")
      + "".join(claims))

    # ---------- blueprint ----------
    stmts, _ = blueprint.statements((PAPER / f"{PDF['en']}.tex").read_text())
    bst = blueprint.statuses(BP, stmts)

    def bp_name(x, link=True):
        n = BP["nodes"][x]
        if blueprint.outside(x):
            name = t(n["title_ru"], n["title"])
            return f'<a href="#b-{re.sub(r"[:.]", "-", x)}">{name}</a>' if link else name
        return paper_link(x, lang) if link else paper_text(x, lang)

    def bp_status(x):
        st, n = bst[x], BP["nodes"][x]
        given = ", ".join(f'<a href="#b-{re.sub(r"[:.]", "-", y)}">{bp_name(y, False)}</a>' for y in st["given"])
        words = {"lean": ("l", t("Lean", "Lean")),
                 "lean-given": ("l", t(f"Lean при условии: {given}", f"Lean, given {given}")),
                 "lean-statement": ("l", t("Lean: часть", "Lean: part") if n["computer"]
                                    else t("Lean: формулировка", "Lean: statement")),
                 "computer": ("c", t("компьютер", "computer")),
                 "paper": ("p", t("на бумаге", "paper")),
                 "open": ("o", t("открыто", "open"))}[st["status"]]
        extra = t(" + компьютер", " + computer") if n["computer"] and st["status"].startswith("lean") else ""
        return f'<span class="tag {words[0]}">{words[1]}{extra}</span>'

    order = ([x for x in stmts if x in BP["nodes"]] + [x for x in BP["nodes"] if x.startswith("ext:")]
             + [x for x in BP["nodes"] if x.startswith("own:")])
    def bp_kind(x):
        """The kind of statement: the environment of the paper (blueprint.statements), or "ext" / "own"
        for a node outside the paper."""
        return x.split(":")[0] if blueprint.outside(x) else stmts[x]["env"]

    def bp_filters(kinds, sts):
        """The filter bar above the table (MATH-316): one group of toggle buttons per facet, each with the
        number of rows it would show; JS (BP_FILTER_JS) hides rows and keeps the choice in the URL hash
        (#type=theorem,lemma&status=lean). Without JS the bar is hidden and the table is whole."""
        facets = (("type", t("Тип", "Type"), kinds,
                   {"theorem": t("теорема", "theorem"), "proposition": t("предложение", "proposition"),
                    "lemma": t("лемма", "lemma"), "corollary": t("следствие", "corollary"),
                    "question": t("вопрос", "question"), blueprint.OPENQ: t("открытый вопрос", "open question"),
                    "remark": t("замечание", "remark"),
                    "ext": t("литература", "literature"), "own": t("вне статьи", "not in the paper")}),
                  ("status", t("Статус", "Status"), sts,
                   {"lean": t("Lean", "Lean"), "lean-given": t("Lean при условии", "Lean, given"),
                    "lean-statement": t("Lean: формулировка или часть", "Lean: statement or part"),
                    "computer": t("компьютер", "computer"), "paper": t("на бумаге", "paper"),
                    "open": t("открыто", "open")}))
        out = ""
        for key, label, vals, names in facets:
            unknown = set(vals) - set(names)
            if unknown:
                sys.exit(f"blueprint.html: no filter name for {key} {sorted(unknown)}")
            chips = "".join(f'<button type="button" data-v="{v}" aria-pressed="false">{names[v]}'
                            f' <span class="n">{vals.count(v)}</span></button>'
                            for v in names if v in vals)
            out += (f'<div class="fg" role="group" aria-labelledby="bpf-{key}" data-f="{key}">'
                    f'<span class="fl" id="bpf-{key}">{label}</span>{chips}</div>')
        return (f'<div class="bpf" id="bpf" data-of="{t("из", "of")}">{out}<div class="fs">'
                f'<button type="button" class="all" disabled>{t("Показать все", "Show all")}</button>'
                f'<span role="status" aria-live="polite"></span></div></div>')

    brows, bids, battrs = [], [], []
    for x in order:
        n = BP["nodes"][x]
        what = bp_name(x) + (f"<br>{n['statement']}" if blueprint.outside(x) else
                             (f" <span class=\"muted\">({tex_inline(PAPERS[lang]['titles'].get(x, ''))})</span>"
                              if PAPERS[lang]["titles"].get(x) and "Computer" not in stmts[x]["title"]
                              and "cite" not in stmts[x]["title"] else ""))
        lean = ", ".join(lean_link(name, f"<code>{name.removeprefix('GroupDimension.')}</code>") for name in n["lean"])
        uses = ", ".join(bp_name(y) for y in bst[x]["uses"])
        brows.append(((what, "l"), bp_status(x), (lean + (f'<br><span class="muted">{expand_refs(html.escape(t(n["note_ru"], n["note"])), lang)}</span>'
                       if n["note"] else ""), "l"),
                      (uses, "l")))
        bids.append("b-" + re.sub(r"[:.]", "-", x))
        battrs.append(f'data-type="{bp_kind(x)}" data-status="{bst[x]["status"]}"')
    filters = bp_filters([bp_kind(x) for x in order], [bst[x]["status"] for x in order])
    counts = {}
    for x in order:
        counts[bst[x]["status"]] = counts.get(bst[x]["status"], 0) + 1
    paper_nodes = sum(1 for x in order if not blueprint.outside(x))
    full = sum(1 for x in order if not blueprint.outside(x) and bst[x]["status"] == "lean")
    given = sum(1 for x in order if not blueprint.outside(x) and bst[x]["status"] == "lean-given")
    graph = (t('<p><a href="blueprint/dep_graph_document.html"><b>Граф зависимостей</b></a> и <a href="blueprint/index.html">blueprint</a> '
               '(leanblueprint, по-английски: формулировки из статьи, декларации Lean, что использует доказательство).</p>',
               '<p><a href="blueprint/dep_graph_document.html"><b>Dependency graph</b></a> and the <a href="blueprint/index.html">blueprint</a> '
               '(leanblueprint: the statements of the paper, their Lean declarations, what each proof uses).</p>')
             if BLUEPRINT else "")
    P("blueprint.html", t("Blueprint: статья и Lean", "Blueprint: the paper and Lean"), t(f"""
<p>Каждое утверждение черновика с меткой&nbsp;— с его статусом, декларациями Lean пакета
<a href="https://github.com/ispacex/group-dimension">group-dimension</a> (коммит, на который указывает <code>groups/</code>),
и утверждениями, на которые опирается доказательство. Из {paper_nodes} утверждений статьи {full} доказаны в Lean
целиком, вместе со всем, на что опираются, ещё {given}&nbsp;— в Lean при утверждениях, которых там нет
(они названы). В конце&nbsp;— результаты литературы, которые формализация тоже доказывает, и результаты
вне статьи, доказанные в Lean.
Таблица строится из того же файла <code>site/blueprint.toml</code>, что и <a href="results.html">результаты</a>;
сборка проверяет его по статье, а CI&nbsp;— что каждая декларация есть в Lean.</p>""", f"""
<p>Every labelled statement of the draft with its status, the Lean declarations of
<a href="https://github.com/ispacex/group-dimension">group-dimension</a> (at the commit <code>groups/</code> points to) that state or
prove it, and the statements its proof uses. Of the {paper_nodes} statements of the paper, {full} are proved in Lean together
with everything they rest on, and {given} more in Lean from statements that are not (named in the status). At the end,
results of the literature that the formalization proves too, and results not in the paper that it proves. The table is built from the same file,
<code>site/blueprint.toml</code>, as the <a href="results.html">results</a>; the build checks it against the paper, and CI that
every declaration exists in Lean.</p>""") + graph
      + filters
      + table([(t("Утверждение", "Statement"), "l"), t("Статус", "Status"), (t("Lean", "Lean"), "l"), (t("Использует", "Uses"), "l")],
              brows, bids, battrs, "bpt")
      + BP_FILTER_JS.replace("__NONE__", t("Ни одно утверждение не подходит.", "No statement matches."))
                    .replace("__SHOWN__", t("Показано", "Shown")))

    # ---------- computations ----------
    body = t("""
<p>Каждый перебор устроен как воронка: от всех групп (или родителей в дереве $p$-групп) к немногим кандидатам,
которым считается $D_5$. Шкала логарифмическая. На последней ступени каждой воронки&nbsp;— ноль.</p>""", """
<p>Each search is a funnel: from all groups (or parents in the $p$-group tree) down to a few candidates whose $D_5$
is computed. The scale is logarithmic. The last step of every funnel is zero.</p>""")
    for fid, ru, en, steps, where in FUNNELS:
        body += f'<h2 id="{fid}">{t(ru, en)}</h2>' + funnel(steps, lang) + f"<p><small>{ref(where, lang)}</small></p>"
    rrows = []
    for r in RUNS:
        code = gh(r[7], f"<code>{r[7]}</code>") if r[7] else ""
        rrows.append(((r[li], "l"), (num(r[2], lang), "r"), (r[3 + li], "l"), (r[5 + li], "l"), (code, "l")))
    body += t('<h2 id="runs">Все прогоны</h2>', '<h2 id="runs">All runs</h2>') + table(
        [(t("Что", "What"), "l"), (t("Групп", "Groups"), "r"), (t("Итог", "Result"), "l"), (t("Время", "Time"), "l"),
         (t("Код", "Code"), "l")], rrows) + t("""
<p><small>Метод: для конечной $G$ решётка $\\Delta^n$ строится в форме Хауэлла над $\\mathbb Z/p^E$; невхождение $g-1\\notin\\Delta^n+p^E\\Delta$
доказывает $g\\notin D_n$, вхождение подтверждается сертификатом $p^{E-1}\\Delta\\subseteq\\Delta^n+p^E\\Delta$. Для больших групп&nbsp;—
усечённая алгебра Магнуса $\\mathbb Z[G]/\\Delta^n\\cong T_{\\lt n}(\\mathbb Z^k)/I_n$ по копредставлению на $k$ порождающих.
Проверки: два независимых метода, PARI/GP, известные значения.</small></p>""", """
<p><small>Method: for finite $G$ the lattice $\\Delta^n$ is computed in Howell form over $\\mathbb Z/p^E$; non-membership $g-1\\notin\\Delta^n+p^E\\Delta$
proves $g\\notin D_n$, membership is confirmed by the certificate $p^{E-1}\\Delta\\subseteq\\Delta^n+p^E\\Delta$. For large groups:
the truncated Magnus algebra $\\mathbb Z[G]/\\Delta^n\\cong T_{\\lt n}(\\mathbb Z^k)/I_n$ of a presentation on $k$ generators.
Checks: two independent methods, PARI/GP, known values.</small></p>""")
    P("computations.html", t("Вычисления", "Computations"), body)

    # ---------- fast kernel ----------
    body, side = kernel_doc(lang)
    P("kernel.html", t("Быстрое ядро для $D_n$: профиль, вариант A, вариант B",
                       "A fast kernel for $D_n$: profile, variant A, variant B"), body, side=side)

    # ---------- timeline ----------
    items = "".join(f'<li id="d{d}"><span class="d">{fmt_date(d)[lang]}</span><ul>' + "".join(f"<li>{x[li]}</li>" for x in xs)
                    + "</ul></li>" for d, xs in reversed(TIMELINE))
    P("timeline.html", t("Хронология", "Timeline"), t("<p>Что и когда сделано, от последнего к первому.</p>",
                                                       "<p>What was done and when, latest first.</p>")
      + f'<ol class="tl">{items}</ol>')

    # ---------- open questions ----------
    def ODEF(label):
        return f'<a href="definitions.html#c-{re.sub(r"[:.]", "-", label)}">{t("Формулировка из реестра", "As in the registry")}</a>'
    def OITEM(x):
        return (f'<li id="{x[0]}"><p>{x[1 + li]} '
                + (f'{claim_mark(OPEN_CLAIM[x[0]], ODEF(OPEN_CLAIM[x[0]]))}. ' if x[0] in OPEN_CLAIM else "")
                + f'<a href="{TASK_URL}{x[3]}">{t("Трекер", "Tracker")}: {x[3]}</a></p></li>')
    P("open.html", t("Открытые вопросы", "Open questions"), t("""
<p>Что осталось, по убыванию важности. Задача 20.84 решена (Max Marchenko); вопросы, на которые, по-видимому, ответила
работа A. Tursunbaev, помечены, но мы её не проверяли. Решённые и потерявшие смысл вопросы&nbsp;— в конце страницы.</p>""", """
<p>What is left, most important first. Problem 20.84 is solved (Max Marchenko); the questions that the work of
A. Tursunbaev probably answers are marked, but we have not checked it. Solved and moot questions are at the end of the page.</p>""")
      + "<ol>" + "".join(OITEM(x) for x in OPEN if x[4] != "closed") + "</ol>"
      + t("<h2>Решено или потеряло смысл</h2>", "<h2>Solved or moot</h2>")
      + "<ul>" + "".join(OITEM(x) for x in OPEN if x[4] == "closed") + "</ul>")

    # ---------- Kourovka & AI (MATH-526) ----------
    P("kourovka.html", *kourovka_page(lang))

    # ---------- AI in the project (MATH-836) ----------
    P("ai.html", t("ИИ в проекте: как мы используем модели", "AI in the project: how we use models"), t("""
<p>Мы применяем языковые модели (Claude, Kimi, GLM, Mistral) на трёх этапах: поиск доказательств
и сведений, формализация в Lean&nbsp;4 и написание вычислительного кода. Ни одно утверждение не попадает
в статью или на сайт со слов модели: каждый результат имеет явный статус (<i>на бумаге</i>,
<i>компьютер</i>, <i>Lean</i> или <i>известно</i>, см. <a href="results.html">результаты</a>),
проходит независимую враждебную рецензию по списку&nbsp;703 (отдельный агент без доступа к ходу
рассуждений автора) и машинные проверки с отрицательными контролями. Ошибки моделей тоже
записываем — они такая же часть картины, как и верные догадки.</p>
<h2>Что доказал и формализовал Kimi K3.1 Pro</h2>
<ul>
<li><b>Мономная оценка M′ при трёх образующих — теорема [[thm:g4three|#]] (на бумаге, MATH-474, 15.12.2026).</b>
Kimi K3.1 Pro (в <a href="https://os.openmathmodel.org/app/">Open Math OS</a>, effort&nbsp;max) предложил
и доказал общий случай без разбора на подслучаи: если $\\gamma_4(Q)\\cong C_{3^k}$, $k\\ge3$, и $Q$ имеет
не более трёх образующих, каждый моном остатка $\\mathcal R$ обращается в ноль отдельно — для всех $c$,
$A$ и вложенных пар решёток $L_0\\supseteq L_{\\rm top}$. Идея: 88 тождеств аннулирования раскрываются в
мономы с коэффициентами $3^{\\varepsilon}\\cdot\\text{единица}$ ($\\varepsilon\\in\\{0,\\alpha,\\beta,\\alpha+\\beta\\}$);
в тождестве не может быть ровно одного «низкого» монома (вес $&lt;n$); замыкание даёт 37 высоких мономов
только на условиях (B) и (D₁), а оставшиеся 5 мономов закрываются разбором случаев на 13 тождествах,
построенных на (D₂). Доказательство проверено построчно Claude Opus&nbsp;5.5 и независимо рецензией&nbsp;703
(агент <code>kimi-code</code>), который поймал сдвиг индексов $sc_0/rc_0$ в леммах&nbsp;4–5 черновика до
слияния (mikh#115). Таблица векторов и форм сверена
с <code>diag467.Model</code> на 1&nbsp;022 типах разреза, а переборы пунктов (3) и (5) теоремы
[[thm:g4small|##]] (до $49\\,088\\,272$ проверок) остались независимыми вычислительными проверками.
Из этой теоремы вытекает следствие [[cor:g4three|#]] (с помощью компьютера): $D_5=\\gamma_5$, если
$G/\\gamma_2$ — конечная $3$-группа не более чем на трёх образующих.</li>
<li><b>Следствия M′ — леммы Q и H (MATH-474).</b> Лемма Q ($q_{02}\\equiv0\\Rightarrow\\mathcal R'=0$
по восьми тождествам) подтверждена рецензией. В лемме H (гомоциклические $Q_{ab}$, любое $s$)
рецензия&nbsp;703 нашла пробел: шаг «ходы порождают подгруппу Ивахори» неверен при $d(0)&lt;d(1)$ и
$0\\notin A$; для собственно гомоциклического случая $d(0)=\\dots=d(s)$ все ходы $E_{ij}(1)$ законны,
и рассуждение верно. В статью лемма H пока не внесена.</li>
<li><b>Формализация $D_5(Q)=1$ при $Q/\\gamma_2\\cong C_3\\times C_9\\times C_9$ в Lean&nbsp;4
(<a href="blueprint.html#b-own-ab399">own:ab399</a>, <a href="https://github.com/ispacex/group-dimension/pull/48">group-dimension#48</a>,
MATH-448, 12.11.2026).</b> Агент Kimi K3.1 Pro в VM Open Math OS (с <code>lean-lsp-mcp</code> и сборками
на <code>kimmy</code>) написал <code>Star.row_exact</code> и <code>Star.two_smul_gen_eq</code> (~6 мин,
5 сборок), <code>Ab399.lean</code> с леммой о $3$-кручении <code>omega_three</code> (~1 ч, ~40 сборок),
конечную теорему <code>Ab399Finite.lean</code> (~25 мин, 20 сборок) и пару <code>Star.v_exact</code> +
<code>Star.w_exact</code> (~1 ч 45 мин, 82 сборки). GLM&nbsp;5.3 за ~3 ч (48 сборок) доказала лишь
вспомогательные леммы; Leanstral&nbsp;1.5.1 от Mistral в изолированном цикле «ответ → сборка» (до 8 попыток,
без доступа к репозиторию — условия неравные) не решил ни одной из трёх лемм. Каждый ответ модели
собирался на <code>kimmy</code>; аудит <code>#print axioms</code> даёт только
<code>[propext, Classical.choice, Quot.sound]</code>; рецензия&nbsp;703 одобрила PR.</li>
<li><b>Более ранние сведения и проверки (ноябрь 2026).</b> В MATH-475 Kimi предложил оценку числа индексов
неразложимых блоков ($\\le3$ для $2A\\times1N$ и $1A\\times2N$) — она доказана на бумаге и подтверждена
перебором $377/377$ орбит, хотя явный каталог Кими содержал ошибку двойственной ориентации, пойманную
при проверке. В MATH-40 Kimi независимо доказал правило Тахары на поддеревьях (Q1–Q2) и предложил критерий
для $V_{ab}\\cong(\\mathbb Z/2)^4$. Были и отрицательные результаты: в MATH-42/MATH-520 квадратичная и
кубическая схемы Kimi для колец Ли вырождались уже в $L$.</li>
</ul>
<p>Как ИИ-агенты (в том числе Kimi Code) пишут и проверяют наш вычислительный инструментарий — на странице
<a href="https://ispacex.github.io/math/tools/wlr/">wlr: building an open Wolfram Language kernel with AI agents and Kimi</a>.
Сводка решений задач Коуровской тетради людьми и с ИИ — на странице
<a href="kourovka.html">«Коуровская тетрадь»</a>.</p>
""", """
<p>We use language models (Claude, Kimi, GLM, Mistral) at three stages: finding proofs and reductions,
formalizing in Lean&nbsp;4, and writing computation code. No statement enters the paper or this site on a
model's word: every result carries an explicit status (<i>paper</i>, <i>computer</i>, <i>Lean</i>, or
<i>known</i>; see <a href="results.html">Results</a>), passes an independent adversarial review
(checklist&nbsp;703, run by a separate agent without access to the author's reasoning) and machine checks
with negative controls. We record the models' mistakes too — they are as much a part of the picture as
the successful guesses.</p>
<h2>What Kimi K3.1 Pro proved and formalized</h2>
<ul>
<li><b>The monomial bound M′ for three generators — Theorem [[thm:g4three|#]] (on paper, MATH-474, 15 Dec 2026).</b>
Kimi K3.1 Pro (in <a href="https://os.openmathmodel.org/app/">Open Math OS</a>, reasoning effort&nbsp;max)
proposed and proved the general case without a case split: if $\\gamma_4(Q)\\cong C_{3^k}$, $k\\ge3$, and $Q$
has at most three generators, every monomial of the remainder $\\mathcal R$ vanishes separately — for all $c$,
$A$ and nested pairs of lattices $L_0\\supseteq L_{\\rm top}$. The idea: expand the 88 annihilation identities
into monomials whose coefficients are $3^{\\varepsilon}\\cdot\\text{unit}$
($\\varepsilon\\in\\{0,\\alpha,\\beta,\\alpha+\\beta\\}$); no identity can have a single “low” monomial
(weight $&lt;n$); closure yields 37 high monomials using only (B) and (D₁), and the remaining 5 monomials
are settled by a case analysis on 13 identities built on (D₂). The proof was checked line by line by
Claude Opus&nbsp;5.5 and independently by review&nbsp;703 (a <code>kimi-code</code> agent), which caught a
shift of the $sc_0/rc_0$ indices in Lemmas&nbsp;4–5 of the draft before merge
(mikh#115). The vector/form table was checked against
<code>diag467.Model</code> on 1,022 cut types, and the enumerations of Theorem [[thm:g4small|##]](3) and (5)
(up to $49{,}088{,}272$ checks) remain as independent computational checks. This gives
Corollary [[cor:g4three|#]] (computer-assisted): $D_5=\\gamma_5$ whenever $G/\\gamma_2$ is a finite $3$-group
on at most three generators.</li>
<li><b>Companion lemmas Q and H (MATH-474).</b> Lemma&nbsp;Q ($q_{02}\\equiv0\\Rightarrow\\mathcal R'=0$ from
eight identities) was confirmed by review. In Lemma&nbsp;H (homocyclic $Q_{ab}$, any $s$), review&nbsp;703
found a gap: the step “the moves generate the Iwahori subgroup” fails when $d(0)&lt;d(1)$ and $0\\notin A$;
in the genuinely homocyclic case $d(0)=\\dots=d(s)$ all moves $E_{ij}(1)$ are legal and the argument holds.
Lemma&nbsp;H has not been added to the paper yet.</li>
<li><b>Lean&nbsp;4 formalization of $D_5(Q)=1$ for $Q/\\gamma_2\\cong C_3\\times C_9\\times C_9$
(<a href="blueprint.html#b-own-ab399">own:ab399</a>, <a href="https://github.com/ispacex/group-dimension/pull/48">group-dimension#48</a>,
MATH-448, 12 Nov 2026).</b> A Kimi K3.1 Pro agent in an Open Math OS VM (with <code>lean-lsp-mcp</code> and
builds on <code>kimmy</code>) wrote <code>Star.row_exact</code> and <code>Star.two_smul_gen_eq</code>
(~6 min, 5 builds), <code>Ab399.lean</code> with the $3$-torsion lemma <code>omega_three</code> (~1 h,
~40 builds), the finite theorem <code>Ab399Finite.lean</code> (~25 min, 20 builds), and
<code>Star.v_exact</code> + <code>Star.w_exact</code> (~1 h 45 min, 82 builds). GLM&nbsp;5.3 proved only
auxiliary lemmas in ~3 h (48 builds); Mistral's Leanstral&nbsp;1.5.1 in an isolated answer–build loop
(8 attempts, no repository access — unequal conditions) solved 0 of 3 lemmas. Every model answer was
compiled on <code>kimmy</code>; the <code>#print axioms</code> audit reports only
<code>[propext, Classical.choice, Quot.sound]</code>; review&nbsp;703 approved the PR.</li>
<li><b>Earlier reductions and checks (November 2026).</b> In MATH-475 Kimi proposed the bound on the number
of indices of indecomposable blocks ($\\le3$ for $2A\\times1N$ and $1A\\times2N$) — proved on paper and
confirmed by $377/377$ orbit computations, while an explicit catalogue of Kimi's contained a dual-orientation
error caught by our check. In MATH-40 Kimi independently proved Tahara's rule on subtrees (Q1–Q2) and
proposed a criterion for $V_{ab}\\cong(\\mathbb Z/2)^4$. There were negative results too: in MATH-42/MATH-520
Kimi's quadratic and cubic Lie-ring schemes degenerated already in $L$.</li>
</ul>
<p>How AI agents (including Kimi Code) write and verify our computational tools is described on
<a href="https://ispacex.github.io/math/tools/wlr/">wlr: building an open Wolfram Language kernel with AI agents and Kimi</a>.
Our tracker of Kourovka Notebook problems solved by people and with AI is on the
<a href="kourovka.html">Kourovka Notebook</a> page.</p>"""))

    # ---------- paper ----------
    # The contents from the .aux of the build: every entry has an anchor here and opens the viewer at
    # its destination; under each section, the numbered statements of it, each with the anchor of its
    # label (paper.html#thm:small).
    abstract = paper[lang]
    P_ = PAPERS[lang]
    if [e[1] for e in P_["toc"] if e[0] == "section"] != [e[1] for e in PAPERS["en" if lang == "ru" else "ru"]["toc"] if e[0] == "section"]:
        sys.exit("the two drafts have different sections")
    pp = t("с.", "p.")

    def statements(sec):
        labs = [lb for lb, (n, _) in P_["labels"].items() if re.split(r"[:.]", lb)[0] not in ("sec", "section", "app")
                and n.split(".")[0] == sec]
        # appendix statements are numbered A.1, B.2: letters sort after the section numbers
        labs.sort(key=lambda lb: [(0, int(x)) if x.isdigit() else (1, x) for x in P_["labels"][lb][0].split(".")])
        out = []
        for lb in labs:
            ttl = P_["titles"].get(lb, "")
            if ttl.startswith("{") and braced(ttl, 0)[1] == len(ttl):
                ttl = ttl[1:-1]
            ttl = "" if not ttl or ttl.startswith("\\textbf{[") else f' <span class="muted">({tex_inline(ttl)})</span>'
            out.append(f'<span id="{lb}">{paper_link(lb, lang)}{ttl}</span>')
        return f'<div class="stm">{" · ".join(out)}</div>' if out else ""

    items, sub, k = [], [], 0
    for level, number, title, pg, dest in P_["toc"] + [("end", "", "", 0, "")]:
        if level != "subsection" and sub:
            items[-1] = items[-1].replace("</li>", "<ul>" + "".join(sub) + "</ul></li>")
            sub = []
        if level == "end":
            break
        entry = (f'<a href="{paper_href(dest)}">{tex_inline(title)}</a> <small>{pp}&nbsp;{pg}</small>')
        if level == "section":
            sid = dest if ":" in dest else (f"sec-{number}" if number else "references")
            k = number
            items.append(f'<li id="{sid}"{"" if number else " class=nonum"}>{(number + ". ") if number else ""}{entry}'
                         f'{statements(number) if number else ""}</li>')
        else:
            sub.append(f'<li id="sec-{k}-{len(sub) + 1}">{entry}</li>')
    # Two versions, when PAPER has the preprint: it first, then the notebook, the rest of this page.
    versions = ""
    if PREPRINT in pdfs:
        arxiv = f', <a href="https://arxiv.org/abs/{ARXIV_ID}">arXiv:{ARXIV_ID}</a>' if ARXIV_ID else ""
        pre = "" if lang == "en" else "../"
        versions = t(f"""
<div class="box"><p>Статья есть в двух версиях: препринт и лабораторный журнал со всеми подробностями.</p>
<ul>
<li><b>Препринт (сжатый текст)</b>: <a href="preprint-viewer.html">читать</a> ({pdfs[PREPRINT]} с., по-английски),
<a href="{pre}paper/{PREPRINT}.pdf">PDF</a>{arxiv}.</li>
<li><b>Лабораторный журнал (все подробности)</b>: черновик ниже, по-русски и по-английски.</li>
</ul>
<p><small>Препринт&nbsp;— сжатый текст статьи: результаты и доказательства. Журнал добавляет статус каждого утверждения,
ссылки на задачи трекера (D5-N) и то, как сделано каждое вычисление; на него, а не на препринт, ведут все ссылки на номера утверждений на этом сайте
(в препринте нумерация может быть другой).</small></p></div>""", f"""
<div class="box"><p>The paper comes in two versions: the preprint, and the lab notebook with all the details.</p>
<ul>
<li><b>Preprint (concise text)</b>: <a href="preprint-viewer.html">read it</a> ({pdfs[PREPRINT]} pp., English),
<a href="{pre}paper/{PREPRINT}.pdf">PDF</a>{arxiv}.</li>
<li><b>Lab notebook (full details)</b>: the draft below, in English and Russian.</li>
</ul>
<p><small>The preprint is the paper proper: the results and their proofs. The notebook adds the status of every statement,
links to the tracker (D5-N) and how each computation was made; every link to a statement number on this site goes to the
notebook, not to the preprint (whose numbering may differ).</small></p></div>""") + t(
            "<h2>Лабораторный журнал</h2>", "<h2>Lab notebook</h2>")
    ARCHIVED = t("""<div class="box"><p><b>В архиве, не актуальна (16 декабря 2026 г.).</b> Задача&nbsp;20.84 решена: ответ «да».
Решение нашёл Max Marchenko, с полной формализацией в Lean&nbsp;4 (<a href="https://github.com/madoka-wizard/fifth-dimension-subgroup">github.com/madoka-wizard/fifth-dimension-subgroup</a>);
другое доказательство, как следствие классификации факторов размерных подгрупп,&nbsp;— A. Tursunbaev, <a href="https://arxiv.org/abs/2612.21283">arXiv:2612.21283</a>.
Эта статья сохранена как запись наших частичных результатов, полученных до решения; она больше не обновляется, и слова о том,
что задача открыта, устарели. Новые результаты идут в новую статью (на <a href="index.html">главной</a>); что сейчас в работе&nbsp;— на странице <a href="open.html">«Открытые вопросы»</a>.</p></div>""",
                 """<div class="box"><p><b>Archived, no longer current (16 December 2026).</b> Problem&nbsp;20.84 is solved: the answer is yes.
The solution was found by Max Marchenko, with a full Lean&nbsp;4 formalization (<a href="https://github.com/madoka-wizard/fifth-dimension-subgroup">github.com/madoka-wizard/fifth-dimension-subgroup</a>);
another proof, as a corollary of a classification of dimension quotients, is due to A. Tursunbaev, <a href="https://arxiv.org/abs/2612.21283">arXiv:2612.21283</a>.
This paper is kept as a record of our partial results obtained before the solution; it is no longer updated, and its statements
that the problem is open are out of date. New results go into a new paper (on the <a href="index.html">home page</a>); work in progress is on the <a href="open.html">Open questions</a> page.</p></div>""")
    P("paper.html", t("Черновик статьи (архив)", "Paper draft (archived)"), ARCHIVED + versions + t(f"""
<p>Версия от {pdate['ru']}. Читать: <a href="viewer.html"><b>по-русски</b></a> ({pdfs.get('d5-ru')} с.),
<a href="../viewer.html" hreflang="en"><b>по-английски</b></a> ({pdfs.get('d5')} с.); скачать PDF: <a href="paper/d5-ru.pdf">RU</a>,
<a href="paper/d5.pdf">EN</a>. Какие результаты получены с помощью компьютера, а какие формально проверены в Lean, сказано во введении
(абзац «Соглашения о доказательствах») и в самих доказательствах.</p>
<p><small>На любое место статьи можно сослаться: <code>viewer.html#nameddest=thm:small</code> открывает теорему с меткой
<code>thm:small</code>, <code>viewer.html#page=6</code>&nbsp;— страницу; метки&nbsp;— в содержании ниже (у каждого пункта есть и якорь
на этой странице). То же работает с самим PDF: <code>paper/d5-ru.pdf#nameddest=thm:small</code>.</small></p>""", f"""
<p>Version of {pdate['en']}. Read it: <a href="viewer.html"><b>in English</b></a> ({pdfs.get('d5')} pp.),
<a href="ru/viewer.html" hreflang="ru"><b>in Russian</b></a> ({pdfs.get('d5-ru')} pp.); download the PDF: <a href="paper/d5.pdf">EN</a>,
<a href="paper/d5-ru.pdf">RU</a>. Which results are computer-assisted and which are formally verified in Lean is stated in the introduction
(paragraph “Conventions on proofs”) and in the proofs themselves.</p>
<p><small>Any place of the paper can be linked to: <code>viewer.html#nameddest=thm:small</code> opens the theorem labelled
<code>thm:small</code>, <code>viewer.html#page=6</code> a page; the labels are in the contents below (each entry also has an anchor
on this page). The same works with the PDF itself: <code>paper/d5.pdf#nameddest=thm:small</code>.</small></p>""") + t("<h2>Аннотация</h2>", "<h2>Abstract</h2>")
      + f"<p>{abstract}</p>" + t("<h2>Содержание</h2>", "<h2>Contents</h2>")
      + f'<ol class="toc">{"".join(items)}</ol>')

    # ---------- search ----------
    P("search.html", t("Поиск по сайту", "Site search"), t("""
<p><input type="search" id="q" placeholder="например: 3^9, Тахара, ранг 5, ANUPQ" autocomplete="off" spellcheck="false"
 style="padding:.45em .6em;width:100%;max-width:32em;font-size:1em"></p>
<p id="status"></p>
<ul id="results" style="list-style:none;padding:0"></ul>
<p><small>Ищет по тексту всех страниц, включая строки таблиц. Несколько слов — найдутся места, где есть все они.
Поиск — движок сайта <a href="https://ispacex.github.io/search/">ispacex.github.io</a>; ⌘K / Ctrl-K на любой странице открывает переход по разделам.</small></p>
""", """
<p><input type="search" id="q" placeholder="for example: 3^9, Tahara, rank 5, ANUPQ" autocomplete="off" spellcheck="false"
 style="padding:.45em .6em;width:100%;max-width:32em;font-size:1em"></p>
<p id="status"></p>
<ul id="results" style="list-style:none;padding:0"></ul>
<p><small>Searches the text of every page, table rows included. Several words find the places that contain all of them.
This page searches the English pages; <a href="ru/search.html" hreflang="ru">the Russian search</a> searches the Russian ones.
The search is the engine of <a href="https://ispacex.github.io/en/search/">ispacex.github.io</a>; ⌘K / Ctrl-K on any page opens the jump to a section.</small></p>
""") + f"""<style>#results li{{margin:0 0 1.1em}} #results .where{{font-size:.85em;color:var(--muted)}} #results mark{{background:rgba(255,200,80,.35);color:inherit}}</style>
<script src="/sitesearch/search.js"></script>
<script src="/sitesearch/symbols.js"></script>
<script>SiteSearch.mount({{input: 'q', status: 'status', results: 'results', sources: [{{ url: '{BASE}search-index.json' }}]}});</script>""")


if __name__ == "__main__":
    main()
