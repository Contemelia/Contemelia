"""
Build every SVG card of the profile README.

The static cards (about, projects, currently, stack, links) come from
profile/content.json. The live cards (activity, recent repositories, language
share, status) come from the public GitHub API. A file is only rewritten when
its content changed, and the status card only moves when a live card moved, so
the workflow commits nothing on quiet days.

Run from the repository root:

    python scripts/build_profile.py              # everything
    python scripts/build_profile.py --offline    # static cards only
"""

import datetime
import json
import os
import sys
import urllib.request
import zoneinfo

from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from terminal_cards import Line, characters_per_line, render_bars, render_card, render_pill, wrap_text  # noqa: E402


DEFAULT_PARAMETERS = {
    "username": "Contemelia",
    "content_path": "profile/content.json",
    "output_directory": "assets",
    "time_zone": "Europe/Berlin",
    "card_width": 860,
    "project_card_width": 420,
    "activity_count": 6,
    "repository_count": 5,
    "repository_name_limit": 24,
    "language_count": 6,
    "excluded_repositories": ["Contemelia"],
    "api_root": "https://api.github.com"
}

EVENT_VERBS = {
    "PushEvent": "pushed to",
    "CreateEvent": "created",
    "PullRequestEvent": "opened a PR in",
    "ReleaseEvent": "released",
    "PublicEvent": "made public",
    "WatchEvent": "starred",
    "ForkEvent": "forked"
}


def write_if_changed(path: Path, content: str) -> bool:
    """
    Write a file only when its content differs from what is on disk.

    Parameters
    ----------
    path : pathlib.Path
        Destination file.
    content : str
        New content.

    Returns
    -------
    bool
        True when the file was written.
    """
    if path.exists() and path.read_text(encoding = "utf-8") == content:
        return False
    path.parent.mkdir(parents = True, exist_ok = True)
    path.write_text(content, encoding = "utf-8")
    return True


def request_json(url: str, token: Optional[str]) -> object:
    """
    Fetch a URL from the GitHub API and decode the JSON body.

    Parameters
    ----------
    url : str
        Absolute URL of the API endpoint.
    token : str or None
        Bearer token, sent when present to raise the rate limit.

    Returns
    -------
    object
        The decoded JSON body.
    """
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "contemelia-profile-builder"}
    if token:
        headers["Authorization"] = "Bearer " + token
    with urllib.request.urlopen(urllib.request.Request(url, headers = headers), timeout = 30) as response:
        return json.loads(response.read().decode("utf-8"))


def shorten(text: str, limit: int) -> str:
    """
    Cut text to a maximum length, marking the cut with an ellipsis.

    Parameters
    ----------
    text : str
        The text to shorten.
    limit : int
        Maximum length of the result, ellipsis included.

    Returns
    -------
    str
        The text itself when it fits, otherwise its shortened form.
    """
    if len(text) <= limit:
        return text
    return text[:limit - 3].rstrip("-_ ") + "..."


def format_day(timestamp: str, time_zone: zoneinfo.ZoneInfo) -> str:
    """
    Turn an API timestamp into a short local day label.

    Absolute days are used instead of phrases such as "3h ago", which would
    change on every run and force a commit even when nothing happened.

    Parameters
    ----------
    timestamp : str
        Timestamp such as "2026-12-16T00:15:36Z".
    time_zone : zoneinfo.ZoneInfo
        Time zone of the label.

    Returns
    -------
    str
        A label such as "16 Dec 26".
    """
    moment = datetime.datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo = datetime.timezone.utc)
    return moment.astimezone(time_zone).strftime("%d %b %y")


def build_static_cards(content: Dict, parameters: Dict) -> Dict[str, str]:
    """
    Render the cards whose text comes from the content file.

    Parameters
    ----------
    content : dict
        Parsed profile/content.json.
    parameters : dict
        Merged configuration.

    Returns
    -------
    dict of str to str
        SVG documents keyed by their path relative to the output directory.
    """
    width = parameters["card_width"]
    cards = {}

    about_lines: List[Line] = []
    for paragraph in content["about"]:
        about_lines.extend(wrap_text(paragraph, width))
    cards["about.svg"] = render_card("~/about", "cat about.txt", about_lines, width)

    project_width = parameters["project_card_width"]
    project_bodies = []
    for project in content["projects"]:
        body: List[Line] = [[(project["name"], "accent")]]
        body.extend(wrap_text(project["description"], project_width))
        body.append([("[" + tag + "] ", "teal") for tag in project["tags"]])
        project_bodies.append(body)
    tallest_body = max(len(body) for body in project_bodies)
    for project, body in zip(content["projects"], project_bodies):
        cards["projects/" + project["command"] + ".svg"] = render_card(
            "~/projects/" + project["command"], "./" + project["command"] + " --info", body,
            project_width, minimum_body_lines = tallest_body
        )

    process_width = max(len(entry["process"]) for entry in content["currently"]) + 2
    state_width = max(len(entry["state"]) for entry in content["currently"]) + 2
    currently_lines: List[Line] = [[("PROCESS".ljust(process_width) + "STATE".ljust(state_width) + "NOTE", "dim")]]
    for entry in content["currently"]:
        currently_lines.append([
            (entry["process"].ljust(process_width), "accent"),
            (entry["state"].ljust(state_width), "teal"),
            (entry["note"], "text")
        ])
    cards["currently.svg"] = render_card("~/currently", "ps aux | grep contemelia", currently_lines, width)

    group_width = max(len(group["group"]) for group in content["stack"]) + 3
    stack_lines: List[Line] = []
    for group in content["stack"]:
        stack_lines.append([(group["group"].ljust(group_width), "comment"), ("  ".join(group["items"]), "text")])
    stack_lines.append([("", "dim")])
    stack_lines.append([(content["stack_footnote"], "dim")])
    cards["stack.svg"] = render_card("~/stack", "ls ~/stack", stack_lines, width)

    for link in content["links"]:
        slug = (link["label"] + "-" + link["value"]).lower().replace("@", "").replace("/", "-").replace(".", "-")
        cards["links/" + slug + ".svg"] = render_pill(link["label"], link["value"])
    return cards


