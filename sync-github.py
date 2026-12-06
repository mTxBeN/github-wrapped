#!/usr/bin/env python3
"""Collect a local Commit Season snapshot through the official GitHub CLI."""

import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile


CALENDAR = """
query($from: DateTime!, $to: DateTime!) {
  viewer {
    id
    login
    contributionsCollection(from: $from, to: $to) {
      restrictedContributionsCount
      totalRepositoriesWithContributedCommits
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
      commitContributionsByRepository(maxRepositories: 100) {
        repository { nameWithOwner isPrivate }
      }
    }
  }
}
"""

HISTORY = """
query($owner: String!, $name: String!, $author: ID!, $from: GitTimestamp!,
      $to: GitTimestamp!, $cursor: String, $tip: GitObjectID, $useTip: Boolean!) {
  repository(owner: $owner, name: $name) {
    nameWithOwner
    isPrivate
    defaultBranchRef @skip(if: $useTip) { target { ...HistoryPage } }
    object(oid: $tip) @include(if: $useTip) { ...HistoryPage }
  }
}

fragment HistoryPage on Commit {
  oid
  history(first: 100, after: $cursor, author: {id: $author}, since: $from, until: $to) {
    pageInfo { hasNextPage endCursor }
    nodes { oid committedDate additions deletions parents(first: 1) { totalCount } }
  }
}
"""

