#!/usr/bin/env python3
"""Daily auto-sync for Pushkar07-cloud profile SVG HUDs and README telemetry."""
import datetime
import json
import os
import re
import urllib.request

GH_USER = "Pushkar07-cloud"
LC_USER = "Pushkar-DSA"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
HEADERS_GH = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "pushkar-telemetry-sync",
}
if TOKEN:
    HEADERS_GH["Authorization"] = f"Bearer {TOKEN}"


def fetch_json(url, data=None, headers=None, timeout=20):
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode("utf-8") if data is not None else None,
        headers=headers or {},
        method="POST" if data is not None else "GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8")), r.headers


def get_github_stats():
    stats = {}
    try:
        user, _ = fetch_json(f"https://api.github.com/users/{GH_USER}", headers=HEADERS_GH)
        stats["public_repos"] = int(user.get("public_repos", 0))
        created = datetime.datetime.strptime(user["created_at"][:10], "%Y-%m-%d").date()
        today = datetime.date.today()
        years = today.year - created.year
        months = today.month - created.month
        days = today.day - created.day
        if days < 0:
            prev_month_end = today.replace(day=1) - datetime.timedelta(days=1)
            days += prev_month_end.day
            months -= 1
        if months < 0:
            months += 12
            years -= 1
        stats["uptime"] = f"{years} years, {months} months, {days} days"
    except Exception as e:
        print(f"[warn] github user fetch failed: {e}")

    try:
        _, hdrs = fetch_json(f"https://api.github.com/repos/{GH_USER}/DSA-CPP/commits?per_page=1", headers=HEADERS_GH)
        link = hdrs.get("Link", "")
        m = re.search(r'[?&]page=(\d+)>;\s*rel="last"', link)
        if m:
            stats["dsa_commits"] = int(m.group(1))
    except Exception as e:
        print(f"[warn] dsa-cpp commit count failed: {e}")

    if TOKEN:
        try:
            q = {
                "query": f'query {{ user(login: "{GH_USER}") {{ contributionsCollection {{ contributionCalendar {{ totalContributions }} }} }} }}'
            }
            g, _ = fetch_json(
                "https://api.github.com/graphql",
                data=q,
                headers={**HEADERS_GH, "Content-Type": "application/json"},
            )
            total = (
                g.get("data", {})
                .get("user", {})
                .get("contributionsCollection", {})
                .get("contributionCalendar", {})
                .get("totalContributions")
            )
            if isinstance(total, int) and total > 0:
                stats["contribs"] = total
        except Exception as e:
            print(f"[warn] github graphql contribs failed: {e}")
    return stats


def get_leetcode_stats():
    q = {
        "query": (
            f'query {{ matchedUser(username: "{LC_USER}") {{ '
            "submitStatsGlobal { acSubmissionNum { difficulty count submissions } } "
            "badges { displayName } } }"
        )
    }
    try:
        res, _ = fetch_json(
            "https://leetcode.com/graphql",
            data=q,
            headers={
                "Content-Type": "application/json",
                "Referer": f"https://leetcode.com/u/{LC_USER}/",
                "User-Agent": "Mozilla/5.0",
            },
        )
        mu = res.get("data", {}).get("matchedUser")
        if not mu:
            return {}
        ac = {item["difficulty"]: item for item in mu["submitStatsGlobal"]["acSubmissionNum"]}
        badges = [b["displayName"] for b in (mu.get("badges") or [])]
        return {
            "total": int(ac["All"]["count"]),
            "submissions": int(ac["All"]["submissions"]),
            "easy": int(ac["Easy"]["count"]),
            "medium": int(ac["Medium"]["count"]),
            "hard": int(ac["Hard"]["count"]),
            "badges": badges,
        }
    except Exception as e:
        print(f"[warn] leetcode fetch failed: {e}")
        return {}


def patch_file(path, fn):
    with open(path, "r", encoding="utf-8") as f:
        old = f.read()
    new = fn(old)
    if new != old:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new)
        print(f"[updated] {path}")
        return True
    print(f"[unchanged] {path}")
    return False


