#!/usr/bin/env python3
"""Build the live profile cards from public GitHub stats.

Writes player-card.svg, missions.svg, achievements.svg and boss.svg into
OUT_DIR (default: dist). Standard library only, so the workflow needs no
install step. Reads GITHUB_TOKEN and LOGIN from the environment.
"""
import datetime as dt
import json
import math
import os
import sys
import urllib.request
from pathlib import Path

LOGIN = os.environ.get("LOGIN", "thisissufian")
OUT = Path(os.environ.get("OUT_DIR", "dist"))

# XP rules. The README "Controls" table quotes these, keep them in sync.
XP_CONTRIBUTION = 10
XP_STAR = 50
XP_FOLLOWER = 20
XP_REPO = 100

RANKS = [(20, "LEGEND"), (15, "MASTER"), (10, "ELITE"), (6, "VETERAN"), (3, "ADVENTURER"), (1, "ROOKIE")]

LIME, CYAN, PINK, GOLD, GREY, WHITE = "#b6ff3b", "#3be8ff", "#ff3b8b", "#ffd23b", "#8b949e", "#e6edf3"
RARITY = {"COMMON": WHITE, "RARE": CYAN, "EPIC": PINK, "LEGENDARY": GOLD}

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false, first: 100) {
      totalCount
      nodes { stargazerCount primaryLanguage { name } }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

DEFS = """  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#0d1117"/>
      <stop offset="1" stop-color="#141a2a"/>
    </linearGradient>
    <linearGradient id="xp" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#b6ff3b"/>
      <stop offset="1" stop-color="#3be8ff"/>
    </linearGradient>
    <linearGradient id="hp" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#ff3b8b"/>
      <stop offset="1" stop-color="#ff7a3b"/>
    </linearGradient>
    <pattern id="seg" width="12" height="14" patternUnits="userSpaceOnUse">
      <rect x="10" width="2" height="14" fill="#0d1117"/>
    </pattern>
    <filter id="glow" x="-20%" y="-50%" width="140%" height="200%">
      <feGaussianBlur stdDeviation="3" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <style>
      .px { font-family: 'Courier New', Consolas, monospace; font-weight: 700; }
      .lbl { fill: #8b949e; font-size: 12px; letter-spacing: 2px; }
      .val { fill: #e6edf3; font-size: 15px; }
      .bar { transform-box: fill-box; transform-origin: left; animation: fill 1.6s cubic-bezier(.2,.8,.2,1) both; }
      .d1 { animation-delay: .2s } .d2 { animation-delay: .35s } .d3 { animation-delay: .5s } .d4 { animation-delay: .65s } .d5 { animation-delay: .8s }
      @keyframes fill { from { transform: scaleX(0) } to { transform: scaleX(1) } }
      .pulse { animation: p 1.6s ease-in-out infinite; }
      @keyframes p { 0%,100% { opacity: .35 } 50% { opacity: 1 } }
      .blink { animation: bl 1s steps(1) infinite; }
      @keyframes bl { 50% { opacity: 0 } }
      .pop { transform-box: fill-box; transform-origin: center; animation: pop .5s cubic-bezier(.2,1.6,.4,1) both; }
      @keyframes pop { from { transform: scale(.85); opacity: 0 } to { transform: scale(1); opacity: 1 } }
    </style>
  </defs>"""


def fetch():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN is not set")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        payload = json.load(res)
    if payload.get("errors") or not payload.get("data", {}).get("user"):
        sys.exit(f"GitHub API error: {payload.get('errors')}")
    return payload["data"]["user"]


def stats(user):
    cal = user["contributionsCollection"]["contributionCalendar"]
    counts = [d["contributionCount"] for w in cal["weeks"] for d in w["contributionDays"]]
    repos = user["repositories"]

    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    # A streak survives until the day ends, so an empty "today" doesn't break it.
    tail = counts[:-1] if counts and counts[-1] == 0 else counts
    current = 0
    for c in reversed(tail):
        if not c:
            break
        current += 1

    s = {
        "contributions": cal["totalContributions"],
        "days": len(counts),
        "active_days": sum(1 for c in counts if c),
        "today": counts[-1] if counts else 0,
        "week_total": sum(counts[-7:]),
        "week_active": sum(1 for c in counts[-7:] if c),
        "best_day": max(counts, default=0),
        "streak": current,
        "longest_streak": longest,
        "followers": user["followers"]["totalCount"],
        "repos": repos["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos["nodes"]),
        "languages": len({r["primaryLanguage"]["name"] for r in repos["nodes"] if r["primaryLanguage"]}),
    }
    s["xp"] = (
        s["contributions"] * XP_CONTRIBUTION
        + s["stars"] * XP_STAR
        + s["followers"] * XP_FOLLOWER
        + s["repos"] * XP_REPO
    )
    # Level L starts at 100 * (L - 1)^2 XP.
    s["level"] = math.isqrt(s["xp"] // 100) + 1
    floor = 100 * (s["level"] - 1) ** 2
    s["xp_into"] = s["xp"] - floor
    s["xp_need"] = 100 * s["level"] ** 2 - floor
    s["rank"] = next(name for lvl, name in RANKS if s["level"] >= lvl)
    return s


def shell(width, height, title, right, body, right_fill=PINK, right_cls=""):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
{DEFS}
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="14" fill="url(#bg)"/>
  <path d="M1 35 V15 A14 14 0 0 1 15 1 H{width - 15} A14 14 0 0 1 {width - 1} 15 V35 Z" fill="#161b22"/>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="14" fill="none" stroke="#30363d" stroke-width="2"/>
  <text x="24" y="24" class="px" font-size="13" fill="{LIME}" letter-spacing="3">■ {title}</text>
  <text x="{width - 24}" y="24" class="px {right_cls}" font-size="13" fill="{right_fill}" text-anchor="end">{right}</text>
{body}
</svg>
"""


def bar_width(current, target, full):
    if target <= 0 or current <= 0:
        return 0
    return max(4, round(full * min(current, target) / target))


def player_card(s):
    xp_w = bar_width(s["xp_into"], s["xp_need"], 376)
    if s["xp_into"] / s["xp_need"] >= 0.7:
        hint = f'<text class="px pulse" x="376" y="62" font-size="12" fill="{LIME}" text-anchor="end">LEVEL UP SOON</text>'
    else:
        hint = f'<text class="px" x="376" y="62" font-size="12" fill="{GREY}" text-anchor="end">NEXT: LV. {s["level"] + 1}</text>'

    hud = [
        ("🔥 STREAK", f'{s["streak"]} DAY{"" if s["streak"] == 1 else "S"}', PINK),
        ("⚔️ BEST COMBO", f'x{s["best_day"]}', CYAN),
        ("⭐ STARS", f'{s["stars"]:,}', GOLD),
        ("👥 PARTY SIZE", f'{s["followers"]:,}', LIME),
    ]
    tiles = ""
    for i, (label, value, color) in enumerate(hud):
        x = 28 + i * 214
        tiles += f"""
    <g transform="translate({x},302)">
      <rect width="202" height="36" rx="6" fill="#161b22" stroke="#30363d"/>
      <text class="px lbl" x="12" y="23" font-size="11">{label}</text>
      <text class="px" x="190" y="24" font-size="15" fill="{color}" text-anchor="end">{value}</text>
    </g>"""

    body = f"""
  <g transform="translate(28,62)">
    <text class="px lbl" y="0">NAME</text>
    <text class="px val" y="20" font-size="20" fill="{LIME}" filter="url(#glow)">ABU SUFIAN</text>

    <text class="px lbl" y="52">CLASS</text>
    <text class="px val" y="72">Indie Game Dev / Systems Builder</text>

    <text class="px lbl" y="104">MAIN QUEST</text>
    <text class="px val" y="124">🔒 [CLASSIFIED] — unlocks at launch</text>

    <text class="px lbl" y="156">SIDE QUEST</text>
    <text class="px val" y="176">🏪 Kura — offline shop POS in Rust</text>

    <text class="px lbl" y="208">PARTY MEMBER</text>
    <text class="px val" y="228">🤖 Claude (support class, buffs: +∞ commits)</text>
  </g>

  <line x1="470" y1="56" x2="470" y2="286" stroke="#30363d" stroke-dasharray="4 4"/>

  <g transform="translate(496,62)">
    <text class="px lbl" y="0">LEVEL</text>
    <text class="px" y="0" x="376" font-size="14" fill="{CYAN}" text-anchor="end">LV. {s["level"]} · {s["rank"]}</text>
    <text class="px lbl" y="24">XP · {s["xp"]:,} THIS SEASON</text>
    <rect y="32" width="376" height="14" rx="3" fill="#21262d"/>
    <rect class="bar" y="32" width="{xp_w}" height="14" rx="3" fill="url(#xp)" filter="url(#glow)"/>
    <text class="px" y="62" font-size="12" fill="{GREY}">{s["xp_into"]:,} / {s["xp_need"]:,} XP</text>
    {hint}

    <g transform="translate(0,92)">
      <text class="px lbl" y="10">GDSCRIPT</text>
      <rect x="120" y="0" width="256" height="10" rx="2" fill="#21262d"/>
      <rect class="bar d1" x="120" y="0" width="230" height="10" rx="2" fill="#478cbf"/>

      <text class="px lbl" y="36">RUST</text>
      <rect x="120" y="26" width="256" height="10" rx="2" fill="#21262d"/>
      <rect class="bar d2" x="120" y="26" width="190" height="10" rx="2" fill="#dea584"/>

      <text class="px lbl" y="62">GAME FEEL</text>
      <rect x="120" y="52" width="256" height="10" rx="2" fill="#21262d"/>
      <rect class="bar d3" x="120" y="52" width="215" height="10" rx="2" fill="{PINK}"/>

      <text class="px lbl" y="88">SHIP SPEED</text>
      <rect x="120" y="78" width="256" height="10" rx="2" fill="#21262d"/>
      <rect class="bar d4" x="120" y="78" width="245" height="10" rx="2" fill="{LIME}"/>

      <text class="px lbl" y="114">SLEEP</text>
      <rect x="120" y="104" width="256" height="10" rx="2" fill="#21262d"/>
      <rect class="bar d5" x="120" y="104" width="40" height="10" rx="2" fill="{GREY}"/>
      <text class="px" x="168" y="114" font-size="11" fill="{GREY}">(debuffed)</text>
    </g>
  </g>
{tiles}"""
    return shell(900, 358, "PLAYER_CARD.EXE", "● ONLINE", body, right_cls="blink")


def missions(s, today):
    rows = [
        ("DAILY", PINK, "Land a contribution today", s["today"], 1),
        ("DAILY", PINK, "Combo: 5 contributions in one day", s["today"], 5),
        ("WEEKLY", CYAN, "Show up 4 days this week", s["week_active"], 4),
        ("WEEKLY", CYAN, "Stack 15 contributions this week", s["week_total"], 15),
        ("SEASON", GOLD, f'Reach LV. {s["level"] + 1}', s["xp_into"], s["xp_need"]),
    ]
    body = ""
    for i, (tag, color, title, cur, target) in enumerate(rows):
        y = 56 + i * 38
        done = cur >= target
        status = (
            f'<text class="px" x="844" y="15" font-size="12" fill="{LIME}" text-anchor="end" filter="url(#glow)">✔ CLEARED</text>'
            if done
            else f'<text class="px" x="844" y="15" font-size="12" fill="{GREY}" text-anchor="end">IN PROGRESS</text>'
        )
        body += f"""
  <g transform="translate(28,{y})">
    <rect width="70" height="22" rx="4" fill="none" stroke="{color}"/>
    <text class="px" x="35" y="15" font-size="11" fill="{color}" text-anchor="middle" letter-spacing="1">{tag}</text>
    <text class="px" x="86" y="16" font-size="14" fill="{WHITE if not done else GREY}">{title}</text>
    <rect x="430" y="6" width="200" height="10" rx="2" fill="#21262d"/>
    <rect class="bar d{i + 1}" x="430" y="6" width="{bar_width(cur, target, 200)}" height="10" rx="2" fill="{LIME if done else color}"/>
    <text class="px" x="642" y="15" font-size="12" fill="{GREY}">{min(cur, target):,}/{target:,}</text>
    {status}
  </g>"""
    return shell(900, 56 + len(rows) * 38 + 8, "DAILY_MISSIONS.EXE", f"SYNCED {today} UTC", body, right_fill=GREY)


def achievements(s):
    items = [
        ("🩸", "FIRST BLOOD", "COMMON", "Ship a public repo", s["repos"], 1),
        ("⚔️", "COMBO BREAKER", "RARE", "20 contributions in one day", s["best_day"], 20),
        ("💯", "CENTURION", "RARE", "100 contributions in a season", s["contributions"], 100),
        ("🔥", "ON FIRE", "EPIC", "Hold a 7-day streak", s["longest_streak"], 7),
        ("🗣️", "POLYGLOT", "RARE", "Ship in 3 languages", s["languages"], 3),
        ("⛏️", "GRINDER", "EPIC", "500 contributions in a season", s["contributions"], 500),
        ("⭐", "STAR COLLECTOR", "EPIC", "Earn 10 stars", s["stars"], 10),
        ("👑", "PARTY LEADER", "LEGENDARY", "Recruit 10 followers", s["followers"], 10),
    ]
    unlocked = sum(1 for *_, cur, target in items if cur >= target)
    body = ""
    for i, (icon, name, rarity, desc, cur, target) in enumerate(items):
        x = 24 + (i % 4) * 216
        y = 52 + (i // 4) * 124
        done = cur >= target
        color = RARITY[rarity]
        if done:
            frame = f'<rect width="204" height="112" rx="8" fill="#161b22" stroke="{color}" stroke-width="1.5"/>'
            state = f'<text class="px" x="192" y="101" font-size="11" fill="{LIME}" text-anchor="end">✔ UNLOCKED</text>'
        else:
            frame = '<rect width="204" height="112" rx="8" fill="#10151c" stroke="#30363d" stroke-dasharray="5 4"/>'
            state = f'<text class="px" x="192" y="101" font-size="11" fill="{GREY}" text-anchor="end">LOCKED</text>'
        body += f"""
  <g transform="translate({x},{y})"><g{' class="pop"' if done else ''}>
    {frame}
    <rect x="12" y="12" width="36" height="36" rx="6" fill="#0d1117" stroke="{color if done else '#30363d'}"/>
    <text x="30" y="37" font-size="20" text-anchor="middle" opacity="{1 if done else 0.45}">{icon if done else '🔒'}</text>
    <text class="px" x="58" y="28" font-size="13" fill="{color if done else GREY}">{name}</text>
    <text class="px" x="58" y="44" font-size="10" fill="{color}" letter-spacing="2" opacity="{1 if done else 0.6}">{rarity}</text>
    <text class="px" x="12" y="68" font-size="10.5" fill="{'#c9d1d9' if done else GREY}">{desc}</text>
    <rect x="12" y="78" width="180" height="6" rx="2" fill="#21262d"/>
    <rect class="bar" x="12" y="78" width="{bar_width(cur, target, 180)}" height="6" rx="2" fill="{color if done else GREY}"/>
    <text class="px" x="12" y="101" font-size="11" fill="{GREY}">{min(cur, target):,} / {target:,}</text>
    {state}
  </g></g>"""
    return shell(900, 312, "ACHIEVEMENTS.EXE", f"{unlocked} / {len(items)} UNLOCKED", body, right_fill=GOLD)


def boss(s):
    hp, full = s["days"] - s["active_days"], s["days"]
    width = bar_width(hp, full, 844)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="92" viewBox="0 0 900 92">
{DEFS}
  <rect x="1" y="1" width="898" height="90" rx="14" fill="url(#bg)" stroke="#30363d" stroke-width="2"/>
  <text class="px" x="28" y="30" font-size="14" fill="{PINK}" letter-spacing="2" filter="url(#glow)">☠ BOSS · THE EMPTY GRAPH</text>
  <text class="px" x="872" y="30" font-size="13" fill="{WHITE}" text-anchor="end">HP {hp:,} / {full:,}</text>
  <rect x="28" y="42" width="844" height="14" rx="3" fill="#21262d"/>
  <rect class="bar" x="28" y="42" width="{width}" height="14" rx="3" fill="url(#hp)"/>
  <rect x="28" y="42" width="844" height="14" rx="3" fill="url(#seg)"/>
  <text class="px lbl" x="28" y="76" font-size="11">EVERY DAY WITH A CONTRIBUTION DEALS 1 DAMAGE · {s["active_days"]:,} HITS LANDED THIS SEASON</text>
</svg>
"""


def main():
    s = stats(fetch())
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    OUT.mkdir(parents=True, exist_ok=True)
    cards = {
        "player-card.svg": player_card(s),
        "missions.svg": missions(s, today),
        "achievements.svg": achievements(s),
        "boss.svg": boss(s),
    }
    for name, svg in cards.items():
        (OUT / name).write_text(svg, encoding="utf-8")
    print(json.dumps(s, indent=2))


if __name__ == "__main__":
    main()
