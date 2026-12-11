from io import BytesIO
import re

import pytest
from xml.etree.ElementTree import fromstring
from pypdf import PdfReader

from fpdf import FPDF
from fpdf.drawing import GradientPaint, PaintedPath
from fpdf.drawing_primitives import DeviceGray
from fpdf.enums import GradientUnits
from fpdf.svg import SVGObject

from ..conftest import assert_pdf_equal


def test_linear_gradient_parsing():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="grad1" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stop-color="red" />
          <stop offset="100%" stop-color="blue" />
        </linearGradient>
      </defs>
      <rect width="200" height="200" fill="url(#grad1)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    # Check gradient was parsed
    assert len(svg_obj.gradient_definitions) == 1
    assert "#grad1" in svg_obj.gradient_definitions
    assert isinstance(svg_obj.gradient_definitions["#grad1"], GradientPaint)


def test_radial_gradient_parsing():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <radialGradient id="grad2" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stop-color="yellow" />
          <stop offset="100%" stop-color="green" />
        </radialGradient>
      </defs>
      <circle cx="100" cy="100" r="80" fill="url(#grad2)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    # Check gradient was parsed
    assert len(svg_obj.gradient_definitions) == 1
    assert "#grad2" in svg_obj.gradient_definitions


def test_multiple_gradients():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="grad1">
          <stop offset="0%" stop-color="red" />
          <stop offset="100%" stop-color="blue" />
        </linearGradient>
        <radialGradient id="grad2">
          <stop offset="0%" stop-color="yellow" />
          <stop offset="100%" stop-color="green" />
        </radialGradient>
      </defs>
      <rect width="100" height="200" fill="url(#grad1)" />
      <rect x="100" width="100" height="200" fill="url(#grad2)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert len(svg_obj.gradient_definitions) == 2
    assert "#grad1" in svg_obj.gradient_definitions
    assert "#grad2" in svg_obj.gradient_definitions


def test_gradient_with_multiple_stops():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="rainbow">
          <stop offset="0%" stop-color="red" />
          <stop offset="20%" stop-color="orange" />
          <stop offset="40%" stop-color="yellow" />
          <stop offset="60%" stop-color="green" />
          <stop offset="80%" stop-color="blue" />
          <stop offset="100%" stop-color="purple" />
        </linearGradient>
      </defs>
      <rect width="200" height="200" fill="url(#rainbow)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert len(svg_obj.gradient_definitions) == 1
    assert "#rainbow" in svg_obj.gradient_definitions


def test_gradient_with_opacity():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="fade">
          <stop offset="0%" stop-color="red" stop-opacity="1.0" />
          <stop offset="100%" stop-color="red" stop-opacity="0.0" />
        </linearGradient>
      </defs>
      <rect width="200" height="200" fill="url(#fade)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert "#fade" in svg_obj.gradient_definitions


@pytest.mark.parametrize("opacity", ["0.5", "50%"])
def test_gradient_stop_opacity_multiplies_color_alpha(opacity):
    gradient = fromstring(
        '<linearGradient xmlns="http://www.w3.org/2000/svg">'
        f'<stop offset="0" stop-color="#ff000080" stop-opacity="{opacity}" />'
        '<stop offset="1" stop-color="blue" />'
        "</linearGradient>"
    )
    # pylint: disable=protected-access
    stops = SVGObject._parse_gradient_stops(gradient)
    # pylint: enable=protected-access
    assert len(stops) == 2
    assert stops[0][1].a == pytest.approx((128 / 255) * 0.5)


def test_gradient_stop_color_with_icc_color():
    # the sRGB color before an ICC color is used, as in browsers
    gradient = fromstring(
        '<linearGradient xmlns="http://www.w3.org/2000/svg">'
        '<stop offset="0" style="stop-color:#666666 icc-color(sRGB-IEC61966-2, 0.1, '
        '0.4, 0.4, 0.4)"/>'
        '<stop offset="1" stop-color="#fff"/>'
        "</linearGradient>"
    )
    # pylint: disable=protected-access
    stops = SVGObject._parse_gradient_stops(gradient)
    # pylint: enable=protected-access
    assert stops[0][1] == DeviceGray(0.4)