def build_live_cards(parameters: Dict) -> Dict[str, str]:
    """
    Render the cards whose content comes from the public GitHub API.

    Parameters
    ----------
    parameters : dict
        Merged configuration.

    Returns
    -------
    dict of str to str
        SVG documents keyed by their path relative to the output directory.
    """
    token = os.environ.get("GITHUB_TOKEN")
    api_root = parameters["api_root"]
    username = parameters["username"]
    excluded = parameters["excluded_repositories"]
    time_zone = zoneinfo.ZoneInfo(parameters["time_zone"])
    width = parameters["card_width"]

    events = request_json(api_root + "/users/" + username + "/events/public?per_page=100", token)
    repositories = request_json(api_root + "/users/" + username + "/repos?per_page=100&type=owner", token)
    own_repositories = [repository for repository in repositories if not repository.get("fork") and repository["name"] not in excluded]

    activity_lines: List[Line] = []
    previous_key = None
    for event in events:
        verb = EVENT_VERBS.get(event.get("type"))
        repository_name = event.get("repo", {}).get("name", "").split("/")[-1]
        key = (event.get("type"), repository_name)
        if verb is None or repository_name in excluded or key == previous_key:
            continue
        previous_key = key
        activity_lines.append([
            (format_day(event["created_at"], time_zone) + "  ", "dim"),
            (verb.ljust(16), "text"),
            (shorten(repository_name, characters_per_line(width) - 26), "accent")
        ])
        if len(activity_lines) >= parameters["activity_count"]:
            break
    if not activity_lines:
        activity_lines = [[("quiet on the public side. probably cooking something private.", "dim")]]

    own_repositories.sort(key = lambda repository: repository["pushed_at"], reverse = True)
    recent = own_repositories[:parameters["repository_count"]]
    name_limit = parameters["repository_name_limit"]
    name_width = max((len(shorten(repository["name"], name_limit)) for repository in recent), default = 0) + 2
    description_room = characters_per_line(width) - name_width - len("16 Dec 26  ")
    repository_lines: List[Line] = []
    for repository in recent:
        description = repository.get("description") or "no description yet"
        description = shorten(description, description_room)
        repository_lines.append([
            (format_day(repository["pushed_at"], time_zone) + "  ", "dim"),
            (shorten(repository["name"], name_limit).ljust(name_width), "accent"),
            (description, "text")
        ])

    byte_counts: Dict[str, int] = {}
    for repository in own_repositories:
        for language, byte_count in request_json(repository["languages_url"], token).items():
            byte_counts[language] = byte_counts.get(language, 0) + byte_count
    total_bytes = sum(byte_counts.values()) or 1
    ranked = sorted(byte_counts.items(), key = lambda item: item[1], reverse = True)[:parameters["language_count"]]
    bars, bars_height = render_bars([(name.lower(), byte_count / total_bytes) for name, byte_count in ranked], width)

    return {
        "live/activity.svg": render_card("~/live/activity", "tail activity.log", activity_lines, width),
        "live/repositories.svg": render_card("~/live/repos", "ls -t ~/repos | head -" + str(parameters["repository_count"]), repository_lines, width),
        "live/languages.svg": render_card("~/live/languages", "du --by-language ~/repos", [], width, extra_body = bars, extra_body_height = bars_height)
    }


def build_status_card(parameters: Dict) -> str:
    """
    Render the status line card with the time of the last refresh.

    Parameters
    ----------
    parameters : dict
        Merged configuration.

    Returns
    -------
    str
        The SVG document.
    """
    now = datetime.datetime.now(zoneinfo.ZoneInfo(parameters["time_zone"]))
    line: Line = [
        ("last refresh ", "dim"), (now.strftime("%d %b %Y, %H:%M"), "teal"), (" berlin", "dim"),
        ("   |   ", "dim"), ("auto-updates every 6h", "dim"), ("   |   ", "dim"), ("null void", "accent")
    ]
    return render_card("~/status", "uptime", [line], parameters["card_width"])


def build_profile(parameters: Optional[Dict] = None, offline: bool = False) -> List[str]:
    """
    Build all cards and write the ones that changed.

    Parameters
    ----------
    parameters : dict, optional
        Overrides merged over DEFAULT_PARAMETERS.
    offline : bool, default False
        Skip the GitHub API and build the static cards only.

    Returns
    -------
    list of str
        Paths of the files that were written.
    """
    merged_parameters = {**DEFAULT_PARAMETERS, **(parameters or {})}
    output_directory = Path(merged_parameters["output_directory"])
    content = json.loads(Path(merged_parameters["content_path"]).read_text(encoding = "utf-8"))

    written = []
    for relative_path, document in build_static_cards(content, merged_parameters).items():
        if write_if_changed(output_directory / relative_path, document):
            written.append(relative_path)
    if offline:
        return written

    live_changed = False
    for relative_path, document in build_live_cards(merged_parameters).items():
        if write_if_changed(output_directory / relative_path, document):
            written.append(relative_path)
            live_changed = True
    status_path = output_directory / "live" / "status.svg"
    if live_changed or not status_path.exists():
        write_if_changed(status_path, build_status_card(merged_parameters))
        written.append("live/status.svg")
    return written


if __name__ == "__main__":
    written_files = build_profile(offline = "--offline" in sys.argv)
    print("\n".join("wrote " + path for path in written_files) if written_files else "nothing changed")
