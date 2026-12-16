"""
Render terminal-style SVG cards for the profile README.

Every card shares one frame: a dark window with three coloured dots, a title in
the bar, a prompt line, and body lines that fade in one after another. Text is
measured on the assumption of a monospaced font, where one character is
roughly 0.6 of the font size wide.
"""

import textwrap

from typing import Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape


THEME = {
    "background": "#0d0b14",
    "bar": "#13101d",
    "purple": "#b388ff",
    "teal": "#2ee6c9",
    "pink": "#ff5fa2",
    "text": "#d8d2ea",
    "dim": "#6b6385",
    "track": "#1e1a2c",
    "font_family": "'Space Mono', 'JetBrains Mono', Consolas, 'Courier New', monospace",
    "font_size": 15,
    "line_height": 24,
    "padding": 28,
    "bar_height": 44,
    "character_width_ratio": 0.6
}

COLOUR_BY_STYLE = {
    "prompt": THEME["teal"],
    "command": THEME["text"],
    "comment": THEME["purple"],
    "accent": THEME["pink"],
    "text": THEME["text"],
    "dim": THEME["dim"],
    "teal": THEME["teal"],
    "purple": THEME["purple"]
}

# GitHub's own language colours, for the dot in front of a language name.
LANGUAGE_COLOURS = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "HTML": "#e34c26",
    "CSS": "#663399",
    "Jupyter Notebook": "#DA5B0B",
    "C": "#555555",
    "C++": "#f34b7d",
    "Rust": "#dea584",
    "Shell": "#89e051"
}

# One segment is a piece of text in one style; one line is a list of segments.
Segment = Tuple[str, str]
Line = List[Segment]


def character_width(font_size: Optional[int] = None) -> float:
    """
    Return the approximate width of one monospaced character in pixels.

    Parameters
    ----------
    font_size : int, optional
        Font size in pixels; defaults to the theme font size.

    Returns
    -------
    float
        Width of one character.
    """
    return (font_size or THEME["font_size"]) * THEME["character_width_ratio"]


def characters_per_line(width: int) -> int:
    """
    Return how many characters fit between the left and right padding.

    Parameters
    ----------
    width : int
        Full width of the card in pixels.

    Returns
    -------
    int
        Number of characters that fit on one body line.
    """
    return int((width - 2 * THEME["padding"]) / character_width())


def wrap_text(text: str, width: int, style: str = "text", indent: str = "") -> List[Line]:
    """
    Wrap plain text into body lines that fit the card.

    Parameters
    ----------
    text : str
        The text to wrap; an empty string yields one blank line.
    width : int
        Full width of the card in pixels.
    style : str, default "text"
        Style of every produced segment.
    indent : str, default ""
        Prefix of every produced line.

    Returns
    -------
    list of Line
        The wrapped lines.
    """
    if text == "":
        return [[("", style)]]
    wrapped = textwrap.wrap(text, width = characters_per_line(width) - len(indent))
    return [[(indent + piece, style)] for piece in wrapped]


def render_segments(segments: Sequence[Segment]) -> str:
    """
    Render the segments of one line as SVG tspans.

    Parameters
    ----------
    segments : sequence of Segment
        The pieces of the line. A style of the form "language:Python" takes
        the colour GitHub uses for that language.

    Returns
    -------
    str
        Concatenated tspan elements.
    """
    parts = []
    for text, style in segments:
        if style.startswith("language:"):
            colour = LANGUAGE_COLOURS.get(style.split(":", 1)[1], THEME["dim"])
        else:
            colour = COLOUR_BY_STYLE[style]
        weight = ' font-weight="700"' if style == "accent" else ""
        parts.append('<tspan fill="' + colour + '"' + weight + ">" + escape(text) + "</tspan>")
    return "".join(parts)


