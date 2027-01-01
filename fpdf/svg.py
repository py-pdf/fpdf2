"""
Utilities to parse SVG graphics into fpdf.drawing objects.

The contents of this module are internal to fpdf2, and not part of the public API.
They may change at any time without prior warning or any deprecation period,
in non-backward-compatible ways.

Usage documentation at: <https://py-pdf.github.io/fpdf2/SVG.html>
"""

# pyright: reportUnknownLambdaType=false, reportUnknownArgumentType=false, reportUnknownMemberType=false

import colorsys
import logging
import math
import re
from contextlib import contextmanager, nullcontext
from copy import copy, deepcopy
from dataclasses import dataclass
from os import PathLike
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    Generator,
    Mapping,
    NamedTuple,
    Optional,
    Sequence,
    cast,
)

# nosemgrep: python.lang.security.use-defused-xml.use-defused-xml
from xml.etree.ElementTree import fromstring as parse_xml_str  # nosec B405

from fontTools.svgLib.path import (
    parse_path,  # pyright: ignore[reportUnknownVariableType]
)

from . import html
from .clip_outline import outline_for_union
from .drawing import (
    BoundingBox,
    ClippingPath,
    GradientPaint,
    GraphicsContext,
    GraphicsStyle,
    InheritType,
    PaintedPath,
    PathPen,
    PatternPaint,
    Text,
    TextRun,
    points_transformed_by,
)
from .drawing_primitives import (
    Color,
    DeviceGray,
    DeviceRGB,
    Point,
    Transform,
    color_from_hex_string,
    color_from_rgb_string,
    force_nodocument,
)
from .enums import (
    ClippingPathIntersectionRule,
    GradientSpreadMethod,
    GradientUnits,
    IntersectionRule,
    PathPaintRule,
    ResourceAccessPolicy,
    StrokeCapStyle,
)
from .errors import FPDFSvgLimitExceeded
from .image_datastructures import ImageCache, VectorImageInfo
from .output import stream_content_for_raster_image
from .pattern import (
    merge_near_duplicates,
    shape_linear_gradient,
    shape_radial_gradient,
)

# pylint: disable=unused-import
from .util import absolute_length_units  # pyright: ignore[reportUnusedImport]
from .util import relative_length_units  # pyright: ignore[reportUnusedImport]
from .util import (
    resolve_length,
    unit_splitter,
)

# pylint: enable=unused-import

if TYPE_CHECKING:
    from xml.etree.ElementTree import Element  # nosec

    from .drawing import Renderable
    from .fpdf import FPDF
    from .output import ResourceCatalog


LOGGER = logging.getLogger(__name__)


# https://www.w3.org/TR/SVG/Overview.html

_HANDY_NAMESPACES = {
    "svg": "http://www.w3.org/2000/svg",
    "xlink": "http://www.w3.org/1999/xlink",
}

NUMBER_SPLIT = re.compile(r"(?:\s+,\s+|\s+,|,\s+|\s+|,)")
# the arguments may have a unit, as CSS writes them: rotate(45deg), translate(5px, 5px)
TRANSFORM_GETTER = re.compile(
    r"(matrix|rotate|scale|scaleX|scaleY|skew|skewX|skewY|translate|translateX|translateY)\(([^()]*)\)"
)

# Two numbers of a transform need nothing between them before a sign or a second
# decimal point, as in "translate(10-5)" or "scale(.5.6.7)". A number is matched
# whole, with its exponent and unit. A sign that follows it is taken to separate the
# two; a decimal point is only looked at, because it starts the next number.
_ADJACENT_NUMBERS_RE = re.compile(
    r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?(?:[a-z]+|%)?)(?:([+-])|(?=(\.)))?",
    re.IGNORECASE,
)


def _separate_numbers(match: re.Match[str]) -> str:
    number, sign, point = match.groups()
    return f"{number} {sign or ''}" if sign or point else number


# One coordinate of a points attribute, with the whitespace and comma that may follow it
COORDINATE_RE = re.compile(r"\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*,?")
CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
# A selector starts at the beginning of the stylesheet or after a brace.
# Retrying at every character of an unmatched selector would take quadratic time.
CSS_BLOCK_RE = re.compile(r"(?:\A|(?<=[{}]))([^{}]+)\{([^{}]*)\}")
# The start of an @media block, or a brace; a media query has no "@" in it
CSS_MEDIA_TOKEN_RE = re.compile(r"@media\b[^{};@]*\{|[{}]", re.IGNORECASE)
CSS_MEDIA_QUERY_TOKEN_RE = re.compile(r"[(),]|[^\s(),]+")

CSS_AT_KEYWORD_RE = re.compile(r"@[\w-]+")
# https://www.w3.org/TR/SVG11/painting.html#SpecifyingPaint
ICC_COLOR_RE = re.compile(r"\s+icc-color\([^)]*\)\s*$", re.IGNORECASE)

SVG_SWITCH_CONDITIONAL_ATTRIBUTES = (
    "requiredFeatures",
    "requiredExtensions",
    "systemLanguage",
)