@pytest.mark.parametrize(
    "stop, color",
    [
        # as written by Figma and VS Code: the custom property, or else its fallback
        ('stop-color="var(--c, red)"', "#00ff00"),
        ('style="stop-color: var(--c, red)"', "#00ff00"),
        ('stop-color="var(--missing, #0000ff)"', "#0000ff"),
        # not set and without a fallback: the initial value, black
        ('stop-color="var(--missing)"', "#000000"),
    ],
)
def test_gradient_stop_color_with_a_custom_property(stop, color):
    svg = SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" style="--c: lime"><defs>'
        f'<linearGradient id="g"><stop offset="0" {stop}/>'
        '<stop offset="1" stop-color="white"/></linearGradient></defs>'
        '<rect width="5" height="5" fill="url(#g)"/></svg>'
    )
    colors = svg.gradient_definitions["#g"].gradient.colors
    # none of the stops is dropped
    assert len(colors) == 2
    assert (
        colors[0].serialize().lower()
        == {
            "#00ff00": "0 1 0 rg",
            "#0000ff": "0 0 1 rg",
            "#000000": "0 g",
        }[color]
    )


@pytest.mark.parametrize(
    "stop",
    [
        'stop-opacity="var(--o, 0.5)"',
        'style="stop-opacity: var(--o, 0.5)"',
        'stop-opacity="var(--missing, 0.5)"',
    ],
)
def test_gradient_stop_opacity_with_a_custom_property(stop):
    svg = SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" style="--o: 0.5"><defs>'
        f'<linearGradient id="g"><stop offset="0" stop-color="red" {stop}/>'
        '<stop offset="1" stop-color="blue"/></linearGradient></defs>'
        '<rect width="5" height="5" fill="url(#g)"/></svg>'
    )
    colors = svg.gradient_definitions["#g"].gradient.colors
    assert len(colors) == 2
    assert colors[0].a == pytest.approx(0.5)


def test_gradient_stop_without_offset():
    # as in the Hugging Face logo on spaCy's website: a missing offset is 0
    gradient = fromstring(
        '<linearGradient xmlns="http://www.w3.org/2000/svg">'
        '<stop stop-color="#fff" stop-opacity="0.65"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/>'
        "</linearGradient>"
    )
    # pylint: disable=protected-access
    stops = SVGObject._parse_gradient_stops(gradient)
    # pylint: enable=protected-access
    assert [offset for offset, _ in stops] == [0, 1]
    assert stops[0][1].a == pytest.approx(0.65)


@pytest.mark.parametrize("gradient_type", ["linearGradient", "radialGradient"])
def test_gradient_percentage_opacity_preserves_transparent_color(gradient_type):
    svg = f"""
    <svg viewBox="0 0 200 200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <{gradient_type} id="fade">
          <stop offset="0" stop-color="#ff000000" stop-opacity="50%" />
          <stop offset="1" stop-color="blue" />
        </{gradient_type}>
      </defs>
      <rect width="200" height="200" fill="url(#fade)" />
    </svg>
    """
    pdf = FPDF()
    pdf.add_page()
    pdf.image(svg.encode(), x=10, y=10, w=20)
    page = PdfReader(BytesIO(pdf.output())).pages[0]
    states = dict(page["/Resources"]["/ExtGState"])
    mask = next(
        state.get_object()["/SMask"]
        for state in states.values()
        if "/SMask" in state.get_object()
    )
    patterns = mask["/G"]["/Resources"]["/Pattern"]
    shading = next(iter(patterns.values())).get_object()["/Shading"]
    assert shading["/Function"]["/C0"] == [0]


