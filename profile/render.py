#!/usr/bin/env python3
"""Renders the animated SVG profile cards into profile/cards/.

Env: GITHUB_TOKEN (GraphQL data), STATIC=1 (render final frame, no animation).
Every card is sandbox-safe for GitHub: no JS, only <style> keyframes + SMIL,
fonts subset with fontTools and embedded as base64 WOFF.
"""
import base64, datetime as dt, io, json, math, os, random, re, sys, urllib.request
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
CARDS, FONTS = ROOT / "cards", ROOT / "fonts"
STATIC = os.environ.get("STATIC") == "1"
TODAY = dt.date.today()

# ───────────────────────── your details (edit here) ─────────────────────────
# Lines marked TODO are placeholders: replace them with your real values.
CFG = dict(
    username="krishTheCoderBoy",
    name="Krishnendu Dey",
    role="Software Engineer",
    roles=["Software Engineer", "Generative AI Builder", "Backend & Distributed Systems", "Open-Source Contributor"],  # TODO confirm
    location="Kolkata, West Bengal, India",
    college="B.Tech CSE · West Bengal University of Technology · 2021–2025",
    learning="Generative AI, agents & event-driven systems",  # TODO confirm
    status="building StockPilot",
    skills_note="Python · Java · JavaScript · GenAI",
    about=[  # (question, answer) pairs for the chat card
        ("Hey! Who are you?", "I'm Krishnendu, a software engineer at Mindteck in Kolkata."),
        ("What do you work with?", "Python, Java and JavaScript day to day, with Generative AI on the side."),
        ("What are you building right now?", "StockPilot, an inventory and procurement system that grows from monolith to microservices."),
        ("Anything you're learning?", "Generative AI, agents and event-driven systems."),  # TODO confirm
    ],
    projects=[  # TODO: edit descriptions / tech if they are not right
        dict(name="StockPilot", color="#FF8A3D", lang="Python", lang_color="#3776AB",
             desc="Smart inventory and procurement OS: FastAPI services, RabbitMQ events and a React dashboard.",
             tech=["python", "fastapi", "react", "postgresql"], url="https://github.com/krishTheCoderBoy/StockPilot"),
        dict(name="AI-Resume-Analyzer", color="#FF9EB1", lang="TypeScript", lang_color="#3178C6",
             desc="Scores a resume against a job description with AI and suggests concrete improvements.",
             tech=["typescript", "react", "tailwindcss", "nodedotjs"], url="https://github.com/krishTheCoderBoy/AI-Resume-Analyzer"),
        dict(name="AI-PDF-Chatbot", color="#8FD694", lang="Python", lang_color="#3776AB",
             desc="Chat with any PDF: retrieval-augmented answers grounded in the uploaded document.",
             tech=["python", "langchain", "huggingface", "fastapi"], url="https://github.com/krishTheCoderBoy/AI-PDF-Chatbot"),
        dict(name="Web-Crawler-Chat", color="#FFD45C", lang="JavaScript", lang_color="#F7DF1E",
             desc="Crawl a website, index its pages and chat with the content in a single app.",
             tech=["javascript", "nodedotjs", "express", "mongodb"], url="https://github.com/krishTheCoderBoy/Web-Crawler-Chat"),
    ],
    platforms=[  # TODO: replace counts with your real numbers
        dict(name="LeetCode", slug="leetcode", color="#FF8A3D", big="250+", label="problems solved", sub="contest rating 1500+", pct=.62),
    # dict(name="CodeChef", slug="codechef", color="#FF9EB1", big="3-star", label="rated coder", sub="rating 1600+", pct=.55),
        dict(name="GeeksforGeeks", slug="geeksforgeeks", color="#8FD694", big="300+", label="problems solved", sub="institute rank top 10", pct=.7),
        # dict(name="HackerRank", slug="hackerrank", color="#FFD45C", big="5-star", label="problem solving", sub="12+ badges", pct=.8),
    ],
    links=[  # TODO: fill in the real URLs (LinkedIn and GitHub are real)
        dict(name="GitHub", slug="github", url="https://github.com/krishTheCoderBoy"),
        dict(name="LinkedIn", slug="linkedin", url="https://www.linkedin.com/in/krishnendu-dey-7b9a9524a/"),
        dict(name="Email", slug="gmail", url="kd743452@gmail.com"),
        dict(name="LeetCode", slug="leetcode", url="https://leetcode.com/u/user9998Ve/"),
        # dict(name="CodeChef", slug="codechef", url="https://www.codechef.com/users/krishTheCoderBoy"),
        dict(name="GeeksforGeeks", slug="geeksforgeeks", url="https://www.geeksforgeeks.org/profile/kd743r0rx"),
        # dict(name="HackerRank", slug="hackerrank", url="https://www.hackerrank.com/profile/krishTheCoderBoy"),
    ],
        rings=[  # 3 rings of tools (names must exist in icons.json)
        ("LANGUAGES & WEB", "#FF8A3D", ["python", "openjdk", "javascript", "typescript", "scala", "html5", "tailwindcss", "react", "nodedotjs", "express"]),
        ("BACKEND & DATA", "#8FD694", ["fastapi", "flask", "springboot", "postgresql", "mysql", "mongodb", "redis", "apachekafka", "apachespark", "graphql"]),
        ("AGENTIC AI & DEVOPS", "#FFD45C", ["anthropic", "langchain", "huggingface", "pytorch", "pandas", "docker", "kubernetes", "git", "githubactions", "linux"]),
    ],
    orbit=["python", "openjdk", "javascript", "scala", "apachespark", "react", "docker", "anthropic"],
)

# ───────────────────────── palette ─────────────────────────
BG, BORDER, TEXT, MUTED = "#0F1012", "#26292E", "#F3EEE6", "#A29C94"
TANG, BUTTER, SAGE, BLUSH = "#FF8A3D", "#FFD45C", "#8FD694", "#FF9EB1"
HEAT = ["#1C1E22", "#2E4429", "#4C7A38", "#8FD694", "#FFD45C", "#FF8A3D"]
INK = "#1B1713"  # dark text on solid cards
LANG_COLORS = [TANG, BUTTER, SAGE, BLUSH, "#E8C9A0", "#C4B5A5"]


# ───────────────────────── helpers ─────────────────────────
def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def f2(x):
    return f"{x:.2f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x)


def clamp(v, a, b):
    return max(a, min(b, v))


def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb2hex(c):
    return "#%02X%02X%02X" % tuple(int(clamp(round(v), 0, 255)) for v in c)


def mix(a, b, t):
    A, B = hex2rgb(a), hex2rgb(b)
    return rgb2hex([A[i] + (B[i] - A[i]) * t for i in range(3)])


def lum(h):
    r, g, b = [v / 255 for v in hex2rgb(h)]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def brand_ink(h):
    """Brand colour darkened so very light brand colours stay readable on cream."""
    return mix(h, "#000000", 0.45) if lum(h) > 0.55 else h


def shade(h, k):
    return mix(h, "#000000", -k) if k < 0 else mix(h, "#FFFFFF", k)


def fmt_date(d, year=True):
    return f"{d.strftime('%b')} {d.day}" + (f", {d.year}" if year else "")


def fnum(n):
    return f"{int(n):,}"


# ───────────────────────── fonts ─────────────────────────
FACES = {  # key -> (file, css family, weight)
    "b5": ("bricolage-grotesque-latin-500-normal.woff", "BG", 500),
    "b7": ("bricolage-grotesque-latin-700-normal.woff", "BG", 700),
    "b8": ("bricolage-grotesque-latin-800-normal.woff", "BG", 800),
    "m": ("fragment-mono-latin-400-normal.woff", "FM", 400),
}


def _font_path(fname):
    p = FONTS / fname
    if not p.exists():  # fall back to the @fontsource packages on jsDelivr
        pkg = "bricolage-grotesque" if fname.startswith("bricolage") else "fragment-mono"
        FONTS.mkdir(exist_ok=True)
        urllib.request.urlretrieve(f"https://cdn.jsdelivr.net/npm/@fontsource/{pkg}@5/files/{fname}", p)
    return p


class Face:
    def __init__(self, key):
        fname, self.family, self.weight = FACES[key]
        self.path = _font_path(fname)
        self.font = TTFont(self.path)
        self.cmap = self.font.getBestCmap()
        self.hmtx = self.font["hmtx"]
        self.upm = self.font["head"].unitsPerEm

    def clean(self, s):
        return "".join(c if (ord(c) in self.cmap or c == " ") else "?" for c in s)

    def w(self, s, size):
        return sum(self.hmtx[self.cmap.get(ord(c), ".notdef")][0] for c in s) * size / self.upm

    def b64(self, chars):
        o = subset.Options()
        o.flavor = "woff"
        o.layout_features = ["kern", "liga", "calt"]
        o.notdef_outline = False
        o.name_IDs = []
        o.hinting = False
        f = TTFont(self.path)
        ss = subset.Subsetter(o)
        ss.populate(text="".join(sorted(chars)) + " ")
        ss.subset(f)
        f.flavor = "woff"
        buf = io.BytesIO()
        f.save(buf)
        return base64.b64encode(buf.getvalue()).decode()


FACE = {k: Face(k) for k in FACES}


def tw(s, size, face="b8"):
    return FACE[face].w(FACE[face].clean(s), size)


def wrap(s, size, face, maxw, maxlines=None):
    words, lines, cur = s.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if tw(t, size, face) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w_
    if cur:
        lines.append(cur)
    if maxlines and len(lines) > maxlines:
        lines = lines[:maxlines]
        while tw(lines[-1] + "…", size, face) > maxw and " " in lines[-1]:
            lines[-1] = lines[-1].rsplit(" ", 1)[0]
        lines[-1] += "…"
    return lines


ICONS = json.loads((ROOT / "icons.json").read_text())
# LinkedIn was removed from simple-icons, so this "in" mark is drawn by hand.
ICONS["linkedin"] = dict(title="LinkedIn", hex="#0A66C2",
                         path="M3 3h18a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zm2.6 6.3v8.7h2.8V9.3zm1.4-3.9a1.65 1.65 0 1 0 0 3.3 1.65 1.65 0 0 0 0-3.3zM10.3 9.3v8.7h2.8v-4.6c0-1.2.5-1.9 1.5-1.9s1.3.7 1.3 1.9v4.6h2.8v-5.2c0-2.3-1.2-3.5-2.9-3.5-1.2 0-2.1.6-2.7 1.4V9.3z")


# ───────────────────────── card framework ─────────────────────────
class Card:
    def __init__(self, name, w, h, bg=True):
        self.name, self.w, self.h = name, w, h
        self.defs, self.body, self.css, self.acss = [], [], [], []
        self.chars = {k: set() for k in FACES}
        self.n = 0
        self.has_still = False
        if bg:
            self.body.append(f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="18" fill="{BG}" stroke="{BORDER}"/>')

    def uid(self, p="i"):
        self.n += 1
        return f"{self.name[:3]}{p}{self.n}"

    def t(self, x, y, s, size, face="b8", fill=TEXT, anchor="start", cls="", style="", extra=""):
        s = FACE[face].clean(s)
        self.chars[face] |= set(s)
        fa = FACE[face]
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        c = f' class="{cls}"' if cls else ""
        st = f' style="{style}"' if style else ""
        return (f'<text x="{f2(x)}" y="{f2(y)}" font-family="{fa.family}" font-weight="{fa.weight}" '
                f'font-size="{f2(size)}" fill="{fill}"{a}{c}{st} {extra}>{esc(s)}</text>')

    def add(self, *xs):
        self.body.extend(xs)

    def anim(self, css):
        self.acss.append(css)

    def live_still(self, fn):
        """fn(static)->svg. SMIL can't be switched off by CSS, so reduced-motion gets a still copy."""
        if STATIC:
            self.body.append(fn(True))
        else:
            self.has_still = True
            self.body.append(f'<g class="live">{fn(False)}</g><g class="still">{fn(True)}</g>')

    def sample_tag(self, sample, x=None, y=30):
        if sample:
            x = self.w - 28 if x is None else x
            self.add(self.t(x, y, "SAMPLE DATA", 11, "m", BLUSH, "end", extra='opacity="0.85"'))

    def finish(self):
        faces = "".join(
            f"@font-face{{font-family:'{FACE[k].family}';font-weight:{FACE[k].weight};"
            f"src:url(data:font/woff;base64,{FACE[k].b64(cs)}) format('woff')}}"
            for k, cs in self.chars.items() if cs)
        css = faces + "".join(self.css)
        if not STATIC:
            css += "".join(self.acss)
            css += "@media (prefers-reduced-motion:reduce){*{animation:none!important}.live{display:none}.still{display:inline}}"
            if self.has_still:
                css += ".still{display:none}"
        else:
            css += ".still{display:inline}"
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
               f'width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{esc(self.name)}">'
               f'<title>{esc(self.name)}</title><defs>{"".join(self.defs)}</defs><style>{css}</style>{"".join(self.body)}</svg>')
        CARDS.mkdir(parents=True, exist_ok=True)
        (CARDS / f"{self.name}.svg").write_text(svg, encoding="utf-8")
        print(f"  {self.name}.svg  {len(svg) / 1024:.0f} KB")
        return svg


