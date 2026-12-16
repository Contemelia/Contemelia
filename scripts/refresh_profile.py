"""
Refresh the live sections of the profile README.

Every section between a pair of markers of the form

    <!-- LIVE:NAME:START -->
    <!-- LIVE:NAME:END -->

is regenerated from the public GitHub API at run time; everything outside the
markers is written by hand and left untouched. The script uses the standard
library only, so the workflow needs no installation step.

Run from the repository root:

    python scripts/refresh_profile.py
"""

import datetime
import json
import os
import re
import sys
import urllib.request
import zoneinfo

from pathlib import Path
from typing import Dict, List, Optional


DEFAULT_PARAMETERS = {
    "username": "Contemelia",
    "readme_path": "README.md",
    "time_zone": "Europe/Berlin",
    "activity_count": 6,
    "repository_count": 5,
    "language_count": 6,
    "language_bar_width": 24,
    "excluded_repositories": ["Contemelia"],
    "api_root": "https://api.github.com"
}

EVENT_VERBS = {
    "PushEvent": "pushed to",
    "CreateEvent": "created",
    "PullRequestEvent": "opened a pull request in",
    "ReleaseEvent": "released",
    "PublicEvent": "made public",
    "WatchEvent": "starred",
    "ForkEvent": "forked"
}


def request_json(url: str, token: Optional[str]) -> object:
    """
    Fetch a URL from the GitHub API and decode the JSON body.

    Parameters
    ----------
    url : str
        Absolute URL of the API endpoint.
    token : str or None
        Token sent as a bearer token when present; raises the rate limit.

    Returns
    -------
    object
        The decoded JSON body.
    """
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "contemelia-profile-refresher"
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers = headers)
    with urllib.request.urlopen(request, timeout = 30) as response:
        return json.loads(response.read().decode("utf-8"))


def format_day(moment: datetime.datetime, time_zone: zoneinfo.ZoneInfo) -> str:
    """
    Format a moment as a short day label in the local time zone.

    Absolute days are used instead of relative phrases such as "3h ago", which
    would change on every run and force a commit even when nothing happened.

    Parameters
    ----------
    moment : datetime.datetime
        The moment, time zone aware.
    time_zone : zoneinfo.ZoneInfo
        Time zone the label is expressed in.

    Returns
    -------
    str
        A label such as "16 Dec 2026".
    """
    return moment.astimezone(time_zone).strftime("%d %b %Y")


def parse_timestamp(timestamp: str) -> datetime.datetime:
    """
    Parse an ISO 8601 timestamp from the GitHub API.

    Parameters
    ----------
    timestamp : str
        Timestamp such as "2026-12-16T00:15:36Z".

    Returns
    -------
    datetime.datetime
        The time zone aware moment in UTC.
    """
    return datetime.datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo = datetime.timezone.utc)


def build_activity_section(events: List[Dict], parameters: Dict, time_zone: zoneinfo.ZoneInfo) -> str:
    """
    Render the recent public activity as a Markdown list.

    Consecutive events of the same kind on the same repository are merged so
    that a burst of pushes reads as one line.

    Parameters
    ----------
    events : list of dict
        Public events of the user, newest first.
    parameters : dict
        Merged configuration.
    time_zone : zoneinfo.ZoneInfo
        Time zone the dates are expressed in.

    Returns
    -------
    str
        The Markdown list, or a placeholder line when nothing is public.
    """
    lines = []
    previous_key = None
    for event in events:
        verb = EVENT_VERBS.get(event.get("type"))
        repository_name = event.get("repo", {}).get("name", "")
        if verb is None or repository_name.split("/")[-1] in parameters["excluded_repositories"]:
            continue
        key = (event["type"], repository_name)
        if key == previous_key:
            continue
        previous_key = key
        when = format_day(parse_timestamp(event["created_at"]), time_zone)
        link = "[" + repository_name + "](https://github.com/" + repository_name + ")"
        lines.append("- `" + when + "` " + verb + " " + link)
        if len(lines) >= parameters["activity_count"]:
            break
    if not lines:
        return "- quiet on the public side, probably cooking something private"
    return "\n".join(lines)


