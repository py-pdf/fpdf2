"""
HTML renderer

The contents of this module are internal to fpdf2, and not part of the public API.
They may change at any time without prior warning or any deprecation period,
in non-backward-compatible ways.

Usage documentation at: <https://py-pdf.github.io/fpdf2/HTML.html>
"""

# pyright: reportPrivateUsage=false

import logging
import math
import re
import warnings
from collections.abc import Container
from dataclasses import replace
from html.parser import HTMLParser
from typing import TYPE_CHECKING, Any, Callable, Optional, Sequence, cast
from urllib.parse import unquote

from .deprecation import get_stack_level
from .drawing_primitives import (
    ColorInput,
    DeviceCMYK,
    DeviceGray,
    DeviceRGB,
    color_from_hex_string,
    color_from_rgb_string,
    convert_to_device_color,
)
from .enums import Align, CharVPos, TextEmphasis, XPos, YPos
from .errors import FPDFException
from .fonts import FontFace, TextStyle
from .outline import OutlineSection
from .syntax import PDFString
from .table import Cell, Row, Table, TextRun, check_column_count
from .util import (
    get_scale_factor,
    int2roman,
    int_to_letters,
    resolve_length,
    unit_splitter,
)

if TYPE_CHECKING:
    from .fpdf import FPDF
    from .text_region import Paragraph

LOGGER = logging.getLogger(__name__)
MESSAGE_WAITING_WIN1252 = "\x95"  # MESSAGE WAITING character in Windows-1252 encoding
BULLET_UNICODE = "•"  # U+2022
DEGREE_SIGN_WIN1252 = "\xb0"  # DEGREE SIGN character in Windows-1252 encoding
RING_OPERATOR_UNICODE = "∘"  # U+2218
BLACK_SMALL_SQUARE_UNICODE = "▪"  # U+25AA
HEADING_TAGS = ("title", "h1", "h2", "h3", "h4", "h5", "h6")
# Some of the margin values below are fractions, in order to be fully backward-compatible,
# and due to the _scale_units() conversion performed in HTML2FPDF constructor below.
# Those constants are formatted as Mixed Fractions, a mathematical representation
# making clear what the closest integer value is.
DEFAULT_TAG_STYLES = {
    # Inline tags are FontFace instances :
    "a": FontFace(color="#00f", emphasis="UNDERLINE"),
    "b": FontFace(emphasis="BOLD"),
    "code": FontFace(family="Courier"),
    "del": FontFace(emphasis="STRIKETHROUGH"),
    "em": FontFace(emphasis="ITALICS"),
    "font": FontFace(),
    "i": FontFace(emphasis="ITALICS"),
    "s": FontFace(emphasis="STRIKETHROUGH"),
    "strong": FontFace(emphasis="BOLD"),
    "u": FontFace(emphasis="UNDERLINE"),
    # Block tags are TextStyle instances :
    "blockquote": TextStyle(color="#64002d", t_margin=3, b_margin=3),
    "center": TextStyle(t_margin=4 + 7 / 30, l_margin=Align.C),
    "dd": TextStyle(l_margin=10),
    "dt": TextStyle(font_style="B", t_margin=4 + 7 / 30),
    "title": TextStyle(  # Only rendered if render_title_tag=True
        b_margin=0.4,
        font_size_pt=30,
        t_margin=6,
        l_margin="Center",
    ),
    "h1": TextStyle(
        color="#960000", b_margin=0.4, font_size_pt=24, t_margin=5 + 834 / 900
    ),
    "h2": TextStyle(
        color="#960000", b_margin=0.4, font_size_pt=18, t_margin=5 + 453 / 900
    ),
    "h3": TextStyle(
        color="#960000", b_margin=0.4, font_size_pt=14, t_margin=5 + 199 / 900
    ),
    "h4": TextStyle(
        color="#960000", b_margin=0.4, font_size_pt=12, t_margin=5 + 72 / 900
    ),
    "h5": TextStyle(
        color="#960000", b_margin=0.4, font_size_pt=10, t_margin=5 - 55 / 900
    ),
    "h6": TextStyle(
        color="#960000", b_margin=0.4, font_size_pt=8, t_margin=5 - 182 / 900
    ),
    "li": TextStyle(l_margin=5, t_margin=2),
    "p": TextStyle(),
    "pre": TextStyle(t_margin=4 + 7 / 30, font_family="Courier"),
    "ol": TextStyle(t_margin=2),
    "ul": TextStyle(t_margin=2),
}
INLINE_TAGS = ("a", "b", "code", "del", "em", "font", "i", "s", "strong", "u")
# The text of a table cell can be split by those tags:
TABLE_CELL_INLINE_TAGS = INLINE_TAGS + ("br", "span", "sub", "sup")
BLOCK_TAGS = HEADING_TAGS + (
    "blockquote",
    "center",
    "dd",
    "dt",
    "li",
    "p",
    "pre",
    "ol",
    "ul",
)
# This defensive programming check ensures that we do not forget any tag in the 2 *_TAGS constants above:
assert (set(BLOCK_TAGS) ^ set(INLINE_TAGS)) == set(DEFAULT_TAG_STYLES.keys())

# Pattern to substitute whitespace sequences with a single space character each.
# The following are all Unicode characters with White_Space classification plus the newline.
# The pattern excludes the non-breaking spaces that are included in "\s".
# We also exclude the OGHAM SPACE MARK for now, because while being a word separator,
# it is usually a graphically visible glyph.
_WS_CHARS = "".join(
    (
        # "\u0009",  # CHARACTER TABULATION
        # "\u000a",  # LINE FEED
        # "\u000b",  # LINE TABULATION
        # "\u000c",  # FORM FEED
        # "\u000d",  # CARRIAGE RETURN
        "\u0009-\u000d",  # combine the above
        "\u0020",  # SPACE
        "\u0085",  # NEXT LINE
        # "\u00a0",  # NO-BREAK SPACE   (keep)
        # "\u1680",  # OGHAM SPACE MARK (not actually white)
        # "\u2000",  # EN QUAD
        # "\u2001",  # EM QUAD
        # "\u2002",  # EN SPACE
        # "\u2003",  # EM SPACE
        # "\u2004",  # THREE-PER-EM SPACE
        # "\u2005",  # FOUR-PER-EM SPACE
        # "\u2006",  # SIX-PER-EM SPACE
        # "\u2007",  # FIGURE SPACE
        # "\u2008",  # PUNCTUATION SPACE
        # "\u2009",  # THIN SPACE
        # "\u200a",  # HAIR SPACE
        "\u2000-\u200a",  # combine the above
        "\u2028",  # LINE SEPARATOR
        "\u2029",  # PARAGRAPH SEPARATOR
        # "\u202f",  # NARROW NO-BREAK SPACE (keep)
        "\u205f",  # MEDIUM MATHEMATICAL SPACE
        "\u3000",  # IDEOGRAPHIC SPACE
    )
)
_WS_SUB_PAT = re.compile(f"[{_WS_CHARS}]+")
# the same characters, with the ranges spelled out, for str.strip()
_WS_STRIP_CHARS = "".join(
    char for char in (chr(code) for code in range(0x3001)) if _WS_SUB_PAT.match(char)
)

COLOR_DICT = {
    "black": "#000000",
    "navy": "#000080",
    "darkblue": "#00008b",
    "mediumblue": "#0000cd",
    "blue": "#0000ff",
    "darkgreen": "#006400",
    "green": "#008000",
    "teal": "#008080",
    "darkcyan": "#008b8b",
    "deepskyblue": "#00bfff",
    "darkturquoise": "#00ced1",
    "mediumspringgreen": "#00fa9a",
    "lime": "#00ff00",
    "springgreen": "#00ff7f",
    "aqua": "#00ffff",
    "cyan": "#00ffff",
    "midnightblue": "#191970",
    "dodgerblue": "#1e90ff",
    "lightseagreen": "#20b2aa",
    "forestgreen": "#228b22",
    "seagreen": "#2e8b57",
    "darkslategray": "#2f4f4f",
    "darkslategrey": "#2f4f4f",
    "limegreen": "#32cd32",
    "mediumseagreen": "#3cb371",
    "turquoise": "#40e0d0",
    "royalblue": "#4169e1",
    "steelblue": "#4682b4",
    "darkslateblue": "#483d8b",
    "mediumturquoise": "#48d1cc",
    "indigo": "#4b0082",
    "darkolivegreen": "#556b2f",
    "cadetblue": "#5f9ea0",
    "cornflowerblue": "#6495ed",
    "rebeccapurple": "#663399",
    "mediumaquamarine": "#66cdaa",
    "dimgray": "#696969",
    "dimgrey": "#696969",
    "slateblue": "#6a5acd",
    "olivedrab": "#6b8e23",
    "slategray": "#708090",
    "slategrey": "#708090",
    "lightslategray": "#778899",
    "lightslategrey": "#778899",
    "mediumslateblue": "#7b68ee",
    "lawngreen": "#7cfc00",
    "chartreuse": "#7fff00",
    "aquamarine": "#7fffd4",
    "maroon": "#800000",
    "purple": "#800080",
    "olive": "#808000",
    "gray": "#808080",
    "grey": "#808080",
    "skyblue": "#87ceeb",
    "lightskyblue": "#87cefa",
    "blueviolet": "#8a2be2",
    "darkred": "#8b0000",
    "darkmagenta": "#8b008b",
    "saddlebrown": "#8b4513",
    "darkseagreen": "#8fbc8f",
    "lightgreen": "#90ee90",
    "mediumpurple": "#9370db",
    "darkviolet": "#9400d3",
    "palegreen": "#98fb98",
    "darkorchid": "#9932cc",
    "yellowgreen": "#9acd32",
    "sienna": "#a0522d",
    "brown": "#a52a2a",
    "darkgray": "#a9a9a9",
    "darkgrey": "#a9a9a9",
    "lightblue": "#add8e6",
    "greenyellow": "#adff2f",
    "paleturquoise": "#afeeee",
    "lightsteelblue": "#b0c4de",
    "powderblue": "#b0e0e6",
    "firebrick": "#b22222",
    "darkgoldenrod": "#b8860b",
    "mediumorchid": "#ba55d3",
    "rosybrown": "#bc8f8f",
    "darkkhaki": "#bdb76b",
    "silver": "#c0c0c0",
    "mediumvioletred": "#c71585",
    "indianred": "#cd5c5c",
    "peru": "#cd853f",
    "chocolate": "#d2691e",
    "tan": "#d2b48c",
    "lightgray": "#d3d3d3",
    "lightgrey": "#d3d3d3",
    "thistle": "#d8bfd8",
    "orchid": "#da70d6",
    "goldenrod": "#daa520",
    "palevioletred": "#db7093",
    "crimson": "#dc143c",
    "gainsboro": "#dcdcdc",
    "plum": "#dda0dd",
    "burlywood": "#deb887",
    "lightcyan": "#e0ffff",
    "lavender": "#e6e6fa",
    "darksalmon": "#e9967a",
    "violet": "#ee82ee",
    "palegoldenrod": "#eee8aa",
    "lightcoral": "#f08080",
    "khaki": "#f0e68c",
    "aliceblue": "#f0f8ff",
    "honeydew": "#f0fff0",
    "azure": "#f0ffff",
    "sandybrown": "#f4a460",
    "wheat": "#f5deb3",
    "beige": "#f5f5dc",
    "whitesmoke": "#f5f5f5",
    "mintcream": "#f5fffa",
    "ghostwhite": "#f8f8ff",
    "salmon": "#fa8072",
    "antiquewhite": "#faebd7",
    "linen": "#faf0e6",
    "lightgoldenrodyellow": "#fafad2",
    "oldlace": "#fdf5e6",
    "red": "#ff0000",
    "fuchsia": "#ff00ff",
    "magenta": "#ff00ff",
    "deeppink": "#ff1493",
    "orangered": "#ff4500",
    "tomato": "#ff6347",
    "hotpink": "#ff69b4",
    "coral": "#ff7f50",
    "darkorange": "#ff8c00",
    "lightsalmon": "#ffa07a",
    "orange": "#ffa500",
    "lightpink": "#ffb6c1",
    "pink": "#ffc0cb",
    "gold": "#ffd700",
    "peachpuff": "#ffdab9",
    "navajowhite": "#ffdead",
    "moccasin": "#ffe4b5",
    "bisque": "#ffe4c4",
    "mistyrose": "#ffe4e1",
    "blanchedalmond": "#ffebcd",
    "papayawhip": "#ffefd5",
    "lavenderblush": "#fff0f5",
    "seashell": "#fff5ee",
    "cornsilk": "#fff8dc",
    "lemonchiffon": "#fffacd",
    "floralwhite": "#fffaf0",
    "snow": "#fffafa",
    "yellow": "#ffff00",
    "lightyellow": "#ffffe0",
    "ivory": "#fffff0",
    "white": "#ffffff",
}