def main():
    gh = get_github_stats()
    lc = get_leetcode_stats()
    today_str = datetime.date.today().isoformat()
    print("GH:", gh)
    print("LC:", lc)

    def upd_hero(s):
        if "total" in lc:
            s = re.sub(r"LEETCODE:\s*\d+\s*SOLVED", f"LEETCODE: {lc['total']} SOLVED", s)
        if "contribs" in gh:
            s = re.sub(r"\d+\s*CONTRIBS / YR", f"{gh['contribs']} CONTRIBS / YR", s)
        return s

    def upd_cap(s):
        if "total" in lc:
            s = re.sub(r">\d+\s*AC<", f">{lc['total']} AC<", s)
        if "dsa_commits" in gh:
            s = re.sub(r"\(\d+\s*commits\)", f"({gh['dsa_commits']} commits)", s)
        return s

    def upd_lc(s):
        if not lc:
            return s
        tot = max(1, lc["total"])
        ew = max(8, round(198 * lc["easy"] / tot))
        mw = max(8, round(198 * lc["medium"] / tot))
        hw = max(8, round(198 * lc["hard"] / tot))
        s = re.sub(r'(font-size="44"[^>]*>)\d+(</text>)', rf"\g<1>{lc['total']}\g<2>", s)
        s = re.sub(r"\d+\s+accepted submissions", f"{lc['submissions']} accepted submissions", s)
        if "dsa_commits" in gh:
            s = re.sub(r"\d+\s+DSA-CPP commits", f"{gh['dsa_commits']} DSA-CPP commits", s)
        s = re.sub(
            r'(>EASY</text>\s*<text[^>]*>)\d+(</text>\s*<rect[^>]*/>\s*<rect[^>]*width=")\d+(")',
            rf"\g<1>{lc['easy']}\g<2>{ew}\g<3>",
            s,
        )
        s = re.sub(
            r'(>MEDIUM</text>\s*<text[^>]*>)\d+(</text>\s*<rect[^>]*/>\s*<rect[^>]*width=")\d+(")',
            rf"\g<1>{lc['medium']}\g<2>{mw}\g<3>",
            s,
        )
        s = re.sub(
            r'(>HARD</text>\s*<text[^>]*>)\d+(</text>\s*<rect[^>]*/>\s*<rect[^>]*width=")\d+(")',
            rf"\g<1>{lc['hard']}\g<2>{hw}\g<3>",
            s,
        )
        return s

    def upd_log(s):
        if "dsa_commits" in gh:
            s = re.sub(r"— \d+ commits ·", f"— {gh['dsa_commits']} commits ·", s)
        if "total" in lc:
            s = re.sub(r"· \d+ LeetCode solved", f"· {lc['total']} LeetCode solved", s)
        s = re.sub(r"last:\s*\d{4}-\d{2}-\d{2}", f"last: {today_str}", s)
        return s

    def upd_readme(s):
        if "uptime" in gh:
            def _u(m):
                val = gh["uptime"]
                dots = max(2, 53 - 2 - len("Uptime") - 2 - len(val) - 1)
                return f". Uptime: {'.' * dots} {val}"
            s = re.sub(r"\. Uptime: \.+ [^\n]+", _u, s)
        if "public_repos" in gh and "contribs" in gh:
            def _g(m):
                val = f"{gh['public_repos']} public ({gh['contribs']} contribs/yr)"
                dots = max(2, 53 - 2 - len("GitHub Repos") - 2 - len(val) - 1)
                return f". GitHub Repos: {'.' * dots} {val}"
            s = re.sub(r"\. GitHub Repos: \.+ [^\n]+", _g, s)
        if "total" in lc:
            def _l(m):
                val = f"{lc['total']} ({lc['easy']}E / {lc['medium']}M / {lc['hard']}H)"
                dots = max(2, 53 - 2 - len("LeetCode Solved") - 2 - len(val) - 1)
                return f". LeetCode Solved: {'.' * dots} {val}"
            s = re.sub(r"\. LeetCode Solved: \.+ [^\n]+", _l, s)
            s = re.sub(r"\d+ LeetCode &amp; CodeChef solutions", f"{lc['total']} LeetCode &amp; CodeChef solutions", s)
        if "dsa_commits" in gh:
            s = re.sub(r"\(\d+ commits\)", f"({gh['dsa_commits']} commits)", s)
        return s

    hero_changed = patch_file("assets/hero-terminal.svg", upd_hero)
    patch_file("assets/capabilities.svg", upd_cap)
    lc_changed = patch_file("assets/leetcode-hud.svg", upd_lc)
    patch_file("assets/system-log.svg", upd_log)

    def upd_readme_all(s):
        s = upd_readme(s)
        if hero_changed:
            s = re.sub(r"(hero-terminal\.svg\?v=)(\d+)", lambda m: f"{m.group(1)}{int(m.group(2)) + 1}", s)
        if lc_changed:
            s = re.sub(r"(leetcode-hud\.svg\?v=)(\d+)", lambda m: f"{m.group(1)}{int(m.group(2)) + 1}", s)
        return s

    patch_file("README.md", upd_readme_all)


if __name__ == "__main__":
    main()