def logo(slug, x, y, size, fill=None, extra=""):
    """simple-icons path (24x24 box) placed with its top-left at x,y."""
    ic = ICONS[slug]
    return f'<path transform="translate({f2(x)} {f2(y)}) scale({size / 24:.4f})" d="{ic["path"]}" fill="{fill or ic["hex"]}" {extra}/>'


def rrect(x, y, w, h, r, fill, extra=""):
    return f'<rect x="{f2(x)}" y="{f2(y)}" width="{f2(w)}" height="{f2(h)}" rx="{f2(r)}" fill="{fill}" {extra}/>'


def heat_color(v, thr):
    if v <= 0:
        return HEAT[0]
    for i, t in enumerate(thr):
        if v <= t:
            return HEAT[i + 1]
    return HEAT[5]


def heat_thresholds(vals):
    nz = sorted(v for v in vals if v > 0)
    if not nz:
        return [1, 2, 3, 4, 5]
    return [nz[min(len(nz) - 1, int(len(nz) * q))] for q in (0.2, 0.4, 0.6, 0.8, 0.95)][:5]


def typewriter(c, x, y, size, items, fills, hold=1.6, tps=0.07, dps=0.035, cursor_fill=TANG, final_idx=0, static=False):
    """Monospace typewriter with a block cursor; discrete SMIL on clip rects. Returns svg."""
    cw = FACE["m"].w("M", size)
    if static:
        s = items[final_idx]
        return (c.t(x, y, s, size, "m", fills[final_idx]) +
                rrect(x + cw * len(s) + 2, y - size * 0.82, cw * 0.62, size * 1.0, 2, cursor_fill, 'opacity="0.9"'))
    ev, t = [], 0.0
    for i, s in enumerate(items):
        for n in range(len(s) + 1):
            ev.append((t, i, n))
            t += tps
        t += hold
        for n in range(len(s) - 1, -1, -1):
            ev.append((t, i, n))
            t += dps
        t += 0.35
    total = t
    out = []
    for i, s in enumerate(items):
        vals, kt, last = [], [], None
        cur = 0
        pts = [(0.0, 0)] + [(e[0], e[2]) for e in ev if e[1] == i]
        for tm, n in pts:
            vals.append(f2(round(n * cw, 2)))
            kt.append(f"{tm / total:.5f}")
        # after this item ends its width stays 0 until the loop restarts
        cid = c.uid("tw")
        c.defs.append(f'<clipPath id="{cid}"><rect x="{f2(x)}" y="{f2(y - size)}" width="0" height="{f2(size * 1.4)}">'
                      f'<animate attributeName="width" dur="{total:.2f}s" repeatCount="indefinite" calcMode="discrete" '
                      f'keyTimes="{";".join(kt)}" values="{";".join(vals)}"/></rect></clipPath>')
        c.chars["m"] |= set(s)
        out.append(f'<g clip-path="url(#{cid})">{c.t(x, y, s, size, "m", fills[i])}</g>')
    kt, xs = [], []
    for tm, i, n in ev:
        kt.append(f"{tm / total:.5f}")
        xs.append(f2(round(x + n * cw + 2, 2)))
    out.append(f'<rect x="{f2(x + 2)}" y="{f2(y - size * 0.82)}" width="{f2(cw * 0.62)}" height="{f2(size)}" rx="2" fill="{cursor_fill}">'
               f'<animate attributeName="x" dur="{total:.2f}s" repeatCount="indefinite" calcMode="discrete" keyTimes="{";".join(kt)}" values="{";".join(xs)}"/>'
               f'<animate attributeName="opacity" dur="1s" repeatCount="indefinite" calcMode="discrete" keyTimes="0;0.5" values="1;0.15"/></rect>')
    return "".join(out)


