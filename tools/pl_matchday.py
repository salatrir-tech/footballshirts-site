#!/usr/bin/env python3
"""Premier League matchday generator.

Reads the openfootball football.json Premier League dataset (CC0 1.0),
computes the league table and matchday numbers from results only, and
writes one article page plus its graphics. No score is ever invented:
a match without a score in the data is treated as not played.
"""
import argparse
import html, json, os, re, sys, urllib.request
from datetime import datetime, timezone

DATA_URL = ("https://raw.githubusercontent.com/openfootball/football.json/"
            "master/{season}/en.1.json")
DATASET_NAME = "openfootball football.json, English Premier League"
LICENCE = "CC0 1.0 Universal (public domain dedication)"
AUTHOR = "Younes El Mouhtafid"
CONTACT = "salatrir@gmail.com"


def fetch(season):
    req = urllib.request.Request(DATA_URL.format(season=season),
                                headers={"User-Agent": "matchday-generator/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def matchday_no(round_label):
    m = re.search(r"(\d+)", round_label or "")
    return int(m.group(1)) if m else None


def _norm_score(m):
    """The dataset gives some scores as {"ft": [a, b]} and others as a bare [a, b]."""
    s = m.get("score")
    if isinstance(s, list) and len(s) == 2:
        m["score"] = {"ft": s}
    elif isinstance(s, tuple) and len(s) == 2:
        m["score"] = {"ft": list(s)}
    return m

def played(m):
    ft = (m.get("score") or {}).get("ft")
    return bool(ft and len(ft) == 2)


def table(matches):
    rows = {}
    for m in matches:
        if not played(m):
            continue
        a, b = m["team1"], m["team2"]
        ga, gb = m["score"]["ft"]
        for t in (a, b):
            rows.setdefault(t, {"team": t, "p": 0, "w": 0, "d": 0, "l": 0,
                                "gf": 0, "ga": 0, "pts": 0, "form": []})
        ra, rb = rows[a], rows[b]
        ra["p"] += 1; rb["p"] += 1
        ra["gf"] += ga; ra["ga"] += gb
        rb["gf"] += gb; rb["ga"] += ga
        if ga > gb:
            ra["w"] += 1; rb["l"] += 1; ra["pts"] += 3; ra["form"].append("W"); rb["form"].append("L")
        elif ga < gb:
            rb["w"] += 1; ra["l"] += 1; rb["pts"] += 3; rb["form"].append("W"); ra["form"].append("L")
        else:
            ra["d"] += 1; rb["d"] += 1; ra["pts"] += 1; rb["pts"] += 1
            ra["form"].append("D"); rb["form"].append("D")
    out = list(rows.values())
    for r in out:
        r["gd"] = r["gf"] - r["ga"]
        r["form"] = r["form"][-5:]
    out.sort(key=lambda r: (-r["pts"], -r["gd"], -r["gf"], r["team"]))
    return out


def matchday_stats(matches, md):
    sel = [m for m in matches if matchday_no(m.get("round")) == md]
    done = [m for m in sel if played(m)]
    goals = sum(m["score"]["ft"][0] + m["score"]["ft"][1] for m in done)
    home = sum(1 for m in done if m["score"]["ft"][0] > m["score"]["ft"][1])
    away = sum(1 for m in done if m["score"]["ft"][0] < m["score"]["ft"][1])
    draws = len(done) - home - away
    cs = sum(1 for m in done if m["score"]["ft"][0] == 0) + sum(1 for m in done if m["score"]["ft"][1] == 0)
    biggest = None
    for m in done:
        ga, gb = m["score"]["ft"]
        margin = abs(ga - gb)
        if margin and (biggest is None or margin > biggest[0]):
            biggest = (margin, m)
    return {"played": len(done), "scheduled": len(sel), "goals": goals,
            "home": home, "away": away, "draws": draws, "clean_sheets": cs,
            "biggest": biggest}


def per_matchday_goals(matches):
    totals = {}
    for m in matches:
        md = matchday_no(m.get("round"))
        if md and played(m):
            totals[md] = totals.get(md, 0) + m["score"]["ft"][0] + m["score"]["ft"][1]
    return dict(sorted(totals.items()))


def short(name):
    return re.sub(r"\s+(FC|AFC)$", "", name).strip()


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def svg_table(rows, md, accent):
    w, rh, top = 620, 26, 54
    h = top + rh * len(rows) + 34
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Premier League table after matchday {md}">',
             f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
             f'<text x="16" y="26" font-family="Helvetica,Arial,sans-serif" font-size="17" font-weight="700" fill="#141821">Premier League table after matchday {md}</text>',
             f'<text x="16" y="44" font-family="Helvetica,Arial,sans-serif" font-size="11.5" fill="#5a6270">Played P W D L GF GA GD Pts</text>']
    for i, r in enumerate(rows):
        y = top + i * rh
        if i % 2 == 0:
            parts.append(f'<rect x="10" y="{y-17}" width="{w-20}" height="{rh}" fill="#f7f8fa"/>')
        parts.append(f'<text x="16" y="{y}" font-family="Helvetica,Arial,sans-serif" font-size="13" fill="#141821">{i+1}. {esc(short(r["team"]))}</text>')
        parts.append(f'<text x="430" y="{y}" font-family="Helvetica,Arial,sans-serif" font-size="12.5" fill="#5a6270" text-anchor="end">{r["p"]}  {r["w"]}  {r["d"]}  {r["l"]}  {r["gf"]}  {r["ga"]}  {r["gd"]:+d}  <tspan font-weight="700" fill="{accent}">{r["pts"]}</tspan></text>')
    parts.append(f'<text x="16" y="{h-10}" font-family="Helvetica,Arial,sans-serif" font-size="11" fill="#5a6270">Computed from results in the openfootball football.json dataset (CC0 1.0).</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_goals(totals, accent):
    if not totals:
        return ""
    mdmax = max(totals)
    vals = [totals.get(i, 0) for i in range(1, mdmax + 1)]
    w, h, pad, bh = 620, 210, 34, 140
    top = max(vals) or 1
    bw = (w - 2 * pad) / len(vals)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Goals scored per matchday">',
             f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
             f'<text x="16" y="24" font-family="Helvetica,Arial,sans-serif" font-size="15" font-weight="700" fill="#141821">Goals scored per matchday</text>']
    for i, v in enumerate(vals, start=1):
        x = pad + (i - 1) * bw
        bh_px = (v / top) * bh
        y = 40 + (bh - bh_px)
        parts.append(f'<rect x="{x+2:.1f}" y="{y:.1f}" width="{bw-4:.1f}" height="{bh_px:.1f}" fill="{accent}" opacity="0.85"/>')
        if i % 3 == 0 or i == 1 or i == len(vals):
            parts.append(f'<text x="{x+bw/2:.1f}" y="{h-22}" font-family="Helvetica,Arial,sans-serif" font-size="10.5" fill="#5a6270" text-anchor="middle">{i}</text>')
        parts.append(f'<text x="{x+bw/2:.1f}" y="{y-4:.1f}" font-family="Helvetica,Arial,sans-serif" font-size="9.5" fill="#5a6270" text-anchor="middle">{v}</text>')
    parts.append(f'<text x="16" y="{h-6}" font-family="Helvetica,Arial,sans-serif" font-size="10.5" fill="#5a6270">Matchday number along the bottom; total goals above each bar.</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_form(rows, accent):
    top6 = rows[:6]
    if not top6:
        return ""
    w, rh, top = 620, 30, 46
    h = top + rh * len(top6) + 24
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Recent form of the top six">',
             f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
             f'<text x="16" y="26" font-family="Helvetica,Arial,sans-serif" font-size="15" font-weight="700" fill="#141821">Recent form, top six (oldest to newest)</text>']
    for i, r in enumerate(top6):
        y = top + i * rh
        parts.append(f'<text x="16" y="{y+4}" font-family="Helvetica,Arial,sans-serif" font-size="12.5" fill="#141821">{esc(short(r["team"]))}</text>')
        for j, f in enumerate(r["form"]):
            x = 300 + j * 30
            colour = {"W": accent, "D": "#9aa2ad", "L": "#c9553f"}[f]
            parts.append(f'<rect x="{x}" y="{y-12}" width="24" height="18" rx="3" fill="{colour}"/>')
            parts.append(f'<text x="{x+12}" y="{y+1}" font-family="Helvetica,Arial,sans-serif" font-size="11" fill="#ffffff" text-anchor="middle">{f}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


SITES = {
    "footballshirts": {
        "domain": "footballshirts.me.uk",
        "brand": "Football Shirts",
        "accent": "#0b6b3a",
        "css": "/style.css",
        "nav": '<a href="/">Home</a><a href="/articles/">Articles</a><a href="/designs.html">Designs</a><a href="/about.html">About</a>',
    },
    "allthingsfootie": {
        "domain": "allthingsfootie.co.uk",
        "brand": "All Things Footie",
        "accent": "#8c1c2b",
        "css": "/style.css",
        "nav": '<a href="/">Home</a><a href="/articles/">Articles</a><a href="/designs.html">Designs</a><a href="/about.html">About</a>',
    },
}



def _pretty_date(iso):
    try:
        y, m, d = [int(x) for x in iso.split("-")]
        months = ["January","February","March","April","May","June","July","August","September","October","November","December"]
        return f"{d} {months[m-1]} {y}"
    except Exception:
        return iso


def _article_meta(path):
    s = open(path, encoding="utf-8", errors="replace").read()
    t = re.search(r"<title>(.*?)</title>", s, re.S)
    d = re.search(r'<meta name="description" content="([^"]*)"', s)
    dt = re.search(r'<meta name="date" content="([0-9]{4}-[0-9]{2}-[0-9]{2})"', s)
    return (html.unescape(t.group(1).strip()) if t else os.path.basename(path),
            (html.unescape(d.group(1).strip()) if d else ""),
            (dt.group(1) if dt else None))


def update_home_news(site, outdir, read_date):
    global OG_DIR
    OG_DIR = outdir
    """Rewrite the Latest news window on the home page from the newest published articles.

    The stamp is the date of the newest item, never today's date, so an empty day
    shows older items with their real dates instead of a fresh-looking stale window.
    """
    art_dir = os.path.join(outdir, "articles")
    if not os.path.isdir(art_dir):
        return
    items = []
    for f in sorted(os.listdir(art_dir)):
        if not f.endswith(".html") or f == "index.html":
            continue
        p = os.path.join(art_dir, f)
        title, desc, dt = _article_meta(p)
        if not dt:
            dt = datetime.fromtimestamp(os.path.getmtime(p), timezone.utc).strftime("%Y-%m-%d")
        items.append((dt, title, desc, f"/articles/{f}"))
    items.sort(key=lambda x: (x[0], x[3]), reverse=True)
    top = items[:4]
    if not top:
        return
    stamp = top[0][0]
    rows = "\n".join(
        f'  <li><time datetime="{d}">{_pretty_date(d)}</time>'
        f'<a href="{u}">{esc(t)}</a>'
        + (f'<span class="news-sum">{esc(s)}</span>' if s else "")
        + "</li>" for d, t, s, u in top)
    block = (f'<p class="news-stamp">Latest published: <time datetime="{stamp}">{_pretty_date(stamp)}</time></p>\n'
             f'<ul class="news-list">\n{rows}\n</ul>')
    home = os.path.join(outdir, "index.html")
    if not os.path.isfile(home):
        return
    s = open(home, encoding="utf-8").read()
    new, n = re.subn(r"(<!-- news:start -->).*?(<!-- news:end -->)",
                     lambda m: m.group(1) + "\n" + block + "\n" + m.group(2), s, flags=re.S)
    if n:
        open(home, "w", encoding="utf-8").write(new)


def update_index_and_sitemap(site, outdir, read_date):
    global OG_DIR
    OG_DIR = outdir
    cfg = SITES[site]
    art_dir = os.path.join(outdir, "articles")
    files = sorted([f for f in os.listdir(art_dir) if f.endswith(".html") and f != "index.html"],
                   key=lambda f: (0, -int(re.search(r"(\d+)", f).group(1))) if re.match(r"pl-matchday-\d+\.html$", f) else (1, f))
    items = []
    for f in files:
        path = os.path.join(art_dir, f)
        if re.match(r"pl-matchday-\d+\.html$", f):
            n = int(re.search(r"(\d+)", f).group(1))
            label = f"Premier League matchday {n}"
        else:
            m = re.search(r"<title>(.*?)</title>", open(path).read(), re.S)
            label = (m.group(1).strip() if m else f)
        items.append(f'<li><a href="/articles/{f}">{esc(label)}</a></li>')
    body = ("<h1>Articles</h1>\n"
            "<p>Buying guides, plus one page per Premier League matchday generated from the published results and updated after each round of fixtures. "
            "Every matchday page cites its data source and the date the data was read.</p>\n"
            "<ul>" + "".join(items) + "</ul>")
    open(os.path.join(art_dir, "index.html"), "w").write(
        page(site, "Articles", "Buying guides and Premier League matchday articles with the table and the numbers.", body, "/articles/"))
    urls = ["/", "/about.html", "/articles/", "/designs.html"] + [f"/articles/{f}" for f in files]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sm.append(f"  <url><loc>https://{cfg['domain']}{u}</loc></url>")
    sm.append("</urlset>")
    open(os.path.join(outdir, "sitemap.xml"), "w").write("\n".join(sm) + "\n")
    open(os.path.join(outdir, "robots.txt"), "w").write(
        f"User-agent: *\nAllow: /\n\nSitemap: https://{cfg['domain']}/sitemap.xml\n")

OG_DIR = None


def _og_image(c, canonical):
    slug = canonical.rstrip('/').rsplit('/', 1)[-1]
    if slug.endswith('.html'):
        slug = slug[:-5]
    if not slug:
        slug = 'index'
    if OG_DIR and os.path.exists(os.path.join(OG_DIR, 'og-%s.png' % slug)):
        return 'https://%s/og-%s.png' % (c['domain'], slug)
    return 'https://%s/og-default.png' % c['domain']


def page(site, title, desc, body, canonical):
    c = SITES[site]
    return f"""<!DOCTYPE html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="https://{c['domain']}{canonical}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="{esc(c['brand'])}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="https://{c['domain']}{canonical}">
<meta property="og:image" content="{_og_image(c, canonical)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{_og_image(c, canonical)}">
<link rel="stylesheet" href="{c['css']}">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
</head>
<body>
<header>
  <a class="brand" href="/">{c['brand']}</a>
  <nav>{c['nav']}</nav>
</header>
<main>
{body}
</main>
<footer>
<p>{c['brand']} is an independent site written by {AUTHOR}. Contact: <a href="mailto:{CONTACT}">{CONTACT}</a>. <a href="/about.html">About and disclosure</a></p>
</footer>
</body>
</html>
"""


def article_footballshirts(rows, st, md, totals, season, read_date):
    top = rows[0]; second = rows[1]
    biggest = st["biggest"]
    body = [f'<p class="lead">Matchday {md} of the {season} Premier League season is in the books: {st["played"]} matches with a result in the data, {st["goals"]} goals, and {top["team"]} on top of the table on {top["pts"]} points.</p>',
            '<h2>The table after matchday ' + str(md) + '</h2>',
            f'<figure><img src="/articles/md{md}-table.svg" alt="Premier League table after matchday {md}" width="620" height="600"><figcaption>Table computed from the results in the dataset; W D L and goals are season totals to date.</figcaption></figure>',
            '<h2>Goals, clean sheets and the shape of the matchday</h2>',
            f'<p>{st["goals"]} goals across {st["played"]} matches is {st["goals"]/max(st["played"],1):.2f} per game. The home side won {st["home"]}, the away side won {st["away"]}, and {st["draws"]} finished level. {st["clean_sheets"]} of the {st["played"]*2} team performances ended without conceding.</p>']
    if biggest:
        m = biggest[1]
        body.append(f'<p>The widest margin of the matchday was {esc(short(m["team1"]))} {m["score"]["ft"][0]}-{m["score"]["ft"][1]} {esc(short(m["team2"]))}.</p>')
    body += ['<h2>What that does to the table</h2>',
             f'<p>{esc(short(top["team"]))} lead on {top["pts"]} points from {top["p"]} games, with a goal difference of {top["gd"]:+d}. {esc(short(second["team"]))} are second on {second["pts"]} points. At the other end, {esc(short(rows[-1]["team"]))} have {rows[-1]["pts"]} points from {rows[-1]["p"]} games.</p>',
             '<figure><img src="/articles/md' + str(md) + '-goals.svg" alt="Goals scored per matchday" width="620" height="210"><figcaption>Goals per matchday across the season so far.</figcaption></figure>',
             '<h2>For your own Sunday game</h2>',
             '<p>Nothing in this table tells you how to play. What it does show, matchday after matchday, is how much of a season turns on the small things: the clean sheet that turns a defeat into a point, and the goal difference that separates two teams on the same points. If you play, those are the two numbers worth watching in your own games.</p>',
             '<p class="note">Kit and gear notes will appear here as separate articles, each with its own product and price check. This page is the numbers only.</p>']
    return body


def article_allthingsfootie(rows, st, md, totals, season, read_date):
    top = rows[0]
    movers = rows[:3]
    body = [f'<p class="lead">After matchday {md} of {season}, {esc(short(top["team"]))} sit top of the Premier League on {top["pts"]} points from {top["p"]} matches. Here is the table as the results stand, the form behind it, and the numbers that moved.</p>',
            '<h2>The table</h2>',
            f'<figure><img src="/articles/md{md}-table.svg" alt="Premier League table after matchday {md}" width="620" height="600"><figcaption>Every row computed from the results recorded in the dataset.</figcaption></figure>',
            '<h2>Form of the top six</h2>',
            f'<figure><img src="/articles/md{md}-form.svg" alt="Recent form of the top six clubs" width="620" height="260"><figcaption>Last five results, oldest on the left: W win, D draw, L defeat.</figcaption></figure>']
    lines = []
    for r in movers:
        f = "".join(r["form"]) or "-"
        lines.append(f'<li>{esc(short(r["team"]))}: {r["pts"]} points, goal difference {r["gd"]:+d}, last five {f}</li>')
    body.append('<ul>' + "".join(lines) + '</ul>')
    body += ['<h2>The matchday in numbers</h2>',
             f'<p>{st["played"]} matches played, {st["goals"]} goals, {st["home"]} home wins, {st["away"]} away wins and {st["draws"]} draws. That is {st["goals"]/max(st["played"],1):.2f} goals a game.</p>',
             '<figure><img src="/articles/md' + str(md) + '-goals.svg" alt="Goals scored per matchday" width="620" height="210"><figcaption>Goals per matchday so far this season.</figcaption></figure>',
             '<h2>How to read this page</h2>',
             '<p>The table is calculated from the results, not copied from a table feed, so it can differ from a live table until the dataset catches up with the latest matches. Where a match has no score in the data, it is left out of the table and counted as not played.</p>']
    return body


def build(site, season, outdir):
    global OG_DIR
    OG_DIR = outdir
    data = fetch(season)
    matches = data.get("matches", [])
    matches = [_norm_score(m) for m in matches]
    rows = table(matches)
    if not rows:
        print("no results in the dataset yet; nothing to publish")
        return 1
    done_mds = [matchday_no(m.get("round")) for m in matches if played(m)]
    md = max(d for d in done_mds if d)
    st = matchday_stats(matches, md)
    totals = per_matchday_goals(matches)
    read_date = datetime.now(timezone.utc).strftime("%d %B %Y")
    cfg = SITES[site]
    art_dir = os.path.join(outdir, "articles")
    os.makedirs(art_dir, exist_ok=True)
    open(os.path.join(art_dir, f"md{md}-table.svg"), "w").write(svg_table(rows, md, cfg["accent"]))
    open(os.path.join(art_dir, f"md{md}-goals.svg"), "w").write(svg_goals(totals, cfg["accent"]))
    if site == "allthingsfootie":
        open(os.path.join(art_dir, f"md{md}-form.svg"), "w").write(svg_form(rows, cfg["accent"]))

    if site == "footballshirts":
        title = f"Premier League matchday {md}: the table in numbers"
        desc = f"The Premier League table and the matchday {md} numbers, computed from published results."
        body = article_footballshirts(rows, st, md, totals, season, read_date)
    else:
        title = f"Premier League matchday {md}: table, form and the numbers"
        desc = f"The Premier League table, the form of the top six and the matchday {md} numbers, computed from published results."
        body = article_allthingsfootie(rows, st, md, totals, season, read_date)

    body = "\n".join(body)
    citation = (f'<p class="note">Source: <a href="{DATA_URL.format(season=season)}">{DATASET_NAME} {season} (en.1.json)</a>, '
                f'published under the {LICENCE}; data read on {read_date}. Table, form and goal totals are computed '
                f'from that file by this site. Written by {AUTHOR}, <a href="mailto:{CONTACT}">{CONTACT}</a>.</p>')
    body += "\n" + citation
    canonical = f"/articles/pl-matchday-{md}.html"
    html = page(site, title, desc, body, canonical)
    open(os.path.join(art_dir, f"pl-matchday-{md}.html"), "w").write(html)
    update_index_and_sitemap(site, outdir, read_date)
    update_home_news(site, outdir, read_date)
    print(f"{site}: wrote articles/pl-matchday-{md}.html (matchday {md}, {st['played']} results)")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True, choices=sorted(SITES))
    ap.add_argument("--season", default="2026-27")
    ap.add_argument("--outdir", default=".")
    a = ap.parse_args()
    sys.exit(build(a.site, a.season, a.outdir))