def _normalize_css_value(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        return stripped
    return value


# a var(), with an optional fallback that can contain parentheses, as in rgb()
CSS_VAR_NAME_RE = re.compile(r"var\(\s*(--[\w-]+)", re.IGNORECASE)
CSS_CUSTOM_PROPERTY_RE = re.compile(r"--[\w-]+")
# to stop at fallbacks nested too deeply, and values that grow too long
_MAX_CSS_VAR_SUBSTITUTIONS = 16
_MAX_CSS_VAR_LENGTH = 10_000
_MAX_CSS_VAR_DEPTH = 64


def _substitute_css_var(
    value: str, properties: dict[str, Optional[str]], depth: int = 0
) -> Optional[str]:
    """
    A value with each var() replaced by the custom property it names, or else by its
    fallback; None if it is invalid: without either, or too deeply nested. A
    property of None is invalid, so its fallback is used. The fallback of a var()
    whose property is set is not read, as in CSS, so a var() inside it does not
    matter.
    """
    if depth > _MAX_CSS_VAR_SUBSTITUTIONS:
        return None
    lowered = value.lower()
    parts: list[str] = []
    length = 0
    position = 0
    while (start := lowered.find("var(", position)) >= 0:
        parts.append(value[position:start])
        # the closing parenthesis of this var(), and its first comma
        index, level, comma = start + 4, 1, -1
        while index < len(value) and level:
            char = value[index]
            if char == "(":
                level += 1
            elif char == ")":
                level -= 1
            elif char == "," and level == 1 and comma < 0:
                comma = index
            index += 1
        if level:
            return None
        end = index - 1
        name = value[start + 4 : comma if comma >= 0 else end].strip()
        if not CSS_CUSTOM_PROPERTY_RE.fullmatch(name):
            return None
        replacement = properties.get(name)
        if replacement is None and comma >= 0:
            replacement = _substitute_css_var(
                value[comma + 1 : end], properties, depth + 1
            )
        if replacement is None:
            return None
        length += start - position + len(replacement)
        if length > _MAX_CSS_VAR_LENGTH:
            return None
        parts.append(replacement)
        position = index
    parts.append(value[position:])
    return "".join(parts).strip()


def _cyclic_properties(references: dict[str, list[str]]) -> set[str]:
    """
    The properties that are part of a cycle of references: those of the strongly
    connected components, found with Tarjan's algorithm, without recursion.
    """
    cyclic: set[str] = set()
    order: dict[str, int] = {}
    lowest: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    for root in references:
        if root in order:
            continue
        pending = [(root, iter(references[root]))]
        order[root] = lowest[root] = len(order)
        stack.append(root)
        on_stack.add(root)
        while pending:
            name, remaining = pending[-1]
            reference = next(remaining, None)
            if reference is not None:
                if reference not in order:
                    order[reference] = lowest[reference] = len(order)
                    stack.append(reference)
                    on_stack.add(reference)
                    pending.append((reference, iter(references[reference])))
                elif reference in on_stack:
                    lowest[name] = min(lowest[name], order[reference])
                continue
            pending.pop()
            if pending:
                parent = pending[-1][0]
                lowest[parent] = min(lowest[parent], lowest[name])
            if lowest[name] == order[name]:
                component = [stack.pop()]
                while component[-1] != name:
                    component.append(stack.pop())
                on_stack.difference_update(component)
                if len(component) > 1 or name in references[name]:
                    cyclic.update(component)
    return cyclic


def _compute_custom_properties(
    own: dict[str, str], inherited: dict[str, Optional[str]]
) -> dict[str, Optional[str]]:
    """
    The computed values of the custom properties declared on an element: a var() in
    them refers to the computed custom properties of the same element, all those in a
    cycle are invalid, None, even when they have a fallback, and so are those with
    more than _MAX_CSS_VAR_DEPTH references one after the other, whatever the order
    of the declarations.
    """
    computed: dict[str, Optional[str]] = {}
    # the number of references in the longest chain that starts at a property
    depths: dict[str, int] = {}

    def references_of(name: str) -> list[str]:
        return [
            reference
            for reference in dict.fromkeys(CSS_VAR_NAME_RE.findall(own[name]))
            if reference in own
        ]

    def start(name: str) -> Optional[list[Any]]:
        """A frame to compute a property, or None if its value is known at once."""
        # the CSS-wide keywords: initial is the guaranteed-invalid value, and a
        # custom property is inherited, so inherit and unset are its inherited value
        keyword = own[name].strip().lower()
        if keyword in ("initial", "inherit", "unset"):
            computed[name] = None if keyword == "initial" else inherited.get(name)
            depths[name] = 0
            return None
        return [name, references_of(name), 0]

    for name in _cyclic_properties({name: references_of(name) for name in own}):
        computed[name] = None
        depths[name] = 0

    # without recursion, as a long chain of references would exceed its limit
    for root in own:
        frame = start(root) if root not in computed else None
        stack = [frame] if frame is not None else []
        while stack:
            frame = stack[-1]
            name, references, index = frame
            if index < len(references):
                frame[2] += 1
                reference = references[index]
                if reference not in computed:
                    child = start(reference)
                    if child is not None:
                        stack.append(child)
                continue
            stack.pop()
            depth = max((depths[reference] + 1 for reference in references), default=0)
            depths[name] = depth
            computed[name] = (
                None
                if depth > _MAX_CSS_VAR_DEPTH
                else _substitute_css_var(
                    own[name],
                    {
                        **inherited,
                        **{reference: computed[reference] for reference in references},
                    },
                )
            )
    return computed


# the initial values of the properties that are not inherited and that a var() can set
_INITIAL_VALUES = {
    "opacity": "1",
    "transform": "none",
    "stop-color": "black",
    "stop-opacity": "1",
}


def _stop_color(color: str) -> Any:
    return svgcolor(_light_color(color))


def _is_valid_value(name: str, value: str) -> bool:
    """Whether the converter of a property accepts a value, as after a var()."""
    converter = svg_attr_map.get(name)
    if name in ("opacity", "stop-opacity"):
        converter = clamp_float(0.0, 1.0)
    elif name == "stop-color":

        converter = _stop_color

    elif name == "transform":
        converter = convert_transforms
    if converter is None:
        return True
    try:
        converter(value)
    except (ValueError, TypeError):
        return False
    return True


_IMPORTANT_RE = re.compile(r"\s*!\s*important\s*$", re.IGNORECASE)


def _split_important(value: str) -> tuple[str, bool]:
    """Separate a CSS value from its "!important" flag, as in "fill: none !important"."""
    match = _IMPORTANT_RE.search(value)
    if match:
        return value[: match.start()], True
    return value, False


def _overrides(earlier: str, later: str) -> bool:
    """Whether a later declaration of a property replaces an earlier one: not when only
    the earlier one is !important."""
    return not (_split_important(earlier)[1] and not _split_important(later)[1])


# font: [style || variant || weight] size[/line-height] family
_FONT_SHORTHAND_RE = re.compile(
    (
        r"\s*(?P<prefix>(?:(?:italic|oblique|normal|small-caps|bold|bolder|lighter|[1-9]00)\s+)*)"
        r"(?P<size>(?:\d*\.)?\d+(?:px|pt|pc|mm|cm|in|q|em|ex|%)"
        r"|xx-small|x-small|small|medium|large|x-large|xx-large|smaller|larger)"
        r"(?:\s*/\s*[\w.%]+)?\s+(?P<family>\S.*?)\s*"
    ),
    re.IGNORECASE,
)


def _expand_font_shorthand(value: str) -> dict[str, str]:
    """
    The longhand properties set by a CSS font shorthand. A value that is not
    understood, such as "inherit", is kept as it is, so it sets none of them.
    """
    shorthand, important = _split_important(value)
    match = _FONT_SHORTHAND_RE.fullmatch(shorthand)
    if match is None:
        return {"font": value}
    words = match["prefix"].lower().split()
    declarations = {
        "font-style": next((w for w in words if w in ("italic", "oblique")), "normal"),
        "font-weight": next(
            (w for w in words if w.startswith("bold") or w.isdigit()), "normal"
        ),
        "font-size": match["size"],
        "font-family": match["family"],
    }
    if important:
        return {key: f"{val} !important" for key, val in declarations.items()}
    return declarations


_CLIP_RULE_VALUES = ("nonzero", "evenodd", "inherit", "initial", "unset", "revert")


def _parse_css_declarations(style: str) -> dict[str, str]:
    """
    The declarations of a style attribute or CSS rule, with their "!important" flags.
    A property declared twice is resolved while the flags are known, so that
    "fill: red !important; fill: blue" keeps red.
    """
    declarations: dict[str, str] = {}
    for declaration in style.split(";"):
        parsed = html.parse_css_style(declaration)
        if "font" in parsed:
            parsed = _expand_font_shorthand(parsed["font"])
        for key, value in parsed.items():
            if _is_invalid_declaration(key, value):
                continue
            if key not in declarations or _overrides(declarations[key], value):
                declarations[key] = value
    return declarations


def _parse_style_attribute(style: str) -> dict[str, str]:
    """The declarations of a style attribute, without their "!important" flags."""
    return {
        key: _split_important(value)[0]
        for key, value in _parse_css_declarations(style).items()
    }


def _has_switch_conditional_attrs(tag: "Element") -> bool:
    return any(
        attribute in tag.attrib for attribute in SVG_SWITCH_CONDITIONAL_ATTRIBUTES
    )


@force_nodocument
class Percent(float):
    """class to represent percentage values"""


@dataclass(frozen=True)
class SVGLimits:
    """
    Configurable limits for SVG processing.

    A limit set to None disables that specific check. Disabling or raising limits
    should only be done for SVG input from trusted sources.
    """

    max_use_depth: int | None = 32
    "Maximum depth allowed while resolving nested SVG <use> references."

    max_resolved_elements: int | None = 100_000
    "Maximum number of elements allowed after resolving SVG control flow and instantiating pattern tiles."

    max_reused_path_segments: int | None = 250_000
    "Maximum path segments reused by SVG references, clipping and new pattern tiles."

    max_element_depth: int | None = 128
    "Maximum nesting depth in the input XML tree, with the SVG root at depth zero."

    def __post_init__(self) -> None:
        self._validate_limit("max_element_depth", self.max_element_depth)
        self._validate_limit("max_reused_path_segments", self.max_reused_path_segments)
        self._validate_limit("max_use_depth", self.max_use_depth)
        self._validate_limit("max_resolved_elements", self.max_resolved_elements)

    @staticmethod
    def _validate_limit(name: str, value: int | None) -> None:
        if value is not None and value <= 0:
            raise ValueError(f"{name} must be a positive integer or None")


def _path_segment_count(item: Any, *, include_clip: bool = True) -> int:
    """Count drawing commands, including any clip copied with the drawing."""
    if isinstance(item, _SVGClippingPathUnion):
        return sum(_path_segment_count(shape) for shape in item.shapes)
    if isinstance(item, PaintedPath):
        item = item.get_graphics_context()
    if not isinstance(item, GraphicsContext):
        return 0
    count = (
        _path_segment_count(item.clipping_path)
        if include_clip and item.clipping_path
        else 0
    )
    for child in item.path_items:
        if isinstance(child, (GraphicsContext, PaintedPath)):
            count += _path_segment_count(child)
        else:
            count += 1
    return count


def _resolved_element_cost(item: Any) -> int:
    if isinstance(item, GraphicsContext):
        return 1 + sum(_resolved_element_cost(child) for child in item.path_items)
    return 1


angle_units = {
    "deg": math.tau / 360,
    "grad": math.tau / 400,
    "rad": 1,  # pdf canonical unit
    "turn": math.tau,
}


class SymbolInfo(NamedTuple):
    """Reusable SVG <symbol> sizing metadata."""

    viewbox: tuple[float, float, float, float]
    width: Optional[float]
    height: Optional[float]
    preserve_aspect_ratio: str = "xMidYMid meet"
    overflow: str = "hidden"


@force_nodocument
def resolve_optional_length(length_str: Optional[str]) -> Optional[float]:
    """Resolve an optional absolute SVG length, ignoring unsupported percentages."""
    if not length_str or "%" in length_str:
        return None
    return resolve_length(length_str)


@force_nodocument
def parse_viewbox(viewbox: str) -> tuple[float, float, float, float]:
    """Parse an SVG viewBox into min-x, min-y, width, and height values."""
    parts = [float(num) for num in NUMBER_SPLIT.split(viewbox.strip()) if num]
    if len(parts) != 4:
        raise ValueError(f"invalid viewBox {viewbox}")
    if not all(math.isfinite(part) for part in parts):
        raise ValueError(f"invalid viewBox {viewbox}")
    vx, vy, vw, vh = parts
    if (vw < 0) or (vh < 0):
        raise ValueError(f"invalid negative width/height in viewBox {viewbox}")
    return vx, vy, vw, vh


@force_nodocument
def resolve_angle(angle_str: str, default_unit: str = "deg") -> float:
    """Convert an angle value to our canonical angle unit, radians"""
    m = unit_splitter.fullmatch(angle_str.strip())
    if m is None:
        raise ValueError(f"Unable to parse '{angle_str}' as an angle")
    value, unit = m.groups()
    # units are ASCII case-insensitive in CSS: 45DEG is 45deg
    unit = (unit or default_unit).lower()

    try:
        return float(value) * angle_units[unit]
    except KeyError:
        raise ValueError(f"angle {angle_str} has unknown unit {unit}") from None


@force_nodocument
def xmlns(space: str, name: str) -> str:
    """Create an XML namespace string representation for the given tag name."""
    try:
        space = f"{{{_HANDY_NAMESPACES[space]}}}"
    except KeyError:
        space = ""

    return f"{space}{name}"


@force_nodocument
def xmlns_lookup(space: str, *names: str) -> dict[str, str]:
    """Create a lookup for the given name in the given XML namespace."""

    result = {}
    for name in names:
        result[xmlns(space, name)] = name
        result[name] = name

    return result  # pyright: ignore[reportUnknownVariableType]


@force_nodocument
def without_ns(qualified_tag: str) -> str:
    """Remove the xmlns namespace from a qualified XML tag name"""
    i = qualified_tag.find("}")
    if i >= 0:
        return qualified_tag[i + 1 :]
    return qualified_tag


shape_tags = xmlns_lookup(
    "svg", "rect", "circle", "ellipse", "line", "polyline", "polygon"
)


@force_nodocument
def svgcolor(colorstr: str) -> DeviceRGB | DeviceGray:
    # SVG 1.1: an sRGB color can be followed by an ICC color, as Inkscape writes them;
    # without color management, the sRGB color is used, as in browsers
    colorstr = ICC_COLOR_RE.sub("", colorstr)
    # color keywords are ASCII case-insensitive in SVG/CSS: "Red" is "red"
    colorstr = html.COLOR_DICT.get(colorstr.strip().lower(), colorstr.strip())
    if colorstr.lower().startswith("hsl"):
        return _hsl_color(colorstr.lower())
    if colorstr.lower().startswith(("oklab(", "oklch(")):
        return _oklab_color(colorstr.lower())

    if colorstr.startswith("#"):
        return color_from_hex_string(colorstr)

    lowered = colorstr.lower()
    if lowered.startswith("rgba(") or (
        lowered.startswith("rgb(") and ("," not in lowered or "/" in lowered)
    ):
        return _css_rgb_color(lowered)

    if lowered.startswith("rgb"):
        return _comma_rgb_color(lowered)

    raise ValueError(f"unsupported color specification {colorstr}")


def _comma_rgb_color(lowered: str) -> DeviceRGB | DeviceGray:
    """An rgb() or rgba() color with commas."""
    # The 4th value of fpdf2's own rgb(R, G, B, A) is an integer alpha from 0 to
    # 255, with or without a sign, so a fraction or a percentage, as in
    # rgb(0,0,0, 0.5) of Mermaid diagrams, can only be the alpha from 0 to 1 that
    # CSS Color 4 allows in rgb()
    channels = lowered[lowered.find("(") + 1 :].rstrip(")").split(",")
    if len(channels) == 4 and not re.fullmatch(r"[+-]?\d+", channels[3].strip()):
        return _css_rgb_color(lowered)
    # and its R, G and B are integers or percentages: other numbers, such as
    # rgb(0.8, 127.5, 14.2), are those of CSS Color 4, and so are the values
    # that are out of range, rgb(300, 0, 0), which CSS clamps.
    # color_from_rgb_string already clamps percentages before rounding to 8 bits.
    if any(
        not re.fullmatch(r"[+-]?\d+%?", channel.strip())
        or ("%" not in channel and not 0 <= int(channel) <= 255)
        for channel in channels[:3]
    ):
        if len(channels) not in (3, 4) or not re.fullmatch(
            r"rgba?\([^()]*\)", re.sub(r"\s+", "", lowered)
        ):
            raise ValueError(f"{lowered} could not be interpreted as a rgb() color")
        color = _css_rgb_color("rgb(" + ",".join(channels[:3]) + ")")
        if len(channels) == 4:
            # the integer alpha is still from 0 to 255
            return DeviceRGB(color.r, color.g, color.b, int(channels[3]) / 255)
        return color
    return color_from_rgb_string(lowered)


def _css_rgb_color(colorstr: str) -> DeviceRGB:
    """
    Parse rgba(R, G, B, A), or rgb() and rgba() in the space-separated syntax of
    CSS Color 4: rgb(R G B) and rgb(R G B / A). A is a number from 0 to 1 or a
    percentage, unlike the 0-255 alpha of fpdf2's own rgb(R, G, B, A).
    """
    body = colorstr[colorstr.index("(") + 1 : -1] if colorstr.endswith(")") else ""
    alpha: Optional[str] = None
    if "/" in body:
        body, alpha = body.split("/", 1)
        channels = body.split()
    elif "," in body:
        channels = [part.strip() for part in body.split(",")]
        if len(channels) == 4:
            alpha = channels.pop()
    else:
        channels = body.split()
    if len(channels) != 3:
        raise ValueError(f"{colorstr} could not be interpreted as a rgb() color")

    def fraction(value: str, scale: float) -> float:
        value = value.strip()
        number = (
            float(value[:-1]) / 100 if value.endswith("%") else float(value) / scale
        )
        return min(max(number, 0.0), 1.0)

    r, g, b = (fraction(channel, 255) for channel in channels)
    return DeviceRGB(r, g, b, None if alpha is None else fraction(alpha, 1))


def _light_color(colorstr: str) -> str:
    """
    CSS Color 5: without a color-scheme, which SVG documents rarely set,
    light-dark() is its first, light color. Any other value is returned as is.
    """
    stripped = colorstr.strip()
    if stripped.lower().startswith("light-dark(") and stripped.endswith(")"):
        return _light_color(
            _split_top_level_commas(stripped[len("light-dark(") : -1])[0].strip()
        )
    return colorstr


_DEGREES_PER_ANGLE_UNIT = {"deg": 1.0, "grad": 0.9, "rad": 180 / math.pi, "turn": 360.0}


def _hue_degrees(hue: str) -> float:
    """A CSS hue in degrees: a number, or an angle with a unit."""
    # "grad" is tried before "rad", which it ends with
    unit = next((u for u in _DEGREES_PER_ANGLE_UNIT if hue.endswith(u)), None)
    return (
        float(hue[: -len(unit)]) * _DEGREES_PER_ANGLE_UNIT[unit] if unit else float(hue)
    )


def _hsl_color(colorstr: str) -> DeviceRGB:
    """
    Parse hsl() and hsla(), with commas or with the space-separated syntax of CSS
    Color 4: hsl(H, S%, L%), hsla(H, S%, L%, A), hsl(H S% L%) and hsl(H S% L% / A).
    The hue may have an angle unit, and A is a number from 0 to 1 or a percentage.
    """
    match = re.fullmatch(r"hsla?\((.*)\)", colorstr.strip(), re.DOTALL)
    body = match.group(1) if match else ""
    alpha: Optional[str] = None
    if "/" in body:
        body, alpha = body.split("/", 1)
        parts = body.split()
    else:
        parts = (
            [part.strip() for part in body.split(",")] if "," in body else body.split()
        )
        if len(parts) == 4:
            alpha = parts.pop()
    if len(parts) != 3:
        raise ValueError(f"{colorstr} could not be interpreted as a hsl() color")

    degrees = _hue_degrees(parts[0])

    def fraction(value: str, scale: float) -> float:
        value = value.strip()
        number = (
            float(value[:-1]) / 100 if value.endswith("%") else float(value) / scale
        )
        return min(max(number, 0.0), 1.0)

    # a saturation or lightness without % is a percentage too
    saturation, lightness = (fraction(part, 100) for part in parts[1:])
    # DeviceRGB takes fractions, so the color is kept exactly, not rounded to 8 bits
    r, g, b = colorsys.hls_to_rgb((degrees % 360) / 360, lightness, saturation)
    return DeviceRGB(r, g, b, None if alpha is None else fraction(alpha, 1))


def _oklab_color(colorstr: str) -> DeviceRGB:
    """
    Parse oklab(L a b) and oklch(L C H) of CSS Color 4, with an optional "/ A".
    L is a number from 0 to 1 or a percentage, a, b and C are numbers or percentages
    of 0.4, H is a hue, and "none" is 0. L is clamped to [0, 1] and C to 0 or more, as
    CSS does when parsing; an L of 0 or 1 is black or white, as in CSS gamut mapping,
    and other colors are converted to sRGB, then clipped.
    https://www.w3.org/TR/css-color-4/#specifying-oklab-oklch
    """
    match = re.fullmatch(r"(oklab|oklch)\((.*)\)", colorstr.strip(), re.DOTALL)
    function, body = match.groups() if match else ("oklab", "")
    alpha: Optional[str] = None
    if "/" in body:
        body, alpha = body.split("/", 1)
    parts = body.split()
    if len(parts) != 3:
        raise ValueError(f"{colorstr} could not be interpreted as a {function}() color")

    def number(value: str, percent_of: float) -> float:
        if value == "none":
            return 0.0
        if value.endswith("%"):
            return float(value[:-1]) / 100 * percent_of
        return float(value)

    lightness = min(max(number(parts[0], 1), 0.0), 1.0)
    if function == "oklab":
        a, b = number(parts[1], 0.4), number(parts[2], 0.4)
    else:
        chroma = max(number(parts[1], 0.4), 0.0)
        hue = math.radians(0 if parts[2] == "none" else _hue_degrees(parts[2]))
        a, b = chroma * math.cos(hue), chroma * math.sin(hue)

    # https://bottosson.github.io/posts/oklab/
    l_ = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    linear = (
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
    )

    def srgb(channel: float) -> float:
        channel = min(max(channel, 0.0), 1.0)
        if channel <= 0.0031308:
            return 12.92 * channel
        return 1.055 * math.pow(channel, 1 / 2.4) - 0.055

    if lightness in (0.0, 1.0):
        r = g = b = lightness
    else:
        r, g, b = (srgb(channel) for channel in linear)
    if alpha is not None:
        opacity = number(alpha.strip(), 1)
        return DeviceRGB(r, g, b, min(max(opacity, 0.0), 1.0))
    return DeviceRGB(r, g, b)


def _split_top_level_commas(value: str) -> list[str]:
    """Split on the commas that are not inside parentheses, as in "rgb(1, 2, 3), red"."""
    parts: list[str] = []
    depth, start = 0, 0
    for index, character in enumerate(value):
        if character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
        elif character == "," and depth == 0:
            parts.append(value[start:index])
            start = index + 1
    parts.append(value[start:])
    return parts


def _resolve_percentages(value: str, viewport: tuple[float, float]) -> str:
    """
    Replace the percentages of a list of lengths, as a stroke-dasharray, with that
    share of the normalized diagonal of the viewport, as SVG defines them.
    """
    length = _em_length(viewport=viewport)
    return " ".join(
        str(length(item)) if item.endswith("%") else item
        for item in NUMBER_SPLIT.split(value.strip())
        if item
    )


@force_nodocument
def convert_stroke_width(incoming: str) -> Optional[float]:
    val = resolve_length(incoming)
    if val < 0:
        raise ValueError(f"stroke width {incoming} cannot be negative")
    if val == 0:
        return None
    return val


@force_nodocument
def convert_dash_length(incoming: str) -> float:
    # a plain number stays a float, so that "nan" and "inf" get their own error later
    try:
        return float(incoming)
    except ValueError:
        return resolve_length(incoming)


@force_nodocument
def convert_dasharray(dasharray: str) -> Optional[list[float]]:
    """
    The dash lengths of a stroke-dasharray. Values that are all 0, as in the
    stroke-dasharray: 0 that Mermaid gives its solid edges, draw a solid line, as
    the SVG specification says, like none: as a PDF dash array, they are invalid
    and the line is not drawn.
    """
    pattern = [
        convert_dash_length(item) for item in NUMBER_SPLIT.split(dasharray) if item
    ]
    return pattern if any(pattern) else None


@force_nodocument
def convert_miterlimit(incoming: str) -> float:
    val = float(incoming)
    if not math.isfinite(val):
        raise ValueError(f"miter limit {incoming} must be a finite number")
    if val < 1.0:
        raise ValueError(f"miter limit {incoming} cannot be less than 1")
    return val


@force_nodocument
def clamp_float(min_val: float, max_val: float) -> Callable[[str], float]:
    def converter(value: str) -> float:
        value = value.strip()
        # SVG 2 / CSS also allow opacities as a percentage: "50%" is 0.5
        val = float(value[:-1]) / 100 if value.endswith("%") else float(value)
        if val < min_val:
            return min_val
        if val > max_val:
            return max_val
        return val

    return converter


@force_nodocument
def inheritable(
    value: str, converter: Callable[[str], Any] = lambda value: value
) -> Any:
    # keywords are ASCII case-insensitive in SVG/CSS: "currentcolor" is "currentColor"
    if isinstance(value, str) and value.strip().lower() in ("inherit", "currentcolor"):
        return GraphicsStyle.INHERIT
    return converter(value)


@force_nodocument
def optional(
    value: Optional[str], converter: Callable[[str], Any] = lambda noop: noop
) -> Any:
    # Treat missing/empty/whitespace exactly like "not set"
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    if value == "none":
        return None
    return inheritable(value, converter)


@force_nodocument
def svg_paint(colorstr: Optional[str]) -> Any:
    """A fill or stroke paint: "transparent" paints nothing, like "none"."""
    if colorstr:
        colorstr = _light_color(colorstr)
    if colorstr and colorstr.startswith("url("):
        return None
    if colorstr and colorstr.strip().lower() == "transparent":
        return None
    if colorstr and colorstr.strip().lower() in ("context-fill", "context-stroke"):
        # The paint of the context element, as in the icons of Firefox. A <use>
        # replaces it with its own paint, see SVGObject._context_paints; outside a
        # <use>, the context is the document drawing the SVG, so it is inherited, as
        # from the color set on the FPDF
        return GraphicsStyle.INHERIT
    return optional(colorstr, svgcolor)


# the reference can be quoted, and then it can hold a ")", as in url('a(1).svg#x')
_URL_PAINT_RE = re.compile(
    r"""\s*url\(\s*(?:"[^"]*"|'[^']*'|[^)]*)\s*\)\s*(?P<fallback>\S.*)?$""",
    re.DOTALL,
)


def _url_paint_fallback(value: str) -> Optional[str]:
    """The fallback paint after a url() reference, such as the blue in "url(#id) blue"."""
    match = _URL_PAINT_RE.match(value)
    return match.group("fallback") if match else None


@force_nodocument
def svg_opacity(opacitystr: str) -> Any:
    """A fill-opacity or stroke-opacity, which can be that of the context element."""
    if opacitystr.strip().lower() in ("context-fill-opacity", "context-stroke-opacity"):
        return GraphicsStyle.INHERIT
    return clamp_float(0.0, 1.0)(opacitystr)


def _is_inherit(value: Optional[str]) -> bool:
    """Whether a property is left to the parent: not set, or the inherit keyword."""
    return value is None or str(value).strip().lower() == "inherit"


# the context paints that each property can take, and the property of the <use> they are
_CONTEXT_PAINT_KEYWORDS = {
    "fill": {"context-fill": "fill", "context-stroke": "stroke"},
    "stroke": {"context-fill": "fill", "context-stroke": "stroke"},
    "fill-opacity": {
        "context-fill-opacity": "fill-opacity",
        "context-stroke-opacity": "stroke-opacity",
    },
    "stroke-opacity": {
        "context-fill-opacity": "fill-opacity",
        "context-stroke-opacity": "stroke-opacity",
    },
}


@force_nodocument
def svg_line_join(joinstr: str) -> str:
    """
    A stroke-linejoin. PDF has no line join like "miter-clip" or "arcs" of SVG 2,
    which extend a miter join past the miter limit, so they are drawn as "miter",
    as in browsers that do not support them; JPEXS Free Flash Decompiler writes
    "miter-clip".
    https://www.w3.org/TR/SVG2/painting.html#LineJoin
    """
    if joinstr.strip().lower() in ("miter-clip", "arcs"):
        return "miter"
    return joinstr


# the initial values of the properties of svg_attr_map, which the CSS-wide keyword
# initial stands for
_INITIAL_STYLE_VALUES = {
    "fill": "black",
    "fill-rule": "nonzero",
    "fill-opacity": "1",
    "stroke": "none",
    "stroke-width": "1",
    "stroke-dasharray": "none",
    "stroke-dashoffset": "0",
    "stroke-linecap": "butt",
    "stroke-linejoin": "miter",
    "stroke-miterlimit": "4",
    "stroke-opacity": "1",
}


def _css_wide_keyword(name: str, value: str) -> str:
    """
    The value of a property that the CSS-wide keyword stands for: unset is inherit for
    the properties of svg_attr_map, which are all inherited, and initial is the
    initial value of the property. Another value is unchanged.
    """
    keyword = value.strip().lower()
    if keyword == "unset":
        return "inherit"
    if keyword == "initial":
        return _INITIAL_STYLE_VALUES.get(name, value)
    return value


# this is mostly SVG 1.1 stuff. SVG 2 changed some of this and the documentation is much
# harder to assemble into something coherently understandable
svg_attr_map: dict[str, Any] = {
    # https://www.w3.org/TR/SVG11/painting.html#FillProperty
    "fill": lambda colorstr: ("fill_color", svg_paint(colorstr)),
    # https://www.w3.org/TR/SVG11/painting.html#FillRuleProperty
    "fill-rule": lambda fillrulestr: ("intersection_rule", inheritable(fillrulestr)),
    # https://www.w3.org/TR/SVG11/painting.html#FillOpacityProperty
    "fill-opacity": lambda filopstr: (
        "fill_opacity",
        inheritable(filopstr, svg_opacity),
    ),
    # https://www.w3.org/TR/SVG11/painting.html#StrokeProperty
    "stroke": lambda colorstr: ("stroke_color", svg_paint(colorstr)),
    # https://www.w3.org/TR/SVG11/painting.html#StrokeWidthProperty
    "stroke-width": lambda valuestr: (
        "stroke_width",
        inheritable(valuestr, convert_stroke_width),
    ),
    # https://www.w3.org/TR/SVG11/painting.html#StrokeDasharrayProperty
    "stroke-dasharray": lambda dasharray: (
        "stroke_dash_pattern",
        optional(dasharray, convert_dasharray),
    ),
    # stroke-dashoffset may be a percentage, which we don't support currently
    # https://www.w3.org/TR/SVG11/painting.html#StrokeDashoffsetProperty
    "stroke-dashoffset": lambda dashoff: (
        "stroke_dash_phase",
        inheritable(dashoff, convert_dash_length),
    ),
    # https://www.w3.org/TR/SVG11/painting.html#StrokeLinecapProperty
    "stroke-linecap": lambda capstr: ("stroke_cap_style", inheritable(capstr)),
    # https://www.w3.org/TR/SVG11/painting.html#StrokeLinejoinProperty
    "stroke-linejoin": lambda joinstr: (
        "stroke_join_style",
        inheritable(joinstr, svg_line_join),
    ),
    # https://www.w3.org/TR/SVG11/painting.html#StrokeMiterlimitProperty
    "stroke-miterlimit": lambda limstr: (
        "stroke_miter_limit",
        inheritable(limstr, convert_miterlimit),
    ),
    # https://www.w3.org/TR/SVG11/painting.html#StrokeOpacityProperty
    "stroke-opacity": lambda stropstr: (
        "stroke_opacity",
        inheritable(stropstr, svg_opacity),
    ),
}


@force_nodocument
def _current_color(
    style_map: Optional[dict[str, Any]], inherited_style: Optional[dict[str, Any]]
) -> Optional[str]:
    """The color property of an element, its own or inherited, or None if not set."""
    for styles in (style_map, inherited_style):
        color = _normalize_css_value((styles or {}).get("color"))
        if color is not None and color.lower() not in ("currentcolor", "inherit"):
            return color
    return None


def _is_current_color(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower() == "currentcolor"


def _resolve_inherited_color(
    style: dict[str, Any], inherited_style: Optional[dict[str, Any]]
) -> None:
    """A color of inherit or currentColor is the color of the parent, as in CSS."""
    color = style.get("color")
    if isinstance(color, str) and color.strip().lower() in ("inherit", "currentcolor"):
        parent_color = (inherited_style or {}).get("color")
        if parent_color is None:
            style.pop("color")
        else:
            style["color"] = parent_color


def _own_paint(
    svg_element: "Element", attr: str, style_map: dict[str, Any]
) -> Optional[str]:
    """A paint property set on an element, with unset and initial resolved."""
    own = _get_attr_or_style(svg_element, attr, style_map)
    return None if own is None else _css_wide_keyword(attr, own)


def _own_paint_is_inherited(
    svg_element: "Element", attr: str, style_map: dict[str, Any]
) -> bool:
    """Whether the fill or stroke of an element is not set, or inherit or unset."""
    own = _own_paint(svg_element, attr, style_map)
    return own is None or own.strip().lower() == "inherit"


def _with_inherited_current_color(
    style_map: dict[str, Any],
    svg_element: "Element",
    inherited_style: Optional[dict[str, Any]],
) -> dict[str, Any]:
    """
    CSS inherits a fill or stroke of currentColor as the keyword, so an element that
    sets its own color and inherits it paints with its own color.
    """
    if not inherited_style or "color" not in style_map:
        return style_map
    inherited_paints = {
        attr: "currentColor"
        for attr in ("fill", "stroke")
        if _is_current_color(inherited_style.get(attr))
        and _own_paint_is_inherited(svg_element, attr, style_map)
    }
    return {**style_map, **inherited_paints} if inherited_paints else style_map


# Not a CSS property: where the stroke-width of the ancestors of an element is kept for
# it, apart from the styles that apply_styles() reads, so that a group does not write
# the width of its ancestors to itself.
_INHERITED_STROKE_WIDTH = "inherited-stroke-width"


def _with_inherited_stroke_width(
    style_map: dict[str, Any],
    svg_element: "Element",
    inherited_style: Optional[dict[str, Any]],
) -> dict[str, Any]:
    """
    The stroke-width that the ancestors of an element give it, when the element sets
    its own stroke: that gives a stroke a width of 1 unless the element has one, which
    would hide the width of the ancestors.
    """
    width = (inherited_style or {}).get(_INHERITED_STROKE_WIDTH)
    if width is None or _get_attr_or_style(svg_element, "stroke-width", style_map):
        return style_map
    stroke = _get_attr_or_style(svg_element, "stroke", style_map)
    if stroke is None or stroke.strip().lower() in ("none", "inherit"):
        return style_map
    return {**style_map, "stroke-width": width}


def _with_stroke_width_of_container(
    merged_style: dict[str, Any],
    local_style: dict[str, Any],
    element: "Element",
    inherited_style: Optional[dict[str, Any]],
) -> dict[str, Any]:
    """
    The same as _with_inherited_stroke_width() for a <g> or <switch>, whose stroke is
    painted with their own width by the shapes that set neither of them.
    """
    style = _with_inherited_stroke_width(local_style, element, inherited_style)
    if style is local_style:
        return merged_style
    return {**merged_style, "stroke-width": style["stroke-width"]}


def _carry_stroke_width(
    element: "Element",
    local_style: dict[str, Any],
    stylable: PaintedPath | GraphicsContext,
    merged_style: dict[str, Any],
    inherited_style: Optional[dict[str, Any]],
) -> None:
    """
    Pass the stroke-width of a group to its descendants as a computed length, once
    apply_styles() has read it, for _with_inherited_stroke_width().
    """
    value = _get_attr_or_style(element, "stroke-width", local_style)
    if value is None:
        return
    parent_width = (inherited_style or {}).get(_INHERITED_STROKE_WIDTH)
    width = stylable.style.stroke_width
    if value.strip().lower() == "inherit" or isinstance(width, InheritType):
        if parent_width is None:
            merged_style.pop(_INHERITED_STROKE_WIDTH, None)
        else:
            merged_style[_INHERITED_STROKE_WIDTH] = parent_width
    else:
        merged_style[_INHERITED_STROKE_WIDTH] = f"{width or 0}pt"


def apply_styles(
    stylable: PaintedPath | GraphicsContext,
    svg_element: "Element",
    computed_style: Optional[dict[str, Any]] = None,
    allow_fill_and_stroke: bool = True,
    current_color: Optional[str] = None,
    font_size: Optional[float] = None,
) -> None:
    """
    Apply the known styles from `svg_element` to the pdf path/group `stylable`.
    A fill or stroke of currentColor takes `current_color`, the color property, when
    the SVG sets one; otherwise it is inherited, as from the color set on the FPDF.
    A stroke-width in em or ex is relative to `font_size` in pt; it is not applied
    without one.
    """
    if computed_style is not None:
        style = computed_style
    else:
        style = {}
        for key, value in _parse_style_attribute(
            svg_element.attrib.get("style", "")
        ).items():
            norm_value = _normalize_css_value(value)
            if norm_value is not None:
                style[key] = norm_value
    stylable.style.auto_close = False

    def declared(name: str) -> Optional[str]:
        value = _normalize_css_value(style.get(name))
        if value is None:
            value = _normalize_css_value(svg_element.attrib.get(name))
        if isinstance(value, str) and "var(" in value.lower():
            # not resolved by SVGObject._style_map_for() against the custom
            # properties: its fallback, or else not set
            value = _substitute_css_var(value, {})
        return value

    if allow_fill_and_stroke:
        for attr_name, converter in svg_attr_map.items():
            # a shape of a <clipPath> clips by its clip-rule: its fill-rule is not read
            if attr_name == "fill-rule" and isinstance(stylable, ClippingPath):
                continue
            attr_value = declared(attr_name)
            if isinstance(attr_value, str):
                attr_value = _css_wide_keyword(attr_name, attr_value)
            if (
                current_color is not None
                and attr_name in ("fill", "stroke")
                and isinstance(attr_value, str)
                and attr_value.lower() == "currentcolor"
            ):
                attr_value = current_color
            if attr_name == "stroke-width" and isinstance(attr_value, str):
                width_unit = unit_splitter.fullmatch(attr_value.strip())
                if width_unit and width_unit.group("unit") in ("em", "ex"):
                    if font_size is None:
                        continue
                    attr_value = f"{_em_length(font_size)(attr_value.strip())}pt"
            if (
                attr_name in ("stroke-width", "stroke-dasharray")
                and computed_style is None
                and isinstance(attr_value, str)
                and "%" in attr_value
            ):
                continue  # it needs the viewport: see SVGObject._style_map_for()
            if attr_value is not None:
                setattr(stylable.style, *converter(attr_value))

    # handle this separately for now
    opacity_str = declared("opacity")
    # opacity is not inherited, but a child cannot undo the opacity of its parent: so
    # inherit, unset and initial leave the opacities as when the property is not set
    if opacity_str is not None and opacity_str.strip().lower() not in (
        "inherit",
        "unset",
        "initial",
    ):
        # out-of-range values are clamped, as for fill-opacity and stroke-opacity
        opacity = clamp_float(0.0, 1.0)(opacity_str)
        stylable.style.fill_opacity = opacity
        stylable.style.stroke_opacity = opacity

    # in SVG 2 transform is also a CSS property, which wins over the attribute
    tfstr = declared("transform")
    if tfstr:
        transform = convert_transforms(tfstr)
        origin = _transform_origin(declared("transform-origin"), font_size)
        if origin:
            x, y = origin
            transform = (
                Transform.translation(-x, -y) @ transform @ Transform.translation(x, y)
            )
        stylable.transform = transform


def _transform_origin_words(value: Optional[str]) -> Optional[tuple[str, str]]:
    """
    The horizontal and vertical lengths of a transform-origin, its keywords replaced
    by the percentages they stand for, or None if the declaration is invalid.
    """
    words = (value or "").lower().split()
    if len(words) == 3:
        # the offset along the z axis changes nothing in 2D, but it must be a length
        try:
            _em_length()(words.pop())
        except ValueError:
            return None
    if not 1 <= len(words) <= 2:
        return None
    horizontal = {"left": "0", "center": "50%", "right": "100%"}
    vertical = {"top": "0", "center": "50%", "bottom": "100%"}
    if len(words) == 1:
        words = (
            ["center", words[0]]
            if words[0] in ("top", "bottom")
            else [words[0], "center"]
        )
    elif words[0] in ("top", "bottom") or words[1] in ("left", "right"):
        # only two keywords can be given in either order, not a keyword and a length
        if not all(word in horizontal or word in vertical for word in words):
            return None
        words.reverse()
    x, y = words
    if x in vertical and x not in horizontal or y in horizontal and y not in vertical:
        return None
    return horizontal.get(x, x), vertical.get(y, y)


def _transform_origin(
    value: Optional[str],
    font_size_pt: Optional[float] = None,
    viewport: Optional[tuple[float, float]] = None,
) -> Optional[tuple[float, float]]:
    """
    The point that the transform-origin property gives, in user units, or None if it
    cannot be read. Percentages need the viewport: as the transform-box of SVG
    elements is view-box by default, they are relative to it.
    """
    words = _transform_origin_words(value)
    if words is None:
        return None
    length = _em_length(font_size_pt, viewport)
    try:
        return length(words[0], 0), length(words[1], 1)
    except ValueError:
        return None


@force_nodocument
def _clone_gradient_paint(paint: GradientPaint) -> GradientPaint:
    cloned = GradientPaint(
        gradient=paint.gradient,
        units=paint.units,
        gradient_transform=paint.gradient_transform,
        apply_page_ctm=paint.apply_page_ctm,
        spread_method=paint.spread_method,
    )
    cloned.skip_alpha = paint.skip_alpha
    cloned.coordinate_transform = paint.coordinate_transform
    cloned.local_bbox = paint.local_bbox
    return cloned


class SVGPatternPaint(PatternPaint):
    """Deferred SVG tile definition resolved in the referencing object's space."""

    local_bbox = True

    def __init__(  # pylint: disable=super-init-not-called
        self,
        group: GraphicsContext,
        attributes: dict[str, str],
        svg: "SVGObject",
        record_resolved_elements: Callable[[int], None],
        record_reused_segments: Callable[[int], None],
    ) -> None:
        # SVG definitions bind to a document only when _tile_for() creates a tile.
        self._colored = True
        self.group = group
        self._tile_cost = _resolved_element_cost(group)
        self._tile_segments = _path_segment_count(group)
        self._record_resolved_elements = record_resolved_elements
        self._record_reused_segments = record_reused_segments
        self.attributes = attributes
        self.svg = svg
        self.units = GradientUnits.coerce(
            attributes.get("patternUnits", "objectBoundingBox")
        )
        self.content_units = GradientUnits.coerce(
            attributes.get("patternContentUnits", "userSpaceOnUse")
        )
        self.pattern_transform = (
            convert_transforms(attributes.get("patternTransform", ""))
            if attributes.get("patternTransform")
            else Transform.identity()
        )
        self.svg_transform = Transform.identity()
        self._tiles: dict[
            tuple[
                "ResourceCatalog", Optional[BoundingBox], Transform, tuple[float, float]
            ],
            PatternPaint,
        ] = {}

    def __deepcopy__(self, memo: dict[int, Any]) -> "SVGPatternPaint":
        # Each usage gets its own placement transform, while sharing tile contents.
        return copy(self)

    def _coordinate(self, name: str, axis: int) -> float:
        value = self.attributes.get(name, "0")
        if value.endswith("%"):
            fraction = float(value[:-1]) / 100
            if self.units == GradientUnits.OBJECT_BOUNDING_BOX:
                return fraction
            return fraction * self.svg.pattern_viewport[axis]
        return resolve_length(value)

    def _tile_for(
        self, catalog: "ResourceCatalog", bbox: Optional[BoundingBox]
    ) -> Optional[PatternPaint]:
        width, height = self._coordinate("width", 0), self._coordinate("height", 1)
        if not all(math.isfinite(v) and v > 0 for v in (width, height)):
            return None
        needs_bbox = self.units == GradientUnits.OBJECT_BOUNDING_BOX or (
            self.content_units == GradientUnits.OBJECT_BOUNDING_BOX
            and not self.attributes.get("viewBox")
        )
        if needs_bbox and (bbox is None or bbox.width <= 0 or bbox.height <= 0):
            return None
        key = (catalog, bbox, self.svg_transform, self.svg.pattern_viewport)
        if key in self._tiles:
            return self._tiles[key]
        unit_matrix = Transform.identity()
        sx = sy = 1.0
        if self.units == GradientUnits.OBJECT_BOUNDING_BOX:
            assert bbox is not None
            sx, sy = bbox.width, bbox.height
            unit_matrix = Transform(sx, 0, 0, sy, bbox.x0, bbox.y0)
        content_matrix = Transform.identity()
        viewbox = self.attributes.get("viewBox")
        if viewbox:
            vx, vy, vw, vh = parse_viewbox(viewbox)
            if vw <= 0 or vh <= 0:
                return None
            # Aspect-ratio fitting is measured in the physical tile viewport.
            rx, ry = width * sx / vw, height * sy / vh
            preserve = self.attributes.get(
                "preserveAspectRatio", "xMidYMid meet"
            ).split()
            if preserve and preserve[0] == "defer":
                preserve = preserve[1:]
            alignment = preserve[0] if preserve else "xMidYMid"
            dx = dy = 0.0
            if alignment != "none":
                ratio = max(rx, ry) if "slice" in preserve else min(rx, ry)
                rx = ry = ratio
                extra_x, extra_y = width * sx - vw * ratio, height * sy - vh * ratio
                dx = extra_x * (
                    0 if "xMin" in alignment else 1 if "xMax" in alignment else 0.5
                )
                dy = extra_y * (
                    0 if "YMin" in alignment else 1 if "YMax" in alignment else 0.5
                )
            content_matrix = (
                Transform.translation(-vx, -vy)
                @ Transform.scaling(rx, ry)
                @ Transform.translation(dx, dy)
                @ Transform.scaling(1 / sx, 1 / sy)
            )
        elif self.content_units != self.units:
            if self.content_units == GradientUnits.OBJECT_BOUNDING_BOX:
                assert bbox is not None
                content_matrix = Transform.scaling(bbox.width, bbox.height)
            else:
                content_matrix = Transform.scaling(1 / sx, 1 / sy)
        matrix = (
            Transform.translation(self._coordinate("x", 0), self._coordinate("y", 1))
            @ self.pattern_transform
            @ unit_matrix
            @ self.svg_transform
        )
        # Charge before cloning and rendering the resolved pattern contents.
        self._record_resolved_elements(self._tile_cost)
        self._record_reused_segments(self._tile_segments)
        tile = PatternPaint(catalog, width, height, width, height, matrix)
        wrapper = GraphicsContext()
        wrapper.transform = content_matrix
        wrapper.add_item(self.group)
        # Nested paint servers see the cell's content transform, not the page's.
        apply_svg_transform_to_user_space_gradients(wrapper, pattern_cell=True)
        tile.add_item(wrapper)
        style = GraphicsStyle()
        style.stroke_width = None
        # a dash pattern or a dash phase set alone by the content is completed by these
        style.stroke_dash_pattern = None
        style.stroke_dash_phase = 0
        tile.finalize(style)
        self._tiles[key] = tile
        return tile

    def _emit_svg(
        self,
        catalog: "ResourceCatalog",
        bbox: Optional[BoundingBox],
        stroke: bool = False,
    ) -> str:
        tile = self._tile_for(catalog, bbox)
        if tile is None:
            style = GraphicsStyle()
            if stroke:
                style.stroke_opacity = 0
            else:
                style.fill_opacity = 0
            name = catalog.register_graphics_style(style)
            assert name is not None
            return f"{name.serialize()} gs"
        return (
            tile.emit_stroke(catalog, bbox) if stroke else tile.emit_fill(catalog, bbox)
        )

    def emit_fill(
        self, catalog: "ResourceCatalog", bbox: Optional[BoundingBox] = None
    ) -> str:
        return self._emit_svg(catalog, bbox)

    def emit_stroke(
        self, catalog: "ResourceCatalog", bbox: Optional[BoundingBox] = None
    ) -> str:
        return self._emit_svg(catalog, bbox, stroke=True)


@force_nodocument
def apply_svg_transform_to_user_space_gradients(
    node: GraphicsContext | PaintedPath,
    inherited_transform: Optional[Transform] = None,
    pattern_inherited_transform: Optional[Transform] = None,
    pattern_cell: bool = False,
) -> None:
    current_transform = inherited_transform or Transform.identity()
    pattern_transform = pattern_inherited_transform or current_transform

    if isinstance(node, PaintedPath):
        apply_svg_transform_to_user_space_gradients(
            node.get_graphics_context(),
            current_transform,
            pattern_transform,
            pattern_cell,
        )
        return

    if node.transform is not None:
        current_transform = current_transform @ node.transform
        pattern_transform = node.transform @ pattern_transform

    def transform_paint(
        paint: Color | GradientPaint | PatternPaint | InheritType | str | None,
    ) -> None:
        if isinstance(paint, SVGPatternPaint):
            paint.svg_transform = pattern_transform
        elif isinstance(paint, GradientPaint):
            if pattern_cell:
                # Pattern /Matrix is relative to the cell's initial space, not
                # the CTM at the path's painting operator. Map the local bbox
                # first, then apply the cell-content transforms.
                paint.coordinate_transform = pattern_transform
                paint.local_bbox = True
                paint.apply_page_ctm = False
            elif paint.units == GradientUnits.USER_SPACE_ON_USE:
                paint.gradient_transform = paint.gradient_transform @ pattern_transform
            else:
                # objectBoundingBox: the bounding box of the shape in its own
                # coordinates, mapped by the transforms of the shape and its
                # ancestors, as for a userSpaceOnUse gradient
                paint.coordinate_transform = pattern_transform
                paint.local_bbox = True

    for paint_attr in ("fill_color", "stroke_color"):
        transform_paint(getattr(node.style, paint_attr))

    for item in node.path_items:
        if isinstance(item, (GraphicsContext, PaintedPath)):
            apply_svg_transform_to_user_space_gradients(
                item, current_transform, pattern_transform, pattern_cell
            )
        elif isinstance(item, Text):
            for run in item.text_runs:
                if run.run_style is not None:
                    for attr in ("fill_color", "stroke_color"):
                        paint = getattr(run.run_style, attr)
                        if pattern_cell or isinstance(paint, SVGPatternPaint):
                            transform_paint(paint)


def _without_paint(path: PaintedPath, paint: str) -> None:
    """Remove the fill or stroke of a path, also from the runs of its text."""
    attr = f"{paint}_color"
    setattr(path.style, attr, None)
    items = path.get_graphics_context().path_items
    for index, item in enumerate(items):
        if isinstance(item, Text):
            items[index] = item._replace(skip_unpainted_runs=True)
            for run in item.text_runs:
                if (
                    run.run_style is not None
                    and getattr(run.run_style, attr) is not GraphicsStyle.INHERIT
                ):
                    setattr(run.run_style, attr, None)


def _paints_fill_and_stroke(style: GraphicsStyle, run: Optional[TextRun]) -> bool:
    """
    Whether a path, or a run of a text, may paint both a fill and a stroke: their
    order only shows then. A paint that is inherited counts as painted.
    """
    for attr in ("fill_color", "stroke_color"):
        value = GraphicsStyle.INHERIT
        if run is not None and run.run_style is not None:
            value = getattr(run.run_style, attr)
        if value is GraphicsStyle.INHERIT:
            value = getattr(style, attr)
        if value is None:
            return False
    return True


def _without_run_paints(
    path: PaintedPath,
    run_orders: tuple[bool, ...],
    stroke_first: bool,
    paints: tuple[str, ...],
) -> None:
    """Remove paints from the runs of a text that have a paint-order of this kind."""
    items = path.get_graphics_context().path_items
    for item_index, item in enumerate(items):
        if isinstance(item, Text):
            runs = list(item.text_runs)
            for index, run in enumerate(runs):
                if run_orders[index] is stroke_first:
                    style = deepcopy(run.run_style) or GraphicsStyle()
                    for paint in paints:
                        setattr(style, f"{paint}_color", None)
                    runs[index] = run._replace(run_style=style)
            items[item_index] = item._replace(
                text_runs=tuple(runs), skip_unpainted_runs=True
            )


def _is_hidden_visibility(visibility: Any) -> bool:
    return str(visibility).strip().lower() in ("hidden", "collapse")


def _preserve_ws(style_map: dict[str, Any], tag: "Element") -> bool:
    # CSS ‘white-space’ wins; otherwise XML’s xml:space
    ws = (style_map.get("white-space") or "").strip()
    if ws in ("pre", "pre-wrap", "break-spaces"):
        return True
    xml_space = tag.attrib.get("{http://www.w3.org/XML/1998/namespace}space")
    return bool(xml_space == "preserve")


def _collapse_ws(s: Optional[str], preserve: bool = False) -> str:
    """
    Collapse sequences of whitespace characters (spaces, tabs, etc.) to a single space
    In some cases, like with `pre` tags, whitespace should be preserved.
    """
    if s is None:
        return ""
    if preserve:
        return s  # keep all spaces/newlines
    return re.sub(r"\s+", " ", s)


def _svg_font_style_to_emphasis(font_style: Optional[str], font_weight: str) -> str:
    # Map CSS-like values to fpdf "B", "I", "BI", ""
    b = False
    i = False
    if font_weight:
        fw = font_weight.strip().lower()
        # numeric 600+ considered bold in CSS, also "bold", "bolder"
        b = fw in ("bold", "bolder") or (fw.isdigit() and int(fw) >= 600)
    if font_style:
        fs = font_style.strip().lower()
        i = fs in ("italic", "oblique")
    if b and i:
        return "BI"
    if b:
        return "B"
    if i:
        return "I"
    return ""


def _get_attr_or_style(
    tag: "Element", name: str, style_map: Optional[dict[str, Any]] = None
) -> Optional[str]:
    """Return the value for a given attribute, honoring computed style overrides."""
    if style_map is not None:
        value = _normalize_css_value(style_map.get(name))
        if value is not None:
            return value
    if style_map is None:
        inline = _parse_style_attribute(tag.attrib.get("style", ""))
        value = _normalize_css_value(inline.get(name))
        if value is not None:
            return value
    return _normalize_css_value(tag.attrib.get(name))


# The absolute font-size keywords of CSS Fonts, as factors of medium (16px)
_FONT_SIZE_KEYWORDS = {
    "xx-small": 3 / 5,
    "x-small": 3 / 4,
    "small": 8 / 9,
    "medium": 1.0,
    "large": 6 / 5,
    "x-large": 3 / 2,
    "xx-large": 2.0,
    "xxx-large": 3.0,
}
# larger and smaller scale the inherited size, by the same factor as browsers
_RELATIVE_FONT_SIZE_KEYWORDS = {"larger": 1.2, "smaller": 1 / 1.2}


def _resolve_font_family_keyword(
    style_map: dict[str, Any], inherited_style: Optional[dict[str, Any]]
) -> None:
    """
    A font-family of inherit, or of unset as it is inherited, is the one of the parent,
    and initial is the default font family, as when there is nothing to inherit.
    """
    value = style_map.get("font-family")
    if not isinstance(value, str):
        return
    keyword = value.strip().lower()
    if keyword in ("inherit", "unset", "initial"):
        parent_family = (inherited_style or {}).get("font-family")
        style_map["font-family"] = (
            parent_family if keyword != "initial" and parent_family else "sans-serif"
        )


def _resolve_relative_font_size(
    style_map: dict[str, Any], inherited_style: Optional[dict[str, Any]]
) -> None:
    """
    Make a relative font-size (em, ex, % or larger and smaller) or a font-size keyword
    absolute, against the inherited one, so that descendants inherit the computed
    size, as in CSS. The font-family keywords inherit, unset and initial are resolved
    along with it.
    """
    _resolve_font_family_keyword(style_map, inherited_style)
    value = style_map.get("font-size")
    if not isinstance(value, str):
        return
    keyword = value.strip().lower()
    if keyword in ("inherit", "unset", "initial"):
        # unset is inherit, as the font-size is inherited; initial is medium, which
        # is also the size when there is nothing to inherit
        inherited_size = (inherited_style or {}).get("font-size")
        style_map["font-size"] = (
            inherited_size if keyword != "initial" and inherited_size else "16px"
        )
        return
    if keyword in _FONT_SIZE_KEYWORDS:
        style_map["font-size"] = (
            f"{_FONT_SIZE_KEYWORDS[keyword] * resolve_length('16px')}pt"
        )
        return
    match = unit_splitter.fullmatch(value.strip())
    if keyword in _RELATIVE_FONT_SIZE_KEYWORDS:
        factor, number = _RELATIVE_FONT_SIZE_KEYWORDS[keyword], 1.0
    elif match is not None and match.group("unit").lower() in ("em", "ex", "%"):
        factor = {"em": 1.0, "ex": 0.5, "%": 0.01}[match.group("unit").lower()]
        number = float(match.group("value"))
    else:
        return
    inherited = (inherited_style or {}).get("font-size")
    parent_size = resolve_length(inherited) if inherited else resolve_length("16px")
    style_map["font-size"] = f"{number * factor * parent_size}pt"


# the values of dominant-baseline that place a text differently from its
# alphabetic baseline; the others, such as auto, keep it
DOMINANT_BASELINES = (
    "middle",
    "central",
    "mathematical",
    "hanging",
    "text-before-edge",
    "text-top",
    "text-after-edge",
    "text-bottom",
    "ideographic",
)


# the other values of dominant-baseline: they place a text on its alphabetic baseline
_OTHER_BASELINES = ("auto", "alphabetic", "initial")


def _is_invalid_declaration(name: str, value: str) -> bool:
    """
    Whether a stylesheet or inline declaration is to be dropped, so that it does not
    hide a valid one that comes before it in the cascade.
    """
    if name not in ("clip-rule", "dominant-baseline"):
        return False
    value = _split_important(value)[0].strip().lower()
    if name == "clip-rule":
        return value not in _CLIP_RULE_VALUES and "var(" not in value
    # a var() is only known once substituted
    return "var(" not in value and value not in (
        *DOMINANT_BASELINES,
        *_OTHER_BASELINES,
        "inherit",
        "unset",
    )


def _resolve_inherited_baseline(
    style: dict[str, Any], inherited_style: Optional[dict[str, Any]]
) -> None:
    """
    A dominant-baseline of inherit or unset is the one of the parent, as in this
    library the baseline is inherited, and so is an invalid one, which is ignored.
    """
    value = style.get("dominant-baseline")
    if not isinstance(value, str):
        return
    keyword = value.strip().lower()
    if keyword in ("inherit", "unset") or (
        keyword not in DOMINANT_BASELINES and keyword not in _OTHER_BASELINES
    ):
        parent_value = (inherited_style or {}).get("dominant-baseline")
        if parent_value is None:
            style.pop("dominant-baseline")
        else:
            style["dominant-baseline"] = parent_value


def _dominant_baseline(style: dict[str, Any]) -> Optional[str]:
    """The dominant-baseline of a text, as Mermaid sets it to center labels."""
    value = style.get("dominant-baseline")
    if isinstance(value, str) and value.strip().lower() in DOMINANT_BASELINES:
        return value.strip().lower()
    return None


def _resolve_relative_letter_spacing(
    style_map: dict[str, Any], inherited_style: Optional[dict[str, Any]]
) -> None:
    """
    Make a letter-spacing in em or ex absolute, against the font size of the element
    that sets it, so that descendants inherit the computed spacing, as in CSS.
    Call it after _resolve_relative_font_size().
    """
    value = style_map.get("letter-spacing")
    if not isinstance(value, str):
        return
    if value.strip().lower() == "inherit":
        parent_value = (inherited_style or {}).get("letter-spacing")
        if parent_value is None:
            style_map.pop("letter-spacing")
        else:
            style_map["letter-spacing"] = parent_value
        return
    match = unit_splitter.fullmatch(value.strip())
    if match is None or match.group("unit").lower() not in ("em", "ex"):
        return
    factor = 0.5 if match.group("unit").lower() == "ex" else 1.0
    font_size = style_map.get("font-size")
    size = resolve_length(font_size) if font_size else resolve_length("16px")
    style_map["letter-spacing"] = f"{float(match.group('value')) * factor * size}pt"


def _keep_own_stroke_width(
    element: "Element", local_style: dict[str, Any], style_map: dict[str, Any]
) -> None:
    """The stroke-width attribute of an element wins over an inherited width."""
    value = _normalize_css_value(element.attrib.get("stroke-width"))
    if (
        value is not None
        # only an inherited width can hide the attribute
        and "stroke-width" in style_map
        and "stroke-width" not in local_style
        and value.strip().lower() != "inherit"
    ):
        style_map["stroke-width"] = value


def _resolve_relative_stroke_width(style_map: dict[str, Any]) -> None:
    """
    Make a stroke-width in em or ex absolute, against the font size of the element
    that sets it, so that descendants inherit the computed width, as in CSS.
    Call it after _resolve_relative_font_size().
    """
    value = style_map.get("stroke-width")
    if not isinstance(value, str):
        return
    match = unit_splitter.fullmatch(value.strip())
    if match is None or match.group("unit") not in ("em", "ex"):
        return
    font_size = _font_size_pt(style_map.get("font-size"))
    style_map["stroke-width"] = f"{_em_length(font_size)(value.strip())}pt"


def _letter_spacing(style: dict[str, Any]) -> float:
    """
    The letter-spacing of a text in pt, made absolute by
    _resolve_relative_letter_spacing(); 0 for normal or a value that cannot be
    read, as in browsers.
    """
    value = style.get("letter-spacing")
    if not isinstance(value, str) or value.strip().lower() == "normal":
        return 0.0
    try:
        return resolve_length(value)
    except ValueError:
        return 0.0


def _resolve_root_length(length_str: str, root_tag: "Element") -> float:
    """
    Resolve the width or height of the root <svg>. As in browsers, a length in em
    or ex, such as the width="1em" of icon sets, is relative to its font size,
    16px if it sets none.
    """
    return _em_length(_font_size_pt(_get_attr_or_style(root_tag, "font-size")))(
        length_str
    )


def _is_em_length(value: str) -> bool:
    match = unit_splitter.fullmatch(value.strip())
    return match is not None and match.group("unit").lower() in ("em", "ex")


def _font_size_pt(font_size: Optional[str]) -> float:
    """A font size in pt, 16px if it is not set or cannot be read."""
    try:
        return resolve_length(font_size or "16px")
    except ValueError:
        return resolve_length("16px")


def _em_length(
    font_size_pt: Optional[float] = None,
    viewport: Optional[tuple[float, float]] = None,
) -> Callable[..., float]:
    """
    resolve_length(), with em and ex relative to a font size in pt (16px if None), as
    in CSS, and, with a viewport, a percentage of its width (axis 0), its height
    (axis 1) or its normalized diagonal (axis None), as in SVG.
    """
    if font_size_pt is None:
        font_size_pt = _font_size_pt(None)

    def resolve(length_str: str, axis: Optional[int] = None) -> float:
        if viewport is not None and length_str.strip().endswith("%"):
            if axis is None:
                size = math.sqrt((viewport[0] ** 2 + viewport[1] ** 2) / 2)
            else:
                size = viewport[axis]
            resolved = float(length_str.strip()[:-1]) / 100 * size
            if not math.isfinite(resolved):
                raise ValueError(f"Length {length_str!r} is not a finite number")
            return resolved
        match = unit_splitter.fullmatch(length_str)
        unit = match.group("unit").lower() if match else None
        if match is None or unit not in ("em", "ex"):
            return resolve_length(length_str)
        return float(match.group("value")) * font_size_pt * (0.5 if unit == "ex" else 1)

    return resolve


def _parse_font_attrs(
    tag: "Element", style_map: Optional[dict[str, Any]] = None
) -> tuple[Optional[str], str, Optional[float], str]:
    """Returns (font_family or None, font_style_emphasis, font_size_pt or None, text_anchor)"""
    family_value = _get_attr_or_style(tag, "font-family", style_map)
    if family_value:
        cleaned = []
        for item in family_value.split(","):
            stripped = item.strip().replace('"', "").replace("'", "")
            if stripped:
                cleaned.append(stripped)
        family = ",".join(cleaned) if cleaned else None
    else:
        family = None

    # style/weight -> B/I/BI/""
    font_style = _get_attr_or_style(tag, "font-style", style_map) or ""
    font_weight = _get_attr_or_style(tag, "font-weight", style_map) or ""
    emphasis = _svg_font_style_to_emphasis(font_style, font_weight)

    # font-size: default 16px (SVG/CSS); resolve_length defaults to pt; px=0.75pt defined above.
    fs = _get_attr_or_style(tag, "font-size", style_map)
    size_pt = (
        resolve_length(fs) if fs is not None else None
    )  # px handled in absolute_length_units

    # text-anchor: start|middle|end (default start)
    ta = (_get_attr_or_style(tag, "text-anchor", style_map) or "start").strip().lower()
    if ta not in ("start", "middle", "end"):
        ta = "start"

    return family, emphasis, float(size_pt) if size_pt is not None else None, ta


def _parse_xy_delta(
    tag: "Element",
    style_map: Optional[dict[str, Any]] = None,
    font_size: Optional[float] = None,
) -> tuple[float, float, float, float]:
    """x,y (default 0,0) and optional dx,dy (default 0)"""

    # pylint: disable=too-many-return-statements
    def first_number(
        name: str,
        default: float = 0.0,
        resolver: Callable[[str], float] = resolve_length,
    ) -> float:
        attr = None
        if style_map is not None and name in style_map:
            attr = style_map[name]
        elif name in tag.attrib:
            attr = tag.attrib[name]
        if not attr:
            return default
        parts = NUMBER_SPLIT.split(attr.strip())
        if not parts or not parts[0]:
            return default
        token = parts[0]
        match = unit_splitter.fullmatch(token)
        if match:
            value_str = match.group("value")
            unit = (match.group("unit") or "").strip()
            if unit.lower() in {"em", "rem"}:
                if font_size is None:
                    LOGGER.warning(
                        "Ignoring relative %s length on <%s %s> because font size is unknown",
                        unit,
                        tag.tag,
                        name,
                    )
                    return default
                try:
                    return float(value_str) * font_size
                except (TypeError, ValueError):
                    return default
            if unit.lower() == "ex":
                if font_size is None:
                    LOGGER.warning(
                        "Ignoring relative ex length on <%s %s> because font size is unknown",
                        tag.tag,
                        name,
                    )
                    return default
                try:
                    return float(value_str) * font_size * 0.5
                except (TypeError, ValueError):
                    return default
        try:
            return float(resolver(token))
        except ValueError:
            LOGGER.warning(
                "Ignoring unsupported length '%s' on <%s %s>",
                token,
                tag.tag,
                name,
            )
            return default

    x = first_number("x", 0.0)
    y = first_number("y", 0.0)
    dx = first_number("dx", 0.0)
    dy = first_number("dy", 0.0)
    return x, y, dx, dy


def _media_feature_matches(words: list[str]) -> bool:
    """
    Whether a media feature, such as (prefers-color-scheme: dark), matches. Only
    prefers-color-scheme is evaluated, as light, the default of browsers and the
    colors of a white page; the other features match.
    """
    name, _, value = "".join(words).partition(":")
    if name == "prefers-color-scheme":
        # in a boolean context, without a value, it matches
        return value in ("light", "")
    return True


def _media_condition_matches(items: list[str | bool]) -> bool:
    """
    Whether a media condition matches: features and conditions in parentheses, already
    evaluated, and a media type, joined with and, or and a leading not. The media
    type is screen, as in browsers.
    """
    negate = bool(items) and items[0] == "not"
    result: Optional[bool] = None
    operator = "and"
    for item in items[1:] if negate else items:
        if item in ("and", "or"):
            operator = str(item)
        elif item != "only":
            value = item if isinstance(item, bool) else item in ("all", "screen")
            if result is None:
                result = value
            elif operator == "and":
                result = result and value
            else:
                result = result or value
    return (True if result is None else result) != negate


def _media_query_matches(query_list: str) -> bool:
    """
    Whether one of the queries of an @media rule matches, read in a single pass:
    the content of each pair of parentheses is evaluated when it is closed.
    """
    # the items of each open pair of parentheses, and of the query itself
    frames: list[list[str | bool]] = [[]]

    def close_parenthesis() -> None:
        items = frames.pop()
        if all(isinstance(item, str) for item in items):
            frames[-1].append(_media_feature_matches([str(item) for item in items]))
        else:
            frames[-1].append(_media_condition_matches(items))

    for query_part in CSS_MEDIA_QUERY_TOKEN_RE.findall(query_list.lower()):
        if query_part == "(":
            frames.append([])
        elif query_part == ")" and len(frames) > 1:
            close_parenthesis()
        elif query_part == "," and len(frames) == 1:
            if _media_condition_matches(frames[0]):
                return True
            frames[0] = []
        elif query_part not in "),":
            frames[-1].append(query_part)
    while len(frames) > 1:  # parentheses left open are closed, as in CSS
        close_parenthesis()
    return _media_condition_matches(frames[0])


def _strip_css_comments(css_text: str) -> str:
    """Remove complete CSS comments in one pass, keeping any unterminated tail."""
    kept = []
    pos = 0
    while (start := css_text.find("/*", pos)) >= 0:
        end = css_text.find("*/", start + 2)
        if end < 0:
            # No later opening delimiter can have a closing delimiter either.
            break
        kept.append(css_text[pos:start])
        pos = end + 2
    kept.append(css_text[pos:])
    return "".join(kept)


def _resolve_css_media_rules(css_text: str) -> str:
    """
    The stylesheet with the rules of the @media blocks that match, and without the
    others, read in a single pass.
    """
    kept = []
    # for each open block: whether its content is kept, and whether it is an @media
    blocks = [(True, False)]
    pos = 0
    for match in CSS_MEDIA_TOKEN_RE.finditer(css_text):
        keep = blocks[-1][0]
        if keep:
            kept.append(css_text[pos : match.start()])
        pos = match.end()
        text = match.group()
        if text == "{":
            blocks.append((keep, False))
            if keep:
                kept.append(text)
        elif text == "}":
            is_media = blocks.pop()[1] if len(blocks) > 1 else False
            if keep and not is_media:
                kept.append(text)
        else:
            query_list = text[len("@media") : -1]
            blocks.append((keep and _media_query_matches(query_list), True))
    if blocks[-1][0]:
        kept.append(css_text[pos:])
    return "".join(kept)


def _strip_css_at_statements(css_text: str) -> str:
    """Remove the at-rules without a block, such as @import url("...;..."); or @charset "utf-8";

    Only an @ that starts a statement begins an at-rule: one in a declaration, as in
    url(#paint@dark), or in a string is kept. A ";" in a string, after an escape or
    between parentheses, as in a url(), does not end the statement. The text is
    scanned once, so it takes linear time.
    """
    kept = []
    end = len(css_text)
    copied = 0
    i = 0
    quote = ""
    statement_start = True
    while i < end:
        char = css_text[i]
        if char == "\\":
            statement_start = False
            i += 2
            continue
        if quote:
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
            statement_start = False
        elif char in ";{}":
            statement_start = True
        elif statement_start and CSS_AT_KEYWORD_RE.match(css_text, i):
            start = i
            depth = 0
            while i < end:
                char = css_text[i]
                if char == "\\":
                    i += 1
                elif quote:
                    if char == quote:
                        quote = ""
                elif char in "\"'":
                    quote = char
                elif char == "(":
                    depth += 1
                elif char == ")" and depth:
                    depth -= 1
                elif not depth and char in ";{}":
                    break
                i += 1
            if i < end and css_text[i] == ";":
                kept.append(css_text[copied:start])
                copied = i + 1  # drop the statement
                i += 1
            # else an at-rule with a block, such as @media, or an unterminated one
            continue
        elif not char.isspace():
            statement_start = False
        i += 1
    kept.append(css_text[copied:])
    return "".join(kept)


def _split_css_selector_list(selector_block: str) -> Generator[str, None, None]:
    """Split at commas outside brackets, parentheses and quotes."""
    start = depth = 0
    quote = ""
    for match in re.finditer(r"""\\.|[][(),'"]""", selector_block, re.DOTALL):
        char = match.group()
        if quote:
            if char == quote:
                quote = ""
        elif depth and char in ("'", '"'):
            quote = char
        elif char in ("[", "("):
            depth += 1
        elif char in ("]", ")") and depth:
            depth -= 1
        elif char == "," and not depth:
            yield selector_block[start : match.start()]
            start = match.end()
    yield selector_block[start:]


def _extract_css_rules(css_text: str) -> list[tuple[str, dict[str, Any]]]:
    """The (selector, declarations) of each rule of a stylesheet, one per selector."""
    rules: list[tuple[str, dict[str, Any]]] = []
    if not css_text:
        return rules

    cleaned = _resolve_css_media_rules(
        _strip_css_at_statements(_strip_css_comments(css_text))
    )
    for selector_block, body in CSS_BLOCK_RE.findall(cleaned):
        declarations = _parse_css_declarations(body)
        if not declarations:
            continue
        normalized = {}
        for key, value in declarations.items():
            norm_value = _normalize_css_value(value)
            if norm_value is not None:
                normalized[key] = norm_value
        if not normalized:
            continue
        for selector in _split_css_selector_list(selector_block):
            rules.append((selector.strip(), dict(normalized)))
    return rules


# the paints of the paint-order property, in their usual order
_PAINTS = ("fill", "stroke", "markers")


def _is_valid_paint_order(value: str) -> bool:
    """Whether a paint-order is normal, a CSS-wide keyword, or distinct paints."""
    tokens = value.lower().split()
    if len(tokens) == 1 and tokens[0] in ("normal", "inherit", "unset", "initial"):
        return True
    return (
        0 < len(tokens) <= len(_PAINTS)
        and all(token in _PAINTS for token in tokens)
        and len(set(tokens)) == len(tokens)
    )


def _stroke_first(value: Optional[str]) -> Optional[bool]:
    """
    Whether a paint-order paints the stroke before the fill, as in
    paint-order="markers stroke fill" of Inkscape; None for a value that is not set,
    or that is inherit or unset, which the parent supplies.
    """
    if value is None or not _is_valid_paint_order(value):
        return None
    tokens = value.lower().split()
    if tokens[0] in ("inherit", "unset"):
        return None
    # the paints that are not given follow in their usual order
    order = [token for token in tokens if token in _PAINTS]
    order += [paint for paint in _PAINTS if paint not in order]
    return order.index("stroke") < order.index("fill")


def _resolve_inherited_paint_order(
    style: dict[str, Any], inherited_style: Optional[dict[str, Any]]
) -> None:
    """A paint-order of inherit or unset is the one of the parent."""
    value = style.get("paint-order")
    if isinstance(value, str) and value.strip().lower() in ("inherit", "unset"):
        parent_value = (inherited_style or {}).get("paint-order")
        if parent_value is None:
            del style["paint-order"]
        else:
            style["paint-order"] = parent_value


# A universal selector or an element name, such as "*" or "rect"
CSS_TYPE_SELECTOR_RE = re.compile(r"\*|[A-Za-z][\w-]*")
# A class selector, with or without a pseudo-class, such as .a or .a:hover
CSS_CLASS_SELECTOR_RE = re.compile(r"\.[\w-]+(?::.*)?", re.DOTALL)
CSS_ID_OR_CLASS_SELECTOR_RE = re.compile(r"[#.][\w-]+")
CSS_COMBINATOR_RE = re.compile(r"\s*[>+~]\s*|\s+")
# CSS identifiers without escapes, and the five CSS whitespace characters.
_CSS_IDENTIFIER_START = r"a-zA-Z_\x80-\U0010ffff"
_CSS_IDENTIFIER = rf"(?:--|-?[{_CSS_IDENTIFIER_START}])[-0-9{_CSS_IDENTIFIER_START}]*"
_CSS_WHITESPACE = r"[\t\n\f\r ]"
CSS_ATTRIBUTE_SELECTOR_RE = re.compile(
    rf"\[{_CSS_WHITESPACE}*({_CSS_IDENTIFIER}){_CSS_WHITESPACE}*"
    rf"(?:([~|^$*]?=){_CSS_WHITESPACE}*"
    rf"(?:({_CSS_IDENTIFIER})|\"([^\"\\\n\r\f]*)\"|'([^'\\\n\r\f]*)')"
    rf"(?:{_CSS_WHITESPACE}*([iIsS]))?{_CSS_WHITESPACE}*)?\]"
)
CSS_WHITESPACE_RE = re.compile(rf"{_CSS_WHITESPACE}+")
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
# longer selectors are ignored, so that matching them stays fast
_MAX_CSS_COMPOUND_SELECTORS = 32
_MAX_CSS_ATTRIBUTE_SELECTORS = 32


class CSSAttributeSelector(NamedTuple):
    name: str
    operator: Optional[str]
    value: str
    case_insensitive: bool

    def matches(self, attributes: Mapping[str, str]) -> bool:
        actual = attributes.get(self.name)
        if actual is None:
            return False
        if self.operator is None:
            return True
        value = self.value
        if self.case_insensitive:
            actual = actual.translate(_ASCII_LOWER)
            value = value.translate(_ASCII_LOWER)
        if self.operator == "=":
            return actual == value
        if self.operator == "|=":
            return actual == value or actual.startswith(value + "-")
        if self.operator == "~=":
            return bool(value) and value in CSS_WHITESPACE_RE.split(actual)
        matches_substring = {
            "^=": actual.startswith,
            "$=": actual.endswith,
            "*=": actual.__contains__,
        }[self.operator]
        return bool(value) and matches_substring(value)


class CSSCompoundSelector(NamedTuple):
    combinator: str  # " ", ">", "+" or "~" before this compound, "" for the first
    element_name: Optional[str]
    ids: tuple[str, ...]
    classes: frozenset[str]
    attributes: tuple[CSSAttributeSelector, ...] = ()
    is_root: bool = False  # :root, the outermost <svg> only

    def matches(self, element: "Element", attributes: Mapping[str, str]) -> bool:
        if self.element_name not in (None, "*") and (
            without_ns(element.tag) != self.element_name
        ):
            return False
        if any(element.attrib.get("id") != element_id for element_id in self.ids):
            return False
        return self.classes <= set(element.attrib.get("class", "").split()) and all(
            attribute.matches(attributes) for attribute in self.attributes
        )


# :root is the outermost <svg> element, with the specificity of a pseudo-class
_CSS_ROOT_SELECTOR: tuple[tuple[CSSCompoundSelector, ...], tuple[int, int, int]] = (
    (CSSCompoundSelector("", "svg", (), frozenset(), is_root=True),),
    (0, 1, 0),
)


def _parse_css_selector(
    selector: str,
) -> Optional[tuple[tuple[CSSCompoundSelector, ...], tuple[int, int, int]]]:
    """
    The compound selectors and specificity, or None for an unsupported selector.
    Read each compound from its optional element name through its ids, classes and
    attributes, then consume the combinator before the next compound.
    """
    selector = selector.strip()
    compounds: list[CSSCompoundSelector] = []
    class_specificity = 0
    combinator = ""
    pos = 0
    while pos < len(selector):
        if len(compounds) == _MAX_CSS_COMPOUND_SELECTORS:
            return None
        start = pos
        type_match = CSS_TYPE_SELECTOR_RE.match(selector, pos)
        element_name = type_match.group() if type_match else None
        if type_match:
            pos = type_match.end()
        ids: list[str] = []
        classes: list[str] = []
        attributes: list[CSSAttributeSelector] = []
        while pos < len(selector):
            simple_match = CSS_ID_OR_CLASS_SELECTOR_RE.match(selector, pos)
            if simple_match:
                part = simple_match.group()
                (ids if part[0] == "#" else classes).append(part[1:])
                pos = simple_match.end()
            elif selector[pos] == "[":
                attribute_match = CSS_ATTRIBUTE_SELECTOR_RE.match(selector, pos)
                if attribute_match is None:
                    return None
                name, operator, identifier, double_quoted, single_quoted, flag = (
                    attribute_match.groups()
                )
                attributes.append(
                    CSSAttributeSelector(
                        name,
                        operator,
                        identifier or double_quoted or single_quoted or "",
                        flag in ("i", "I"),
                    )
                )
                pos = attribute_match.end()
            else:
                break
        if pos == start:
            return None
        # A repeated class counts each time, as in .a.a.
        class_specificity += len(classes) + len(attributes)
        compounds.append(
            CSSCompoundSelector(
                combinator,
                element_name,
                tuple(ids),
                frozenset(classes),
                tuple(attributes),
            )
        )
        if pos == len(selector):
            break
        separator = CSS_COMBINATOR_RE.match(selector, pos)
        if separator is None or separator.end() == len(selector):
            return None
        combinator = separator.group().strip() or " "
        pos = separator.end()
    if (
        not compounds
        or sum(len(compound.attributes) for compound in compounds)
        > _MAX_CSS_ATTRIBUTE_SELECTORS
    ):
        return None
    specificity = (
        sum(len(compound.ids) for compound in compounds),
        class_specificity,
        sum(compound.element_name not in (None, "*") for compound in compounds),
    )
    return tuple(compounds), specificity


@force_nodocument
class _SVGClippingPath(ClippingPath):
    """
    A clipping path whose own transform, as in `<path transform="..."/>`, moves its
    points but not what is drawn after it, as in SVG.
    """

    __slots__ = ()

    def render(
        self,
        resource_registry: Any,
        style: GraphicsStyle,
        last_item: Any,
        initial_point: Any,
    ) -> tuple[str, Any, Any]:
        transform = self._root_graphics_context.transform
        if transform is None:
            return super().render(resource_registry, style, last_item, initial_point)
        if transform.a * transform.d == transform.b * transform.c:
            # A transform that collapses the path leaves no area to clip with
            empty = ClippingPath()
            empty.rectangle(0, 0, 0, 0)
            return empty.render(resource_registry, style, last_item, initial_point)
        # The points are transformed here, instead of with a cm operator to undo
        # afterwards: a matrix and its inverse, once rounded, may not cancel out
        self._root_graphics_context.transform = None
        try:
            with points_transformed_by(transform):
                return super().render(
                    resource_registry, style, last_item, initial_point
                )
        finally:
            self._root_graphics_context.transform = transform


@force_nodocument
class _SVGClippingPathUnion(ClippingPath):
    """
    The clipping path of a `<clipPath>` with several shapes, which clips with the area
    covered by any of them, as in SVG. PDF intersects successive clipping paths, so the
    shapes are subpaths of a single one, with a single rule: nonzero. The outline of each
    shape is changed if needed, to keep the area it covers with its own clip-rule.
    """

    __slots__ = ("shapes", "rules")

    def __init__(self, shapes: Sequence[PaintedPath] = ()) -> None:
        super().__init__()
        self.shapes = list(shapes)
        self.rules = [
            (
                IntersectionRule.EVENODD
                if shape.style.intersection_rule is IntersectionRule.EVENODD
                else IntersectionRule.NONZERO
            )
            for shape in self.shapes
        ]
        self.style.intersection_rule = IntersectionRule.NONZERO
        for shape in self.shapes:
            # The style of the shapes does not matter, and once the first subpath is
            # started, no operator that sets a color or a graphics state is allowed
            shape.get_graphics_context().style = GraphicsStyle()

    def __deepcopy__(self, memo: dict[int, Any]) -> "_SVGClippingPathUnion":
        copied: _SVGClippingPathUnion = super().__deepcopy__(memo)
        copied.shapes = deepcopy(self.shapes, memo)
        copied.rules = list(self.rules)
        return copied

    def render(
        self,
        resource_registry: Any,
        style: GraphicsStyle,
        last_item: Any,
        initial_point: Any,
    ) -> tuple[str, Any, Any]:
        render_list: list[str] = []
        for shape, rule in zip(self.shapes, self.rules):
            context = shape.get_graphics_context()
            transform = context.transform
            if transform and transform.a * transform.d == transform.b * transform.c:
                continue  # it collapses the shape, that has no area to clip with
            context.transform = None
            try:
                with points_transformed_by(transform) if transform else nullcontext():
                    rendered, last_item, initial_point = context.build_render_list(
                        resource_registry,
                        style,
                        last_item,
                        initial_point,
                        _push_stack=False,
                    )
            finally:
                context.transform = transform
            if rendered:
                render_list.append(outline_for_union(" ".join(rendered), rule))
        if not any(render_list):
            empty = ClippingPath()
            empty.rectangle(0, 0, 0, 0)
            return empty.render(resource_registry, style, last_item, initial_point)
        render_list.append(ClippingPathIntersectionRule.NONZERO.value)
        render_list.append(PathPaintRule.DONT_PAINT.value)
        return " ".join(render_list), last_item, initial_point


@force_nodocument
class ShapeBuilder:
    """A namespace within which methods for converting basic shapes can be looked up."""

    @staticmethod
    def new_path(
        tag: "Element", clipping_path: bool = False, font_size: Optional[float] = None
    ) -> PaintedPath:
        """Create a new path with the appropriate styles."""
        path = PaintedPath()
        if clipping_path:
            path = _SVGClippingPath()
        apply_styles(path, tag, font_size=font_size)
        return path

    @classmethod
    def rect(
        cls,
        tag: "Element",
        clipping_path: bool = False,
        font_size: Optional[float] = None,
        viewport: Optional[tuple[float, float]] = None,
    ) -> PaintedPath:
        """
        Convert an SVG <rect> into a PDF path; em and ex are relative to font_size,
        and percentages to the viewport.
        """
        length = _em_length(font_size, viewport)
        # svg rect is wound clockwise
        x = length(tag.attrib.get("x", "0"), 0)
        y = length(tag.attrib.get("y", "0"), 1)
        width_str = tag.attrib.get("width") or "0"
        if width_str.endswith("%") and viewport is None:
            width: Percent | float = Percent(width_str[:-1])
        else:
            width = length(width_str, 0)
        height_str = tag.attrib.get("height") or "0"
        if height_str.endswith("%") and viewport is None:
            height: Percent | float = Percent(height_str[:-1])
        else:
            height = length(height_str, 1)
        rx_str = tag.attrib.get("rx") or "auto"
        ry_str = tag.attrib.get("ry") or "auto"

        if rx_str == "none":
            rx_str = "0"
        if ry_str == "none":
            ry_str = "0"

        rx: float
        ry: float

        if rx_str == ry_str == "auto":
            rx = ry = 0
        elif rx_str == "auto":
            rx = ry = length(ry_str, 1)
        elif ry_str == "auto":
            ry = rx = length(rx_str, 0)
        else:
            rx = length(rx_str, 0)
            ry = length(ry_str, 1)

        if (width < 0) or (height < 0) or (rx < 0) or (ry < 0):
            raise ValueError(f"bad rect {tag}")

        if (width == 0) or (height == 0):
            return PaintedPath()

        if rx > (width / 2):
            rx = width / 2
        if ry > (height / 2):
            ry = height / 2

        path = cls.new_path(tag, clipping_path, font_size)
        path.rectangle(x, y, width, height, rx, ry)
        return path

    @classmethod
    def circle(
        cls,
        tag: "Element",
        clipping_path: bool = False,
        font_size: Optional[float] = None,
        viewport: Optional[tuple[float, float]] = None,
    ) -> PaintedPath:
        """
        Convert an SVG <circle> into a PDF path; em and ex are relative to font_size,
        and percentages to the viewport.
        """
        length = _em_length(font_size, viewport)
        cx = length(tag.attrib.get("cx", "0"), 0)
        cy = length(tag.attrib.get("cy", "0"), 1)
        r = length(tag.attrib.get("r", "0"))

        path = cls.new_path(tag, clipping_path, font_size)
        if r == 0:
            # 0, the initial value, disables rendering, as for an <ellipse>
            return path
        path.circle(cx, cy, r)
        return path

    @classmethod
    def ellipse(
        cls,
        tag: "Element",
        clipping_path: bool = False,
        font_size: Optional[float] = None,
        viewport: Optional[tuple[float, float]] = None,
    ) -> PaintedPath:
        """
        Convert an SVG <ellipse> into a PDF path; em and ex are relative to
        font_size, and percentages to the viewport.
        """
        length = _em_length(font_size, viewport)
        cx = length(tag.attrib.get("cx", "0"), 0)
        cy = length(tag.attrib.get("cy", "0"), 1)

        rx_str = tag.attrib.get("rx") or "auto"
        ry_str = tag.attrib.get("ry") or "auto"

        path = cls.new_path(tag, clipping_path, font_size)

        if (rx_str == ry_str == "auto") or (rx_str == "0") or (ry_str == "0"):
            return path

        if rx_str == "auto":
            rx = ry = length(ry_str, 1)
        elif ry_str == "auto":
            rx = ry = length(rx_str, 0)
        else:
            rx = length(rx_str, 0)
            ry = length(ry_str, 1)

        path.ellipse(cx, cy, rx, ry)
        return path

    @classmethod
    def line(
        cls,
        tag: "Element",
        clipping_path: bool = False,
        font_size: Optional[float] = None,
        viewport: Optional[tuple[float, float]] = None,
    ) -> PaintedPath:
        """
        Convert an SVG <line> into a PDF path. In a <clipPath>, it has no area, so it
        clips everything away. em and ex are relative to font_size, and percentages
        to the viewport.
        """
        length = _em_length(font_size, viewport)
        x1 = length(tag.attrib.get("x1", "0"), 0)
        y1 = length(tag.attrib.get("y1", "0"), 1)
        x2 = length(tag.attrib.get("x2", "0"), 0)
        y2 = length(tag.attrib.get("y2", "0"), 1)

        path = cls.new_path(tag, clipping_path, font_size)
        path.move_to(x1, y1)
        path.line_to(x2, y2)
        return path

    @staticmethod
    def _complete_points(points: str) -> str:
        """The coordinate pairs of a points attribute, up to the first error.

        Like an incorrect <path>, an error (an invalid coordinate or an odd number
        of them) is rendered up to and including the last complete pair before it,
        and nothing after it; no points renders nothing.
        https://www.w3.org/TR/SVG11/shapes.html#PolylineElement
        https://www.w3.org/TR/SVG11/implnote.html#PathElementImplementationNotes
        """
        coordinates = []
        position = 0
        while match := COORDINATE_RE.match(points, position):
            # An incomplete exponent invalidates the whole coordinate.
            if points.startswith(("e", "E"), match.end(1)):
                break
            coordinates.append(match.group(1))
            position = match.end()
        if len(coordinates) % 2:
            coordinates.pop()
        return " ".join(coordinates)

    @classmethod
    def polyline(cls, tag: "Element", clipping_path: bool = False) -> PaintedPath:
        """Convert an SVG <polyline> into a PDF path."""
        path = cls.new_path(tag, clipping_path)
        points = cls._complete_points(tag.attrib.get("points", ""))
        if points:
            svg_path_converter(path, "M" + points)
        return path

    @classmethod
    def polygon(cls, tag: "Element", clipping_path: bool = False) -> PaintedPath:
        """Convert an SVG <polygon> into a PDF path."""
        path = cls.new_path(tag, clipping_path)
        points = cls._complete_points(tag.attrib.get("points", ""))
        if points:
            svg_path_converter(path, "M" + points + "Z")
        return path


def _scale_factor(value: str) -> float:
    """A scale factor, which CSS also allows as a percentage: scale(50%) is scale(0.5)."""
    value = value.strip()
    return float(value[:-1]) / 100 if value.endswith("%") else float(value)


@force_nodocument
def convert_transforms(tfstr: str) -> Transform:
    """Convert SVG/CSS transform functions into PDF transforms."""

    # SVG 2 uses CSS transforms. SVG 1.1 transforms are slightly different. I'm really
    # not sure if it is worth it to try to support SVG 2 because it is significantly
    # more entangled with The HTML Disaster than SVG 1.1, which makes it astronomically
    # harder to support.
    # https://drafts.csswg.org/css-transforms/#two-d-transform-functions
    parsed = TRANSFORM_GETTER.findall(tfstr)
    # pylint: disable=redefined-loop-name
    transform = Transform.identity()
    for tf_type, args in parsed:
        args = _ADJACENT_NUMBERS_RE.sub(_separate_numbers, args.strip())
        if tf_type == "matrix":
            a, b, c, d, e, f = tuple(float(n) for n in NUMBER_SPLIT.split(args))
            transform = Transform(a, b, c, d, e, f) @ transform

        elif tf_type == "rotate":
            theta, *about = NUMBER_SPLIT.split(args)
            theta = resolve_angle(theta)
            rotation = Transform.rotation(theta=theta)
            if about:
                # this is an SVG 1.1 feature. SVG 2 uses the transform-origin property.
                # see: https://www.w3.org/TR/SVG11/coords.html#TransformAttribute
                if len(about) == 2:
                    rotation = rotation.about(float(about[0]), float(about[1]))
                else:
                    raise ValueError(
                        f"rotation transform {tf_type}({args}) is malformed"
                    )

            transform = rotation @ transform

        elif tf_type == "scale":
            # if sy is not provided, it takes a value equal to sx
            args = NUMBER_SPLIT.split(args)
            if len(args) == 2:
                sx = _scale_factor(args[0])
                sy = _scale_factor(args[1])
            elif len(args) == 1:
                sx = sy = _scale_factor(args[0])
            else:
                raise ValueError(f"bad scale transform {tfstr}")

            transform = Transform.scaling(x=sx, y=sy) @ transform

        elif tf_type == "scaleX":  # SVG 2
            transform = Transform.scaling(x=_scale_factor(args), y=1) @ transform

        elif tf_type == "scaleY":  # SVG 2
            transform = Transform.scaling(x=1, y=_scale_factor(args)) @ transform

        elif tf_type == "skew":  # SVG 2, not the same as skewX@skewY
            # if sy is not provided, it takes a value equal to 0
            args = NUMBER_SPLIT.split(args)
            if len(args) == 2:
                sx = resolve_angle(args[0])
                sy = resolve_angle(args[1])
            elif len(args) == 1:
                sx = resolve_angle(args[0])
                sy = 0
            else:
                raise ValueError(f"bad skew transform {tfstr}")

            transform = Transform.shearing(x=math.tan(sx), y=math.tan(sy)) @ transform

        elif tf_type == "skewX":
            transform = (
                Transform.shearing(x=math.tan(resolve_angle(args)), y=0) @ transform
            )

        elif tf_type == "skewY":
            transform = (
                Transform.shearing(x=0, y=math.tan(resolve_angle(args))) @ transform
            )

        elif tf_type == "translate":
            # if y is not provided, it takes a value equal to 0
            args = NUMBER_SPLIT.split(args)
            if len(args) == 2:
                x = resolve_length(args[0])
                y = resolve_length(args[1])
            elif len(args) == 1:
                x = resolve_length(args[0])
                y = 0
            else:
                raise ValueError(f"bad translation transform {tfstr}")

            transform = Transform.translation(x=x, y=y) @ transform

        elif tf_type == "translateX":  # SVG 2
            transform = Transform.translation(x=resolve_length(args), y=0) @ transform

        elif tf_type == "translateY":  # SVG 2
            transform = Transform.translation(x=0, y=resolve_length(args)) @ transform

    return transform


def _reads_as_path(svg_path: str) -> bool:
    "Whether fontTools reads this path data without an error, starting with a moveto."
    pen = PathPen(PaintedPath())
    try:
        parse_path(svg_path, pen)
    except (ValueError, IndexError):
        return False
    return bool(pen.first_is_move)


_STOP_OFFSET_RE = re.compile(
    r"([-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?)(%)?"
)

# The numbers and arc flags of path data, read as fontTools reads them
_PATH_NUMBER_RE = re.compile(
    r"[-+]?(?:(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?|\.[0-9]+(?:[eE][-+]?[0-9]+)?)"
)
_PATH_ARC_FLAG_RE = re.compile("[01]")
_PATH_ARGUMENT_COUNTS = {"M": 2, "L": 2, "T": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4}


def _path_argument_groups(
    svg_path: str, start: int, end: int
) -> tuple[list[int], bool]:
    """Where each complete set of numbers of the command at svg_path[start] ends,
    and whether its numbers are all valid and in complete sets.

    A command can repeat its numbers, such as the 2 of a lineto or the 7 of an arc.
    """
    command = svg_path[start].upper()
    if command == "Z":
        return [start + 1], _PATH_NUMBER_RE.search(svg_path, start + 1, end) is None
    if command != "A":
        count = _PATH_ARGUMENT_COUNTS[command]
        number_ends = [
            number.end()
            for number in _PATH_NUMBER_RE.finditer(svg_path, start + 1, end)
        ]
        complete = bool(number_ends) and len(number_ends) % count == 0
        return number_ends[count - 1 :: count], complete
    # The flags of an arc are single digits that need no separator, as in "a5 5 0 1010 0"
    group_ends: list[int] = []
    argument = 0
    for raw in re.finditer(r"[^, \t]+", svg_path[start + 1 : end]):
        position, raw_end = raw.span()
        while position < raw_end:
            if argument in (3, 4):
                match = _PATH_ARC_FLAG_RE.match(svg_path, start + 1 + position)
            else:
                match = _PATH_NUMBER_RE.search(
                    svg_path, start + 1 + position, start + 1 + raw_end
                )
            if match is None:
                return group_ends, False
            position = match.end() - start - 1
            argument = (argument + 1) % 7
            if argument == 0:
                group_ends.append(match.end())
    return group_ends, bool(group_ends) and argument == 0


def _longest_readable_path_prefix(svg_path: str) -> Optional[str]:
    """The start of the path data up to the last complete set of numbers before
    the first error, if it can be read; it is found in a single forward pass."""
    starts = [m.start() for m in re.finditer("[MmZzLlHhVvCcSsQqTtAa]", svg_path)]
    starts.append(len(svg_path))
    for start, end in zip(starts, starts[1:]):
        group_ends, complete = _path_argument_groups(svg_path, start, end)
        if not complete:
            prefix = svg_path[: group_ends[-1] if group_ends else start]
            return prefix if _reads_as_path(prefix) else None
    return None


@force_nodocument
def svg_path_converter(pdf_path: PaintedPath, svg_path: str) -> None:
    pen = PathPen(pdf_path)
    try:
        parse_path(svg_path, pen)
    except (ValueError, IndexError):  # IndexError: a command without its numbers
        # An error after a correct start, such as numbers after a closepath, is
        # rendered up to the last correct command, as browsers do and as for the
        # points of a <polyline>; a path that does not start with a moveto still fails.
        # https://www.w3.org/TR/SVG11/implnote.html#PathElementImplementationNotes
        if pen.first_is_move is None:
            # fontTools reads all the numbers of an arc before drawing anything
            prefix = _longest_readable_path_prefix(svg_path)
            if prefix is None:
                raise
            parse_path(prefix, pen)
    # Empty path data is valid and draws nothing
    if pen.first_is_move is False:
        raise ValueError("Path does not start with move item")


class SVGObject:
    """
    A representation of an SVG that has been converted to a PDF representation.
    """

    @classmethod
    def from_file(
        cls,
        filename: str | PathLike[str],
        *args: Any,
        encoding: Optional[str] = None,
        **kwargs: Any,
    ) -> "SVGObject":
        """
        Create an `SVGObject` from the contents of the file at `filename`.

        Args:
            filename (path-like): the path to a file containing SVG data.
            *args: forwarded directly to the SVGObject initializer. For subclass use.
            encoding (str): optional charset encoding to use when reading the file.
                By default, the encoding declared by the file is used, as in
                `FPDF.image()`, and UTF-8 if it declares none.
            **kwargs: forwarded directly to the SVGObject initializer. For subclass use.

        Returns:
            A converted `SVGObject`.
        """
        if encoding is None:
            # The XML parser reads the encoding declaration of the file
            with open(filename, "rb") as svgfile:
                return cls(svgfile.read(), *args, **kwargs)
        with open(filename, "r", encoding=encoding) as svgfile:
            return cls(svgfile.read(), *args, **kwargs)

    def __init__(
        self,
        svg_text: str | bytes,
        image_cache: Optional[ImageCache] = None,
        resource_access_policy: ResourceAccessPolicy = ResourceAccessPolicy.DEFAULT,
        svg_limits: Optional[SVGLimits] = None,
        _viewport: Optional[tuple[float, float]] = None,
    ) -> None:
        # _viewport is for transform_to_rect_viewport(), which builds the shapes again
        # when the size of an SVG without a viewBox is only known by then
        self._svg_text = svg_text
        self.image_cache = image_cache  # Needed to render images
        self.resource_access_policy = resource_access_policy
        self.svg_limits = svg_limits or SVGLimits()
        self._convert_svg(_viewport)

    def _convert_svg(self, viewport: Optional[tuple[float, float]]) -> None:
        """Build shapes and gradients together for the current SVG viewport."""
        svg_text = self._svg_text
        self._resolved_element_count = 0
        self._reused_segments = 0
        self.cross_references: dict[str, Any] = {}
        self._cross_reference_costs: dict[str, tuple[int, int]] = {}
        self.symbol_info: dict[str, SymbolInfo] = {}
        # the (order in the stylesheets, declarations) of each rule
        self.css_class_styles: dict[str, list[tuple[int, dict[str, Any]]]] = {}
        # rules of "*" and element names, such as matplotlib's * { stroke-linejoin: round }
        self.css_type_styles: dict[str, list[tuple[int, dict[str, Any]]]] = {}
        # rules of the other selectors with ids, classes and combinators, such as
        # Mermaid's #mermaid-svg .node rect, with their specificity and order
        self.css_selector_rules: list[
            tuple[
                tuple[CSSCompoundSelector, ...],
                tuple[int, int, int],
                dict[str, Any],
                int,
            ]
        ] = []
        self._selector_rules_cache: dict[
            "Element", list[tuple[tuple[int, int, int], int, dict[str, Any]]]
        ] = {}
        self._selector_memos: dict[
            int,
            tuple[dict[tuple[int, "Element"], bool], dict[tuple[int, "Element"], bool]],
        ] = {}
        # the element a <use> is copying: selectors see no parent or siblings of it
        self._shadow_root: Optional["Element"] = None
        self._shadow_differs_cache: dict["Element", bool] = {}
        self.gradient_definitions: dict[str, GradientPaint] = (
            {}
        )  # Store parsed gradients by ID
        self.pattern_definitions: dict[str, SVGPatternPaint] = {}
        self._patterns_in_progress: set[str] = set()
        self.width: Optional[Percent | float] = None
        self.height: Optional[Percent | float] = None
        # Modern CPython Expat mitigates entity expansion / billion laughs natively:
        svg_tree: "Element" = parse_xml_str(svg_text)  # nosec B314

        if svg_tree.tag not in xmlns_lookup("svg", "svg"):
            raise ValueError(f"root tag must be svg, not {svg_tree.tag}")

        self._check_element_depth(svg_tree)
        self._pattern_elements = {
            "#" + element.attrib["id"]: element
            for element in svg_tree.iter()
            if element.tag in xmlns_lookup("svg", "pattern")
            and element.attrib.get("id")
        }
        self._gradient_cache: dict[
            "Element", tuple[dict[str, str], Optional["Element"]]
        ] = {}
        self._gradient_elements = {
            "#" + element.attrib["id"]: element
            for element in svg_tree.iter()
            if element.tag in xmlns_lookup("svg", "linearGradient", "radialGradient")
            and element.attrib.get("id")
        }
        self._custom_properties_cache: dict["Element", dict[str, Optional[str]]] = {}
        # the element each <use> being built draws, with the fill, stroke and their
        # opacities of the <use>, for the context-fill and context-stroke in it
        self._context_paints: list[tuple["Element", dict[str, Optional[str]]]] = []
        self._context_paint_cache: dict["Element", bool] = {}
        self._em_lengths_cache: dict["Element", bool] = {}
        self._stroke_cache: dict["Element", bool] = {}
        self._text_cache: dict["Element", bool] = {}
        self._percent_lengths_cache: dict["Element", bool] = {}
        # the paint-order of each run of the texts being built, by id of the path
        self._text_run_orders: dict[int, tuple[bool, ...]] = {}
        # the gradients already parsed when a url() referenced them
        self._looked_up_gradients: set[str] = set()
        self._elements_by_id = {
            "#" + element.attrib["id"]: element
            for element in svg_tree.iter()
            if element.attrib.get("id")
        }
        self._pattern_parents: dict[Element, Optional[Element]] = {}
        self._previous_siblings: dict[Element, Optional[Element]] = {}
        self._index_selector_children(svg_tree)
        # what selectors match in the copy of a <pattern>, instead of the attributes
        # that it takes from the one it refers to
        self._pattern_attributes: dict[Element, dict[str, str]] = {}
        self._collect_css_styles(svg_tree)
        self.extract_shape_info(svg_tree)
        self.pattern_viewport = (
            (self.viewbox[2], self.viewbox[3])
            if self.viewbox
            else (float(self.width or 300), float(self.height or 150))
        )
        if viewport is not None:
            self.pattern_viewport = viewport
        # the viewport of the shapes outside a <symbol>
        self._document_viewport = self.pattern_viewport
        self._check_svg_limits(svg_tree)
        self._reference_display_none: dict[str, bool] = {}
        self.convert_graphics(svg_tree)

    @force_nodocument
    def update_xref(self, key: Optional[str], referenced: Any) -> None:
        if key:
            key = "#" + key if not key.startswith("#") else key
            self.cross_references[key] = referenced
            self._cross_reference_costs[key] = (
                _resolved_element_cost(referenced),
                _path_segment_count(referenced),
            )

    def _record_rebuilt_path(self, path: PaintedPath) -> None:
        if self._shadow_root is not None:
            # apply_clipping_path already charges the clip separately.
            self._record_reused_segments(_path_segment_count(path, include_clip=False))

    def _record_reused_segments(self, count: int) -> None:
        limit = self.svg_limits.max_reused_path_segments
        if limit is None:
            return
        if self._reused_segments + count > limit:
            raise FPDFSvgLimitExceeded(
                f"SVG exceeds max_reused_path_segments limit ({limit})"
            )
        self._reused_segments += count

    def _record_resolved_elements(self, count: int) -> None:
        max_resolved_elements = self.svg_limits.max_resolved_elements
        if max_resolved_elements is None:
            return
        if self._resolved_element_count + count > max_resolved_elements:
            raise FPDFSvgLimitExceeded(
                "SVG complexity exceeds the configured "
                f"max_resolved_elements limit ({max_resolved_elements})"
            )
        self._resolved_element_count += count

    def _check_element_depth(self, root: "Element") -> None:
        """Check nesting before recursive conversion, using one iterator per level."""
        limit = self.svg_limits.max_element_depth
        if limit is None:
            return
        stack = [iter(root)]
        while stack:
            child = next(stack[-1], None)
            if child is None:
                stack.pop()
            elif len(stack) > limit:
                raise FPDFSvgLimitExceeded(
                    f"SVG exceeds max_element_depth limit ({limit})"
                )
            elif len(child):
                stack.append(iter(child))

    def _check_svg_limits(self, root_tag: "Element") -> None:
        elements_by_id = {
            f"#{element_id}": element
            for element in root_tag.iter()
            if (element_id := element.attrib.get("id"))
        }

        def use_ref(use_tag: "Element") -> Optional[str]:
            for candidate in xmlns_lookup("xlink", "href", "id"):
                if candidate in use_tag.attrib:
                    return use_tag.attrib[candidate]
            return None

        max_use_depth = self.svg_limits.max_use_depth
        memo: dict[int, int] = {}
        active_refs: set[str] = set()

        def check_use_depth(depth: int) -> None:
            if max_use_depth is not None and depth > max_use_depth:
                raise FPDFSvgLimitExceeded(
                    "SVG complexity exceeds the configured "
                    f"max_use_depth limit ({max_use_depth})"
                )

        def max_nested_use_depth(element: "Element", current_depth: int = 0) -> int:
            check_use_depth(current_depth)
            element_id = id(element)
            if element_id in memo:
                check_use_depth(current_depth + memo[element_id])
                return memo[element_id]
            depth = 0
            for child in element.iter():
                if child.tag not in xmlns_lookup("svg", "use"):
                    continue
                ref = use_ref(child)
                if not ref:
                    continue
                referenced = elements_by_id.get(ref)
                if referenced is None:
                    continue
                if ref in active_refs:
                    raise FPDFSvgLimitExceeded(
                        f"SVG <use> reference cycle detected for {ref!r}"
                    )
                active_refs.add(ref)
                try:
                    depth = max(
                        depth,
                        1 + max_nested_use_depth(referenced, current_depth + 1),
                    )
                finally:
                    active_refs.remove(ref)
                check_use_depth(current_depth + depth)
            memo[element_id] = depth
            return depth

        for referenced_element in elements_by_id.values():
            max_nested_use_depth(referenced_element)
        max_nested_use_depth(root_tag)

        max_resolved_elements = self.svg_limits.max_resolved_elements
        if max_resolved_elements is None:
            return

        graphic_container_tags = xmlns_lookup("svg", "svg", "symbol", "g", "a")
        graphic_leaf_tags = xmlns_lookup("svg", "path", "image", "text") | shape_tags
        defs_tags = xmlns_lookup("svg", "defs")
        clip_path_tags = xmlns_lookup("svg", "clipPath")
        style_tags = xmlns_lookup("svg", "style")
        gradient_tags = xmlns_lookup("svg", "linearGradient", "radialGradient")
        use_tags = xmlns_lookup("svg", "use")
        switch_tags = xmlns_lookup("svg", "switch")
        projected_cost_memo: dict[int, int] = {}
        active_projected_refs: set[str] = set()

        def check_projected_limit(cost: int) -> int:
            if cost > max_resolved_elements:
                raise FPDFSvgLimitExceeded(
                    "SVG complexity exceeds the configured "
                    f"max_resolved_elements limit ({max_resolved_elements})"
                )
            return cost

        def projected_cost(element: "Element") -> int:
            element_id = id(element)
            if element_id in projected_cost_memo:
                return projected_cost_memo[element_id]

            if element.tag in use_tags:
                ref = use_ref(element)
                if ref is None:
                    return 1
                referenced = elements_by_id.get(ref)
                if referenced is None:
                    return 1
                if ref in active_projected_refs:
                    raise FPDFSvgLimitExceeded(
                        f"SVG <use> reference cycle detected for {ref!r}"
                    )
                active_projected_refs.add(ref)
                cost = 1 + projected_cost(referenced)
                active_projected_refs.remove(ref)
            elif element.tag in switch_tags:
                cost = 1
                for child in element:
                    if _has_switch_conditional_attrs(child):
                        continue
                    cost += projected_cost(child)
                    break
            elif element.tag in graphic_container_tags:
                cost = 1
                for child in element:
                    cost += projected_cost(child)
                    check_projected_limit(cost)
            elif element.tag in defs_tags:
                cost = sum(projected_cost(child) for child in element)
            elif element.tag in clip_path_tags:
                cost = sum(projected_cost(child) for child in element)
            elif element.tag in graphic_leaf_tags:
                cost = 1
            elif element.tag in style_tags or element.tag in gradient_tags:
                cost = 0
            else:
                cost = 0

            projected_cost_memo[element_id] = check_projected_limit(cost)
            return cost

        projected_cost(root_tag)

    def _collect_css_styles(self, root_tag: "Element") -> None:
        order = 0
        for node in root_tag.iter():
            if node.tag in xmlns_lookup("svg", "style"):
                css_text = "".join(node.itertext() or [])
                for selector, declarations in _extract_css_rules(css_text):
                    if CSS_TYPE_SELECTOR_RE.fullmatch(selector):
                        self.css_type_styles.setdefault(selector, []).append(
                            (order, declarations)
                        )
                    elif CSS_CLASS_SELECTOR_RE.fullmatch(selector):
                        class_name = selector[1:].split(":", 1)[0].strip()
                        self.css_class_styles.setdefault(class_name, []).append(
                            (order, declarations)
                        )
                    else:
                        parsed = (
                            _CSS_ROOT_SELECTOR
                            if selector.strip().lower() == ":root"
                            else _parse_css_selector(selector)
                        )
                        if parsed is not None:
                            self.css_selector_rules.append(
                                (*parsed, declarations, order)
                            )
                    order += 1

    def _selector_matches(self, rule_index: int, tag: "Element") -> bool:
        """
        Whether a selector rule matches an element through its ancestors or siblings.
        What is known of each element is kept, so matching takes linear time.
        """
        compounds = self.css_selector_rules[rule_index][0]
        # whether compounds[:index + 1] match, with the last one on an element, and
        # whether the compounds before index match on a related element
        matched, related_matched = self._selector_memos.setdefault(rule_index, ({}, {}))

        def matches(index: int, element: "Element") -> bool:
            key = (index, element)
            if key not in matched:
                compound = compounds[index]
                result = compound.matches(
                    element, self._pattern_attributes.get(element, element.attrib)
                ) and not (compound.is_root and element in self._pattern_parents)
                if result and index > 0:
                    previous = (
                        self._selector_previous_sibling
                        if compound.combinator in ("+", "~")
                        else self._selector_parent
                    )
                    node = previous(element)
                    result = node is not None and (
                        matches(index - 1, node)
                        or compound.combinator in (" ", "~")
                        and earlier_matches(index, node, previous)
                    )
                matched[key] = result
            return matched[key]

        def earlier_matches(
            index: int,
            element: "Element",
            previous: Callable[["Element"], Optional["Element"]],
        ) -> bool:
            chain: list["Element"] = []
            node = element
            while (index, node) not in related_matched:
                preceding = previous(node)
                chain.append(node)
                if preceding is None:
                    result = False
                    break
                if matches(index - 1, preceding):
                    result = True
                    break
                node = preceding
            else:
                result = related_matched[(index, node)]
            for node in chain:
                related_matched[(index, node)] = result
            return result

        return matches(len(compounds) - 1, tag)

    def _index_selector_children(self, root: "Element") -> None:
        for parent in root.iter():
            previous = None
            for child in parent:
                self._pattern_parents[child] = parent
                self._previous_siblings[child] = previous
                previous = child

    def _selector_parent(self, element: "Element") -> Optional["Element"]:
        """The parent that selectors see: none above the element a <use> copies."""
        if element is self._shadow_root:
            return None
        return self._pattern_parents.get(element)

    def _selector_previous_sibling(self, element: "Element") -> Optional["Element"]:
        if element is self._shadow_root:
            return None
        return self._previous_siblings.get(element)

    @contextmanager
    def _in_shadow_tree(self, root: "Element") -> Generator[None, None, None]:
        """Match the selectors as in the copy of an element that a <use> draws."""
        saved = (self._shadow_root, self._selector_rules_cache, self._selector_memos)
        self._shadow_root = root
        self._selector_rules_cache, self._selector_memos = {}, {}
        try:
            yield
        finally:
            (
                self._shadow_root,
                self._selector_rules_cache,
                self._selector_memos,
            ) = saved

    def _shadow_tree_differs(self, element: "Element") -> bool:
        """
        Whether the selector rules of an element or a descendant are not the same in
        the copy that a <use> draws, as one of them matches through an ancestor.
        """
        if not self.css_selector_rules:
            return False
        if element not in self._shadow_differs_cache:
            in_document = [self._selector_rules_for(node) for node in element.iter()]
            with self._in_shadow_tree(element):
                in_copy = [self._selector_rules_for(node) for node in element.iter()]
            self._shadow_differs_cache[element] = in_document != in_copy
        return self._shadow_differs_cache[element]

    def _selector_rules_for(
        self, tag: "Element"
    ) -> list[tuple[tuple[int, int, int], int, dict[str, Any]]]:
        """The (specificity, order, declarations) of the selector rules of an element."""
        if tag not in self._selector_rules_cache:
            self._selector_rules_cache[tag] = [
                (specificity, order, declarations)
                for index, (_, specificity, declarations, order) in enumerate(
                    self.css_selector_rules
                )
                if self._selector_matches(index, tag)
            ]
        return self._selector_rules_cache[tag]

    def _is_hidden(self, tag: "Element", inherited_style: dict[str, Any]) -> bool:
        """
        Whether a shape or an image is not drawn, by its visibility. A <text> and a
        <use> are not drawn as a whole: their text runs and the content they reference
        have each their own visibility.
        """
        if tag.tag not in (xmlns_lookup("svg", "path", "image") | shape_tags):
            return False
        visibility = self._style_map_for(tag).get(
            "visibility", inherited_style.get("visibility")
        )
        return _is_hidden_visibility(visibility)

    def _hide_reference_if_hidden(self, tag: "Element") -> None:
        """
        A <use> of an element with a visibility of its own that hides it draws nothing,
        whatever the visibility of the <use>.
        """
        if tag.attrib.get("id") and self._is_hidden(tag, {}):
            self.update_xref(tag.attrib["id"], GraphicsContext())

    def _is_display_none(self, tag: "Element") -> bool:
        display = _get_attr_or_style(tag, "display", self._style_map_for(tag))
        return display is not None and display.strip().lower() == "none"

    def _style_map_for(
        self,
        tag: "Element",
        substitute_vars: bool = True,
        resolve_context: bool = True,
    ) -> dict[str, Any]:
        style_map: dict[str, Any] = {}
        # an !important declaration of a stylesheet wins over a normal inline one
        important: set[str] = set()

        def apply_rules(rules: dict[str, Any]) -> None:
            for key, declared in rules.items():
                value, is_important = _split_important(declared)
                if (key in important and not is_important) or (
                    (key == "paint-order" and not _is_valid_paint_order(value))
                    or _is_invalid_declaration(key, value)
                ):
                    continue
                style_map[key] = value
                if is_important:
                    important.add(key)

        # as in CSS, the rules apply by specificity, then in order: a class rule wins
        # over an element rule, which wins over "*"
        rules: list[tuple[tuple[int, int, int], int, dict[str, Any]]] = []
        for selector, specificity in (
            ("*", (0, 0, 0)),
            (without_ns(tag.tag), (0, 0, 1)),
        ):
            for order, declarations in self.css_type_styles.get(selector, ()):
                rules.append((specificity, order, declarations))
        if self.css_class_styles:
            class_attr = tag.attrib.get("class")
            if class_attr:
                for class_name in dict.fromkeys(class_attr.split()):
                    for order, declarations in self.css_class_styles.get(
                        class_name, ()
                    ):
                        rules.append(((0, 1, 0), order, declarations))
        if self.css_selector_rules:
            rules.extend(self._selector_rules_for(tag))
        rules.sort(key=lambda rule: rule[:2])
        for _, _, declarations in rules:
            apply_rules(declarations)
        inline = _parse_css_declarations(tag.attrib.get("style", ""))
        for key, declared in inline.items():
            value, is_important = _split_important(declared)
            if (key in important and not is_important) or (
                (key == "paint-order" and not _is_valid_paint_order(value))
                or _is_invalid_declaration(key, value)
            ):
                continue
            norm_value = _normalize_css_value(value)
            if norm_value is not None:
                style_map[key] = norm_value
            elif key in style_map:
                style_map.pop(key, None)
        inheritable_attrs = (
            "dominant-baseline",
            "color",
            "font-family",
            "font-size",
            "font-style",
            "font-weight",
            "letter-spacing",
            "paint-order",
            "text-anchor",
            "visibility",
            "white-space",
        )
        for attr in inheritable_attrs:
            if attr in tag.attrib:
                norm_value = _normalize_css_value(tag.attrib.get(attr))
                if norm_value is not None:
                    style_map.setdefault(attr, norm_value)
        if str(style_map.get("visibility", "")).strip().lower() == "inherit":
            style_map.pop("visibility")
        if substitute_vars:
            self._substitute_css_vars(tag, style_map)
        viewport = getattr(self, "pattern_viewport", None)
        if viewport is not None:
            for name in ("stroke-width", "stroke-dasharray"):
                length_list = style_map.get(name, tag.attrib.get(name))
                if isinstance(length_list, str) and "%" in length_list:
                    style_map[name] = _resolve_percentages(length_list, viewport)
        if resolve_context and self._context_paints:
            context = self._context_paints[-1][1]
            for attr, keywords in _CONTEXT_PAINT_KEYWORDS.items():
                paint = style_map.get(attr, tag.attrib.get(attr))
                source = keywords.get(str(paint).strip().lower())
                if source is not None and context[source] is not None:
                    style_map[attr] = context[source]
        words = _transform_origin_words(
            style_map.get("transform-origin", tag.attrib.get("transform-origin"))
        )
        viewport = getattr(self, "pattern_viewport", None)
        if words and viewport:
            # The percentages need the viewport of the element, known here; em and ex
            # are left to apply_styles(), which knows its font size
            length = _em_length(viewport=viewport)
            try:
                style_map["transform-origin"] = " ".join(
                    str(length(word, axis)) if word.endswith("%") else word
                    for axis, word in enumerate(words)
                )
            except ValueError:
                pass  # apply_styles() ignores it
        declared_order = style_map.get("paint-order")
        if isinstance(declared_order, str) and not _is_valid_paint_order(
            declared_order
        ):
            del style_map["paint-order"]  # an invalid attribute
        return style_map

    def _custom_properties(self, tag: "Element") -> dict[str, Optional[str]]:
        """
        The CSS custom properties, such as --color, of an element and its ancestors,
        with their var() substituted where they are declared, as in CSS: None for one
        that is invalid, so that a var() of it takes its fallback.
        """
        cache = self._custom_properties_cache
        chain: list["Element"] = []
        ancestor: Optional["Element"] = tag
        while ancestor is not None and ancestor not in cache:
            chain.append(ancestor)
            ancestor = self._pattern_parents.get(ancestor)
        properties = cache[ancestor] if ancestor is not None else {}
        # from the outermost ancestor, so that the nearest declaration wins
        for element in reversed(chain):
            own = {
                key: value
                for key, value in self._style_map_for(element, False).items()
                if key.startswith("--")
            }
            if own:
                properties = {
                    **properties,
                    **_compute_custom_properties(own, properties),
                }
            cache[element] = properties
        return properties

    def _substitute_css_vars(self, tag: "Element", style_map: dict[str, Any]) -> None:
        """
        Replace the var() of the style of an element, or of its attributes, as in the
        fill="var(--fill-0, #171D25)" of Figma, with the value of the custom property,
        or else its fallback. A value left invalid, with neither, is inherited.
        """
        declared = {
            key: value
            for key, value in style_map.items()
            if isinstance(value, str) and "var(" in value.lower()
        }
        for key, value in tag.attrib.items():
            if key not in style_map and "var(" in value.lower():
                declared[key] = value
        if not declared:
            return
        properties = self._custom_properties(tag)
        for key, value in declared.items():
            if key.startswith("--"):
                continue
            substituted = _substitute_css_var(value, properties)
            if substituted is not None and _is_valid_value(key, substituted):
                style_map[key] = substituted
            elif key in _INITIAL_VALUES:
                # invalid when computed: a property that is not inherited takes its
                # initial value, not the one of an attribute of lower priority
                style_map[key] = _INITIAL_VALUES[key]
            elif key in svg_attr_map:
                # invalid when computed: not set, so inherited
                style_map[key] = "inherit"
            else:
                style_map.pop(key, None)

    @force_nodocument
    def _gradient_viewport(self, units: GradientUnits) -> tuple[float, float]:
        """
        The size that 100% is in the coordinates of a gradient: 1 for the bounding
        box of the shape, the size of the viewport for the user space.
        """
        if units == GradientUnits.OBJECT_BOUNDING_BOX:
            return 1.0, 1.0
        # FPDF.image() can override even an absolute width or height.
        # Resolve percentages against the same viewport as the shapes.
        return self.pattern_viewport

    @force_nodocument
    @staticmethod
    def _convert_gradient_coordinate(
        value: str, default: str = "0", percent_of: float = 1.0
    ) -> float:
        """
        Convert SVG gradient coordinate (percentage or number) to float.
        A percentage is a fraction of percent_of: 1 for an objectBoundingBox
        gradient, the size of the viewport for a userSpaceOnUse one.
        """
        if value is None or value == "":
            value = default

        value = value.strip()

        if value.endswith("%"):
            coordinate = float(value[:-1]) / 100.0 * percent_of
        else:
            try:
                coordinate = float(value)
            except ValueError:
                try:
                    coordinate = resolve_length(value)
                except ValueError:
                    coordinate = math.nan

        if not math.isfinite(coordinate):
            LOGGER.warning("Could not parse gradient coordinate '%s', using 0", value)
            return 0.0
        return coordinate

    @force_nodocument
    @staticmethod
    def _parse_gradient_stops(
        gradient_element: "Element",
        style_map_for: Optional[Callable[["Element"], dict[str, Any]]] = None,
        color_for: Optional[Callable[["Element"], Optional[str]]] = None,
    ) -> list[tuple[float, DeviceRGB | DeviceGray]]:
        """
        Parse <stop> children of a gradient element. With style_map_for, the styles
        of a stop come from the stylesheets and its style, with each var() replaced.
        With color_for, a stop-color of currentColor is the color of the stop.
        """
        stops: list[tuple[float, DeviceRGB | DeviceGray]] = []
        opacity_converter = clamp_float(0.0, 1.0)
        previous_offset = 0.0

        for stop_element in gradient_element:
            tag_name = without_ns(stop_element.tag)
            if tag_name != "stop":
                continue

            # The initial value of offset is 0
            # An offset that is not a number or a percentage is invalid, so it keeps
            # the initial value
            offset_match = _STOP_OFFSET_RE.fullmatch(
                stop_element.attrib.get("offset", "0").strip()
            )
            offset = 0.0
            if offset_match:
                offset = float(offset_match.group(1))
                if offset_match.group(2):
                    offset /= 100.0

            # an offset below that of the previous stop is that of the previous stop
            offset = max(previous_offset, min(1.0, offset))
            previous_offset = offset

            stop_color = None
            stop_opacity = 1.0

            style_dict = (
                style_map_for(stop_element)
                if style_map_for
                else _parse_style_attribute(stop_element.attrib.get("style", ""))
            )
            if "stop-opacity" in stop_element.attrib:
                try:
                    stop_opacity = opacity_converter(
                        stop_element.attrib.get("stop-opacity") or "1"
                    )
                except ValueError:
                    pass

            stop_color = style_dict.get("stop-color")
            stop_opacity_str = style_dict.get("stop-opacity")
            if stop_opacity_str:
                try:
                    stop_opacity = opacity_converter(stop_opacity_str)
                except ValueError:
                    LOGGER.warning("Invalid stop-opacity value: %s", stop_opacity_str)

            if stop_color is None:
                stop_color = stop_element.attrib.get("stop-color", "black")
            if _is_current_color(stop_color):
                stop_color = (color_for(stop_element) if color_for else None) or "black"

            try:
                color_obj = svgcolor(_light_color(stop_color))

                color_alpha = color_obj.a if color_obj.a is not None else 1.0
                effective_opacity = color_alpha * stop_opacity
                if effective_opacity < 1.0:
                    if isinstance(color_obj, DeviceRGB):
                        color_obj = DeviceRGB(
                            color_obj.r, color_obj.g, color_obj.b, effective_opacity
                        )
                    if isinstance(color_obj, DeviceGray):
                        color_obj = DeviceGray(color_obj.g, effective_opacity)
                stops.append((offset, color_obj))

            except (ValueError, KeyError) as e:
                LOGGER.warning("Could not parse stop color '%s': %s", stop_color, e)
                continue

        # stops with the same offset make a hard edge, instead of the last one winning
        return cast(
            list[tuple[float, DeviceRGB | DeviceGray]],
            list(merge_near_duplicates(stops)),
        )

    @force_nodocument
    def _inherited_color(self, element: "Element") -> Optional[str]:
        """The color property of an element, or of its nearest ancestor that sets one."""
        node: Optional["Element"] = element
        while node is not None:
            # the declaration that wins, as an inline one wins over an attribute; the
            # parent is asked only when that declaration is inherit or currentColor
            color = _get_attr_or_style(node, "color", self._style_map_for(node))
            if color is not None and color.strip().lower() not in (
                "currentcolor",
                "inherit",
            ):
                return color
            node = self._pattern_parents.get(node)
        return None

    @force_nodocument
    @staticmethod
    def _extract_gradient_id(url_value: Optional[str]) -> Optional[str]:
        """Extract gradient ID from url(#id) format."""
        if not url_value or not isinstance(url_value, str):
            return None
        match = re.search(r'url\(\s*["\']?\s*#([^)"\'\s]+)', url_value)
        if match:
            return "#" + match.group(1)
        return None

    @force_nodocument
    def _gradient_inheritance(
        self, grad_element: "Element"
    ) -> tuple[dict[str, str], Optional["Element"]]:
        """
        The attributes of a gradient, with those it inherits through href, and the
        gradient whose <stop> elements it uses: its own if it has any, else those of
        the gradient it references, as Inkscape writes them.

        Each gradient is resolved once and cached, so long reference chains stay
        linear. In a reference cycle, each gradient follows the cycle from itself,
        so that the result does not depend on the order of the definitions.
        """

        def inherit(
            element: "Element", inherited: tuple[dict[str, str], Optional["Element"]]
        ) -> tuple[dict[str, str], Optional["Element"]]:
            has_stops = any(without_ns(child.tag) == "stop" for child in element)
            return (
                {**inherited[0], **element.attrib},
                element if has_stops else inherited[1],
            )

        path: list["Element"] = []
        seen: set["Element"] = set()
        element: Optional["Element"] = grad_element
        while (
            element is not None
            and element not in self._gradient_cache
            and element not in seen
        ):
            seen.add(element)
            path.append(element)
            href = element.attrib.get(
                "href", element.attrib.get("{http://www.w3.org/1999/xlink}href")
            )
            element = self._gradient_elements.get(href) if href else None
        if element is not None and element in seen:
            # the walk came back to a gradient of the path: path[start:] is a cycle.
            # Going round it backwards twice, each member gets the nearest attribute
            # and <stop> elements that follow it, all the way round.
            start = path.index(element)
            cycle, path = path[start:], path[:start]
            inherited: tuple[dict[str, str], Optional["Element"]] = ({}, None)
            for member in reversed(cycle * 2):
                inherited = inherit(member, inherited)
                self._gradient_cache[member] = inherited
        else:
            inherited = (
                self._gradient_cache[element]
                if element is not None and element in self._gradient_cache
                else ({}, None)
            )
        for element in reversed(path):
            inherited = inherit(element, inherited)
            self._gradient_cache[element] = inherited
        return self._gradient_cache[grad_element]

    @force_nodocument
    def _parse_linear_gradient(self, grad_element: "Element") -> None:
        """Parse a <linearGradient> element and store it in gradient_definitions."""
        grad_id: Optional[str] = grad_element.attrib.get("id")
        if not grad_id:
            LOGGER.warning("Found <linearGradient> without id attribute, skipping")
            return

        if not grad_id.startswith("#"):
            grad_id = "#" + grad_id

        attrs, stops_element = self._gradient_inheritance(grad_element)
        x1 = attrs.get("x1", "0%")
        y1 = attrs.get("y1", "0%")
        x2 = attrs.get("x2", "100%")
        y2 = attrs.get("y2", "0%")

        units_str = attrs.get("gradientUnits", "objectBoundingBox")
        if units_str == "userSpaceOnUse":
            units = GradientUnits.USER_SPACE_ON_USE
        else:
            units = GradientUnits.OBJECT_BOUNDING_BOX
        width, height = self._gradient_viewport(units)

        x1_val = self._convert_gradient_coordinate(x1, "0", width)
        y1_val = self._convert_gradient_coordinate(y1, "0", height)
        x2_val = self._convert_gradient_coordinate(x2, "1", width)
        y2_val = self._convert_gradient_coordinate(y2, "0", height)

        spread_str = attrs.get("spreadMethod", "pad")
        try:
            spread_method = GradientSpreadMethod.coerce(spread_str)
        except (ValueError, AttributeError):
            spread_method = GradientSpreadMethod.PAD
            LOGGER.warning("Invalid spreadMethod '%s', using PAD", spread_str)

        transform = None
        transform_str = attrs.get("gradientTransform")
        if transform_str:
            try:
                transform = convert_transforms(transform_str)
            except (ValueError, AttributeError, TypeError) as e:
                LOGGER.warning("Could not parse gradientTransform: %s", e)

        stops = (
            self._parse_gradient_stops(
                stops_element, self._style_map_for, self._inherited_color
            )
            if stops_element is not None
            else []
        )

        if not stops:
            LOGGER.warning("Linear gradient '%s' has no valid stops, skipping", grad_id)
            return
        if (x1_val, y1_val) == (x2_val, y2_val):
            # the area is painted with the color of the last stop
            stops = stops[-1:]

        gradient = shape_linear_gradient(
            x1=x1_val,
            y1=y1_val,
            x2=x2_val,
            y2=y2_val,
            stops=stops,
            spread_method=spread_method,
        )

        gradient_paint = GradientPaint(
            gradient=gradient,
            units=units,
            gradient_transform=transform or Transform.identity(),
            spread_method=spread_method,
        )

        self.gradient_definitions[grad_id] = gradient_paint

        LOGGER.debug("Parsed linear gradient '%s' with %d stops", grad_id, len(stops))

    @force_nodocument
    def _parse_radial_gradient(self, grad_element: "Element") -> None:
        """Parse a <radialGradient> element and store it in gradient_definitions."""
        grad_id = grad_element.attrib.get("id")
        if not grad_id:
            LOGGER.warning("Found <radialGradient> without id attribute, skipping")
            return

        if not grad_id.startswith("#"):
            grad_id = "#" + grad_id

        attrs, stops_element = self._gradient_inheritance(grad_element)
        cx = attrs.get("cx", "50%")
        cy = attrs.get("cy", "50%")
        r = attrs.get("r", "50%")
        fx = attrs.get("fx", cx)
        fy = attrs.get("fy", cy)
        fr = attrs.get("fr", "0%")

        units_str = attrs.get("gradientUnits", "objectBoundingBox")
        units = (
            GradientUnits.USER_SPACE_ON_USE
            if units_str == "userSpaceOnUse"
            else GradientUnits.OBJECT_BOUNDING_BOX
        )
        width, height = self._gradient_viewport(units)
        # the percentage of a length that is neither horizontal nor vertical
        diagonal = math.sqrt((width * width + height * height) / 2)

        cx_val = self._convert_gradient_coordinate(cx, "0.5", width)
        cy_val = self._convert_gradient_coordinate(cy, "0.5", height)
        r_val = self._convert_gradient_coordinate(r, "0.5", diagonal)
        fx_val = self._convert_gradient_coordinate(fx, str(cx_val), width)
        fy_val = self._convert_gradient_coordinate(fy, str(cy_val), height)
        fr_val = self._convert_gradient_coordinate(fr, "0", diagonal)

        if r_val < 0:
            LOGGER.warning(
                "Radial gradient '%s' has invalid radius %s, skipping", grad_id, r_val
            )
            return

        spread_str = attrs.get("spreadMethod", "pad")
        try:
            spread_method = GradientSpreadMethod.coerce(spread_str)
        except (ValueError, AttributeError):
            spread_method = GradientSpreadMethod.PAD

        transform = None
        transform_str = attrs.get("gradientTransform")
        if transform_str:
            try:
                transform = convert_transforms(transform_str)
            except (ValueError, AttributeError, TypeError) as e:
                LOGGER.warning("Could not parse gradientTransform: %s", e)

        stops = (
            self._parse_gradient_stops(
                stops_element, self._style_map_for, self._inherited_color
            )
            if stops_element is not None
            else []
        )
        if not stops:
            LOGGER.warning("Radial gradient '%s' has no valid stops, skipping", grad_id)
            return
        if r_val == 0:
            # the area is painted with the color of the last stop
            stops = stops[-1:]
            r_val = 1.0
            # the focal circle goes too, or the replacement may not cover the shape
            fx_val, fy_val, fr_val = cx_val, cy_val, 0.0

        gradient = shape_radial_gradient(
            cx=cx_val,
            cy=cy_val,
            r=r_val,
            stops=stops,
            fx=fx_val,
            fy=fy_val,
            fr=fr_val,
            spread_method=spread_method,
        )

        gradient_paint = GradientPaint(
            gradient=gradient,
            units=units,
            gradient_transform=transform or Transform.identity(),
            spread_method=spread_method,
        )

        self.gradient_definitions[grad_id] = gradient_paint
        LOGGER.debug("Parsed radial gradient '%s' with %d stops", grad_id, len(stops))

    def _resolve_pattern_element(
        self, pattern_id: str, visited: tuple[str, ...] = ()
    ) -> Optional["Element"]:
        if pattern_id in visited:
            raise ValueError("Cyclic SVG pattern reference")
        max_depth = self.svg_limits.max_use_depth
        if max_depth is not None and len(visited) >= max_depth:
            raise FPDFSvgLimitExceeded("SVG pattern reference exceeds max_use_depth")
        element = self._pattern_elements.get(pattern_id)
        if element is None:
            return None
        resolved = deepcopy(element)
        self._pattern_attributes[resolved] = element.attrib
        href = element.attrib.get(
            "href", element.attrib.get("{http://www.w3.org/1999/xlink}href")
        )
        if href:
            if not href.startswith("#"):
                LOGGER.warning("Ignoring external SVG pattern reference: %s", href)
                return None
            template = self._resolve_pattern_element(href, visited + (pattern_id,))
            if template is None:
                return None
            for attr in (
                "x",
                "y",
                "width",
                "height",
                "patternUnits",
                "patternContentUnits",
                "patternTransform",
                "viewBox",
                "preserveAspectRatio",
            ):
                if attr not in resolved.attrib and attr in template.attrib:
                    resolved.attrib[attr] = template.attrib[attr]
            graphics = [
                child
                for child in resolved
                if child.tag not in xmlns_lookup("svg", "title", "desc", "metadata")
            ]
            if not graphics:
                for child in list(resolved):
                    resolved.remove(child)
                resolved.extend(deepcopy(list(template)))
        # The copy keeps the pattern's position in the document. Index its children
        # after resolving href so inherited content sees its siblings in the tile.
        self._pattern_parents[resolved] = self._pattern_parents.get(element)
        self._previous_siblings[resolved] = self._previous_siblings.get(element)
        self._index_selector_children(resolved)
        return resolved

    def _get_pattern_paint(self, pattern_id: str) -> Optional[SVGPatternPaint]:
        if pattern_id in self.pattern_definitions:
            return deepcopy(self.pattern_definitions[pattern_id])
        if pattern_id in self._patterns_in_progress:
            raise ValueError("Cyclic SVG pattern paint reference")
        element = self._resolve_pattern_element(pattern_id)
        if element is None:
            return None
        self._patterns_in_progress.add(pattern_id)
        try:
            group = GraphicsContext()
            # SVG paint-server contents inherit from their own ancestors, never
            # from the referencing shape's fill or stroke.
            group.style.fill_color = DeviceRGB(0, 0, 0)
            group.style.stroke_color = None
            group.style.stroke_width = None
            group.style.auto_close = False
            # Inherit paint/font properties from the definition's real ancestors.
            # Ancestor transforms and opacity do not belong to the tile contents.
            ancestors: list["Element"] = []
            parent = self._pattern_parents.get(self._pattern_elements[pattern_id])
            while parent is not None:
                ancestors.append(parent)
                parent = self._pattern_parents.get(parent)
            inherited: dict[str, Any] = {}
            font_keys = (
                "font-family",
                "font-size",
                "font-style",
                "font-weight",
                "letter-spacing",
                "text-anchor",
                "white-space",
            )
            for ancestor in reversed(ancestors):
                styles = self._style_map_for(ancestor)
                parent_style = dict(inherited)
                for attr in (*svg_attr_map, *font_keys, "color"):
                    value = _get_attr_or_style(ancestor, attr, styles)
                    if value is not None:
                        inherited[attr] = value
                _resolve_relative_font_size(inherited, parent_style)
                _resolve_relative_letter_spacing(inherited, parent_style)
                _resolve_inherited_baseline(inherited, parent_style)
                _resolve_relative_stroke_width(inherited)
                _resolve_inherited_color(inherited, parent_style)
                _resolve_inherited_paint_order(inherited, parent_style)
            if "stroke-width" in inherited:
                inherited[_INHERITED_STROKE_WIDTH] = inherited["stroke-width"]
            empty = copy(element)
            empty.attrib = {}
            apply_styles(group, empty, inherited)
            self._apply_gradient_paint(
                group,
                empty,
                inherited,
                current_color=_current_color(inherited, None),
            )
            self.build_group(
                element,
                group,
                {
                    key: value
                    for key, value in inherited.items()
                    if key in (*font_keys, "color", _INHERITED_STROKE_WIDTH)
                    or (
                        key in ("fill", "stroke")
                        and self._extract_gradient_id(value) in self._pattern_elements
                    )
                },
            )
            paint = SVGPatternPaint(
                group,
                dict(element.attrib),
                self,
                self._record_resolved_elements,
                self._record_reused_segments,
            )
            self.pattern_definitions[pattern_id] = paint
            return deepcopy(paint)
        finally:
            self._patterns_in_progress.remove(pattern_id)

    @force_nodocument
    def _gradient_definition(self, grad_id: str) -> bool:
        """
        Whether a url() references a gradient. Like a <pattern>, a gradient can be
        anywhere in the document, as Mermaid writes one in each link of a Sankey
        diagram: one that is not a child of a <defs> is parsed when it is first
        referenced.
        """
        if grad_id not in self.gradient_definitions and (
            grad_id not in self._looked_up_gradients
        ):
            self._looked_up_gradients.add(grad_id)
            element = self._gradient_elements.get(grad_id)
            if element is not None:
                if element.tag in xmlns_lookup("svg", "linearGradient"):
                    self._parse_linear_gradient(element)
                else:
                    self._parse_radial_gradient(element)
        return grad_id in self.gradient_definitions

    def _apply_gradient_paint(
        self,
        stylable: PaintedPath | GraphicsContext,
        svg_element: "Element",
        style_map: Optional[dict[str, Any]] = None,
        current_color: Optional[str] = None,
    ) -> None:
        """Apply gradient paint to fill or stroke if a url(#gradientId) reference is found."""
        fill_value = _get_attr_or_style(svg_element, "fill", style_map)
        if fill_value:
            grad_id = self._extract_gradient_id(fill_value)
            if grad_id and self._gradient_definition(grad_id):
                stylable.style.fill_color = _clone_gradient_paint(
                    self.gradient_definitions[grad_id]
                )
                LOGGER.debug("Applied gradient %s to fill", grad_id)

        stroke_value = _get_attr_or_style(svg_element, "stroke", style_map)
        if stroke_value:
            grad_id = self._extract_gradient_id(stroke_value)
            if grad_id and self._gradient_definition(grad_id):
                stylable.style.stroke_color = _clone_gradient_paint(
                    self.gradient_definitions[grad_id]
                )
                LOGGER.debug("Applied gradient %s to stroke", grad_id)

        for attr in ("fill", "stroke"):
            value = _get_attr_or_style(svg_element, attr, style_map)
            pattern_id = self._extract_gradient_id(value) if value else None
            if pattern_id is not None and pattern_id in self._pattern_elements:
                if isinstance(stylable, GraphicsContext):
                    # A group's bounding box must never size an inherited tile.
                    # The referring shapes resolve the paint individually.
                    setattr(stylable.style, attr + "_color", GraphicsStyle.INHERIT)
                else:
                    paint = self._get_pattern_paint(pattern_id)
                    setattr(stylable.style, attr + "_color", paint)
            elif value and (
                pattern_id is None or pattern_id not in self._gradient_elements
            ):
                # the paint server does not exist: the fallback paint, as in
                # fill="url(#missing) blue", is used instead
                fallback = _url_paint_fallback(value)
                if fallback and _is_current_color(fallback) and current_color:
                    fallback = current_color
                if fallback:
                    setattr(stylable.style, attr + "_color", svg_paint(fallback))

    def _apply_inherited_pattern(
        self, path: PaintedPath, element: "Element", inherited: dict[str, Any]
    ) -> None:
        """Bind inherited pattern URLs at the actual painted shape, not its group."""
        local_style = self._style_map_for(element)
        for attr in ("fill", "stroke"):
            local_value = _own_paint(element, attr, local_style)
            if local_value not in (None, "inherit"):
                continue
            value = inherited.get(attr)
            pattern_id = self._extract_gradient_id(value) if value else None
            if pattern_id in self._pattern_elements and pattern_id is not None:
                setattr(
                    path.style, attr + "_color", self._get_pattern_paint(pattern_id)
                )

    @force_nodocument
    def extract_shape_info(self, root_tag: "Element") -> None:
        """Collect shape info from the given SVG."""

        width_str = root_tag.get("width")
        height_str = root_tag.get("height")
        # width="auto", as Figma writes it, sizes the image like no width at all
        if width_str is not None and width_str.strip().lower() == "auto":
            width_str = None
        if height_str is not None and height_str.strip().lower() == "auto":
            height_str = None
        viewbox = root_tag.get("viewBox")
        # we don't fully support this, just check for its existence
        preserve_ar = root_tag.get("preserveAspectRatio", True)
        if preserve_ar == "none":
            self.preserve_ar = None
        else:
            self.preserve_ar = True

        self.width = None
        if width_str is not None:
            width_str = width_str.strip()
            if width_str.endswith("%"):
                self.width = Percent(width_str[:-1])
            else:
                self.width = _resolve_root_length(width_str, root_tag)

        self.height = None
        if height_str is not None:
            height_str = height_str.strip()
            if height_str.endswith("%"):
                self.height = Percent(height_str[:-1])
            else:
                self.height = _resolve_root_length(height_str, root_tag)

        if viewbox is None:
            self.viewbox = None
        else:
            vx, vy, vw, vh = parse_viewbox(viewbox)
            self.viewbox = [vx, vy, vw, vh]

    @force_nodocument
    def convert_graphics(self, root_tag: "Element") -> None:
        """Convert the graphics contained in the SVG into the PDF representation."""
        base_group = GraphicsContext()
        base_group.style.stroke_width = None
        base_group.style.auto_close = False
        base_group.style.stroke_cap_style = StrokeCapStyle.BUTT

        # A clip-path may reference a <clipPath> that comes after it, in or
        # outside <defs>, so they are all built first.
        for element in root_tag.iter():
            if element.tag in xmlns_lookup("svg", "clipPath"):
                self.build_clip_path_tag(element)

        if self._is_display_none(root_tag):
            # Nothing is drawn, but the ids are built as for a hidden group.
            self.build_group(root_tag, GraphicsContext())
        else:
            self.build_group(root_tag, base_group)

        self.base_group = base_group
        # the transform of the <svg> itself, which the viewport transforms keep
        self._root_transform: Optional[Transform] = base_group.transform

    def transform_to_page_viewport(
        self, pdf: "FPDF", align_viewbox: bool = True
    ) -> tuple[float, float, GraphicsContext]:
        """
        Size the converted SVG paths to the page viewport.

        The SVG document size can be specified relative to the rendering viewport
        (e.g. width=50%). If the converted SVG sizes are relative units, then this
        computes the appropriate scale transform to size the SVG to the correct
        dimensions for a page in the current PDF document.

        If the SVG document size is specified in absolute units, then it is not scaled.

        Args:
            pdf (fpdf.fpdf.FPDF): the pdf to use the page size of.
            align_viewbox (bool): if True, mimic some of the SVG alignment rules if the
                viewbox aspect ratio does not match that of the viewport.

        Returns:
            The same thing as `SVGObject.transform_to_rect_viewport`.
        """

        return self.transform_to_rect_viewport(pdf.k, pdf.epw, pdf.eph, align_viewbox)

    def transform_to_rect_viewport(
        self,
        scale: float,
        width: float | Percent,
        height: float | Percent,
        align_viewbox: bool = True,
        ignore_svg_top_attrs: bool = False,
        points_per_unit: float = 1,
    ) -> tuple[float, float, GraphicsContext]:
        """
        Size the converted SVG paths to an arbitrarily sized viewport.

        The SVG document size can be specified relative to the rendering viewport
        (e.g. width=50%). If the converted SVG sizes are relative units, then this
        computes the appropriate scale transform to size the SVG to the correct
        dimensions for a page in the current PDF document.

        Args:
            scale (Number): the scale factor from document units to PDF points.
            width (Number): the width of the viewport to scale to in document units.
            height (Number): the height of the viewport to scale to in document units.
            align_viewbox (bool): if True, mimic some of the SVG alignment rules if the
                viewbox aspect ratio does not match that of the viewport.
            ignore_svg_top_attrs (bool): ignore <svg> top attributes like "width", "height"
                or "preserveAspectRatio" when figuring the image dimensions.
                Require width & height to be provided as parameters.
            points_per_unit (Number): the PDF points in a unit of the result, when the
                viewport is given in document units with a `scale` of 1. The lengths
                in the transform of the <svg> are converted with it.

        Returns:
            A tuple of (width, height, `fpdf.drawing.GraphicsContext`), where width and
            height are the resolved width and height (they may be 0. If 0, the returned
            `fpdf.drawing.GraphicsContext` will be empty). The
            `fpdf.drawing.GraphicsContext` contains all of the paths that were
            converted from the SVG, scaled to the given viewport size.
        """
        vp_width: float
        vp_height: float

        if ignore_svg_top_attrs:
            # width/height may be Percent when passed from FPDF.image; resolve to float
            if isinstance(width, Percent):
                vp_width = float(width)
            else:
                vp_width = float(width)
        elif isinstance(self.width, Percent):
            if not width:
                raise ValueError(
                    'SVG "width" is a percentage, hence a viewport width is required'
                )
            # a percentage of the viewport, in the units of the SVG: the viewport is in
            # the units of the document, which are `scale` points
            vp_width = self.width * width * scale / 100
        elif self.width is None and not self.viewbox:
            # the viewport of the page, in the units of the SVG, as for a percentage
            vp_width = width * scale
        else:
            vp_width = self.width if self.width is not None else width

        if ignore_svg_top_attrs:
            if isinstance(height, Percent):
                vp_height = float(height)
            else:
                vp_height = float(height)
        elif isinstance(self.height, Percent):
            if not height:
                raise ValueError(
                    'SVG "height" is a percentage, hence a viewport height is required'
                )
            vp_height = self.height * height * scale / 100
        elif self.height is None and not self.viewbox:
            vp_height = height * scale
        else:
            vp_height = self.height if self.height is not None else height

        if vp_width == 0 or vp_height == 0:
            context = GraphicsContext()
            context.transform = Transform.identity()
            return 0, 0, context

        transform = Transform.identity()

        if not self.viewbox and self.pattern_viewport != (vp_width, vp_height):
            self._convert_svg((float(vp_width), float(vp_height)))

        if self.viewbox:
            vx, vy, vw, vh = self.viewbox

            if (vw == 0) or (vh == 0):
                context = GraphicsContext()
                context.transform = Transform.identity()
                return 0, 0, context

            w_ratio = vp_width / vw
            h_ratio = vp_height / vh

            if not ignore_svg_top_attrs and self.preserve_ar and (w_ratio != h_ratio):
                w_ratio = h_ratio = min(w_ratio, h_ratio)

            transform = Transform.translation(x=-vx, y=-vy) @ Transform.scaling(
                x=w_ratio, y=h_ratio
            )

            if align_viewbox:
                transform = transform @ Transform.translation(
                    x=vp_width / 2 - (vw / 2) * w_ratio,
                    y=vp_height / 2 - (vh / 2) * h_ratio,
                )

        # the transform of the <svg> applies outside of its viewBox
        if self._root_transform is not None:
            root = self._root_transform
            transform = transform @ Transform(
                root.a,
                root.b,
                root.c,
                root.d,
                root.e / points_per_unit,
                root.f / points_per_unit,
            )

        if scale != 1:
            # the transforms above are in user units, the unit of the document is last
            transform = transform @ Transform.scaling(1 / scale)

        self.pattern_viewport = (
            (self.viewbox[2], self.viewbox[3])
            if self.viewbox
            else (float(vp_width), float(vp_height))
        )
        self.base_group.transform = transform

        return vp_width / scale, vp_height / scale, self.base_group

    def draw_to_page(
        self,
        pdf: "FPDF",
        x: Optional[float] = None,
        y: Optional[float] = None,
        debug_stream: Optional[bool] = None,
    ) -> None:
        """
        Directly draw the converted SVG to the given PDF's current page.

        The page viewport is used for sizing the SVG.

        Args:
            pdf (fpdf.fpdf.FPDF): the document to which the converted SVG is rendered.
            x (Number): abscissa of the converted SVG's top-left corner.
            y (Number): ordinate of the converted SVG's top-left corner.
            debug_stream (io.TextIO): *DEPRECATED* the stream to which rendering debug info will be
                written.
        """
        previous_image_cache = self.image_cache
        previous_resource_access_policy = self.resource_access_policy
        self.image_cache = pdf.image_cache  # Needed to render images
        self.resource_access_policy = pdf.resource_access_policy
        try:
            _, _, path = self.transform_to_page_viewport(pdf)

            old_x, old_y = pdf.x, pdf.y
            try:
                if x is not None and y is not None:
                    pdf.set_xy(0, 0)
                    assert path.transform is not None
                    path.transform = path.transform @ Transform.translation(x, y)

                apply_svg_transform_to_user_space_gradients(path)
                pdf.draw_path(path, debug_stream)

            finally:
                pdf.set_xy(old_x, old_y)
        finally:
            self.image_cache = previous_image_cache
            self.resource_access_policy = previous_resource_access_policy

    # defs paths are not drawn immediately but are added to xrefs and can be referenced
    # later to be drawn.
    @force_nodocument
    def handle_defs(self, defs: "Element") -> None:
        """Produce lookups for groups and paths inside the <defs> tag"""
        for child in defs:
            if child.tag in xmlns_lookup("svg", "defs"):
                self.handle_defs(child)
            elif child.tag in xmlns_lookup("svg", "g"):
                self.build_group(child, None, self._ancestors_font_style(child))
            elif child.tag in xmlns_lookup("svg", "switch"):
                self.build_switch(child, self._ancestors_font_style(child))
            elif child.tag in xmlns_lookup("svg", "symbol"):
                self.build_symbol(child, self._ancestors_font_style(child))
            elif child.tag in xmlns_lookup("svg", "a"):
                # <a> tags aren't supported but we need to recurse into them to
                # render nested elements.
                LOGGER.warning(
                    "Ignoring unsupported SVG tag: <a> (contributions are welcome to add support for it)",
                )
                self.build_group(child, None, self._ancestors_font_style(child))
            elif child.tag in xmlns_lookup("svg", "path"):
                self._apply_paint_order(self.build_path(child), child, None)
                self._hide_reference_if_hidden(child)
            elif child.tag in xmlns_lookup("svg", "image"):
                self.build_image(child)
                self._hide_reference_if_hidden(child)
            elif child.tag in shape_tags:
                self._apply_paint_order(
                    self.build_shape(child, self._ancestors_font_style(child)),
                    child,
                    None,
                )
                self._hide_reference_if_hidden(child)
            elif child.tag in xmlns_lookup("svg", "use"):
                self.build_xref(child)
            elif child.tag in xmlns_lookup("svg", "linearGradient"):
                self._parse_linear_gradient(child)
            elif child.tag in xmlns_lookup("svg", "radialGradient"):
                self._parse_radial_gradient(child)
            elif child.tag in xmlns_lookup("svg", "pattern"):
                # Definitions are resolved lazily, including forward references.
                continue
            elif child.tag in xmlns_lookup("svg", "clipPath"):
                # Already built in convert_graphics()
                continue
            elif child.tag in xmlns_lookup("svg", "style"):
                # Styles handled globally during parsing
                continue
            else:
                LOGGER.warning(
                    "Ignoring unsupported SVG tag: <%s> (contributions are welcome to add support for it)",
                    without_ns(child.tag),
                )

    @force_nodocument
    def build_symbol(
        self, symbol: "Element", inherited_style: Optional[dict[str, Any]] = None
    ) -> GraphicsContext:
        """Parse <symbol> as reusable content, not rendered directly."""
        viewbox = symbol.attrib.get("viewBox")
        parsed_viewbox = parse_viewbox(viewbox) if viewbox else None
        outer_viewport = self.pattern_viewport
        if parsed_viewbox and parsed_viewbox[2] > 0 and parsed_viewbox[3] > 0:
            # the percentages of its shapes are of its viewBox, not of the one of the
            # <svg>
            self.pattern_viewport = (parsed_viewbox[2], parsed_viewbox[3])
        try:
            group = self.build_group(symbol, None, inherited_style)
        finally:
            self.pattern_viewport = outer_viewport
        if parsed_viewbox:
            vx, vy, vw, vh = parsed_viewbox
            if vw == 0 or vh == 0:
                group = GraphicsContext()
            else:
                group.transform = Transform.translation(
                    x=-vx, y=-vy
                ) @ Transform.scaling(x=1 / vw, y=1 / vh)
            symbol_id = symbol.attrib.get("id")
            if symbol_id:
                symbol_key = (
                    "#" + symbol_id if not symbol_id.startswith("#") else symbol_id
                )
                self.symbol_info[symbol_key] = SymbolInfo(
                    viewbox=(vx, vy, vw, vh),
                    width=resolve_optional_length(symbol.attrib.get("width")),
                    height=resolve_optional_length(symbol.attrib.get("height")),
                    preserve_aspect_ratio=symbol.attrib.get(
                        "preserveAspectRatio", "xMidYMid meet"
                    ),
                    overflow=(
                        _get_attr_or_style(
                            symbol, "overflow", self._style_map_for(symbol)
                        )
                        or "hidden"
                    )
                    .strip()
                    .lower(),
                )
        return group

    @force_nodocument
    def build_xref(
        self, xref: "Element", inherited_style: Optional[dict[str, Any]] = None
    ) -> GraphicsContext:
        """Resolve a cross-reference to an already-seen SVG element by ID."""
        style_map = self._style_map_for(xref)
        pdf_group = GraphicsContext()
        apply_styles(
            pdf_group,
            xref,
            _with_inherited_stroke_width(
                _with_inherited_current_color(style_map, xref, inherited_style),
                xref,
                inherited_style,
            ),
            current_color=_current_color(style_map, inherited_style),
            font_size=self._shape_font_size(style_map, inherited_style),
        )
        # the stroke-width that what the <use> draws inherits from it
        width_style = dict(inherited_style or {})
        _carry_stroke_width(xref, style_map, pdf_group, width_style, inherited_style)
        use_width = width_style.get(_INHERITED_STROKE_WIDTH)

        for candidate in xmlns_lookup("xlink", "href", "id"):
            try:
                ref = xref.attrib[candidate]
                break
            except KeyError:
                pass
        else:
            raise ValueError(f"use {xref} doesn't contain known xref attribute")

        if ref not in self.cross_references and ref in self._elements_by_id:
            # A <use> can reference an element defined after it, as in browsers:
            # build that element now, apart from its ancestors, as for <defs>
            self._build_group_child(GraphicsContext(), self._elements_by_id[ref], {})
        try:
            referenced = self.cross_references[ref]
            referenced_cost, segments = self._cross_reference_costs[ref]
        except KeyError:
            # Browsers draw nothing for it, and the rest of the image
            LOGGER.warning("Ignoring <use> of nonexistent ref id %s", ref)
            self.update_xref(xref.attrib.get("id"), pdf_group)
            return pdf_group
        element = self._elements_by_id.get(ref)
        if element is not None and ref not in self._reference_display_none:
            # Removing the original ancestors can either hide or reveal the copy.
            with self._in_shadow_tree(element):
                self._reference_display_none[ref] = self._is_display_none(element)
        if self._reference_display_none.get(ref):
            # a <use> of this <use> draws nothing either
            self.update_xref(xref.attrib.get("id"), pdf_group)
            return pdf_group
        self._record_resolved_elements(1)
        use_style = {**(inherited_style or {}), **style_map}
        _resolve_inherited_baseline(use_style, inherited_style)
        use_baseline = use_style.get("dominant-baseline")
        use_paint_order = _get_attr_or_style(xref, "paint-order", style_map)
        if use_paint_order is not None and not _is_valid_paint_order(use_paint_order):
            use_paint_order = None
        if use_paint_order is None or use_paint_order.lower() in ("inherit", "unset"):
            use_paint_order = (inherited_style or {}).get("paint-order")
        if use_paint_order is None and element is not None:
            if self._ancestor_sets_paint_order(element):
                use_paint_order = "normal"
        uses_context_paint = element is not None and self._uses_context_paint(element)
        # the referenced content inherits the visibility of the <use>, and draws
        # whatever it declares itself
        use_hidden = _is_hidden_visibility(
            style_map.get("visibility", (inherited_style or {}).get("visibility"))
        )
        # what takes its width or visibility from the <use> is built again
        takes_use_width = (
            element is not None and use_width is not None and self._sets_stroke(element)
        )
        needs_rebuild = element is not None and (
            use_hidden
            or takes_use_width
            or use_paint_order is not None
            or self._shadow_tree_differs(element)
            or self._needs_other_viewport(element)
        )
        rebuild_for_style = element is not None and (
            uses_context_paint
            or needs_rebuild
            or self._has_em_lengths(element)
            or self._is_hidden_by_ancestors(element)
        )
        takes_baseline = (
            element is not None and use_baseline is not None and self._has_text(element)
        )
        if element is not None and (rebuild_for_style or takes_baseline):
            # Referenced shapes inherit font size, stroke width and paint order
            # from the <use>. Text also inherits its dominant baseline.
            _resolve_relative_font_size(use_style, inherited_style)
            if rebuild_for_style:
                font_style = {}
                if "font-size" in use_style:
                    font_style["font-size"] = use_style["font-size"]
                elif not (uses_context_paint or self._has_em_lengths(element)):
                    font_style = self._ancestors_font_style(element)
            else:
                # A baseline-only rebuild must keep the original text layout.
                font_style = self._defined_text_style(element)
            if use_baseline is not None:
                font_style["dominant-baseline"] = use_baseline
            if use_paint_order is not None:
                font_style["paint-order"] = use_paint_order
            if use_width is not None:
                font_style[_INHERITED_STROKE_WIDTH] = use_width
            if use_hidden:
                font_style["visibility"] = "hidden"
            # and a currentColor of the copy is the color that the <use> gives it
            color = _current_color(style_map, inherited_style)
            if color is not None:
                font_style["color"] = color
            context = (
                self._context_paints_of_use(xref, style_map, inherited_style)
                if uses_context_paint
                else None
            )
            with self._in_shadow_tree(element):
                referenced = self._rebuild_for_use(ref, element, font_style, context)
                if self._is_hidden(element, font_style):
                    referenced = GraphicsContext()
        else:
            # Rebuilds account for their own elements and paths as they are
            # constructed. Only a copy has the cached definition's exact cost.
            self._record_resolved_elements(referenced_cost)
            self._record_reused_segments(segments)
            referenced = deepcopy(referenced)
        pattern_paints: dict[str, Optional[SVGPatternPaint | GradientPaint]] = {}
        for attr in ("fill", "stroke"):
            own_value = _own_paint(xref, attr, style_map)
            value = own_value
            if value in (None, "inherit"):
                value = (inherited_style or {}).get(attr)
            pattern_id = self._extract_gradient_id(value) if value else None
            if pattern_id in self._pattern_elements:
                pattern_paints[attr + "_color"] = self._get_pattern_paint(pattern_id)
            elif own_value not in (None, "inherit"):
                # a gradient set on the <use> is the paint of each shape it draws,
                # sized by the bounds of the shape
                gradient_id = self._extract_gradient_id(own_value)
                if gradient_id and self._gradient_definition(gradient_id):
                    pattern_paints[attr + "_color"] = self.gradient_definitions[
                        gradient_id
                    ]
        if pattern_paints and isinstance(referenced, (GraphicsContext, PaintedPath)):
            self._bind_reference_patterns(referenced, pattern_paints)

        placement_transform = None
        if "x" in xref.attrib or "y" in xref.attrib:
            # Quoting the SVG spec - 5.6.2. Layout of re-used graphics:
            # > The x and y properties define an additional transformation translate(x,y)
            # percentages are of the viewport, and em and ex of the font size of
            # the <use>, as for shapes
            length = _em_length(
                self._shape_font_size(style_map, inherited_style),
                self.pattern_viewport,
            )
            x = length(xref.attrib.get("x", "0"), 0)
            y = length(xref.attrib.get("y", "0"), 1)
            placement_transform = Transform.translation(x=x, y=y)
        symbol_info = self.symbol_info.get(ref)
        if symbol_info:
            _, _, vw, vh = symbol_info.viewbox
            # without a size on the <use> or on the <symbol>, the symbol takes 100% of
            # the viewport
            length = _em_length(viewport=self.pattern_viewport)

            def size(attribute: str, declared: Optional[float], axis: int) -> float:
                value = xref.attrib.get(attribute, "").strip()
                if value.endswith("%"):
                    return length(value, axis)
                resolved = resolve_optional_length(value)
                if resolved is None:
                    resolved = declared
                return self.pattern_viewport[axis] if resolved is None else resolved

            width = size("width", symbol_info.width, 0)
            height = size("height", symbol_info.height, 1)
            if not width or not height:  # a zero disables the rendering of the symbol
                self.update_xref(xref.attrib.get("id"), pdf_group)
                return pdf_group
            # The viewBox of the symbol, a unit square in the group, is fitted in
            # the width and height of the <use> with the preserveAspectRatio of the
            # symbol: not stretched, and aligned, by default
            scale_x, scale_y, offset_x, offset_y = width, height, 0.0, 0.0
            preserve = symbol_info.preserve_aspect_ratio.split()
            if preserve and preserve[0] == "defer":
                preserve = preserve[1:]
            alignment = preserve[0] if preserve else "xMidYMid"
            if alignment != "none" and vw > 0 and vh > 0:
                ratio = (
                    max(width / vw, height / vh)
                    if "slice" in preserve
                    else min(width / vw, height / vh)
                )
                scale_x, scale_y = vw * ratio, vh * ratio
                offset_x = (width - scale_x) * (
                    0 if "xMin" in alignment else 1 if "xMax" in alignment else 0.5
                )
                offset_y = (height - scale_y) * (
                    0 if "YMin" in alignment else 1 if "YMax" in alignment else 0.5
                )
            if symbol_info.overflow not in ("visible", "auto") and scale_x and scale_y:
                # The symbol is clipped to its viewport, the width and height of the
                # <use>, unless its overflow says otherwise: in the unit square of
                # the group, the viewport is not the whole square
                viewport = ClippingPath()
                viewport.rectangle(
                    -offset_x / scale_x,
                    -offset_y / scale_y,
                    width / scale_x,
                    height / scale_y,
                )
                clipped = GraphicsContext()
                clipped.clipping_path = viewport
                clipped.add_item(referenced, False)
                referenced = clipped
            symbol_transform = Transform.scaling(
                x=scale_x, y=scale_y
            ) @ Transform.translation(x=offset_x, y=offset_y)
            if placement_transform is None:
                placement_transform = symbol_transform
            else:
                placement_transform = symbol_transform @ placement_transform
        self.apply_clipping_path(pdf_group, xref, style_map)
        if placement_transform and pdf_group.clipping_path is not None:
            # The clip is in the user space of the <use>, not in the translated and
            # scaled one of what it draws
            placed = GraphicsContext()
            placed.transform = placement_transform
            placed.add_item(referenced, False)
            pdf_group.add_item(placed, False)
        else:
            pdf_group.add_item(referenced, False)
            if placement_transform:
                if pdf_group.transform:
                    pdf_group.transform = placement_transform @ pdf_group.transform
                else:
                    pdf_group.transform = placement_transform

        # a <use> can itself be referenced, as Inkscape does for a clone of a clone
        self.update_xref(xref.attrib.get("id"), pdf_group)
        return pdf_group

    def _needs_other_viewport(self, element: "Element") -> bool:
        """
        Whether an element has percentages and is drawn in another viewport than the
        one it was built with, that of the document, as inside a <symbol>.
        """
        return (
            self.pattern_viewport != self._document_viewport
            and self._has_percent_lengths(element)
        )

    def _has_percent_lengths(self, element: "Element") -> bool:
        """
        Whether an element, or what it draws, also through a <use>, has a shape with a
        length in percent.
        """
        if element not in self._percent_lengths_cache:
            found = False
            pending = [element]
            seen: set["Element"] = set()
            while pending and not found:
                node = pending.pop()
                if node in seen:
                    continue
                seen.add(node)
                for descendant in node.iter():
                    if descendant.tag in shape_tags and any(
                        value.strip().endswith("%")
                        for value in descendant.attrib.values()
                    ):
                        found = True
                        break
                    # A referenced group may depend on the viewport only through
                    # a clip path defined outside its subtree.
                    clip_value = _get_attr_or_style(
                        descendant, "clip-path", self._style_map_for(descendant)
                    )
                    clip_id = self._extract_gradient_id(clip_value)
                    if clip_id:
                        clip = self._elements_by_id.get(clip_id)
                        if clip is not None and clip.tag in xmlns_lookup(
                            "svg", "clipPath"
                        ):
                            pending.append(clip)
                    if descendant.tag in xmlns_lookup("svg", "use"):
                        ref = next(
                            (
                                descendant.attrib[key]
                                for key in xmlns_lookup("xlink", "href")
                                if key in descendant.attrib
                            ),
                            None,
                        )
                        target = self._elements_by_id.get(ref) if ref else None
                        if target is not None:
                            pending.append(target)
            self._percent_lengths_cache[element] = found
        return self._percent_lengths_cache[element]

    def _sets_stroke(self, element: "Element") -> bool:
        """
        Whether an element, or what it draws, also through a <use>, sets a stroke of
        its own without a stroke-width that hides the one of the <use>.
        """
        if element not in self._stroke_cache:
            found = False
            pending = [element]
            seen: set["Element"] = set()
            while pending and not found:
                node = pending.pop()
                if node in seen:
                    continue
                seen.add(node)
                style_map = self._style_map_for(node)
                width = _get_attr_or_style(node, "stroke-width", style_map)
                if width is not None and width.strip().lower() != "inherit":
                    # nothing below can inherit the width of the <use>
                    continue
                stroke = _get_attr_or_style(node, "stroke", style_map)
                if stroke is not None and stroke.strip().lower() not in (
                    "none",
                    "inherit",
                ):
                    found = True
                    break
                pending.extend(node)
                if node.tag in xmlns_lookup("svg", "use"):
                    ref = next(
                        (
                            node.attrib[key]
                            for key in xmlns_lookup("xlink", "href")
                            if key in node.attrib
                        ),
                        None,
                    )
                    target = self._elements_by_id.get(ref) if ref else None
                    if target is not None:
                        pending.append(target)
            self._stroke_cache[element] = found
        return self._stroke_cache[element]

    def _ancestor_sets_paint_order(self, element: "Element") -> bool:
        """Whether an ancestor of an element gives it a paint-order."""
        ancestor = self._pattern_parents.get(element)
        while ancestor is not None:
            if "paint-order" in self._style_map_for(ancestor):
                return True
            ancestor = self._pattern_parents.get(ancestor)
        return False

    def _uses_context_paint(self, element: "Element") -> bool:
        """
        Whether an element or one of its descendants paints with context-fill & co,
        also through the elements a <use> in it draws (a cycle of <use> was refused
        by _check_svg_limits()). The result of each element is kept, so that elements
        drawn by many <use>, also in a <switch> that is not drawn, are read once.
        """
        if element not in self._context_paint_cache:
            found = False
            for descendant in element.iter():
                # the styles as written, not with the context paints of an outer <use>
                styles = self._style_map_for(descendant, resolve_context=False)
                if any(
                    str(value).strip().lower().startswith("context-")
                    for attr in _CONTEXT_PAINT_KEYWORDS
                    for value in (styles.get(attr), descendant.attrib.get(attr))
                ):
                    found = True
                elif descendant.tag in xmlns_lookup("svg", "use"):
                    ref = next(
                        (
                            descendant.attrib[key]
                            for key in xmlns_lookup("xlink", "href")
                            if key in descendant.attrib
                        ),
                        None,
                    )
                    referenced = self._elements_by_id.get(ref) if ref else None
                    found = referenced is not None and self._uses_context_paint(
                        referenced
                    )
                if found:
                    break
            self._context_paint_cache[element] = found
        return self._context_paint_cache[element]

    def _context_paints_of_use(
        self,
        xref: "Element",
        style_map: dict[str, Any],
        inherited_style: Optional[dict[str, Any]],
    ) -> dict[str, Optional[str]]:
        """
        The fill, stroke and their opacities of a <use>, for the context-fill,
        context-stroke and their opacities of the element it draws.
        """
        # a <use> drawn by another <use> inherits from it, past the element it draws
        enclosing_element, enclosing_context = (
            self._context_paints[-1] if self._context_paints else (None, {})
        )
        context: dict[str, Optional[str]] = {}
        for attr in ("fill", "stroke", "fill-opacity", "stroke-opacity"):
            value = _own_paint(xref, attr, style_map)
            # else inherited, also as a presentation attribute of an ancestor
            node: Optional["Element"] = xref
            while _is_inherit(value) and node is not None:
                if node is enclosing_element:
                    value = enclosing_context[attr]
                    break
                node = self._pattern_parents.get(node)
                if node is not None:
                    value = _own_paint(node, attr, self._style_map_for(node))
            if _is_inherit(value):
                value = (inherited_style or {}).get(attr)
            if value is None or _is_inherit(value):
                # not set on the <use> or anywhere above it: the initial value
                value = {"fill": "black", "stroke": "none"}.get(attr, "1")
            elif _is_current_color(value):
                # the color of the <use>, not the one of the element it draws
                value = _current_color(style_map, inherited_style) or value
            context[attr] = value
        return context

    def _has_em_lengths(self, element: "Element") -> bool:
        """
        Whether an element, or what it draws, also through a <use>, has a shape with a
        length in em or ex.
        """
        return self._draws(
            element,
            self._em_lengths_cache,
            lambda node: node.tag in shape_tags
            and any(_is_em_length(value) for value in node.attrib.values()),
        )

    def _has_text(self, element: "Element") -> bool:
        """Whether an element, or what it draws, also through a <use>, has a text."""
        return self._draws(
            element,
            self._text_cache,
            lambda node: node.tag in xmlns_lookup("svg", "text"),
        )

    def _draws(
        self,
        element: "Element",
        cache: dict["Element", bool],
        found_in: Callable[["Element"], bool],
    ) -> bool:
        """Whether found_in() holds for an element or a descendant, or what a <use> draws."""
        if element not in cache:
            found = False
            pending = [element]
            seen: set["Element"] = set()
            while pending and not found:
                node = pending.pop()
                if node in seen:
                    continue
                seen.add(node)
                for descendant in node.iter():
                    if found_in(descendant):
                        found = True
                        break
                    # of a shape, or of a group that passes it to its shapes
                    if _is_em_length(
                        self._style_map_for(descendant).get("stroke-width")
                        or descendant.attrib.get("stroke-width", "")
                    ):
                        found = True
                        break
                    if descendant.tag in xmlns_lookup("svg", "use"):
                        ref = next(
                            (
                                descendant.attrib[key]
                                for key in xmlns_lookup("xlink", "href")
                                if key in descendant.attrib
                            ),
                            None,
                        )
                        target = self._elements_by_id.get(ref) if ref else None
                        if target is not None:
                            pending.append(target)
            cache[element] = found
        return cache[element]

    def _defined_text_style(self, element: "Element") -> dict[str, Any]:
        """Recover the inherited text properties used when building the reference."""
        ancestors: list["Element"] = []
        style: dict[str, Any] = {}
        parent = self._pattern_parents.get(element)
        while parent is not None:
            if parent.tag in xmlns_lookup("svg", "defs"):
                # handle_defs() passes only the font size to groups and symbols.
                # Direct text and use children start without inherited styles.
                if element.tag not in (
                    *xmlns_lookup("svg", "text"),
                    *xmlns_lookup("svg", "use"),
                ):
                    style = self._ancestors_font_style(element)
                break
            ancestors.append(parent)
            element = parent
            parent = self._pattern_parents.get(element)
        for ancestor in reversed(ancestors):
            local = self._style_map_for(ancestor)
            merged = style.copy()
            for key in (
                "font-family",
                "font-size",
                "font-style",
                "font-weight",
                "letter-spacing",
                "text-anchor",
                "white-space",
            ):
                if key in local:
                    merged[key] = local[key]
            _resolve_relative_font_size(merged, style)
            _resolve_relative_letter_spacing(merged, style)
            style = merged
        return style

    def _rebuild_for_use(
        self,
        ref: str,
        element: "Element",
        font_style: dict[str, Any],
        context: Optional[dict[str, Optional[str]]] = None,
    ) -> Any:
        """
        Build the element a <use> draws again, with the font size of the <use>, and
        its context-fill, context-stroke and their opacities replaced by those of the
        <use> when given.
        """
        ids = ["#" + e.attrib["id"] for e in element.iter() if e.attrib.get("id")]
        saved = [
            (key, self.cross_references[key], self._cross_reference_costs[key])
            for key in ids
            if key in self.cross_references
        ]
        if context is not None:
            self._context_paints.append((element, context))
        try:
            self._build_group_child(GraphicsContext(), element, font_style)
            rebuilt = self.cross_references[ref]
        finally:
            if context is not None:
                self._context_paints.pop()
            # the definition itself keeps the font size of its own ancestors, and its
            # context paints, for the other <use>
            for key, referenced, cost in saved:
                self.cross_references[key] = referenced
                self._cross_reference_costs[key] = cost
        return rebuilt

    def _bind_reference_patterns(
        self,
        node: GraphicsContext | PaintedPath,
        paints: dict[str, Optional[SVGPatternPaint | GradientPaint]],
    ) -> None:
        """Resolve inherited reference paints at each leaf's own bounds."""
        inherited = {
            attr: paint
            for attr, paint in paints.items()
            if getattr(node.style, attr) is GraphicsStyle.INHERIT
        }
        if isinstance(node, PaintedPath):
            for attr, paint in inherited.items():
                setattr(
                    node.style,
                    attr,
                    (
                        _clone_gradient_paint(paint)
                        if isinstance(paint, GradientPaint)
                        else deepcopy(paint)
                    ),
                )
            return
        for item in node.path_items:
            if isinstance(item, (GraphicsContext, PaintedPath)):
                self._bind_reference_patterns(item, inherited)

    @force_nodocument
    def build_group(
        self,
        group: "Element",
        pdf_group: Optional[GraphicsContext] = None,
        inherited_style: Optional[dict[str, Any]] = None,
    ) -> GraphicsContext:
        """Handle nested items within a group <g> tag."""
        local_style = self._style_map_for(group)
        # transform is not inherited, as in CSS: the group applies it to its children
        merged_style = {
            key: value
            for key, value in (inherited_style or {}).items()
            if key != "transform"
        }
        merged_style.update(local_style)
        # the clip-path is not inherited either: the group applies it to its children
        merged_style.pop("clip-path", None)
        _keep_own_stroke_width(group, local_style, merged_style)
        _resolve_relative_font_size(merged_style, inherited_style)
        _resolve_relative_letter_spacing(merged_style, inherited_style)
        _resolve_inherited_baseline(merged_style, inherited_style)
        _resolve_relative_stroke_width(merged_style)
        _resolve_inherited_color(merged_style, inherited_style)
        _resolve_inherited_paint_order(merged_style, inherited_style)
        if pdf_group is None:
            pdf_group = GraphicsContext()
        self._record_resolved_elements(1)
        self._merge_inherited_paints(group, local_style, inherited_style, merged_style)
        apply_styles(
            pdf_group,
            group,
            _with_stroke_width_of_container(
                merged_style, local_style, group, inherited_style
            ),
            current_color=_current_color(merged_style, None),
            font_size=_font_size_pt(merged_style.get("font-size")),
        )
        _carry_stroke_width(
            group, local_style, pdf_group, merged_style, inherited_style
        )

        # handle defs before anything else
        for child in [
            child for child in group if child.tag in xmlns_lookup("svg", "defs")
        ]:
            self.handle_defs(child)
        self._apply_gradient_paint(
            pdf_group,
            group,
            merged_style,
            current_color=_current_color(merged_style, None),
        )

        for child in group:
            if child.tag not in xmlns_lookup("svg", "defs"):
                self._build_group_child(pdf_group, child, merged_style)

        self.apply_clipping_path(pdf_group, group, local_style)
        self.update_xref(group.attrib.get("id"), pdf_group)

        return pdf_group

    @force_nodocument
    def _build_group_child(
        self,
        pdf_group: GraphicsContext,
        child: "Element",
        inherited_style: dict[str, Any],
    ) -> None:
        """Convert one graphics child while preserving its parent's style."""
        hidden_by_itself = False
        if self._is_display_none(child):
            # The element and its children are not drawn, as for a hidden Inkscape
            # layer. It is still built, so that ids inside it can be referenced.
            pdf_group = GraphicsContext()
        elif self._is_hidden(child, inherited_style):
            # A shape or image with visibility hidden is not drawn, while a child of a
            # hidden group may be visible
            pdf_group = GraphicsContext()
            hidden_by_itself = self._is_hidden(child, {})
        if child.tag in xmlns_lookup("svg", "defs"):
            self.handle_defs(child)
        elif child.tag in xmlns_lookup(
            "svg", "pattern", "linearGradient", "radialGradient"
        ):
            return
        elif child.tag in xmlns_lookup("svg", "style"):
            # Stylesheets already parsed globally.
            return
        elif child.tag in xmlns_lookup("svg", "symbol"):
            self.build_symbol(child, inherited_style)
        elif child.tag in xmlns_lookup("svg", "clipPath"):
            # Never rendered directly, wherever it is placed; already built in
            # convert_graphics()
            return
        elif child.tag in xmlns_lookup("svg", "g"):
            pdf_group.add_item(self.build_group(child, None, inherited_style), False)
        elif child.tag in xmlns_lookup("svg", "switch"):
            pdf_group.add_item(self.build_switch(child, inherited_style), False)
        elif child.tag in xmlns_lookup("svg", "a"):
            # <a> tags aren't supported but we need to recurse into them to
            # render nested elements.
            LOGGER.warning(
                "Ignoring unsupported SVG tag: <a> (contributions are welcome to add support for it)",
            )
            pdf_group.add_item(self.build_group(child, None, inherited_style), False)
        elif child.tag in xmlns_lookup("svg", "path"):
            path = self.build_path(child, inherited_style)
            self._apply_inherited_pattern(path, child, inherited_style)
            pdf_group.add_item(
                self._apply_paint_order(path, child, inherited_style), False
            )
        elif child.tag in shape_tags:
            path = self.build_shape(child, inherited_style)
            self._apply_inherited_pattern(path, child, inherited_style)
            pdf_group.add_item(
                self._apply_paint_order(path, child, inherited_style), False
            )
        elif child.tag in xmlns_lookup("svg", "use"):
            pdf_group.add_item(self.build_xref(child, inherited_style), False)
        elif child.tag in xmlns_lookup("svg", "image"):
            pdf_group.add_item(self.build_image(child), False)
        elif child.tag in xmlns_lookup("svg", "text"):
            text_path = self.build_text(child, inherited_style)
            if text_path:
                pdf_group.add_item(
                    self._apply_paint_order(text_path, child, inherited_style), False
                )
        else:
            LOGGER.warning(
                "Ignoring unsupported SVG tag: <%s> (contributions are welcome to add support for it)",
                without_ns(child.tag),
            )
        if hidden_by_itself:
            self._hide_reference_if_hidden(child)

    def _is_missing_url_with_current_color(self, value: Any) -> bool:
        """Whether a paint is a url() of no paint server, with currentColor as fallback."""
        if not isinstance(value, str):
            return False
        fallback = _url_paint_fallback(value)
        if not fallback or not _is_current_color(fallback):
            return False
        paint_id = self._extract_gradient_id(value)
        return (
            paint_id is None
            or paint_id not in self._gradient_elements
            and paint_id not in self._pattern_elements
        )

    def _apply_paint_order(
        self,
        path: PaintedPath,
        element: "Element",
        inherited_style: Optional[dict[str, Any]],
    ) -> PaintedPath | GraphicsContext:
        """
        A path or a text whose paint-order paints its stroke before its fill, as in the
        paint-order="markers stroke fill" of Inkscape, as a group of a copy with only
        its stroke, then a copy with only its fill. A text with runs of both orders is
        two copies in which each run is painted once, or not at all, so that they
        keep the layout of the text.
        """
        run_orders = self._text_run_orders.pop(id(path), None)
        value = _get_attr_or_style(element, "paint-order", self._style_map_for(element))
        stroke_first = _stroke_first(value)
        if stroke_first is None:
            stroke_first = _stroke_first((inherited_style or {}).get("paint-order"))
        runs = [
            run
            for item in path.get_graphics_context().path_items
            if isinstance(item, Text)
            for run in item.text_runs
        ]
        if run_orders:
            # the order of a run without both paints does not show
            run_orders = tuple(
                order and _paints_fill_and_stroke(path.style, run)
                for order, run in zip(run_orders, runs)
            )
            flags = set(run_orders)
        else:
            run_orders = ()
            flags = {bool(stroke_first) and _paints_fill_and_stroke(path.style, None)}
        if flags == {False}:
            return path
        stroke = deepcopy(path)
        fill = deepcopy(path)
        if flags == {True}:
            _without_paint(stroke, "fill")
            _without_paint(fill, "stroke")
        else:
            _without_run_paints(stroke, run_orders, True, ("fill",))
            _without_run_paints(fill, run_orders, True, ("stroke",))
            _without_run_paints(fill, run_orders, False, ("fill", "stroke"))
        group = GraphicsContext()
        group.add_item(stroke, False)
        group.add_item(fill, False)
        self.update_xref(element.attrib.get("id"), group)
        return group

    def _merge_inherited_paints(
        self,
        element: "Element",
        local_style: dict[str, Any],
        inherited_style: Optional[dict[str, Any]],
        merged_style: dict[str, Any],
    ) -> None:
        """
        The fill and stroke that a <g> or a <switch> passes to its children: a pattern
        it inherits, or the currentColor keyword, which they resolve with their own
        color, as in CSS.
        """
        for attr in ("fill", "stroke"):
            local_value = _own_paint(element, attr, local_style)
            inherited_value = (inherited_style or {}).get(attr)
            if (
                local_value == "inherit"
                and self._extract_gradient_id(inherited_value) in self._pattern_elements
            ):
                merged_style[attr] = inherited_value
            elif (
                _is_current_color(local_value)
                or (local_value == "inherit" and _is_current_color(inherited_value))
                or self._is_missing_url_with_current_color(local_value)
            ):
                merged_style[attr] = "currentColor"
            elif local_value is not None and (
                attr in merged_style
                or self._extract_gradient_id(local_value) in self._pattern_elements
            ):
                merged_style[attr] = local_value

    @force_nodocument
    def build_switch(
        self, switch: "Element", inherited_style: Optional[dict[str, Any]] = None
    ) -> GraphicsContext:
        """Render the first ``<switch>`` child that needs no environment support.

        Conditional SVG processing attributes need browser capabilities or user locale
        preferences that fpdf2 does not expose. Children that use them are therefore
        skipped, which allows a following unconditional fallback to be rendered.
        """
        local_style = self._style_map_for(switch)
        # transform is not inherited, as in CSS: the group applies it to its children
        merged_style = {
            key: value
            for key, value in (inherited_style or {}).items()
            if key != "transform"
        }
        merged_style.update(local_style)
        merged_style.pop("clip-path", None)
        _keep_own_stroke_width(switch, local_style, merged_style)
        _resolve_relative_font_size(merged_style, inherited_style)
        _resolve_relative_letter_spacing(merged_style, inherited_style)
        _resolve_inherited_baseline(merged_style, inherited_style)
        _resolve_relative_stroke_width(merged_style)
        _resolve_inherited_color(merged_style, inherited_style)
        _resolve_inherited_paint_order(merged_style, inherited_style)
        self._merge_inherited_paints(switch, local_style, inherited_style, merged_style)
        pdf_group = GraphicsContext()
        self._record_resolved_elements(1)
        apply_styles(
            pdf_group,
            switch,
            _with_stroke_width_of_container(
                merged_style, local_style, switch, inherited_style
            ),
            current_color=_current_color(merged_style, None),
            font_size=_font_size_pt(merged_style.get("font-size")),
        )
        _carry_stroke_width(
            switch, local_style, pdf_group, merged_style, inherited_style
        )

        for child in switch:
            if _has_switch_conditional_attrs(child):
                LOGGER.debug(
                    "Skipping conditional <switch> child <%s>", without_ns(child.tag)
                )
                continue
            self._build_group_child(pdf_group, child, merged_style)
            break

        self.apply_clipping_path(pdf_group, switch, local_style)
        self.update_xref(switch.attrib.get("id"), pdf_group)
        return pdf_group

    @force_nodocument
    def build_path(
        self, path: "Element", inherited_style: Optional[dict[str, Any]] = None
    ) -> PaintedPath:
        """Convert an SVG <path> tag into a PDF path object."""
        self._record_resolved_elements(1)
        style_map = self._style_map_for(path)
        pdf_path = PaintedPath()
        apply_styles(
            pdf_path,
            path,
            _with_inherited_stroke_width(
                _with_inherited_current_color(style_map, path, inherited_style),
                path,
                inherited_style,
            ),
            current_color=_current_color(style_map, inherited_style),
            font_size=self._shape_font_size(style_map, inherited_style),
        )
        self._apply_gradient_paint(
            pdf_path,
            path,
            style_map,
            current_color=_current_color(style_map, inherited_style),
        )
        self.apply_clipping_path(pdf_path, path, style_map)
        svg_path = path.attrib.get("d")
        if svg_path is not None:
            svg_path_converter(pdf_path, svg_path)
        self._record_rebuilt_path(pdf_path)
        self.update_xref(path.attrib.get("id"), pdf_path)
        return pdf_path

    @staticmethod
    def _shape_font_size(
        style_map: dict[str, Any], inherited_style: Optional[dict[str, Any]]
    ) -> float:
        """The font size of a shape in pt: em and ex in its lengths are relative to it, as in CSS."""
        font_style = {**(inherited_style or {}), **style_map}
        _resolve_relative_font_size(font_style, inherited_style)
        return _font_size_pt(font_style.get("font-size"))

    def _clip_rule_of(
        self, element: "Element", inherited_rule: Optional[str] = None
    ) -> str:
        """
        The clip-rule of a shape in a <clipPath>, its own or inherited from its
        ancestors, or, for a shape that a <use> draws, from the <use>, as the shape
        and its ancestors are not its parents then; the initial value is nonzero.
        """
        rule = self._own_clip_rule(element)
        parent = self._pattern_parents.get(element)
        while rule is None and inherited_rule is None and parent is not None:
            rule = self._own_clip_rule(parent)
            parent = self._pattern_parents.get(parent)
        return rule or inherited_rule or "nonzero"

    def _own_clip_rule(self, element: "Element") -> Optional[str]:
        # an invalid declaration is discarded, so it does not hide the attribute
        for declared in (
            self._style_map_for(element).get("clip-rule"),
            element.attrib.get("clip-rule"),
        ):
            value = (_normalize_css_value(declared) or "").strip().lower()
            if value in ("nonzero", "evenodd"):
                return value
            if value == "initial":
                return "nonzero"
            if value in ("inherit", "unset", "revert"):
                break
        # the element takes the rule of its parent
        return None

    def _is_hidden_by_ancestors(self, element: "Element") -> bool:
        """
        Whether the visibility that the ancestors of an element give it hides it, as
        when it was built with them. A <use> draws it with its own visibility instead.
        """
        parent = self._pattern_parents.get(element)
        while parent is not None:
            visibility = self._style_map_for(parent).get("visibility")
            if visibility is not None and visibility != "inherit":
                return _is_hidden_visibility(visibility)
            parent = self._pattern_parents.get(parent)
        return False

    def _ancestors_font_style(self, element: "Element") -> dict[str, Any]:
        """
        The font size that the ancestors of an element give it, for an element that is
        not built while its ancestors are, such as in <defs> or a <clipPath>.
        """
        ancestors: list["Element"] = []
        parent = self._pattern_parents.get(element)
        while parent is not None:
            ancestors.append(parent)
            parent = self._pattern_parents.get(parent)
        inherited: dict[str, Any] = {}
        for ancestor in reversed(ancestors):
            font_size = self._style_map_for(ancestor).get("font-size")
            if font_size is not None:
                style = {"font-size": font_size}
                _resolve_relative_font_size(style, inherited)
                inherited = style
        return inherited

    @force_nodocument
    def build_shape(
        self, shape: "Element", inherited_style: Optional[dict[str, Any]] = None
    ) -> PaintedPath:
        """Convert an SVG shape tag into a PDF path object. Necessary to make xref (because ShapeBuilder doesn't have access to this object.)"""
        self._record_resolved_elements(1)
        style_map = self._style_map_for(shape)
        shape_builder = getattr(ShapeBuilder, shape_tags[shape.tag])
        font_size = self._shape_font_size(style_map, inherited_style)
        if shape_tags[shape.tag] in ("polyline", "polygon"):
            shape_path = shape_builder(shape)
        else:
            shape_path = shape_builder(
                shape, font_size=font_size, viewport=self.pattern_viewport
            )
        assert isinstance(shape_path, PaintedPath)
        apply_styles(
            shape_path,
            shape,
            _with_inherited_stroke_width(
                _with_inherited_current_color(style_map, shape, inherited_style),
                shape,
                inherited_style,
            ),
            current_color=_current_color(style_map, inherited_style),
            font_size=font_size,
        )
        self._apply_gradient_paint(
            shape_path,
            shape,
            style_map,
            current_color=_current_color(style_map, inherited_style),
        )
        self.apply_clipping_path(shape_path, shape, style_map)
        self._record_rebuilt_path(shape_path)
        self.update_xref(shape.attrib.get("id"), shape_path)
        return shape_path

    @force_nodocument
    def build_clip_path_tag(self, clip_path: "Element") -> None:
        """Produce the lookup for a <clipPath> tag, whose children make the clipping path."""
        clip_id = clip_path.attrib.get("id")
        tfstr = self._style_map_for(clip_path).get(
            "transform", clip_path.attrib.get("transform")
        )
        transform = convert_transforms(tfstr) if tfstr else None
        shapes = [
            shape
            for child in clip_path
            if (shape := self.build_clipping_path(child, transform)) is not None
        ]
        if len(shapes) == 1:
            self.update_xref(clip_id, shapes[0])
        elif shapes:
            self.update_xref(clip_id, _SVGClippingPathUnion(shapes))

    @force_nodocument
    def build_clipping_path(
        self,
        shape: "Element",
        clip_path_transform: Optional[Transform] = None,
    ) -> Optional[PaintedPath]:
        clipping_path_shape = self._clipping_path_shape(shape)
        if clipping_path_shape is not None and clip_path_transform is not None:
            # the transform of the <clipPath> applies after the one of its child
            transform = clip_path_transform
            if clipping_path_shape.transform:
                transform = clipping_path_shape.transform @ transform
            clipping_path_shape.transform = transform
        return clipping_path_shape

    def _clipping_path_shape(
        self,
        shape: "Element",
        allow_use: bool = True,
        font_style: Optional[dict[str, Any]] = None,
        use_clip_rule: Optional[str] = None,
    ) -> Optional[PaintedPath]:
        clipping_path_shape = self._clipping_path_outline(
            shape, allow_use, font_style, use_clip_rule
        )
        if clipping_path_shape is not None and shape.tag not in xmlns_lookup(
            "svg", "use"
        ):
            # a shape clips by its clip-rule; its fill-rule does not matter
            clipping_path_shape.style.intersection_rule = self._clip_rule_of(
                shape, use_clip_rule
            )
        return clipping_path_shape

    def _clipping_path_outline(
        self,
        shape: "Element",
        allow_use: bool,
        font_style: Optional[dict[str, Any]],
        use_clip_rule: Optional[str],
    ) -> Optional[PaintedPath]:
        if shape.tag in shape_tags:
            self._record_resolved_elements(1)
            style_map = self._style_map_for(shape)
            shape_builder = getattr(ShapeBuilder, shape_tags[shape.tag])
            if shape_tags[shape.tag] in ("polyline", "polygon"):
                clipping_path_shape: PaintedPath = shape_builder(shape, True)
            else:
                if font_style is None:
                    font_style = self._ancestors_font_style(shape)
                font_size = self._shape_font_size(style_map, font_style)
                clipping_path_shape = shape_builder(
                    shape, True, font_size=font_size, viewport=self.pattern_viewport
                )
            apply_styles(
                clipping_path_shape,
                shape,
                style_map,
                font_size=self._shape_font_size(
                    style_map, font_style or self._ancestors_font_style(shape)
                ),
            )
        elif shape.tag in xmlns_lookup("svg", "path"):
            self._record_resolved_elements(1)
            style_map = self._style_map_for(shape)
            clipping_path_shape = _SVGClippingPath()
            apply_styles(
                clipping_path_shape,
                shape,
                style_map,
                font_size=self._shape_font_size(
                    style_map, font_style or self._ancestors_font_style(shape)
                ),
            )
            clipping_path_shape.paint_rule = PathPaintRule.DONT_PAINT
            svg_path = shape.attrib.get("d")
            if svg_path is not None:
                svg_path_converter(clipping_path_shape, svg_path)
        elif allow_use and shape.tag in xmlns_lookup("svg", "use"):
            # A <use> in a <clipPath> must reference a shape or a path directly
            ref = next(
                (
                    shape.attrib[key]
                    for key in xmlns_lookup("xlink", "href")
                    if key in shape.attrib
                ),
                None,
            )
            referenced = self._elements_by_id.get(ref) if ref else None
            if referenced is None:
                LOGGER.warning("Ignoring <use> without a valid reference in <clipPath>")
                return None
            # the referenced shape inherits the font size of the <use>
            use_font_style = self._ancestors_font_style(shape)
            own_font_size = self._style_map_for(shape).get("font-size")
            if own_font_size is not None:
                own = {"font-size": own_font_size}
                _resolve_relative_font_size(own, use_font_style)
                use_font_style = own
            referenced_shape = self._clipping_path_shape(
                referenced,
                allow_use=False,
                font_style=use_font_style,
                use_clip_rule=self._clip_rule_of(shape, use_clip_rule),
            )
            if referenced_shape is None:
                return None
            clipping_path_shape = referenced_shape
            if {"x", "y", "transform"} & shape.attrib.keys():
                # > The x and y properties define an additional transformation translate(x,y)
                x = resolve_length(shape.attrib.get("x", "0"))
                y = resolve_length(shape.attrib.get("y", "0"))
                placement = Transform.translation(x=x, y=y)
                if "transform" in shape.attrib:
                    placement = placement @ convert_transforms(
                        shape.attrib["transform"]
                    )
                if clipping_path_shape.transform:
                    placement = clipping_path_shape.transform @ placement
                clipping_path_shape.transform = placement
        else:
            LOGGER.warning(
                "Ignoring unsupported <clipPath> child tag: <%s> (contributions are welcome to add support for it)",
                without_ns(shape.tag),
            )
            return None
        return clipping_path_shape

    @force_nodocument
    def apply_clipping_path(
        self,
        stylable: PaintedPath | GraphicsContext,
        svg_element: "Element",
        style_map: Optional[dict[str, Any]] = None,
    ) -> None:
        clip_value = None
        if style_map and "clip-path" in style_map:
            clip_value = style_map["clip-path"]
        if clip_value is None:
            clip_value = svg_element.attrib.get("clip-path")
        # "none" (or any value that is not a url(#id) reference) clips nothing
        clipping_path_id = self._extract_gradient_id(clip_value)
        if not clipping_path_id:
            return
        element = self._elements_by_id.get(clipping_path_id)
        if element is None or element.tag not in xmlns_lookup("svg", "clipPath"):
            # Browsers draw the element without clipping it
            LOGGER.warning(
                "Ignoring clip-path reference to nonexistent <clipPath> %s",
                clipping_path_id,
            )
            return
        clipping_path = self.cross_references.get(clipping_path_id)
        clip_cost = self._cross_reference_costs.get(clipping_path_id)
        if self._needs_other_viewport(element):
            # build its shapes again, for the viewport where it is applied
            saved = self.cross_references.pop(clipping_path_id, None)
            self.build_clip_path_tag(element)
            clipping_path = self.cross_references.pop(clipping_path_id, None)
            rebuilt_cost = self._cross_reference_costs.pop(clipping_path_id, None)
            if saved is not None and clip_cost is not None:
                self.cross_references[clipping_path_id] = saved
                self._cross_reference_costs[clipping_path_id] = clip_cost
            clip_cost = rebuilt_cost
        if clipping_path is None:
            # A <clipPath> without any shape it can clip with, such as one without
            # children or with only a <g>, is empty: it clips the whole element away
            clipping_path = ClippingPath()
            clipping_path.rectangle(0, 0, 0, 0)
        elif clip_cost is not None:
            self._record_reused_segments(clip_cost[1])
        stylable.clipping_path = clipping_path

    @force_nodocument
    def build_image(self, image: "Element") -> "SVGImage | GraphicsContext":
        """Build a raster image, clipping a slice to the image viewport by default."""
        self._record_resolved_elements(1)
        href = None
        for key in xmlns_lookup("xlink", "href"):
            if key in image.attrib:
                href = image.attrib[key]
                break
        if not href:
            raise ValueError("<image> is missing a href attribute")
        # "auto", the initial value in SVG 2, is like a missing size, here 0: the
        # size of the image itself, or the one keeping its ratio with the other side
        # percentages are of the viewport, as for shapes
        length = _em_length(viewport=self.pattern_viewport)
        sizes = [
            image.attrib.get(name, "auto").strip().lower()
            for name in ("width", "height")
        ]
        width, height = (
            0 if size == "auto" else length(size, axis)
            for axis, size in enumerate(sizes)
        )
        # An explicit non-positive size cannot define a drawable viewport.
        # Keep the zero sentinel for "auto" so we can use the intrinsic size.
        if any(
            size != "auto" and resolved <= 0
            for size, resolved in zip(sizes, (width, height))
        ):
            empty = GraphicsContext()
            self.update_xref(image.attrib.get("id"), empty)
            return empty

        keep_aspect_ratio = True
        alignment = "xMidYMid"
        slice_to_fill = False
        preserve_aspect_ratio = image.attrib.get("preserveAspectRatio")
        if preserve_aspect_ratio is not None:
            parts = preserve_aspect_ratio.split()
            if parts and parts[0] == "defer":
                parts = parts[1:]
            align = parts[0] if parts else ""
            if align == "none":
                keep_aspect_ratio = False
            elif re.fullmatch(r"x(Min|Mid|Max)Y(Min|Mid|Max)", align) and (
                len(parts) == 1 or (len(parts) == 2 and parts[1] in ("meet", "slice"))
            ):
                alignment = align
                slice_to_fill = parts[-1] == "slice"
            else:
                LOGGER.warning(
                    '"preserveAspectRatio" value "%s" defined on <image> is currently not supported (contributions are welcome to add support for it)',
                    preserve_aspect_ratio,
                )

        # Note: at this moment, self.image_cache is not set yet:
        svg_image = SVGImage(
            href=href,
            x=length(image.attrib.get("x", "0"), 0),
            y=length(image.attrib.get("y", "0"), 1),
            width=width,
            height=height,
            svg_obj=self,
            keep_aspect_ratio=keep_aspect_ratio,
            alignment=alignment,
            slice_to_fill=slice_to_fill,
        )

        style_map = self._style_map_for(image)
        result: SVGImage | GraphicsContext = svg_image
        if slice_to_fill and width and height:
            # Keep the viewport clip inside any transform or explicit clip-path.
            # With an auto dimension the image already fits its viewport.
            overflow = _get_attr_or_style(image, "overflow", style_map) or "hidden"
            if overflow.strip().lower() not in ("visible", "auto"):
                viewport = ClippingPath()
                viewport.rectangle(svg_image.x, svg_image.y, width, height)
                result = GraphicsContext()
                result.clipping_path = viewport
                result.add_item(svg_image, clone=False)

        has_transform = "transform" in image.attrib or "transform" in style_map
        has_opacity = "opacity" in image.attrib or "opacity" in style_map
        has_clip = "clip-path" in image.attrib or "clip-path" in style_map

        if has_transform or has_opacity or has_clip:
            wrapper = GraphicsContext()
            apply_styles(
                wrapper,
                image,
                style_map,
                allow_fill_and_stroke=False,
                font_size=self._shape_font_size(
                    style_map, self._ancestors_font_style(image)
                ),
            )
            self.apply_clipping_path(wrapper, image, style_map)
            wrapper.add_item(result, clone=False)
            result = wrapper

        self.update_xref(image.attrib.get("id"), result)
        return result

    @force_nodocument
    def build_text(
        self, text_tag: "Element", inherited_style: Optional[dict[str, Any]] = None
    ) -> Optional[PaintedPath]:
        """
        Convert <text> (and simple <tspan>) into a PaintedPath with Text runs.
        - Uses Text baseline at (x,y)
        - Honors x/y and dx/dy on <text> and direct child <tspan>
        - Flattens nested tspans; advanced per-character positioning is not implemented
        """
        self._record_resolved_elements(1)
        local_style = self._style_map_for(text_tag)
        effective_style = dict(inherited_style or {})
        effective_style.update(local_style)
        _resolve_relative_font_size(effective_style, inherited_style)
        _resolve_relative_letter_spacing(effective_style, inherited_style)
        _resolve_inherited_baseline(effective_style, inherited_style)
        _resolve_relative_stroke_width(effective_style)
        _resolve_inherited_color(effective_style, inherited_style)
        _resolve_inherited_paint_order(effective_style, inherited_style)
        for attr in ("fill", "stroke"):
            value = _own_paint(text_tag, attr, local_style)
            inherited_value = (inherited_style or {}).get(attr)
            if (
                value == "inherit"
                and self._extract_gradient_id(inherited_value) in self._pattern_elements
            ):
                effective_style[attr] = inherited_value
            elif value == "inherit" and _is_current_color(inherited_value):
                effective_style[attr] = "currentColor"
            elif value is not None:
                effective_style[attr] = value
        path = PaintedPath()
        apply_styles(
            path,
            text_tag,
            _with_inherited_stroke_width(
                _with_inherited_current_color(local_style, text_tag, inherited_style),
                text_tag,
                inherited_style,
            ),
            current_color=_current_color(effective_style, None),
            font_size=_font_size_pt(effective_style.get("font-size")),
        )
        # the stroke-width that the runs of the text inherit from it
        _carry_stroke_width(
            text_tag, local_style, path, effective_style, inherited_style
        )
        self._apply_gradient_paint(
            path,
            text_tag,
            effective_style,
            current_color=_current_color(effective_style, None),
        )
        self.apply_clipping_path(path, text_tag, effective_style)

        preserve_parent = _preserve_ws(effective_style, text_tag)

        base_family, base_emph, base_size, base_anchor = _parse_font_attrs(
            text_tag, effective_style
        )
        if base_family is None:
            base_family = "sans-serif"
        default_font_size = (
            base_size if base_size is not None else resolve_length("16px")
        )
        base_x, base_y, base_dx, base_dy = _parse_xy_delta(
            text_tag, effective_style, font_size=default_font_size
        )
        anchor_x = base_x + base_dx
        anchor_y = base_y + base_dy

        text_runs: list[TextRun] = []
        run_orders: list[bool] = []
        pending_dx = 0.0
        pending_dy = 0.0

        def _style_for_run(
            tag: Optional["Element"], style_map_for_tag: Optional[dict[str, Any]]
        ) -> Optional[GraphicsStyle]:
            if tag is None or style_map_for_tag is None:
                return None
            context = GraphicsContext()
            apply_styles(
                context,
                tag,
                _with_inherited_stroke_width(
                    _with_inherited_current_color(
                        style_map_for_tag, tag, effective_style
                    ),
                    tag,
                    effective_style,
                ),
                current_color=_current_color(style_map_for_tag, effective_style),
                font_size=self._shape_font_size(style_map_for_tag, effective_style),
            )
            self._apply_gradient_paint(
                context,
                tag,
                style_map_for_tag,
                current_color=_current_color(style_map_for_tag, effective_style),
            )
            context.style.auto_close = GraphicsStyle.INHERIT
            overrides = any(
                getattr(context.style, prop) is not GraphicsStyle.INHERIT
                for prop in GraphicsStyle.MERGE_PROPERTIES
            )
            if not overrides:
                return None
            return deepcopy(context.style)

        def _add_run(
            raw_text: str,
            family: Optional[str],
            emphasis: Optional[str],
            size: Optional[float],
            preserve: bool,
            dx_extra: float = 0.0,
            dy_extra: float = 0.0,
            abs_x: Optional[float] = None,
            abs_y: Optional[float] = None,
            style_tag: Optional["Element"] = None,
            style_map_for_tag: Optional[dict[str, Any]] = None,
            letter_spacing: float = 0.0,
            dominant_baseline: Optional[str] = None,
            paint_order: Optional[str] = None,
            hidden: bool = False,
        ) -> None:
            nonlocal pending_dx, pending_dy
            raw = raw_text or ""
            collapsed = _collapse_ws(raw, preserve=preserve)
            if preserve:
                content = collapsed
            else:
                trimmed = collapsed.strip()
                if trimmed:
                    content = trimmed
                    if raw[:1].isspace():
                        content = " " + content
                    if raw[-1:].isspace():
                        content = content + " "
                else:
                    if (raw[:1].isspace() or raw[-1:].isspace()) and text_runs:
                        content = " "
                    else:
                        content = ""
            if not content:
                pending_dx += dx_extra
                pending_dy += dy_extra
                return

            run_size = size if size is not None else default_font_size
            run_family = family or base_family or "sans-serif"
            run_emphasis = (emphasis if emphasis is not None else base_emph) or ""
            run_dx = pending_dx + dx_extra
            run_dy = pending_dy + dy_extra
            pending_dx = 0.0
            pending_dy = 0.0
            run_style = _style_for_run(style_tag, style_map_for_tag)
            run_stroke_first = _stroke_first(paint_order)
            if run_stroke_first is None:
                run_stroke_first = _stroke_first(effective_style.get("paint-order"))
            run_orders.append(bool(run_stroke_first))
            if hidden:
                # a hidden run still takes its room, but is not painted
                if run_style is None:
                    run_style = GraphicsStyle()
                run_style.paint_rule = PathPaintRule.DONT_PAINT

            text_runs.append(
                TextRun(
                    text=content,
                    family=run_family,
                    emphasis=run_emphasis,
                    size=run_size,
                    dx=run_dx,
                    dy=run_dy,
                    abs_x=abs_x,
                    abs_y=abs_y,
                    run_style=run_style,
                    letter_spacing=letter_spacing,
                    dominant_baseline=dominant_baseline,
                )
            )

        base_baseline = _dominant_baseline(effective_style)
        base_spacing = _letter_spacing(effective_style)
        # each run has the visibility of the text or <tspan> it is in
        base_hidden = _is_hidden_visibility(effective_style.get("visibility"))
        # Leading text (before child <tspan>)
        _add_run(
            text_tag.text or "",
            base_family,
            base_emph,
            base_size,
            preserve=preserve_parent,
            style_tag=None,
            style_map_for_tag=None,
            letter_spacing=base_spacing,
            dominant_baseline=base_baseline,
            hidden=base_hidden,
        )

        for child in text_tag:
            if child.tag in xmlns_lookup("svg", "tspan"):
                child_local_style = self._style_map_for(child)
                child_effective_style = dict(effective_style)
                child_effective_style.update(child_local_style)
                _resolve_relative_font_size(child_effective_style, effective_style)
                _resolve_relative_letter_spacing(child_effective_style, effective_style)
                _resolve_inherited_baseline(child_effective_style, effective_style)
                _resolve_inherited_paint_order(child_effective_style, effective_style)
                _resolve_relative_stroke_width(child_effective_style)
                fam, emph, size, _anchor = _parse_font_attrs(
                    child, child_effective_style
                )
                run_font_size = size if size is not None else default_font_size
                x, y, dx, dy = _parse_xy_delta(
                    child, child_effective_style, font_size=run_font_size
                )

                child_preserve = _preserve_ws(child_effective_style, child)
                raw_itertext = "".join(child.itertext())
                tail_text = child.tail or ""
                if tail_text and raw_itertext.endswith(tail_text):
                    run_text = raw_itertext[: -len(tail_text)]
                else:
                    run_text = raw_itertext
                abs_x = None
                abs_y = None
                if "x" in child.attrib or (
                    child_local_style is not None and "x" in child_local_style
                ):
                    abs_x = x
                if "y" in child.attrib or (
                    child_local_style is not None and "y" in child_local_style
                ):
                    abs_y = y

                if not self._is_display_none(child):
                    _add_run(
                        run_text,
                        fam,
                        emph,
                        size,
                        preserve=child_preserve,
                        dx_extra=dx,
                        dy_extra=dy,
                        abs_x=abs_x,
                        abs_y=abs_y,
                        style_tag=child,
                        style_map_for_tag=child_local_style,
                        letter_spacing=_letter_spacing(child_effective_style),
                        dominant_baseline=_dominant_baseline(child_effective_style),
                        paint_order=child_effective_style.get("paint-order"),
                        hidden=_is_hidden_visibility(
                            child_effective_style.get("visibility")
                        ),
                    )

                # Text between tspans inherits parent style
                _add_run(
                    child.tail or "",
                    base_family,
                    base_emph,
                    base_size,
                    preserve=preserve_parent,
                    style_tag=None,
                    style_map_for_tag=None,
                    letter_spacing=base_spacing,
                    dominant_baseline=base_baseline,
                    hidden=base_hidden,
                )
            else:
                # other child tags are ignored (already logged elsewhere)
                pass

        if text_runs:
            path.add_path_element(
                Text(
                    x=anchor_x,
                    y=anchor_y,
                    text_runs=tuple(text_runs),
                    text_anchor=base_anchor,
                ),
                clone=False,
            )
            self._text_run_orders[id(path)] = tuple(run_orders)

        self._record_rebuilt_path(path)
        self.update_xref(text_tag.attrib.get("id"), path)
        return path


class SVGImage(NamedTuple):
    href: str
    x: float
    y: float
    width: float
    height: float
    svg_obj: SVGObject
    keep_aspect_ratio: bool = True
    alignment: str = "xMidYMid"
    slice_to_fill: bool = False

    @property
    def is_image_mask(self) -> bool:
        """SVG image elements carry colors rather than a colorless stencil."""
        return False

    def __deepcopy__(self: "SVGImage", _memo: dict[int, Any]) -> "SVGImage":
        # Defining this method is required to avoid the .svg_obj reference to be cloned:
        return SVGImage(
            href=self.href,
            x=self.x,
            y=self.y,
            width=self.width,
            height=self.height,
            svg_obj=self.svg_obj,
            keep_aspect_ratio=self.keep_aspect_ratio,
            alignment=self.alignment,
            slice_to_fill=self.slice_to_fill,
        )

    # pylint: disable=unused-argument
    @force_nodocument
    def render(
        self,
        resource_registry: "ResourceCatalog",
        style: GraphicsStyle,
        last_item: "Renderable",
        initial_point: Point,
    ) -> tuple[str, "Renderable", Point]:
        image_cache = self.svg_obj and self.svg_obj.image_cache
        if not image_cache:
            raise AssertionError(
                "fpdf2 bug - Cannot render a raster image without a SVGObject.image_cache"
            )

        # We lazy-import this function to circumvent a circular import problem:
        # pylint: disable=cyclic-import,import-outside-toplevel
        from .image_parsing import preload_image

        _, _, info = preload_image(
            image_cache,
            self.href,
            resource_access_policy=self.svg_obj.resource_access_policy,
            svg_limits=self.svg_obj.svg_limits,
        )
        if isinstance(info, VectorImageInfo):
            LOGGER.warning(
                "Inserting .svg vector graphics in <image> tags is currently not supported (contributions are welcome to add support for it)"
            )
            return "", last_item, initial_point
        w, h = info.size_in_document_units(self.width, self.height)
        x, y = self.x, self.y
        if self.keep_aspect_ratio and (
            self.slice_to_fill or self.alignment != "xMidYMid"
        ):
            # The raster helper only supports a centred meet.
            img_w, img_h = info.size_in_document_units(0, 0)
            ratio = (
                max(w / img_w, h / img_h)
                if self.slice_to_fill
                else min(w / img_w, h / img_h)
            )
            fitted_w, fitted_h = img_w * ratio, img_h * ratio
            x += (w - fitted_w) * (
                0
                if "xMin" in self.alignment
                else 1 if "xMax" in self.alignment else 0.5
            )
            y += (h - fitted_h) * (
                0
                if "YMin" in self.alignment
                else 1 if "YMax" in self.alignment else 0.5
            )
            w, h = fitted_w, fitted_h
        stream_content = stream_content_for_raster_image(
            info=info,
            x=x,
            y=y,
            w=w,
            h=h,
            keep_aspect_ratio=self.keep_aspect_ratio,
        )
        return stream_content, last_item, initial_point

    @property
    def end_point(self) -> Point:
        return Point(self.x, self.y)

    # pylint: disable=unused-argument
    def bounding_box(self, start: Point) -> tuple[BoundingBox, Point]:
        x0 = self.x
        y0 = self.y
        x1 = self.x + self.width
        y1 = self.y + self.height

        bbox = BoundingBox.from_points(
            [
                Point(x0, y0),
                Point(x1, y0),
                Point(x0, y1),
                Point(x1, y1),
            ]
        )
        return bbox, Point(self.x, self.y)