BRANCHES = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    refs(refPrefix: "refs/heads/", first: 100, after: $cursor) {
      pageInfo { hasNextPage endCursor }
      nodes { target { ... on Commit { oid } } }
    }
  }
}
"""

class GitHubError(Exception):
    pass


def api(*args, payload=None):
    command = ["gh", "api", "--hostname", "github.com", *args]
    try:
        result = subprocess.run(
            command, input=json.dumps(payload) if payload else None,
            capture_output=True, text=True, timeout=90, check=False,
        )
    except FileNotFoundError as error:
        raise GitHubError("GitHub CLI (gh) is required. Install it, then run gh auth login --hostname github.com.") from error
    except subprocess.TimeoutExpired as error:
        raise GitHubError("GitHub request timed out.") from error
    if result.returncode:
        raise GitHubError(result.stderr.strip() or "GitHub API request failed.")
    data = json.loads(result.stdout)
    if isinstance(data, dict) and data.get("errors"):
        raise GitHubError("; ".join(error["message"] for error in data["errors"]))
    return data


def graphql(query, **variables):
    return api("graphql", "--input", "-", payload={"query": query, "variables": variables})["data"]


def timestamp(day, end=False):
    return day.isoformat() + ("T23:59:59Z" if end else "T00:00:00Z")


def collect_calendar(first_year, today):
    periods, candidates = [], {}
    for year in range(first_year, today.year + 1):
        print(f"Reading the {year} contribution calendar…", file=sys.stderr)
        start = date(year, 1, 1)
        end = min(date(year, 12, 31), today)
        # Disjoint half-year requests stay below the API's one-year range limit.
        windows = [(start, min(end, date(year, 6, 30)))]
        if end.month > 6:
            windows.append((date(year, 7, 1), end))
        period = {"year": year, "end": end.isoformat(), "days": {},
                  "restricted": 0, "discoveryLimited": False}
        for window_start, window_end in windows:
            viewer = graphql(CALENDAR, **{
                "from": timestamp(window_start),
                "to": timestamp(window_end, end=True),
            })["viewer"]
            collection = viewer["contributionsCollection"]
            repo_contributions = collection["commitContributionsByRepository"]
            for item in repo_contributions:
                repo = item["repository"]
                candidates[repo["nameWithOwner"].lower()] = repo["nameWithOwner"]
            period["restricted"] += collection["restrictedContributionsCount"]
            period["discoveryLimited"] |= (
                collection["totalRepositoriesWithContributedCommits"] > len(repo_contributions)
            )
            lower, upper = window_start.isoformat(), window_end.isoformat()
            for week in collection["contributionCalendar"]["weeks"]:
                for day in week["contributionDays"]:
                    if lower <= day["date"] <= upper:
                        period["days"][day["date"]] = day["contributionCount"]
        periods.append(period)
    return viewer, periods, candidates


def read_history(full_name, author, first_day, last_day, tip=None):
    owner, name = full_name.split("/", 1)
    cursor = None
    commits = {}
    while True:
        repo = graphql(
            HISTORY, owner=owner, name=name, author=author, cursor=cursor,
            tip=tip, useTip=tip is not None, **{
                "from": timestamp(first_day),
                "to": timestamp(last_day, end=True),
            },
        )["repository"]
        if repo is None:
            raise GitHubError("Repository is unavailable to this account.")
        if tip is None:
            target = (repo["defaultBranchRef"] or {}).get("target")
            if not target:
                break
            tip = target["oid"]
        else:
            target = repo["object"]
            if not target:
                raise GitHubError("Branch tip is no longer available.")
        history = target["history"]
        for commit in history["nodes"]:
            stamp = datetime.fromisoformat(commit["committedDate"].replace("Z", "+00:00"))
            stamp = stamp.astimezone(timezone.utc)
            if first_day <= stamp.date() <= last_day:
                counts = (commit["additions"], commit["deletions"])
                if commit["parents"]["totalCount"] >= 2:
                    counts = (0, 0)
                commits[commit["oid"]] = (stamp, *counts)
        page = history["pageInfo"]
        if not page["hasNextPage"]:
            break
        cursor = page["endCursor"]
    return repo, tip, commits


def branch_tips(full_name):
    owner, name = full_name.split("/", 1)
    cursor = None
    tips = set()
    while True:
        repo = graphql(BRANCHES, owner=owner, name=name, cursor=cursor)["repository"]
        if repo is None:
            raise GitHubError("Repository is unavailable to this account.")
        refs = repo["refs"]
        for ref in (refs or {}).get("nodes", []):
            target = (ref or {}).get("target")
            if target and "oid" in target:
                tips.add(target["oid"])
        if not refs or not refs["pageInfo"]["hasNextPage"]:
            return tips
        cursor = refs["pageInfo"]["endCursor"]


def bucket(commits):
    days, hours = {}, {}
    for stamp, added, removed in commits.values():
        day = stamp.date().isoformat()
        hour = stamp.strftime("%Y-%m-%dT%H")
        for totals in (days.setdefault(day, [0, 0, 0]), hours.setdefault(hour, [0, 0, 0])):
            totals[0] += 1
            totals[1] += added
            totals[2] += removed
    return days, hours


def check_session(error):
    if any(reason in str(error).lower() for reason in (
        "rate limit", "bad credentials", "http 401", "http 429",
    )):
        raise error


def snapshot(first_year, today, extra_repos, all_branches=False):
    viewer, periods, candidates = collect_calendar(first_year, today)
    pages = api("user/repos?per_page=100", "--paginate", "--slurp")
    for page in pages:
        for repo in page:
            candidates[repo["full_name"].lower()] = repo["full_name"]
    for name in extra_repos:
        candidates[name.lower()] = name

    repositories, warnings = [], []
    names = sorted(candidates.values(), key=str.lower)
    first_day = date(first_year, 1, 1)
    for index, name in enumerate(names, 1):
        if index == 1 or index % 10 == 0 or index == len(names):
            scope = "all branches" if all_branches else "default branch"
            print(f"Checking {scope} · {index}/{len(names)} repositories", file=sys.stderr)
        try:
            repo, default_tip, commits = read_history(name, viewer["id"], first_day, today)
        except GitHubError as error:
            check_session(error)
            warnings.append(f"{name} · History unavailable ({error})")
            continue
        days, hours = bucket(commits)
        entry = {"name": repo["nameWithOwner"], "private": repo["isPrivate"],
                 "days": days, "hours": hours}
        if all_branches and default_tip:
            try:
                tips = branch_tips(name)
            except GitHubError as error:
                check_session(error)
                warnings.append(f"{name} · Branch list unavailable ({error})")
                tips = set()
            missed = 0
            for tip in sorted(tips - {default_tip}):
                try:
                    _, _, branch_commits = read_history(name, viewer["id"], first_day, today, tip)
                    commits.update(branch_commits)
                except GitHubError as error:
                    check_session(error)
                    missed += 1
            if missed:
                warnings.append(f"{name} · History unavailable for {missed} branch tips.")
            entry["allDays"], entry["allHours"] = bucket(commits)
        if not commits:
            continue
        try:
            entry["languages"] = api(f"repos/{repo['nameWithOwner']}/languages")
        except GitHubError as error:
            check_session(error)
            entry["languages"] = {}
            warnings.append(f"{name} · Languages unavailable ({error})")
        repositories.append(entry)
    return {
        "version": 1, "login": viewer["login"], "periods": periods,
        "repositories": repositories, "warnings": warnings, "checked": len(names),
        "allBranches": all_branches, "hourly": True,
        "exportedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def save(data, destination):
    # Write a user-only file and retain any previous snapshot if the sync fails.
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", prefix=".commit-season-", dir=destination.parent, delete=False,
    ) as handle:
        temporary = Path(handle.name)
        try:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
            handle.close()
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    today = datetime.now(timezone.utc).date()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-year", type=int, default=today.year,
                        help="include every year from this one through the current year")
    parser.add_argument("--repo", action="append", default=[], metavar="OWNER/NAME",
                        help="check an extra repository (repeatable)")
    parser.add_argument("--all-branches", action="store_true",
                        help="include commits reachable from every branch still on GitHub")
    parser.add_argument("--output", type=Path, default=Path("commit-season.json"),
                        help="destination file (default: ./commit-season.json)")
    args = parser.parse_args()
    if not 2008 <= args.from_year <= today.year:
        parser.error(f"--from-year must be between 2008 and {today.year}")
    if any(len(name.split("/")) != 2 or not all(name.split("/")) for name in args.repo):
        parser.error("--repo requires OWNER/NAME")
    try:
        data = snapshot(args.from_year, today, args.repo, args.all_branches)
        save(data, args.output.expanduser())
    except (GitHubError, OSError, ValueError) as error:
        print(f"Sync stopped · {error}", file=sys.stderr)
        return 1
    print(f"Saved {args.output} · {len(data['repositories'])} active repositories")
    if data["warnings"]:
        print(f"{len(data['warnings'])} repository warnings are listed in the explorer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