def test_gradient_units_objectBoundingBox():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="grad" gradientUnits="objectBoundingBox">
          <stop offset="0%" stop-color="red" />
          <stop offset="100%" stop-color="blue" />
        </linearGradient>
      </defs>
      <rect width="200" height="200" fill="url(#grad)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert "#grad" in svg_obj.gradient_definitions
    assert (
        svg_obj.gradient_definitions["#grad"].units == GradientUnits.OBJECT_BOUNDING_BOX
    )


def _gradient_matrices(svg):
    pdf = FPDF(unit="pt")
    pdf.compress = False
    pdf.add_page()
    SVGObject(svg).draw_to_page(pdf)
    return re.findall(rb"/Matrix \[[^\]]*\]", bytes(pdf.output()))


GRADIENTS = (
    '<defs><linearGradient id="l"><stop offset="0" stop-color="red"/>'
    '<stop offset="1" stop-color="blue"/></linearGradient>'
    '<radialGradient id="r"><stop offset="0" stop-color="red"/>'
    '<stop offset="1" stop-color="blue"/></radialGradient></defs>'
)


@pytest.mark.parametrize(
    "transform",
    [
        pytest.param("translate(15 5)", id="translate"),
        pytest.param("rotate(10 50 50)", id="rotate"),
        pytest.param("scale(2) translate(-5 0)", id="scale-and-translate"),
    ],
)
def test_bounding_box_gradient_in_a_transformed_group(transform):
    # as Graphviz draws its gradient nodes, in a group that is translated
    shapes = (
        '<rect fill="url(#l)" x="5" y="10" width="60" height="30"{}/>'
        '<ellipse fill="url(#r)" cx="35" cy="70" rx="30" ry="20"{}/>'
    )
    in_group = _gradient_matrices(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
        f'{GRADIENTS}<g transform="{transform}">{shapes.format("", "")}</g></svg>'
    )
    own = f' transform="{transform}"'
    on_shapes = _gradient_matrices(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
        f"{GRADIENTS}{shapes.format(own, own)}</svg>"
    )
    assert len(in_group) == 2 and in_group == on_shapes


@pytest.mark.parametrize(
    "nested, flattened",
    [
        pytest.param(
            '<g transform="scale(2)"><g transform="translate(10 0)">{}</g></g>',
            '<g transform="matrix(2 0 0 2 20 0)">{}</g>',
            id="scale-then-translate",
        ),
        pytest.param(
            '<g transform="translate(10 0)"><g transform="scale(2)">{}</g></g>',
            '<g transform="matrix(2 0 0 2 10 0)">{}</g>',
            id="translate-then-scale",
        ),
        pytest.param(
            (
                '<g transform="translate(5 0)"><g transform="scale(2)">'
                '<g transform="translate(10 0)">{}</g></g></g>'
            ),
            '<g transform="matrix(2 0 0 2 25 0)">{}</g>',
            id="three-levels",
        ),
    ],
)
def test_bounding_box_gradient_in_nested_transformed_groups(nested, flattened):
    # the transforms of the groups apply from the innermost to the outermost
    shape = '<rect fill="url(#l)" x="5" y="10" width="60" height="30"/>'
    assert _gradient_matrices(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
        f"{GRADIENTS}{nested.format(shape)}</svg>"
    ) == _gradient_matrices(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
        f"{GRADIENTS}{flattened.format(shape)}</svg>"
    )


def test_bounding_box_gradient_with_a_viewbox_origin():
    shifted = _gradient_matrices(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
        f'viewBox="0 -100 100 100">{GRADIENTS}'
        '<rect fill="url(#l)" x="5" y="-90" width="60" height="30"/></svg>'
    )
    at_origin = _gradient_matrices(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
        f'viewBox="0 0 100 100">{GRADIENTS}'
        '<rect fill="url(#l)" x="5" y="10" width="60" height="30"/></svg>'
    )
    assert len(shifted) == 1 and shifted == at_origin


