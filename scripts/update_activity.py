#!/usr/bin/env python3
"""Generate the profile contribution and language card from GitHub data."""
import json, os, subprocess, urllib.request
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

USER = "sujitk-cyber"
ROOT = Path(__file__).resolve().parents[1]
QUERY = """
query {
  user(login: "sujitk-cyber") {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      nodes {
        isPrivate
        languages(first: 30, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""

def fetch():
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=json.dumps({"query": QUERY}).encode(),
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "User-Agent": "profile-card"},
        )
        with urllib.request.urlopen(req, timeout=30) as response:
            data = json.load(response)
    else:
        data = json.loads(subprocess.check_output(
            ["gh", "api", "graphql", "-f", "query=" + QUERY], text=True
        ))
    if data.get("errors"):
        raise RuntimeError(data["errors"])
    return data["data"]["user"]

def plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"

def render(user, dark=True):
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = {d["date"]: d["contributionCount"] for w in cal["weeks"] for d in w["contributionDays"]}
    today = datetime.now(ZoneInfo("America/Chicago")).date()
    ordered = sorted((datetime.fromisoformat(k).date(), v) for k, v in days.items()
                     if datetime.fromisoformat(k).date() <= today)
    longest = run = 0
    for _, count in ordered:
        run = run + 1 if count > 0 else 0
        longest = max(longest, run)
    cursor = today
    if days.get(cursor.isoformat(), 0) == 0:
        cursor -= timedelta(days=1)
    current = 0
    while days.get(cursor.isoformat(), 0) > 0:
        current += 1
        cursor -= timedelta(days=1)

    public = [r for r in user["repositories"]["nodes"] if not r["isPrivate"]]
    langs, colors = {}, {}
    excluded = {"CSS", "HTML", "TeX", "Makefile", "Dockerfile", "Shell", "CMake"}
    for repo in public:
        for e in repo["languages"]["edges"]:
            name = e["node"]["name"]
            if name in excluded:
                continue
            langs[name] = langs.get(name, 0) + e["size"]
            colors[name] = e["node"]["color"] or "#8b949e"
    total = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1])[:6]

    if dark:
        bg, border, fg, muted, accent, empty = "#161b22", "#30363d", "#f0f3f6", "#9da7b3", "#f0a3b8", "#262c36"
        palette = [empty, "#5c2333", "#843046", "#b54662", "#e888a3"]
    else:
        bg, border, fg, muted, accent, empty = "#ffffff", "#d0d7de", "#1f2328", "#59636e", "#500000", "#eaeef2"
        palette = [empty, "#efc6cf", "#d98da0", "#a9425c", "#500000"]

    s = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="840" height="274" viewBox="0 0 840 274" role="img" aria-labelledby="title desc">',
        '<title id="title">Sujit Kushalnagar on GitHub</title>',
        f'<desc id="desc">{cal["totalContributions"]} contributions in the last year, current streak {plural(current, "day")}, longest streak {plural(longest, "day")}.</desc>',
        f'<rect x="0.5" y="0.5" width="839" height="273" rx="12" fill="{bg}" stroke="{border}"/>',
        '<g font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif">',
    ]
    stats = [
        (str(cal["totalContributions"]), "Contributions in the last year"),
        (plural(current, "day"), "Current streak"),
        (plural(longest, "day"), "Longest streak, last year"),
        (str(len(public)), "Public repositories"),
    ]
    for i, (value, label) in enumerate(stats):
        x = 28 + i * 201
        s.append(f'<text x="{x}" y="47" font-size="28" font-weight="700" fill="{accent if i == 1 else fg}">{escape(value)}</text>')
        s.append(f'<text x="{x}" y="68" font-size="12" fill="{muted}">{escape(label)}</text>')
    s.append(f'<line x1="28" y1="86" x2="812" y2="86" stroke="{border}"/>')
    s.append(f'<text x="28" y="110" font-size="12" font-weight="600" fill="{fg}">Last 26 weeks</text>')

    # Last 26 week columns, laid out in two rows of 13? Use all dates horizontally.
    # Remove the above assumption and draw a compact horizontal grid.
    weeks = cal["weeks"][-26:]
    maximum = max([d["contributionCount"] for w in weeks for d in w["contributionDays"]] or [1]) or 1
    # The heatmap is generated below with coordinates computed for 26 columns and 7 rows.
    for wi, week in enumerate(weeks):
        for d in week["contributionDays"]:
            date = datetime.fromisoformat(d["date"]).date()
            row = (date.weekday() + 1) % 7
            c = d["contributionCount"]
            level = 0 if c == 0 or date > today else min(4, 1 + int(3 * (c - 1) / max(1, maximum - 1))) if maximum > 1 else (4 if c else 0)
            x = 28 + wi * 15
            y = 122 + row * 17
            s.append(f'<rect x="{x}" y="{y}" width="11" height="12" rx="2" fill="{palette[level]}"><title>{d["date"]}: {plural(c, "contribution")}</title></rect>')

    s.append(f'<line x1="438" y1="102" x2="438" y2="244" stroke="{border}"/>')
    s.append(f'<text x="464" y="110" font-size="12" font-weight="600" fill="{fg}">Languages in public projects</text>')
    bar_x = 464.0
    shown = sum(v for _, v in top) or 1
    s.append('<clipPath id="bar"><rect x="464" y="124" width="348" height="10" rx="5"/></clipPath><g clip-path="url(#bar)">')
    for name, size in top:
        width = 348 * size / shown
        s.append(f'<rect x="{bar_x:.2f}" y="124" width="{width:.2f}" height="10" fill="{colors[name]}"/>')
        bar_x += width
    s.append("</g>")
    for i, (name, size) in enumerate(top):
        x = 464 + (i % 2) * 178
        y = 160 + (i // 2) * 30
        s.append(f'<circle cx="{x + 5}" cy="{y - 4}" r="5" fill="{colors[name]}"/>')
        s.append(f'<text x="{x + 17}" y="{y}" font-size="13" fill="{fg}">{escape(name)}</text>')
        s.append(f'<text x="{x + 164}" y="{y}" text-anchor="end" font-size="12" fill="{muted}">{100 * size / total:.0f}%</text>')
    s.append(f'<text x="28" y="257" font-size="11" fill="{muted}">Updated {today.strftime("%b")} {today.day}, {today.year}</text>')
    s.append("</g></svg>")
    return "\n".join(s) + "\n"

def main():
    user = fetch()
    out = ROOT / "assets"
    out.mkdir(exist_ok=True)
    for name, dark in [("activity-dark.svg", True), ("activity-light.svg", False)]:
        (out / name).write_text(render(user, dark), encoding="utf-8")

if __name__ == "__main__":
    main()
