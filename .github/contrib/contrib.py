#!/usr/bin/env python3
"""Draw a GitHub contribution graph with a water line above it, as animated SVGs.

Usage: contrib.py OUTDIR          real data (needs GITHUB_TOKEN and GH_LOGIN)
       contrib.py OUTDIR --demo   made-up data, for previewing the design

Writes contrib-dark.svg and contrib-light.svg. Both have a transparent
background, so GitHub's own page colour shows through.

Only the Python standard library is used.
"""
import datetime as dt
import json
import math
import os
import random
import sys
import urllib.request
from pathlib import Path

LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
          "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
SHADE = [0.10, 0.32, 0.54, 0.77, 1.0]
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
# text, muted text, accent (GitHub's own green, used for today only)
THEMES = {"dark": ("#f0f6fc", "#9198a1", "#3fb950"), "light": ("#1f2328", "#59636e", "#1a7f37")}

QUERY = """query($login:String!){user(login:$login){contributionsCollection{
contributionCalendar{totalContributions weeks{contributionDays{
date weekday contributionCount contributionLevel}}}}}}"""


# ---------- data ----------
def fetch(login, token):
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    api = os.environ.get("GITHUB_GRAPHQL_URL", "https://api.github.com/graphql")
    req = urllib.request.Request(api, body, {
        "Authorization": f"Bearer {token}", "Content-Type": "application/json",
        "User-Agent": "contrib-liquid"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors") or not (data.get("data") or {}).get("user"):
        sys.exit(f"GitHub API error: {data.get('errors') or 'user not found'}")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def demo():
    rnd, today = random.Random(7), dt.date.today()
    start = today - dt.timedelta(days=364 + (today.weekday() + 1) % 7)
    weeks, total, d = [], 0, start
    while d <= today:
        wd = (d.weekday() + 1) % 7
        if wd == 0 or not weeks:
            weeks.append({"contributionDays": []})
        busy = 0.35 + 0.35 * math.sin((d - start).days / 38) ** 2
        n = int(rnd.expovariate(0.16)) + 1 if rnd.random() < busy or (today - d).days < 5 else 0
        lvl = 0 if n == 0 else min(4, 1 + n // 6)
        weeks[-1]["contributionDays"].append({"date": d.isoformat(), "weekday": wd,
            "contributionCount": n, "contributionLevel": list(LEVELS)[lvl]})
        total += n
        d += dt.timedelta(days=1)
    return {"totalContributions": total, "weeks": weeks}


# ---------- drawing ----------
def smooth(points):
    """Smooth curve through equally spaced points."""
    d = f"M{points[0][0]:.1f} {points[0][1]:.1f}"
    for i in range(len(points) - 1):
        p0, p1 = points[max(i - 1, 0)], points[i]
        p2, p3 = points[i + 1], points[min(i + 2, len(points) - 1)]
        d += (f"C{p1[0] + (p2[0] - p0[0]) / 6:.1f} {p1[1] + (p2[1] - p0[1]) / 6:.1f} "
              f"{p2[0] - (p3[0] - p1[0]) / 6:.1f} {p2[1] - (p3[1] - p1[1]) / 6:.1f} "
              f"{p2[0]:.1f} {p2[1]:.1f}")
    return d


def render(cal, theme):
    fg, muted, accent = THEMES[theme]
    weeks = cal["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    today, best = days[-1], max(days, key=lambda d: d["contributionCount"])
    streak, tail = 0, days[::-1]
    if tail[0]["contributionCount"] == 0:   # today may simply not have started yet
        tail = tail[1:]
    for d in tail:
        if not d["contributionCount"]:
            break
        streak += 1

    W, H, S, Y0, SEA = 846, 300, 12.5, 156, 146
    pitch = (W - S) / (len(weeks) - 1)
    total, n_today = cal["totalContributions"], today["contributionCount"]

    # water height = contributions that week
    sums = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks]
    peak = max(max(sums), 1)
    pts = [(i * pitch + S / 2, SEA - 3 - 54 * math.sqrt(n / peak)) for i, n in enumerate(sums)]
    line = smooth([(0, pts[0][1])] + pts + [(W, pts[-1][1])])

    cols, months, seen, last_x, k = [], [], None, -99, 0
    for i, w in enumerate(weeks):
        x, rects = i * pitch, []
        for d in w["contributionDays"]:
            y, lv = Y0 + d["weekday"] * pitch, LEVELS[d["contributionLevel"]]
            paint = f'fill-opacity="{SHADE[lv]}"'
            if d is today:
                paint = f'fill="{accent}"' if lv else f'{paint} stroke="{accent}" stroke-width="2"'
            rects.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{S}" height="{S}" rx="3" {paint}/>')
        cols.append(f'<g class="col" style="animation-delay:{.4 + i * .05:.2f}s">{"".join(rects)}</g>')
        m = int(w["contributionDays"][0]["date"][5:7])
        if m != seen:
            if (seen is not None or w["contributionDays"][0]["date"][8:] <= "14") \
                    and x - last_x > 34 and x < W - 26:
                months.append(f'<text class="m{"" if k % 3 == 0 else " wide"}" x="{x:.1f}" y="{H - 8}">{MONTHS[m - 1]}</text>')
                last_x, k = x, k + 1
            seen = m

    word = "contribution" if total == 1 else "contributions"
    title = f"{total:,} {word} in the last year" if total else "No contributions in the last year yet"
    run = f'{streak:,} day{"" if streak == 1 else "s"}'
    bd = dt.date.fromisoformat(best["date"])
    top = f'{best["contributionCount"]:,} on {bd.day} {MONTHS[bd.month - 1]}'
    bits = [f'<tspan class="now">Today {n_today:,}</tspan>']
    if streak:
        bits.append(f"Streak {run}")
    if total:
        bits.append(f"Best {top}")
    gap = '<tspan dx="18">'
    stats = bits[0] + "".join(f"{gap}{b}</tspan>" for b in bits[1:])

    css = f"""
text{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif;fill:{muted}}}
.h{{font-size:20px;font-weight:600;fill:{fg}}}.st{{font-size:15px;text-anchor:end}}.m{{font-size:13px}}
.now{{fill:{accent};font-weight:600}}
.sea{{transform-origin:0 {SEA}px;animation:sea 3.2s cubic-bezier(.3,.1,.2,1) .2s both}}
@keyframes sea{{0%{{transform:scaleY(0)}}45%{{transform:scaleY(1.14)}}65%{{transform:scaleY(.93)}}83%{{transform:scaleY(1.03)}}100%{{transform:none}}}}
.col{{animation:col 1.5s ease-in-out both}}
@keyframes col{{0%,100%{{transform:none}}30%{{transform:translateY(-9px)}}62%{{transform:translateY(5px)}}82%{{transform:translateY(-2px)}}}}
@media (max-width:560px){{.h{{font-size:34px}}.st{{font-size:30px;text-anchor:start;transform:translate(-{W}px,42px)}}.m{{font-size:28px}}.wide{{display:none}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}"""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d"><title id="t">Contribution graph</title><desc id="d">{title}. Today {n_today:,}. Streak {run}. Best day {top}.</desc>
<style>{css}</style><defs><linearGradient id="w" gradientUnits="userSpaceOnUse" x1="0" y1="{SEA - 57}" x2="0" y2="{SEA}"><stop stop-color="{fg}" stop-opacity=".6"/><stop offset="1" stop-color="{fg}" stop-opacity=".1"/></linearGradient></defs>
<text class="h" x="0" y="30">{title}</text><text class="st" x="{W}" y="30">{stats}</text>
<g class="sea"><path fill="url(#w)" d="{line}V{SEA}H0z"/><path fill="none" stroke="{fg}" stroke-width="2" d="{line}"/></g>
<g fill="{fg}">{"".join(cols)}</g>
{"".join(months)}</svg>"""


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if "--demo" in sys.argv:
        calendar = demo()
    else:
        calendar = fetch(os.environ["GH_LOGIN"], os.environ["GITHUB_TOKEN"])
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for name in THEMES:
        (out / f"contrib-{name}.svg").write_text(render(calendar, name), encoding="utf-8")
    print(f"{calendar['totalContributions']} contributions written to {out}")