def build_repository_section(repositories: List[Dict], parameters: Dict, time_zone: zoneinfo.ZoneInfo) -> str:
    """
    Render the most recently pushed public repositories as a Markdown table.

    Parameters
    ----------
    repositories : list of dict
        Public repositories of the user.
    parameters : dict
        Merged configuration.
    time_zone : zoneinfo.ZoneInfo
        Time zone the dates are expressed in.

    Returns
    -------
    str
        The Markdown table.
    """
    candidates = [
        repository for repository in repositories
        if not repository.get("fork") and repository["name"] not in parameters["excluded_repositories"]
    ]
    candidates.sort(key = lambda repository: repository["pushed_at"], reverse = True)
    rows = ["| repo | what it is | last push |", "|---|---|---|"]
    for repository in candidates[:parameters["repository_count"]]:
        description = (repository.get("description") or "no description yet, it's on the list").replace("|", "/")
        when = format_day(parse_timestamp(repository["pushed_at"]), time_zone)
        rows.append("| [" + repository["name"] + "](" + repository["html_url"] + ") | " + description + " | " + when + " |")
    return "\n".join(rows)


def build_language_section(byte_counts: Dict[str, int], parameters: Dict) -> str:
    """
    Render the language share across public repositories as a text bar chart.

    Parameters
    ----------
    byte_counts : dict of str to int
        Bytes of code per language, summed over repositories.
    parameters : dict
        Merged configuration.

    Returns
    -------
    str
        A fenced code block with one bar per language.
    """
    total_bytes = sum(byte_counts.values())
    if total_bytes == 0:
        return "```text\nnothing to count yet\n```"
    ranked_languages = sorted(byte_counts.items(), key = lambda item: item[1], reverse = True)
    name_width = max(len(name) for name, _ in ranked_languages[:parameters["language_count"]])
    lines = []
    for name, byte_count in ranked_languages[:parameters["language_count"]]:
        share = byte_count / total_bytes
        filled_width = round(share * parameters["language_bar_width"])
        bar = "█" * filled_width + "░" * (parameters["language_bar_width"] - filled_width)
        lines.append(name.ljust(name_width) + "  " + bar + "  " + format(share * 100, "5.1f") + " %")
    return "```text\n" + "\n".join(lines) + "\n```"


def replace_section(document: str, section_name: str, content: str) -> str:
    """
    Replace the content between the start and end markers of one section.

    Parameters
    ----------
    document : str
        The full README text.
    section_name : str
        Name used in the markers, such as "ACTIVITY".
    content : str
        New content placed between the markers.

    Returns
    -------
    str
        The README text with the section replaced; unchanged when the markers
        are missing.
    """
    pattern = re.compile(
        "(<!-- LIVE:" + section_name + ":START -->)(.*?)(<!-- LIVE:" + section_name + ":END -->)",
        flags = re.DOTALL
    )
    return pattern.sub(lambda match: match.group(1) + "\n" + content + "\n" + match.group(3), document)


def refresh_profile(parameters: Optional[Dict] = None) -> bool:
    """
    Fetch the live data and rewrite the README in place.

    Parameters
    ----------
    parameters : dict, optional
        Overrides merged over DEFAULT_PARAMETERS.

    Returns
    -------
    bool
        True when the README changed.
    """
    merged_parameters = {**DEFAULT_PARAMETERS, **(parameters or {})}
    token = os.environ.get("GITHUB_TOKEN")
    api_root = merged_parameters["api_root"]
    username = merged_parameters["username"]

    events = request_json(api_root + "/users/" + username + "/events/public?per_page=100", token)
    repositories = request_json(api_root + "/users/" + username + "/repos?per_page=100&type=owner", token)

    byte_counts = {}
    for repository in repositories:
        if repository.get("fork") or repository["name"] in merged_parameters["excluded_repositories"]:
            continue
        for language, byte_count in request_json(repository["languages_url"], token).items():
            byte_counts[language] = byte_counts.get(language, 0) + byte_count

    local_time_zone = zoneinfo.ZoneInfo(merged_parameters["time_zone"])
    now = datetime.datetime.now(datetime.timezone.utc)
    updated_line = "<sub>last refreshed " + now.astimezone(local_time_zone).strftime("%d %b %Y, %H:%M") + " (Berlin) by a bot, not by me</sub>"

    readme_path = Path(merged_parameters["readme_path"])
    original_document = readme_path.read_text(encoding = "utf-8")
    document = replace_section(original_document, "ACTIVITY", build_activity_section(events, merged_parameters, local_time_zone))
    document = replace_section(document, "REPOSITORIES", build_repository_section(repositories, merged_parameters, local_time_zone))
    document = replace_section(document, "LANGUAGES", build_language_section(byte_counts, merged_parameters))

    # The timestamp moves only when real content moved, so an idle week does
    # not fill the history with commits that change nothing but the clock.
    if document == original_document:
        return False
    document = replace_section(document, "UPDATED", updated_line)
    readme_path.write_text(document, encoding = "utf-8")
    return True


if __name__ == "__main__":
    changed = refresh_profile()
    print("README refreshed" if changed else "README already up to date")
    sys.exit(0)