def render_card(title: str, command: str, lines: Sequence[Line], width: int = 860, minimum_body_lines: int = 0, extra_body: str = "", extra_body_height: int = 0) -> str:
    """
    Render one complete terminal card.

    Parameters
    ----------
    title : str
        Text shown in the window bar.
    command : str
        Command shown after the prompt on the first body line.
    lines : sequence of Line
        Body lines below the prompt.
    width : int, default 860
        Width of the card in pixels.
    minimum_body_lines : int, default 0
        Pad the body to at least this many lines, so cards in a grid match.
    extra_body : str, default ""
        Raw SVG appended below the text lines, such as bars.
    extra_body_height : int, default 0
        Height taken by extra_body in pixels.

    Returns
    -------
    str
        The SVG document.
    """
    padding = THEME["padding"]
    line_height = THEME["line_height"]
    body_line_count = max(len(lines), minimum_body_lines)
    text_top = THEME["bar_height"] + padding
    content_bottom = text_top + 4 + line_height * body_line_count
    if extra_body:
        content_bottom = text_top + line_height * (body_line_count + 1) - 16 + extra_body_height
    height = content_bottom + padding - 2

    rendered_lines = [
        '<text class="line" style="animation-delay: 0.1s" x="' + str(padding) + '" y="' + str(text_top + 4) + '">'
        + render_segments([("$ ", "prompt"), (command, "command")]) + "</text>"
    ]
    for index, line in enumerate(lines):
        delay = format(0.25 + 0.12 * index, ".2f")
        y = text_top + 4 + line_height * (index + 1)
        rendered_lines.append(
            '<text class="line" style="animation-delay: ' + delay + 's" x="' + str(padding) + '" y="' + str(y) + '">'
            + render_segments(line) + "</text>"
        )

    extra = ""
    if extra_body:
        extra = '<g transform="translate(0 ' + str(text_top + line_height * (len(lines) + 1) - 8) + ')">' + extra_body + "</g>"

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="' + str(width) + '" height="' + str(height)
        + '" viewBox="0 0 ' + str(width) + " " + str(height) + '" font-family="' + THEME["font_family"]
        + '" font-size="' + str(THEME["font_size"]) + '">\n'
        + "  <defs>\n"
        + '    <linearGradient id="edge" x1="0" y1="0" x2="1" y2="1">'
        + '<stop offset="0" stop-color="' + THEME["purple"] + '"/>'
        + '<stop offset="0.5" stop-color="' + THEME["teal"] + '"/>'
        + '<stop offset="1" stop-color="' + THEME["pink"] + '"/></linearGradient>\n'
        + "    <style>\n"
        + "      .line { opacity: 0; animation: appear 0.35s ease-out forwards; }\n"
        + "      @keyframes appear { from { opacity: 0; transform: translateX(-6px); } to { opacity: 1; transform: none; } }\n"
        + "      .grow { transform-box: fill-box; transform-origin: left; transform: scaleX(0); animation: grow 1.2s ease-out forwards; }\n"
        + "      @keyframes grow { to { transform: scaleX(1); } }\n"
        + "      .pulse { animation: pulse 1.6s ease-in-out infinite; }\n"
        + "      @keyframes pulse { 50% { opacity: 0.25; } }\n"
        + "    </style>\n"
        + "  </defs>\n"
        + '  <rect x="1.5" y="1.5" width="' + str(width - 3) + '" height="' + str(height - 3)
        + '" rx="14" fill="' + THEME["background"] + '" stroke="url(#edge)" stroke-width="3"/>\n'
        + '  <circle cx="30" cy="24" r="6" fill="' + THEME["pink"] + '"/>'
        + '<circle cx="50" cy="24" r="6" fill="' + THEME["purple"] + '"/>'
        + '<circle cx="70" cy="24" r="6" fill="' + THEME["teal"] + '"/>\n'
        + '  <text x="' + str(width // 2) + '" y="29" text-anchor="middle" fill="' + THEME["dim"]
        + '" font-size="13">' + escape(title) + "</text>\n"
        + '  <g xml:space="preserve">\n    ' + "\n    ".join(rendered_lines) + "\n  </g>\n"
        + ("  " + extra + "\n" if extra else "")
        + "</svg>\n"
    )


def render_pill(label: str, value: str) -> str:
    """
    Render a small link pill in the card theme.

    Parameters
    ----------
    label : str
        Short label in front, such as "ig".
    value : str
        The handle or address.

    Returns
    -------
    str
        The SVG document.
    """
    font_size = 13
    text = "> " + label + " "
    width = int(character_width(font_size) * (len(text) + len(value))) + 28
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="' + str(width) + '" height="32" viewBox="0 0 '
        + str(width) + ' 32" font-family="' + THEME["font_family"] + '" font-size="' + str(font_size) + '">\n'
        + '  <rect x="1" y="1" width="' + str(width - 2) + '" height="30" rx="8" fill="' + THEME["background"]
        + '" stroke="' + THEME["purple"] + '" stroke-opacity="0.55" stroke-width="1.5"/>\n'
        + '  <text x="14" y="21" xml:space="preserve"><tspan fill="' + THEME["teal"] + '">' + escape(text)
        + '</tspan><tspan fill="' + THEME["text"] + '">' + escape(value) + "</tspan></text>\n"
        + "</svg>\n"
    )


def render_bars(rows: Sequence[Tuple[str, float]], width: int) -> Tuple[str, int]:
    """
    Render horizontal share bars, one per row, for use as extra_body.

    Parameters
    ----------
    rows : sequence of (str, float)
        Name and share between 0 and 1.
    width : int
        Full width of the card in pixels.

    Returns
    -------
    (str, int)
        The SVG fragment and its height in pixels.
    """
    padding = THEME["padding"]
    line_height = THEME["line_height"]
    name_width = int(character_width() * (max((len(name) for name, _ in rows), default = 0) + 2))
    percentage_width = int(character_width() * 8)
    bar_left = padding + name_width
    bar_width = width - padding - percentage_width - bar_left
    colours = [THEME["pink"], THEME["purple"], THEME["teal"]]
    fragments = []
    for index, (name, share) in enumerate(rows):
        y = index * line_height
        delay = format(0.4 + 0.15 * index, ".2f")
        fragments.append(
            '<text class="line" style="animation-delay: ' + delay + 's" x="' + str(padding) + '" y="' + str(y + 15)
            + '" fill="' + THEME["text"] + '">' + escape(name) + "</text>"
            + '<rect x="' + str(bar_left) + '" y="' + str(y + 4) + '" width="' + str(bar_width)
            + '" height="12" rx="6" fill="' + THEME["track"] + '"/>'
            + '<rect class="grow" style="animation-delay: ' + delay + 's" x="' + str(bar_left) + '" y="' + str(y + 4)
            + '" width="' + format(max(6.0, bar_width * share), ".1f") + '" height="12" rx="6" fill="'
            + colours[index % len(colours)] + '"/>'
            + '<text class="line" style="animation-delay: ' + delay + 's" x="' + str(width - padding)
            + '" y="' + str(y + 15) + '" text-anchor="end" fill="' + THEME["dim"] + '">'
            + format(share * 100, ".1f") + " %</text>"
        )
    return "".join(fragments), line_height * len(rows)
