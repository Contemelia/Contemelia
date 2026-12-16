"""
Build every SVG card of the profile README.

Text written by hand (about, currently, stack, links, fortunes) comes from
profile/content.json. Everything that can change on its own (project
descriptions, languages and stars, activity, recent repositories, language
share, the neofetch card, the status line) comes from the public GitHub API.

The cards are written to build/ and never committed to main: the workflow
publishes build/ to the live-cards branch, which README.md reads from. That
keeps main free of bot commits, so pull requests from initial-development never
collide with a refresh.

Run from the repository root:

    python scripts/build_profile.py              # everything
    python scripts/build_profile.py --offline    # without the GitHub API
"""

import datetime
import json
import os
import sys
import textwrap
import urllib.request
import zoneinfo

from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from terminal_cards import Line, characters_per_line, render_bars, render_card, render_pill, wrap_text  # noqa: E402


DEFAULT_PARAMETERS = {
    "username": "Contemelia",
    "content_path": "profile/content.json",
    "output_directory": "build",
    "time_zone": "Europe/Berlin",
    "card_width": 860,
    "project_card_width": 420,
    "activity_count": 6,
    "repository_count": 5,
    "repository_name_limit": 24,
    "language_count": 6,
    "neofetch_language_count": 3,
    "excluded_repositories": ["Contemelia"],
    "api_root": "https://api.github.com"
}

NEOFETCH_ART = [
    '    .----.    ',
    '   / .--. \\   ',
    "  | |    '-'  ",
    '  | |         ',
    '  | |    .-.  ',
    "   \\ '--' /   ",
    "    '----'    "
]

FORTUNE_CRITTER = [
    "      \\",
    "       \\   .-.",
    "          (o o)   null",
    "          | O \\   void",
    "           \\   \\",
    "            `~~~'"
]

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


def fetch_github_data(parameters: Dict) -> Dict:
    """
    Collect everything the live cards need from the public GitHub API.

    Parameters
    ----------
    parameters : dict
        Merged configuration.

    Returns
    -------
    dict
        The user, the public events, the own repositories keyed by name, and
        the bytes of code per language summed over those repositories.
    """
    token = os.environ.get("GITHUB_TOKEN")
    api_root = parameters["api_root"]
    username = parameters["username"]
    user = request_json(api_root + "/users/" + username, token)
    events = request_json(api_root + "/users/" + username + "/events/public?per_page=100", token)
    repositories = request_json(api_root + "/users/" + username + "/repos?per_page=100&type=owner", token)
    own_repositories = {
        repository["name"]: repository for repository in repositories
        if not repository.get("fork") and not repository.get("private")
    }
    byte_counts: Dict[str, int] = {}
    for name, repository in own_repositories.items():
        if name in parameters["excluded_repositories"]:
            continue
        for language, byte_count in request_json(repository["languages_url"], token).items():
            byte_counts[language] = byte_counts.get(language, 0) + byte_count
    return {"user": user, "events": events, "repositories": own_repositories, "byte_counts": byte_counts}