def test_gradient_units_userSpaceOnUse():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="grad" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="200" y2="0">
          <stop offset="0%" stop-color="red" />
          <stop offset="100%" stop-color="blue" />
        </linearGradient>
      </defs>
      <rect width="200" height="200" fill="url(#grad)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert (
        svg_obj.gradient_definitions["#grad"].units == GradientUnits.USER_SPACE_ON_USE
    )


def _gradient_matrices(svg):
    pdf = FPDF(unit="pt")
    pdf.compress = False
    pdf.add_page()
    SVGObject(svg).draw_to_page(pdf)
    return re.findall(rb"/Matrix \[[^\]]*\]", bytes(pdf.output()))


@pytest.mark.parametrize(
    "nested, flattened",
    [
        pytest.param(
            '<g transform="scale(2)"><g transform="translate(10 0)">{}</g></g>',
            '<g transform="matrix(2 0 0 2 20 0)">{}</g>',
            id="scale-then-translate",
        ),
        pytest.param(
            '<g transform="translate(10 0)"><g transform="scale(2)">{}</g></g>',
            '<g transform="matrix(2 0 0 2 10 0)">{}</g>',
            id="translate-then-scale",
        ),
        pytest.param(
            (
                '<g transform="scale(2)">'
                '<rect width="10" height="10" fill="url(#u)" transform="translate(10 0)"/>'
                "</g>"
            ),
            '<g transform="matrix(2 0 0 2 20 0)">{}</g>',
            id="own-transform-in-a-group",
        ),
    ],
)
def test_user_space_gradient_in_nested_transformed_groups(nested, flattened):
    # the transforms of the groups apply from the innermost to the outermost
    gradient = (
        '<defs><linearGradient id="u" gradientUnits="userSpaceOnUse" x1="0" x2="10">'
        '<stop offset="0" stop-color="red"/><stop offset="1" stop-color="blue"/>'
        "</linearGradient></defs>"
    )
    shape = '<rect width="10" height="10" fill="url(#u)"/>'
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">{}</svg>'
    assert _gradient_matrices(
        svg.format(gradient + nested.format(shape))
    ) == _gradient_matrices(svg.format(gradient + flattened.format(shape)))


def test_gradient_spread_methods():
    for spread in ["pad", "reflect", "repeat"]:
        svg = f"""
        <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <linearGradient id="grad" spreadMethod="{spread}">
              <stop offset="0%" stop-color="red" />
              <stop offset="50%" stop-color="blue" />
            </linearGradient>
          </defs>
          <rect width="200" height="200" fill="url(#grad)" />
        </svg>
        """
        svg_obj = SVGObject(svg)
        assert "#grad" in svg_obj.gradient_definitions


def test_gradient_on_stroke():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="grad">
          <stop offset="0%" stop-color="red" />
          <stop offset="100%" stop-color="blue" />
        </linearGradient>
      </defs>
      <rect width="180" height="180" x="10" y="10" 
            fill="none" stroke="url(#grad)" stroke-width="10" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert "#grad" in svg_obj.gradient_definitions


def test_gradient_with_gradientTransform():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="grad" gradientTransform="rotate(45)">
          <stop offset="0%" stop-color="red" />
          <stop offset="100%" stop-color="blue" />
        </linearGradient>
      </defs>
      <rect width="200" height="200" fill="url(#grad)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert "#grad" in svg_obj.gradient_definitions


def test_radial_gradient_with_focal_point():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <radialGradient id="grad" cx="50%" cy="50%" r="50%" fx="25%" fy="25%">
          <stop offset="0%" stop-color="white" />
          <stop offset="100%" stop-color="black" />
        </radialGradient>
      </defs>
      <circle cx="100" cy="100" r="80" fill="url(#grad)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert "#grad" in svg_obj.gradient_definitions