# ───────────────────────── data (GitHub GraphQL + scrape) ─────────────────────────
def gql(query):
    tok = os.environ.get("GITHUB_TOKEN")
    if not tok:
        raise RuntimeError("no GITHUB_TOKEN")
    req = urllib.request.Request("https://api.github.com/graphql", json.dumps({"query": query}).encode(),
                                 {"Authorization": f"bearer {tok}", "User-Agent": "profile-cards", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as r:
        out = json.load(r)
    if out.get("errors"):
        raise RuntimeError(out["errors"][0]["message"])
    return out["data"]


def http(url, binary=False):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 profile-cards"})
    with urllib.request.urlopen(req, timeout=40) as r:
        b = r.read()
    return b if binary else b.decode("utf-8", "replace")


def streaks(days):
    """days: sorted [(date, n)]. Returns (current, longest) as (start, end, length) or None."""
    runs = []
    for d, n in days:
        if n > 0:
            if runs and (d - runs[-1][1]).days == 1:
                runs[-1] = (runs[-1][0], d)
            else:
                runs.append((d, d))
    runs = [(a, b, (b - a).days + 1) for a, b in runs]
    longest = max(runs, key=lambda r: r[2]) if runs else None
    cur = runs[-1] if runs and (TODAY - runs[-1][1]).days <= 1 else None
    return cur, longest


def sample_data():
    rnd = random.Random(7)
    days = []
    d0 = TODAY - dt.timedelta(days=370)
    for i in range(371):
        d = d0 + dt.timedelta(days=i)
        base = 0 if d.weekday() >= 5 and rnd.random() < .6 else rnd.choice([0, 0, 1, 2, 3, 4, 6, 9])
        if 120 < i < 175 or 290 < i < 330:
            base += rnd.randint(2, 8)
        days.append((d, base))
    days[-1] = (days[-1][0], max(days[-1][1], 3))
    pk = max(range(150, 160), key=lambda i: days[i][1]); days[pk] = (days[pk][0], 27)
    created = dt.date(TODAY.year - 4, 9, 1)
    return dict(sample=True, login=CFG["username"], name=CFG["name"], followers=48, stars=37, repos=29, contributed=11,
                commits=1342, prs=64, issues=18, created=created, years=TODAY.year - created.year, days=days,
                all_days=days, total_all=sum(n for _, n in days) + 900,
                langs=[("Python", 420000, ""), ("JavaScript", 310000, ""), ("TypeScript", 180000, ""), ("Java", 150000, ""),
                       ("HTML", 70000, ""), ("Scala", 40000, "")],
                achievements=[("pull-shark", 2), ("quickdraw", 1), ("yolo", 1), ("starstruck", 1), ("pair-extraordinaire", 1), ("galaxy-brain", 1)],
                avatar=None)


def real_data():
    u = CFG["username"]
    base = gql('{user(login:"%s"){name createdAt followers{totalCount} repositories(ownerAffiliations:OWNER,isFork:false,first:100,orderBy:{field:STARGAZERS,direction:DESC}){totalCount nodes{stargazerCount languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}} repositoriesContributedTo(first:1,contributionTypes:[COMMIT,PULL_REQUEST,ISSUE,REPOSITORY]){totalCount} pullRequests{totalCount} issues{totalCount}}}' % u)["user"]
    created = dt.date.fromisoformat(base["createdAt"][:10])
    parts = []
    for y in range(created.year, TODAY.year + 1):
        a = max(dt.date(y, 1, 1), created)
        b = min(dt.date(y, 12, 31), TODAY)
        parts.append(f'y{y}:contributionsCollection(from:"{a}T00:00:00Z",to:"{b}T23:59:59Z"){{totalCommitContributions restrictedContributionsCount contributionCalendar{{totalContributions weeks{{contributionDays{{date contributionCount}}}}}}}}')
    cc = gql('{user(login:"%s"){%s}}' % (u, " ".join(parts)))["user"]
    all_days, commits = {}, 0
    for v in cc.values():
        commits += v["totalCommitContributions"] + v["restrictedContributionsCount"]
        for w in v["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                all_days[dt.date.fromisoformat(d["date"])] = d["contributionCount"]
    all_days = sorted(all_days.items())
    start = TODAY - dt.timedelta(days=370)
    days = [(d, n) for d, n in all_days if d >= start]
    langs = {}
    stars = 0
    for r in base["repositories"]["nodes"]:
        stars += r["stargazerCount"]
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            langs[n] = langs.get(n, 0) + e["size"]
    langs = sorted(((k, v, "") for k, v in langs.items()), key=lambda x: -x[1])
    ach = []
    try:
        html = http(f"https://github.com/{u}?tab=achievements")
        seen = []
        for m in re.finditer(r"[?&]achievement=([a-z0-9-]+)", html):
            if m.group(1) not in seen:
                seen.append(m.group(1))
        for s in seen:
            i = html.find("achievement=" + s)
            m = re.search(r"achievement-tier-label[^>]*>\s*x(\d+)", html[i:i + 2500])
            ach.append((s, int(m.group(1)) if m else 1))
    except Exception as e:
        print("  ! achievements scrape failed:", e)
    avatar = None
    try:
        avatar = http(f"https://avatars.githubusercontent.com/{u}?s=300", True)
    except Exception as e:
        print("  ! avatar fetch failed:", e)
    return dict(sample=False, login=u, name=base.get("name") or CFG["name"], followers=base["followers"]["totalCount"],
                stars=stars, repos=base["repositories"]["totalCount"], contributed=base["repositoriesContributedTo"]["totalCount"],
                commits=commits, prs=base["pullRequests"]["totalCount"], issues=base["issues"]["totalCount"], created=created,
                years=max(1, TODAY.year - created.year), days=days, all_days=all_days,
                total_all=sum(n for _, n in all_days), langs=langs, achievements=ach, avatar=avatar)


def load_data():
    try:
        d = real_data()
        print("  data: live from GitHub")
    except Exception as e:
        print(f"  ! live data unavailable ({e}); using clearly labelled SAMPLE data")
        d = sample_data()
    if d["avatar"] is None:  # generated placeholder avatar (labelled via sample flag)
        im = Image.new("RGB", (300, 300))
        px = im.load()
        for y in range(300):
            for x in range(300):
                t = (x + y) / 600
                px[x, y] = tuple(int(a + (b - a) * t) for a, b in zip(hex2rgb("#FF8A3D"), hex2rgb("#FFD45C")))
        dr = ImageDraw.Draw(im)
        dr.ellipse((95, 55, 205, 165), fill="#1B1713")
        dr.ellipse((45, 175, 255, 380), fill="#1B1713")
        b = io.BytesIO(); im.save(b, "PNG"); d["avatar"] = b.getvalue()
        d["avatar_placeholder"] = True
    # derived
    y_days = d["days"]
    d["year_total"] = sum(n for _, n in y_days[-365:])
    cur, longest = streaks(d["all_days"])
    d["cur"], d["longest"] = cur, longest
    return d


def score_rank(d):
    def exp_cdf(x): return 1 - 2 ** -x
    def ln_cdf(x): return x / (1 + x)
    parts = [(2, exp_cdf(d["commits"] / 250)), (3, exp_cdf(d["prs"] / 50)), (1, exp_cdf(d["issues"] / 25)),
             (4, ln_cdf(d["stars"] / 50)), (1, ln_cdf(d["followers"] / 10))]
    pct = (1 - sum(w * c for w, c in parts) / sum(w for w, _ in parts)) * 100
    for lim, r in zip((1, 12.5, 25, 37.5, 50, 1e9), ("S", "A+", "A", "A-", "B+", "B")):
        if pct <= lim:
            return r
    return "B"


def avatar_uri(d, size=256, q=84):
    im = Image.open(io.BytesIO(d["avatar"])).convert("RGB").resize((size, size), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, "JPEG", quality=q, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode(), im


def ball_defs(c):
    """Glossy cream 3D ball (radial gradient, rim shading, specular, shadow) + per-logo <g id> defs."""
    c.defs.append(
        '<radialGradient id="bl" cx=".36" cy=".3" r=".85"><stop offset="0" stop-color="#FFFFFF"/><stop offset=".55" stop-color="#E9DFCF"/><stop offset="1" stop-color="#B7AD9E"/></radialGradient>'
        '<radialGradient id="rim" cx=".5" cy=".5" r=".5"><stop offset=".78" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#3A3228" stop-opacity=".42"/></radialGradient>'
        '<radialGradient id="spec" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fff" stop-opacity=".95"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
        '<filter id="sh" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3.2"/></filter>')


def ball(c, slug, r=30, shadow=True):
    gid = f"ball-{slug}-{r}"
    if any(gid in x for x in c.defs):
        return gid
    ic = ICONS[slug]
    s = r * 1.05 / 24
    inner = (f'<g id="{gid}">'
             + (f'<ellipse cx="0" cy="{r * 1.08:.1f}" rx="{r * .8:.1f}" ry="{r * .2:.1f}" fill="#000" opacity=".55" filter="url(#sh)"/>' if shadow else "")
             + f'<circle r="{r}" fill="url(#bl)"/><circle r="{r}" fill="url(#rim)"/>'
             f'<path transform="translate({-12 * s * 1.0:.2f} {-12 * s * 1.0:.2f}) scale({s:.4f})" d="{ic["path"]}" fill="{brand_ink(ic["hex"])}"/>'
             f'<ellipse cx="{-r * .34:.1f}" cy="{-r * .46:.1f}" rx="{r * .34:.1f}" ry="{r * .2:.1f}" fill="url(#spec)" transform="rotate(-28 {-r * .34:.1f} {-r * .46:.1f})"/></g>')
    c.defs.append(inner)
    return gid


# ───────────────────────── 1. header ─────────────────────────
def icon_pin(x, y, col, d, c):
    return (f'<g transform="translate({x} {y})" fill="none" stroke="{col}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            f'<path class="dr" style="animation-delay:{d}s" pathLength="1" d="M12 21s-6-5.2-6-10a6 6 0 1 1 12 0c0 4.8-6 10-6 10z"/><circle class="dr" style="animation-delay:{d + .3}s" pathLength="1" cx="12" cy="11" r="2.2"/></g>')


def icon_cap(x, y, col, d, c):
    return (f'<g transform="translate({x} {y})" fill="none" stroke="{col}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            f'<path class="dr" style="animation-delay:{d}s" pathLength="1" d="M2 9l10-5 10 5-10 5z"/><path class="dr" style="animation-delay:{d + .3}s" pathLength="1" d="M6 11.6V16c0 1.5 3 3 6 3s6-1.5 6-3v-4.4M22 9v6"/></g>')


def icon_book(x, y, col, d, c):
    return (f'<g transform="translate({x} {y})" fill="none" stroke="{col}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            f'<path class="dr" style="animation-delay:{d}s" pathLength="1" d="M4 5.5C7 4 9.5 4.3 12 6c2.5-1.7 5-2 8-.5V19c-3-1.5-5.5-1.2-8 .5-2.5-1.7-5-2-8-.5z"/><path class="dr" style="animation-delay:{d + .3}s" pathLength="1" d="M12 6v13.5"/></g>')


def card_header(d):
    c = Card("header", 1280, 600)
    cx, cy, R = 300, 300, 140
    uri, im = avatar_uri(d, 256)
    rnd = random.Random(3)
    ball_defs(c)
    c.defs.append(
        f'<clipPath id="av"><circle cx="{cx}" cy="{cy}" r="{R}"/></clipPath>'
        f'<linearGradient id="rg" gradientUnits="userSpaceOnUse" x1="140" y1="140" x2="460" y2="460"><stop offset="0" stop-color="{TANG}"/><stop offset=".5" stop-color="{BUTTER}"/><stop offset="1" stop-color="{SAGE}"/></linearGradient>'
        f'<linearGradient id="sw" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".5"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        f'<radialGradient id="glow" cx=".5" cy=".5" r=".5"><stop offset=".6" stop-color="{TANG}" stop-opacity=".16"/><stop offset="1" stop-color="{TANG}" stop-opacity="0"/></radialGradient>')
    c.add(f'<circle cx="{cx}" cy="{cy}" r="285" fill="url(#glow)"/>')
    # halo of 52 weekly bars
    wk = [sum(n for _, n in d["days"][-364:][i * 7:(i + 1) * 7]) for i in range(52)]
    thr, mx = heat_thresholds(wk), max(max(wk), 1)
    bars = []
    for i, v in enumerate(wk):
        L = 8 + 38 * (v / mx) ** 0.7
        a = i * 360 / 52 - 90 + 360 / 104
        bars.append(f'<g transform="rotate({a:.2f} {cx} {cy})"><rect class="bar" style="animation-delay:{i * .02:.2f}s" x="{cx - 2.75}" y="{cy - 176 - L:.1f}" width="5.5" height="{L:.1f}" rx="2.75" fill="{heat_color(v, thr)}"/></g>')
    c.add("".join(bars))
    # orbit of 8 tech logos
    orb = [f'<circle cx="{cx}" cy="{cy}" r="262" fill="none" stroke="{BORDER}" stroke-width="1.6" stroke-dasharray="3 9" stroke-linecap="round"/>']
    for k, s in enumerate(CFG["orbit"]):
        g = ball(c, s, 22)
        a = math.radians(k * 45 - 67.5)
        orb.append(f'<g transform="translate({cx + 262 * math.cos(a):.1f} {cy + 262 * math.sin(a):.1f})"><g class="cnt"><use href="#{g}"/></g></g>')
    c.add(f'<g class="orb">{"".join(orb)}</g>')
    # avatar: gradient ring + tiles + photo + scan
    c.add(f'<g class="spin"><circle cx="{cx}" cy="{cy}" r="154" fill="none" stroke="url(#rg)" stroke-width="7" stroke-dasharray="560 410" stroke-linecap="round"/></g>'
          f'<circle cx="{cx}" cy="{cy}" r="154" fill="none" stroke="{BORDER}" stroke-width="1.5"/>'
          f'<circle cx="{cx}" cy="{cy}" r="{R + 2}" fill="#1C1E22"/>')
    n = 24
    cell = 2 * R / n
    tiles = []
    for gy in range(n):
        for gx in range(n):
            px, py = cx - R + (gx + .5) * cell, cy - R + (gy + .5) * cell
            if math.hypot(px - cx, py - cy) > R - 1:
                continue
            col = im.getpixel((int((gx + .5) / n * 256), int((gy + .5) / n * 256)))
            tiles.append(f'<rect class="tile" style="--dx:{rnd.randint(-300, 300)}px;--dy:{rnd.randint(-300, 300)}px;--r:{rnd.randint(-200, 200)}deg;animation-delay:{rnd.random() * .9:.2f}s" '
                         f'x="{px - cell / 2 - .3:.1f}" y="{py - cell / 2 - .3:.1f}" width="{cell + .6:.1f}" height="{cell + .6:.1f}" rx="1.5" fill="{rgb2hex(col)}"/>')
    c.add(f'<g clip-path="url(#av)"><image class="photo" href="{uri}" x="{cx - R}" y="{cy - R}" width="{2 * R}" height="{2 * R}"/>'
          f'<g>{"".join(tiles)}</g>'
          f'<rect class="scan" x="{cx - R - 120}" y="{cy - R - 10}" width="90" height="{2 * R + 20}" fill="url(#sw)" transform="skewX(-14)"/></g>')
    # status bubble
    pill = f"{CFG['status']}"
    pw = tw(pill, 14, "m") + 52
    c.add(f'<g class="float" transform="translate(436 108)"><rect width="{pw:.0f}" height="38" rx="19" fill="#1C1E22" stroke="{BORDER}"/>'
          f'<circle cx="20" cy="19" r="5" fill="{SAGE}"><animate attributeName="opacity" values="1;.35;1" dur="2s" repeatCount="indefinite"/></circle>'
          + c.t(34, 24, pill, 14, "m", TEXT) + '<path d="M18 38l-8 9 16-9z" fill="#1C1E22" stroke="none"/></g>')

    # right column
    X = 650
    parts = [("~/github", SAGE), (" $ ", TANG), ("whoami", TEXT)]
    xx, sh = X, []
    for s, col in parts:
        sh.append(c.t(xx, 92, s, 22, "m", col))
        xx += tw(s, 22, "m")
    c.add(f'<g class="fu" style="--d:.1s">{"".join(sh)}</g>')
    nm = CFG["name"]
    ns = min(70, 590 / tw(nm, 1, "b8"))
    c.add(f'<g class="fu" style="--d:.25s">{c.t(X - 3, 190, nm, ns, "b8", TEXT)}</g>')
    cwm = FACE["m"].w("M", 26)
    c.add(c.t(X, 252, ">", 26, "m", MUTED))
    c.live_still(lambda st: typewriter(c, X + cwm * 2, 252, 26, CFG["roles"], [TANG, BUTTER, SAGE, BLUSH], static=st))
    info = [(icon_pin, CFG["location"], TANG), (icon_cap, CFG["college"], BUTTER), (icon_book, "Learning: " + CFG["learning"], SAGE)]
    for i, (fn, txt, col) in enumerate(info):
        y = 322 + i * 44
        sz = min(20, 560 / tw(txt, 1, "b5"))
        c.add(f'<g class="fu" style="--d:{.5 + i * .15:.2f}s">{fn(X, y - 19, col, .6 + i * .2, c)}{c.t(X + 36, y, txt, sz, "b5", TEXT)}</g>')
    c.add(f'<line x1="{X}" y1="462" x2="1236" y2="462" stroke="{BORDER}"/>')
    stats = [(d["followers"], "FOLLOWERS", TANG), (d["stars"], "STARS", BUTTER), (d["repos"], "REPOS", SAGE), (d["year_total"], "CONTRIBUTIONS · 1Y", BLUSH)]
    for i, (v, lab, col) in enumerate(stats):
        sx = X + i * 148 + (0 if i < 3 else 4)
        c.add(f'<g class="fu" style="--d:{1 + i * .12:.2f}s">{c.t(sx, 524, fnum(v), 46, "b8", col)}{c.t(sx, 554, lab, 12, "m", MUTED)}</g>')
    c.sample_tag(d["sample"] or d.get("avatar_placeholder"), 1236, 32)
    c.css.append(f".bar{{transform-box:view-box;transform-origin:{cx}px {cy - 176}px}}.tile{{opacity:0}}.cnt{{transform-box:fill-box;transform-origin:center}}"
                 f".spin,.orb,.float,.fu,.dr{{}}.dr{{stroke-dasharray:1;stroke-dashoffset:0}}")
    c.anim(
        f".bar{{animation:barIn 1s cubic-bezier(.2,1.3,.4,1) backwards,pulse 4.5s 1.2s ease-in-out infinite alternate}}"
        "@keyframes barIn{from{transform:scaleY(0)}}@keyframes pulse{from{transform:scaleY(.86)}to{transform:scaleY(1)}}"
        f".spin{{transform-origin:{cx}px {cy}px;animation:spin 9s linear infinite}}@keyframes spin{{to{{transform:rotate(360deg)}}}}"
        f".orb{{transform-origin:{cx}px {cy}px;animation:spin 70s linear infinite}}.cnt{{animation:spin 70s linear infinite reverse}}"
        ".float{animation:bob 4s ease-in-out infinite}@keyframes bob{50%{transform:translate(436px,102px)}}"
        ".fu{animation:fu .8s cubic-bezier(.2,.8,.2,1) both;animation-delay:var(--d)}@keyframes fu{from{opacity:0;transform:translateY(14px)}}"
        ".dr{animation:draw 1.2s ease-out both}@keyframes draw{from{stroke-dashoffset:1}}"
        ".tile{animation:tile 14s infinite both;transform-box:fill-box;transform-origin:center}"
        "@keyframes tile{0%{transform:translate(var(--dx),var(--dy)) rotate(var(--r)) scale(.3);opacity:0;animation-timing-function:ease-out}"
        "7%{opacity:1}27%{transform:none;opacity:1}38%{transform:none;opacity:1}42%{transform:none;opacity:0}64%{transform:none;opacity:0}"
        "66%{transform:none;opacity:1;animation-timing-function:ease-in}"
        "91%{transform:translate(calc(var(--dx)*-1),calc(var(--dy)*-1)) rotate(calc(var(--r)*-1)) scale(.3);opacity:0}100%{transform:translate(calc(var(--dx)*-1),calc(var(--dy)*-1)) rotate(calc(var(--r)*-1)) scale(.3);opacity:0}}"
        ".photo{animation:photo 14s infinite both}@keyframes photo{0%,30%{opacity:0}40%,63%{opacity:1}68%,100%{opacity:0}}"
        ".scan{animation:scan 14s infinite both}@keyframes scan{0%,44%{transform:skewX(-14deg) translateX(0);opacity:0}45%{opacity:1}57%{transform:skewX(-14deg) translateX(380px);opacity:1}58%,100%{transform:skewX(-14deg) translateX(380px);opacity:0}}")
    return c.finish()


# ───────────────────────── 2. about (chat app) ─────────────────────────
def card_about(d):
    msgs = []
    for q, a in CFG["about"]:
        msgs += [("q", q), ("a", a)]
    size, lh, padx, pady, maxw = 20, 28, 22, 14, 700
    top, y = 108, 108
    lay = []
    for kind, s in msgs:
        lines = wrap(s, size, "b5", maxw - 2 * padx)
        w = max(tw(l, size, "b5") for l in lines) + 2 * padx
        h = len(lines) * lh + 2 * pady
        lay.append((kind, lines, w, h, y))
        y += h + 16
    H = int(y + 24)
    c = Card("about", 1280, H)
    uri, _ = avatar_uri(d, 96)
    c.defs.append('<clipPath id="mav"><circle cx="64" cy="48" r="26"/></clipPath>')
    c.add(f'<image href="{uri}" x="38" y="22" width="52" height="52" clip-path="url(#mav)"/>'
          f'<circle cx="64" cy="48" r="26" fill="none" stroke="{BORDER}"/><circle cx="86" cy="68" r="7" fill="{SAGE}" stroke="{BG}" stroke-width="3"/>'
          + c.t(108, 46, CFG["name"], 24, "b8") + c.t(108, 68, "online · usually replies in a commit", 14, "m", SAGE)
          + c.t(1240, 54, "about.chat", 13, "m", MUTED, "end") + f'<line x1="0" y1="88" x2="1280" y2="88" stroke="{BORDER}"/>')
    T, step, total = 1.0, 2.35, 22.0
    p = lambda t: f"{t / total * 100:.3f}%"
    css = ""
    for i, (kind, lines, w, h, yy) in enumerate(lay):
        isq = kind == "q"
        x = 40 if isq else 1240 - w
        fill, tcol = ("#24272C", TEXT) if isq else (TANG, INK)
        ts, rv = T + i * step, T + i * step + 0.9
        corner = f'<rect x="{x if isq else x + w - 20}" y="{yy + h - 20}" width="20" height="20" rx="4" fill="{fill}"/>'
        txt = "".join(c.t(x + padx, yy + pady + 20 + k * lh, l, size, "b5", tcol) for k, l in enumerate(lines))
        c.add(f'<g class="b b{i}" style="transform-origin:{x if isq else x + w}px {yy + h}px"><rect x="{x}" y="{yy}" width="{w:.1f}" height="{h}" rx="20" fill="{fill}"/>{corner}{txt}</g>')
        tx = x
        dots = "".join(f'<circle class="dot" style="animation-delay:{k * .15}s" cx="{tx + 26 + k * 14}" cy="{yy + 20}" r="4" fill="{MUTED if isq else INK}"/>' for k in range(3))
        c.add(f'<g class="ty ty{i}"><rect x="{tx}" y="{yy}" width="70" height="40" rx="20" fill="{fill}"/>'
              f'<rect x="{tx if isq else tx + 50}" y="{yy + 20}" width="20" height="20" rx="4" fill="{fill}"/>{dots}</g>')
        css += (f"@keyframes b{i}{{0%,{p(rv)}{{opacity:0;transform:translateY(10px) scale(.8)}}{p(rv + .45)}{{opacity:1;transform:none}}{p(21.2)}{{opacity:1;transform:none}}100%{{opacity:0}}}}"
                f".b{i}{{animation:b{i} {total}s infinite both;transform-box:view-box}}"
                f"@keyframes ty{i}{{0%,{p(ts)}{{opacity:0}}{p(ts + .02)}{{opacity:1}}{p(rv - .02)}{{opacity:1}}{p(rv)},100%{{opacity:0}}}}"
                f".ty{i}{{animation:ty{i} {total}s infinite both}}")
    c.css.append(".ty{opacity:0}")
    c.anim(css + ".dot{animation:dot .9s ease-in-out infinite}@keyframes dot{0%,60%,100%{transform:translateY(0)}30%{transform:translateY(-5px)}}")
    return c.finish()


# ───────────────────────── 3. tech stack ─────────────────────────
def card_stack(d):
    Rx, Ry, N, DUR = 520, 48, 30, 36
    rows, tilts, dirs, cx = [215, 415, 615], [-4, 3, -3], [1, -1, 1], 640
    c = Card("stack", 1280, 735)
    ball_defs(c)
    for _, _, slugs in CFG["rings"]:
        for s in slugs:
            ball(c, s, 34)
    c.add(c.t(48, 64, "Tech Stack", 34, "b8") + c.t(1232, 60, f"{sum(len(r[2]) for r in CFG['rings'])} tools · 3 rings", 14, "m", MUTED, "end"))

    def pos(ri, phi, k):
        T = math.radians(tilts[ri])
        th = math.radians(phi + dirs[ri] * k * 360 / N)
        ex, ey = Rx * math.cos(th), Ry * math.sin(th)
        z = math.sin(th)
        return (cx + ex * math.cos(T) - ey * math.sin(T), rows[ri] + ex * math.sin(T) + ey * math.cos(T),
                0.66 + 0.34 * (z + 1) / 2, clamp((z + 0.1) / 0.2, 0, 1))

    def stage(st):
        out = []
        for ri, (title, col, slugs) in enumerate(CFG["rings"]):
            cy = rows[ri]
            back, front = [], []
            for j, s in enumerate(slugs):
                gid = f"ball-{s}-34"
                phi = j * 360 / len(slugs)
                if st:
                    x, y, sc, ramp = pos(ri, phi, 0)
                    g = f'<g transform="translate({x:.1f} {y:.1f}) scale({sc:.2f})" opacity="{1 if ramp >= .5 else .55}"><use href="#{gid}"/></g>'
                    (front if ramp >= .5 else back).append(g)
                    continue
                P = [pos(ri, phi, k) for k in range(N + 1)]
                tr = ";".join(f"{p[0]:.1f},{p[1]:.1f}" for p in P)
                sc = ";".join(f"{p[2]:.2f}" for p in P)
                for lst, op in ((back, [round((1 - p[3]) * .55, 2) for p in P]), (front, [round(p[3], 2) for p in P])):
                    lst.append(f'<g><animateTransform attributeName="transform" type="translate" values="{tr}" dur="{DUR}s" repeatCount="indefinite"/>'
                               f'<g><animateTransform attributeName="transform" type="scale" values="{sc}" dur="{DUR}s" repeatCount="indefinite"/>'
                               f'<animate attributeName="opacity" values="{";".join(map(str, op))}" dur="{DUR}s" repeatCount="indefinite"/>'
                               f'<use href="#{gid}"/></g></g>')
            rot = f'transform="rotate({tilts[ri]} {cx} {cy})"'
            lines = (f'<ellipse cx="{cx}" cy="{cy}" rx="{Rx + 8}" ry="{Ry + 14}" fill="{col}" opacity=".05" {rot}/>'
                     f'<ellipse cx="{cx}" cy="{cy}" rx="{Rx}" ry="{Ry}" fill="none" stroke="{BORDER}" stroke-width="1.5" stroke-dasharray="2 8" stroke-linecap="round" {rot}/>'
                     f'<path d="M{cx - Rx} {cy}A{Rx} {Ry} 0 0 0 {cx + Rx} {cy}" fill="none" stroke="{col}" stroke-opacity=".5" stroke-width="2" stroke-linecap="round" {rot}/>')
            out.append("".join(back) + lines + "".join(front))
        return "".join(out)

    for ri, (title, col, _) in enumerate(CFG["rings"]):
        c.add(c.t(cx, rows[ri] - 96, "— " + title + " —", 13, "m", col, "middle", extra='letter-spacing="3"'))
    c.live_still(stage)
    return c.finish()


# ───────────────────────── 4a. GitHub stats ─────────────────────────
def iso_prism(x, y, w, h, col):
    """Isometric prism: front-left face, right face, top rhombus. (x,y) = bottom-centre of the front corner."""
    hw, dd = w / 2, w / 4
    top = f"{x},{y - h - dd} {x + hw},{y - h} {x},{y - h + dd} {x - hw},{y - h}"
    left = f"{x - hw},{y - h} {x},{y - h + dd} {x},{y + dd} {x - hw},{y}"
    right = f"{x + hw},{y - h} {x},{y - h + dd} {x},{y + dd} {x + hw},{y}"
    return (f'<polygon points="{left}" fill="{shade(col, -.35)}"/><polygon points="{right}" fill="{shade(col, -.15)}"/>'
            f'<polygon points="{top}" fill="{shade(col, .25)}"/>')


def card_stats(d):
    c = Card("stats", 630, 470)
    c.add(c.t(32, 54, "GitHub Stats", 28, "b8") + c.t(32, 78, "@" + d["login"], 13, "m", MUTED))
    metrics = [("COMMITS", d["commits"], TANG), ("PRS", d["prs"], BUTTER), ("ISSUES", d["issues"], SAGE),
               ("STARS", d["stars"], BLUSH), ("REPOS", d["repos"], TANG), ("FOLLOWERS", d["followers"], BUTTER)]
    mx = max(math.log1p(m[1]) for m in metrics) or 1
    base, step, x0 = 372, 64, 62
    # floor plate
    c.add(f'<polygon points="{x0 - 40},{base + 8} {x0 + 5 * step + 8},{base - 20} {x0 + 5 * step + 50},{base - 4} {x0 + 2},{base + 26}" fill="#16181B" stroke="{BORDER}"/>')
    css, bars = "", []
    for i, (lab, v, col) in enumerate(metrics):
        h = 24 + 190 * math.log1p(v) / mx
        x = x0 + i * step
        y = base - i * 5.6
        delay = f"{i * .12:.2f}"
        bars.append(f'<g class="ib" style="animation-delay:{delay}s;transform-origin:{x}px {y + 8}px">{iso_prism(x, y, 38, h, col)}</g>'
                    f'<g class="pop" style="animation-delay:{.9 + i * .12:.2f}s;transform-origin:{x}px {y - h - 18}px">{c.t(x, y - h - 20, fnum(v), 18, "b8", TEXT, "middle")}</g>'
                    + c.t(x, y + 32, lab, 10, "m", MUTED, "middle"))
    c.add("".join(bars))
    # rank coin
    rank = score_rank(d)
    cx, cy, r = 536, 200, 64
    c.defs.append('<radialGradient id="gold" cx=".35" cy=".3" r=".9"><stop offset="0" stop-color="#FFF1B8"/><stop offset=".45" stop-color="#FFD45C"/><stop offset="1" stop-color="#B9831F"/></radialGradient>'
                  '<linearGradient id="goldr" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FFE9A0"/><stop offset="1" stop-color="#9C6A12"/></linearGradient>')

    def face(inner):
        return (f'<circle cx="{cx}" cy="{cy + 6}" r="{r}" fill="#7A5410"/><circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#goldr)"/>'
                f'<circle cx="{cx}" cy="{cy}" r="{r - 6}" fill="url(#gold)"/><circle cx="{cx}" cy="{cy}" r="{r - 14}" fill="none" stroke="#B9831F" stroke-width="2" stroke-dasharray="2 5" stroke-linecap="round"/>' + inner)
    front = face(c.t(cx, cy + 20, rank, 58 if len(rank) < 2 else 48, "b8", "#5B3A06", "middle") +
                 f'<ellipse cx="{cx - 24}" cy="{cy - 34}" rx="22" ry="9" fill="#fff" opacity=".45" transform="rotate(-30 {cx - 24} {cy - 34})"/>')
    backf = face(c.t(cx, cy + 10, "GH", 34, "b8", "#5B3A06", "middle") + c.t(cx, cy + 32, "RANK", 11, "m", "#5B3A06", "middle", extra='letter-spacing="3"'))
    c.add(f'<g class="coin"><g class="cf" style="transform-origin:{cx}px {cy}px">{front}</g><g class="cb" style="transform-origin:{cx}px {cy}px">{backf}</g>'
          f'<rect class="edge" x="{cx - 5}" y="{cy - r}" width="10" height="{2 * r + 6}" rx="3" fill="#9C6A12"/></g>'
          + c.t(cx, 330, "RANK " + rank, 15, "m", BUTTER, "middle", extra='letter-spacing="3"') +
          c.t(cx, 352, "GitHub developer rank", 12, "m", MUTED, "middle"))
    c.sample_tag(d["sample"], 598, 54)
    c.css.append(".cb,.edge{opacity:0}.coin{}")
    c.anim(".ib{animation:grow 12s infinite both;transform-box:view-box}"
           "@keyframes grow{0%{transform:scaleY(0)}8%{transform:scaleY(1.06)}11%,90%{transform:scaleY(1)}98%,100%{transform:scaleY(0)}}"
           ".pop{animation:pp 12s infinite both;transform-box:view-box}"
           "@keyframes pp{0%,8%{transform:scale(0);opacity:0}12%{transform:scale(1.25);opacity:1}15%,90%{transform:scale(1);opacity:1}96%,100%{transform:scale(0);opacity:0}}"
           ".coin{animation:bob2 4s ease-in-out infinite}@keyframes bob2{50%{transform:translateY(-6px)}}"
           ".cf{animation:cf 12s infinite both}.cb{animation:cb 12s infinite both}.edge{animation:ed 12s infinite both}"
           "@keyframes cf{0%,41%{transform:scaleX(1)}46%,95%{transform:scaleX(0)}100%{transform:scaleX(1)}}"
           "@keyframes cb{0%,45%{transform:scaleX(0);opacity:1}50%,91.5%{transform:scaleX(1);opacity:1}96%,100%{transform:scaleX(0);opacity:1}}"
           "@keyframes ed{0%,44%{opacity:0}46%{opacity:1}47.5%,94%{opacity:0}95.5%{opacity:1}97%,100%{opacity:0}}")
    return c.finish()


# ───────────────────────── 4b. languages donut ─────────────────────────
def card_langs(d):
    c = Card("langs", 630, 470)
    c.add(c.t(32, 54, "Most Used Languages", 28, "b8") + c.t(32, 78, "by bytes across public repos", 13, "m", MUTED))
    langs = d["langs"][:5]
    rest = sum(b for _, b, _ in d["langs"][5:])
    L = [(n, b) for n, b, _ in langs] + ([("Other", rest)] if rest else [])
    tot = sum(b for _, b in L) or 1
    cx, cy, rx, ry, ix, iy, hgt = 168, 262, 128, 62, 66, 30, 28
    pts = lambda a, rr_x, rr_y, yy: (cx + rr_x * math.cos(a), yy + rr_y * math.sin(a))

    def arc(a0, a1, rx_, ry_, yy, steps=None):
        steps = steps or max(2, int(abs(a1 - a0) / math.radians(4)) + 1)
        return [pts(a0 + (a1 - a0) * k / steps, rx_, ry_, yy) for k in range(steps + 1)]

    P = lambda L_: " ".join(f"{x:.1f},{y:.1f}" for x, y in L_)
    a, sl = -math.pi / 2, []
    for i, (n, b) in enumerate(L):
        a1 = a + 2 * math.pi * b / tot
        col = LANG_COLORS[i % 6]
        top = arc(a, a1, rx, ry, cy) + arc(a1, a, ix, iy, cy)
        walls = ""
        # outer wall: portion with sin>0 (front half, angles 0..pi)
        s0, s1 = max(a, 0), min(a1, math.pi)
        for k in range(-1, 2):  # handle wrap-around
            lo, hi = max(a, k * 2 * math.pi), min(a1, k * 2 * math.pi + math.pi)
            if hi > lo:
                up = arc(lo, hi, rx, ry, cy)
                dn = arc(hi, lo, rx, ry, cy + hgt)
                walls += f'<polygon points="{P(up + dn)}" fill="{shade(col, -.38)}"/>'
        # inner back wall (angles pi..2pi, sin<0)
        for k in range(-1, 3):
            lo, hi = max(a, math.pi + k * 2 * math.pi), min(a1, 2 * math.pi + k * 2 * math.pi)
            if hi > lo:
                up = arc(lo, hi, ix, iy, cy)
                dn = arc(hi, lo, ix, iy, cy + hgt)
                walls += f'<polygon points="{P(up + dn)}" fill="{shade(col, -.55)}"/>'
        mid = (a + a1) / 2
        sl.append((n, b, col, walls, f'<polygon points="{P(top)}" fill="{col}" stroke="{BG}" stroke-width="1.2" stroke-linejoin="round"/>', mid))
        a = a1
    # inner walls first, then outer walls, then tops
    out = []
    for i, (n, b, col, walls, topf, mid) in enumerate(sl):
        dx, dy = math.cos(mid) * 10, math.sin(mid) * 5
        out.append(f'<g class="sl sl{min(i, 1) if i == 0 else 2}" style="animation-delay:{i * .14:.2f}s"><g>{walls}{topf}</g></g>')
    c.add(f'<ellipse cx="{cx}" cy="{cy + hgt + 14}" rx="{rx + 26}" ry="{ry + 14}" fill="#000" opacity=".35"/>' + "".join(out))
    c.add(c.t(cx, cy + 6, L[0][0], 15, "b7", TEXT, "middle") + c.t(cx, cy + 24, f"{L[0][1] / tot * 100:.0f}%", 12, "m", MUTED, "middle"))
    for i, (n, b) in enumerate(L):
        y = 150 + i * 44
        col = LANG_COLORS[i % 6]
        c.add(f'<g class="fu" style="--d:{.4 + i * .1:.2f}s"><circle cx="362" cy="{y - 6}" r="7" fill="{col}"/>'
              + c.t(382, y, n, 19, "b7") + c.t(598, y, f"{b / tot * 100:.1f}%", 15, "m", MUTED, "end")
              + f'<rect x="362" y="{y + 12}" width="236" height="5" rx="2.5" fill="#1C1E22"/>{rrect(362, y + 12, 236 * b / tot, 5, 2.5, col)}</g>')
    c.sample_tag(d["sample"], 598, 54)
    c.anim(".sl{animation:drop 10s infinite both;transform-box:view-box}"
           "@keyframes drop{0%{transform:translateY(-140px);opacity:0}8%{opacity:1}14%{transform:translateY(0)}17%{transform:translateY(-7px)}20%,90%{transform:translateY(0);opacity:1}96%,100%{transform:translateY(-140px);opacity:0}}"
           ".sl0{animation-name:drop0}"
           "@keyframes drop0{0%{transform:translateY(-140px);opacity:0}8%{opacity:1}14%{transform:translateY(0)}17%{transform:translateY(-7px)}20%{transform:translateY(0);opacity:1}34%,62%{transform:translateY(-16px);opacity:1}72%,90%{transform:translateY(0);opacity:1}96%,100%{transform:translateY(-140px);opacity:0}}"
           ".fu{animation:fu .8s cubic-bezier(.2,.8,.2,1) both;animation-delay:var(--d)}@keyframes fu{from{opacity:0;transform:translateX(14px)}}")
    return c.finish()


# ───────────────────────── 5. streak ─────────────────────────
def card_streak(d):
    c = Card("streak", 1280, 300)
    cur, lon = d["cur"], d["longest"]
    cn = cur[2] if cur else 0
    ln = lon[2] if lon else 0
    rng = lambda r: f"{fmt_date(r[0], r[0].year != r[1].year)} – {fmt_date(r[1])}" if r else "no streak yet"
    cols = [213, 640, 1067]
    c.add(f'<line x1="426" y1="48" x2="426" y2="252" stroke="{BORDER}"/><line x1="853" y1="48" x2="853" y2="252" stroke="{BORDER}"/>')
    # total
    c.add(c.t(cols[0], 138, fnum(d["total_all"]), 64, "b8", TANG, "middle", cls="fu")
          + c.t(cols[0], 184, "Total Contributions", 20, "b7", TEXT, "middle")
          + c.t(cols[0], 212, f"{fmt_date(d['created'])} – Present", 14, "m", MUTED, "middle"))
    # current (ring + flame)
    R = 82
    circ = 2 * math.pi * R
    pct = clamp(cn / ln, 0, 1) if ln else 0
    c.defs.append(f'<linearGradient id="fl" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{TANG}"/><stop offset=".6" stop-color="{BUTTER}"/><stop offset="1" stop-color="#FFF3C4"/></linearGradient>')
    c.add(f'<circle cx="{cols[1]}" cy="130" r="{R}" fill="none" stroke="#1C1E22" stroke-width="10"/>'
          f'<circle class="pr" cx="{cols[1]}" cy="130" r="{R}" fill="none" stroke="{TANG}" stroke-width="10" stroke-linecap="round" '
          f'stroke-dasharray="{circ * pct:.1f} {circ:.1f}" transform="rotate(-90 {cols[1]} 130)" style="--c:{circ:.1f};--p:{circ * pct:.1f}"/>'
          f'<g class="flame" style="transform-origin:{cols[1]}px 76px"><path transform="translate({cols[1] - 14} 50) scale(1.15)" '
          f'd="M12 1c.5 3.5-1.5 5-3 7-1.8 2.3-3 4.2-3 7a9 9 0 0 0 18 0c0-3.2-1.7-5.2-3-7-.6 1.7-1.7 2.8-2.8 3.2C18 8 15 5 12 1z" fill="url(#fl)"/></g>'
          + c.t(cols[1], 150, str(cn), 56, "b8", TEXT, "middle", cls="fu") + c.t(cols[1], 176, "day streak", 15, "b7", MUTED, "middle")
          + c.t(cols[1], 232, "Current Streak", 20, "b7", TEXT, "middle") + c.t(cols[1], 258, rng(cur), 14, "m", MUTED, "middle"))
    # longest
    c.add(c.t(cols[2], 138, str(ln), 64, "b8", BUTTER, "middle", cls="fu") + c.t(cols[2], 184, "Longest Streak", 20, "b7", TEXT, "middle")
          + c.t(cols[2], 212, rng(lon), 14, "m", MUTED, "middle"))
    c.sample_tag(d["sample"], 1248, 32)
    c.css.append(".flame{}")
    c.anim(".pr{animation:pring 2s cubic-bezier(.3,.7,.2,1) both}@keyframes pring{from{stroke-dasharray:0 var(--c)}}"
           ".flame{animation:flick 1.4s ease-in-out infinite;transform-box:view-box}@keyframes flick{0%,100%{transform:scale(1,1) rotate(0)}30%{transform:scale(1.07,.95) rotate(-2.5deg)}60%{transform:scale(.95,1.08) rotate(2deg)}}"
           ".fu{animation:fu .9s cubic-bezier(.2,.8,.2,1) both}@keyframes fu{from{opacity:0;transform:translateY(12px)}}")
    return c.finish()


# ───────────────────────── 6. contribution tetris ─────────────────────────
def week_grid(d):
    """53x7 grid (Sunday-first columns) ending with today's week. Returns (start, {date: n})."""
    last_sun = TODAY - dt.timedelta(days=(TODAY.weekday() + 1) % 7)
    start = last_sun - dt.timedelta(days=52 * 7)
    return start, dict(d["days"])


def card_tetris(d):
    PITCH, SZ, x0, y0, D = 21, 17, 108, 214, 16.0
    c = Card("tetris", 1280, 405)
    start, vals = week_grid(d)
    cells = []
    for col in range(53):
        for row in range(7):
            day = start + dt.timedelta(days=col * 7 + row)
            if day > TODAY:
                continue
            cells.append((col, row, day, vals.get(day, 0)))
    thr = heat_thresholds([v for *_, v in cells])
    busiest = max(cells, key=lambda t: (t[3], t[2]))
    c.add(c.t(40, 46, "Contribution Tetris", 28, "b8") + c.t(40, 68, f"{fnum(d['year_total'])} contributions in the last year", 13, "m", MUTED))
    # legend
    lx = 1240 - (tw("More", 12, "m") + 6 * 20 + tw("Less", 12, "m") + 20)
    leg = c.t(lx, 50, "Less", 12, "m", MUTED) + "".join(rrect(lx + tw("Less", 12, "m") + 10 + i * 20, 39, 14, 14, 4, HEAT[i]) for i in range(6))
    c.add(leg + c.t(lx + tw("Less", 12, "m") + 10 + 6 * 20 + 6, 50, "More", 12, "m", MUTED))
    # month + weekday labels
    seen, ml = None, []
    for col in range(53):
        dd = start + dt.timedelta(days=col * 7)
        if dd.month != seen and (dd.day <= 7 or col == 0) and not (col == 0 and dd.day > 20):
            ml.append(c.t(x0 + col * PITCH, y0 - 10, dd.strftime("%b"), 12, "m", MUTED))
            seen = dd.month
    for r, nme in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        ml.append(c.t(x0 - 12, y0 + r * PITCH + 13, nme, 11, "m", MUTED, "end"))
    c.add("".join(ml))
    # crane
    rail = 92
    c.add(f'<rect x="72" y="{rail - 3}" width="1150" height="6" rx="3" fill="{BORDER}"/><rect x="72" y="{rail - 3}" width="1150" height="2" rx="1" fill="{BUTTER}" opacity=".25"/>'
          f'<rect x="68" y="{rail - 3}" width="9" height="82" rx="3" fill="#1C1E22" stroke="{BORDER}"/><rect x="1217" y="{rail - 3}" width="9" height="82" rx="3" fill="#1C1E22" stroke="{BORDER}"/>')
    dx_tro = 52 * PITCH
    held = HEAT[5]
    c.add(f'<g class="tro" style="--dx:{dx_tro}px"><g transform="translate({x0 + SZ / 2} {rail})">'
          f'<circle cx="-14" cy="-6" r="4.5" fill="#6B5416"/><circle cx="14" cy="-6" r="4.5" fill="#6B5416"/>'
          f'<rect x="-24" y="-9" width="48" height="20" rx="5" fill="{BUTTER}"/><rect x="-24" y="-9" width="48" height="6" rx="3" fill="#fff" opacity=".28"/>'
          f'<line x1="0" y1="11" x2="0" y2="38" stroke="{MUTED}" stroke-width="2"/>'
          f'<rect x="-15" y="36" width="30" height="5" rx="2.5" fill="#8A8277"/>'
          f'<path d="M-12.5 40v22q0 5 5 5M12.5 40v22q0 5-5 5" fill="none" stroke="#C9C1B6" stroke-width="3" stroke-linecap="round"/>'
          f'<rect x="{-SZ / 2}" y="{148 - rail}" width="{SZ}" height="{SZ}" rx="4" fill="{held}"/></g></g>')
    # cells
    p = lambda t: f"{t / D * 100:.3f}%"
    css = ""
    for col in range(53):
        dcol = col * 0.17
        tc = 13.0 - dcol
        css += (f"@keyframes kc{col}{{0%{{transform:translateY(var(--f)) scale(1);opacity:0;animation-timing-function:cubic-bezier(.55,0,.9,.6)}}"
                f"{p(.05)}{{opacity:1}}{p(.42)}{{transform:translateY(0) scale(1);animation-timing-function:ease-out}}"
                f"{p(.58)}{{transform:translateY(-5px) scale(1);animation-timing-function:ease-in}}{p(.72)}{{transform:translateY(0) scale(1);animation-timing-function:ease-out}}"
                f"{p(.8)}{{transform:translateY(-2px) scale(1);animation-timing-function:ease-in}}{p(.88)}{{transform:translateY(0) scale(1)}}"
                f"{p(tc)}{{transform:translateY(0) scale(1);opacity:1}}{p(tc + .35)}{{transform:translateY(0) scale(1.3);opacity:1}}"
                f"{p(tc + .8)},100%{{transform:translateY(0) scale(0);opacity:0}}}}.c{col}{{animation-name:kc{col}}}")
    out, mask = [], []
    for col, row, day, v in cells:
        x, y = x0 + col * PITCH, y0 + row * PITCH
        delay = col * 0.17 + (6 - row) * 0.04
        f = -(y - 148)
        out.append(f'<rect class="cell c{col}" style="--f:{f}px;--d:{delay:.2f}s" x="{x}" y="{y}" width="{SZ}" height="{SZ}" rx="4" fill="{heat_color(v, thr)}"/>')
        mask.append(f'<rect x="{x}" y="{y}" width="{SZ}" height="{SZ}" rx="4" fill="#fff"/>')
    c.add("".join(out))
    c.defs.append(f'<mask id="sm" maskUnits="userSpaceOnUse" x="{x0}" y="{y0}" width="{53 * PITCH}" height="{7 * PITCH}">{"".join(mask)}</mask>'
                  '<linearGradient id="swg" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".8"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.add(f'<g mask="url(#sm)"><rect class="sw" x="{x0 - 120}" y="{y0 - 8}" width="90" height="{7 * PITCH + 16}" fill="url(#swg)"/></g>')
    # today pulse
    tcol, trow = (TODAY - start).days // 7, (TODAY - start).days % 7
    tx, ty = x0 + tcol * PITCH, y0 + trow * PITCH
    c.add(f'<g class="cell c{tcol}" style="--f:{-(ty - 148)}px;--d:{tcol * .17 + (6 - trow) * .04 + .3:.2f}s"><rect class="ring" x="{tx - 1.5}" y="{ty - 1.5}" width="{SZ + 3}" height="{SZ + 3}" rx="5.5" fill="none" stroke="{BUTTER}" stroke-width="2"/></g>')
    # tooltip over the busiest day
    bc, br, bd, bv = busiest
    label = f"{bv} contributions · {fmt_date(bd, False)}"
    tw_ = tw(label, 13, "m") + 28
    bx = clamp(x0 + bc * PITCH + SZ / 2, 40 + tw_ / 2, 1240 - tw_ / 2)
    by = y0 + br * PITCH - 46
    c.add(f'<g class="tip" style="transform-origin:{x0 + bc * PITCH + SZ / 2}px {y0 + br * PITCH}px"><rect x="{bx - tw_ / 2:.1f}" y="{by}" width="{tw_:.1f}" height="32" rx="9" fill="#F3EEE6"/>'
          f'<path d="M{x0 + bc * PITCH + SZ / 2 - 6} {by + 32}h12l-6 8z" fill="#F3EEE6"/>' + c.t(bx, by + 21, label, 13, "m", INK, "middle") + "</g>")
    c.sample_tag(d["sample"], 1240, 74)
    c.css.append(".cell{animation-duration:16s;animation-iteration-count:infinite;animation-fill-mode:both;transform-box:fill-box;transform-origin:center;animation-delay:var(--d)}"
                 ".sw,.tip{opacity:0}.ring{transform-box:fill-box;transform-origin:center}.tip{opacity:1}")
    c.anim(css +
           f".tro{{animation:tro 16s infinite both}}@keyframes tro{{0%,0.5%{{transform:translateX(0)}}{p(9.0)}{{transform:translateX(var(--dx))}}{p(9.8)}{{transform:translateX(var(--dx))}}{p(11.2)},100%{{transform:translateX(0)}}}}"
           f".sw{{animation:sw 16s infinite both}}@keyframes sw{{0%,{p(10.1)}{{transform:skewX(-20deg) translateX(0);opacity:0}}{p(10.2)}{{opacity:1}}{p(12.6)}{{transform:skewX(-20deg) translateX(1380px);opacity:1}}{p(12.7)},100%{{transform:skewX(-20deg) translateX(1380px);opacity:0}}}}"
           f".tip{{animation:tip 16s infinite both}}@keyframes tip{{0%,{p(9.9)}{{opacity:0;transform:scale(.6)}}{p(10.3)}{{opacity:1;transform:scale(1.06)}}{p(10.5)},{p(12.9)}{{opacity:1;transform:scale(1)}}{p(13.2)},100%{{opacity:0;transform:scale(.8)}}}}"
           ".ring{animation:ring 1.6s ease-out infinite}@keyframes ring{from{transform:scale(1);opacity:1}to{transform:scale(1.9);opacity:0}}")
    return c.finish()


# ───────────────────────── 7. contribution activity (3D ribbon) ─────────────────────────
def card_activity(d):
    c = Card("activity", 1280, 470)
    days = d["days"][-60:]
    raw = [n for _, n in days]
    mx = max(max(raw), 1)
    sm = [(raw[max(i - 1, 0)] + 2 * raw[i] + raw[min(i + 1, 59)]) / 4 for i in range(60)]
    X0, X1, YB, DX, DY, HMAX = 80, 1150, 392, 44, -26, 215
    step = (X1 - X0) / 59
    xs = [X0 + i * step for i in range(60)]
    hs = [6 + HMAX * (v / mx) ** 0.85 for v in sm]
    ys = [YB - h for h in hs]
    ip = max(range(60), key=lambda i: (raw[i], i))
    tot, active = sum(raw), sum(1 for v in raw if v)
    c.add(c.t(40, 50, "Contribution Activity", 28, "b8") + c.t(40, 72, f"last 60 days · {fnum(tot)} contributions", 13, "m", MUTED))
    for i, (num, lab, col) in enumerate([(str(mx), "PEAK DAY", TANG), (f"{tot / 60:.1f}", "AVG / DAY", BUTTER), (f"{active}/60", "ACTIVE DAYS", SAGE)]):
        sx = 1240 - (2 - i) * 150
        c.add(c.t(sx, 52, num, 28, "b8", col, "end") + c.t(sx, 72, lab, 11, "m", MUTED, "end"))
    # floor grid
    g = [f'<polygon points="{X0},{YB} {X1},{YB} {X1 + DX},{YB + DY} {X0 + DX},{YB + DY}" fill="#14161A" stroke="{BORDER}"/>']
    for i in range(0, 60, 5):
        g.append(f'<line x1="{xs[i]:.1f}" y1="{YB}" x2="{xs[i] + DX:.1f}" y2="{YB + DY}" stroke="{BORDER}"/>')
    for k in (1, 2, 3):
        g.append(f'<line x1="{X0 + DX * k / 4:.1f}" y1="{YB + DY * k / 4:.1f}" x2="{X1 + DX * k / 4:.1f}" y2="{YB + DY * k / 4:.1f}" stroke="{BORDER}"/>')
    c.add("".join(g))
    c.defs.append(f'<linearGradient id="face" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{TANG}"/><stop offset=".55" stop-color="#B85C22"/><stop offset="1" stop-color="#3A2418" stop-opacity=".85"/></linearGradient>')
    roof = []
    for i in range(59):
        hn = ((hs[i] + hs[i + 1]) / 2 - 6) / HMAX
        col = mix(BUTTER, TANG, clamp(hn * 1.15, 0, 1))
        roof.append(f'<polygon points="{xs[i]:.1f},{ys[i]:.1f} {xs[i + 1]:.1f},{ys[i + 1]:.1f} {xs[i + 1] + DX:.1f},{ys[i + 1] + DY:.1f} {xs[i] + DX:.1f},{ys[i] + DY:.1f}" fill="{col}" stroke="{BG}" stroke-width=".5" stroke-linejoin="round"/>')
    face = f'<polygon points="{xs[0]:.1f},{YB} ' + " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys)) + f' {xs[-1]:.1f},{YB}" fill="url(#face)"/>'
    cap = f'<polygon points="{xs[-1]:.1f},{ys[-1]:.1f} {xs[-1] + DX:.1f},{ys[-1] + DY:.1f} {xs[-1] + DX:.1f},{YB + DY} {xs[-1]:.1f},{YB}" fill="#8A3F12"/>'
    c.add(f'<g class="rise">{"".join(roof)}{cap}{face}</g>')
    # date ticks
    tk = []
    for i in range(0, 60, 10):
        tk.append(c.t(xs[i], YB + 28, fmt_date(days[i][0], False), 12, "m", MUTED, "middle"))
    tk.append(c.t(xs[59], YB + 28, fmt_date(days[59][0], False), 12, "m", MUTED, "middle"))
    c.add("".join(tk))
    ridge = [(xs[i] + DX / 2, ys[i] + DY / 2) for i in range(60)]
    path = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in ridge)

    def dot(st):
        px, py = ridge[ip]
        if st:
            return f'<g><circle cx="{px:.1f}" cy="{py:.1f}" r="12" fill="{BUTTER}" opacity=".3"/><circle cx="{px:.1f}" cy="{py:.1f}" r="6" fill="#fff" stroke="{BUTTER}" stroke-width="3"/></g>'
        return (f'<g class="dotv"><animateMotion dur="10s" repeatCount="indefinite" path="{path}" keyPoints="0;0;1;1" keyTimes="0;0.24;0.94;1" calcMode="linear"/>'
                f'<circle r="12" fill="{BUTTER}" opacity=".3"/><circle r="6" fill="#fff" stroke="{BUTTER}" stroke-width="3"/></g>')
    c.live_still(dot)
    px, py = ridge[ip]
    lab = f"Peak · {raw[ip]} on {fmt_date(days[ip][0], False)}"
    wlab = tw(lab, 13, "m") + 28
    bx = clamp(px, 40 + wlab / 2, 1240 - wlab / 2)
    c.add(f'<g class="ptag" style="transform-origin:{px:.1f}px {py - 16:.1f}px"><rect x="{bx - wlab / 2:.1f}" y="{py - 62:.1f}" width="{wlab:.1f}" height="32" rx="9" fill="{TEXT}"/>'
          f'<path d="M{px - 6:.1f} {py - 30:.1f}h12l-6 9z" fill="{TEXT}"/>' + c.t(bx, py - 41, lab, 13, "m", INK, "middle") + "</g>")
    c.sample_tag(d["sample"], 1240, 96)
    c.anim(f".rise{{transform-origin:0 {YB}px;animation:rise 10s infinite both}}"
           "@keyframes rise{0%{transform:scaleY(0)}18%{transform:scaleY(1.05)}23%,92%{transform:scaleY(1)}99%,100%{transform:scaleY(0)}}"
           ".dotv{animation:dv 10s infinite both}@keyframes dv{0%,22%{opacity:0}25%,94%{opacity:1}97%,100%{opacity:0}}"
           ".ptag{animation:pt 10s infinite both}@keyframes pt{0%,22%{opacity:0;transform:scale(.6)}26%{opacity:1;transform:scale(1.08)}29%,92%{opacity:1;transform:scale(1)}97%,100%{opacity:0;transform:scale(.8)}}")
    return c.finish()


# ───────────────────────── 8. trophy cabinet ─────────────────────────
METALS = {
    "GOLD": ("#7A5410", "#E6A92E", "#FFF3C4", "#FFD45C", BUTTER, "I"),
    "SILVER": ("#5E6168", "#9EA2AA", "#FFFFFF", "#C9CCD2", "#D9DCE1", "II"),
    "BRONZE": ("#5A2E14", "#B06A36", "#F3C08C", "#D08A52", "#E39A63", "III"),
}


def card_trophies(d):
    c = Card("trophies", 1280, 570)
    data = [("COMMITS", d["commits"], (300, 1000)), ("STARS", d["stars"], (20, 100)), ("PULL REQUESTS", d["prs"], (20, 100)),
            ("REPOS", d["repos"], (15, 40)), ("FOLLOWERS", d["followers"], (25, 100)), ("ISSUES", d["issues"], (10, 50)),
            ("YEARS ON GITHUB", d["years"], (2, 5))]
    c.add(c.t(40, 54, "Trophy Cabinet", 28, "b8") + c.t(40, 76, "ranked automatically: gold, silver or bronze by thresholds", 13, "m", MUTED))
    for k, (a, b, m, hi, _, _) in METALS.items():
        for st in (0, 1):
            c.defs.append(f'<linearGradient id="m{k}{st}" x1="0" y1="0" x2="1" y2="0" spreadMethod="repeat"><stop offset="0" stop-color="{a}"/><stop offset=".22" stop-color="{b}"/>'
                          f'<stop offset=".4" stop-color="{m}"/><stop offset=".55" stop-color="{hi}"/><stop offset=".8" stop-color="{b}"/><stop offset="1" stop-color="{a}"/>'
                          + ('<animateTransform attributeName="gradientTransform" type="translate" from="0 0" to="1 0" dur="5s" repeatCount="indefinite"/>' if st == 0 else '')
                          + '</linearGradient>')
    c.defs.append(f'<linearGradient id="cone" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{BUTTER}" stop-opacity=".26"/><stop offset="1" stop-color="{BUTTER}" stop-opacity="0"/></linearGradient>')
    xs = [640 + (i - 3) * 172 for i in range(7)]
    PT = 376

    def trophy(k, x, y, st, rank_no):
        g = f"url(#m{k}{1 if st else 0})"
        return (f'<g transform="translate({x} {y})"><path d="M-34 -130H34V-100C34 -72 20 -60 9 -53V-46H-9V-53C-20 -60 -34 -72 -34 -100Z" fill="{g}"/>'
                f'<ellipse cx="0" cy="-130" rx="34" ry="7" fill="{METALS[k][2]}" opacity=".65"/>'
                f'<path d="M-33 -121C-60 -121 -60 -90 -29 -84M33 -121C60 -121 60 -90 29 -84" fill="none" stroke="{g}" stroke-width="7" stroke-linecap="round"/>'
                f'<rect x="-8" y="-48" width="16" height="24" fill="{g}"/><path d="M-26 -24H26L31 -10H-31Z" fill="{g}"/><rect x="-36" y="-10" width="72" height="10" rx="3" fill="{g}"/>'
                f'<text x="0" y="-84" font-family="BG" font-weight="800" font-size="30" text-anchor="middle" fill="#fff" opacity=".45" transform="translate(0 1.5)">{rank_no}</text>'
                f'<text x="0" y="-84" font-family="BG" font-weight="800" font-size="30" text-anchor="middle" fill="#000" opacity=".4">{rank_no}</text></g>')

    items = []
    for i, ((name, v, (s, g_)), x) in enumerate(zip(data, xs)):
        k = "GOLD" if v >= g_ else "SILVER" if v >= s else "BRONZE"
        nxt = None if k == "GOLD" else (s if k == "BRONZE" else g_)
        pct = 1 if nxt is None else clamp(v / nxt, 0, 1)
        col = METALS[k][4]
        for ch in "I V".replace(" ", ""):
            pass
        c.chars["b8"] |= set("IVX0123456789")
        ped = (f'<polygon points="{x},{PT - 14} {x + 56},{PT} {x},{PT + 14} {x - 56},{PT}" fill="#2A2D33"/>'
               f'<polygon points="{x - 56},{PT} {x},{PT + 14} {x},{PT + 58} {x - 56},{PT + 44}" fill="#1E2024"/><polygon points="{x + 56},{PT} {x},{PT + 14} {x},{PT + 58} {x + 56},{PT + 44}" fill="#16181A"/>'
               f'<ellipse class="gl" style="animation-delay:{i * .3}s" cx="{x}" cy="{PT}" rx="42" ry="10" fill="{col}" opacity=".3"/>')
        cone = f'<polygon points="{x - 9},96 {x + 9},96 {x + 74},{PT} {x - 74},{PT}" fill="url(#cone)"/><rect x="{x - 15}" y="84" width="30" height="13" rx="5" fill="#2A2D33" stroke="{BORDER}"/><circle cx="{x}" cy="96" r="4" fill="{BUTTER}"/>'
        c.add(cone + ped)
        items.append((i, k, x, col, name, v, pct, nxt))
    c.live_still(lambda st: "".join(
        f'<g class="{"" if st else "tr"}" style="animation-delay:{i * .45}s">{trophy(k, x, PT - 30, st, METALS[k][5])}</g>' for i, k, x, *_ in items))
    for i, k, x, col, name, v, pct, nxt in items:
        c.add(c.t(x, PT + 92, name, 11, "m", MUTED, "middle", extra='letter-spacing="1.5"') + c.t(x, PT + 124, fnum(v), 26, "b8", col, "middle")
              + f'<rect x="{x - 52}" y="{PT + 138}" width="104" height="6" rx="3" fill="#1C1E22"/><rect class="pb" style="animation-delay:{.5 + i * .1:.1f}s;transform-origin:{x - 52}px 0" x="{x - 52}" y="{PT + 138}" width="{104 * pct:.1f}" height="6" rx="3" fill="{col}"/>'
              + c.t(x, PT + 164, f"{k} · MAX" if nxt is None else f"{k} · next {fnum(nxt)}", 10, "m", MUTED, "middle"))
    c.sample_tag(d["sample"], 1240, 54)
    c.anim(".tr{animation:flt 4s ease-in-out infinite}@keyframes flt{50%{transform:translateY(-8px)}}"
           ".gl{animation:glow 4s ease-in-out infinite}@keyframes glow{50%{opacity:.12}}"
           ".pb{animation:pbg 1.4s cubic-bezier(.2,.8,.2,1) both;transform-box:fill-box;transform-origin:left}@keyframes pbg{from{transform:scaleX(0)}}")
    return c.finish()


# ───────────────────────── 9. achievements (hex badges) ─────────────────────────
ACH = {  # slug -> (name, glyph drawn in a 24x24 box)
    "pull-shark": ("Pull Shark", '<path d="M4 19C5 10 10 5 18 4c-.6 4-1.8 7-4 9l7 6z"/><circle cx="14" cy="8.5" r=".9" fill="#1B1713" stroke="none"/>'),
    "quickdraw": ("Quickdraw", '<path d="M13.5 2.5 5 13.5h6l-1 8 9-11.5h-6z"/>'),
    "yolo": ("YOLO", '<rect x="4" y="4" width="16" height="16" rx="4"/><circle cx="9" cy="9" r="1.3" fill="#1B1713"/><circle cx="15" cy="15" r="1.3" fill="#1B1713"/><circle cx="12" cy="12" r="1.3" fill="#1B1713"/>'),
    "galaxy-brain": ("Galaxy Brain", '<path d="M12 4c-3 0-5 2-5 4.5-1.7.5-3 2-3 4s1.3 3.5 3 4c.5 2 2.3 3.5 5 3.5s4.5-1.500 5-3.500c1.700-.5 3-2 3-4s-1.300-3.500-3-4C17 6 15 4 12 4zM12 5v14M8.500 10c1.500 0 2.500 1 3.500 2"/>'),
    "pair-extraordinaire": ("Pair Extraordinaire", '<circle cx="8.500" cy="9" r="3.500"/><circle cx="15.500" cy="9" r="3.500"/><path d="M3 20c0-3.500 2.500-5.500 5.500-5.500S14 16.500 14 20M10 20c0-3.500 2.500-5.500 5.500-5.500S21 16.500 21 20"/>'),
    "starstruck": ("Starstruck", '<path d="m12 3 2.700 5.600 6.100.9-4.400 4.300 1 6.100L12 17l-5.400 2.900 1-6.100-4.400-4.300 6.100-.9z"/>'),
    "arctic-code-vault-contributor": ("Arctic Code Vault", '<path d="M12 3v18M4.200 7.500l15.600 9M19.800 7.500l-15.600 9M9.500 4.500 12 6.500l2.500-2M9.500 19.500 12 17.500l2.500 2"/>'),
    "public-sponsor": ("Public Sponsor", '<path d="M12 20.500C4 14.500 3 10 6 7.200c2.300-2 5 -.8 6 1.300 1-2.100 3.700-3.300 6-1.300 3 2.800 2 7.300-6 13.300z"/>'),
    "heart-on-your-sleeve": ("Heart On Your Sleeve", '<path d="M12 20.500C4 14.500 3 10 6 7.200c2.300-2 5 -.8 6 1.300 1-2.100 3.700-3.300 6-1.300 3 2.800 2 7.300-6 13.300z"/>'),
    "open-sourcerer": ("Open Sourcerer", '<path d="M5 19 15 9M13 5l1 2.500L16.500 8.500 14 9.500 13 12l-1-2.500L9.500 8.500 12 7.500zM18 13l.6 1.400L20 15l-1.400.6L18 17l-.6-1.400L16 15l1.400-.6z"/>'),
    "mars-2020-contributor": ("Mars 2020", '<circle cx="12" cy="12" r="5"/><ellipse cx="12" cy="12" rx="9.500" ry="3.200" transform="rotate(-25 12 12)"/>'),
    "developer-program-member": ("Developer Program", '<path d="m9 7-5 5 5 5M15 7l5 5-5 5M13.500 5l-3 14"/>'),
    "github-pro": ("GitHub Pro", '<path d="m12 3 8 6-8 12L4 9z"/><path d="M4 9h16"/>'),
    "highlight": ("Highlight", '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.500 2.500M15.500 15.500 18 18M18 6l-2.500 2.500M8.500 15.500 6 18"/><circle cx="12" cy="12" r="2.500"/>'),
}
DEFAULT_GLYPH = '<path d="m12 3 7 5v8l-7 5-7-5V8z"/>'


def pretty(slug):
    return ACH.get(slug, (slug.replace("-", " ").title(), None))[0]


def card_achievements(d):
    ach = d["achievements"] or [("pull-shark", 2)]
    per = 8
    rows = [ach[i:i + per] for i in range(0, len(ach), per)]
    H = 118 + len(rows) * 196
    c = Card("achievements", 1280, H)
    c.add(c.t(40, 54, "GitHub Achievements", 28, "b8") + c.t(40, 76, f"{len(ach)} badge{'s' if len(ach) != 1 else ''} unlocked", 13, "m", MUTED))
    pal = [TANG, BUTTER, SAGE, BLUSH]
    css, idx = "", 0
    for r, row in enumerate(rows):
        n = len(row)
        for j, (slug, tier) in enumerate(row):
            cx = 640 + (j - (n - 1) / 2) * 150
            cy = 190 + r * 196
            col = pal[idx % 4]
            R = 58
            hexp = " ".join(f"{cx + R * math.cos(math.radians(60 * k - 90)):.1f},{cy + R * math.sin(math.radians(60 * k - 90)):.1f}" for k in range(6))
            R2 = R - 9
            hex2 = " ".join(f"{cx + R2 * math.cos(math.radians(60 * k - 90)):.1f},{cy + R2 * math.sin(math.radians(60 * k - 90)):.1f}" for k in range(6))
            gid = f"hg{idx}"
            c.defs.append(f'<linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{shade(col, .25)}"/><stop offset="1" stop-color="{shade(col, -.3)}"/></linearGradient>')
            glyph = ACH.get(slug, (None, DEFAULT_GLYPH))[1] or DEFAULT_GLYPH
            chip = ""
            if tier > 1:
                c.chars["m"] |= set(f"x{tier}")
                chip = (f'<g class="chip" style="animation-delay:{idx * .14 + .8:.2f}s"><rect x="{cx + 20}" y="{cy + 26}" width="38" height="24" rx="12" fill="{BG}" stroke="{col}" stroke-width="2"/>'
                        + c.t(cx + 39, cy + 43, f"x{tier}", 13, "m", col, "middle") + "</g>")
            c.add(f'<g class="hi" style="animation-delay:{idx * .14:.2f}s;transform-origin:{cx}px {cy}px"><g class="hf" style="animation-delay:{3 + idx * .7:.1f}s;transform-origin:{cx}px {cy}px">'
                  f'<polygon points="{hexp}" fill="url(#{gid})" stroke="{shade(col, .45)}" stroke-width="2" stroke-linejoin="round"/>'
                  f'<polygon points="{hex2}" fill="#1B1713" opacity=".88" stroke="{col}" stroke-width="1.5" stroke-linejoin="round"/>'
                  f'<g transform="translate({cx - 22} {cy - 22}) scale(1.83)" fill="{col}" stroke="{col}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" fill-opacity=".25">{glyph}</g></g>{chip}</g>'
                  + c.t(cx, cy + R + 28, pretty(slug), 15, "b7", TEXT, "middle"))
            idx += 1
    c.sample_tag(d["sample"], 1240, 54)
    c.anim(".hi{animation:spinin 1s cubic-bezier(.2,1.4,.4,1) both}@keyframes spinin{from{transform:rotate(-200deg) scale(0);opacity:0}}"
           ".hf{animation:flip 9s ease-in-out infinite}@keyframes flip{0%,10%{transform:scaleX(1)}14%{transform:scaleX(.04)}18%,100%{transform:scaleX(1)}}"
           ".chip{animation:pp .6s cubic-bezier(.2,1.6,.4,1) both}@keyframes pp{from{transform:scale(0)}}.chip{transform-box:fill-box;transform-origin:center}")
    return c.finish()


# ───────────────────────── 10. competitive programming ─────────────────────────
def shine(c, cid, x, y, w, h, delay):
    gid = f"sh{cid}"
    c.defs.append(f'<linearGradient id="{gid}" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".45"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    return f'<rect class="shine" style="animation-delay:{delay}s" x="{x - w}" y="{y - 10}" width="{w * .5:.0f}" height="{h + 20}" fill="url(#{gid})"/>'


def card_cp(d):
    c = Card("cp", 1280, 380)
    c.add(c.t(40, 54, "Competitive Programming", 28, "b8") + c.t(40, 76, "problem solving across the major judges", 13, "m", MUTED))
    cw, ch, gap, y0 = 289, 248, 20, 100
    for i, p in enumerate(CFG["platforms"]):
        x = 32 + i * (cw + gap)
        cid = f"cp{i}"
        c.defs.append(f'<clipPath id="{cid}"><rect x="{x}" y="{y0}" width="{cw}" height="{ch}" rx="18"/></clipPath>')
        ink = INK
        body = (f'<rect x="{x}" y="{y0}" width="{cw}" height="{ch}" rx="18" fill="{p["color"]}"/>'
                f'<g clip-path="url(#{cid})">' + logo(p["slug"], x + cw - 170, y0 + ch - 190, 220, ink, 'opacity=".13"')
                + shine(c, i, x, y0, 90, ch, 0.8 + i * .6).replace('class="shine"', f'class="shine" transform="skewX(-16)"') + '</g>'
                + logo(p["slug"], x + 24, y0 + 26, 26, ink) + c.t(x + 60, y0 + 47, p["name"], 21, "b8", ink)
                + c.t(x + 24, y0 + 134, p["big"], 68, "b8", ink) + c.t(x + 24, y0 + 164, p["label"], 17, "b7", mix(ink, p["color"], .25))
                + c.t(x + 24, y0 + 190, p["sub"], 13, "m", mix(ink, p["color"], .2))
                + f'<rect x="{x + 24}" y="{y0 + 208}" width="{cw - 48}" height="8" rx="4" fill="{ink}" opacity=".2"/>'
                + f'<rect class="pb" style="animation-delay:{.4 + i * .15:.2f}s;transform-origin:{x + 24}px 0" x="{x + 24}" y="{y0 + 208}" width="{(cw - 48) * p["pct"]:.1f}" height="8" rx="4" fill="{ink}"/>')
        c.add(f'<g class="fl" style="animation-delay:{i * .5}s">{body}</g>')
    c.anim(".fl{animation:fl 5s ease-in-out infinite}@keyframes fl{50%{transform:translateY(-6px)}}"
           ".shine{animation:sh 5s ease-in-out infinite}@keyframes sh{0%,35%{transform:skewX(-16deg) translateX(0)}70%,100%{transform:skewX(-16deg) translateX(520px)}}"
           ".pb{animation:pbg 1.4s cubic-bezier(.2,.8,.2,1) both;transform-box:fill-box;transform-origin:left}@keyframes pbg{from{transform:scaleX(0)}}")
    return c.finish()


# ───────────────────────── 11. pinned-repo style project cards ─────────────────────────
WM = 'opacity=".1"'


def card_project(i, p):
    c = Card(f"project-{i + 1}", 630, 270, bg=False)
    col = p["color"]
    c.defs.append(f'<clipPath id="pc"><rect x="0" y="0" width="630" height="270" rx="18"/></clipPath>'
                  '<linearGradient id="psh" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".42"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.add(f'<g class="fl" style="animation-delay:{i * .4}s"><rect width="630" height="270" rx="18" fill="{col}"/>'
          f'<g clip-path="url(#pc)">{logo(p["tech"][0], 400, 40, 260, INK, WM)}<rect class="shine" x="-120" y="-10" width="70" height="290" fill="url(#psh)" transform="skewX(-16)" style="animation-delay:{i * .5}s"/></g>')
    # repo icon + name + Public chip
    c.add(f'<g transform="translate(30 28) scale(1.15)" fill="none" stroke="{INK}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.500v-15A2.500 2.500 0 0 1 6.500 2H20v20H6.500a2.500 2.500 0 0 1 0-5H20"/></g>')
    nm = p["name"]
    ns = min(30, 400 / tw(nm, 1, "b8"))
    c.add(c.t(66, 54, nm, ns, "b8", INK))
    pw = tw("Public", 12, "m") + 26
    c.add(f'<rect x="{600 - pw}" y="31" width="{pw}" height="26" rx="13" fill="none" stroke="{INK}" stroke-width="1.6"/>' + c.t(600 - pw / 2, 49, "Public", 12, "m", INK, "middle"))
    for k, line in enumerate(wrap(p["desc"], 19, "b5", 566, 2)):
        c.add(c.t(30, 106 + k * 28, line, 19, "b5", INK))
    # language pill + tech chips
    lw = tw(p["lang"], 13, "m") + 44
    c.add(f'<rect x="30" y="196" width="{lw}" height="40" rx="20" fill="{INK}" opacity=".88"/><circle cx="52" cy="216" r="6" fill="{p["lang_color"]}"/>' + c.t(66, 221, p["lang"], 13, "m", TEXT))
    chips = []
    for k, s in enumerate(p["tech"][:5]):
        x = 600 - 40 - (len(p["tech"][:5]) - 1 - k) * 48
        chips.append(f'<g class="chp" style="animation-delay:{.5 + k * .12:.2f}s"><rect x="{x}" y="196" width="40" height="40" rx="12" fill="#F3EEE6"/>'
                     + logo(s, x + 9, 205, 22, brand_ink(ICONS[s]["hex"])) + "</g>")
    c.add("".join(chips) + "</g>")
    c.anim(".fl{animation:fl 6s ease-in-out infinite}@keyframes fl{50%{transform:translateY(-5px)}}"
           ".shine{animation:sh 6s ease-in-out infinite}@keyframes sh{0%,40%{transform:skewX(-16deg) translateX(0)}80%,100%{transform:skewX(-16deg) translateX(900px)}}"
           ".chp{animation:cp .6s cubic-bezier(.2,1.6,.4,1) both;transform-box:fill-box;transform-origin:center}@keyframes cp{from{transform:scale(0);opacity:0}}")
    return c.finish()


# ───────────────────────── 12. link buttons + footer ─────────────────────────
def on_dark(h):
    return mix(h, "#FFFFFF", 0.6) if lum(h) < 0.2 else h


def card_button(lk):
    c = Card("btn-" + lk["slug"], 180, 72, bg=False)
    c.defs.append(f'<linearGradient id="ug" x1="0" x2="1"><stop offset="0" stop-color="{TANG}"/><stop offset=".5" stop-color="{BUTTER}"/><stop offset="1" stop-color="{SAGE}"/></linearGradient>'
                  '<filter id="gw" x="-20%" y="-300%" width="140%" height="700%"><feGaussianBlur stdDeviation="3"/></filter>')
    nm = lk["name"]
    sz = min(16, 100 / tw(nm, 1, "b7"))
    tx = 20 + 28 + 10
    total = 28 + 10 + tw(nm, sz, "b7")
    x0 = (180 - total) / 2
    c.add(f'<rect x="1" y="1" width="178" height="70" rx="14" fill="{BG}" stroke="{BORDER}"/>'
          f'<g class="lg">{logo(lk["slug"], x0, 20, 28, on_dark(ICONS[lk["slug"]]["hex"]))}</g>' + c.t(x0 + 38, 40, nm, sz, "b7", TEXT)
          + f'<rect class="gl" x="24" y="55" width="132" height="3" rx="1.5" fill="url(#ug)" filter="url(#gw)"/><rect x="24" y="55" width="132" height="3" rx="1.5" fill="url(#ug)"/>'
          f'<rect class="gs" x="24" y="55" width="30" height="3" rx="1.5" fill="#fff" opacity=".85"/>')
    c.anim(".gl{animation:gp 2.6s ease-in-out infinite}@keyframes gp{50%{opacity:.35}}"
           ".gs{animation:gs 2.6s ease-in-out infinite}@keyframes gs{0%{transform:translateX(0);opacity:0}15%{opacity:.85}85%{opacity:.85}100%{transform:translateX(102px);opacity:0}}"
           ".lg{animation:lg 3.2s ease-in-out infinite}@keyframes lg{50%{transform:translateY(-3px)}}")
    return c.finish()


FOOTER = "Thanks for stopping by — let's build something that scales."


def card_footer(d):
    c = Card("footer", 1280, 96)
    size = 22
    cw = FACE["m"].w("M", size)
    x = (1280 - cw * (len(FOOTER) + 2)) / 2
    c.add(c.t(x, 57, "$", size, "m", TANG))
    c.live_still(lambda st: typewriter(c, x + cw * 2, 57, size, [FOOTER], [TEXT], hold=4.0, tps=0.055, dps=0.02, static=st))
    return c.finish()


# ───────────────────────── README ─────────────────────────
def write_readme():
    u = CFG["username"]
    img = lambda n, w="100%", alt="": f'<img src="profile/cards/{n}.svg" width="{w}" alt="{esc(alt or n)}" />'
    lines = ['<div align="center">', "",
             img("header", alt=f"{CFG['name']} · GitHub profile"), "<br/>",
             f'<a href="https://github.com/{u}"><img src="https://komarev.com/ghpvc/?username={u}&amp;label=Profile%20views&amp;color=FF8A3D&amp;style=for-the-badge" alt="Profile views" /></a>',
             "<br/><br/>", img("about", alt="About me as a chat"), "<br/>", img("stack", alt="Tech stack"), "<br/>",
             img("stats", "49%", "GitHub stats") + " " + img("langs", "49%", "Most used languages"), "<br/>",
             img("streak", alt="Contribution streak"), "<br/>", img("tetris", alt="Contribution Tetris"), "<br/>",
             img("activity", alt="Contribution activity, last 60 days"), "<br/>", img("trophies", alt="Trophy cabinet"), "<br/>",
             img("achievements", alt="GitHub achievements"), "<br/>", img("cp", alt="Competitive programming"), "<br/>"]
    for i in range(0, 4, 2):
        lines.append("".join(f'<a href="{CFG["projects"][j]["url"]}"><img src="profile/cards/project-{j + 1}.svg" width="49%" alt="{esc(CFG["projects"][j]["name"])}" /></a>' for j in (i, i + 1)))
        lines.append("<br/>")
    lines.append("".join(f'<a href="{esc(l["url"])}"><img src="profile/cards/btn-{l["slug"]}.svg" width="13.4%" alt="{esc(l["name"])}" /></a>' for l in CFG["links"]))
    lines += ["<br/>", img("footer", alt="Thanks for stopping by"), "", "</div>", ""]
    (ROOT.parent / "README.md").write_text("\n".join(lines), encoding="utf-8")


# ───────────────────────── main ─────────────────────────
def main():
    print("loading data…")
    d = load_data()
    print("rendering cards…" + (" (STATIC)" if STATIC else ""))
    for fn in (card_header, card_about, card_stack, card_stats, card_langs, card_streak, card_tetris, card_activity,
               card_trophies, card_achievements, card_cp):
        fn(d)
    for i, p in enumerate(CFG["projects"]):
        card_project(i, p)
    for lk in CFG["links"]:
        card_button(lk)
    card_footer(d)
    write_readme()
    print("done")


if __name__ == "__main__":
    main()
