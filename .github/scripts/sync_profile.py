"""Add new public repos to the profile READMEs (English and Chinese).

Only adds lines; the lines already there are left as they are. The one exception:
a Chinese line that had to use the English description is marked NEEDS_ZH, and is
replaced once the repo has a README.zh.md.

Skipped: forks, archived repos, repos with no description yet, this profile repo,
and the names in .github/profile-ignore.txt.

With --check, changes nothing: it fails if a repo has no README.zh.md or no description.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

OWNER = os.environ.get("GITHUB_REPOSITORY_OWNER", "fannshinnmiinndexi-hub")
ROOT = Path(os.environ.get("PROFILE_ROOT", Path(__file__).resolve().parents[2]))
NEEDS_ZH = "<!-- needs-zh -->"

# section -> its heading in README.md and README.zh.md
HEADINGS = {
    "agent": ("**Agent tools**", "**Agent 工具**"),
    "music": ("**Music**", "**音乐**"),
    "small": ("**Small tools**", "**小工具**"),
}
AGENT_TOPICS = {"agent-skills", "ai-agents", "claude-code", "claude", "multi-agent"}
MUSIC_TOPICS = {"music", "vst3", "vst3-plugin", "audio-plugin", "cubase"}


def get(path, raw=False):
    request = urllib.request.Request("https://api.github.com" + path)
    request.add_header("Accept", "application/vnd.github.raw" if raw else "application/vnd.github+json")
    if os.environ.get("GITHUB_TOKEN"):
        request.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(request, timeout=30) as response:
        text = response.read().decode("utf-8")
    return text if raw else json.loads(text)


def public_repos():
    repos, page = [], 1
    while True:
        batch = get(f"/users/{OWNER}/repos?per_page=100&sort=created&direction=asc&page={page}")
        repos += batch
        if len(batch) < 100:
            return repos
        page += 1


def section(repo):
    topics = set(repo.get("topics") or [])
    if topics & AGENT_TOPICS:
        return "agent"
    if topics & MUSIC_TOPICS:
        return "music"
    if re.search(r"\b(agents?|claude)\b", repo["description"], re.I):
        return "agent"
    return "small"


def english(repo):
    text = " ".join(repo["description"].split())
    return re.sub(r"^(A|An|The) ", lambda m: m[0].lower(), text)


def chinese_readme(repo):
    try:
        return get(f"/repos/{OWNER}/{repo['name']}/contents/README.zh.md", raw=True)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def chinese(repo):
    """The first sentence of the repo's README.zh.md, or None if there isn't one."""
    readme = chinese_readme(repo)
    if readme is None:
        return None
    for line in readme.splitlines():
        line = line.strip()
        if not line or line[0] in "#<[!-|>`" or not re.search(r"[\u4e00-\u9fff]", line):
            continue
        if line.startswith("版本"):
            continue
        line = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", line).replace("**", "")
        return re.match(r"[^。！？]*[。！？]?", line)[0]
    return None


def insert(lines, heading, entry):
    """Put entry after the last list item under heading."""
    start = next((i for i, line in enumerate(lines) if line.startswith(heading)), None)
    if start is None:
        sys.exit(f"Heading not found: {heading}. Update HEADINGS in sync_profile.py.")
    last = start
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("**"):
            break
        if lines[i].startswith("- "):
            last = i
    if last == start:
        lines[start + 1:start + 2] = ["", entry, ""]
    else:
        lines.insert(last + 1, entry)


def listed_repos():
    """The public repos that belong on the profile."""
    ignored = {
        line.strip().lower()
        for line in (ROOT / ".github/profile-ignore.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    ignored.add(OWNER.lower())
    return [
        repo for repo in public_repos()
        if repo["name"].lower() not in ignored and not repo["fork"] and not repo["archived"]
    ]


def check():
    problems = []
    for repo in listed_repos():
        if not (repo["description"] or "").strip():
            problems.append(f"{repo['name']} has no description, so it is not on the profile yet.")
        if chinese_readme(repo) is None:
            problems.append(f"{repo['name']} has no README.zh.md.")
    for problem in problems:
        print(f"::error::{problem}")
    if problems:
        sys.exit(1)
    print("Every repo has a description and a README.zh.md.")


def main():
    paths = [ROOT / "README.md", ROOT / "README.zh.md"]
    en, zh = [path.read_text(encoding="utf-8").splitlines() for path in paths]
    before = (list(en), list(zh))

    for repo in listed_repos():
        name = repo["name"]
        if not (repo["description"] or "").strip():
            print(f"{name}: no description yet, skipped")
            continue
        link = f"[{name}]({repo['html_url']})"
        target = f"({repo['html_url']})".lower()
        heading_en, heading_zh = HEADINGS[section(repo)]

        if not any(target in line.lower() for line in en):
            insert(en, heading_en, f"- {link}: {english(repo)}")
            print(f"{name}: added to README.md")

        at = next((i for i, line in enumerate(zh) if target in line.lower()), None)
        if at is None or NEEDS_ZH in zh[at]:
            text = chinese(repo)
            entry = f"- {link}：{text}" if text else f"- {link}：{english(repo)} {NEEDS_ZH}"
            if at is None:
                insert(zh, heading_zh, entry)
                print(f"{name}: added to README.zh.md")
            elif zh[at] != entry:
                zh[at] = entry
                print(f"{name}: updated in README.zh.md")

    for path, old, new in zip(paths, before, (en, zh)):
        if new != old:
            path.write_text("\n".join(new) + "\n", encoding="utf-8", newline="\n")
    if (en, zh) == before:
        print("The profile is up to date.")


if __name__ == "__main__":
    check() if "--check" in sys.argv[1:] else main()