def test_gradient_stops_with_style_attribute():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="grad">
          <stop offset="0%" style="stop-color:red;stop-opacity:1" />
          <stop offset="100%" style="stop-color:blue;stop-opacity:0.5" />
        </linearGradient>
      </defs>
      <rect width="200" height="200" fill="url(#grad)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert "#grad" in svg_obj.gradient_definitions


@pytest.mark.parametrize("gradient_type", ["linearGradient", "radialGradient"])
@pytest.mark.parametrize(
    ("attribute", "style", "expected_opacity"),
    [
        ("50%", "", 0.5),
        ("25%", "stop-opacity:80%", 0.8),
        ("-0.25", "", 0),
        ("-25%", "", 0),
        ("0.5", "stop-opacity:-0.25", 0),
        ("200%", "", 1),
        ("0.9", "stop-opacity:200%", 1),
        ("0.9", "stop-opacity:0.25", 0.25),
        ("0.25", "stop-opacity:0", 0),
        ("0.25", "stop-opacity:1", 1),
        ("0", "stop-opacity:0.5", 0.5),
        ("0.9", "stop-color:blue", 0.9),
        ("0.9", "stop-opacity:invalid", 0.9),
        ("0.9", "", 0.9),
        (None, "stop-opacity:0.25", 0.25),
        (None, "", 1),
    ],
)
def test_gradient_stop_opacity_style_precedence(
    gradient_type, attribute, style, expected_opacity
):
    opacity_attribute = f'stop-opacity="{attribute}"' if attribute is not None else ""
    svg = f"""
    <svg viewBox="0 0 200 200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <{gradient_type} id="fade">
          <stop offset="0" stop-color="red" {opacity_attribute} style="{style}" />
          <stop offset="1" stop-color="blue" />
        </{gradient_type}>
      </defs>
      <rect width="200" height="200" fill="url(#fade)" />
    </svg>
    """
    pdf = FPDF()
    pdf.add_page()
    pdf.image(svg.encode(), x=10, y=10, w=20)
    page = PdfReader(BytesIO(pdf.output())).pages[0]
    states = dict(page["/Resources"]["/ExtGState"])
    masks = [
        state.get_object()["/SMask"]
        for state in states.values()
        if "/SMask" in state.get_object()
    ]
    if expected_opacity == 1:
        assert not masks
    else:
        assert len(masks) == 1
        patterns = masks[0]["/G"]["/Resources"]["/Pattern"]
        assert len(patterns) == 1
        shading = next(iter(patterns.values())).get_object()["/Shading"]
        assert shading["/ColorSpace"] == "/DeviceGray"
        assert shading["/Function"]["/C0"] == [expected_opacity]
        assert shading["/Function"]["/C1"] == [1]


def test_gradient_without_id_is_skipped():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient>
          <stop offset="0%" stop-color="red" />
          <stop offset="100%" stop-color="blue" />
        </linearGradient>
      </defs>
      <rect width="200" height="200" fill="red" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    # Should not crash, just skip the gradient
    assert len(svg_obj.gradient_definitions) == 0


def test_gradient_without_stops_is_skipped():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="empty" />
      </defs>
      <rect width="200" height="200" fill="url(#empty)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    # Gradient should be skipped due to no stops
    assert "#empty" not in svg_obj.gradient_definitions


def test_gradient_inherits_stops_with_href():
    # as Inkscape writes gradients: the stops are in a gradient of their own
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg"
         xmlns:xlink="http://www.w3.org/1999/xlink">
      <defs>
        <linearGradient id="linearGradient1">
          <stop offset="0" stop-color="red" />
          <stop offset="1" stop-color="blue" />
        </linearGradient>
        <linearGradient xlink:href="#linearGradient1" id="linearGradient2"
                        x1="0" y1="0" x2="200" y2="0" gradientUnits="userSpaceOnUse" />
      </defs>
      <rect width="200" height="200" fill="url(#linearGradient2)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    paint = svg_obj.gradient_definitions["#linearGradient2"]
    assert paint.units == GradientUnits.USER_SPACE_ON_USE
    assert paint.gradient.coords == (0, 0, 200, 0)
    assert (
        paint.gradient.colors
        == svg_obj.gradient_definitions["#linearGradient1"].gradient.colors
    )