def build_hand_written_cards(content: Dict, parameters: Dict) -> Dict[str, str]:
    """
    Render the cards whose text is written by hand in the content file.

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

    cards["fortune.svg"] = build_fortune_card(content, parameters)
    return cards


def build_fortune_card(content: Dict, parameters: Dict) -> str:
    """
    Render a speech bubble with one fortune, picked by the day of the year.

    The same fortune stays up for a whole day and the next one comes with the
    first refresh after midnight in Berlin.

    Parameters
    ----------
    content : dict
        Parsed profile/content.json.
    parameters : dict
        Merged configuration.

    Returns
    -------
    str
        The SVG document.
    """
    today = datetime.datetime.now(zoneinfo.ZoneInfo(parameters["time_zone"]))
    fortunes = content["fortunes"]
    fortune = fortunes[(today.timetuple().tm_yday + today.year) % len(fortunes)]
    bubble_width = min(len(fortune), characters_per_line(parameters["card_width"]) - 6)
    wrapped = textwrap.wrap(fortune, width = bubble_width)
    inner_width = max(len(piece) for piece in wrapped)
    lines: List[Line] = [[(" " + "_" * (inner_width + 2), "dim")]]
    for index, piece in enumerate(wrapped):
        if len(wrapped) == 1:
            left, right = "<", ">"
        elif index == 0:
            left, right = "/", "\\"
        elif index == len(wrapped) - 1:
            left, right = "\\", "/"
        else:
            left, right = "|", "|"
        lines.append([(left + " ", "dim"), (piece.ljust(inner_width), "text"), (" " + right, "dim")])
    lines.append([(" " + "-" * (inner_width + 2), "dim")])
    for critter_line in FORTUNE_CRITTER:
        lines.append([(critter_line, "accent")])
    return render_card("~/fortune", "fortune | voidsay", lines, parameters["card_width"])


def build_project_cards(content: Dict, data: Dict, parameters: Dict) -> Dict[str, str]:
    """
    Render one card per project, with the description, language and stars
    read from the repository on GitHub.

    The description in the content file is only a fallback for a repository
    that has none on GitHub, or for an offline build.

    Parameters
    ----------
    content : dict
        Parsed profile/content.json.
    data : dict
        Result of fetch_github_data, or an empty dictionary offline.
    parameters : dict
        Merged configuration.

    Returns
    -------
    dict of str to str
        SVG documents keyed by their path relative to the output directory.
    """
    project_width = parameters["project_card_width"]
    repositories = data.get("repositories", {})
    bodies = []
    for project in content["projects"]:
        repository = repositories.get(project["repository"], {})
        description = repository.get("description") or project["description"]
        # Descriptions such as "SmartKantine: forecasts ..." already open with
        # the name the card shows in its title line, so the prefix goes.
        if description.lower().startswith(project["name"].lower() + ":"):
            description = description[len(project["name"]) + 1:].strip()
            description = description[:1].upper() + description[1:]
        body: List[Line] = [[(project["name"], "accent")]]
        body.extend(wrap_text(description, project_width))
        meta: Line = []
        language = repository.get("language")
        if language:
            meta.append(("● ", "language:" + language))
            meta.append((language.lower() + "   ", "text"))
        if repository:
            meta.append(("★ " + str(repository.get("stargazers_count", 0)), "purple"))
        if meta:
            body.append(meta)
        body.append([("[" + tag + "] ", "teal") for tag in project["tags"]])
        bodies.append(body)
    # Cards sit two to a row in the README, so each pair is padded to the
    # taller of the two rather than every card to the tallest overall.
    cards = {}
    for index, (project, body) in enumerate(zip(content["projects"], bodies)):
        row_start = index - index % 2
        row_height = max(len(other) for other in bodies[row_start:row_start + 2])
        cards["projects/" + project["command"] + ".svg"] = render_card(
            "~/projects/" + project["command"], "./" + project["command"] + " --info", body,
            project_width, minimum_body_lines = row_height
        )
    return cards


def build_neofetch_card(content: Dict, data: Dict, parameters: Dict) -> str:
    """
    Render a neofetch-style card: a small logo on the left, live numbers on
    the right.

    Parameters
    ----------
    content : dict
        Parsed profile/content.json.
    data : dict
        Result of fetch_github_data, or an empty dictionary offline.
    parameters : dict
        Merged configuration.

    Returns
    -------
    str
        The SVG document.
    """
    user = data.get("user", {})
    repositories = data.get("repositories", {})
    byte_counts = data.get("byte_counts", {})
    now = datetime.datetime.now(datetime.timezone.utc)

    uptime = "?"
    if user.get("created_at"):
        created = datetime.datetime.strptime(user["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo = datetime.timezone.utc)
        total_months = (now.year - created.year) * 12 + now.month - created.month
        uptime = str(total_months // 12) + "y " + str(total_months % 12) + "m on github"
    stars = sum(repository.get("stargazers_count", 0) for repository in repositories.values())
    ranked = sorted(byte_counts.items(), key = lambda item: item[1], reverse = True)
    top_languages = ", ".join(name.lower() for name, _ in ranked[:parameters["neofetch_language_count"]]) or "?"

    title = parameters["username"].lower() + "@github"
    facts = [
        ("", [(title, "accent")]),
        ("", [("-" * len(title), "dim")]),
        ("role", [(content["neofetch"]["role"], "text")]),
        ("uptime", [(uptime, "text")]),
        ("repos", [(str(user.get("public_repos", "?")) + " public, " + str(stars) + " ★", "text")]),
        ("followers", [(str(user.get("followers", "?")), "text")]),
        ("top langs", [(top_languages, "text")]),
        ("certs", [(content["neofetch"]["certs"], "text")]),
        ("status", [(content["neofetch"]["status"], "text")])
    ]
    art_width = max(len(line) for line in NEOFETCH_ART) + 3
    label_width = max(len(label) for label, _ in facts) + 2
    art_styles = ["accent", "accent", "comment", "comment", "comment", "teal", "teal"]
    lines: List[Line] = []
    for index in range(max(len(NEOFETCH_ART), len(facts) + 2)):
        art = NEOFETCH_ART[index] if index < len(NEOFETCH_ART) else ""
        line: Line = [(art.ljust(art_width), art_styles[index] if index < len(art_styles) else "dim")]
        if index < len(facts):
            label, value = facts[index]
            if label:
                line.append(((label + ":").ljust(label_width), "teal"))
            line.extend(value)
        elif index == len(facts) + 1:
            line.extend([("███ ", style) for style in ("accent", "comment", "teal", "text", "dim")])
        lines.append(line)
    return render_card("~/neofetch", "neofetch", lines, parameters["card_width"])


def build_live_cards(data: Dict, parameters: Dict) -> Dict[str, str]:
    """
    Render the activity, recent repositories and language share cards.

    Parameters
    ----------
    data : dict
        Result of fetch_github_data.
    parameters : dict
        Merged configuration.

    Returns
    -------
    dict of str to str
        SVG documents keyed by their path relative to the output directory.
    """
    excluded = parameters["excluded_repositories"]
    time_zone = zoneinfo.ZoneInfo(parameters["time_zone"])
    width = parameters["card_width"]
    own_repositories = [repository for name, repository in data["repositories"].items() if name not in excluded]

    activity_lines: List[Line] = []
    previous_key = None
    for event in data["events"]:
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
        description = shorten(repository.get("description") or "no description yet", description_room)
        repository_lines.append([
            (format_day(repository["pushed_at"], time_zone) + "  ", "dim"),
            (shorten(repository["name"], name_limit).ljust(name_width), "accent"),
            (description, "text")
        ])

    total_bytes = sum(data["byte_counts"].values()) or 1
    ranked = sorted(data["byte_counts"].items(), key = lambda item: item[1], reverse = True)[:parameters["language_count"]]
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
    Build every card into the output directory.

    Parameters
    ----------
    parameters : dict, optional
        Overrides merged over DEFAULT_PARAMETERS.
    offline : bool, default False
        Skip the GitHub API: project cards fall back to the descriptions in the
        content file and the live cards are left out.

    Returns
    -------
    list of str
        Paths of the files that were written, relative to the output directory.
    """
    merged_parameters = {**DEFAULT_PARAMETERS, **(parameters or {})}
    output_directory = Path(merged_parameters["output_directory"])
    content = json.loads(Path(merged_parameters["content_path"]).read_text(encoding = "utf-8"))

    data = {} if offline else fetch_github_data(merged_parameters)
    cards = build_hand_written_cards(content, merged_parameters)
    cards.update(build_project_cards(content, data, merged_parameters))
    cards["neofetch.svg"] = build_neofetch_card(content, data, merged_parameters)
    if not offline:
        cards.update(build_live_cards(data, merged_parameters))
        cards["live/status.svg"] = build_status_card(merged_parameters)

    written = []
    for relative_path, document in cards.items():
        if write_if_changed(output_directory / relative_path, document):
            written.append(relative_path)
    return written


if __name__ == "__main__":
    written_files = build_profile(offline = "--offline" in sys.argv)
    print("\n".join("wrote " + path for path in written_files) if written_files else "nothing changed")