def color_as_decimal(
    color: Optional[str] = "#000000",
) -> Optional[DeviceRGB | DeviceGray]:
    """
    Convert a web color name to a (R, G, B) color tuple.
    cf. https://en.wikipedia.org/wiki/Web_colors#HTML_color_names
    """
    if not color or not color.strip():
        return None
    color = color.strip()
    # CSS functional notation, as written by many HTML editors: rgb(255, 0, 0)
    if color.lower().startswith("rgb("):
        return color_from_rgb_string(color.lower())
    # Checks if color is a name and gets the hex value
    hexcolor = COLOR_DICT.get(color.lower(), color)
    # Like browsers, a legacy HTML color of six hex digits may omit the "#"
    if re.fullmatch(r"[0-9a-fA-F]{6}", hexcolor):
        hexcolor = "#" + hexcolor
    return color_from_hex_string(hexcolor)


def _html_color(color: Optional[str]) -> Optional[DeviceRGB | DeviceGray]:
    """
    A color or bgcolor attribute value, or None for "transparent": in these HTML
    attributes it is an error that browsers ignore, keeping the inherited color.
    """
    if color is not None and color.strip().lower() == "transparent":
        return None
    return _css_color(color)


def _css_color(color: Optional[str]) -> Optional[DeviceRGB | DeviceGray]:
    """
    The color of a CSS declaration, or None if it is missing or invalid:
    like browsers, an invalid CSS declaration is ignored, with a warning.
    """
    if color is None:
        return None
    try:
        return color_as_decimal(color)
    except ValueError:
        LOGGER.warning('Ignoring invalid CSS color "%s"', color)
        return None


def parse_css_style(style_attr: str) -> dict[str, str]:
    """Parse `style="..."` HTML attributes, and return a dict of key-value"""
    style: dict[str, str] = {}
    for element in style_attr.split(";"):
        if not element:
            continue
        pair = element.split(":")
        if len(pair) == 2 and pair[0] and pair[1]:
            attr, value = pair
            attr = attr.strip()
            # Like browsers, property names are case-insensitive: COLOR is color.
            # Custom properties such as --Main are case-sensitive, so they are kept.
            if not attr.startswith("--"):
                attr = attr.lower()
            style[attr] = value.strip()
    return style


def _split_important(value: str) -> tuple[str, bool]:
    "Remove a trailing !important flag from a CSS value, in linear time."
    head = value.rstrip()
    if head[-9:].lower() == "important":
        head = head[:-9].rstrip()
        if head.endswith("!"):
            return head[:-1].rstrip(), True
    return value, False


def _parse_style_attribute(style_attr: str) -> dict[str, str]:
    """
    The declarations of a style attribute, without their "!important" flags.
    Like in browsers, an !important declaration wins over a later normal one.
    """
    style: dict[str, str] = {}
    important: set[str] = set()
    for declaration in style_attr.split(";"):
        for attr, raw_value in parse_css_style(declaration).items():
            value, is_important = _split_important(raw_value)
            if is_important:
                important.add(attr)
            elif attr in important:
                continue
            style[attr] = value
    return style


def _parse_html_dimension(val: str | None, default_unit: str = "pt") -> float:
    """Parse a numeric HTML attribute length into points (pt)."""
    if not val:
        return 0.0
    val_str = str(val).strip()
    if not val_str:
        return 0.0
    try:
        return resolve_length(val_str, default_unit=default_unit)
    except (ValueError, KeyError):
        return 0.0


def _parse_html_percentage(val: str) -> float:
    """Parse an HTML percentage such as "50%"; an invalid one is 0, like an invalid length."""
    try:
        percentage = float(val[:-1])
    except ValueError:
        return 0.0
    return percentage if math.isfinite(percentage) else 0.0


def _collapse_text_runs(line: Sequence[TextRun]) -> list[TextRun]:
    """
    Remove the whitespaces at the start & end of this line. If it has several parts, like browsers,
    also replace every other sequence of whitespaces by a single space.
    Like browsers, non-breaking spaces are kept, but a line made of spaces only, of any
    kind, is empty.
    """
    if not any(run.text.strip() for run in line):
        return []
    texts = [run for run in line if run.text.strip(_WS_STRIP_CHARS)]
    if len(texts) == 1:
        return [texts[0]._replace(text=texts[0].text.strip(_WS_STRIP_CHARS))]
    runs: list[TextRun] = []
    follows_space = True
    for run in line:
        text = _WS_SUB_PAT.sub(" ", run.text)
        if follows_space:
            text = text.lstrip(" ")
        if text:
            runs.append(run._replace(text=text))
            follows_space = text.endswith(" ")
    if runs and follows_space:
        last_run = runs.pop()
        if last_run.text != " ":
            runs.append(last_run._replace(text=last_run.text[:-1]))
    return runs


def _parse_html_integer(value: str | None, default: int) -> int:
    """Read a signed ASCII integer prefix after optional HTML whitespace."""
    match = re.match(r"[ \t\n\f\r]*([+-]?[0-9]+)", value or "")
    if not match:
        return default
    try:
        return int(match.group(1))
    except ValueError:  # Exceeds Python's integer string conversion limit.
        return default


def _parse_html_span(val: str | None) -> int:
    """Parse a colspan / rowspan attribute like browsers do: an invalid value or one below 1 means 1."""
    match = re.match(r"\s*\+?(\d+)", val or "")
    return max(int(match.group(1)), 1) if match else 1


def _parse_line_height(val: str | None) -> float | None:
    """Parse a line-height; an invalid or non-finite one is None, so the default is used."""
    if not val:
        return None
    val = val.strip()
    try:
        # like in CSS, 150% is the same as 1.5
        line_height = float(val[:-1]) / 100 if val.endswith("%") else float(val)
    except ValueError:
        return None
    if val.endswith("%") and line_height < 0:
        return None  # invalid in CSS
    return line_height if math.isfinite(line_height) else None


def _fill_missing_widths(
    widths: Sequence[Optional[tuple[float, bool]]],
    table_width_pt: float,
    usable_width_pt: Optional[float] = None,
) -> list[float]:
    """
    The column widths of a table whose first row gives a width (a number, and whether
    it is a percentage of the table width) to only some of its columns. Like browsers,
    the other columns share the space that the rest leave; if there is none, they get
    the average width.

    `usable_width_pt` is the table width without the gaps between its columns,
    which is what the columns really share out. It defaults to the table width.
    """
    if usable_width_pt is None:
        usable_width_pt = table_width_pt
    given = [
        table_width_pt * width / 100 if is_percentage else width
        for width, is_percentage in (w for w in widths if w is not None)
    ]
    missing = widths.count(None)
    left = usable_width_pt - sum(given)
    share = left / missing if left > 0 else sum(given) / len(given)
    filled = iter(given)
    return [share if w is None else next(filled) for w in widths]


class HTMLFragment(PDFString):
    """A percent-encoded HTML target that may refer to a later anchor."""

    def resolve(self, names: Container[str]) -> PDFString:
        if self in names:
            return self
        decoded = unquote(self)
        if decoded in names:
            return PDFString(decoded, encrypt=True)
        raise FPDFException(
            f"Named destination '{self}' was referenced but never set with set_link(name=...)"
        )