def test_gradient_inherits_attributes_with_href():
    # through a chain of references, also to a gradient defined later
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <radialGradient id="a" href="#b" r="0.25" />
        <radialGradient id="b" href="#c" cx="0.25" />
        <radialGradient id="c" cx="0.75" cy="0.75" gradientUnits="userSpaceOnUse">
          <stop offset="0" stop-color="white" />
          <stop offset="1" stop-color="black" />
        </radialGradient>
      </defs>
      <circle cx="100" cy="100" r="80" fill="url(#a)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    paint = svg_obj.gradient_definitions["#a"]
    assert paint.units == GradientUnits.USER_SPACE_ON_USE
    # x0, y0, r0 (the focal point, fx and fy default to cx and cy), x1, y1, r1
    assert paint.gradient.coords == pytest.approx((0.25, 0.75, 0, 0.25, 0.75, 0.25))


def test_gradient_href_cycle_without_stops_is_skipped():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="a" href="#b" />
        <linearGradient id="b" href="#a" />
      </defs>
      <rect width="200" height="200" fill="url(#a)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert not svg_obj.gradient_definitions


@pytest.mark.parametrize("a_first", [True, False])
def test_gradient_href_cycle_does_not_depend_on_order(a_first):
    # a -> b -> a, where only a has stops: both resolve, whichever comes first
    a = (
        '<linearGradient id="a" href="#b">'
        '<stop offset="0" stop-color="red"/><stop offset="1" stop-color="blue"/>'
        "</linearGradient>"
    )
    b = '<linearGradient id="b" href="#a"/>'
    svg = f"""
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>{a + b if a_first else b + a}</defs>
      <rect width="200" height="200" fill="url(#b)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert {"#a", "#b"} <= svg_obj.gradient_definitions.keys()


def test_gradient_with_invalid_stops_does_not_inherit_stops():
    # its own <stop> elements are used, even when none of them can be read
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="a">
          <stop offset="0" stop-color="red" />
          <stop offset="1" stop-color="blue" />
        </linearGradient>
        <linearGradient id="b" href="#a">
          <stop offset="0" stop-color="not-a-color" />
        </linearGradient>
      </defs>
      <rect width="200" height="200" fill="url(#b)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert "#a" in svg_obj.gradient_definitions
    assert "#b" not in svg_obj.gradient_definitions


def test_gradient_long_href_chain():
    # each gradient is resolved once, so a long chain neither recurses nor slows down
    count = 2000
    defs = [
        (
            '<linearGradient id="g0" x2="0.5">'
            '<stop offset="0" stop-color="red"/><stop offset="1" stop-color="blue"/>'
            "</linearGradient>"
        )
    ] + [f'<linearGradient id="g{i}" href="#g{i - 1}"/>' for i in range(1, count)]
    svg = (
        '<svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">'
        f'<defs>{"".join(defs)}</defs>'
        f'<rect width="200" height="200" fill="url(#g{count - 1})"/></svg>'
    )
    svg_obj = SVGObject(svg)

    paint = svg_obj.gradient_definitions[f"#g{count - 1}"]
    assert paint.gradient.coords == pytest.approx((0, 0, 0.5, 0))
    assert len(svg_obj.gradient_definitions) == count


def test_gradient_percentage_coordinates():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="grad" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="red" />
          <stop offset="100%" stop-color="blue" />
        </linearGradient>
      </defs>
      <rect width="200" height="200" fill="url(#grad)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert "#grad" in svg_obj.gradient_definitions


@pytest.mark.parametrize("value", ["nan", "inf", "-inf%", "bad"])
@pytest.mark.parametrize(
    "gradient",
    [
        '<linearGradient id="grad" x1="{value}">',
        '<radialGradient id="grad" r="{value}">',
    ],
)
def test_gradient_not_finite_coordinate_is_read_as_0(tmp_path, caplog, gradient, value):
    "A NaN or infinite coordinate is handled like any other invalid one: as 0."

    def render(coordinate):
        svg = f"""
        <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
          <defs>
            {gradient.format(value=coordinate)}
              <stop offset="0%" stop-color="red" />
              <stop offset="100%" stop-color="blue" />
            </{gradient[1:15]}>
          </defs>
          <rect width="200" height="200" fill="url(#grad)" />
        </svg>
        """
        pdf = FPDF()
        pdf.add_page()
        pdf.image(BytesIO(svg.encode()))
        return pdf

    with caplog.at_level("WARNING"):
        pdf = render(value)
    assert f"Could not parse gradient coordinate '{value}', using 0" in caplog.text
    assert_pdf_equal(pdf, render("0"), tmp_path)


def test_gradient_absolute_coordinates():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="grad" gradientUnits="userSpaceOnUse" 
                        x1="0" y1="0" x2="200" y2="200">
          <stop offset="0%" stop-color="red" />
          <stop offset="100%" stop-color="blue" />
        </linearGradient>
      </defs>
      <rect width="200" height="200" fill="url(#grad)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert "#grad" in svg_obj.gradient_definitions


def test_gradient_on_path():
    svg = """
    <svg width="200" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="grad">
          <stop offset="0%" stop-color="red" />
          <stop offset="100%" stop-color="blue" />
        </linearGradient>
      </defs>
      <path d="M 10 10 L 190 10 L 190 190 L 10 190 Z" fill="url(#grad)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert "#grad" in svg_obj.gradient_definitions


