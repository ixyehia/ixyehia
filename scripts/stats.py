import datetime as dt
import json
import os
import sys
import urllib.request

USER = os.environ.get("GH_USER", "ixyehia")
OUT = sys.argv[1] if len(sys.argv) > 1 else "dist"

ALIAS = {"C": "C / C++", "C++": "C / C++", "HLASM": "Assembly", "Stata": "Tcl"}
COLOR = {"C / C++": "#f34b7d"}
HIDE = {"Batchfile", "Makefile", "CMake", "Shell", "PowerShell"}

MONO = "SFMono-Regular, Consolas, 'Liberation Mono', Menlo, monospace"
SANS = "'Segoe UI', -apple-system, Helvetica, Arial, sans-serif"


def gql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        res = json.load(r)
    if "errors" in res:
        raise SystemExit(json.dumps(res["errors"]))
    return res["data"]


Q_USER = """query($login:String!){user(login:$login){createdAt
repositories(ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC,first:100){totalCount
nodes{name stargazerCount languages(first:20,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}}}"""

Q_YEAR = """query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){
contributionsCollection(from:$from,to:$to){totalCommitContributions
contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"""


def fetch():
    u = gql(Q_USER, {"login": USER})["user"]
    created = dt.datetime.fromisoformat(u["createdAt"].replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)
    days, commits, total = {}, 0, 0
    for year in range(created.year, now.year + 1):
        start = max(created, dt.datetime(year, 1, 1, tzinfo=dt.timezone.utc))
        end = min(now, dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc))
        c = gql(Q_YEAR, {"login": USER, "from": start.isoformat(), "to": end.isoformat()})["user"]["contributionsCollection"]
        commits += c["totalCommitContributions"]
        total += c["contributionCalendar"]["totalContributions"]
        for w in c["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
    langs = {}
    repos = u["repositories"]["nodes"]
    for r in repos:
        if r["name"].lower() == USER.lower():
            continue
        edges = [e for e in r["languages"]["edges"] if e["node"]["name"] not in HIDE]
        size = sum(e["size"] for e in edges)
        for e in edges:
            name = ALIAS.get(e["node"]["name"], e["node"]["name"])
            color = COLOR.get(name, e["node"]["color"] or "#8b949e")
            share, _ = langs.get(name, (0.0, color))
            langs[name] = (share + e["size"] / size, color)
    return {
        "created": created.date(),
        "today": now.date(),
        "days": days,
        "commits": commits,
        "total": total,
        "repos": u["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "langs": langs,
    }


def streaks(days, today):
    dates = sorted(days)
    longest = run = 0
    prev = None
    for d in dates:
        if days[d] > 0:
            cur = dt.date.fromisoformat(d)
            run = run + 1 if prev and (cur - prev).days == 1 else 1
            prev = cur
            longest = max(longest, run)
        else:
            prev = None
            run = 0
    current = 0
    day = today if days.get(today.isoformat(), 0) > 0 else today - dt.timedelta(days=1)
    while days.get(day.isoformat(), 0) > 0:
        current += 1
        day -= dt.timedelta(days=1)
    return current, longest


def card(w, h, title, sub, body):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0a0f1e"/><stop offset="1" stop-color="#121b36"/></linearGradient>
<linearGradient id="acc" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#22d3ee"/><stop offset="1" stop-color="#a78bfa"/></linearGradient>
<style>.t{{font-family:{SANS};font-size:16px;font-weight:600;fill:#e2e8f0}}.s{{font-family:{MONO};font-size:11px;fill:#64748b}}
.n{{font-family:{SANS};font-size:26px;font-weight:700;fill:#f8fafc}}.l{{font-family:{SANS};font-size:12px;fill:#94a3b8}}</style></defs>
<rect x="0.75" y="0.75" width="{w - 1.5}" height="{h - 1.5}" rx="14" fill="url(#bg)" stroke="#1f2a48" stroke-width="1.5"/>
<text x="24" y="36" class="t">{title}</text><text x="{w - 24}" y="36" text-anchor="end" class="s">{sub}</text>
{body}</svg>
'''


def stats_svg(d):
    cur, best = streaks(d["days"], d["today"])
    items = [
        (f'{d["total"]:,}', "contributions"),
        (f'{d["commits"]:,}', "commits"),
        (f"{best}d", "longest streak"),
        (f'{d["repos"]}', "public repos"),
    ]
    w, h = 480, 210
    body = []
    for i, (num, lab) in enumerate(items):
        x = 24 + i * 108
        body.append(f'<text x="{x}" y="88" class="n">{num}</text><text x="{x}" y="106" class="l">{lab}</text>')
    last = d["today"]
    weeks = []
    for k in range(52, 0, -1):
        end = last - dt.timedelta(days=7 * (k - 1))
        weeks.append(sum(d["days"].get((end - dt.timedelta(days=j)).isoformat(), 0) for j in range(7)))
    top = max(weeks) or 1
    bx, bw, base, bh = 24, (w - 48) / 52, 190, 44
    body.append(f'<line x1="{bx}" y1="{base + 0.5}" x2="{w - 24}" y2="{base + 0.5}" stroke="#1f2a48"/>')
    for i, v in enumerate(weeks):
        hh = max(2.0, bh * v / top) if v else 2.0
        fill = "url(#acc)" if v else "#1f2a48"
        body.append(f'<rect x="{bx + i * bw + 1:.2f}" y="{base - hh:.2f}" width="{bw - 2:.2f}" height="{hh:.2f}" rx="1.5" fill="{fill}"/>')
    body.append(f'<text x="24" y="{base - bh - 8}" class="s">weekly contributions, last 12 months</text>')
    sub = f"current streak {cur}d"
    return card(w, h, "GitHub activity", sub, "".join(body))


def langs_svg(d):
    items = sorted(d["langs"].items(), key=lambda kv: -kv[1][0])
    tot = sum(v[0] for _, v in items) or 1
    items = [(n, v[0] / tot, v[1]) for n, v in items]
    if len(items) > 6:
        rest = sum(p for _, p, _ in items[5:])
        items = items[:5] + [("Other", rest, "#475569")]
    w, h = 480, 210
    body = [f'<clipPath id="bar"><rect x="24" y="62" width="{w - 48}" height="10" rx="5"/></clipPath><g clip-path="url(#bar)">']
    x = 24.0
    for i, (n, p, c) in enumerate(items):
        ww = (w - 48) * p
        body.append(f'<rect x="{x:.2f}" y="62" width="{ww + 0.5:.2f}" height="10" fill="{c}"/>')
        x += ww
    body.append("</g>")
    for i, (n, p, c) in enumerate(items):
        cx = 24 + (i % 2) * 220
        cy = 108 + (i // 2) * 32
        body.append(f'<g><circle cx="{cx + 6}" cy="{cy - 4}" r="6" fill="{c}"/>'
                    f'<text x="{cx + 20}" y="{cy}" class="l" style="fill:#e2e8f0;font-size:13px">{n}</text>'
                    f'<text x="{cx + 196}" y="{cy}" text-anchor="end" class="s" style="font-size:12px">{p * 100:.1f}%</text></g>')
    return card(w, h, "Languages", "across my repositories", "".join(body))


def main():
    d = fetch()
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "stats.svg"), "w").write(stats_svg(d))
    open(os.path.join(OUT, "languages.svg"), "w").write(langs_svg(d))


if __name__ == "__main__":
    main()