class HTML2FPDF(HTMLParser):
    "Render basic HTML to FPDF"

    # void elements, which never have an end tag, and elements whose end tag is optional
    HTML_UNCLOSED_TAGS = (
        "area",
        "base",
        "br",
        "col",
        "dd",
        "dt",
        "embed",
        "hr",
        "img",
        "input",
        "li",
        "link",
        "meta",
        "source",
        "td",
        "th",
        "tr",
        "track",
        "wbr",
    )
    TABLE_LINE_HEIGHT = 1.3

    def __init__(
        self,
        pdf: "FPDF",
        image_map: Callable[[str], str] = lambda src: src,
        li_tag_indent: Optional[float] = None,
        dd_tag_indent: Optional[float] = None,
        table_line_separators: bool = False,
        ul_bullet_char: str = "disc",
        li_prefix_color: ColorInput = (190, 0, 0),
        heading_sizes: Optional[dict[str, float]] = None,
        pre_code_font: Optional[str] = None,
        warn_on_tags_not_matching: bool = True,
        tag_indents: Optional[dict[str, float]] = None,
        tag_styles: Optional[dict[str, TextStyle]] = None,
        font_family: str = "times",
        render_title_tag: bool = False,
    ) -> None:
        """
        Args:
            pdf (fpdf.fpdf.FPDF): an instance of `FPDF`
            image_map (function): an optional one-argument function that map `<img>` "src" to new image URLs
            li_tag_indent (int): [**DEPRECATED since v2.7.9**]
                numeric indentation of `<li>` elements - Set `tag_styles` instead
            dd_tag_indent (int): [**DEPRECATED since v2.7.9**]
                numeric indentation of `<dd>` elements - Set `tag_styles` instead
            table_line_separators (bool): enable horizontal line separators in `<table>`. Defaults to `False`.
            ul_bullet_char (str): bullet character preceding `<li>` items in `<ul>` lists.
                You can also specify special bullet names like `"circle"`, `"square"` or `"disc"` (the default).
                Can also be configured using the HTML `type` attribute of `<ul>` tags.
            li_prefix_color (tuple, str, fpdf.drawing.DeviceCMYK, fpdf.drawing.DeviceGray, fpdf.drawing.DeviceRGB): color for bullets
                or numbers preceding `<li>` tags. This applies to both `<ul>` & `<ol>` lists.
            heading_sizes (dict): [**DEPRECATED since v2.7.9**]
                font size per heading level names ("h1", "h2"...) - Set `tag_styles` instead
            pre_code_font (str): [**DEPRECATED since v2.7.9**]
                font to use for `<pre>` & `<code>` blocks - Set `tag_styles` instead
            warn_on_tags_not_matching (bool): control warnings production for unmatched HTML tags. Defaults to `True`.
            tag_indents (dict): [**DEPRECATED since v2.8.0**]
                mapping of HTML tag names to numeric values representing their horizontal left indentation. - Set `tag_styles` instead
            tag_styles (dict[str, fpdf.fonts.TextStyle]): mapping of HTML tag names to `fpdf.TextStyle` or `fpdf.FontFace` instances
            font_family (str): optional font family. Default to Times.
            render_title_tag (bool): Render the document <title> at the beginning of the PDF. Default to False.
        """
        super().__init__()
        self.pdf = pdf
        self.ul_bullet_char = ul_bullet_char
        self.image_map = image_map
        self.li_prefix_color = (
            color_as_decimal(li_prefix_color)
            if isinstance(li_prefix_color, str)
            else convert_to_device_color(li_prefix_color)
        )
        self.warn_on_tags_not_matching = warn_on_tags_not_matching
        # The following 4 attributes are there to serve as "temporary state",
        # so that changes to those settings are saved,
        # but not reflected onto self.pdf yet,
        # and only "effectively" applied when self._write_paragraph() is called.
        # This way, we often avoid useless operators in the PDF content stream.
        self.font_family: str = pdf.font_family or font_family
        self.font_size_pt: float = pdf.font_size_pt
        self.font_emphasis = TextEmphasis.NONE
        self.font_color: Optional[DeviceRGB | DeviceGray | DeviceCMYK] = pdf.text_color
        # For historical / backward-compatibility reasons,
        # write_html() sets an active font (Times by default):
        self.pdf.set_font(
            family=self.font_family,
            size=self.font_size_pt,
            style=self.font_emphasis.style,
        )
        self.style_stack: list[FontFace] = []  # list of FontFace
        # the open elements with "break-after: page", as indexes in _tags_stack
        self._break_after: list[int] = []
        self._page_of_last_break: Optional[tuple[int, int]] = None
        self.follows_trailing_space = False  # The last write has ended with a space.
        self.follows_heading = False  # We don't want extra space below a heading.
        self.align: Optional[float | Align] = None
        self._center_depth = 0  # number of open <center> elements
        self.heading_level: Optional[int] = None
        # outline section of the heading being parsed, None before its first text
        self._heading_section: Optional[OutlineSection] = None
        self._tags_stack: list[str] = []
        self._column = self.pdf.text_columns(skip_leading_spaces=True)
        # bottom margin still due if the paragraph ends with the image just drawn
        self._margin_below_image: float = 0
        self._paragraph: Optional["Paragraph"] = self._column.paragraph()
        # paragraph with the indentation and bullet of the last <li>
        self._li_paragraph: Optional["Paragraph"] = None
        # <pre>-related properties:
        self._pre_formatted = False  # preserve whitespace while True.
        self._line_break_pending = False  # set by <div>
        # nothing written yet to <pre>, remove one initial nl:
        self._pre_started = False
        # <a>-related properties:
        self.href: int | str = ""
        # <ul>/<ol>-related properties:
        self.indent = 0
        self.line_height_stack: list[float | None] = []
        self.ol_type: dict[int, str] = (
            {}
        )  # when inside a <ol> tag, can be "a", "A", "i", "I" or "1"
        self.bullet: list[int | str] = []
        # <title>-related properties:
        self.render_title_tag = render_title_tag
        self._in_title = False
        # id / <a name> targets waiting for the next text to be rendered:
        self._pending_anchors: list[str] = []
        # those of a <table> or its cells, set once the table is rendered:
        self._table_anchors: list[tuple[str, int]] = []
        self._in_style_or_script = False
        # <table>-related properties:
        self.table_line_separators = table_line_separators
        self.table: Optional[Table] = (
            None  # becomes a Table instance when processing <table> tags
        )
        # the width of each cell of the first row of the current table (None if it has none)
        self.first_row_widths: list[Optional[tuple[float, bool]]] = []
        self.table_row: Optional[Row] = (
            None  # becomes a Row instance when processing <tr> tags
        )
        self.tr: Optional[dict[str, Optional[str]]] = (
            None  # becomes a dict of attributes when processing <tr> tags
        )
        self.td_th: Optional[dict[str, Any]] = (
            None  # becomes a dict of attributes when processing <td>/<th> tags
        )
        # whether the parser is inside the <thead> of the current table,
        # and how many <tr> rows that <thead> has: they are the heading rows
        self.in_thead = False
        self.thead_rows = 0
        self._row_group_id = 0
        self._active_row_group: Optional[int] = None
        self._row_groups: list[int] = []
        #                    "inserted" is a special attribute indicating that a cell has be inserted in self.table_row
        # the runs of text of every line of the current <td>/<th>, that are separated by <br>,
        # and the last tag met inside it that prevents adding more text to them:
        self._td_th_lines: list[list[TextRun]] = [[]]
        self._td_th_unsupported_tag: Optional[str] = None
        self._td_th_text_continues = False  # no tag was met since the last text
        self._td_th_style_level = 0  # number of styles stacked outside the cell
        # link & vertical position of the text outside the cell:
        self._td_th_outer_href: int | str = ""
        self._td_th_outer_char_vpos = CharVPos.LINE

        self.tag_styles = _scale_units(pdf, DEFAULT_TAG_STYLES)
        for tag, tag_style in (tag_styles or {}).items():
            if tag not in DEFAULT_TAG_STYLES:
                raise NotImplementedError(
                    f"Cannot set style for HTML tag <{tag}> (contributions are welcome to add support for this)"
                )
            if not isinstance(tag_style, FontFace):
                raise ValueError(
                    f"tag_styles values must be instances of FontFace or TextStyle - received: {tag_style}"
                )
            # We convert FontFace values provided for block tags into TextStyle values:
            if tag in BLOCK_TAGS and not isinstance(tag_style, TextStyle):
                # pylint: disable=redefined-loop-name
                tag_style = TextStyle(
                    font_family=tag_style.family,
                    font_style=(
                        "" if not tag_style.emphasis else tag_style.emphasis.style
                    ),
                    font_size_pt=tag_style.size_pt,
                    color=tag_style.color,
                    fill_color=tag_style.fill_color,
                    # Using default tag margins:
                    t_margin=self.tag_styles[
                        tag
                    ].t_margin,  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType, reportUnknownArgumentType]
                    l_margin=self.tag_styles[
                        tag
                    ].l_margin,  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType, reportUnknownArgumentType]
                    b_margin=self.tag_styles[
                        tag
                    ].b_margin,  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType, reportUnknownArgumentType]
                )
            self.tag_styles[tag] = tag_style
        if heading_sizes is not None:
            warnings.warn(
                (
                    "The heading_sizes parameter is deprecated since v2.7.9 "
                    "and will be removed in a future release. "
                    "Set the `tag_styles` parameter instead."
                ),
                DeprecationWarning,
                stacklevel=get_stack_level(),
            )
            for tag, size in heading_sizes.items():
                self.tag_styles[tag] = self.tag_styles[tag].replace(font_size_pt=size)
        if pre_code_font is not None:
            warnings.warn(
                (
                    "The pre_code_font parameter is deprecated since v2.7.9 "
                    "and will be removed in a future release. "
                    "Set the `tag_styles` parameter instead."
                ),
                DeprecationWarning,
                stacklevel=get_stack_level(),
            )
            code_style = self.tag_styles["code"]
            pre_style = self.tag_styles["pre"]
            if isinstance(code_style, TextStyle):
                code_style = code_style.replace(font_family=pre_code_font)
            else:
                code_style = code_style.replace(family=pre_code_font)
            if isinstance(pre_style, TextStyle):
                pre_style = pre_style.replace(font_family=pre_code_font)
            else:
                pre_style = pre_style.replace(family=pre_code_font)
            self.tag_styles["code"] = code_style
            self.tag_styles["pre"] = pre_style
        if dd_tag_indent is not None:
            warnings.warn(
                (
                    "The dd_tag_indent parameter is deprecated since v2.7.9 "
                    "and will be removed in a future release. "
                    "Set the `tag_styles` parameter instead."
                ),
                DeprecationWarning,
                stacklevel=get_stack_level(),
            )
            self.tag_styles["dd"] = self.tag_styles["dd"].replace(
                l_margin=dd_tag_indent
            )
        if li_tag_indent is not None:
            warnings.warn(
                (
                    "The li_tag_indent parameter is deprecated since v2.7.9 "
                    "and will be removed in a future release. "
                    "Set the `tag_styles` parameter instead."
                ),
                DeprecationWarning,
                stacklevel=get_stack_level(),
            )
            self.tag_styles["li"] = self.tag_styles["li"].replace(
                l_margin=li_tag_indent
            )
        if tag_indents:
            warnings.warn(
                (
                    "The tag_indents parameter is deprecated since v2.8.0 "
                    "and will be removed in a future release. "
                    "Set the `tag_styles` parameter instead."
                ),
                DeprecationWarning,
                stacklevel=get_stack_level(),
            )
            for tag, indent in tag_indents.items():
                if tag not in self.tag_styles:
                    raise NotImplementedError(
                        f"Cannot set style for HTML tag <{tag}> (contributions are welcome to add support for this)"
                    )
                self.tag_styles[tag] = self.tag_styles[tag].replace(l_margin=indent)

    @staticmethod
    def _normalize_l_margin(l_margin: Any) -> float | Align:
        if isinstance(l_margin, Align):
            return l_margin
        if isinstance(l_margin, (int, float)):
            return float(l_margin)
        return 0.0

    def _new_paragraph(
        self,
        align: Optional[float | Align] = None,
        line_height: Optional[float] = 1.0,
        top_margin: float = 0,
        bottom_margin: float = 0,
        indent: float | Align = 0,
        bullet: Optional[str] = None,
    ) -> None:
        prev_paragraph = self._paragraph
        self._end_paragraph()
        self.align = align
        if isinstance(indent, Align):
            # Explicit alignment takes priority over alignment provided as TextStyle.l_margin:
            if not self.align:
                self.align = indent
            indent = 0
        # like browsers, <center> also centers the blocks nested in it
        if not self.align and self._center_depth and bullet is None:
            self.align = Align.C
        if not top_margin and bullet is None and not self.follows_heading:
            top_margin = self.font_size_pt / self.pdf.k
        prev_family = self.pdf.font_family
        prev_style = self.pdf.font_style
        prev_size = self.pdf.font_size_pt

        prev_underline = self.pdf.underline
        prev_strikethrough = self.pdf.strikethrough
        prev_current_font = self.pdf.current_font
        prev_font_set = self.pdf.current_font_is_set_on_page
        page = self.pdf.page
        # Set page to 0 to prevent set_font from writing redundant Tf operators to the PDF stream
        self.pdf.page = 0
        self.pdf.set_font(
            family=self.font_family,
            style=self.font_emphasis.style,
            size=self.font_size_pt,
        )
        self.pdf.page = page

        self._paragraph = self._column.paragraph(
            text_align=self.align if isinstance(self.align, Align) else None,
            line_height=line_height,
            skip_leading_spaces=not self._pre_formatted,
            top_margin=top_margin,
            bottom_margin=bottom_margin,
            indent=indent,
            bullet_string=bullet or "",
        )
        if bullet is not None:
            self._li_paragraph = self._paragraph
        elif (
            prev_paragraph
            and prev_paragraph is self._li_paragraph
            and not prev_paragraph.rendered_flag
        ):
            # <li><p>...</p></li>: the text of the item starts in this new paragraph,
            # so it takes over the indentation and the bullet, if there is one
            self._paragraph.indent += prev_paragraph.indent
            pending = prev_paragraph.bullet
            if pending and pending.text_line:
                pending.text_line = pending.text_line._replace(
                    height=pending.fragments[0].font_size * self._paragraph.line_height
                )
                self._paragraph.bullet = pending
            self._li_paragraph = self._paragraph
        self._paragraph.anchors.extend(self._pending_anchors)
        self._pending_anchors.clear()
        self.pdf.font_family = prev_family
        self.pdf.font_style = prev_style
        self.pdf.font_size_pt = prev_size
        self.pdf.current_font = prev_current_font
        self.pdf.current_font_is_set_on_page = prev_font_set
        self.pdf.underline = prev_underline
        self.pdf.strikethrough = prev_strikethrough
        self.follows_trailing_space = True
        self.follows_heading = False

    def _end_paragraph(self) -> None:
        self.align = None
        if not self._paragraph:
            return
        paragraph = self._paragraph
        self._column.end_paragraph()
        position = self.pdf.page, self.pdf.y
        self._column.render()
        # the paragraph ends with an image: no text line below it adds the margin
        margin, self._margin_below_image = self._margin_below_image, 0
        if (
            position == (self.pdf.page, self.pdf.y)
            and self.pdf.y + margin < self.pdf.page_break_trigger
        ):
            self.pdf.y += margin
        # anchors of text that rendered nothing (e.g. only spaces): current position
        self._set_anchors(paragraph.unrendered_anchors)
        self._set_anchors(paragraph.anchors)
        self._paragraph = None
        self.follows_trailing_space = True

    def _break_page_after_elements(self, first_index: int) -> None:
        'Add the page break of the ended elements that have "break-after: page"'
        if not any(index >= first_index for index in self._break_after):
            return
        self._break_after = [i for i in self._break_after if i < first_index]
        self._end_paragraph()
        self._force_page_break()

    def _force_page_break(self) -> None:
        # like browsers, adjacent forced breaks make a single one
        if self._page_of_last_break != self._written_on_page():
            # pylint: disable=protected-access
            self.pdf._perform_page_break()  # pyright: ignore[reportPrivateUsage]
            self._page_of_last_break = self._written_on_page()

    def _written_on_page(self) -> tuple[int, int]:
        "The current page, and how much content it has"
        contents = cast(bytearray, self.pdf.pages[self.pdf.page].contents)
        return self.pdf.page, len(contents)

    def _omitted_end_tag(self, tag: str) -> Optional[int]:
        "Index of the element with a page break that the start of <tag> ends"
        for index in self._break_after:
            opened = self._tags_stack[index]
            if opened == "p" and tag in BLOCK_TAGS + ("table", "div", "hr"):
                return index
            if opened in ("li", "dt", "dd"):
                siblings = ("li",) if opened == "li" else ("dt", "dd")
                if tag in siblings and not any(
                    t in ("ul", "ol", "dl") for t in self._tags_stack[index + 1 :]
                ):
                    return index
        return None

    def _take_table_anchors(self) -> None:
        "Keep the pending anchors of a table with the index of the row they are in."
        assert self.table is not None
        # the <table> itself, or a target between rows, belongs to the next row
        row_index = len(self.table.rows) - (self.table_row is not None)
        self._table_anchors.extend(
            (anchor, row_index) for anchor in self._pending_anchors
        )
        self._pending_anchors.clear()

    def _set_anchors(self, anchors: list[str]) -> None:
        "Set the anchors that no rendered line has taken at the current position."
        for anchor in anchors:
            self.pdf.set_link(name=anchor, y=self.pdf.y)
        anchors.clear()

    def _render_text_before_image(self) -> None:
        "Render the pending text of the paragraph, that goes on below the image."
        paragraph = self._paragraph
        if not paragraph or not paragraph.has_text:
            return
        # those margins are the ones of the paragraph, not of its parts
        bottom_margin, paragraph.bottom_margin = paragraph.bottom_margin, 0
        self._column.render()
        paragraph.top_margin, paragraph.bottom_margin = 0, bottom_margin
        self._margin_below_image = bottom_margin
        self.follows_trailing_space = True

    def _write_paragraph(self, text: str, link: Optional[int | str] = None) -> None:
        if not text:
            return
        if not self._paragraph:
            self._new_paragraph()
        # The following local stack is required
        # in order for FPDF._get_current_graphics_state()
        # to properly capture the current graphics state,
        # and then to be able to drop those temporary changes,
        # because they will only be "effectively" applied in .end_paragraph().
        # pylint: disable=protected-access
        self.pdf._push_local_stack()  # pyright: ignore[reportPrivateUsage]
        prev_page = self.pdf.page
        self.pdf.page = 0
        self.pdf.set_font(
            family=self.font_family,
            size=self.font_size_pt,
            style=self.font_emphasis.style,
        )
        if self.font_color != self.pdf.text_color and self.font_color is not None:
            self.pdf.set_text_color(self.font_color)
        assert self._paragraph is not None
        self._paragraph.anchors.extend(self._pending_anchors)
        self._pending_anchors.clear()
        if self._line_break_pending:
            self._line_break_pending = False
            fragments = (
                self._paragraph._text_fragments  # pyright: ignore[reportPrivateUsage]
            )
            if fragments and not fragments[-1].string.endswith("\n"):
                self._paragraph.write("\n")
        self._paragraph.write(text, link=link)
        self.pdf.page = prev_page
        self.pdf._pop_local_stack()  # pyright: ignore[reportPrivateUsage]

    def _ln(self, h: Optional[float] = None) -> None:
        if self._paragraph:
            self._paragraph.ln(h=h)
        else:
            self._column.ln(h=h)
        self.follows_trailing_space = True

    def handle_data(self, data: str) -> None:
        if self._in_style_or_script:
            # like browsers, the content of <style> and <script> is never displayed
            return
        if self._in_title:
            if self.pdf.title:
                LOGGER.warning('Ignoring repeated <title> "%s"', data)
            else:
                self.pdf.set_title(data)
            if not self.render_title_tag:
                return
        if self.td_th is not None:
            self._add_table_cell_text(data)
        elif self.table is not None:
            # ignore anything else than td inside a table
            pass
        elif self._pre_formatted:  # pre blocks
            # If we want to mimic the exact HTML semantics about newlines at the
            # beginning and end of the block, then this needs some more thought.
            if data.startswith("\n") and self._pre_started:
                if data.endswith("\n"):
                    data = data[1:-1]
                else:
                    data = data[1:]
            self._pre_started = False
            self._write_data(data)
        else:
            data = _WS_SUB_PAT.sub(" ", data)
            if self.follows_trailing_space and data[0] == " ":
                self._write_data(data[1:])
            else:
                self._write_data(data)
            self.follows_trailing_space = data[-1] == " "

    def _write_data(self, data: str) -> None:
        if self.href:
            if self.heading_level and not self.pdf.section_title_styles:
                self._add_to_heading_section(data)
            self.put_link(data)
        else:
            if self.heading_level:
                if self.pdf.section_title_styles:
                    raise NotImplementedError(
                        "Combining write_html() & section styles is currently not supported."
                        " You can open up an issue on github.com/py-pdf/fpdf2 if this is something you would like to see implemented."
                    )
                self._add_to_heading_section(data)
            self._write_paragraph(data)

    def _add_to_heading_section(self, data: str) -> None:
        "A heading is a single outline section, even when its text comes in several parts"
        if self._heading_section is None:
            assert self.heading_level is not None
            self.pdf.start_section(data, self.heading_level - 1, strict=False)
            # pylint: disable=protected-access
            self._heading_section = self.pdf._outline[-1]
        else:
            self._heading_section.name += data

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._pre_started = False
        self._track_table_cell_tag(tag)
        attrs_dict: dict[str, str | None] = dict(attrs)
        del attrs
        css_style = _parse_style_attribute(attrs_dict.get("style") or "")
        ended = self._omitted_end_tag(tag)
        if ended is not None:
            self._break_page_after_elements(ended)
        self._tags_stack.append(tag)
        # like browsers, an id and the name of an <a> are targets for href="#..." links;
        # the destination is set where the target is rendered (see _write_paragraph)
        for anchor in (
            attrs_dict.get("id"),
            attrs_dict.get("name") if tag == "a" else None,
        ):
            if (
                anchor
                and anchor.strip()
                and anchor.strip() not in self._pending_anchors
            ):
                self._pending_anchors.append(anchor.strip())
        if css_style.get("break-before") == "page":
            self._end_paragraph()
            # pylint: disable=protected-access
            self.pdf._perform_page_break()  # pyright: ignore[reportPrivateUsage]
        if tag == "a":
            # <a name="..."> and <a id="..."> are anchors, not links: no href means plain text
            self.href = attrs_dict.get("href") or ""
            if self.href == "#":
                # An empty fragment is the top of the document, as in browsers.
                # add_link() measures from the top of the current page, which may
                # not have the height of the first one, e.g. in landscape
                link = self.pdf.add_link(page=1)
                self.pdf.links[link].top = self.pdf.pages[1].dimensions()[1]
                self.href = link
            elif self.href.startswith("#") and "%" in self.href:
                self.href = HTMLFragment(self.href[1:], encrypt=True)
            else:
                name = self.href[1:]
                destination = self.pdf.named_destinations.get(name)
                if (
                    self.href.startswith("#")
                    and name.lower() == "top"
                    # missing, or a placeholder left by FPDF.link() on page 0
                    and (destination is None or not destination.page_number)
                ):
                    # Like browsers, "#top" is the top of the document, unless an
                    # element has this id: its anchor then moves the destination
                    link = self.pdf.add_link(page=1, name=name)
                    self.pdf.links[link].top = self.pdf.pages[1].dimensions()[1]
                try:
                    page = int(self.href)
                    self.href = self.pdf.add_link(page=page)
                except ValueError:
                    pass
        if tag == "div" and self.td_th is None:
            # its content starts on a new line
            self._line_break_pending = True
            self.follows_trailing_space = True
        if tag == "br":
            if self.heading_level and self._heading_section is not None:
                self._heading_section.name += " "
            if self.td_th is not None:
                self._td_th_lines.append([])
            else:
                self._write_paragraph("\n")
        if tag == "hr":
            self._end_paragraph()
            width_str = css_style.get("width", attrs_dict.get("width"))
            if width_str:
                width_str = width_str.strip()
                if width_str.endswith("%"):
                    hr_width = self.pdf.epw * _parse_html_percentage(width_str) / 100
                else:
                    hr_width = _parse_html_dimension(width_str) / self.pdf.k
                if hr_width < 0:
                    hr_width = self.pdf.epw
            else:
                hr_width = self.pdf.epw
            # Centering:
            x_start = self.pdf.l_margin + (self.pdf.epw - hr_width) / 2
            self.pdf.line(
                x1=x_start,
                y1=self.pdf.y,
                x2=x_start + hr_width,
                y2=self.pdf.y,
            )
            self._write_paragraph("\n")
        if tag == "p":
            self.style_stack.append(
                FontFace(
                    family=self.font_family,
                    emphasis=self.font_emphasis,
                    size_pt=self.font_size_pt,
                    color=self.font_color,
                )
            )
            align: Optional[Align] = None
            if "align" in attrs_dict:
                try:
                    align_str = attrs_dict.get("align")
                    align = Align.coerce(align_str) if align_str is not None else None
                except ValueError:
                    align = None
            line_height_str = css_style.get(
                "line-height", attrs_dict.get("line-height")
            )
            # "line-height" attributes are not valid in HTML,
            # but we support it for backward compatibility,
            # because fpdf2 honors it since 2.6.1 and PR #629
            # YYY parse and convert non-float line_height values
            line_height = _parse_line_height(line_height_str)
            tag_style = self.tag_styles[tag]
            if tag_style.color is not None and tag_style.color != self.font_color:
                self.font_color = tag_style.color
            if tag_style.family is not None and tag_style.family != self.font_family:
                self.font_family = tag_style.family
            if tag_style.size_pt is not None and tag_style.size_pt != self.font_size_pt:
                self.font_size_pt = tag_style.size_pt
            if tag_style.emphasis:
                self.font_emphasis |= tag_style.emphasis
            if isinstance(tag_style, TextStyle):
                t_margin = tag_style.t_margin
                b_margin = tag_style.b_margin
                l_margin = tag_style.l_margin
            else:
                t_margin = b_margin = l_margin = 0.0
            l_margin = self._normalize_l_margin(l_margin)
            self._new_paragraph(
                align=align,
                line_height=line_height or 1.0,
                top_margin=t_margin,
                bottom_margin=b_margin,
                indent=l_margin,
            )
        if tag in HEADING_TAGS:
            self.style_stack.append(
                FontFace(
                    family=self.font_family,
                    emphasis=self.font_emphasis,
                    size_pt=self.font_size_pt,
                    color=self.font_color,
                )
            )
            self.heading_level = 0 if tag == "title" else int(tag[1:])
            self._heading_section = None
            tag_style = self.tag_styles[tag]
            hsize = (tag_style.size_pt or self.font_size_pt) / self.pdf.k
            align = None
            if "align" in attrs_dict:
                try:
                    align_str = attrs_dict.get("align")
                    align = Align.coerce(align_str) if align_str is not None else None
                except ValueError:
                    align = None
            if isinstance(tag_style, TextStyle):
                t_margin = tag_style.t_margin
                b_margin = tag_style.b_margin
                l_margin = tag_style.l_margin
            else:
                t_margin = b_margin = l_margin = 0.0
            l_margin = self._normalize_l_margin(l_margin)
            self._new_paragraph(
                align=align,
                top_margin=t_margin,
                bottom_margin=b_margin * hsize,
                indent=l_margin,
            )
            css_color = _css_color(css_style.get("color"))
            attr_color = None
            if css_color is None:
                # "color" attributes are not valid in HTML,
                # but we support it for backward compatibility:
                attr_color = _html_color(attrs_dict.get("color"))
            if css_color is not None:
                self.font_color = css_color
            elif attr_color is not None:
                self.font_color = attr_color
            elif tag_style.color is not None and tag_style.color != self.font_color:
                self.font_color = tag_style.color
            if tag_style.family is not None and tag_style.family != self.font_family:
                self.font_family = tag_style.family
            if tag_style.size_pt is not None and tag_style.size_pt != self.font_size_pt:
                self.font_size_pt = tag_style.size_pt
            if tag_style.emphasis:
                self.font_emphasis |= tag_style.emphasis
        if tag in (
            "b",
            "blockquote",
            "center",
            "code",
            "del",
            "em",
            "i",
            "dd",
            "dt",
            "pre",
            "s",
            "strong",
            "u",
        ):
            if tag in BLOCK_TAGS:
                self._end_paragraph()
            if tag == "center":
                self._center_depth += 1
            self.style_stack.append(
                FontFace(
                    family=self.font_family,
                    emphasis=self.font_emphasis,
                    size_pt=self.font_size_pt,
                    color=self.font_color,
                )
            )
            tag_style = self.tag_styles[tag]
            if tag_style.color:
                self.font_color = tag_style.color
            self.font_family = tag_style.family or self.font_family
            self.font_size_pt = tag_style.size_pt or self.font_size_pt
            if tag_style.emphasis:
                self.font_emphasis |= tag_style.emphasis
            if tag == "pre":
                self._pre_formatted = True
                self._pre_started = True
            if tag in BLOCK_TAGS:
                if tag == "dd":
                    # Not compliant with the HTML spec, but backward-compatible
                    # cf. https://github.com/py-pdf/fpdf2/pull/1217#discussion_r1666643777
                    self.follows_heading = True
                if isinstance(tag_style, TextStyle):
                    t_margin = tag_style.t_margin
                    b_margin = tag_style.b_margin
                    l_margin = tag_style.l_margin
                else:
                    t_margin = b_margin = l_margin = 0.0
                l_margin = self._normalize_l_margin(l_margin)
                self._new_paragraph(
                    line_height=(
                        self.line_height_stack[-1] if self.line_height_stack else None
                    ),
                    top_margin=t_margin,
                    bottom_margin=b_margin,
                    indent=l_margin,
                )
        if tag == "ul":
            self.indent += 1
            bullet_char = attrs_dict.get("type") or self.ul_bullet_char
            # like browsers, an unknown type keeps the default marker;
            # a single character is still used as the bullet itself
            if len(bullet_char) > 1 and bullet_char.lower() not in (
                "disc",
                "circle",
                "square",
                "none",
            ):
                bullet_char = self.ul_bullet_char
            self.bullet.append(bullet_char)
            line_height_str = css_style.get(
                "line-height", attrs_dict.get("line-height")
            )
            # "line-height" attributes are not valid in HTML,
            # but we support it for backward compatibility,
            # because fpdf2 honors it since 2.6.1 and PR #629
            # YYY parse and convert non-float line_height values
            # Invalid line-height: ignored, the default value is used
            line_height = _parse_line_height(line_height_str)
            self.line_height_stack.append(line_height)
            if self.indent == 1:
                tag_style = self.tag_styles[tag]
                if isinstance(tag_style, TextStyle):
                    t_margin = tag_style.t_margin
                    b_margin = tag_style.b_margin
                    l_margin = tag_style.l_margin
                else:
                    t_margin = b_margin = l_margin = 0.0
                l_margin = self._normalize_l_margin(l_margin)
                self._new_paragraph(
                    line_height=0,
                    top_margin=t_margin,
                    bottom_margin=b_margin,
                    indent=l_margin,
                )
                self._write_paragraph("\u00a0")
            self._end_paragraph()
        if tag == "ol":
            self.indent += 1
            start = _parse_html_integer(attrs_dict.get("start"), 1)
            self.bullet.append(start - 1)
            ol_type = attrs_dict.get("type") or "1"
            # like browsers, an unknown type (they are case-sensitive) gives numbers
            self.ol_type[self.indent] = (
                ol_type if ol_type in ("1", "a", "A", "i", "I") else "1"
            )
            line_height_str = css_style.get("line-height") or attrs_dict.get(
                "line-height"
            )
            # "line-height" attributes are not valid in HTML,
            # but we support it for backward compatibility,
            # because fpdf2 honors it since 2.6.1 and PR #629
            # YYY parse and convert non-float line_height values
            # Invalid line-height: ignored, the default value is used
            line_height = _parse_line_height(line_height_str)
            self.line_height_stack.append(line_height)
            if self.indent == 1:
                tag_style = self.tag_styles[tag]
                if isinstance(tag_style, TextStyle):
                    t_margin = tag_style.t_margin
                    b_margin = tag_style.b_margin
                    l_margin = tag_style.l_margin
                else:
                    t_margin = b_margin = l_margin = 0.0
                l_margin = self._normalize_l_margin(l_margin)
                self._new_paragraph(
                    line_height=0,
                    top_margin=t_margin,
                    bottom_margin=b_margin,
                    indent=l_margin,
                )
                self._write_paragraph("\u00a0")
            self._end_paragraph()
        if tag == "li":
            prev_text_color = self.pdf.text_color
            self.pdf.text_color = self.li_prefix_color
            if self.bullet:
                bullet = self.bullet[self.indent - 1]
            else:
                # Allow <li> to be used outside of <ul> or <ol>.
                bullet = self.ul_bullet_char
            if not isinstance(bullet, int):
                bullet = ul_prefix(bullet, self.pdf.is_ttf_font)
            if not isinstance(bullet, str):
                # A value attribute restarts numbering at this item.
                bullet = _parse_html_integer(attrs_dict.get("value"), bullet + 1)
                self.bullet[self.indent - 1] = bullet
                ol_type = self.ol_type[self.indent]
                bullet = f"{ol_prefix(ol_type, bullet)}."
            tag_style = self.tag_styles[tag]
            if isinstance(tag_style, TextStyle):
                b_margin = tag_style.b_margin
                l_margin = tag_style.l_margin
                t_margin = tag_style.t_margin
            else:
                b_margin = l_margin = t_margin = 0.0
            l_margin = self._normalize_l_margin(l_margin)
            numeric_indent = 0.0 if isinstance(l_margin, Align) else l_margin
            self._new_paragraph(
                line_height=(
                    self.line_height_stack[-1] if self.line_height_stack else None
                ),
                indent=numeric_indent * self.indent,
                top_margin=t_margin,
                bottom_margin=b_margin,
                bullet=bullet,
            )
            self.pdf.text_color = prev_text_color
        if tag == "font":
            self.style_stack.append(
                FontFace(
                    family=self.font_family,
                    emphasis=self.font_emphasis,
                    size_pt=self.font_size_pt,
                    color=self.font_color,
                )
            )
            font_color = _html_color(attrs_dict.get("color"))
            if font_color is not None:
                self.font_color = font_color
            if "font-size" in css_style:
                font_size_str = css_style.get("font-size") or ""
                try:
                    # like browsers, a CSS length such as "14pt" or "12px";
                    # a number without a unit is still read as points
                    font_size = resolve_length(font_size_str)
                    # like browsers, a negative or infinite font size is ignored
                    if math.isfinite(font_size) and font_size >= 0:
                        self.font_size_pt = font_size
                except ValueError:
                    pass
            elif "size" in attrs_dict:
                font_size_str = attrs_dict.get("size") or ""
                try:
                    font_size = float(font_size_str)
                    # "+2" is a step relative to the current size, not a size in
                    # points: relative sizes are not supported, so it is ignored
                    if (
                        math.isfinite(font_size)
                        and font_size >= 0
                        and not font_size_str.strip().startswith("+")
                    ):
                        self.font_size_pt = font_size
                except ValueError:
                    pass
            if "face" in attrs_dict:
                face = attrs_dict.get("face") or ""
                # pylint: disable=protected-access
                catalog = (
                    self.pdf._resource_catalog  # pyright: ignore[reportPrivateUsage]
                )
                # bold and italic select the font file; underline and strikethrough do not
                style = "".join(c for c in self.font_emphasis.style if c in "BI")
                try:
                    # like browsers, the first available font of a list such as
                    # "Arial, Helvetica, sans-serif"; set_font() then adds it,
                    # with its checks (such as PDF/A requiring embedded fonts)
                    self.font_family = catalog.resolve_font_family(face, style)
                except KeyError:
                    # no font of the list is available: set_font() reports it, as before
                    self.font_family = face.lower()
        if tag == "table":
            if self.table is not None:
                parent = self.td_th["tag"] if self.td_th is not None else "table"
                raise NotImplementedError(
                    f"Unsupported nested HTML tags inside <{parent}> element: <table>"
                )
            self._end_paragraph()
            width: Optional[float] = None
            width_str = css_style.get("width") or attrs_dict.get("width")
            if width_str:
                width_str = width_str.strip()
                if width_str.endswith("%"):
                    width = self.pdf.epw * _parse_html_percentage(width_str) / 100
                else:
                    width = _parse_html_dimension(width_str) / self.pdf.k
                if width <= 0:  # like browsers, an invalid width is ignored
                    width = None
                elif width > self.pdf.epw:
                    LOGGER.warning(
                        'Table width="%s" is wider than the page: using the page width',
                        width_str,
                    )
                    width = self.pdf.epw
            if "border" not in attrs_dict:  # default borders
                borders_layout = (
                    "HORIZONTAL_LINES"
                    if self.table_line_separators
                    else "SINGLE_TOP_LINE"
                )
            else:
                borders_str = attrs_dict["border"] or ""
                try:
                    if int(borders_str) > 0:  # explicitly enabled borders
                        borders_layout = (
                            "ALL"
                            if self.table_line_separators
                            else "NO_HORIZONTAL_LINES"
                        )
                    else:  # explicitly disabled borders
                        borders_layout = "NONE"
                except ValueError:
                    borders_layout = "NONE"
            try:
                align = Align.coerce(
                    (attrs_dict.get("align") or "").strip() or "CENTER"
                )
            except ValueError:  # like browsers, an invalid alignment is ignored
                align = Align.C
            if align not in (Align.L, Align.C, Align.R):  # e.g. "justify" or "X"
                align = Align.C
            padding = None
            if "cellpadding" in attrs_dict:
                pad_val = attrs_dict["cellpadding"]
                match = unit_splitter.match((pad_val or "").strip())
                if match and not match.group("unit"):
                    try:
                        padding = float(match.group("value"))
                    except ValueError:
                        padding = 0.0
                else:
                    padding = _parse_html_dimension(pad_val) / self.pdf.k
                if padding < 0:
                    padding = None

            sp_val = attrs_dict.get("cellspacing")
            if sp_val is not None:
                match = unit_splitter.match((sp_val or "").strip())
                if match and not match.group("unit"):
                    try:
                        spacing = float(match.group("value"))
                    except ValueError:
                        spacing = 0.0
                else:
                    spacing = _parse_html_dimension(sp_val) / self.pdf.k
                if spacing < 0:
                    # An invalid (negative) cellspacing is ignored, like browsers do
                    spacing = 0.0
            else:
                spacing = 0.0
            self.first_row_widths = []
            self.in_thead = False
            self.thead_rows = 0
            self._row_group_id = 0
            self._active_row_group = None
            self._row_groups = []
            self.table = Table(
                self.pdf,
                align=align,
                borders_layout=borders_layout,
                line_height=self.font_size_pt / self.pdf.k * self.TABLE_LINE_HEIGHT,
                width=width,
                padding=padding,
                gutter_width=spacing,
                gutter_height=spacing,
            )
            self._ln()
        if tag == "thead" and self.table is not None:
            if not self.table.rows:
                self.in_thead = True
            self._row_group_id += 1
            self._active_row_group = self._row_group_id
        if tag in ("tbody", "tfoot") and self.table is not None:
            # the </thead> end tag can be omitted before <tbody> or <tfoot>
            self.in_thead = False
            self._row_group_id += 1
            self._active_row_group = self._row_group_id
        if tag == "tr":
            if not self.table:
                raise FPDFException("Invalid HTML: <tr> used outside any <table>")
            self._end_table_cell()
            self.tr = {k.lower(): v for k, v in attrs_dict.items()}
            self.table_row = self.table.row()
            if self.in_thead:
                self.thead_rows += 1
            if self._active_row_group is None:
                self._row_group_id += 1
                self._active_row_group = self._row_group_id
            self._row_groups.append(self._active_row_group)
        if tag in ("td", "th"):
            if not self.table or not self.table_row:
                raise FPDFException(f"Invalid HTML: <{tag}> used outside any <tr>")
            self._end_table_cell()
            self.td_th = {k.lower(): v for k, v in attrs_dict.items()}
            self.td_th["tag"] = tag
            self._td_th_lines = [[]]
            self._td_th_unsupported_tag = None
            self._td_th_style_level = len(self.style_stack)
            self._td_th_outer_href = self.href
            self._td_th_outer_char_vpos = self.pdf.char_vpos
            if tag == "th":
                if "align" not in self.td_th:
                    self.td_th["align"] = "CENTER"
            elif (
                len(self.table.rows) == 1
                and not self.table_row.cells
                and not self.in_thead
            ):
                # => we are in the 1st <tr>, outside any <thead>, and the 1st cell is a <td>
                # => we do not treat the first row as a header
                # pylint: disable=protected-access
                self.table._first_row_as_headings = (
                    False  # pyright: ignore[reportPrivateUsage]
                )
                self.table._num_heading_rows = 0  # pyright: ignore[reportPrivateUsage]
            if "height" in attrs_dict:
                LOGGER.warning(
                    'Ignoring unsupported height="%s" specified on a <%s>',
                    attrs_dict["height"],
                    tag,
                )
            cell_width: Optional[tuple[float, bool]] = None
            if "width" in attrs_dict:
                width_str = (attrs_dict["width"] or "0").strip()
                if len(self.table.rows) == 1:  # => first table row
                    if width_str.endswith("%"):
                        cell_width = (_parse_html_percentage(width_str), True)
                    else:
                        cell_width = (_parse_html_dimension(width_str), False)
                    if cell_width[0] <= 0:
                        cell_width = None
                else:
                    LOGGER.warning(
                        'Ignoring width="%s" specified on a <%s> that is not in the first <tr>',
                        width_str,
                        tag,
                    )
            if len(self.table.rows) == 1:
                # a cell that spans several columns gives each of them an equal part
                span = _parse_html_span(attrs_dict.get("colspan"))
                check_column_count(len(self.first_row_widths) + span)
                if cell_width is None:
                    self.first_row_widths.extend([None] * span)
                else:
                    self.first_row_widths.extend(
                        [(cell_width[0] / span, cell_width[1])] * span
                    )
                if cell_width is not None:
                    # pylint: disable=protected-access
                    self.table._col_widths = [
                        w[0] for w in self.first_row_widths if w is not None
                    ]
        # like browsers, an <img> with an empty source draws nothing
        if tag == "img" and (attrs_dict.get("src") or "").strip():
            width = max(_parse_html_dimension(attrs_dict.get("width")), 0) / self.pdf.k
            height = (
                max(_parse_html_dimension(attrs_dict.get("height")), 0) / self.pdf.k
            )
            if self.table_row:  # => <img> in a <table>
                if width or height:
                    LOGGER.warning(
                        'Ignoring unsupported "width" / "height" set on <img> element'
                    )
                if self.align:
                    LOGGER.warning("Ignoring unsupported <img> alignment")
                self._insert_table_cell_text()
                self.table_row.cell(
                    img=attrs_dict["src"],
                    img_fill_width=True,
                    link=self.href or None,
                    alt_text=attrs_dict.get("alt"),
                )
                assert self.td_th is not None
                self.td_th["inserted"] = True
                self._take_table_anchors()
                return
            self._render_text_before_image()
            x: float | Align = self.pdf.get_x()
            if self.align:
                x = self.align
            elif self._center_depth:
                x = Align.C
            width_str = (attrs_dict.get("width") or "").strip()
            if width_str.endswith("%"):  # as for <hr> and <table>
                # a negative width is invalid: the image keeps its natural size
                percentage = max(_parse_html_percentage(width_str), 0)
                width = self.pdf.epw * percentage / 100
            info = self.pdf.image(
                self.image_map(attrs_dict["src"] or ""),
                x=x,
                w=width,
                h=height,
                link=self.href,
                alt_text=attrs_dict.get("alt"),
            )
            # targets point to the top of the image, after any page break it caused
            for anchor in self._pending_anchors:
                self.pdf.set_link(name=anchor, y=self.pdf.y - info.rendered_height)
            self._pending_anchors.clear()
        if tag == "toc":
            self._end_paragraph()
            self.pdf.set_font(
                family=self.font_family,
                size=self.font_size_pt,
                style=self.font_emphasis.style,
            )
            if self.font_color != self.pdf.text_color and self.font_color is not None:
                self.pdf.set_text_color(self.font_color)
            self.pdf.insert_toc_placeholder(
                self.render_toc, pages=int(attrs_dict.get("pages") or "1")
            )
        if tag == "table" or self.table is not None:
            # table cells are not rendered as paragraphs: the row position is used
            self._take_table_anchors()
        if tag == "sup":
            self.pdf.char_vpos = CharVPos.SUP
        if tag == "sub":
            self.pdf.char_vpos = CharVPos.SUB
        if tag == "title":
            self._in_title = True
        if tag in ("style", "script"):
            self._in_style_or_script = True
        if css_style.get("break-after") == "page":
            if tag in ("br", "hr", "img"):
                self._end_paragraph()
                self._force_page_break()
            elif self.table is not None:
                # a table cannot be split: the page breaks after it
                self._break_after.append(
                    len(self._tags_stack) - 1 - self._tags_stack[::-1].index("table")
                )
            else:
                self._break_after.append(len(self._tags_stack) - 1)

    def handle_endtag(self, tag: str) -> None:
        # the last open <tag> is ended, together with the elements opened inside it
        ended = next(
            (
                i
                for i in range(len(self._tags_stack) - 1, -1, -1)
                if self._tags_stack[i] == tag
            ),
            None,
        )
        # like browsers, the end of a list or of its item also ends an open <p>
        if (
            tag in ("ul", "ol", "dl", "li")
            and ended is not None
            and "p" in self._tags_stack[ended + 1 :]
        ):
            self.handle_endtag("p")
        self._track_table_cell_tag(tag)
        # like browsers, an end tag without a start tag does not end any element
        while (
            ended is not None
            and self._tags_stack
            and tag != self._tags_stack[-1]
            and self._tags_stack[-1] in self.HTML_UNCLOSED_TAGS
        ):
            self._tags_stack.pop()
        if not self._tags_stack:
            if self.warn_on_tags_not_matching:
                LOGGER.warning(
                    "Unexpected HTML end tag </%s>, start tag may be missing?", tag
                )
        elif tag == self._tags_stack[-1]:
            self._tags_stack.pop()
        elif self.warn_on_tags_not_matching:
            LOGGER.warning(
                "Unexpected HTML end tag </%s>, start tag was <%s>",
                tag,
                self._tags_stack[-1],
            )
        if tag == "a":
            self.href = ""
        if tag == "div" and self.td_th is None:
            # what follows starts on a new line
            self._line_break_pending = True
            self.follows_trailing_space = True
        if tag == "p":
            if self.style_stack:
                font_face = self.style_stack.pop()
                self.font_family = font_face.family or self.font_family
                self.font_size_pt = font_face.size_pt or self.font_size_pt
                self.font_emphasis = font_face.emphasis or TextEmphasis.NONE
                self.font_color = font_face.color
            self._end_paragraph()
            self.align = None
        if tag in HEADING_TAGS:
            self.heading_level = None
            if self.style_stack:
                font_face = self.style_stack.pop()
                self.font_family = font_face.family or self.font_family
                self.font_size_pt = font_face.size_pt or self.font_size_pt
                self.font_emphasis = font_face.emphasis or TextEmphasis.NONE
                self.font_color = font_face.color
            self._end_paragraph()
            self.follows_heading = True  # We don't want extra space below a heading.
        if tag in (
            "b",
            "blockquote",
            "center",
            "code",
            "del",
            "em",
            "i",
            "dd",
            "dt",
            "pre",
            "s",
            "strong",
            "u",
        ):
            if self.style_stack:
                font_face = self.style_stack.pop()
                self.font_family = font_face.family or self.font_family
                self.font_size_pt = font_face.size_pt or self.font_size_pt
                self.font_emphasis = font_face.emphasis or TextEmphasis.NONE
                self.font_color = font_face.color
            if tag == "center" and self._center_depth:
                self._center_depth -= 1
            if tag == "pre":
                self._pre_formatted = False
                self._pre_started = False
            if tag in BLOCK_TAGS:
                self._end_paragraph()
        if tag in ("ul", "ol"):
            self._end_paragraph()
            if tag == "ol":
                self.ol_type.pop(self.indent)
            self.indent -= 1
            self.line_height_stack.pop()
            self.bullet.pop()
        if tag == "table":
            assert self.table is not None
            self._end_table_cell()
            # like browsers, a rowspan that goes past the last row of its row group
            # (<thead>, <tbody>, <tfoot>) stops at the end of that group
            rows = self.table.rows
            group_ends: dict[int, int] = {}
            for i, group in enumerate(self._row_groups):
                group_ends[group] = i + 1
            for i, row in enumerate(rows):
                limit = (
                    group_ends[self._row_groups[i]]
                    if i < len(self._row_groups)
                    else len(rows)
                )
                for j, cell in enumerate(row.cells):
                    if isinstance(cell, Cell) and cell.rowspan > limit - i:
                        row.cells[j] = replace(cell, rowspan=limit - i)
            self._row_groups.clear()
            self._active_row_group = None
            # like browsers, the rows of an explicit <thead> are the heading rows,
            # whatever their cells are, so that a <th rowspan> inside the <thead>
            # stays within the heading; tables without one keep the first-cell rule
            # pylint: disable=protected-access
            if self.thead_rows:
                self.table._first_row_as_headings = True
                self.table._num_heading_rows = self.thead_rows
            self.in_thead = False
            if None in self.first_row_widths and any(self.first_row_widths):
                # some cells of the first row have no width: they share the rest
                # pylint: disable=protected-access
                table_width = float(self.table._width or self.pdf.epw)
                usable_width = (
                    table_width
                    - (len(self.first_row_widths) - 1) * self.table._gutter_width
                    - 2 * float(self.table._outer_border_margin[0])
                )
                self.table._col_widths = _fill_missing_widths(
                    self.first_row_widths,
                    table_width * self.pdf.k,
                    usable_width * self.pdf.k,
                )
            self.table.render()
            # table targets: where their row was rendered, after any page break
            positions = self.table.row_positions or [(self.pdf.page, self.pdf.y)]
            for anchor, row_index in self._table_anchors:
                page, y = positions[min(row_index, len(positions) - 1)]
                self.pdf.set_link(name=anchor, y=y, page=page)
            self._table_anchors.clear()
            self.table = None
            self._ln()
        if tag == "thead":
            self.in_thead = False
            self._active_row_group = None
        if tag in ("tbody", "tfoot"):
            self._active_row_group = None
        if tag == "tr":
            self._end_table_cell()
            self.tr = None
            self.table_row = None
        if tag in ("td", "th"):
            assert (
                self.td_th is not None
                and self.tr is not None
                and self.table_row is not None
            )
            self._end_table_cell()
        if tag == "font":
            if self.style_stack:
                font_face = self.style_stack.pop()
                self.font_family = font_face.family or self.font_family
                self.font_size_pt = font_face.size_pt or self.font_size_pt
                self.font_emphasis = font_face.emphasis or TextEmphasis.NONE
                self.font_color = font_face.color
        if tag == "sup":
            self.pdf.char_vpos = CharVPos.LINE
        if tag == "sub":
            self.pdf.char_vpos = CharVPos.LINE
        if tag == "title":
            self._in_title = False
        if tag in ("style", "script"):
            self._in_style_or_script = False
        if ended is not None:
            self._break_page_after_elements(ended)

    def _track_table_cell_tag(self, tag: str) -> None:
        self._td_th_text_continues = False
        if self.td_th is not None and tag not in TABLE_CELL_INLINE_TAGS:
            self._td_th_unsupported_tag = tag

    def _add_table_cell_text(self, data: str) -> None:
        "Add some text to the current <td> or <th>, with the current style and link"
        assert self.td_th is not None
        if not data.strip():
            # it may separate two words, as in <b>a</b> <i>b</i>, or be non-breaking
            # spaces before the first word, as in &nbsp;<b>a</b>
            if (
                any(self._td_th_lines) or data.strip(_WS_STRIP_CHARS)
            ) and not self._td_th_unsupported_tag:
                self._append_table_cell_run(data)
            return
        if "inserted" not in self.td_th and not any(
            run.text.strip() for line in self._td_th_lines for run in line
        ):
            # a single block of text can be nested in any tags
            self._td_th_unsupported_tag = None
        if self._td_th_unsupported_tag:
            raise NotImplementedError(
                f"Unsupported nested HTML tags inside <{self.td_th['tag']}> element:"
                f" <{self._td_th_unsupported_tag}>"
            )
        self._append_table_cell_run(data)

    def _append_table_cell_run(self, data: str) -> None:
        assert self.td_th is not None
        family, size_pt, color = self.font_family, self.font_size_pt, self.font_color
        emphasis = self.font_emphasis
        if self.td_th["tag"] == "th":
            emphasis |= TextEmphasis.B
        if self.href:
            tag_style = self.tag_styles["a"]
            family = tag_style.family or family
            size_pt = tag_style.size_pt or size_pt
            color = tag_style.color or color
            emphasis |= tag_style.emphasis or TextEmphasis.NONE
        line = self._td_th_lines[-1]
        if self._td_th_text_continues:
            # the text was only split by a comment, which is not displayed
            line[-1] = line[-1]._replace(text=line[-1].text + data)
            return
        line.append(
            TextRun(
                data,
                FontFace(family, emphasis, size_pt, color),
                self.pdf.char_vpos,
                self.href or None,
            )
        )
        self._td_th_text_continues = True

    def _insert_table_cell_text(self) -> None:
        "Insert a cell with the text of the current <td> or <th>, if it has some"
        lines, self._td_th_lines = self._td_th_lines, [[]]
        # like browsers, a <br> starts a new line of the cell, but not at its end
        while lines and not _collapse_text_runs(lines[-1]):
            lines.pop()
        if not lines:
            return
        assert self.td_th is not None and self.table_row is not None
        text_runs: list[TextRun] = []
        line_breaks = 0
        for line in lines:
            for run in _collapse_text_runs(line):
                text_runs.append(run._replace(text="\n" * line_breaks + run.text))
                line_breaks = 0
            line_breaks += 1
        font_face, char_vpos, link = text_runs[0][1:]
        has_text_runs = char_vpos != CharVPos.LINE or any(
            run[1:] != text_runs[0][1:] for run in text_runs
        )
        align = self.td_th.get("align")
        if align is None and self.tr is not None:
            align = self.tr.get("align")
        if align:
            try:
                align = Align.coerce(align)
            except ValueError:
                # like browsers, and like <p>, ignore a value such as "middle",
                # keeping the default: <th> cells are centered
                align = Align.C if self.td_th.get("tag") == "th" else None
        bgcolor = _html_color(self.td_th.get("bgcolor"))
        if bgcolor is None and self.tr is not None:
            # like for a missing one, the color of the row is used
            bgcolor = _html_color(self.tr.get("bgcolor"))
        style = None
        if has_text_runs:
            if bgcolor:
                # an empty emphasis, as for the other cells of a colored row
                style = FontFace(emphasis=TextEmphasis.NONE, fill_color=bgcolor)
        else:
            family = (
                font_face.family if font_face.family != self.pdf.font_family else None
            )
            size_pt = (
                font_face.size_pt
                if font_face.size_pt != self.pdf.font_size_pt
                else None
            )
            if (
                family
                or font_face.emphasis
                or size_pt
                or bgcolor
                or font_face.color != self.pdf.text_color
            ):
                style = font_face.replace(
                    family=family, size_pt=size_pt, fill_color=bgcolor
                )
        cell = self.table_row.cell(
            text="".join(run.text for run in text_runs),
            align=align,
            link=None if has_text_runs else link,
            style=style,
            colspan=_parse_html_span(self.td_th.get("colspan")),
            rowspan=_parse_html_span(self.td_th.get("rowspan")),
        )
        if has_text_runs:
            assert isinstance(cell, Cell)
            self.table_row.cells[-1] = replace(cell, text_runs=text_runs)
        self.td_th["inserted"] = True

    def _end_table_cell(self) -> None:
        """
        End the current <td> or <th>, if any. Its end tag is optional: like in browsers,
        a cell also ends at the start of the next cell or row, and at the end of its
        row or table.
        """
        if self.td_th is None:
            return
        self._insert_table_cell_text()
        if (
            "inserted" not in self.td_th
            and self.tr is not None
            and self.table_row is not None
        ):
            # the cell has no text and no image => we insert an empty cell:
            bgcolor = _html_color(self.td_th.get("bgcolor"))
            if bgcolor is None:
                bgcolor = _html_color(self.tr.get("bgcolor"))
            style = FontFace(fill_color=bgcolor) if bgcolor else None
            colspan = _parse_html_span(self.td_th.get("colspan"))
            rowspan = _parse_html_span(self.td_th.get("rowspan"))
            self.table_row.cell(text="", style=style, colspan=colspan, rowspan=rowspan)
        # a tag that was not closed only applies to its cell:
        self.href = self._td_th_outer_href
        self.pdf.char_vpos = self._td_th_outer_char_vpos
        if len(self.style_stack) > self._td_th_style_level:
            font_face = self.style_stack[self._td_th_style_level]
            del self.style_stack[self._td_th_style_level :]
            self.font_family = font_face.family or self.font_family
            self.font_size_pt = font_face.size_pt or self.font_size_pt
            self.font_emphasis = font_face.emphasis or TextEmphasis.NONE
            self.font_color = font_face.color
        self.td_th = None

    def feed(self, data: str) -> None:
        super().feed(data)
        # HTMLParser waits for more data after an "&" that may start an entity, as in "Q&A"
        self.close()
        while self._tags_stack and self._tags_stack[-1] in self.HTML_UNCLOSED_TAGS:
            self._tags_stack.pop()
        self._end_paragraph()  # render the final chunk of text and clean up our local context.
        self._break_page_after_elements(0)  # elements whose end tag is missing
        self._set_anchors(self._pending_anchors)
        if self._tags_stack and self.warn_on_tags_not_matching:
            LOGGER.warning("Missing HTML end tag for <%s>", self._tags_stack[-1])

    def put_link(self, text: str) -> None:
        "Insert a hyperlink"
        prev_style = FontFace(
            family=self.font_family,
            emphasis=self.font_emphasis,
            size_pt=self.font_size_pt,
            color=self.font_color,
        )
        tag_style = self.tag_styles["a"]
        if tag_style.color:
            self.font_color = tag_style.color
        self.font_family = tag_style.family or self.font_family
        self.font_size_pt = tag_style.size_pt or self.font_size_pt
        if tag_style.emphasis:
            self.font_emphasis |= tag_style.emphasis
        self._write_paragraph(text, link=self.href)
        # Restore previous style:
        self.font_family = prev_style.family or self.font_family
        self.font_size_pt = prev_style.size_pt or self.font_size_pt
        self.font_emphasis = prev_style.emphasis or TextEmphasis.NONE
        self.font_color = prev_style.color

    # pylint: disable=no-self-use
    def render_toc(self, pdf: "FPDF", outline: list[OutlineSection]) -> None:
        "This method can be overridden by subclasses to customize the Table of Contents style."
        pdf.ln()
        for section in outline:
            link = pdf.add_link(page=section.page_number)
            text = f"{' ' * section.level * 2} {section.name}"
            text += f" {'.' * (60 - section.level * 2 - len(section.name))} {section.page_number}"
            pdf.multi_cell(
                w=pdf.epw,
                h=pdf.font_size,
                text=text,
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
                link=link,
            )

    # Subclasses of _markupbase.ParserBase must implement this:
    def error(self, message: str) -> None:
        raise RuntimeError(message)