def test_gradient_on_shapes():
    svg = """
    <svg width="400" height="200" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="grad">
          <stop offset="0%" stop-color="red" />
          <stop offset="100%" stop-color="blue" />
        </linearGradient>
      </defs>
      <rect width="80" height="80" fill="url(#grad)" />
      <circle cx="150" cy="40" r="40" fill="url(#grad)" />
      <ellipse cx="260" cy="40" rx="40" ry="30" fill="url(#grad)" />
      <polygon points="320,10 350,80 290,80" fill="url(#grad)" />
    </svg>
    """
    svg_obj = SVGObject(svg)

    assert "#grad" in svg_obj.gradient_definitions


@pytest.mark.parametrize(
    "body",
    [
        # as Mermaid writes each link of a Sankey diagram
        pytest.param(
            (
                '<g fill="none"><linearGradient id="grad" x1="10" x2="200" '
                'gradientUnits="userSpaceOnUse"><stop offset="0%" stop-color="red"/>'
                '<stop offset="100%" stop-color="blue"/></linearGradient>'
                '<path d="M10 50 L200 50" stroke="url(#grad)" stroke-width="20"/></g>'
            ),
            id="in-the-group-of-the-shape",
        ),
        pytest.param(
            (
                '<path d="M10 50 L200 50" fill="none" stroke="url(#grad)"/>'
                '<linearGradient id="grad"><stop offset="0%" stop-color="red"/>'
                '<stop offset="100%" stop-color="blue"/></linearGradient>'
            ),
            id="after-the-shape",
        ),
        pytest.param(
            (
                '<defs><g><radialGradient id="grad">'
                '<stop offset="0%" stop-color="red"/>'
                '<stop offset="100%" stop-color="blue"/></radialGradient></g></defs>'
                '<path d="M10 50 L200 50" fill="none" stroke="url(#grad)"/>'
            ),
            id="in-a-group-of-defs",
        ),
    ],
)
def test_gradient_outside_defs(body):
    svg_obj = SVGObject(
        f'<svg width="200" height="100" xmlns="http://www.w3.org/2000/svg">{body}</svg>'
    )
    path = svg_obj.base_group.path_items[-1]
    while not isinstance(path, PaintedPath):
        path = path.path_items[-1]
    assert isinstance(path.style.stroke_color, GradientPaint)