def _scale_units(
    pdf: "FPDF", in_tag_styles: dict[str, FontFace | TextStyle]
) -> dict[str, FontFace | TextStyle]:
    conversion_factor = get_scale_factor("mm") / pdf.k
    out_tag_styles: dict[str, FontFace | TextStyle] = {}
    for tag_name, tag_style in in_tag_styles.items():
        if isinstance(tag_style, TextStyle):
            out_tag_styles[tag_name] = tag_style.replace(
                t_margin=tag_style.t_margin * conversion_factor,
                l_margin=(
                    tag_style.l_margin * conversion_factor
                    if isinstance(tag_style.l_margin, (int, float))
                    else tag_style.l_margin
                ),
                # the b_margin of a heading is a multiple of its font size, not a length
                b_margin=(
                    tag_style.b_margin
                    if tag_name in HEADING_TAGS
                    else tag_style.b_margin * conversion_factor
                ),
            )
        else:
            out_tag_styles[tag_name] = tag_style
    return out_tag_styles


def ul_prefix(ul_type: str, is_ttf_font: bool) -> str:
    # Like browsers, the keywords are case-insensitive: type="DISC" is a disc
    keyword = ul_type.lower()
    if keyword == "disc":
        return BULLET_UNICODE if is_ttf_font else MESSAGE_WAITING_WIN1252
    if keyword == "circle":
        return RING_OPERATOR_UNICODE if is_ttf_font else DEGREE_SIGN_WIN1252
    if keyword == "square":
        # Windows-1252 has no square, so core fonts fall back to the bullet
        return BLACK_SMALL_SQUARE_UNICODE if is_ttf_font else MESSAGE_WAITING_WIN1252
    if keyword == "none":
        # like browsers, list items without a marker, still indented
        return ""
    if len(ul_type) == 1:
        return ul_type
    raise NotImplementedError(f"Unsupported type: {ul_type}")


def ol_prefix(ol_type: str, index: int) -> int | str:
    if ol_type == "1":
        return index
    if ol_type in ("a", "A"):
        # Like browsers: a..z, then aa, ab..., and plain numbers below 1.
        if index < 1:
            return index
        letters = int_to_letters(index - 1)
        return letters.lower() if ol_type == "a" else letters
    if ol_type in ("i", "I"):
        # CSS Roman counters fall back to decimal outside this range.
        if not 1 <= index <= 3999:
            return index
        roman = int2roman(index)
        return roman.lower() if ol_type == "i" else roman
    raise NotImplementedError(f"Unsupported type: {ol_type}")


class HTMLMixin:
    """
    [**DEPRECATED since v2.6.0**]
    You can now directly use the `FPDF.write_html()` method
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        warnings.warn(
            (
                "The HTMLMixin class is deprecated since v2.6.0. "
                "Simply use the FPDF class as a replacement."
            ),
            DeprecationWarning,
            stacklevel=get_stack_level(),
        )