def test_gradient_outside_defs_without_stops_warns_once(caplog):
    svg = """
    <svg width="200" height="100" xmlns="http://www.w3.org/2000/svg">
      <linearGradient id="grad"/>
      <rect width="80" height="80" fill="url(#grad)" />
      <rect x="100" width="80" height="80" fill="url(#grad)" />
    </svg>
    """
    SVGObject(svg)
    assert caplog.text.count("Linear gradient '#grad' has no valid stops") == 1


@pytest.mark.parametrize(
    "paint, shape, use_attributes, operator",
    [
        pytest.param("fill", "", "", b"scn", id="fill"),
        pytest.param(
            "stroke", ' fill="none"', ' stroke-width="4"', b"SCN", id="stroke"
        ),
    ],
)
@pytest.mark.parametrize(
    "gradient",
    [
        pytest.param(
            (
                '<linearGradient id="g"><stop offset="0" stop-color="red"/>'
                '<stop offset="1" stop-color="blue"/></linearGradient>'
            ),
            id="bounding-box",
        ),
        pytest.param(
            (
                '<radialGradient id="g" gradientUnits="userSpaceOnUse" '
                'cx="50" cy="50" r="40"><stop offset="0" stop-color="red"/>'
                '<stop offset="1" stop-color="blue"/></radialGradient>'
            ),
            id="user-space",
        ),
    ],
)
def test_gradient_on_a_use(gradient, paint, shape, use_attributes, operator):
    # as in the icon sprites that write <use fill="url(#gradient)">
    pdf = FPDF()
    pdf.compress = False
    pdf.add_page()
    SVGObject(
        (
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
            f'<defs>{gradient}<rect id="r" x="10" y="10" width="80" height="80"{shape}/>'
            f'</defs><use href="#r" {paint}="url(#g)"{use_attributes}/></svg>'
        )
    ).draw_to_page(pdf)
    assert re.search(rb"/P\d+ " + operator, bytes(pdf.output()))


def test_gradient_on_a_use_does_not_replace_the_fill_of_the_shape():
    pdf = FPDF()
    pdf.compress = False
    pdf.add_page()
    SVGObject(
        (
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"><defs>'
            '<linearGradient id="g"><stop offset="0" stop-color="blue"/>'
            '<stop offset="1" stop-color="lime"/></linearGradient>'
            '<rect id="r" width="50" height="50" fill="red"/></defs>'
            '<use href="#r" fill="url(#g)"/></svg>'
        )
    ).draw_to_page(pdf)
    # the last fill color set before the rectangle is its own red
    colors = re.findall(rb"/P\d+ scn|[\d.]+ [\d.]+ [\d.]+ rg", bytes(pdf.output()))
    assert colors[-1] == b"1 0 0 rg"


@pytest.mark.parametrize("paint", ["fill", "stroke"])
def test_gradient_on_a_use_is_sized_by_each_shape_it_draws(paint):
    # not by the bounds of all of them: each rectangle has the whole transition
    pdf = FPDF(unit="pt")
    pdf.compress = False
    pdf.add_page()
    SVGObject(
        (
            '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="40" '
            'viewBox="0 0 200 40"><defs>'
            '<linearGradient id="g"><stop offset="0" stop-color="red"/>'
            '<stop offset="1" stop-color="blue"/></linearGradient>'
            '<g id="two"><rect width="40" height="20"/>'
            '<rect x="100" width="40" height="20"/></g>'
            f'</defs><use href="#two" {paint}="url(#g)"/></svg>'
        )
    ).draw_to_page(pdf)
    matrices = re.findall(rb"/Matrix \[([^\]]*)\]", bytes(pdf.output()))
    assert matrices == [b"40 0 0 -20 0 841.89", b"40 0 0 -20 100 841.89"]
