# pylint: disable=no-self-use, protected-access
from datetime import datetime, timezone
import io
from io import BytesIO
from pathlib import Path
import re
import time
import zlib

import fpdf
from ..conftest import EPOCH, assert_pdf_equal

from xml.etree.ElementTree import fromstring as parse_xml_str
import pytest


from . import parameters
from fpdf import FPDF
from fpdf.clip_outline import flatten, outline_for_union, parse_contours
from fpdf.enums import IntersectionRule

HERE = Path(__file__).resolve().parent
GENERATED_PDF_DIR = HERE / "generated_pdf"


def assert_style_match(lhs, rhs):
    mismatches = []
    for attr in lhs.MERGE_PROPERTIES:
        left = getattr(lhs, attr)
        right = getattr(rhs, attr)
        # can't short circuit because we want to report all of the issues
        if left != right:
            mismatches.append(f"left.{attr} ({left}) != right.{attr} ({right})")

    if mismatches:
        raise AssertionError("Styles do not match:\n    " + "\n    ".join(mismatches))


class TestUnits:
    @pytest.mark.parametrize(
        "name",
        [
            pytest.param(name, id=name)
            for name in sorted(fpdf.svg.relative_length_units)
        ],
    )
    def test_resolve_relative_length_units(self, name):
        with pytest.raises(ValueError):
            fpdf.svg.resolve_length(f" 1{name}")

    @pytest.mark.parametrize(
        "name", [pytest.param(name, id=name) for name in fpdf.svg.absolute_length_units]
    )
    def test_resolve_good_length_units(self, name):
        computed = fpdf.svg.resolve_length(f"  1 {name} ")
        assert isinstance(computed, float)

    def test_resolve_bad_length_units(self):
        with pytest.raises(ValueError):
            fpdf.svg.resolve_length("1 fake")

    def test_resolve_implicit_length_units(self):
        value = 1.5
        assert fpdf.svg.resolve_length(f"{value}") == value

    @pytest.mark.parametrize(
        "length, expected",
        [
            ("1e2pt", 100),
            ("2E+2px", 150),
            ("-2.5e-1mm", -0.25 * 72 / 25.4),
            ("1.e-1in", 7.2),
            (".5e+2cm", 50 * 72 / 2.54),
            ("1e-3", 0.001),
        ],
    )
    def test_resolve_scientific_length(self, length, expected):
        assert fpdf.svg.resolve_length(length) == pytest.approx(expected)

    @pytest.mark.parametrize("length", ["1.2.3", "1e2.3", "1e+", "-1E--2"])
    def test_resolve_invalid_scientific_length(self, length):
        with pytest.raises(ValueError):
            fpdf.svg.resolve_length(length)

    @pytest.mark.parametrize(
        "length", ["10px10", "10px garbage", "10px;", "10 px extra"]
    )
    def test_resolve_length_with_trailing_junk(self, length):
        with pytest.raises(ValueError):
            fpdf.svg.resolve_length(length)

    @pytest.mark.parametrize("angle", ["45deg45", "45deg junk", "45deg;"])
    def test_resolve_angle_with_trailing_junk(self, angle):
        with pytest.raises(ValueError):
            fpdf.svg.resolve_angle(angle)

    def test_resolve_scientific_angle(self):
        assert fpdf.svg.resolve_angle("1e2deg") == pytest.approx(
            fpdf.svg.resolve_angle("100deg")
        )

    def test_resolve_angle_bad_units(self):
        with pytest.raises(ValueError):
            fpdf.svg.resolve_angle("1 fake")

    @pytest.mark.parametrize("angle", ["a", "", "deg"])
    def test_resolve_angle_without_a_number(self, angle):
        with pytest.raises(ValueError, match="as an angle"):
            fpdf.svg.resolve_angle(angle)

    @pytest.mark.parametrize(
        "unit, lowercase",
        [("DEG", "deg"), ("Rad", "rad"), ("TURN", "turn"), ("Grad", "grad")],
    )
    def test_resolve_angle_units_are_case_insensitive(self, unit, lowercase):
        assert fpdf.svg.resolve_angle(f"45{unit}") == fpdf.svg.resolve_angle(
            f"45{lowercase}"
        )

    @pytest.mark.parametrize(
        "unit", ["PX", "Pt", "IN", "CM", "MM", "PC", "Q", "q", "Px"]
    )
    def test_resolve_length_units_are_case_insensitive(self, unit):
        assert fpdf.svg.resolve_length(f"10{unit}") == fpdf.svg.resolve_length(
            f"10{unit.lower()}"
        )

    @pytest.mark.parametrize("unit", ["Q", "q", "PX", "Mm"])
    def test_resolve_length_default_unit_in_any_case(self, unit):
        assert fpdf.svg.resolve_length(
            "10", default_unit=unit
        ) == fpdf.svg.resolve_length(f"10{unit.lower()}")

    def test_resolve_angle_default_unit_in_any_case(self):
        assert fpdf.svg.resolve_angle(
            "45", default_unit="DEG"
        ) == fpdf.svg.resolve_angle("45deg")

    def test_svg_lengths_in_uppercase_units(self):
        # the units of CSS are case-insensitive, also those relative to the font size
        def draw(width, height):
            svg = fpdf.svg.SVGObject(
                '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
                f'<g font-size="10px"><rect width="{width}" height="{height}"/></g>'
                "</svg>"
            )
            rect = svg.base_group.path_items[0].path_items[0]
            return rect.bounding_box(fpdf.drawing.Point(0, 0))[0]

        assert draw("10PX", "2EM") == draw("10px", "2em")
        assert draw("10PX", "3EX") == draw("10px", "3ex")
        assert draw("1IN", "2.54CM") == draw("1in", "2.54cm")

    @pytest.mark.parametrize(
        "name", [pytest.param(name, id=name) for name in fpdf.svg.angle_units]
    )
    def test_resolve_good_angle_units(self, name):
        computed = fpdf.svg.resolve_angle(f"  1 {name} ")
        assert isinstance(computed, float)


def test_xmlns_lookup_failure():
    result = fpdf.svg.xmlns("this is not a real xml namespace", "rect")
    assert result == "rect"


def test_optional_converter():
    canary = object()
    conv = fpdf.svg.optional(object(), converter=lambda val: canary)
    assert conv is canary


@pytest.mark.parametrize(
    "color, rgba",
    [
        # as in the social preview images of react-window
        ("oklch(62.8% 0.2577 29.23)", (1, 0, 0, None)),
        ("oklab(0.452 -0.0325 -0.3115)", (0, 0, 1, None)),
        ("OKLCH(86.6% 0.295 142.5)", (0, 1, 0, None)),
        ("oklch(100% 0 none / 25%)", (1, 1, 1, 0.25)),
        ("oklch(0% 0 0 / 0.5)", (0, 0, 0, 0.5)),
        # "none" is 0: without chroma, a gray
        ("oklch(60% none 120)", (0.5, 0.5, 0.5, None)),
        # outside sRGB, the color is clipped
        ("oklab(50% 100% -100%)", (0.8, 0, 1, None)),
        # an alpha of "none" is 0
        ("oklch(50% 0.1 30 / none)", (0.58, 0.29, 0.25, 0)),
        # a negative chroma is 0, a gray
        ("oklch(60% -0.2 30)", (0.5, 0.5, 0.5, None)),
        # the lightness is clamped, and 0 and 1 are black and white
        ("oklab(100% 0.2 0.1)", (1, 1, 1, None)),
        ("oklab(120% 0 0)", (1, 1, 1, None)),
        ("oklch(0% 0.3 140)", (0, 0, 0, None)),
        ("oklab(-5% 0.1 0)", (0, 0, 0, None)),
    ],
)
def test_svgcolor_oklab_and_oklch(color, rgba):
    result = fpdf.svg.svgcolor(color)
    assert (result.r, result.g, result.b) == pytest.approx(rgba[:3], abs=0.01)
    assert result.a == rgba[3]


class TestSVGPathParsing:
    @pytest.mark.parametrize("path, result", parameters.svg_path_directives)
    def test_parsing_all_directives(self, path, result):
        pdf_path = fpdf.drawing.PaintedPath()

        fpdf.svg.svg_path_converter(pdf_path, path)

        assert result == pdf_path._root_graphics_context.path_items

    @pytest.mark.parametrize("path, result", parameters.svg_path_implicit_directives)
    def test_parsing_all_implicit_directives(self, path, result):
        pdf_path = fpdf.drawing.PaintedPath()

        fpdf.svg.svg_path_converter(pdf_path, path)

        assert result == pdf_path._root_graphics_context.path_items

    @pytest.mark.parametrize("path, result", parameters.svg_path_edge_cases)
    def test_parsing_edge_cases(self, path, result):
        pdf_path = fpdf.drawing.PaintedPath()

        fpdf.svg.svg_path_converter(pdf_path, path)

        assert result == pdf_path._root_graphics_context.path_items

    def test_bad_path_start(self):
        pdf_path = fpdf.drawing.PaintedPath()
        with pytest.raises(ValueError):
            fpdf.svg.svg_path_converter(pdf_path, "L 1 2")
        with pytest.raises(ValueError):
            fpdf.svg.svg_path_converter(pdf_path, "C 1 2 3 4 5 6")
        with pytest.raises(ValueError):
            fpdf.svg.svg_path_converter(pdf_path, "Q 1 2 3 4")
        with pytest.raises(ValueError):
            fpdf.svg.svg_path_converter(pdf_path, "A 1 2 0 1 0 4 5")
        with pytest.raises(ValueError):
            fpdf.svg.svg_path_converter(pdf_path, "L 1 2 L 3")

    @pytest.mark.parametrize(
        "start, repeated, count, end",
        [
            # an invalid arc flag, then many numbers
            ("M0 0 L10 0 A5 5 0 2", " 1", 50_000, ""),
            # many arcs, then an invalid arc flag
            ("M0 0", " A5 5 0 0 1 3 3", 5_000, " A5 5 0 2"),
            # a lineto without its last number
            ("M0 0 L", " 1 2", 50_000, " 3"),
        ],
    )
    def test_path_error_found_in_one_pass(self, start, repeated, count, end):
        # the error is found by reading the path data forward once
        pdf_path = fpdf.drawing.PaintedPath()
        fpdf.svg.svg_path_converter(pdf_path, start + repeated * count + end)
        items = pdf_path._root_graphics_context.path_items
        assert len(items) == (2 if repeated == " 1" else count + 1)

    @pytest.mark.parametrize("path, expected", parameters.svg_path_render_tests)
    def test_rendering_smooth_curves(self, path, expected):
        pdf_path = fpdf.drawing.PaintedPath()

        fpdf.svg.svg_path_converter(pdf_path, path)

        resource_catalog = fpdf.output.ResourceCatalog()
        style = fpdf.drawing.GraphicsStyle()
        first_point = fpdf.drawing.Point(0, 0)
        start = fpdf.drawing.Move(first_point)

        result = pdf_path.render(resource_catalog, style, start, first_point)[0]

        # The operators must match exactly, the numbers up to their last rounded
        # digit, which can differ between environments.
        def split(rendered):
            numbers, operators = [], []
            for token in rendered.split():
                try:
                    numbers.append(float(token))
                except ValueError:
                    operators.append(token)
            return numbers, operators

        actual_numbers, actual_operators = split(result)
        expected_numbers, expected_operators = split(expected)
        assert actual_operators == expected_operators
        assert actual_numbers == pytest.approx(expected_numbers, abs=1.1e-4, rel=0)


@pytest.mark.parametrize("shape, output, guard", parameters.test_svg_shape_tags)
def test_svg_shape_conversion(shape, output, guard):
    xml = parse_xml_str(shape)
    converter = getattr(fpdf.svg.ShapeBuilder, xml.tag)

    with guard:
        path = converter(xml)
        assert output == path._root_graphics_context.path_items


@pytest.mark.parametrize("shape, output", parameters.test_svg_shape_tags_with_viewport)
def test_svg_shape_conversion_with_viewport(shape, output):
    xml = parse_xml_str(shape)
    converter = getattr(fpdf.svg.ShapeBuilder, xml.tag)
    path = converter(xml, viewport=(200, 100))
    assert output == path._root_graphics_context.path_items


def test_svg_shape_percent_lengths_of_the_svg_size():
    # as python-barcode writes it: without a viewBox, the size of the <svg>
    svg = fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="25.28mm" height="23.764mm">'
        '<rect width="100%" height="100%" style="fill:white"/></svg>'
    )
    rect = svg.base_group.path_items[0]._root_graphics_context.path_items[1]
    assert (rect.size.x, rect.size.y) == (svg.width, svg.height)


@pytest.mark.parametrize(
    "svg, kwargs, rect_size",
    [
        # the viewport of the percentages of the shapes is the resolved size
        pytest.param(
            '<svg width="50%" height="50%"><rect width="100%" height="100%"/></svg>',
            {},
            (100, 40),
            id="percentage-size",
        ),
        pytest.param(
            '<svg><rect width="100%" height="50%"/></svg>',
            {"ignore_svg_top_attrs": True},
            (200, 40),
            id="ignored-top-attributes",
        ),
        # unchanged with a size, as with a viewBox
        pytest.param(
            '<svg width="60" height="30"><rect width="100%" height="100%"/></svg>',
            {},
            (60, 30),
            id="absolute-size",
        ),
        pytest.param(
            '<svg width="50%" viewBox="0 0 20 10"><rect width="100%" height="50%"/></svg>',
            {},
            (20, 5),
            id="viewbox",
        ),
    ],
)
def test_svg_shape_percentages_of_a_percentage_sized_svg(svg, kwargs, rect_size):
    svg_obj = fpdf.svg.SVGObject(
        svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    )
    _, _, group = svg_obj.transform_to_rect_viewport(1, 200, 80, **kwargs)
    while not isinstance(group, fpdf.drawing.PaintedPath):
        group = group.path_items[0]
    rect = group._root_graphics_context.path_items[-1]
    assert (rect.size.x, rect.size.y) == rect_size


def test_svg_image_with_a_percentage_width_keeps_a_circle_round():
    # FPDF.image() must not give the SVG a viewBox from a width that is a percentage:
    # the percentage of the radius is of the size it is placed at
    pdf = fpdf.FPDF(unit="pt")
    pdf.compress = False
    pdf.add_page()
    pdf.image(
        b'<svg xmlns="http://www.w3.org/2000/svg" width="50%" height="40">'
        b'<circle cx="20" cy="20" r="10%"/></svg>',
        x=0,
        y=0,
        w=200,
        h=80,
    )
    output = bytes(pdf.output()).decode("latin-1")
    # the curves of the circle: its extent is the same in both directions, twice the
    # radius, a tenth of the diagonal of the size it is placed at
    curves = re.findall(r"([-\d. ]+) c\b", output)
    coordinates = [float(value) for curve in curves for value in curve.split()]
    xs, ys = coordinates[0::2], coordinates[1::2]
    diameter = 2 * 0.1 * ((200**2 + 80**2) / 2) ** 0.5
    assert max(xs) - min(xs) == pytest.approx(diameter, abs=0.01)
    assert max(ys) - min(ys) == pytest.approx(diameter, abs=0.01)


def test_svg_shape_percent_lengths_in_a_symbol_are_of_its_viewbox():
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100" '
        'viewBox="0 0 200 100"><defs><symbol id="s" viewBox="0 0 20 10">'
        '<rect width="100%" height="50%"/></symbol></defs>'
        '<use href="#s" width="20" height="10"/></svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    # a rectangle of the viewBox of the symbol, not of the one of the <svg>
    assert " 0 0 20 5 re" in output


@pytest.mark.parametrize(
    "content",
    [
        '<use href="#g"/>',
        '<g><use href="#g"/></g>',
        '<use href="#r"/>',
    ],
)
def test_svg_shape_percent_lengths_in_a_symbol_through_references(content):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100" '
        'viewBox="0 0 200 100">'
        '<defs><rect id="r" width="100%" height="50%"/>'
        '<g id="g"><use href="#r"/></g>'
        f'<symbol id="s" viewBox="0 0 20 10">{content}</symbol></defs>'
        '<use href="#s" width="20" height="10"/></svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    assert " 0 0 20 5 re" in output
    assert " 0 0 200 50 re" not in output


@pytest.mark.parametrize("unit", ["pt", "mm", "cm", "in"])
@pytest.mark.parametrize("viewbox", ["0 0 100 100", "-50 -50 100 100", "20 30 100 100"])
def test_svg_viewbox_origin_in_the_units_of_the_document(unit, viewbox):
    # The corner of the viewBox is the corner of the SVG, whatever the unit
    pdf = fpdf.FPDF(unit=unit)
    svg = fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
        f'viewBox="{viewbox}"><rect width="1" height="1"/></svg>'
    )
    _, _, group = svg.transform_to_page_viewport(pdf)
    x0, y0, size, _ = (float(value) for value in viewbox.split())

    def apply(point_x, point_y):
        transform = group.transform
        return (
            transform.a * point_x + transform.c * point_y + transform.e,
            transform.b * point_x + transform.d * point_y + transform.f,
        )

    # 100 user units are 100 pt wide, in the units of the document
    assert apply(x0, y0) == pytest.approx((0, 0))
    assert apply(x0 + size, y0 + size) == pytest.approx((100 / pdf.k, 100 / pdf.k))


@pytest.mark.parametrize("unit", ["pt", "mm", "cm", "in"])
def test_svg_viewbox_alignment_in_the_units_of_the_document(unit):
    # a square viewBox in a 100 x 50 pt SVG is centered, in any unit of the document
    pdf = fpdf.FPDF(unit=unit)
    svg = fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50" '
        'viewBox="0 0 50 50"><rect width="1" height="1"/></svg>'
    )
    _, _, group = svg.transform_to_page_viewport(pdf)
    transform = group.transform
    scale = pdf.k
    assert (transform.a * scale, transform.d * scale) == pytest.approx((1, 1))
    assert (transform.e * scale, transform.f * scale) == pytest.approx((25, 0))


class TestSVGAttributeConversion:
    @pytest.mark.parametrize(
        "transform, expected, guard", parameters.test_svg_transforms
    )
    def test_svg_transform_conversion(self, transform, expected, guard):
        with guard:
            result = fpdf.svg.convert_transforms(transform)
            assert result == pytest.approx(expected)

    @pytest.mark.parametrize("svg_file", parameters.test_svg_transform_documents)
    def test_svg_transform_conversion_visual(self, tmp_path, svg_file):
        # this only tests the SVG 1.1 transforms for now because the 2.0 transforms do not seem to be widely supported?
        svg = fpdf.svg.SVGObject.from_file(svg_file)

        pdf = fpdf.FPDF(unit="pt", format=(svg.width, svg.height))
        pdf.set_margin(0)
        pdf.add_page()

        svg.draw_to_page(pdf)

        assert_pdf_equal(
            pdf, GENERATED_PDF_DIR / "transforms" / f"{svg_file.stem}.pdf", tmp_path
        )

    def test_svg_transform_exponents_render_like_decimals(self, tmp_path):
        pdfs = []
        for transform in ("translate(1e1,2E1) scale(2e0)", "translate(10,20) scale(2)"):
            svg = (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
                f'<rect x="5" y="5" width="10" height="10" transform="{transform}"/>'
                "</svg>"
            )
            pdf = fpdf.FPDF()
            pdf.add_page()
            pdf.image(BytesIO(svg.encode()), x=10, y=10, w=50, h=50)
            pdfs.append(pdf)

        assert_pdf_equal(pdfs[0], pdfs[1], tmp_path)

    @pytest.mark.parametrize(
        "element, expected, guard", parameters.test_svg_attribute_conversion
    )
    def test_attribute_conversion(self, element, expected, guard):
        xml = parse_xml_str(element)

        stylable = fpdf.drawing.PaintedPath()
        with guard:
            fpdf.svg.apply_styles(stylable, xml)
            assert_style_match(stylable.style, expected)


class TestSVGObject:
    def test_scientific_length_attributes(self):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="1e2pt" height="5e1pt">'
            '<rect x="1e1pt" y="2E0pt" width="8e1pt" height="4.8e1pt" />'
            "</svg>"
        )
        assert svg.width == pytest.approx(100)
        assert svg.height == pytest.approx(50)
        pdf = fpdf.FPDF(unit="pt", format=(100, 50))
        pdf.set_margin(0)
        pdf.add_page()
        svg.draw_to_page(pdf)
        assert pdf.output().startswith(b"%PDF-")

    def test_bad_root_tag(self):
        notsvg = """<sometag></sometag>"""

        with pytest.raises(ValueError):
            fpdf.svg.SVGObject(notsvg)

    @pytest.mark.parametrize(
        "svg_data, expected_dim, expected_tf, guard", parameters.svg_shape_info_tests
    )
    def test_document_shape_info(self, svg_data, expected_dim, expected_tf, guard):
        pdf = fpdf.FPDF(unit="pt", format=(10, 10))
        pdf.set_margin(0)
        pdf.add_page()

        with guard:
            svg = fpdf.svg.SVGObject(svg_data)
            width, height, base_group = svg.transform_to_page_viewport(pdf)

            assert (width, height) == pytest.approx(expected_dim)
            assert base_group.transform == pytest.approx(expected_tf)

    @pytest.mark.parametrize(
        "font_size, expected", [('font-size="20px"', 15), ('style="font-size:9pt"', 9)]
    )
    def test_document_size_em_root_font_size(self, font_size, expected):
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="1em" height="2em" {font_size}/>'
        )
        assert (svg.width, svg.height) == (expected, 2 * expected)

    @pytest.mark.parametrize(
        "shape, expected",
        [
            ('<g font-size="10"><rect width="2em" height="1ex"/></g>', (0, 0, 20, 5)),
            ('<rect width="2em" height="1em" style="font-size:9pt"/>', (0, 0, 18, 9)),
            (
                '<g font-size="10"><g font-size="2em"><rect x="1em" width="1em" height="1em"/></g></g>',
                (20, 0, 20, 20),
            ),
            ('<rect width="1em" height="1ex"/>', (0, 0, 12, 6)),  # 16px
        ],
    )
    def test_shape_em_lengths_use_font_size(self, shape, expected):
        # as in CSS, em and ex in the lengths of a shape are relative to its font size
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg">{shape}</svg>'
        )
        group = svg.base_group
        while not isinstance(group.path_items[0], fpdf.drawing.PaintedPath):
            group = group.path_items[0]
        rect = group.path_items[0]._root_graphics_context.path_items[1]
        assert (rect.org.x, rect.org.y, rect.size.x, rect.size.y) == pytest.approx(
            expected
        )

    def test_clipping_path_em_lengths_use_font_size(self):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg"><clipPath id="c">'
            '<rect font-size="40" width="1em" height="1ex"/></clipPath>'
            '<rect width="5" height="5" clip-path="url(#c)"/></svg>'
        )
        rect = svg.cross_references["#c"]._root_graphics_context.path_items[1]
        assert (rect.size.x, rect.size.y) == pytest.approx((40, 20))

    @pytest.mark.parametrize("root, use", [("", "40"), (' font-size="20"', "2em")])
    def test_clipping_path_use_em_lengths_use_its_font_size(self, root, use):
        # the shape a <use> in a <clipPath> references inherits the font size of the <use>
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg"{root}><defs>'
            '<rect id="r" width="1em" height="1ex"/></defs><clipPath id="c">'
            f'<use href="#r" font-size="{use}"/></clipPath>'
            '<rect width="5" height="5" clip-path="url(#c)"/></svg>'
        )
        rect = svg.cross_references["#c"]._root_graphics_context.path_items[1]
        assert (rect.size.x, rect.size.y) == pytest.approx((40, 20))

    def test_clipping_path_polygon(self):
        # a <polygon> has no em or ex lengths to resolve
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg"><clipPath id="c">'
            '<polygon points="0,0 10,0 10,10"/></clipPath>'
            '<rect width="5" height="5" clip-path="url(#c)"/></svg>'
        )
        points = svg.cross_references["#c"]._root_graphics_context.path_items
        assert [(p.pt.x, p.pt.y) for p in points[:3]] == [(0, 0), (10, 0), (10, 10)]

    def test_defs_em_lengths_use_font_size(self):
        # a shape in <defs> inherits the font size of the root, like a sibling of <defs>
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink" font-size="40">'
            '<defs><rect id="r" width="1em" height="1ex"/></defs>'
            '<use xlink:href="#r"/><rect width="1em" height="1ex"/></svg>'
        )
        used, sibling = (
            item._root_graphics_context.path_items[1]
            for item in (
                svg.cross_references["#r"],
                svg.base_group.path_items[1],
            )
        )
        assert (used.size.x, used.size.y) == pytest.approx((40, 20))
        assert (sibling.size.x, sibling.size.y) == pytest.approx((40, 20))

    @pytest.mark.parametrize(
        "content",
        [
            '<defs><g id="r"><rect width="1em" height="1ex"/></g></defs>',
            '<defs><symbol id="r"><rect width="1em" height="1ex"/></symbol></defs>',
            '<defs><switch id="r"><rect width="1em" height="1ex"/></switch></defs>',
            '<defs><a id="r"><rect width="1em" height="1ex"/></a></defs>',
            '<symbol id="r"><rect width="1em" height="1ex"/></symbol>',
        ],
    )
    def test_grouped_defs_em_lengths_use_font_size(self, content):
        # a shape in a group or a symbol that is only drawn by a <use> also
        # inherits the font size of the root
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" font-size="40">'
            f'{content}<use href="#r"/></svg>'
        )
        group = svg.cross_references["#r"]
        rect = group.path_items[0]._root_graphics_context.path_items[1]
        assert (rect.size.x, rect.size.y) == pytest.approx((40, 20))

    @pytest.mark.parametrize(
        "content, sizes",
        [
            (
                '<g font-size="40"><rect font-size="inherit" width="1em" height="1ex"/></g>',
                [(40, 20)],
            ),
            (
                (
                    '<g font-size="40"><g font-size="inherit">'
                    '<rect width="1em" height="1ex"/></g></g>'
                ),
                [(40, 20)],
            ),
            # nothing to inherit: the initial value, medium
            ('<rect font-size="inherit" width="1em" height="1ex"/>', [(12, 6)]),
            # the copy of a <use> inherits the font size of the <use>
            (
                (
                    '<defs><rect id="r" width="1em" height="1ex"/></defs>'
                    '<use href="#r" font-size="40"/>'
                ),
                [(40, 20)],
            ),
            (
                (
                    '<defs><rect id="r" width="1em" height="1ex"/></defs>'
                    '<g font-size="40"><use href="#r"/></g><use href="#r"/>'
                ),
                [(40, 20), (12, 6)],
            ),
            (
                (
                    '<defs><g id="r"><rect width="1em" height="1ex"/></g></defs>'
                    '<use href="#r" font-size="2em"/>'
                ),
                [(24, 12)],
            ),
            # also in a <symbol> or a <switch>, or through another <use>
            (
                (
                    '<defs><symbol id="r"><rect width="1em" height="1ex"/></symbol>'
                    '</defs><use href="#r" font-size="40"/>'
                ),
                [(40, 20)],
            ),
            (
                (
                    '<defs><switch id="r"><rect width="1em" height="1ex"/></switch>'
                    '</defs><use href="#r" font-size="40"/>'
                ),
                [(40, 20)],
            ),
            (
                (
                    '<defs><rect id="r" width="1em" height="1ex"/>'
                    '<use id="u" href="#r"/></defs><use href="#u" font-size="40"/>'
                ),
                [(40, 20)],
            ),
        ],
    )
    def test_em_lengths_with_inherited_or_use_font_size(self, content, sizes):
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg">{content}</svg>'
        )

        def rect_sizes(group):
            for item in group.path_items:
                if isinstance(item, fpdf.drawing.PaintedPath):
                    rect = item._root_graphics_context.path_items[1]
                    yield (rect.size.x, rect.size.y)
                else:
                    yield from rect_sizes(item)

        actual_sizes = list(rect_sizes(svg.base_group))
        assert len(actual_sizes) == len(sizes)
        for actual, expected in zip(actual_sizes, sizes):
            assert actual == pytest.approx(expected)

    def test_text_font_size_inherit(self):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<g font-size="40"><text y="10" font-size="inherit">a</text></g>'
            '<text y="20" font-size="inherit">b</text></svg>'
        )
        svg.draw_to_page(pdf)
        contents = bytes(pdf.output())
        assert re.findall(rb"/F\d+ ([\d.]+) Tf", contents) == [b"40", b"12"]

    def test_line_em_lengths_use_font_size(self):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<line x2="1ex" y2="1em" font-size="20" stroke="red"/></svg>'
        )
        line = svg.base_group.path_items[0]._root_graphics_context.path_items
        assert (line[1].pt.x, line[1].pt.y) == pytest.approx((10, 20))

    @pytest.mark.parametrize(
        "size", ['width="auto" height="auto"', 'width="AUTO"', 'height=" auto "']
    )
    def test_document_size_auto(self, size):
        # as Figma writes it: sized like an <svg> without width and height
        svg_data = (
            f'<svg xmlns="http://www.w3.org/2000/svg" {size} viewBox="0 0 24 16"/>'
        )
        svg = fpdf.svg.SVGObject(svg_data)
        assert (svg.width, svg.height) == (None, None)

        pdf = fpdf.FPDF()
        pdf.add_page()
        info = pdf.image(BytesIO(svg_data.encode()), w=48)
        assert (info.rendered_width, info.rendered_height) == pytest.approx((48, 32))

    @pytest.mark.parametrize("whitespace", ["100% ", " 100%", " 100% ", "100%\n"])
    def test_document_shape_info_percent_surrounded_by_whitespace(self, whitespace):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg"'
            f' width="{whitespace}" height="{whitespace}" viewBox="0 0 10 10"></svg>'
        )

        svg = fpdf.svg.SVGObject(svg_data)

        assert isinstance(svg.width, fpdf.svg.Percent)
        assert isinstance(svg.height, fpdf.svg.Percent)
        assert svg.width == pytest.approx(100)
        assert svg.height == pytest.approx(100)

    @pytest.mark.parametrize(
        "rect_attributes, expected",
        [
            # as in the logo of APIAuto
            (
                'style="transform: matrix(4,0,0,4,93,749)"',
                fpdf.drawing.Transform(4, 0, 0, 4, 93, 749),
            ),
            ('class="a"', fpdf.drawing.Transform.translation(3, 6)),
            # the CSS property wins over the attribute
            (
                'transform="scale(3)" style="transform: scale(2)"',
                fpdf.drawing.Transform.scaling(2),
            ),
            (
                'transform="scale(3)" style="transform: none"',
                fpdf.drawing.Transform.identity(),
            ),
        ],
    )
    def test_svg_transform_css_property(self, rect_attributes, expected):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg">'
            "<style>.a { transform: translate(4px, 8px) }</style>"
            f'<rect {rect_attributes} width="5" height="5"/></svg>'
        )
        rect = svg.base_group.path_items[0]
        assert rect.transform == pytest.approx(expected)

    @pytest.mark.parametrize(
        "inner_attributes, expected",
        [
            ("", None),
            ('transform="translate(5, 0)"', fpdf.drawing.Transform.translation(5, 0)),
        ],
    )
    def test_svg_transform_css_property_not_inherited(self, inner_attributes, expected):
        # as in CSS, the transform of a group applies once, through the group
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg"><g style="transform: scale(2)">'
            f'<g {inner_attributes}><rect width="5" height="5"/></g></g></svg>'
        )
        outer = svg.base_group.path_items[0]
        inner = outer.path_items[0]
        assert outer.transform == pytest.approx(fpdf.drawing.Transform.scaling(2))
        assert inner.transform == (
            None if expected is None else pytest.approx(expected)
        )

    def test_svg_transform_css_property_of_image(self):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<image href="image.png" width="5" height="5" style="transform: scale(2)"/>'
            "</svg>"
        )
        wrapper = svg.base_group.path_items[0]
        assert isinstance(wrapper, fpdf.drawing.GraphicsContext)
        assert wrapper.transform == pytest.approx(fpdf.drawing.Transform.scaling(2))

    @pytest.mark.parametrize("svg_file", parameters.test_svg_sources)
    def test_svg_conversion(self, tmp_path, svg_file):
        svg = fpdf.svg.SVGObject.from_file(svg_file)

        pdf = fpdf.FPDF(unit="pt", format=(svg.width, svg.height))
        pdf.set_margin(0)
        pdf.add_page()

        svg.draw_to_page(pdf)

        assert_pdf_equal(pdf, GENERATED_PDF_DIR / f"{svg_file.stem}.pdf", tmp_path)

    @pytest.mark.parametrize("svg_file", parameters.test_svg_sources[0:1])
    def test_draw_to_page_offset(self, tmp_path, svg_file):
        svg = fpdf.svg.SVGObject.from_file(svg_file)

        pdf = fpdf.FPDF(unit="pt", format=(svg.width, svg.height))
        pdf.set_margin(0)
        pdf.add_page()

        svg.draw_to_page(pdf, x=5, y=5)

        assert_pdf_equal(
            pdf, GENERATED_PDF_DIR / f"{svg_file.stem}-offset.pdf", tmp_path
        )

    def test_path_def(self):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink">'
            '<defs><path id="path" d="M 0 0 L 1 2 Z"/></defs></svg>'
        )
        fpdf.svg.SVGObject(svg_data)

    @pytest.mark.parametrize("path_data", ["", "  "])
    def test_path_empty_data(self, path_data):
        # Empty path data disables rendering of the path, like a missing "d"
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            f'<path d="{path_data}"/><path/></svg>'
        )
        svg = fpdf.svg.SVGObject(svg_data)
        empty, missing = svg.base_group.path_items
        assert not empty._root_graphics_context.path_items
        assert not missing._root_graphics_context.path_items

    def test_path_not_starting_with_move(self):
        svg_data = '<svg xmlns="http://www.w3.org/2000/svg"><path d="L 1 2"/></svg>'
        with pytest.raises(ValueError, match="must start with a moveto"):
            fpdf.svg.SVGObject(svg_data)

    def test_nested_defs(self, caplog):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg"><defs><defs>'
            '<clipPath id="clip"><rect width="5" height="5"/></clipPath>'
            '<rect id="square" width="5" height="5"/></defs></defs>'
            '<rect width="10" height="10" clip-path="url(#clip)"/></svg>'
        )
        with caplog.at_level("WARNING"):
            svg = fpdf.svg.SVGObject(svg_data)
        assert "Ignoring" not in caplog.text
        assert "#square" in svg.cross_references
        clipping_path = svg.base_group.path_items[0].clipping_path
        assert clipping_path is svg.cross_references["#clip"]

    def test_bad_xref(self):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink">'
            '<use transform="rotate(45)"/></svg>'
        )
        with pytest.raises(ValueError):
            fpdf.svg.SVGObject(svg_data)

    def test_missing_xref(self, caplog):
        # As in the matplotlib charts of the RapidFuzz docs, which use the glyph
        # of a space that was removed when they were minified
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink">'
            '<use xlink:href="#missing"/><rect width="10" height="10"/></svg>'
        )
        with caplog.at_level("WARNING"):
            svg = fpdf.svg.SVGObject(svg_data)
        assert "Ignoring <use> of nonexistent ref id #missing" in caplog.text
        use, rect = svg.base_group.path_items
        assert isinstance(use, fpdf.drawing.GraphicsContext) and not use.path_items
        assert isinstance(rect, fpdf.drawing.PaintedPath)

    def test_svg_without_xmlns_with_unsupported_tag(self, caplog):
        # Older and hand-written SVG files often omit the xmlns declaration
        svg_data = (
            '<svg width="10" height="10"><title>A square</title>'
            '<rect width="10" height="10"/></svg>'
        )
        with caplog.at_level("WARNING"):
            svg = fpdf.svg.SVGObject(svg_data)
        assert "Ignoring unsupported SVG tag: <title>" in caplog.text
        assert len(svg.base_group.path_items) == 1

    @pytest.mark.parametrize(
        "css, style, fill",
        [
            (".a { fill: red !important }", "fill: blue", "#f00"),
            (".a { fill: red !important }", "fill: blue !important", "#00f"),
            (".a { fill: red !important } .a { fill: blue }", "", "#f00"),
            (".a { fill: red }", "fill: blue", "#00f"),
            # a property declared twice in one rule or style attribute
            ("", "fill: red !important; fill: blue", "#f00"),
            (".a { fill: red !important; fill: blue }", "", "#f00"),
            ("", "fill: red !important; fill: blue !important", "#00f"),
        ],
    )
    def test_svg_css_important(self, css, style, fill):
        # an !important declaration of a stylesheet wins over a normal inline one
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg"><style>{css}</style>'
            f'<rect class="a" style="{style}" width="10" height="10"/></svg>'
        )
        rect = svg.base_group.path_items[0]
        assert rect.style.fill_color == fpdf.drawing.color_from_hex_string(fill)

    @pytest.mark.parametrize(
        "body",
        [
            '<rect width="5" height="5" color="red" fill="currentColor"/>',
            '<g color="red"><rect width="5" height="5" fill="currentColor"/></g>',
            '<g color="red" fill="currentColor"><rect width="5" height="5"/></g>',
            '<g style="color: red"><path d="M0 0h5v5z" fill="currentColor"/></g>',
            '<text y="9" color="red" fill="currentColor">a</text>',
            '<text y="9" color="red">a<tspan fill="currentColor">b</tspan></text>',
        ],
    )
    def test_svg_current_color_uses_color_property(self, body):
        # as icon sets write them: fill="currentColor" takes the color property
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">{body}</svg>'
        ).draw_to_page(pdf)
        assert "1 0 0 rg" in bytes(pdf.output()).decode("latin-1")

    @pytest.mark.parametrize(
        "body, color",
        [
            # an inherited currentColor takes the color of the element that uses it
            (
                (
                    '<g color="red" fill="currentColor">'
                    '<rect color="blue" width="5" height="5"/></g>'
                ),
                "0 0 1 rg",
            ),
            (
                (
                    '<g color="red" stroke="currentColor" fill="none">'
                    '<path color="blue" d="M0 0h5v5z"/></g>'
                ),
                "0 0 1 RG",
            ),
            (
                (
                    '<g color="red" fill="currentColor">'
                    '<g color="blue"><rect width="5" height="5"/></g></g>'
                ),
                "0 0 1 rg",
            ),
            # also for text and a <tspan>
            (
                (
                    '<g color="red" fill="currentColor">'
                    '<text color="blue" y="9">a</text></g>'
                ),
                "0 0 1 rg",
            ),
            (
                (
                    '<text color="red" fill="currentColor" y="9">'
                    'a<tspan color="blue">b</tspan></text>'
                ),
                "0 0 1 rg",
            ),
            # also through a <switch>
            (
                (
                    '<switch color="red" fill="currentColor">'
                    '<rect color="blue" width="5" height="5"/></switch>'
                ),
                "0 0 1 rg",
            ),
            (
                (
                    '<g color="red" fill="currentColor"><switch fill="inherit">'
                    '<rect color="blue" width="5" height="5"/></switch></g>'
                ),
                "0 0 1 rg",
            ),
            # an explicit fill="inherit" inherits the keyword, like an omitted fill
            (
                (
                    '<g color="red" fill="currentColor">'
                    '<rect color="blue" fill="inherit" width="5" height="5"/></g>'
                ),
                "0 0 1 rg",
            ),
            (
                (
                    '<g color="red" fill="currentColor"><g color="blue" fill="inherit">'
                    '<rect width="5" height="5"/></g></g>'
                ),
                "0 0 1 rg",
            ),
            (
                (
                    '<g color="red" fill="currentColor">'
                    '<text color="blue" fill="inherit" y="9">a</text></g>'
                ),
                "0 0 1 rg",
            ),
            # a color of inherit or currentColor is the color of the parent
            (
                (
                    '<g color="red"><g color="inherit">'
                    '<rect width="5" height="5" fill="currentColor"/></g></g>'
                ),
                "1 0 0 rg",
            ),
            (
                (
                    '<g color="red"><g color="currentColor">'
                    '<rect width="5" height="5" fill="currentColor"/></g></g>'
                ),
                "1 0 0 rg",
            ),
        ],
    )
    def test_svg_current_color_inheritance(self, body, color):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        pdf.set_fill_color(0, 255, 0)
        pdf.set_draw_color(0, 255, 0)
        fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">{body}</svg>'
        ).draw_to_page(pdf)
        assert color in bytes(pdf.output()).decode("latin-1")

    @pytest.mark.parametrize("color", ['color="red"', 'style="color: red"'])
    def test_svg_current_color_in_pattern(self, color):
        # the contents of a <pattern> inherit the color of its ancestors
        pdf = fpdf.FPDF()
        pdf.add_page()
        fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" {color}>'
            '<pattern id="p" width="10" height="10" patternUnits="userSpaceOnUse">'
            '<rect width="10" height="10" fill="currentColor"/></pattern>'
            '<rect width="10" height="10" fill="url(#p)"/></svg>'
        ).draw_to_page(pdf)
        streams = re.findall(
            rb"/FlateDecode.*?stream\r?\n(.*?)\r?\nendstream", bytes(pdf.output()), re.S
        )
        assert b"1 0 0 rg" in b"".join(zlib.decompress(stream) for stream in streams)

    def test_svg_current_color_without_color_property(self):
        # with no color property in the SVG, currentColor keeps the color of the FPDF
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        pdf.set_fill_color(0, 0, 255)
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            '<rect width="5" height="5" fill="currentColor"/></svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert "0 0 1 rg" in output and "1 0 0 rg" not in output

    @pytest.mark.parametrize(
        "clip_path", ['clip-path="none"', 'style="clip-path: none"']
    )
    def test_svg_clip_path_none(self, clip_path):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            f'<rect width="10" height="10" {clip_path}/></svg>'
        )
        svg = fpdf.svg.SVGObject(svg_data)
        assert svg.base_group.path_items[0].clipping_path is None

    @pytest.mark.parametrize(
        "clip_id, reference",
        [
            ("clip-1", "url(#clip-1)"),
            ("clip.a", "url(#clip.a)"),
            ("clip1", 'url("#clip1")'),
        ],
    )
    def test_svg_clip_path_reference(self, clip_id, reference):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<defs><clipPath id="clip"><rect width="1" height="1"/></clipPath>'
            f'<clipPath id="{clip_id}"><rect width="5" height="5"/></clipPath></defs>'
            f'<rect width="10" height="10" clip-path=\'{reference}\'/></svg>'
        )
        svg = fpdf.svg.SVGObject(svg_data)
        clipping_path = svg.base_group.path_items[0].clipping_path
        assert clipping_path is svg.cross_references["#" + clip_id]

    @pytest.mark.parametrize(
        "svg_body",
        [
            # as written by Adobe Illustrator
            (
                '<g><clipPath id="clip"><rect width="5" height="5"/></clipPath>'
                '<rect width="10" height="10" clip-path="url(#clip)"/></g>'
            ),
            (
                '<clipPath id="clip"><rect width="5" height="5"/></clipPath>'
                '<rect width="10" height="10" clip-path="url(#clip)"/>'
            ),
            # after the element it clips
            (
                '<rect width="10" height="10" clip-path="url(#clip)"/>'
                '<clipPath id="clip"><rect width="5" height="5"/></clipPath>'
            ),
            (
                '<rect width="10" height="10" clip-path="url(#clip)"/>'
                '<defs><clipPath id="clip"><rect width="5" height="5"/></clipPath>'
                "</defs>"
            ),
        ],
    )
    def test_svg_clip_path_outside_defs(self, svg_body, caplog):
        svg_data = f'<svg xmlns="http://www.w3.org/2000/svg">{svg_body}</svg>'
        with caplog.at_level("WARNING"):
            svg = fpdf.svg.SVGObject(svg_data)
        assert "Ignoring" not in caplog.text
        shape = svg.base_group.path_items[-1]
        while isinstance(shape, fpdf.drawing.GraphicsContext):
            shape = shape.path_items[-1]
        assert shape.clipping_path is svg.cross_references["#clip"]

    def test_svg_clip_path_with_path(self):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<defs><clipPath id="clip"><path d="M 0 0 H 5 V 5 H 0 Z"/></clipPath></defs>'
            '<rect width="10" height="10" clip-path="url(#clip)"/></svg>'
        )
        svg = fpdf.svg.SVGObject(svg_data)
        assert isinstance(svg.cross_references["#clip"], fpdf.drawing.ClippingPath)

    @pytest.mark.parametrize(
        "referenced",
        [
            '<rect id="SVGID_1_" width="50" height="50"/>',
            '<path id="SVGID_1_" d="M 0 0 H 50 V 50 H 0 Z"/>',
        ],
    )
    def test_svg_clip_path_with_use(self, referenced):
        # as written by Adobe Illustrator
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink"><g>'
            f"<defs>{referenced}</defs>"
            '<clipPath id="SVGID_2_"><use xlink:href="#SVGID_1_" overflow="visible"/>'
            "</clipPath>"
            '<path clip-path="url(#SVGID_2_)" d="M 0 0 L 60 60 L 0 60 Z"/></g></svg>'
        )
        svg = fpdf.svg.SVGObject(svg_data)
        clipping_path = svg.cross_references["#SVGID_2_"]
        assert isinstance(clipping_path, fpdf.drawing.ClippingPath)
        assert clipping_path.transform is None
        path = svg.base_group.path_items[0].path_items[0]
        assert path.clipping_path is clipping_path

    @pytest.mark.parametrize(
        "rect_transform, use_attributes, expected",
        [
            # translate(x, y) applies before the transform of the <use>
            (
                "",
                'x="2" y="3" transform="scale(2)"',
                fpdf.drawing.Transform.translation(2, 3)
                @ fpdf.drawing.Transform.scaling(2),
            ),
            ("", 'y="3"', fpdf.drawing.Transform.translation(0, 3)),
            # x and y are lengths, so they may have a unit
            ("", 'x="4px" y="1in"', fpdf.drawing.Transform.translation(3, 72)),
            (
                'transform="rotate(90)"',
                'x="2"',
                fpdf.drawing.Transform.rotation_d(90)
                @ fpdf.drawing.Transform.translation(2, 0),
            ),
        ],
    )
    def test_svg_clip_path_with_use_placement(
        self, rect_transform, use_attributes, expected
    ):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            f'<defs><rect id="r" width="5" height="5" {rect_transform}/>'
            f'<clipPath id="clip"><use href="#r" {use_attributes}/>'
            "</clipPath></defs></svg>"
        )
        svg = fpdf.svg.SVGObject(svg_data)
        assert svg.cross_references["#clip"].transform == expected

    @pytest.mark.parametrize(
        "clip_path_child, warning",
        [
            ('<use href="#missing"/>', "Ignoring <use> without a valid reference"),
            ("<use/>", "Ignoring <use> without a valid reference"),
            ('<use href="#g"/>', "Ignoring unsupported <clipPath> child tag: <g>"),
            ('<use href="#u"/>', "Ignoring unsupported <clipPath> child tag: <use>"),
            ("<text>A</text>", "Ignoring unsupported <clipPath> child tag: <text>"),
        ],
    )
    def test_svg_clip_path_unsupported_child(self, clip_path_child, warning, caplog):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<defs><g id="g"><rect width="5" height="5"/></g>'
            '<rect id="r" width="5" height="5"/><use id="u" href="#r"/>'
            f'<clipPath id="clip">{clip_path_child}</clipPath></defs></svg>'
        )
        with caplog.at_level("WARNING"):
            svg = fpdf.svg.SVGObject(svg_data)
        assert warning in caplog.text
        assert "#clip" not in svg.cross_references

    def test_svg_conversion_no_transparency(self, tmp_path):
        svg = fpdf.svg.SVGObject.from_file(parameters.svgfile("SVG_logo.svg"))

        pdf = fpdf.FPDF(unit="pt", format=(svg.width, svg.height))
        pdf.set_margin(0)
        pdf.allow_images_transparency = False
        pdf.add_page()

        svg.draw_to_page(pdf)

        assert_pdf_equal(
            pdf, GENERATED_PDF_DIR / "SVG_logo_notransparency.pdf", tmp_path
        )

    def test_svg_conversion_priority_styles(self, tmp_path):
        svg_file = parameters.svgfile("simple_rect.svg")

        svg = fpdf.svg.SVGObject.from_file(svg_file)

        pdf = fpdf.FPDF(unit="pt", format=(svg.width, svg.height))
        pdf.set_margin(0)
        pdf.allow_images_transparency = False
        pdf.add_page()

        svg.draw_to_page(pdf)

        assert_pdf_equal(pdf, GENERATED_PDF_DIR / f"{svg_file.stem}.pdf", tmp_path)

    @pytest.mark.parametrize(
        "fill_color, stroke_color, file_suffix", parameters.svg_current_color
    )
    def test_svg_current_color(self, tmp_path, fill_color, stroke_color, file_suffix):
        svg_file = parameters.svgfile("simple_rect_current_color.svg")

        svg = fpdf.svg.SVGObject.from_file(svg_file)

        pdf = fpdf.FPDF(unit="pt", format=(svg.width, svg.height))
        pdf.set_margin(0)
        pdf.allow_images_transparency = False
        pdf.add_page()

        if fill_color is not None:
            pdf.set_fill_color(fill_color[0], fill_color[1], fill_color[2])
        if stroke_color is not None:
            pdf.set_draw_color(stroke_color[0], stroke_color[1], stroke_color[2])
        svg.draw_to_page(pdf)

        assert_pdf_equal(
            pdf, GENERATED_PDF_DIR / f"{svg_file.stem}{file_suffix}.pdf", tmp_path
        )

    @pytest.mark.parametrize(
        "shape, operators, absent",
        [
            # the paint server does not exist: the fallback paint is used
            ('<rect width="5" height="5" fill="url(#nope) blue"/>', ["0 0 1 rg"], []),
            (
                '<rect width="5" height="5" fill="none" stroke="url(#nope) lime"/>',
                ["0 1 0 RG"],
                [],
            ),
            (
                '<rect width="5" height="5" fill="url(\'#nope\') rgb(0, 0, 255)"/>',
                ["0 0 1 rg"],
                [],
            ),
            (
                '<rect width="5" height="5" style="fill: url(#nope) blue"/>',
                ["0 0 1 rg"],
                [],
            ),
            (
                '<rect width="5" height="5" fill="url(other.svg#nope) blue"/>',
                ["0 0 1 rg"],
                [],
            ),
            (
                '<g fill="url(#nope) blue"><rect width="5" height="5"/></g>',
                ["0 0 1 rg"],
                [],
            ),
            (
                (
                    '<g color="lime"><rect width="5" height="5" '
                    'fill="url(#nope) currentColor"/></g>'
                ),
                ["0 1 0 rg"],
                [],
            ),
            # a quoted reference can hold a closing parenthesis
            (
                '<rect width="5" height="5" fill="url(\'other(1).svg#nope\') blue"/>',
                ["0 0 1 rg"],
                [],
            ),
            (
                '<rect width="5" height="5" fill=\'url("a)b.svg#nope") blue\'/>',
                ["0 0 1 rg"],
                [],
            ),
            # currentColor is the color of the shape that inherits the paint
            (
                (
                    '<g color="red" fill="url(#nope) currentColor">'
                    '<rect color="lime" width="5" height="5"/></g>'
                ),
                ["0 1 0 rg"],
                [],
            ),
            (
                (
                    '<g color="red" stroke="url(#nope) currentColor">'
                    '<rect color="lime" width="5" height="5" fill="none"/></g>'
                ),
                ["0 1 0 RG"],
                [],
            ),
            (
                (
                    '<defs><linearGradient id="g"><stop offset="0" stop-color="red"/>'
                    '<stop offset="1" stop-color="blue"/></linearGradient></defs>'
                    '<g color="red" fill="url(#g) currentColor">'
                    '<rect color="lime" width="5" height="5"/></g>'
                ),
                [],
                ["0 1 0 rg"],
            ),
            # no fallback, or a fallback of none: nothing is painted
            ('<rect width="5" height="5" fill="url(#nope)"/>', [], ["0 0 1 rg"]),
            ('<rect width="5" height="5" fill="url(#nope) none"/>', [], [" rg"]),
            # the paint server exists: its paint is used, even when it paints nothing
            (
                (
                    '<defs><linearGradient id="g"><stop offset="0" stop-color="red"/>'
                    '<stop offset="1" stop-color="red"/></linearGradient></defs>'
                    '<rect width="5" height="5" fill="url(#g) blue"/>'
                ),
                [],
                ["0 0 1 rg"],
            ),
            (
                (
                    '<defs><linearGradient id="g"/></defs>'
                    '<rect width="5" height="5" fill="url(#g) blue"/>'
                ),
                [],
                ["0 0 1 rg"],
            ),
        ],
    )
    def test_svg_paint_fallback_of_a_missing_paint_server(
        self, shape, operators, absent
    ):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            f"{shape}</svg>"
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        for operator in operators:
            assert operator in output
        for operator in absent:
            assert operator not in output

    def test_svg_context_fill_is_the_color_of_the_fpdf(self):
        # as in the icons of Firefox: the document that draws the SVG is its context
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        pdf.set_fill_color(0, 0, 255)
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" '
            'fill="context-fill" fill-opacity="context-fill-opacity">'
            '<path d="M0 0h5v5z"/></svg>'
        ).draw_to_page(pdf)
        assert "0 0 1 rg" in bytes(pdf.output()).decode("latin-1")

    def test_svg_context_fill_is_the_paint_of_the_use(self):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            '<defs><path id="p" d="M0 0h5v5z" fill="context-fill" '
            'stroke="context-stroke" stroke-opacity="context-stroke-opacity"/></defs>'
            '<use href="#p" fill="red" stroke="lime"/></svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert "1 0 0 rg" in output and "0 1 0 RG" in output

    @pytest.mark.parametrize(
        "path, use, expected",
        [
            # context-stroke is the stroke of the <use>, also in a fill
            (
                'fill="context-stroke" stroke="context-fill"',
                'fill="red" stroke="lime"',
                {"fill_color": "#0f0", "stroke_color": "#f00"},
            ),
            (
                'style="fill: context-stroke"',
                'style="stroke: lime"',
                {"fill_color": "#0f0"},
            ),
            (
                'fill="context-fill" fill-opacity="context-stroke-opacity"',
                'fill="red" stroke-opacity="0.5"',
                {"fill_color": "#f00", "fill_opacity": 0.5},
            ),
        ],
    )
    def test_svg_context_paints_of_the_use(self, path, use, expected):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            f'<defs><path id="p" d="M0 0h5v5z" {path}/></defs>'
            f'<use href="#p" {use}/></svg>'
        )
        style = svg.base_group.path_items[0].path_items[0].style
        for attr, value in expected.items():
            if attr.endswith("_color"):
                expected_value = fpdf.drawing.color_from_hex_string(value)
            else:
                expected_value = value
            assert getattr(style, attr) == expected_value

    @pytest.mark.parametrize(
        "group",
        ['fill="red" stroke="lime" stroke-opacity="0.5"', 'style="stroke: lime"'],
    )
    def test_svg_context_paints_inherited_by_the_use(self, group):
        # the <use> inherits them from its parent, also as presentation attributes
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs>'
            '<path id="p" d="M0 0h5v5z" fill="context-stroke" '
            'fill-opacity="context-stroke-opacity"/></defs>'
            f'<g {group}><g><use href="#p"/></g></g></svg>'
        )
        path = svg.base_group.path_items[0].path_items[0].path_items[0].path_items[0]
        assert path.style.fill_color == fpdf.drawing.color_from_hex_string("#0f0")
        # without one, the opacity of the <use> is the initial 1
        assert path.style.fill_opacity == (0.5 if "opacity" in group else 1)

    @pytest.mark.parametrize(
        "use, defs_color, fill",
        [
            # currentColor is the color of the <use>, not the one of the path it draws
            ('<use href="#p" color="red" stroke="currentColor"/>', "blue", "#f00"),
            (
                '<use href="#p" style="color: red" stroke="currentColor"/>',
                "blue",
                "#f00",
            ),
            (
                '<g color="red" stroke="currentColor"><use href="#p"/></g>',
                "blue",
                "#f00",
            ),
            (
                '<g stroke="currentColor"><use href="#p" color="red"/></g>',
                "blue",
                "#f00",
            ),
            ('<use href="#p" color="red" stroke="lime"/>', "blue", "#0f0"),
        ],
    )
    def test_svg_context_stroke_of_current_color_is_the_color_of_the_use(
        self, use, defs_color, fill
    ):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs>'
            f'<path id="p" d="M0 0h5v5z" color="{defs_color}" fill="context-stroke"/>'
            f"</defs>{use}</svg>"
        )
        path = svg.base_group.path_items[0]
        while not isinstance(path, fpdf.drawing.PaintedPath):
            path = path.path_items[0]
        assert path.style.fill_color == fpdf.drawing.color_from_hex_string(fill)

    @pytest.mark.parametrize(
        "defs, fill",
        [
            # a <use> of a <use> inherits the paint of the outer one
            ('<use id="u" href="#p"/>', "#0f0"),
            ('<use id="u" href="#p" stroke="blue"/>', "#00f"),
            ('<g id="u"><use href="#p"/></g>', "#0f0"),
            ('<g id="u" stroke="red"><use href="#p"/></g>', "#f00"),
        ],
    )
    def test_svg_context_paints_through_a_use_of_a_use(self, defs, fill):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs>'
            f'<path id="p" d="M0 0h5v5z" fill="context-stroke"/>{defs}</defs>'
            '<use href="#u" stroke="lime"/></svg>'
        )
        path = svg.base_group.path_items[0]
        while not isinstance(path, fpdf.drawing.PaintedPath):
            path = path.path_items[0]
        assert path.style.fill_color == fpdf.drawing.color_from_hex_string(fill)

    @pytest.mark.parametrize(
        "defs",
        [
            pytest.param(
                '<path id="p" d="M0 0h5v5z" style="fill:context-stroke"/>',
                id="style",
            ),
            pytest.param(
                (
                    "<style>.c { fill: context-stroke }</style>"
                    '<path id="p" d="M0 0h5v5z" class="c"/>'
                ),
                id="class",
            ),
        ],
    )
    def test_svg_context_paints_in_css_through_a_use_of_a_use(self, defs):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            f'<defs>{defs}<use id="u" href="#p"/></defs>'
            '<use href="#u" fill="red" stroke="lime"/></svg>'
        )
        path = svg.base_group.path_items[0]
        while not isinstance(path, fpdf.drawing.PaintedPath):
            path = path.path_items[0]
        assert path.style.fill_color == fpdf.drawing.color_from_hex_string("#0f0")

    @pytest.mark.parametrize(
        "use",
        [
            pytest.param('<use href="#g"/>', id="not-set"),
            pytest.param('<use href="#g" stroke="none"/>', id="none"),
        ],
    )
    def test_svg_context_stroke_not_set_on_the_use_is_none(self, use):
        # not the fill of the group the path is in
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs>'
            '<g id="g" fill="blue"><path d="M0 0h5v5z" fill="context-stroke"/></g>'
            f"</defs>{use}</svg>"
        )
        path = svg.base_group.path_items[0]
        while not isinstance(path, fpdf.drawing.PaintedPath):
            path = path.path_items[0]
        assert path.style.fill_color is None

    def test_svg_context_paint_detection_is_not_exponential(self):
        # each <g> is drawn by two <use> of the next one, in the branch of a <switch>
        # that is not drawn, so the limits do not count them
        depth = 24
        levels = "".join(
            f'<g id="g{i}"><use href="#g{i + 1}"/><use href="#g{i + 1}"/></g>'
            for i in range(depth)
        )
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs>'
            '<g id="a"><switch><rect width="1" height="1"/>'
            f'<g>{levels}<g id="g{depth}"/><use href="#g0"/></g></switch></g>'
            '</defs><use href="#a"/></svg>'
        )
        assert svg.base_group.path_items

    def test_svg_context_opacity_not_set_on_the_use(self):
        # the initial opacity of the <use>, not that of a group in between
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs>'
            '<g id="p" fill-opacity="0.2"><path d="M0 0h5v5z" fill="red" '
            'fill-opacity="context-stroke-opacity"/></g></defs><use href="#p"/></svg>'
        )
        path = svg.base_group.path_items[0].path_items[0].path_items[0]
        assert path.style.fill_opacity == 1

    @pytest.mark.parametrize(
        "content",
        [
            '<defs><path id="p" d="M0 0H5V5z" color="blue" fill="context-stroke"/>'
            + '<use id="inner" href="#p" stroke="currentColor"/></defs>'
            + '<use href="#inner" color="red"/>',
            '<defs><g id="g" fill="blue"><path d="M0 0H5V5z" fill="context-stroke"/>'
            + '</g></defs><g stroke="red"><use href="#g" stroke="INHERIT"/></g>',
        ],
    )
    def test_svg_context_stroke_inherited_color_and_keyword_case(self, content):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            f"{content}</svg>"
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        # the fill in effect where the path is drawn
        assert "1 0 0 rg 0 0 m" in output

    def test_svg_context_fill_through_a_group(self):
        # the fill of a group between the <use> and the path does not replace it
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            '<defs><g id="p" fill="blue"><path d="M0 0h5v5z" fill="context-fill"/></g>'
            '</defs><use href="#p" fill="red"/><use href="#p" fill="lime"/></svg>'
        )
        first, second = svg.base_group.path_items
        red, lime = (
            fpdf.drawing.color_from_hex_string(color) for color in ("#f00", "#0f0")
        )
        assert first.path_items[0].path_items[0].style.fill_color == red
        assert second.path_items[0].path_items[0].style.fill_color == lime
        # the definition keeps its context-fill
        definition = svg.cross_references["#p"].path_items[0]
        assert definition.style.fill_color is fpdf.drawing.GraphicsStyle.INHERIT

    @pytest.mark.parametrize(
        "css",
        [
            # the colors for a light color scheme, as in browsers by default
            "rect { fill: red } @media (prefers-color-scheme: dark) { rect { fill: blue } }",
            "rect { fill: blue } @media (prefers-color-scheme: light) { rect { fill: red } }",
            "rect { fill: blue } @media not (prefers-color-scheme: dark) { rect { fill: red } }",
            (
                "rect { fill: red } @media screen and (prefers-color-scheme: dark), "
                "print and (Prefers-Color-Scheme: Dark) { rect { fill: blue } }"
            ),
            (
                "rect { fill: red } @media (prefers-color-scheme: dark) "
                "{ @media screen { rect { fill: blue } } }"
            ),
            # and for the screen media type, as in browsers
            "rect { fill: blue } @media screen { rect { fill: red } }",
            "rect { fill: blue } @media not print { rect { fill: red } }",
            "rect { fill: red } @media print { rect { fill: blue } }",
            # other media features are not evaluated, so they match
            "rect { fill: blue } @media (min-width: 1px) { rect { fill: red } }",
            # the conditions are combined with and, or and not, also in parentheses
            (
                "rect { fill: blue } @media (prefers-color-scheme: dark) or "
                "(prefers-color-scheme: light) { rect { fill: red } }"
            ),
            (
                "rect { fill: red } @media (prefers-color-scheme: dark) and "
                "(min-width: 1px) { rect { fill: blue } }"
            ),
            (
                "rect { fill: blue } @media (not (prefers-color-scheme: dark)) "
                "{ rect { fill: red } }"
            ),
            (
                "rect { fill: red } @media (not ((prefers-color-scheme: light))) "
                "{ rect { fill: blue } }"
            ),
            (
                "rect { fill: blue } @media ((prefers-color-scheme: dark) or "
                "(prefers-color-scheme)) { rect { fill: red } }"
            ),
            (
                "rect { fill: blue } @media only screen and "
                "(prefers-color-scheme: light) { rect { fill: red } }"
            ),
            (
                "rect { fill: blue } @media not screen and "
                "(prefers-color-scheme: dark) { rect { fill: red } }"
            ),
            (
                "rect { fill: blue } @media (prefers-color-scheme: light), print "
                "{ rect { fill: red } }"
            ),
            # a parenthesis that closes nothing is ignored
            (
                "rect { fill: blue } @media (prefers-color-scheme: light)) "
                "{ rect { fill: red } }"
            ),
            # parentheses left open are closed
            "rect { fill: red } @media (prefers-color-scheme: dark { rect { fill: blue } }",
            "rect { fill: blue } @media (not (prefers-color-scheme: dark { rect { fill: red } }",
            # an unterminated block
            "rect { fill: red } @media (prefers-color-scheme: dark) { rect { fill: blue }",
        ],
    )
    def test_svg_css_media_color_scheme(self, css):
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg"><style>{css}</style>'
            '<rect width="10" height="10"/></svg>'
        )
        rect = svg.base_group.path_items[0]
        assert rect.style.fill_color == fpdf.drawing.color_from_hex_string("#f00")

    def test_svg_css_block_start(self):
        # Only the first character of a selector is a possible match start.
        css = "rect{fill:red}"
        assert fpdf.svg.CSS_BLOCK_RE.match(css, 1) is None

    @pytest.mark.parametrize(
        "prefix", ["", "}", "invalid{", "invalid{incomplete{", "unused{}"]
    )
    def test_svg_css_block_boundaries(self, prefix):
        css = prefix + ".a{fill:red}rect{fill:blue}unfinished"
        assert fpdf.svg._extract_css_rules(css) == [
            (".a", {"fill": "red"}),
            ("rect", {"fill": "blue"}),
        ]

    def test_svg_css_without_blocks(self):
        assert not fpdf.svg._extract_css_rules("unmatched " * 5000)

    @pytest.mark.parametrize(
        "repeated, rule_kept",
        [("@media screen {", True), ("@media (prefers-color-scheme: dark) {", False)],
    )
    def test_svg_css_media_rules_linear_time(self, repeated, rule_kept):
        # nested @media blocks are read in a single pass
        css = repeated * 50_000 + " .a { fill: red }"
        rules = fpdf.svg._extract_css_rules(css)
        assert rules == ([(".a", {"fill": "red"})] if rule_kept else [])

    @pytest.mark.parametrize("count, rule_kept", [(50_000, False), (50_001, True)])
    def test_svg_css_media_query_nesting(self, count, rule_kept):
        # nested conditions are evaluated in a single pass, without recursion
        query = "(not " * count + "(prefers-color-scheme: dark"
        rules = fpdf.svg._extract_css_rules(f"@media {query} {{ .a {{ fill: red }} }}")
        assert rules == ([(".a", {"fill": "red"})] if rule_kept else [])

    @pytest.mark.parametrize(
        "linejoin, join_style",
        [
            ("miter-clip", fpdf.enums.StrokeJoinStyle.MITER),
            ("arcs", fpdf.enums.StrokeJoinStyle.MITER),
            ("Miter-Clip", fpdf.enums.StrokeJoinStyle.MITER),
            ("round", fpdf.enums.StrokeJoinStyle.ROUND),
        ],
    )
    def test_svg_stroke_linejoin_svg2(self, linejoin, join_style):
        # the line joins of SVG 2 that PDF does not have are drawn as miter
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg">'
            f'<path d="M0 0 L10 10 L20 0" stroke="red" stroke-linejoin="{linejoin}"/>'
            f'<path d="M0 0 L10 10" stroke="red" style="stroke-linejoin: {linejoin}"/>'
            "</svg>"
        )
        for path in svg.base_group.path_items:
            assert path.style.stroke_join_style == join_style

    @pytest.mark.parametrize(
        "body, stroke_first",
        [
            # as Inkscape writes it
            (
                (
                    '<rect width="5" height="5" fill="red" stroke="blue" '
                    'paint-order="markers stroke fill"/>'
                ),
                True,
            ),
            (
                '<path d="M0 0h5v5z" fill="red" stroke="blue" style="paint-order: stroke"/>',
                True,
            ),
            (
                '<text y="9" fill="red" stroke="blue" paint-order="stroke">a</text>',
                True,
            ),
            # inherited, unless the element sets its own
            (
                '<g paint-order="stroke"><circle r="5" fill="red" stroke="blue"/></g>',
                True,
            ),
            (
                (
                    '<g paint-order="stroke"><circle r="5" fill="red" stroke="blue" '
                    'paint-order="inherit"/></g>'
                ),
                True,
            ),
            (
                (
                    '<g paint-order="stroke"><circle r="5" fill="red" stroke="blue" '
                    'paint-order="normal"/></g>'
                ),
                False,
            ),
            (
                '<rect width="5" height="5" fill="red" paint-order="fill markers"/>',
                False,
            ),
            # an invalid value is ignored, so that the cascade supplies the order
            (
                (
                    '<g paint-order="stroke"><circle r="5" fill="red" stroke="blue" '
                    'paint-order="stroke bogus"/></g>'
                ),
                True,
            ),
            (
                '<rect width="5" height="5" fill="red" paint-order="stroke bogus"/>',
                False,
            ),
            (
                '<rect width="5" height="5" fill="red" paint-order="stroke stroke"/>',
                False,
            ),
            (
                (
                    '<rect width="5" height="5" fill="red" stroke="blue" '
                    'paint-order="stroke" style="paint-order: bogus"/>'
                ),
                True,
            ),
            # unset is inherit
            (
                (
                    '<g paint-order="stroke"><circle r="5" fill="red" stroke="blue" '
                    'paint-order="unset"/></g>'
                ),
                True,
            ),
        ],
    )
    def test_svg_paint_order(self, body, stroke_first):
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">{body}</svg>'
        )
        item = svg.base_group.path_items[0]
        if body.startswith("<g"):
            item = item.path_items[0]
        if not stroke_first:
            assert isinstance(item, fpdf.drawing.PaintedPath)
            return
        # a copy with only the stroke, then a copy with only the fill
        stroke, fill = item.path_items
        assert stroke.style.fill_color is None
        assert stroke.style.stroke_color == fpdf.drawing.color_from_hex_string("#00f")
        assert fill.style.fill_color == fpdf.drawing.color_from_hex_string("#f00")
        assert fill.style.stroke_color is None

    def test_svg_paint_order_of_a_use(self):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs>'
            '<rect id="r" width="5" height="5" fill="red" stroke="blue" '
            'paint-order="stroke"/></defs><use href="#r"/></svg>'
        )
        stroke, fill = svg.base_group.path_items[0].path_items[0].path_items
        assert stroke.style.fill_color is None
        assert fill.style.stroke_color is None

    @pytest.mark.parametrize(
        "use",
        [
            '<use href="#r" paint-order="stroke"/>',
            '<use href="#r" style="paint-order: stroke"/>',
            '<g paint-order="stroke"><use href="#r"/></g>',
        ],
    )
    def test_svg_paint_order_inherited_from_a_use(self, use):
        # the same as the rect itself with paint-order="stroke"
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs>'
            '<rect id="r" width="5" height="5" fill="red" stroke="blue"/></defs>'
            f"{use}</svg>"
        )
        group = svg.base_group.path_items[0]
        while not isinstance(group.path_items[0], fpdf.drawing.PaintedPath):
            group = group.path_items[0]
        stroke, fill = group.path_items
        assert stroke.style.fill_color is None
        assert stroke.style.stroke_color == fpdf.drawing.color_from_hex_string("#00f")
        assert fill.style.fill_color == fpdf.drawing.color_from_hex_string("#f00")
        assert fill.style.stroke_color is None

    def test_svg_paint_order_invalid_on_a_use_is_ignored(self):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs>'
            '<rect id="r" width="5" height="5" fill="red" stroke="blue"/></defs>'
            '<g paint-order="stroke"><use href="#r" paint-order="bogus"/></g></svg>'
        )
        group = svg.base_group.path_items[0]
        while not isinstance(group.path_items[0], fpdf.drawing.PaintedPath):
            group = group.path_items[0]
        stroke, fill = group.path_items
        assert stroke.style.fill_color is None
        assert fill.style.stroke_color is None

    @pytest.mark.parametrize(
        "text",
        [
            '<text y="20" paint-order="stroke">Hello</text>',
            '<g stroke="none"><text y="20" paint-order="stroke">Hello</text></g>',
            '<g fill="none" stroke="blue"><text y="20" paint-order="stroke">Hello</text></g>',
            '<text y="20" stroke="none" paint-order="stroke">Hello</text>',
            '<text y="20" fill="none" stroke="blue" paint-order="stroke">Hello</text>',
            (
                '<text y="20" stroke="blue" paint-order="stroke">'
                '<tspan paint-order="normal">Hello</tspan></text>'
            ),
            (
                '<text y="20" paint-order="stroke">'
                '<tspan stroke="none">Hello</tspan></text>'
            ),
        ],
    )
    def test_svg_paint_order_without_visual_effect_writes_text_once(self, text):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40">{text}</svg>'
        ).draw_to_page(pdf)
        assert bytes(pdf.output()).count(b"(Hello)") == 1

    def test_svg_paint_order_of_text_with_styled_tspans(self):
        # the tspan's own fill and stroke must not paint in both copies
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40">'
            '<text y="20" paint-order="stroke">'
            '<tspan fill="green" stroke="blue">a</tspan></text></svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        # stroke only, then fill only
        assert re.findall(r"\d Tr", output) == ["1 Tr", "0 Tr"]

    @pytest.mark.parametrize(
        "text, render_modes",
        [
            (
                '<g stroke="blue"><text y="20" paint-order="stroke">a</text></g>',
                ["1 Tr", "0 Tr"],
            ),
            # a tspan with its own paint-order, in a text that has none: the stroke
            # of the tspan first, the other runs as usual, then the fill of the tspan
            (
                (
                    '<text y="20" fill="red" stroke="blue">a'
                    '<tspan paint-order="stroke">b</tspan>c</text>'
                ),
                ["2 Tr", "1 Tr", "2 Tr", "0 Tr"],
            ),
            (
                (
                    '<text y="20" fill="red" stroke="blue">a'
                    '<tspan fill="green" paint-order="stroke">b</tspan>c</text>'
                ),
                ["2 Tr", "1 Tr", "2 Tr", "0 Tr"],
            ),
            # a tspan with the normal order, in a text that paints its stroke first
            (
                (
                    '<text y="20" fill="red" stroke="blue" paint-order="stroke">a'
                    '<tspan paint-order="normal">b</tspan>c</text>'
                ),
                ["1 Tr", "2 Tr", "1 Tr", "0 Tr", "0 Tr"],
            ),
            # inherit is the paint-order of the text
            (
                (
                    '<text y="20" fill="red" stroke="blue" paint-order="stroke">a'
                    '<tspan paint-order="inherit">b</tspan>c</text>'
                ),
                ["1 Tr", "1 Tr", "1 Tr", "0 Tr", "0 Tr", "0 Tr"],
            ),
        ],
    )
    def test_svg_paint_order_of_a_tspan(self, text, render_modes):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40" '
            f'font-family="helvetica" font-size="20">{text}</svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert re.findall(r"\d Tr", output) == render_modes
        # Only stroke-first runs are repeated, at their original positions.
        positions = re.findall(r"1 0 0 -1 ([\d.]+) [\d.]+ Tm", output)
        strokes = [pos for pos, mode in zip(positions, render_modes) if mode == "1 Tr"]
        fills = [pos for pos, mode in zip(positions, render_modes) if mode == "0 Tr"]
        assert strokes == fills

    @pytest.mark.parametrize(
        "body, operators",
        [
            # the fallback of an undefined custom property, as Figma and VS Code write
            ('<rect width="5" height="5" fill="var(--fill-0, #f00)"/>', ["1 0 0 rg"]),
            (
                '<rect width="5" height="5" fill="VAR(--x, rgb(255, 0, 0))"/>',
                ["1 0 0 rg"],
            ),
            # a custom property of the element or an ancestor, in CSS or a style
            (
                '<g style="--c: lime"><rect width="5" height="5" fill="var(--c, red)"/></g>',
                ["0 1 0 rg"],
            ),
            (
                (
                    "<style>svg { --c: red } .a { --c: lime }</style>"
                    '<rect class="a" width="5" height="5" style="fill: var(--c)"/>'
                ),
                ["0 1 0 rg"],
            ),
            (
                (
                    '<g style="--a: var(--b, lime)">'
                    '<rect width="5" height="5" fill="var(--a)"/></g>'
                ),
                ["0 1 0 rg"],
            ),
            (
                (
                    '<rect width="5" height="5" fill="red" stroke="var(--s, var(--t, lime))" '
                    'stroke-width="var(--w, 3)"/>'
                ),
                ["0 1 0 RG", "/LW 3"],
            ),
            # a custom property is computed where it is declared, then inherited
            (
                (
                    '<g style="--a: red; --b: var(--a)">'
                    '<rect width="5" height="5" style="--a: lime; fill: var(--b)"/></g>'
                ),
                ["1 0 0 rg"],
            ),
            # one that is invalid or in a cycle takes the fallback where it is used
            (
                (
                    '<g style="--a: var(--missing)">'
                    '<rect width="5" height="5" fill="var(--a, red)"/></g>'
                ),
                ["1 0 0 rg"],
            ),
            (
                (
                    '<g style="--a: var(--a)">'
                    '<rect width="5" height="5" fill="var(--a, red)"/></g>'
                ),
                ["1 0 0 rg"],
            ),
            (
                (
                    '<g style="--a: var(--b, lime); --b: var(--a); --c: var(--a, red)">'
                    '<rect width="5" height="5" fill="var(--c)"/></g>'
                ),
                ["1 0 0 rg"],
            ),
            # without a value or a fallback, or in a cycle, the property is inherited
            (
                '<g fill="blue"><rect width="5" height="5" fill="var(--undefined)"/></g>',
                ["0 0 1 rg"],
            ),
            (
                '<g fill="blue"><rect width="5" height="5" fill="var(--c, red"/></g>',
                ["0 0 1 rg"],
            ),
            (
                '<g fill="blue"><rect width="5" height="5" fill="var(c, red)"/></g>',
                ["0 0 1 rg"],
            ),
            (
                (
                    '<g style="--a: var(--b); --b: var(--a)" fill="blue">'
                    '<rect width="5" height="5" fill="var(--a)"/></g>'
                ),
                ["0 0 1 rg"],
            ),
        ],
    )
    def test_svg_css_var(self, body, operators):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">{body}</svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        for operator in operators:
            assert operator in output

    def test_svg_css_var_opacity_and_transform(self):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<rect width="5" height="5" opacity="var(--o, 0.5)" '
            'style="transform: var(--t, translate(1, 2))"/>'
            '<rect width="5" height="5" opacity="var(--o)"/></svg>'
        )
        first, second = svg.base_group.path_items
        assert first.style.fill_opacity == 0.5
        assert first.transform == fpdf.drawing.Transform.translation(1, 2)
        # invalid when computed, so the initial value of a property that is not inherited
        assert second.style.fill_opacity == 1

    @pytest.mark.parametrize(
        "body, operators",
        [
            # --c: initial is the guaranteed-invalid value, so the fallback is used
            (
                '<rect width="5" height="5" style="--c: initial; fill: var(--c, red)"/>',
                ["1 0 0 rg"],
            ),
            # inherit, and unset for a property that is inherited, is the value of the parent
            (
                (
                    '<g style="--c: lime"><rect width="5" height="5" '
                    'style="--c: inherit; fill: var(--c, red)"/></g>'
                ),
                ["0 1 0 rg"],
            ),
            (
                (
                    '<g style="--c: lime"><rect width="5" height="5" '
                    'style="--c: unset; fill: var(--c, red)"/></g>'
                ),
                ["0 1 0 rg"],
            ),
            # without a value of the parent it is invalid, so the fallback is used
            (
                '<rect width="5" height="5" style="--c: inherit; fill: var(--c, red)"/>',
                ["1 0 0 rg"],
            ),
            # no fallback: invalid, so the fill is inherited
            (
                (
                    '<g fill="blue"><rect width="5" height="5" '
                    'style="--c: initial; fill: var(--c)"/></g>'
                ),
                ["0 0 1 rg"],
            ),
        ],
    )
    def test_svg_css_var_css_wide_keywords_of_custom_properties(self, body, operators):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">{body}</svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        for operator in operators:
            assert operator in output

    def test_svg_css_var_invalid_takes_the_initial_value_not_the_attribute(self):
        # a var() invalid when computed makes the CSS property its initial value,
        # which wins over the attribute of lower priority
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<rect width="5" height="5" transform="translate(10, 20)" '
            'opacity="0.5" style="transform: var(--missing); opacity: var(--missing)"/>'
            '<rect width="5" height="5" transform="translate(10, 20)" opacity="0.5" '
            'style="transform: var(--missing, translate(1, 2)); '
            'opacity: var(--missing, 0.25)"/></svg>'
        )
        invalid, with_fallback = svg.base_group.path_items
        assert invalid.transform == fpdf.drawing.Transform.identity()
        assert invalid.style.fill_opacity == 1
        assert with_fallback.transform == fpdf.drawing.Transform.translation(1, 2)
        assert with_fallback.style.fill_opacity == 0.25

    def test_svg_css_var_fallback_not_read_when_the_property_is_set(self):
        # so a var() in the fallback does not matter
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg"><rect width="5" height="5" '
            'style="--t: translate(1, 2); '
            'transform: var(--t, translate(var(--missing), 0))"/></svg>'
        )
        rect = svg.base_group.path_items[0]
        assert rect.transform == fpdf.drawing.Transform.translation(1, 2)

    def test_svg_css_var_references_are_bounded(self):
        # a long chain of custom properties stops being followed
        own = {f"--p{i}": f"var(--p{i + 1})" for i in range(200)}
        own["--p200"] = "lime"
        computed = fpdf.svg._compute_custom_properties(own, {})
        assert computed["--p200"] == "lime"
        assert computed["--p0"] is None

    @pytest.mark.parametrize("references, lime", [(64, True), (65, False)])
    def test_svg_css_var_depth_does_not_depend_on_the_order(self, references, lime):
        # the consumer, then a chain of references that ends in lime
        chain = {f"--c{i}": f"var(--c{i + 1})" for i in range(references - 1)}
        chain[f"--c{references - 1}"] = "lime"
        own = {"--x": "var(--c0)", **chain}
        reverse = dict(reversed(own.items()))
        # pylint: disable=protected-access
        computed = fpdf.svg._compute_custom_properties(own, {})
        computed_in_reverse = fpdf.svg._compute_custom_properties(reverse, {})
        # pylint: enable=protected-access
        assert computed == computed_in_reverse
        assert computed["--x"] == ("lime" if lime else None)

    @pytest.mark.parametrize(
        "body",
        [
            '<rect width="5" height="5" style="--c: bogus; fill: var(--c)"/>',
            '<rect width="5" height="5" style="--c: bogus" fill="var(--c)"/>',
            '<rect width="5" height="5" style="--c: bogus; fill: var(--c, blue)"/>',
        ],
    )
    def test_svg_css_var_invalid_paint_is_inherited(self, body):
        # invalid when computed, so not set: the rectangle inherits the red of the group
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            f'<g fill="red">{body}</g></svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert "1 0 0 rg" in output

    def test_svg_css_var_invalid_opacity_takes_the_initial_value(self):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg"><g opacity="0.5">'
            '<rect width="5" height="5" style="--o: bogus; opacity: var(--o)"/>'
            "</g></svg>"
        )
        rect = svg.base_group.path_items[0].path_items[0]
        assert rect.style.fill_opacity == 1

    def test_svg_css_var_substitutions_are_bounded(self):
        # custom properties that double at each step stop being substituted
        own = {f"--p{i}": f"var(--p{i + 1}) var(--p{i + 1})" for i in range(40)}
        own["--p40"] = "x"
        computed = fpdf.svg._compute_custom_properties(own, {})
        assert computed["--p39"] == "x x" and computed["--p0"] is None
        # and so do fallbacks nested too deeply
        nested = "".join(f"var(--f{i}, " for i in range(20)) + "lime" + ")" * 20
        assert fpdf.svg._substitute_css_var(nested, {}) is None

    @pytest.mark.parametrize(
        "text, operators",
        [
            # as spaCy writes the labels of its dependency diagrams
            (
                '<text y="20" style="letter-spacing: 2px">ab</text>',
                ["1 0 0 -1 0 20 Tm 1.5 Tc (ab) Tj 0 Tc ET"],
            ),
            # inherited, in em of the font size, and normal in a <tspan>
            (
                (
                    '<g font-size="20" letter-spacing="0.1em"><text y="20" x="50" '
                    'font-size="20" '
                    'text-anchor="middle">ab<tspan letter-spacing="normal">c</tspan>'
                    "d</text></g>"
                ),
                [
                    "1 0 0 -1 25.32 20 Tm 2 Tc (ab) Tj 0 Tc ET",
                    "1 0 0 -1 51.56 20 Tm (c) Tj ET",
                    "1 0 0 -1 61.56 20 Tm 2 Tc (d) Tj 0 Tc ET",
                ],
            ),
            # an em is of the font size where letter-spacing is set, and inherited
            # as that length
            (
                (
                    '<g font-size="20" letter-spacing="0.1em">'
                    '<text y="20" font-size="40">ab</text></g>'
                ),
                ["2 Tc (ab) Tj 0 Tc ET"],
            ),
            (
                (
                    '<text y="20" font-size="10" letter-spacing="0.2em">a'
                    '<tspan font-size="20">b</tspan></text>'
                ),
                ["2 Tc (a) Tj 0 Tc ET", "2 Tc (b) Tj 0 Tc ET"],
            ),
            (
                (
                    '<text y="20" letter-spacing="3">a<tspan letter-spacing="inherit">'
                    "b</tspan></text>"
                ),
                ["3 Tc (a) Tj 0 Tc ET", "3 Tc (b) Tj 0 Tc ET"],
            ),
            # as Inkscape writes it
            ('<text y="20" style="letter-spacing:0px">a</text>', ["Tm (a) Tj ET"]),
            ('<text y="20" letter-spacing="wide">a</text>', ["Tm (a) Tj ET"]),
            ('<text y="20" letter-spacing="inherit">a</text>', ["Tm (a) Tj ET"]),
        ],
    )
    def test_svg_text_letter_spacing(self, text, operators):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="30">{text}'
            "</svg>"
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        for operator in operators:
            assert operator in output

    def test_svg_text_letter_spacing_bounding_box(self):
        text = fpdf.drawing.Text(
            0,
            10,
            (fpdf.drawing.TextRun("ab", "helvetica", "", 10, letter_spacing=2),),
        )
        bbox, _ = text.bounding_box(fpdf.drawing.Point(0, 0))
        assert bbox.x1 - bbox.x0 == pytest.approx(2 * (0.5 * 10 + 2))

    def test_svg_render_content_in_a_tag(self, tmp_path):
        svg_file = parameters.svgfile("simple_rect_in_a_tag.svg")

        svg = fpdf.svg.SVGObject.from_file(svg_file)

        pdf = fpdf.FPDF(unit="pt", format=(svg.width, svg.height))
        pdf.set_margin(0)
        pdf.allow_images_transparency = False
        pdf.add_page()

        svg.draw_to_page(pdf)

        assert_pdf_equal(pdf, GENERATED_PDF_DIR / f"{svg_file.stem}.pdf", tmp_path)

    @pytest.mark.parametrize(
        "css, rect_attributes, fill",
        [
            ("rect { fill: red }", "", "#f00"),
            ("* { fill: red }", "", "#f00"),
            ("circle { fill: blue }", 'fill="red"', "#f00"),
            # a stylesheet wins over a presentation attribute
            ("rect { fill: red }", 'fill="blue"', "#f00"),
            # specificity: inline style, then class, then element, then *
            ("rect { fill: blue }", 'style="fill: red"', "#f00"),
            (".a { fill: red } rect { fill: blue }", 'class="a"', "#f00"),
            ("rect { fill: red } * { fill: blue }", "", "#f00"),
            # unless the less specific rule is !important
            (".a { fill: blue } rect { fill: red !important }", 'class="a"', "#f00"),
        ],
    )
    def test_svg_css_type_and_universal_selectors(self, css, rect_attributes, fill):
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg"><style>{css}</style>'
            f'<rect {rect_attributes} width="10" height="10"/></svg>'
        )
        rect = svg.base_group.path_items[0]
        assert rect.style.fill_color == fpdf.drawing.color_from_hex_string(fill)

    def test_svg_css_universal_selector_of_matplotlib(self):
        # every SVG that matplotlib writes starts with this rule
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg"><style type="text/css">'
            "*{stroke-linejoin: round; stroke-linecap: butt}</style>"
            '<path d="M0 0L10 10L0 20" style="fill: none; stroke: #1f77b4"/></svg>'
        )
        path = svg.base_group.path_items[0]
        assert path.style.stroke_join_style == fpdf.enums.StrokeJoinStyle.ROUND
        assert path.style.stroke_cap_style == fpdf.enums.StrokeCapStyle.BUTT

    @pytest.mark.parametrize(
        "css, fill",
        [
            # as Mermaid writes the style of a flowchart
            ("#m .node rect { fill: red }", "#f00"),
            ("#r { fill: red }", "#f00"),
            ("rect#r.a { fill: red }", "#f00"),
            (".node .a { fill: red }", "#f00"),
            ("g.node > rect { fill: red }", "#f00"),
            ("svg > rect { fill: red }", None),
            ("#m .a.b { fill: red }", None),
            # a rule with a selector that is not supported is ignored
            ("rect:first-child { fill: red }", None),
            ("> rect { fill: red }", None),
            ("rect > { fill: red }", None),
            ("g > > rect { fill: red }", None),
            ("g >> rect { fill: red }", None),
            ("g " * 32 + "rect { fill: red }", None),
            # the ancestors are looked up to the root
            ("#m rect { fill: red }", "#f00"),
            (".other rect { fill: red }", None),
            ("g svg { fill: red }", None),
            # by specificity, then in order
            ("g rect { fill: red } .a { fill: blue }", "#00f"),
            ("#m rect { fill: red } .node .a { fill: blue }", "#f00"),
            ("g .a { fill: blue } svg .a { fill: red }", "#f00"),
            ("#r { fill: red } rect { fill: blue !important }", "#00f"),
            ("*.a { fill: red } .a { fill: blue }", "#00f"),
            (".a { fill: blue } *.a { fill: red }", "#f00"),
            ("* { fill: blue } rect { fill: red }", "#f00"),
            # a repeated class counts each time
            (".a.a { fill: red } *.a { fill: blue }", "#f00"),
        ],
    )
    def test_svg_css_selectors_with_ids_and_combinators(self, css, fill):
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg" id="m"><style>{css}</style>'
            '<g class="node"><rect id="r" class="a" width="10" height="10"/></g></svg>'
        )
        rect = svg.base_group.path_items[0].path_items[0]
        expected = fpdf.drawing.color_from_hex_string(fill) if fill else None
        assert rect.style.fill_color == (expected or fpdf.drawing.GraphicsStyle.INHERIT)

    @pytest.mark.parametrize(
        "css, fills",
        [
            (".a + rect { fill: red }", "r--"),
            (".a~rect { fill: red }", "r-r"),
            (".a+rect~rect { fill: red }", "--r"),
            ("g > rect.a#start[data-x] + rect { fill: red }", "r--"),
            (".a ~ g rect { fill: red }", "-r-"),
            ('[data-x="+ ~"][data-x~="~"]+rect { fill: red }', "r--"),
            (".a + rect { fill: red } .a ~ rect { fill: blue }", "b-b"),
            ("#b { fill: blue } .a + rect { fill: red }", "b--"),
            ("+ rect, .a + + rect, .a ~, .a > + rect { fill: red }", "---"),
            ("* ~ svg rect, * + svg rect { fill: red }", "---"),
        ],
    )
    def test_svg_css_sibling_selectors(self, css, fills):
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg"><style>{css}</style>'
            '<g><rect id="start" class="a" data-x="+ ~" width="1" height="1"/>'
            'text<!-- comment --><rect id="b" width="1" height="1"/>'
            '<g><rect id="c" width="1" height="1"/></g>'
            '<rect id="d" width="1" height="1"/></g></svg>'
        )
        colors = {
            "r": fpdf.drawing.color_from_hex_string("#f00"),
            "b": fpdf.drawing.color_from_hex_string("#00f"),
            "-": fpdf.drawing.GraphicsStyle.INHERIT,
        }
        assert [
            svg.cross_references[f"#{name}"].style.fill_color for name in "bcd"
        ] == [colors[fill] for fill in fills]

    def test_svg_css_sibling_selectors_linear_time(self):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg"><style>'
            "rect + rect + rect { fill: red } rect ~ rect { stroke: red }"
            ".first ~ #last { stroke-width: 3 } .missing ~ rect { fill: blue }"
            '</style><rect class="first" width="1" height="1"/>'
            + '<rect width="1" height="1"/>' * 4998
            + '<rect id="last" width="1" height="1"/></svg>'
        )
        rects = svg.base_group.path_items
        red = fpdf.drawing.color_from_hex_string("#f00")
        assert all(rect.style.fill_color == red for rect in rects[2:])
        assert all(rect.style.stroke_color == red for rect in rects[1:])
        assert rects[-1].style.stroke_width == 3

    @pytest.mark.parametrize(
        "selector, attributes, matches",
        [
            ("[data-x]", 'data-x=""', True),
            ("[data-x]", "", False),
            ("[data-x=abc]", 'data-x="abc"', True),
            ("[data-x=abc]", 'data-x="ABC"', False),
            ("[data-x=abc]", "", False),
            ('[data-x=""]', 'data-x=""', True),
            ('[data-x=""]', "", False),
            ("[ data-x = 'two words' ]", 'data-x="two words"', True),
            ("[data-x~=abc]", 'data-x="def&#9;abc&#10;ghi"', True),
            ("[data-x~=abc]", 'data-x="def xabc"', False),
            ("[data-x~=abc]", 'data-x="def&#160;abc"', False),
            ('[data-x~=""]', 'data-x=""', False),
            ('[data-x~="two words"]', 'data-x="two words"', False),
            ("[data-x|=en]", 'data-x="en"', True),
            ("[data-x|=en]", 'data-x="en-US"', True),
            ("[data-x|=en]", 'data-x="english"', False),
            ("[data-x^=ab]", 'data-x="abc"', True),
            ("[data-x^=ab]", 'data-x="zabc"', False),
            ('[data-x^=""]', 'data-x="abc"', False),
            ("[data-x$=bc]", 'data-x="abc"', True),
            ("[data-x$=bc]", 'data-x="abcd"', False),
            ('[data-x$=""]', 'data-x="abc"', False),
            ("[data-x*=bc]", 'data-x="abcd"', True),
            ("[data-x*=bc]", 'data-x="acbd"', False),
            ('[data-x*=""]', 'data-x="abc"', False),
            ('[data-x="abc" i]', 'data-x="ABC"', True),
            ('[data-x="abc"i]', 'data-x="ABC"', True),
            ("[data-x=abci]", 'data-x="ABC"', False),
            ("[data-x ^= ab I ]", 'data-x="ABC"', True),
            ('[data-x="Éa" i]', 'data-x="ÉA"', True),
            ('[data-x="éa" i]', 'data-x="ÉA"', False),
            ("[data-x=abc s]", 'data-x="abc"', True),
            ("[data-x=abc S]", 'data-x="ABC"', False),
            ("[data-X=abc i]", 'data-x="abc"', False),
            ("[href]", 'href="#r"', True),
            ("[href]", 'xlink:href="#r"', False),
            ('[data-x="a > ],.# b"]', 'data-x="a > ],.# b"', True),
            ('[data-x="a > ],.# b"], .a', "", True),
            ('rect.a[data-x="1"]#r', 'data-x="1"', True),
            ("[class][id]", "", True),
            ("[class][data-x]", "", False),
            ("svg[id=m] [class=node] > rect[data-x]", 'data-x=""', True),
            ("svg[id=m] > rect[data-x]", 'data-x=""', False),
            ("[=x]", 'data-x="x"', False),
            ("[data-x=]", 'data-x=""', False),
            ("[data-x=1]", 'data-x="1"', False),
            ('[data-x="b" x]', 'data-x="b"', False),
            ("[data-x=b x]", 'data-x="b"', False),
            ("[xlink|href]", 'xlink:href="#r"', False),
            ("[data-x]:first-child", 'data-x="abc"', False),
            (r'[data-x="a\bc"]', 'data-x="abc"', False),
            (r'[data-x="a\"bc"], .a', "", True),
            (".a:hover", "", True),
            # the commas of a selector that is not supported do not split it
            ("rect:not([id], [class], [x])", "", False),
            ("rect:not(.b, .a, .c)", "", False),
            # selectors with many attribute selectors are ignored, to stay fast
            ("[data-x]" * 32, 'data-x=""', True),
            ("[data-x]" * 33, 'data-x=""', False),
        ],
    )
    def test_svg_css_attribute_selectors(self, selector, attributes, matches):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink" id="m">'
            f"<style>{selector} {{ fill: red }}</style>"
            f'<g class="node"><rect id="r" class="a" {attributes} '
            'width="10" height="10"/></g></svg>'
        )
        rect = svg.base_group.path_items[0].path_items[0]
        expected = (
            fpdf.drawing.color_from_hex_string("#f00")
            if matches
            else fpdf.drawing.GraphicsStyle.INHERIT
        )
        assert rect.style.fill_color == expected

    @pytest.mark.parametrize(
        "css, fill",
        [
            ('[data-x=".#."] { fill: red } .a { fill: blue }', "#00f"),
            ('.a { fill: blue } [data-x=".#."] { fill: red }', "#f00"),
            ('#r { fill: red } [data-x=".#."][id] { fill: blue }', "#f00"),
            ("[data-x][id] { fill: red } .a { fill: blue }", "#f00"),
            (".a.a { fill: red } rect[data-x] { fill: blue }", "#f00"),
        ],
    )
    def test_svg_css_attribute_selector_specificity(self, css, fill):
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg"><style>{css}</style>'
            '<rect id="r" class="a" data-x=".#." width="10" height="10"/></svg>'
        )
        rect = svg.base_group.path_items[0]
        assert rect.style.fill_color == fpdf.drawing.color_from_hex_string(fill)

    def test_svg_css_attribute_selectors_linear_time(self):
        value = "],.# > [" * 20_000
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg"><style>'
            f'[data-x="{value}"] {{ fill: red }}'
            f'[data-x="{value}"{" " * 20_000}x] {{ fill: blue }}'
            f'</style><rect data-x="{value}" width="10" height="10"/></svg>'
        )
        rect = svg.base_group.path_items[0]
        assert rect.style.fill_color == fpdf.drawing.color_from_hex_string("#f00")

    @pytest.mark.parametrize(
        "css, pattern, lime",
        [
            # the contents of a <pattern> have the ancestors of the pattern too
            ("pattern rect", '<rect width="5" height="5"/>', True),
            ("#p rect", '<rect width="5" height="5"/>', True),
            ("pattern > rect", '<rect width="5" height="5"/>', True),
            ("g > rect", '<g><rect width="5" height="5"/></g>', True),
            ("svg pattern > g rect", '<g><rect width="5" height="5"/></g>', True),
            ("rect.a", '<rect class="a" width="5" height="5"/>', True),
            # and only the ancestors that they have
            ("g > rect", '<rect width="5" height="5"/>', False),
            ("defs rect", '<rect width="5" height="5"/>', False),
        ],
    )
    def test_svg_css_selectors_with_ancestors_in_a_pattern(self, css, pattern, lime):
        pdf = fpdf.FPDF()
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            f"<style>{css} {{ fill: lime }}</style>"
            f'<pattern id="p" width="10" height="10" patternUnits="userSpaceOnUse">'
            f'{pattern}</pattern><rect width="10" height="10" fill="url(#p)"/></svg>'
        ).draw_to_page(pdf)
        streams = re.findall(
            rb"/FlateDecode.*?stream\r?\n(.*?)\r?\nendstream", bytes(pdf.output()), re.S
        )
        tile = b"".join(zlib.decompress(stream) for stream in streams)
        assert (b"0 1 0 rg" in tile) == lime

    @pytest.mark.parametrize(
        "selector, lime",
        [
            ("pattern rect", True),
            ("pattern[id=p] rect", True),
            # the attributes that a pattern takes from the template are not its own
            ("pattern[width] rect", False),
        ],
    )
    def test_svg_css_selectors_with_ancestors_in_a_pattern_with_href(
        self, selector, lime
    ):
        # the contents of a pattern that refers to another are those of the template
        pdf = fpdf.FPDF()
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink" width="10" height="10">'
            f"<style>{selector} {{ fill: lime }}</style>"
            '<pattern id="t" width="10" height="10" patternUnits="userSpaceOnUse">'
            '<rect width="5" height="5"/></pattern>'
            '<pattern id="p" xlink:href="#t"/>'
            '<rect width="10" height="10" fill="url(#p)"/></svg>'
        ).draw_to_page(pdf)
        streams = re.findall(
            rb"/FlateDecode.*?stream\r?\n(.*?)\r?\nendstream", bytes(pdf.output()), re.S
        )
        content = b"".join(zlib.decompress(stream) for stream in streams)
        assert (b"0 1 0 rg" in content) == lime

    @pytest.mark.parametrize("href", [False, True])
    def test_svg_css_sibling_selectors_in_a_pattern(self, href):
        content = (
            '<circle class="start" r="1"/><g/>'
            '<rect width="1" height="1"/><rect width="2" height="2"/>'
        )
        attributes = 'width="10" height="10" patternUnits="userSpaceOnUse"'
        if href:
            patterns = (
                f'<pattern class="anchor" id="t" {attributes}>{content}</pattern>'
                '<pattern id="p" href="#t"/>'
            )
        else:
            patterns = (
                f'<g class="anchor"/><pattern id="p" {attributes}>{content}</pattern>'
            )
        pdf = fpdf.FPDF()
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            "<style>.anchor + #p > .start ~ rect { fill: lime } "
            "#p > rect + rect { stroke: red } "
            "#p > .start + rect { fill: red !important }</style>"
            f'{patterns}<rect width="10" height="10" fill="url(#p)"/></svg>'
        ).draw_to_page(pdf)
        streams = re.findall(
            rb"/FlateDecode.*?stream\r?\n(.*?)\r?\nendstream", bytes(pdf.output()), re.S
        )
        tile = b"".join(zlib.decompress(stream) for stream in streams)
        assert tile.count(b"0 1 0 rg") == 2
        assert tile.count(b"1 0 0 RG") == 1
        assert b"1 0 0 rg" not in tile

    def test_svg_css_descendant_selectors_linear_time(self):
        # what is known of each element is kept, so a long selector over deeply
        # nested elements is matched quickly
        depth = 100
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg"><style>'
            f"{'g ' * 31}rect {{ fill: red }} {'g > ' * 31}rect {{ stroke: red }}"
            "svg rect { stroke-width: 3 }"
            "</style>"
            + '<g class="x">' * depth
            + '<rect width="1" height="1"/>' * 100
            + "</g>" * depth
            + "</svg>"
        )
        group = svg.base_group
        while not isinstance(group.path_items[0], fpdf.drawing.PaintedPath):
            group = group.path_items[0]
        red = fpdf.drawing.color_from_hex_string("#f00")
        assert all(rect.style.fill_color == red for rect in group.path_items)
        assert all(rect.style.stroke_color == red for rect in group.path_items)
        assert all(rect.style.stroke_width == 3 for rect in group.path_items)

    def test_svg_switch_uses_the_first_unconditional_child(self):
        svg_data = """
            <svg xmlns="http://www.w3.org/2000/svg">
              <switch>
                <rect width="10" height="10" />
                <circle cx="5" cy="5" r="5" />
              </switch>
            </svg>
        """

        svg = fpdf.svg.SVGObject(svg_data)

        switch_group = svg.base_group.path_items[0]
        selected_shape = switch_group.path_items[0]
        assert isinstance(selected_shape, fpdf.drawing.PaintedPath)
        assert isinstance(
            selected_shape._root_graphics_context.path_items[1],
            fpdf.drawing.RoundedRectangle,
        )

    def test_svg_switch_skips_conditional_children_for_a_fallback(self):
        svg_data = """
            <svg xmlns="http://www.w3.org/2000/svg">
              <switch>
                <rect requiredFeatures="http://example.invalid/feature" width="10" height="10" />
                <circle cx="5" cy="5" r="5" />
              </switch>
            </svg>
        """

        svg = fpdf.svg.SVGObject(svg_data)

        switch_group = svg.base_group.path_items[0]
        selected_shape = switch_group.path_items[0]
        assert isinstance(selected_shape, fpdf.drawing.PaintedPath)
        assert isinstance(
            selected_shape._root_graphics_context.path_items[1], fpdf.drawing.Ellipse
        )

    def test_svg_rendering_image_over_page_break(self, tmp_path):
        pdf = fpdf.FPDF()
        pdf.add_page()
        pdf.y += 150
        pdf.image(parameters.svgfile("embedded-raster-images.svg"))
        # In the resulting document, a page break occurs before the image being rendered:
        assert_pdf_equal(
            pdf, GENERATED_PDF_DIR / "svg_rendering_image_over_page_break.pdf", tmp_path
        )

    @pytest.mark.parametrize(
        "text, baselines",
        [
            ('<text y="20">a</text>', ["20"]),
            # as Mermaid centers its labels: the y is on the middle of the x-height
            ('<text y="20" dominant-baseline="middle">a</text>', ["25.23"]),
            ('<text y="20" style="dominant-baseline: middle">a</text>', ["25.23"]),
            ('<g dominant-baseline="middle"><text y="20">a</text></g>', ["25.23"]),
            ('<text y="20" dominant-baseline="central">a</text>', ["25.11"]),
            ('<text y="20" dominant-baseline="hanging">a</text>', ["31.488"]),
            ('<text y="20" dominant-baseline="text-after-edge">a</text>', ["15.86"]),
            (
                '<text y="20">a<tspan dominant-baseline="middle">b</tspan>c</text>',
                ["20", "25.23", "20"],
            ),
            ('<text y="20" dominant-baseline="unknown">a</text>', ["20"]),
            # inherit is the dominant-baseline of the parent
            (
                (
                    '<g dominant-baseline="middle">'
                    '<text y="20" dominant-baseline="inherit">a</text></g>'
                ),
                ["25.23"],
            ),
            (
                (
                    '<g dominant-baseline="middle">'
                    '<text y="20" style="dominant-baseline: inherit">a</text></g>'
                ),
                ["25.23"],
            ),
            (
                (
                    '<g dominant-baseline="middle"><g dominant-baseline="inherit">'
                    '<text y="20" dominant-baseline="inherit">a</text></g></g>'
                ),
                ["25.23"],
            ),
            (
                (
                    '<text y="20" dominant-baseline="middle">a'
                    '<tspan dominant-baseline="inherit">b</tspan></text>'
                ),
                ["25.23", "25.23"],
            ),
            ('<text y="20" dominant-baseline="inherit">a</text>', ["20"]),
            # unset is inherit, and an invalid value is ignored
            (
                (
                    '<g dominant-baseline="middle">'
                    '<text y="20" style="dominant-baseline: unset">a</text></g>'
                ),
                ["25.23"],
            ),
            (
                (
                    '<g dominant-baseline="middle">'
                    '<text y="20" dominant-baseline="bogus">a</text></g>'
                ),
                ["25.23"],
            ),
            ('<text y="20" dominant-baseline="unset">a</text>', ["20"]),
            # alphabetic and auto are values, which reset the baseline of the parent
            (
                (
                    '<g dominant-baseline="middle">'
                    '<text y="20" dominant-baseline="alphabetic">a</text></g>'
                ),
                ["20"],
            ),
            (
                (
                    '<g dominant-baseline="middle">'
                    '<text y="20" dominant-baseline="auto">a</text></g>'
                ),
                ["20"],
            ),
            # a <use> gives the text it draws its dominant-baseline
            (
                (
                    '<defs><text id="l" y="20" font-size="20">a</text></defs>'
                    '<g dominant-baseline="middle"><use href="#l"/></g>'
                ),
                ["25.23"],
            ),
            (
                (
                    '<defs><text id="l" y="20" font-size="20">a</text></defs>'
                    '<use href="#l" dominant-baseline="middle"/>'
                ),
                ["25.23"],
            ),
            (
                (
                    '<defs><g id="l"><text y="20">a</text></g></defs>'
                    '<g dominant-baseline="middle"><use href="#l"/></g>'
                ),
                ["25.23"],
            ),
            (
                (
                    '<defs><text id="l" y="20" font-size="20" dominant-baseline="central">a</text>'
                    '</defs><g dominant-baseline="middle"><use href="#l"/></g>'
                ),
                ["25.11"],
            ),
            (
                (
                    '<defs><text id="l" y="20" font-size="20">a</text></defs>'
                    '<g dominant-baseline="middle"><use href="#l" '
                    'dominant-baseline="inherit"/></g>'
                ),
                ["25.23"],
            ),
        ],
    )
    def test_svg_text_dominant_baseline(self, text, baselines):
        # with the metrics of Helvetica: x-height 523, ascender 718, descender -207
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40" '
            f'font-family="helvetica" font-size="20">{text}</svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert re.findall(r"1 0 0 -1 [\d.]+ ([\d.]+) Tm", output) == baselines

    def test_svg_text_dominant_baseline_use_keeps_font_size(self):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40" '
            'font-family="helvetica"><defs><text id="t" y="20">a</text></defs>'
            '<g font-size="20"><use href="#t" dominant-baseline="auto"/></g></svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert re.findall(r"([\d.]+) Tf", output) == ["12"]
        assert re.findall(r"1 0 0 -1 [\d.]+ ([\d.]+) Tm", output) == ["20"]

    @pytest.mark.parametrize(
        "style",
        [
            'style="dominant-baseline: bogus"',
            'class="bad"',
        ],
    )
    def test_svg_text_dominant_baseline_invalid_declaration(self, style):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40" '
            'font-family="helvetica" font-size="20">'
            "<style>.bad { dominant-baseline: bogus }</style>"
            f'<text y="20" dominant-baseline="middle" {style}>a</text></svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert re.findall(r"1 0 0 -1 [\d.]+ ([\d.]+) Tm", output) == ["25.23"]

    @pytest.mark.parametrize("baseline, y", [("auto", "20"), ("middle", "24.5")])
    def test_svg_text_dominant_baseline_use_keeps_text_style(self, baseline, y):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40" '
            'font-family="times" font-size="20">'
            '<g letter-spacing="0.2em" text-anchor="end">'
            '<text id="t" x="50" y="20">ab</text></g>'
            f'<use href="#t" dominant-baseline="{baseline}"/></svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert "/BaseFont /Times-Roman" in output
        original, copy = re.findall(r"BT (.*?) ET", output)
        assert "4 Tc" in original
        assert copy == original.replace(" 20 Tm", f" {y} Tm")

    def test_svg_text_dominant_baseline_use_ignores_root_font_size(self):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40" '
            'font-family="helvetica" font-size="20">'
            '<defs><text id="t" y="20">ab</text></defs>'
            '<use href="#t" dominant-baseline="auto"/></svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert re.findall(r"([\d.]+) Tf", output) == ["12"]

    @pytest.mark.parametrize(
        "defs, style",
        [
            ("", "dominant-baseline: middle; dominant-baseline: bogus"),
            ("", "dominant-baseline: var(--b, middle)"),
            (
                "<style>text { --b: middle }</style>",
                "dominant-baseline: var(--b)",
            ),
        ],
    )
    def test_svg_text_dominant_baseline_declarations(self, defs, style):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40" '
            f'font-family="times" font-size="20">{defs}'
            f'<text y="20" style="{style}">a</text></svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert re.findall(r"1 0 0 -1 [\d.]+ ([\d.]+) Tm", output) == ["24.5"]

    @pytest.mark.parametrize(
        "font_file, baseline",
        [
            # its x-height, 536 of 1000
            ("NotoSans-Regular.ttf", "25.36"),
            # without one in its OS/2 table, half its ascender, 928 of 1000
            ("DejaVuSans.ttf", "24.64"),
        ],
    )
    def test_svg_text_dominant_baseline_ttf_font(self, font_file, baseline):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        pdf.add_font(family="custom", fname=HERE.parent / "fonts" / font_file)
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40" '
            'font-family="custom" font-size="20">'
            '<text y="20" dominant-baseline="middle">a</text></svg>'
        ).draw_to_page(pdf)
        assert f"1 0 0 -1 0 {baseline} Tm" in bytes(pdf.output()).decode("latin-1")

    def test_svg_text_dominant_baseline_bounding_box(self):
        text = fpdf.drawing.Text(
            0,
            10,
            (
                fpdf.drawing.TextRun(
                    "a", "helvetica", "", 10, dominant_baseline="middle"
                ),
            ),
        )
        bbox, _ = text.bounding_box(fpdf.drawing.Point(0, 0))
        # estimated with an x-height of half an em, 2.5 lower
        assert (bbox.y0, bbox.y1) == pytest.approx((10 + 2.5 - 8, 10 + 2.5 + 2))

    def test_svg_text_ttf_font(self, tmp_path):
        pdf = fpdf.FPDF()
        pdf.add_page()
        pdf.add_font(
            family="serif", style="", fname=HERE.parent / "fonts" / "DejaVuSans.ttf"
        )
        pdf.image(
            name=HERE / "svg_sources" / "ocanada.svg",
            x=pdf.l_margin,
            y=pdf.t_margin,
            w=pdf.epw,
            h=pdf.eph,
            keep_aspect_ratio=True,
        )
        assert_pdf_equal(
            pdf,
            GENERATED_PDF_DIR / "ocanada.pdf",
            tmp_path,
        )

    @pytest.mark.parametrize(
        "text_attributes, color_operators",
        [
            ('fill="black"', "0 g"),
            ('fill="#808080" stroke="black"', "0.502 g 0 G"),
            ('style="fill:#000000;stroke:none"', "0 g"),
        ],
    )
    def test_svg_text_gray_color_in_styled_tspan(
        self, text_attributes, color_operators
    ):
        # Inkscape writes every text like this: a <tspan> with its own style
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="20">'
            f'<text x="1" y="10" {text_attributes}>'
            '<tspan style="stroke-width:0.26">Hi</tspan></text></svg>'
        )
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        svg.draw_to_page(pdf)
        assert f"{color_operators} [] 0 d BT" in bytes(pdf.output()).decode("latin-1")

    @pytest.mark.parametrize(
        "svg_body, font_sizes",
        [
            (
                (
                    '<svg xmlns="http://www.w3.org/2000/svg" style="font-size:20px">'
                    '<text y="10" style="font-size:0.8em">a</text></svg>'
                ),
                ["12"],
            ),
            (
                (
                    '<svg xmlns="http://www.w3.org/2000/svg">'
                    '<text y="10" font-size="150%">a</text></svg>'
                ),
                ["18"],
            ),
            (
                (
                    '<svg xmlns="http://www.w3.org/2000/svg" font-size="10px">'
                    '<g font-size="2em"><text y="10" font-size="0.5em">a</text></g></svg>'
                ),
                ["7.5"],
            ),
            (
                (
                    '<svg xmlns="http://www.w3.org/2000/svg"><text y="10" font-size="20px">'
                    'a<tspan font-size="2ex">b</tspan></text></svg>'
                ),
                ["15", "15"],
            ),
            (
                (
                    '<svg xmlns="http://www.w3.org/2000/svg">'
                    '<g style="font-size:2em"><text y="10">a</text></g></svg>'
                ),
                ["24"],
            ),
        ],
    )
    def test_svg_relative_font_size(self, svg_body, font_sizes):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(svg_body).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert re.findall(r"/F\d+ ([\d.]+) Tf", output) == font_sizes

    @pytest.mark.parametrize(
        "pattern_content, font_sizes",
        [
            ('<rect width="5" height="5"/>', []),
            ('<text y="5" font-size="0.5em">a</text>', [b"6"]),
        ],
    )
    def test_svg_relative_font_size_in_pattern(self, pattern_content, font_sizes):
        # the ancestors of a <pattern> give its contents their font size too
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
            'font-size="2em"><defs><g font-size="50%"><pattern id="p" width="10" '
            f'height="10" patternUnits="userSpaceOnUse">{pattern_content}</pattern>'
            '</g></defs><rect width="100" height="100" fill="url(#p)"/></svg>'
        )
        pdf = fpdf.FPDF()
        pdf.add_page()
        svg.draw_to_page(pdf)
        output = bytes(pdf.output())
        streams = re.findall(
            rb"/FlateDecode.*?stream\r?\n(.*?)\r?\nendstream", output, re.S
        )
        contents = b"".join(zlib.decompress(stream) for stream in streams)
        assert re.findall(rb"/F\d+ ([\d.]+) Tf", contents) == font_sizes

    @pytest.mark.parametrize(
        "css",
        [
            "@import url(theme.css); .a { fill: red }",
            # a ";" in the URL, as Google Fonts writes font weights
            (
                "@import url('https://fonts.googleapis.com/css2?family=Inter:wght@600;700');"
                ".a { fill: red }"
            ),
            '@charset "utf-8"; @import "theme.css" screen; .a { fill: red }',
            # a ")" or ";" in a quoted URL, and escaped quotes and parentheses
            '@import url("theme(x);dark.css"); .a { fill: red }',
            r'@import "x\";y.css"; @import url(a\);b.css); .a { fill: red }',
            # an at-rule left unterminated at the end
            ".a { fill: red } @import url(theme.css)",
        ],
    )
    def test_svg_css_rules_after_at_statements(self, css):
        # an @import or @charset before the rules no longer hides the first of them
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg"><style>{css}</style>'
            '<rect class="a" width="10" height="10"/></svg>'
        )
        rect = svg.base_group.path_items[0]
        assert rect.style.fill_color == fpdf.drawing.color_from_hex_string("#f00")

    @pytest.mark.parametrize(
        "css",
        [
            ".a { fill: url(#paint@dark); stroke: red; }",
            '.a { font-family: "x;@a"; stroke: red; }',
            ".a { font-family: x\\@a; stroke: red; }",
            "@media screen { .a { fill: url(#p@d); stroke: red; } }",
            "@import url(theme.css); .a { fill: url(#p@d); stroke: red; }",
        ],
    )
    def test_svg_css_at_sign_inside_a_declaration(self, css):
        # only an @ that starts a statement begins an at-rule
        assert fpdf.svg._strip_css_at_statements(css) == css.replace(
            "@import url(theme.css);", ""
        )
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg"><style>{css}</style>'
            '<rect class="a" width="10" height="10"/></svg>'
        )
        rect = svg.base_group.path_items[0]
        assert rect.style.stroke_color == fpdf.drawing.color_from_hex_string("#f00")

    @pytest.mark.parametrize(
        "start, repeated, end",
        [
            ("@", "a", " {}"),
            ("", "@a ", "{}"),
            ("", '@x "', "\n"),
        ],
    )
    def test_svg_css_at_statements_linear_time(self, start, repeated, end):
        # at-rules without a ";" are scanned once, not again from every "@"
        css = start + repeated * 50_000 + end + " .a { fill: red }"
        stripped = fpdf.svg._strip_css_at_statements(css)
        assert stripped.endswith(".a { fill: red }")

    @pytest.mark.parametrize(
        "text, font_sizes",
        [
            # the CSS Fonts scale around medium, 16px (12pt)
            ('<text y="10" font-size="large">a</text>', ["14.4"]),
            ('<text y="10" style="font-size: X-Small">a</text>', ["9"]),
            ('<text y="10" font-size="medium">a</text>', ["12"]),
            # larger and smaller scale the inherited size by 1.2
            ('<g font-size="20"><text y="10" font-size="larger">a</text></g>', ["24"]),
            ('<g font-size="24"><text y="10" font-size="smaller">a</text></g>', ["20"]),
            (
                '<g font-size="large"><text y="10" font-size="2em">a</text></g>',
                ["28.8"],
            ),
        ],
    )
    def test_svg_font_size_keywords(self, text, font_sizes):
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg">{text}</svg>'
        ).draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert re.findall(r"/F\d+ ([\d.]+) Tf", output) == font_sizes

    @pytest.mark.parametrize(
        "hidden_rect",
        [
            '<rect width="10" height="10" display="none"/>',
            # a hidden Inkscape layer
            '<g style="display:none"><rect width="10" height="10"/></g>',
            (
                "<style>.hidden { display: none }</style>"
                '<rect class="hidden" width="10" height="10"/>'
            ),
        ],
    )
    def test_svg_display_none(self, hidden_rect):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50">'
            f'{hidden_rect}<circle cx="25" cy="25" r="3"/></svg>'
        )
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        svg.draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert " re " not in output  # the rectangle
        assert " c " in output  # the circle

    def test_svg_use_position_with_units(self):
        """The x and y of a <use> are lengths, so they may have a unit."""
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50">'
            '<defs><rect id="square" width="10" height="10"/></defs>'
            '<use href="#square" x="20px" y="1in"/></svg>'
        )
        use = svg.base_group.path_items[0]
        assert use.transform == fpdf.drawing.Transform.translation(15, 72)

    @pytest.mark.parametrize(
        "content",
        [
            # a clone of a clone, as Inkscape writes them
            (
                '<rect id="square" width="10" height="10"/>'
                '<use id="clone" href="#square" x="10"/>'
                '<use href="#clone" y="20"/>'
            ),
            (
                '<defs><rect id="square" width="10" height="10"/>'
                '<use id="clone" href="#square" x="10"/></defs>'
                '<use href="#clone" y="20"/>'
            ),
            # references to elements defined later, as in browsers
            (
                '<use href="#clone" y="20"/><use id="clone" href="#square" x="10"/>'
                '<rect id="square" width="10" height="10"/>'
            ),
        ],
    )
    def test_svg_use_of_use(self, content):
        """A <use> can reference another <use>, defined before or after it."""
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50">'
            f"{content}</svg>"
        )
        outer = next(
            item
            for item in svg.base_group.path_items
            if item.transform == fpdf.drawing.Transform.translation(0, 20)
        )
        assert outer.transform == fpdf.drawing.Transform.translation(0, 20)
        inner = outer.path_items[0]
        assert inner.transform == fpdf.drawing.Transform.translation(10, 0)
        assert isinstance(inner.path_items[0], fpdf.drawing.PaintedPath)

    @pytest.mark.parametrize(
        "referenced",
        [
            '<rect id="hidden" display="none" width="10" height="10"/>',
            # and of an id that is not defined
            "",
        ],
    )
    def test_svg_use_of_use_of_nothing(self, referenced, caplog):
        """A <use> of a <use> that draws nothing draws nothing either."""
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50">'
            f'<defs>{referenced}<use id="clone" href="#hidden"/></defs>'
            '<use href="#clone"/></svg>'
        )
        outer = svg.base_group.path_items[0]
        assert outer.path_items[0].path_items == []
        assert "#clone" not in caplog.text

    @pytest.mark.parametrize(
        "clip_path",
        [
            '<clipPath id="c"/>',
            # children that cannot be part of a clipping path
            '<clipPath id="c"><g><rect width="5" height="5"/></g></clipPath>',
            '<clipPath id="c"><switch><rect width="5" height="5"/></switch></clipPath>',
        ],
    )
    def test_svg_empty_clip_path(self, clip_path):
        """A clipping path without any shape clips the whole element away."""
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            f'{clip_path}<rect width="10" height="10" fill="red" clip-path="url(#c)"/>'
            "</svg>"
        ).draw_to_page(pdf)
        assert "1 0 0 rg 0 0 m W n 0 0 m 0 0 10 10 re f" in bytes(pdf.output()).decode(
            "latin-1"
        )

    @pytest.mark.parametrize("target", ["", '<rect id="c" width="5" height="5"/>'])
    def test_svg_clip_path_reference_to_nothing(self, target, caplog):
        """Browsers draw an element whose clip-path references no clipPath unclipped."""
        svg = fpdf.svg.SVGObject(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs>{target}'
            '</defs><path d="M0 0h5v5z" fill="red" clip-path="url(#c)"/></svg>'
        )
        assert svg.base_group.path_items[-1].clipping_path is None
        assert (
            "Ignoring clip-path reference to nonexistent <clipPath> #c" in caplog.text
        )

    def test_svg_line_in_clip_path(self):
        """A <line> has no area, so a clipping path made of it clips everything away."""
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            '<clipPath id="c"><line x1="0" y1="5" x2="10" y2="5"/></clipPath>'
            '<rect width="10" height="10" fill="red" clip-path="url(#c)"/></svg>'
        )
        assert isinstance(svg.cross_references["#c"], fpdf.drawing.ClippingPath)
        svg.draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert "0 5 m 10 5 l W n 0 0 m 0 0 10 10 re f" in output

    def test_svg_display_none_referenced(self):
        """An element in a hidden group can still be drawn by a <use>."""
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50">'
            '<g display="none"><rect id="square" width="10" height="10"/></g>'
            '<use href="#square" x="20"/></svg>'
        )
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        svg.draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert output.count(" re ") == 1

    @pytest.mark.parametrize(
        "svg_data",
        [
            (
                '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50" '
                'display="none"><rect width="10" height="10"/></svg>'
            ),
            (
                '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50">'
                '<rect id="square" width="10" height="10" display="none"/>'
                '<use href="#square" x="20"/></svg>'
            ),
            (
                '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50">'
                '<defs><rect id="square" width="10" height="10" display="none"/>'
                '</defs><use href="#square" x="20"/></svg>'
            ),
        ],
    )
    def test_svg_display_none_nothing_drawn(self, svg_data):
        """A hidden <svg>, or a <use> of an element that is itself hidden."""
        svg = fpdf.svg.SVGObject(svg_data)
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        svg.draw_to_page(pdf)
        assert " re " not in bytes(pdf.output()).decode("latin-1")

    def test_svg_display_none_tspan(self):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50">'
            '<text x="1" y="10">ab<tspan display="none">cd</tspan>ef</text></svg>'
        )
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        svg.draw_to_page(pdf)
        output = bytes(pdf.output()).decode("latin-1")
        assert "(ab) Tj" in output
        assert "(ef) Tj" in output
        assert "cd" not in output

    @pytest.mark.parametrize(
        "declaration, file_encoding, from_file_kwargs",
        [
            ('<?xml version="1.0" encoding="iso-8859-1"?>', "latin-1", {}),
            ("", "utf-8", {}),
            ("", "latin-1", {"encoding": "latin-1"}),
        ],
    )
    def test_svg_from_file_encoding(
        self, tmp_path, declaration, file_encoding, from_file_kwargs
    ):
        svg_path = tmp_path / "text.svg"
        svg_path.write_bytes(
            (
                f'{declaration}<svg xmlns="http://www.w3.org/2000/svg" width="50" '
                'height="20"><text x="1" y="10" font-family="helvetica">Z\u00fcrich'
                "</text></svg>"
            ).encode(file_encoding)
        )
        svg = fpdf.svg.SVGObject.from_file(svg_path, **from_file_kwargs)
        pdf = fpdf.FPDF()
        pdf.compress = False
        pdf.add_page()
        svg.draw_to_page(pdf)
        assert "(Z\u00fcrich) Tj" in bytes(pdf.output()).decode("latin-1")

    @pytest.mark.parametrize("text", ["a \u2013 b", "price: \u20ac5", "\u2192 next"])
    def test_svg_text_core_font_unsupported_character(self, text):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="50" height="20">'
            f'<text x="1" y="10" font-family="helvetica">{text}</text></svg>'
        )
        pdf = fpdf.FPDF()
        pdf.add_page()
        pdf.set_font("helvetica")
        # The same error as for text written with cell()
        with pytest.raises(fpdf.errors.FPDFUnicodeEncodingException) as cell_error:
            pdf.cell(text=text)
        with pytest.raises(fpdf.errors.FPDFUnicodeEncodingException) as svg_error:
            svg.draw_to_page(pdf)
        assert str(svg_error.value) == str(cell_error.value)

    def test_svg_symbol(self):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink">'
            "<defs>"
            '<symbol id="rond" width="10" height="10" viewBox="0 0 2 2"><circle cx="1" cy="1" r="1" fill="red"/></symbol>'
            "</defs>"
            '<use href="#rond" x="10" y="10" width="40" height="40"/>'
            "</svg>"
        )
        svg = fpdf.svg.SVGObject(svg_data)
        assert svg is not None
        assert "#rond" in svg.cross_references

    def test_svg_symbol_uses_symbol_dimensions(self):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 20">'
            '<symbol id="myDot" width="10" height="10" viewBox="0 0 2 2">'
            '<circle cx="1" cy="1" r="1" />'
            "</symbol>"
            '<use href="#myDot" x="5" y="5" />'
            "</svg>"
        )
        svg = fpdf.svg.SVGObject(svg_data)
        symbol_use = svg.base_group.path_items[0]
        assert tuple(symbol_use.transform) == pytest.approx((10, 0, 0, 10, 5, 5))
        clipped = symbol_use.path_items[0]
        assert tuple(clipped.path_items[0].transform) == pytest.approx(
            (0.5, 0, 0, 0.5, 0, 0)
        )

    def test_svg_symbol_use_dimensions_override_symbol_dimensions(self):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 20">'
            '<symbol id="myDot" width="10" height="10" viewBox="0 0 2 2">'
            '<circle cx="1" cy="1" r="1" />'
            "</symbol>"
            '<use href="#myDot" x="5" y="5" width="40" height="20" />'
            "</svg>"
        )
        svg = fpdf.svg.SVGObject(svg_data)
        symbol_use = svg.base_group.path_items[0]
        # the viewBox is fitted in the width and height, centered, as in browsers
        assert tuple(symbol_use.transform) == pytest.approx((20, 0, 0, 20, 15, 5))

    @pytest.mark.parametrize(
        "aspect_ratio, size, transform",
        [
            # the viewBox 2 x 2 of the symbol, in the width and height of the <use>
            ("xMidYMid meet", (40, 20), (20, 0, 0, 20, 15, 5)),
            ("xMinYMid meet", (40, 20), (20, 0, 0, 20, 5, 5)),
            ("xMaxYMid meet", (40, 20), (20, 0, 0, 20, 25, 5)),
            ("xMidYMin meet", (20, 40), (20, 0, 0, 20, 5, 5)),
            ("xMidYMid meet", (20, 40), (20, 0, 0, 20, 5, 15)),
            ("xMidYMax meet", (20, 40), (20, 0, 0, 20, 5, 25)),
            ("none", (40, 20), (40, 0, 0, 20, 5, 5)),
            ("defer none", (40, 20), (40, 0, 0, 20, 5, 5)),
            # slice fills the width and height
            ("xMidYMid slice", (40, 20), (40, 0, 0, 40, 5, -5)),
            ("xMinYMin slice", (40, 20), (40, 0, 0, 40, 5, 5)),
        ],
    )
    def test_svg_symbol_preserve_aspect_ratio(self, aspect_ratio, size, transform):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80">'
            f'<symbol id="myDot" viewBox="0 0 2 2" preserveAspectRatio="{aspect_ratio}">'
            '<circle cx="1" cy="1" r="1" />'
            "</symbol>"
            f'<use href="#myDot" x="5" y="5" width="{size[0]}" height="{size[1]}" />'
            "</svg>"
        )
        svg = fpdf.svg.SVGObject(svg_data)
        symbol_use = svg.base_group.path_items[0]
        assert tuple(symbol_use.transform) == pytest.approx(transform)

    @pytest.mark.parametrize(
        "aspect_ratio, size, viewport",
        [
            # the part of the unit square of the viewBox that is in the width and
            # height of the <use>, which a slice overflows
            ("xMidYMid slice", (40, 20), (0, 0.25, 1, 0.5)),
            ("xMinYMin slice", (40, 20), (0, 0, 1, 0.5)),
            ("xMaxYMax slice", (40, 20), (0, 0.5, 1, 0.5)),
            ("xMidYMid slice", (20, 40), (0.25, 0, 0.5, 1)),
            ("defer xMidYMid slice", (20, 40), (0.25, 0, 0.5, 1)),
        ],
    )
    def test_svg_symbol_slice_is_clipped_to_the_viewport(
        self, aspect_ratio, size, viewport
    ):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80">'
            f'<symbol id="myDot" viewBox="0 0 2 2" preserveAspectRatio="{aspect_ratio}">'
            '<circle cx="1" cy="1" r="1" />'
            "</symbol>"
            f'<use href="#myDot" x="5" y="5" width="{size[0]}" height="{size[1]}" />'
            "</svg>"
        )
        svg = fpdf.svg.SVGObject(svg_data)
        clipped = svg.base_group.path_items[0].path_items[0]
        box, _ = clipped.clipping_path.bounding_box(fpdf.drawing.Point(0, 0))
        assert (box.x0, box.y0, box.x1 - box.x0, box.y1 - box.y0) == pytest.approx(
            viewport
        )

    @pytest.mark.parametrize("aspect_ratio", ["xMidYMid meet", "none"])
    def test_svg_symbol_with_visible_overflow_is_not_clipped(self, aspect_ratio):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80">'
            f'<symbol id="myDot" viewBox="0 0 2 2" preserveAspectRatio="{aspect_ratio}" overflow="visible">'
            '<circle cx="1" cy="1" r="1" />'
            "</symbol>"
            '<use href="#myDot" width="40" height="20" />'
            "</svg>"
        )
        svg = fpdf.svg.SVGObject(svg_data)
        assert svg.base_group.path_items[0].path_items[0].clipping_path is None

    @pytest.mark.parametrize("viewbox", ["0 0 nan 2", "0 0 2 inf"])
    def test_svg_symbol_not_finite_viewbox(self, viewbox):
        with pytest.raises(ValueError, match="invalid viewBox"):
            fpdf.svg.SVGObject(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 20">'
                f'<symbol id="myDot" width="10" height="10" viewBox="{viewbox}">'
                '<circle cx="1" cy="1" r="1"/></symbol>'
                '<use href="#myDot" x="5" y="5"/></svg>'
            )

    def test_svg_symbol_viewbox_origin_is_translated_before_scaling(self):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 20">'
            '<symbol id="myDot" width="10" height="10" viewBox="10 10 2 2">'
            '<circle cx="11" cy="11" r="1" />'
            "</symbol>"
            '<use href="#myDot" x="5" y="5" />'
            "</svg>"
        )
        svg = fpdf.svg.SVGObject(svg_data)
        symbol_use = svg.base_group.path_items[0]
        assert tuple(symbol_use.transform) == pytest.approx((10, 0, 0, 10, 5, 5))
        clipped = symbol_use.path_items[0]
        assert tuple(clipped.path_items[0].transform) == pytest.approx(
            (0.5, 0, 0, 0.5, -5, -5)
        )

    def test_use_width_height_do_not_scale_non_symbol_references(self):
        svg_data = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 20">'
            '<defs><path id="path" d="M 0 0 L 1 2 Z"/></defs>'
            '<use href="#path" x="5" y="5" width="40" height="20" />'
            "</svg>"
        )
        svg = fpdf.svg.SVGObject(svg_data)
        path_use = svg.base_group.path_items[0]
        assert tuple(path_use.transform) == pytest.approx((1, 0, 0, 1, 5, 5))


def _draw_svg(svg_body, width=100, height=100):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{width}" height="{height}">{svg_body}</svg>'
    ).draw_to_page(pdf)
    return bytes(pdf.output()).decode("latin-1")


_CLIP_50 = '<clipPath id="c"><rect width="50" height="50"/></clipPath>'
_SQUARE = '<rect width="100" height="100" fill="red"/>'


def test_svg_clip_path_transform():
    def draw(body):
        pdf = FPDF()
        pdf.add_page()
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">{body}</svg>'
        pdf.image(io.BytesIO(svg.encode()), w=100)
        return bytes(pdf.pages[1].contents)

    assert draw(
        '<clipPath id="c" transform="translate(20 20)"><rect width="30" height="30"/>'
        '</clipPath><rect width="90" height="90" clip-path="url(#c)"/>'
    ) == draw(
        '<clipPath id="c"><rect width="30" height="30" transform="translate(20 20)"/>'
        '</clipPath><rect width="90" height="90" clip-path="url(#c)"/>'
    )
    assert draw(
        '<clipPath id="c" transform="scale(2)"><rect width="30" height="30"'
        ' transform="translate(5 5)"/></clipPath><rect width="90" height="90"'
        ' clip-path="url(#c)"/>'
    ) == draw(
        '<clipPath id="c"><rect width="30" height="30" transform="scale(2) translate(5'
        ' 5)"/></clipPath><rect width="90" height="90" clip-path="url(#c)"/>'
    )


@pytest.mark.parametrize(
    "svg_body",
    [
        pytest.param(f'<g clip-path="url(#c)">{_SQUARE}</g>', id="g"),
        pytest.param(f'<g style="clip-path: url(#c)">{_SQUARE}</g>', id="g-style"),
        pytest.param(
            f'<style>.k{{clip-path:url(#c)}}</style><g class="k">{_SQUARE}</g>',
            id="g-class",
        ),
        pytest.param(f'<switch clip-path="url(#c)">{_SQUARE}</switch>', id="switch"),
        pytest.param(f'<a clip-path="url(#c)">{_SQUARE}</a>', id="a"),
        pytest.param(f'<g clip-path="url(#c)"><g>{_SQUARE}</g></g>', id="g-in-the-g"),
        pytest.param(
            f'<defs>{_SQUARE.replace("<rect", "<rect id=" + chr(34) + "r" + chr(34))}</defs>'
            '<use href="#r" clip-path="url(#c)"/>',
            id="use",
        ),
        pytest.param(
            f'<defs><g id="r" clip-path="url(#c)">{_SQUARE}</g></defs><use href="#r"/>',
            id="use-of-a-g",
        ),
        pytest.param(
            f'<defs><g id="r" clip-path="url(#c)">{_SQUARE}</g></defs>'
            '<use href="#r" x="10"/>',
            id="use-of-a-g-with-x",
        ),
        pytest.param(
            '<g clip-path="url(#c)"><text y="50">Hello</text></g>',
            id="text",
        ),
        pytest.param(
            '<g style="clip-path: url(#c)"><text y="50" transform="translate(5 5)">Hi</text></g>',
            id="text-with-transform",
        ),
    ],
)
def test_svg_clip_path_of_a_container(svg_body):
    """A clip-path of a <g>, <switch>, <a> or <use> clips what they draw, once."""
    output = _draw_svg(_CLIP_50 + svg_body)
    assert output.count(" W n ") == 1
    clip = output.index("0 0 m 0 0 50 50 re W n")
    assert clip < max(output.rfind(" re f"), output.rfind(" Tj"), output.rfind(" TJ"))


@pytest.mark.parametrize(
    "clip_path",
    [
        pytest.param("none", id="none"),
        pytest.param("url(#nope)", id="missing-clip-path"),
        pytest.param("", id="empty-value"),
    ],
)
def test_svg_clip_path_of_a_container_that_clips_nothing(clip_path):
    output = _draw_svg(_CLIP_50 + f'<g clip-path="{clip_path}">{_SQUARE}</g>')
    assert " W n " not in output


def test_svg_clip_path_of_a_container_does_not_clip_its_siblings():
    output = _draw_svg(
        _CLIP_50 + f'<g clip-path="url(#c)">{_SQUARE}</g><rect width="9" height="9"/>'
    )
    assert output.count(" W n ") == 1
    assert output.index(" W n ") < output.index("0 0 100 100 re f")
    assert output.index("0 0 100 100 re f") < output.index("0 0 9 9 re f")


def test_svg_clip_path_of_a_container_clips_its_children_too():
    output = _draw_svg(
        _CLIP_50
        + '<clipPath id="d"><rect width="30" height="30"/></clipPath>'
        + '<g clip-path="url(#c)"><rect width="100" height="100" clip-path="url(#d)"/></g>'
    )
    assert "0 0 m 0 0 50 50 re W n" in output
    assert "0 0 m 0 0 30 30 re W n" in output
    assert output.index("0 0 50 50 re W n") < output.index("0 0 30 30 re W n")


def test_svg_clip_path_of_a_container_is_in_its_transformed_space():
    """The clip-path of a <g> clips in the user space of the <g>, with its transform."""
    output = _draw_svg(
        _CLIP_50 + f'<g transform="translate(20 10)" clip-path="url(#c)">{_SQUARE}</g>'
    )
    assert re.search(r"1 0 0 1 20 10 cm [^Q]*0 0 50 50 re W n", output)


@pytest.mark.parametrize("child", ["path", "group", "rect", "use"])
def test_svg_transform_of_a_clip_path_shape_does_not_move_the_content(child):
    """
    The transform of a shape of a <clipPath> moves the shape but not what follows it,
    as in the clipping paths that PyMuPDF writes, which flip every clipping path.
    """
    flip = 'transform="matrix(1,0,0,-1,0,100)"'
    content = {
        "path": '<path d="M0 0H50V100" fill="red" clip-path="url(#c)"/>',
        "group": '<g clip-path="url(#c)"><path d="M0 0H50V100" fill="red"/></g>',
        "rect": '<rect width="20" height="30" fill="red" clip-path="url(#c)"/>',
        "use": '<use href="#p" clip-path="url(#c)"/>',
    }[child]
    output = _draw_svg(
        f'<defs><path id="p" d="M0 0H50V100" fill="red"/>'
        f'<clipPath id="c"><path {flip} d="M0 0H70V70H0Z"/></clipPath></defs>' + content
    )
    # the points of the clipping path are flipped, and nothing after it
    assert "0 100 m 70 100 l 70 30 l 0 30 l h W n" in output
    assert "1 0 0 -1 0 100 cm" not in output.split(" W n", 1)[1]


def test_svg_image_percentages():
    def draw(body):
        pdf = FPDF()
        pdf.add_page()
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">{body}</svg>'
        pdf.image(io.BytesIO(svg.encode()), w=100)
        return bytes(pdf.pages[1].contents)

    assert draw(
        '<image href="'
        + TINY_PNG_DATA_URI
        + '" x="10%" y="10%" width="50%" height="50%" preserveAspectRatio="none"/>'
    ) == draw(
        '<image href="'
        + TINY_PNG_DATA_URI
        + '" x="20" y="10" width="100" height="50" preserveAspectRatio="none"/>'
    )


@pytest.mark.parametrize(
    "size",
    [
        'width="0%" height="50%"',
        'width="50%" height="0%"',
        'width="0%" height="0%"',
        'width="0" height="50"',
        'width="50" height="0px"',
        'width="-50" height="50" preserveAspectRatio="xMidYMid slice"',
        'width="50" height="-50" preserveAspectRatio="xMidYMid slice"',
    ],
)
def test_svg_image_of_nonpositive_size_is_not_rendered(size):
    pdf = FPDF()
    pdf.add_page()
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">'
        f'<image href="{TINY_PNG_DATA_URI}" {size}/></svg>'
    )
    pdf.image(io.BytesIO(svg.encode()), w=100)
    assert b" Do" not in pdf.pages[1].contents


@pytest.mark.parametrize("transform", ["scale(0)", "scale(0 1)", "matrix(0 0 0 0 0 0)"])
def test_svg_clip_path_shape_with_a_collapsing_transform_clips_everything(transform):
    """A shape that the transform collapses has no area: it makes no error."""
    output = _draw_svg(
        f'<defs><clipPath id="c"><path d="M0 0H50V50Z" transform="{transform}"/>'
        '</clipPath></defs><rect width="100" height="100" fill="red" '
        'clip-path="url(#c)"/><rect x="0" y="80" width="10" height="10" fill="blue"/>'
    )
    # the clip is empty, and the rectangle that is not clipped is drawn
    assert "0 0 m W n" in output
    assert "0 0 1 rg" in output and "0 80 10 10 re f" in output


@pytest.mark.parametrize(
    "use_attributes",
    ['width="100" height="100"', 'x="30" y="30" width="50" height="50"'],
)
def test_svg_clip_path_of_a_use_of_a_symbol_is_not_scaled(use_attributes):
    """The clip of a <use> is in its user space, not in the scaled space of its symbol."""
    output = _draw_svg(
        '<defs><clipPath id="c"><rect width="20" height="20"/></clipPath>'
        '<symbol id="s" viewBox="0 0 100 100"><rect width="100" height="100"/>'
        f'</symbol></defs><use href="#s" {use_attributes} clip-path="url(#c)"/>'
    )
    # the 20 x 20 clip comes before the scale and the translation of the symbol
    assert output.index("0 0 20 20 re W n") < output.index("0.01 0 0 0.01 0 0 cm")


def test_svg_clip_path_shape_without_transform_has_nothing_to_undo():
    output = _draw_svg(_CLIP_50 + f'<g clip-path="url(#c)">{_SQUARE}</g>')
    assert "re W n q" in output


def test_user_space_gradient_tracks_svg_image_transform(tmp_path):
    svg_data = """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 50">
            <defs>
            <linearGradient id="g" x1="5" y1="5" x2="45" y2="45" gradientUnits="userSpaceOnUse">
                <stop offset="0" stop-color="#ff0000" />
                <stop offset="1" stop-color="#0000ff" />
            </linearGradient>
            </defs>
            <rect width="50" height="50" fill="url(#g)" />
        </svg>
        """
    pdf = fpdf.FPDF(unit="mm", format=(180, 70))
    pdf.set_margin(0)
    pdf.add_page()

    pdf.image(BytesIO(svg_data.encode()), x=10, y=10)

    pdf.image(BytesIO(svg_data.encode()), x=95, y=10)

    assert_pdf_equal(
        pdf,
        GENERATED_PDF_DIR / "gradient_user_space_tracks_svg_transform.pdf",
        tmp_path,
    )


@pytest.mark.parametrize(
    "shape, converted",
    [
        ('<circle cx="1in" cy="2in" r="0.5in"/>', '<circle cx="72" cy="144" r="36"/>'),
        (
            '<ellipse cx="1in" cy="2in" rx="0.5in" ry="1in"/>',
            '<ellipse cx="72" cy="144" rx="36" ry="72"/>',
        ),
        ('<ellipse rx="0.5in"/>', '<ellipse rx="36"/>'),
        ('<ellipse ry="0.5in"/>', '<ellipse ry="36"/>'),
        (
            '<line x1="1in" y1="2in" x2="3in" y2="4in"/>',
            '<line x1="72" y1="144" x2="216" y2="288"/>',
        ),
        (
            '<rect width="4in" height="4in" rx="1in" ry="2in"/>',
            '<rect width="288" height="288" rx="72" ry="144"/>',
        ),
        (
            '<rect width="4in" height="4in" rx="1in"/>',
            '<rect width="288" height="288" rx="72"/>',
        ),
        (
            '<rect width="4in" height="4in" ry="1in"/>',
            '<rect width="288" height="288" ry="72"/>',
        ),
    ],
)
def test_svg_shape_absolute_lengths(shape, converted):
    xml = parse_xml_str(shape)
    converter = getattr(fpdf.svg.ShapeBuilder, xml.tag)
    actual = converter(xml)
    expected = converter(parse_xml_str(converted))
    assert (
        actual._root_graphics_context.path_items
        == expected._root_graphics_context.path_items
    )


TINY_PNG_DATA_URI = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABAAAAAQBAMAAADt3eJSAAAAMFBMVEU0OkArMjhobHEoPUP"
    "FEBIuO0L+AAC2FBZ2JyuNICOfGx7xAwTjCAlCNTvVDA1aLzQ3COjMAAAAVUlEQVQI12NgwAaCDSA0888GCItjn0szWGBJ"
    "TVoGSCjWs8TleQCQYV95evdxkFT8Kpe0PLDi5WfKd4LUsN5zS1sKFolt8bwAZrCaGqNYJAgFDEpQAAAzmxafI4vZWwAAA"
    "ABJRU5ErkJggg=="
)


@pytest.mark.parametrize(
    "aspect_ratio_attr, expected_w, expected_h",
    [
        ('preserveAspectRatio="none"', 100.0, 50.0),
        ('preserveAspectRatio="defer none"', 100.0, 50.0),
        ('preserveAspectRatio="xMidYMid meet"', 50.0, 50.0),
        ("", 50.0, 50.0),
    ],
)
def test_svg_image_preserve_aspect_ratio(
    aspect_ratio_attr, expected_w, expected_h, caplog
):
    pdf = fpdf.FPDF()
    pdf.add_page()
    svg = (
        '<svg width="200" height="200" viewBox="0 0 200 200" xmlns="http://www.w3.org/2000/svg">'
        f'<image href="{TINY_PNG_DATA_URI}" x="10" y="20" width="100" height="50" {aspect_ratio_attr}/>'
        "</svg>"
    )
    with caplog.at_level("WARNING"):
        pdf.image(BytesIO(svg.encode()))
    assert "not supported" not in caplog.text
    content = pdf.pages[1].contents.decode("latin1")
    expected_chunk = f"{expected_w:.2f} 0 0 -{expected_h:.2f}"
    assert expected_chunk in content


def test_svg_use_percentage_position():
    def draw(body):
        pdf = FPDF()
        pdf.add_page()
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">{body}</svg>'
        pdf.image(io.BytesIO(svg.encode()), w=100)
        return bytes(pdf.pages[1].contents)

    assert draw(
        '<defs><rect id="r" width="20" height="20"/></defs><use href="#r" x="25%" y="50%"/>'
    ) == draw(
        '<defs><rect id="r" width="20" height="20"/></defs><use href="#r" x="50" y="50"/>'
    )


@pytest.mark.parametrize(
    "use, expected",
    [
        ('<g font-size="24pt"><use href="#r" x="1em" y="1ex"/></g>', ("24", "12")),
        ('<use href="#r" x="1em" y="1ex" font-size="24pt"/>', ("24", "12")),
        (
            '<g font-size="12pt"><use href="#r" x="1em" y="1ex" font-size="2em"/></g>',
            ("24", "12"),
        ),
        ('<use href="#r" x="1em" y="1ex"/>', ("12", "6")),
    ],
)
def test_svg_use_font_relative_position(use, expected):
    def draw(body):
        pdf = FPDF()
        pdf.add_page()
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">'
            f'<defs><rect id="r" width="20" height="20"/></defs>{body}</svg>'
        )
        pdf.image(io.BytesIO(svg.encode()), w=100)
        return bytes(pdf.pages[1].contents)

    x, y = expected
    transforms = re.findall(rb"1 0 0 1 (\S+) (\S+) cm", draw(use))
    assert transforms[-1] == (x.encode(), y.encode())


@pytest.mark.parametrize(
    "unit, scale",
    [("", 1.0), ("px", 0.75), ("pt", 1.0), ("mm", 72 / 25.4)],
)
def test_svg_image_length_units(unit, scale):
    # as in the logo of narwhals, which gives every length of its <image> in px
    svg = fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg">'
        f'<image href="{TINY_PNG_DATA_URI}" x="10{unit}" y="20{unit}" '
        f'width="40{unit}" height="30{unit}"/></svg>'
    )
    image = svg.base_group.path_items[0]
    assert (image.x, image.y, image.width, image.height) == pytest.approx(
        (10 * scale, 20 * scale, 40 * scale, 30 * scale)
    )


@pytest.mark.parametrize(
    "size, expected",
    [
        ('width="auto" height="30"', (0, 30)),
        ('width="AUTO" height="auto"', (0, 0)),
        ('width="40" height=" auto "', (40, 0)),
        ('width="40" height="auto" preserveAspectRatio="xMidYMid slice"', (40, 0)),
    ],
)
def test_svg_image_size_auto(size, expected):
    # as in SVG 2, auto is the size of the image itself: 0, as when it is missing,
    # which size_in_document_units() reads as the image size or ratio
    svg = fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg">'
        f'<image href="{TINY_PNG_DATA_URI}" {size}/></svg>'
    )
    image = svg.base_group.path_items[0]
    assert (image.width, image.height) == expected
    pdf = fpdf.FPDF()
    pdf.add_page()
    svg.draw_to_page(pdf)


def test_svg_image_transform(caplog):
    pdf = fpdf.FPDF()
    pdf.add_page()
    svg = (
        '<svg width="200" height="200" viewBox="0 0 200 200" xmlns="http://www.w3.org/2000/svg">'
        f'<image href="{TINY_PNG_DATA_URI}" x="10" y="20" width="40" height="40" transform="translate(15, 25)"/>'
        "</svg>"
    )
    with caplog.at_level("WARNING"):
        pdf.image(BytesIO(svg.encode()))
    assert "not supported" not in caplog.text
    content = pdf.pages[1].contents.decode("latin1")
    assert "1 0 0 1 15 25 cm" in content


@pytest.mark.parametrize(
    "style_attr",
    [
        'opacity="0.5"',
        'style="opacity: 0.5"',
    ],
)
def test_svg_image_opacity_and_style(style_attr, caplog):
    pdf = fpdf.FPDF()
    pdf.add_page()
    svg = (
        '<svg width="200" height="200" viewBox="0 0 200 200" xmlns="http://www.w3.org/2000/svg">'
        f'<image href="{TINY_PNG_DATA_URI}" x="10" y="20" width="40" height="40" {style_attr}/>'
        "</svg>"
    )
    with caplog.at_level("WARNING"):
        pdf.image(BytesIO(svg.encode()))
    assert "not supported" not in caplog.text
    content = bytes(pdf.pages[1].contents)
    assert b"gs" in content
    pdf_bytes = bytes(pdf.output())
    assert b"/ca 0.5" in pdf_bytes or b"/ca .5" in pdf_bytes


@pytest.mark.parametrize(
    "aspect_ratio, width, height, x, y",
    [
        ("xMidYMin slice", 100, 50, 10, 20),
        ("xMidYMid slice", 100, 50, 10, -5),
        ("xMidYMax slice", 100, 50, 10, -30),
        ("xMinYMid slice", 50, 100, 10, 20),
        ("defer xMidYMid slice", 50, 100, -15, 20),
        ("xMaxYMid slice", 50, 100, -40, 20),
    ],
)
def test_svg_image_slice(aspect_ratio, width, height, x, y, caplog):
    pdf = FPDF()
    pdf.add_page()
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">'
        f'<image href="{TINY_PNG_DATA_URI}" x="10" y="20" width="{width}" height="{height}" '
        f'preserveAspectRatio="{aspect_ratio}"/>'
        "</svg>"
    )
    with caplog.at_level("WARNING"):
        pdf.image(BytesIO(svg.encode()), w=100)
    assert "preserveAspectRatio" not in caplog.text
    content = pdf.pages[1].contents.decode("latin1")
    # The square image fills the larger side, clipped to its original viewport.
    assert f"10 20 {width} {height} re W" in content
    assert f"100.00 0 0 -100.00 {x:.2f} {y + 100:.2f} cm" in content


@pytest.mark.parametrize(
    "overflow", ['overflow="visible"', 'style="overflow: visible"']
)
def test_svg_image_slice_visible_overflow(overflow):
    pdf = FPDF()
    pdf.add_page()
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">'
        f'<image href="{TINY_PNG_DATA_URI}" x="10" y="20" width="100" height="50" '
        f'preserveAspectRatio="xMidYMid slice" {overflow}/>'
        "</svg>"
    )
    pdf.image(BytesIO(svg.encode()), w=100)
    content = bytes(pdf.pages[1].contents)
    assert b"10 20 100 50 re W" not in content
    assert b"100.00 0 0 -100.00 10.00 95.00 cm" in content


def test_svg_image_slice_with_transform_and_clip_path():
    pdf = FPDF()
    pdf.add_page()
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">'
        '<defs><clipPath id="c"><rect x="30" width="20" height="120"/></clipPath></defs>'
        f'<image href="{TINY_PNG_DATA_URI}" x="10" y="20" width="100" height="50" '
        'transform="translate(4 7)" clip-path="url(#c)" preserveAspectRatio="xMidYMid slice"/>'
        "</svg>"
    )
    pdf.image(BytesIO(svg.encode()), w=100)
    content = bytes(pdf.pages[1].contents)
    # Both clips apply in the image's local coordinates.
    assert (
        content.index(b"1 0 0 1 4 7 cm")
        < content.index(b"30 0 20 120 re W")
        < content.index(b"10 20 100 50 re W")
        < content.index(b"100.00 0 0 -100.00 10.00 95.00 cm")
        < content.index(b"/I1 Do")
    )


@pytest.mark.parametrize(
    "attributes",
    [
        'style="fill-opacity: 0"',
        'style="stroke-opacity: 0"',
        'style="fill-opacity: 0; stroke-opacity: 0; fill: red; stroke: blue"',
        'fill-opacity="0"',
        'stroke-opacity="0"',
        'style="fill-opacity: 0" transform="translate(10, 20)"',
    ],
)
def test_svg_image_ignores_fill_and_stroke_opacity(attributes):
    pdf = fpdf.FPDF()
    pdf.add_page()
    svg = (
        '<svg width="200" height="200" viewBox="0 0 200 200" xmlns="http://www.w3.org/2000/svg">'
        f'<image href="{TINY_PNG_DATA_URI}" x="10" y="20" width="40" height="40" {attributes}/>'
        "</svg>"
    )
    pdf.image(BytesIO(svg.encode()))
    pdf_bytes = bytes(pdf.output())
    assert (
        b"/ca 0\n" not in pdf_bytes
        and b"/ca 0.0" not in pdf_bytes
        and b"/ca 0 " not in pdf_bytes
    )


def test_svg_image_aspect_ratio_alignment():
    def draw(body):
        pdf = FPDF()
        pdf.add_page()
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">{body}</svg>'
        pdf.image(io.BytesIO(svg.encode()), w=100)
        return bytes(pdf.pages[1].contents)

    assert draw(
        '<image href="'
        + TINY_PNG_DATA_URI
        + '" width="100" height="50" preserveAspectRatio="xMinYMin"/>'
    ) == draw('<image href="' + TINY_PNG_DATA_URI + '" width="50" height="50"/>')
    assert draw(
        '<image href="'
        + TINY_PNG_DATA_URI
        + '" width="100" height="50" preserveAspectRatio="xMaxYMid meet"/>'
    ) == draw('<image href="' + TINY_PNG_DATA_URI + '" x="50" width="50" height="50"/>')
    assert draw(
        '<image href="'
        + TINY_PNG_DATA_URI
        + '" width="50" height="100" preserveAspectRatio="xMidYMax"/>'
    ) == draw('<image href="' + TINY_PNG_DATA_URI + '" y="50" width="50" height="50"/>')


@pytest.mark.parametrize(
    "value",
    ["xMaxYTypo meet", "xMaxYMinn", "xmaxymin", "xMax", "xMidYMid meet slice"],
)
def test_svg_image_invalid_aspect_ratio_alignment(value, caplog):
    def draw(attribute):
        pdf = FPDF()
        pdf.add_page()
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">'
            f'<image href="{TINY_PNG_DATA_URI}" width="100" height="50" {attribute}/>'
            "</svg>"
        )
        pdf.image(io.BytesIO(svg.encode()), w=100)
        return bytes(pdf.pages[1].contents)

    centred = draw("")
    assert draw(f'preserveAspectRatio="{value}"') == centred
    assert "is currently not supported" in caplog.text


@pytest.mark.parametrize(
    "attributes",
    [
        'style="fill-opacity: 0; opacity: 0.5"',
        'opacity="0.5" fill-opacity="0"',
    ],
)
def test_svg_image_opacity_with_fill_opacity_override(attributes):
    pdf = fpdf.FPDF()
    pdf.add_page()
    svg = (
        '<svg width="200" height="200" viewBox="0 0 200 200" xmlns="http://www.w3.org/2000/svg">'
        f'<image href="{TINY_PNG_DATA_URI}" x="10" y="20" width="40" height="40" {attributes}/>'
        "</svg>"
    )
    pdf.image(BytesIO(svg.encode()))
    pdf_bytes = bytes(pdf.output())
    assert b"/ca 0.5" in pdf_bytes or b"/ca .5" in pdf_bytes
    assert b"/ca 0\n" not in pdf_bytes and b"/ca 0.0" not in pdf_bytes


_STAR = 'points="50,5 20,95 95,35 5,35 80,95"'


@pytest.mark.parametrize(
    ("svg_body", "rule"),
    [
        pytest.param(f"<polygon {_STAR}/>", "W", id="initial-value"),
        pytest.param(f'<polygon clip-rule="evenodd" {_STAR}/>', "W*", id="attribute"),
        pytest.param(
            f'<polygon clip-rule="nonzero" {_STAR}/>', "W", id="attribute-nonzero"
        ),
        pytest.param(
            f'<polygon style="clip-rule: evenodd" {_STAR}/>', "W*", id="style"
        ),
        pytest.param(
            f'<polygon clip-rule="nonzero" style="clip-rule:evenodd" {_STAR}/>',
            "W*",
            id="style-over-attribute",
        ),
        pytest.param(
            f'<style>.e{{clip-rule:evenodd}}</style><polygon class="e" {_STAR}/>',
            "W*",
            id="class-rule",
        ),
        pytest.param(
            '<path clip-rule="evenodd" d="M50 5L20 95L95 35L5 35L80 95Z"/>',
            "W*",
            id="path",
        ),
        pytest.param(f'<polygon clip-rule="bogus" {_STAR}/>', "W", id="invalid-value"),
        pytest.param(
            f'<polygon clip-rule="inherit" {_STAR}/>', "W", id="inherit-without-parent"
        ),
        pytest.param(
            f'<polygon fill-rule="evenodd" {_STAR}/>', "W", id="fill-rule-is-ignored"
        ),
        pytest.param(
            f'<polygon clip-rule="evenodd" style="clip-rule:bogus" {_STAR}/>',
            "W*",
            id="invalid-style-keeps-attribute",
        ),
        pytest.param(
            f'<polygon clip-rule="evenodd" fill-rule="bogus" {_STAR}/>',
            "W*",
            id="invalid-fill-rule",
        ),
        pytest.param(
            '<path style="clip-rule:evenodd;fill-rule:bogus" d="M50 5L20 95H80Z"/>',
            "W*",
            id="invalid-fill-rule-of-a-path",
        ),
        pytest.param(
            f'<polygon clip-rule="evenodd" fill-rule="nonzero" {_STAR}/>',
            "W*",
            id="clip-rule-and-fill-rule",
        ),
    ],
)
def test_svg_clip_rule(svg_body, rule):
    """The shapes of a <clipPath> clip with their clip-rule, not their fill-rule."""
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
        f'<clipPath id="c">{svg_body}</clipPath>'
        '<rect width="100" height="100" fill="green" clip-path="url(#c)"/></svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    assert re.search(rf" {re.escape(rule)} n 0 0 m 0 0 100 100 re f", output)


@pytest.mark.parametrize(
    "style_element, shape_attrs",
    [
        (".e { clip-rule: evenodd }", 'class="e" style="clip-rule:bogus"'),
        ("", 'style="clip-rule:evenodd;clip-rule:bogus"'),
        (".e { clip-rule: evenodd; clip-rule: bogus }", 'class="e"'),
    ],
)
def test_svg_clip_rule_invalid_declaration_is_discarded(style_element, shape_attrs):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
        f"<style>{style_element}</style>"
        f'<clipPath id="c"><polygon {shape_attrs} {_STAR}/></clipPath>'
        '<rect width="100" height="100" fill="green" clip-path="url(#c)"/></svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    assert re.search(r" W\* n 0 0 m 0 0 100 100 re f", output)


@pytest.mark.parametrize(
    ("defs_attrs", "use_attrs", "rule"),
    [
        # the shape is a child of the <use>, not of the <defs> it is written in
        pytest.param('clip-rule="evenodd"', 'clip-rule="nonzero"', "W", id="use-wins"),
        pytest.param('clip-rule="evenodd"', "", "W", id="defs-is-not-a-parent"),
        pytest.param('clip-rule="nonzero"', 'clip-rule="evenodd"', "W*", id="use-sets"),
    ],
)
def test_svg_clip_rule_of_a_use_is_not_the_one_of_the_defs(defs_attrs, use_attrs, rule):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
        f'<defs {defs_attrs}><polygon id="star" {_STAR}/></defs>'
        f'<clipPath id="c"><use href="#star" {use_attrs}/></clipPath>'
        '<rect width="100" height="100" fill="green" clip-path="url(#c)"/></svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    assert re.search(rf" {re.escape(rule)} n 0 0 m 0 0 100 100 re f", output)


@pytest.mark.parametrize(
    ("use_attrs", "star_attrs", "clip_attrs", "rule"),
    [
        pytest.param('clip-rule="evenodd"', "", "", "W*", id="use-sets-it"),
        pytest.param("", 'clip-rule="evenodd"', "", "W*", id="target-sets-it"),
        pytest.param(
            'clip-rule="evenodd"', 'clip-rule="nonzero"', "", "W", id="target-wins"
        ),
        pytest.param("", "", 'clip-rule="evenodd"', "W*", id="clip-path-sets-it"),
        pytest.param(
            'clip-rule="nonzero"', "", 'clip-rule="evenodd"', "W", id="use-wins"
        ),
        pytest.param("", 'fill-rule="evenodd"', "", "W", id="fill-rule-is-ignored"),
    ],
)
def test_svg_clip_rule_of_a_use(use_attrs, star_attrs, clip_attrs, rule):
    """A shape drawn by a <use> in a <clipPath> inherits the clip-rule of the <use>."""
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
        f'<defs><polygon id="star" {star_attrs} {_STAR}/></defs>'
        f'<clipPath id="c" {clip_attrs}><use href="#star" {use_attrs}/></clipPath>'
        '<rect width="100" height="100" fill="green" clip-path="url(#c)"/></svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    assert re.search(rf" {re.escape(rule)} n 0 0 m 0 0 100 100 re f", output)


@pytest.mark.parametrize(
    ("svg_attrs", "clip_attrs", "shape_attrs", "rule"),
    [
        pytest.param("", 'clip-rule="evenodd"', "", "W*", id="on-the-clip-path"),
        pytest.param(
            "", 'style="clip-rule:evenodd"', "", "W*", id="style-on-the-clip-path"
        ),
        pytest.param(
            "", 'clip-rule="evenodd"', 'clip-rule="nonzero"', "W", id="shape-wins"
        ),
        pytest.param(
            "", 'clip-rule="evenodd"', 'clip-rule="inherit"', "W*", id="inherit"
        ),
        pytest.param("", 'clip-rule="evenodd"', 'clip-rule="unset"', "W*", id="unset"),
        pytest.param(
            "",
            "",
            'clip-rule="evenodd" style="clip-rule:revert"',
            "W",
            id="revert-ignores-attribute",
        ),
        pytest.param(
            "",
            'clip-rule="evenodd"',
            'clip-rule="nonzero" style="clip-rule:revert"',
            "W*",
            id="revert-inherits-parent",
        ),
        # initial is the initial value, nonzero, not the rule of the parent
        pytest.param(
            "", 'clip-rule="evenodd"', 'clip-rule="initial"', "W", id="initial"
        ),
        pytest.param(
            "",
            'clip-rule="evenodd"',
            'style="clip-rule: initial"',
            "W",
            id="initial-in-a-style",
        ),
        pytest.param('clip-rule="evenodd"', "", "", "W*", id="on-the-svg"),
        pytest.param(
            "", "", 'fill-rule="evenodd"', "W", id="fill-rule-of-the-clip-path-shape"
        ),
    ],
)
def test_svg_clip_rule_inherited(svg_attrs, clip_attrs, shape_attrs, rule):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" {svg_attrs}>'
        f'<clipPath id="c" {clip_attrs}><polygon {shape_attrs} {_STAR}/></clipPath>'
        '<rect width="100" height="100" fill="green" clip-path="url(#c)"/></svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    assert re.search(rf" {re.escape(rule)} n 0 0 m 0 0 100 100 re f", output)


def test_svg_font_shorthand():
    def draw(body):
        pdf = FPDF()
        pdf.add_page()
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">{body}</svg>'
        pdf.image(io.BytesIO(svg.encode()), w=100)
        return bytes(pdf.pages[1].contents)

    assert draw(
        '<text x="10" y="50" style="font: italic bold 30px/1.2 courier">Hello</text>'
    ) == draw(
        '<text x="10" y="50" style="font-style: italic; font-weight: bold; font-size:'
        ' 30px; font-family: courier">Hello</text>'
    )
    assert draw(
        '<text x="10" y="50" style="font: 24px sans-serif">Hello</text>'
    ) == draw(
        '<text x="10" y="50" style="font-size: 24px; font-family: sans-serif">Hello</text>'
    )
    assert draw(
        '<text x="10" y="50" style="font-size: 40px; font: 12px courier">Hello</text>'
    ) == draw(
        '<text x="10" y="50" style="font-size: 12px; font-family: courier">Hello</text>'
    )
    assert draw(
        '<style>text { font: bold 20px times }</style><text y="50">a</text>'
    ) == draw(
        '<text y="50" style="font-weight: bold; font-size: 20px; font-family: times">a</text>'
    )
    # rem is not supported, so such a shorthand is ignored instead of failing
    assert draw('<text y="50" style="font: bold 1rem courier">a</text>') == draw(
        '<text y="50">a</text>'
    )


def test_svg_clip_rule_of_the_clipped_shape_is_not_used():
    """The fill-rule of the clipped shape does not change how the clipping path clips."""
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
        f'<clipPath id="c"><polygon {_STAR}/></clipPath>'
        '<rect width="100" height="100" fill="green" fill-rule="evenodd" '
        'clip-path="url(#c)"/></svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    assert " W n " in output
    assert " W* n " not in output


@pytest.mark.parametrize(
    "clip_path",
    [
        pytest.param(
            '<clipPath id="c"><polyline points="10,10 90,10 50,90"/></clipPath>',
            id="polyline",
        ),
        pytest.param(
            '<clipPath id="c"><polyline points="10 10 90 10 50 90"/></clipPath>',
            id="polyline-without-commas",
        ),
        pytest.param(
            (
                '<defs><polyline id="p" points="10,10 90,10 50,90"/></defs>'
                '<clipPath id="c"><use href="#p"/></clipPath>'
            ),
            id="use-of-a-polyline",
        ),
        pytest.param(
            '<clipPath id="c"><polyline points="10,10 90,10 50,90 20"/></clipPath>',
            id="polyline-with-an-incomplete-point",
        ),
        pytest.param(
            (
                '<clipPath id="c"><polyline fill="none" stroke="red" '
                'points="10,10 90,10 50,90"/></clipPath>'
            ),
            id="polyline-with-a-stroke",
        ),
    ],
)
def test_svg_polyline_in_clip_path(clip_path):
    """A <polyline> in a <clipPath> clips with the area that it encloses."""
    svg = fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
        f'{clip_path}<rect width="100" height="100" fill="red" clip-path="url(#c)"/></svg>'
    )
    assert isinstance(svg.cross_references["#c"], fpdf.drawing.ClippingPath)
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    svg.draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    assert "10 10 m 90 10 l 50 90 l W n 0 0 m 0 0 100 100 re f" in output


@pytest.mark.parametrize("unit", ["pt", "mm", "cm", "in"])
def test_svg_percentage_size_in_the_units_of_the_document(unit):
    # width="50%" is half the width of the page, whatever its unit
    pdf = fpdf.FPDF(unit=unit)
    pdf.add_page()
    svg = fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="50%" height="50%" '
        f'viewBox="0 0 {pdf.epw} {pdf.eph}"><rect width="1" height="1"/></svg>'
    )
    width, height, group = svg.transform_to_page_viewport(pdf)
    assert (width, height) == pytest.approx((pdf.epw / 2, pdf.eph / 2))
    transform = group.transform
    # the viewBox, as large as the page, is mapped to the half of the page
    assert (transform.a, transform.d) == pytest.approx((0.5, 0.5))
    assert (transform.e, transform.f) == pytest.approx((0, 0))


@pytest.mark.parametrize(
    "element, width",
    [
        ('<rect {R} font-size="20" stroke="red" stroke-width="1.5em"/>', b"/LW 30"),
        ('<rect {R} font-size="20" stroke="red" stroke-width="2ex"/>', b"/LW 20"),
        (
            '<rect {R} font-size="20" style="stroke:red;stroke-width:1.5em"/>',
            b"/LW 30",
        ),
        (
            (
                "<style>.c{stroke:red;stroke-width:1.5em}</style>"
                '<rect {R} font-size="20" class="c"/>'
            ),
            b"/LW 30",
        ),
        (
            '<g font-size="10"><rect {R} stroke="red" stroke-width="2em"/></g>',
            b"/LW 20",
        ),
        # the font size is 16px, which is 12pt in fpdf2, if no element sets one
        ('<rect {R} stroke="red" stroke-width="1em"/>', b"/LW 12"),
        (
            '<path d="M10 10h80" font-size="20" stroke="red" stroke-width="1.5em"/>',
            b"/LW 30",
        ),
        (
            '<polyline points="10,10 90,90" font-size="20" stroke="red" stroke-width="1.5em"/>',
            b"/LW 30",
        ),
        (
            '<polygon points="10,10 90,10 50,90" font-size="20" stroke="red" stroke-width="1.5em"/>',
            b"/LW 30",
        ),
        (
            '<switch font-size="20"><rect {R} stroke="red" stroke-width="1.5em"/></switch>',
            b"/LW 30",
        ),
        (
            '<text x="10" y="50" font-size="20" stroke="red" stroke-width="0.1em">Hi</text>',
            b"/LW 2",
        ),
        # computed where it is declared, then inherited: the nested font size is not used
        (
            (
                '<g style="font-size:10;stroke:red;stroke-width:2em">'
                '<g font-size="40"><rect {R}/></g></g>'
            ),
            b"/LW 20",
        ),
        (
            (
                "<style>.c{font-size:10;stroke:red;stroke-width:2em}</style>"
                '<g class="c"><g font-size="40"><rect {R}/></g></g>'
            ),
            b"/LW 20",
        ),
        (
            (
                '<g style="font-size:10;stroke:red;stroke-width:2em">'
                '<switch><g font-size="40"><rect {R}/></g></switch></g>'
            ),
            b"/LW 20",
        ),
        # relative to the font size of the <use>, for a path, and for a rectangle
        (
            (
                '<defs><path id="u" d="M10 10h80" stroke="red" stroke-width="2em"/>'
                '</defs><use href="#u" font-size="40"/>'
            ),
            b"/LW 80",
        ),
        (
            (
                '<defs><rect id="u" {R} style="stroke:red;stroke-width:2em"/></defs>'
                '<use href="#u" font-size="40"/>'
            ),
            b"/LW 80",
        ),
        # inherited by the content of a pattern from the <defs> that declares it
        (
            (
                '<defs stroke="red" stroke-width="2em" font-size="4">'
                '<pattern id="p" width="10" height="10" patternUnits="userSpaceOnUse">'
                '<rect width="5" height="5" fill="none"/></pattern></defs>'
                '<rect x="10" y="10" width="20" height="20" fill="url(#p)"/>'
            ),
            b"/LW 8",
        ),
        # computed where it is declared, then inherited: not 2em of the child's 40
        (
            '<g font-size="10" stroke="red" stroke-width="2em"><rect {R} font-size="40"/></g>',
            b"/LW 20",
        ),
        # relative to the font size of the <use>, for a group that it draws
        (
            (
                '<defs><g id="u" stroke="red" stroke-width="1em"><rect {R}/></g></defs>'
                '<use href="#u" font-size="40"/>'
            ),
            b"/LW 40",
        ),
        # the declaration of a nested group wins over the inherited width
        (
            (
                '<g style="font-size:10;stroke:red;stroke-width:2em">'
                '<g font-size="40" stroke-width="1em"><rect {R}/></g></g>'
            ),
            b"/LW 40",
        ),
        (
            (
                '<g style="font-size:10;stroke:red;stroke-width:2em">'
                '<switch font-size="40" stroke-width="1em"><rect {R}/></switch></g>'
            ),
            b"/LW 40",
        ),
    ],
    ids=(
        "attribute em",
        "attribute ex",
        "style em",
        "class em",
        "font size of the group",
        "default font size",
        "path",
        "polyline",
        "polygon",
        "switch",
        "text",
        "nested group",
        "nested class",
        "nested switch",
        "use of a path",
        "use of a rectangle",
        "pattern",
        "computed where declared",
        "use of a group",
        "nested group declaration",
        "nested switch declaration",
    ),
)
def test_svg_stroke_width_in_em_and_ex(element, width):
    # An em or ex stroke-width used to fail with:
    # ValueError: 1.5em uses unsupported relative length em
    rect = 'x="10" y="10" width="80" height="80" fill="none"'
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
        f'viewBox="0 0 100 100">{element.replace("{R}", rect)}</svg>'
    )
    pdf = fpdf.FPDF(unit="pt", format=(100, 100))
    pdf.add_page()
    pdf.image(BytesIO(svg.encode()), x=0, y=0, w=100, h=100)
    assert width in bytes(pdf.output())


@pytest.mark.parametrize(
    "body, widths",
    [
        ('<g stroke-width="6">{R}</g>', {b"6"}),
        ('<g style="stroke-width:6">{R}</g>', {b"6"}),
        ('<g stroke-width="6"><g>{R}</g></g>', {b"6"}),
        ('<g stroke-width="6"><g stroke-width="inherit">{R}</g></g>', {b"6"}),
        ('<g stroke-width="inherit">{R}</g>', {b"1"}),
        ('<g stroke-width="6"><g stroke-width="4">{R}</g></g>', {b"6", b"4"}),
        ('<g stroke-width="6">{R_WIDTH}</g>', {b"6", b"3"}),
        (
            (
                '<defs><linearGradient id="g"><stop offset="0" stop-color="red"/>'
                '<stop offset="1" stop-color="blue"/></linearGradient></defs>'
                '<g stroke-width="6">{R_GRADIENT}</g>'
            ),
            {b"6"},
        ),
        ('<switch stroke-width="6">{R}</switch>', {b"6"}),
        ('<g stroke-width="6"><path d="M10 10h80" stroke="red"/></g>', {b"6"}),
        (
            '<g stroke-width="6"><polyline points="10,10 90,90" stroke="red"/></g>',
            {b"6"},
        ),
        (
            '<g stroke-width="6"><text x="10" y="50" stroke="red">Hi</text></g>',
            {b"6"},
        ),
        (
            (
                '<g stroke-width="6"><text x="10" y="50"><tspan stroke="red">Hi'
                "</tspan></text></g>"
            ),
            {b"6"},
        ),
        # the width of its immediate parent, not of the group above it
        (
            (
                '<g stroke-width="6"><text x="10" y="50" stroke-width="3">'
                '<tspan stroke="red">Hi</tspan></text></g>'
            ),
            {b"6", b"3"},
        ),
        # a currentColor stroke takes the width too
        ('<g color="red" stroke-width="6">{R_CURRENT}</g>', {b"6"}),
        (
            '<defs>{R_CURRENT}</defs><use href="#r" color="red" stroke-width="6"/>',
            {b"6"},
        ),
        ('<defs>{R_ID}</defs><use href="#r" stroke-width="6"/>', {b"6"}),
        ('<defs>{R_ID}</defs><g stroke-width="6"><use href="#r"/></g>', {b"6"}),
        (
            (
                '<defs>{R_ID}<use id="u" href="#r"/></defs>'
                '<use href="#u" stroke-width="6"/>'
            ),
            {b"6"},
        ),
        (
            '<defs><g id="s">{R}</g></defs><use href="#s" stroke-width="6"/>',
            {b"6"},
        ),
        (
            (
                '<defs>{R_ID}<rect id="q" width="5" height="5"/><g id="s">'
                '<use href="#r"/><use href="#q"/><use href="#q"/><use href="#missing"/>'
                '</g></defs><use href="#s" stroke-width="6"/>'
            ),
            {b"6"},
        ),
        (
            (
                '<defs stroke-width="6"><pattern id="p" width="100" height="100" '
                'patternUnits="userSpaceOnUse">{R}</pattern></defs>'
                '<rect width="100" height="100" fill="url(#p)"/>'
            ),
            {b"6"},
        ),
        ('<g stroke-width="6"><g stroke="red">{R_BARE}</g></g>', {b"6"}),
        ('<g stroke-width="6"><switch stroke="red">{R_BARE}</switch></g>', {b"6"}),
        (
            (
                '<defs><rect id="b" x="10" y="10" width="80" height="80" fill="none"/>'
                '</defs><g stroke-width="6"><use href="#b" stroke="red"/></g>'
            ),
            {b"6"},
        ),
    ],
    ids=(
        "group",
        "group style",
        "nested group",
        "inherit keyword",
        "inherit without a width above",
        "group in group",
        "own width",
        "gradient stroke",
        "switch",
        "path",
        "polyline",
        "text",
        "tspan",
        "tspan of a text with a width",
        "currentColor",
        "currentColor in a use",
        "use",
        "use in group",
        "use of use",
        "use of group",
        "use of a group with repeated and missing references",
        "pattern",
        "group between with a stroke",
        "switch between with a stroke",
        "use with a stroke in a group",
    ),
)
def test_svg_stroke_width_of_the_ancestors(body, widths):
    # A shape that sets a stroke, but no width, used to get a width of 1 and lose the
    # stroke-width of its group, of its <use> or of the <svg>.
    shape = 'x="10" y="10" width="80" height="80" fill="none"'
    body = (
        body.replace("{R}", f'<rect {shape} stroke="red"/>')
        .replace("{R_BARE}", f"<rect {shape}/>")
        .replace("{R_WIDTH}", f'<rect {shape} stroke="red" stroke-width="3"/>')
        .replace("{R_GRADIENT}", f'<rect {shape} stroke="url(#g)"/>')
        .replace("{R_ID}", f'<rect id="r" {shape} stroke="red"/>')
        .replace("{R_CURRENT}", f'<rect id="r" {shape} stroke="currentColor"/>')
    )
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
        f'viewBox="0 0 100 100">{body}</svg>'
    )
    pdf = fpdf.FPDF(unit="pt", format=(100, 100))
    pdf.add_page()
    pdf.image(BytesIO(svg.encode()), x=0, y=0, w=100, h=100)
    found = set(re.findall(rb"/LW ([\d.]+)", bytes(pdf.output())))
    # 0.567 is the line width of the page
    assert found - {b"0.567"} == widths


def test_svg_stroke_width_of_a_tspan_is_the_one_of_its_text():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
        'viewBox="0 0 100 100"><g stroke-width="6">'
        '<text x="10" y="50" font-size="20" stroke-width="3">'
        '<tspan stroke="red">Hi</tspan></text></g></svg>'
    )
    pdf = fpdf.FPDF(unit="pt", format=(100, 100))
    pdf.add_page()
    pdf.image(BytesIO(svg.encode()), x=0, y=0, w=100, h=100)
    widths = re.findall(rb"/LW ([\d.]+)", bytes(pdf.output()))
    # the width of the group is only its own; the text and its tspan have 3, not 6
    assert widths.count(b"6") == 1
    assert widths.count(b"3") == 2


def test_svg_transform_origin():
    def draw(body):
        pdf = FPDF()
        pdf.add_page()
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">{body}</svg>'
        pdf.image(io.BytesIO(svg.encode()), w=100)
        return bytes(pdf.pages[1].contents)

    assert draw(
        '<rect x="10" y="10" width="40" height="40" transform="rotate(45)"'
        ' transform-origin="30 30"/>'
    ) == draw(
        '<rect x="10" y="10" width="40" height="40" transform="translate(30 30)'
        ' rotate(45) translate(-30 -30)"/>'
    )
    assert draw(
        '<rect x="10" y="10" width="40" height="40" transform="scale(0.5)"'
        ' transform-origin="center"/>'
    ) == draw(
        '<rect x="10" y="10" width="40" height="40" transform="translate(100 50)'
        ' scale(0.5) translate(-100 -50)"/>'
    )
    assert draw(
        '<rect x="10" y="10" width="40" height="40" style="transform: rotate(90deg);'
        ' transform-origin: 25% top"/>'
    ) == draw(
        '<rect x="10" y="10" width="40" height="40" transform="translate(50 0) rotate(90)'
        ' translate(-50 0)"/>'
    )
    assert draw(
        '<g transform="rotate(10)" transform-origin="40 40"><rect x="10" y="10"'
        ' width="40" height="40" transform="scale(2)"/></g>'
    ) == draw(
        '<g transform="translate(40 40) rotate(10) translate(-40 -40)"><rect x="10"'
        ' y="10" width="40" height="40" transform="scale(2)"/></g>'
    )


def test_svg_transform_origin_em_and_invalid_values():
    def draw(body):
        pdf = FPDF()
        pdf.add_page()
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">{body}</svg>'
        pdf.image(io.BytesIO(svg.encode()), w=100)
        return bytes(pdf.pages[1].contents)

    def rect(origin, attributes=""):
        return (
            f'<rect width="40" height="40" transform="scale(2)" {attributes}'
            f' transform-origin="{origin}"/>'
        )

    # em is relative to the font size of the element, which can be inherited
    assert draw(rect("1em 0", 'font-size="32px"')) == draw(
        rect("32px 0", 'font-size="32px"')
    )
    group = '<g font-size="32px">{}</g>'
    assert draw(group.format(rect("1em 0"))) == draw(group.format(rect("32px 0")))
    assert draw(rect("1em 0")) == draw(rect("16px 0"))

    no_origin = draw('<rect width="40" height="40" transform="scale(2)"/>')
    for invalid in (
        "left right",
        "top top",
        "bottom 10",
        "10 left",
        "center center garbage",
        "10 10 50%",
        "10 10 0 0",
    ):
        assert draw(rect(invalid)) == no_origin, invalid
    # the third value, along the z axis, is allowed
    assert draw(rect("10px 20px 0px")) == draw(rect("10px 20px"))
    assert draw(rect("top left")) == draw(rect("left top"))


def test_svg_stroke_width_of_the_svg_element():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
        'viewBox="0 0 100 100" stroke-width="6">'
        '<rect x="10" y="10" width="80" height="80" fill="none" stroke="red"/></svg>'
    )
    pdf = fpdf.FPDF(unit="pt", format=(100, 100))
    pdf.add_page()
    pdf.image(BytesIO(svg.encode()), x=0, y=0, w=100, h=100)
    found = set(re.findall(rb"/LW ([\d.]+)", bytes(pdf.output())))
    assert found - {b"0.567"} == {b"6"}


def test_svg_stroke_width_zero_of_a_group_draws_no_stroke():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
        'viewBox="0 0 100 100"><g stroke-width="0">'
        '<rect x="10" y="10" width="80" height="80" fill="none" stroke="red"/>'
        "</g></svg>"
    )
    pdf = fpdf.FPDF(unit="pt", format=(100, 100))
    pdf.add_page()
    pdf.image(BytesIO(svg.encode()), x=0, y=0, w=100, h=100)
    content = bytes(pdf.pages[1].contents)
    assert b" re S" not in content and b" re B" not in content


def _svg_page(body):
    pdf = fpdf.FPDF(unit="pt", format=(100, 100))
    pdf.compress = False
    pdf.add_page()
    pdf.image(
        BytesIO(
            (
                '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
                f'viewBox="0 0 100 100">{body}</svg>'
            ).encode()
        ),
        x=0,
        y=0,
        w=100,
        h=100,
    )
    return bytes(pdf.output())


def test_svg_use_with_a_stroke_width_keeps_its_color():
    content = _svg_page(
        '<defs><rect id="r" width="50" height="50" fill="none" stroke="currentColor"/>'
        '</defs><use href="#r" color="red" stroke-width="6"/>'
    )
    assert b"1 0 0 RG" in content
    assert b"6 w" in content or b"/LW 6" in content


def test_svg_use_does_not_rebuild_a_shape_with_its_own_width():
    svg = fpdf.svg.SVGObject(
        """<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">
        <defs><rect id="r" width="50" height="50" stroke="red" stroke-width="3"/>
        </defs><use href="#r" stroke-width="6"/></svg>""",
        svg_limits=fpdf.svg.SVGLimits(max_resolved_elements=5),
    )
    assert svg.base_group.path_items


@pytest.mark.parametrize(
    "keyword, font, size",
    [
        # inherit, and unset as the font is inherited, are the font of the parent
        ("inherit", "Courier", "20"),
        ("unset", "Courier", "20"),
        # initial is the default font family, and the medium font size, 16px
        ("initial", "Helvetica", "12"),
    ],
)
@pytest.mark.parametrize(
    "text", ['<text y="20" {}>b</text>', '<text y="20">a<tspan {}>b</tspan></text>']
)
@pytest.mark.parametrize(
    "declaration",
    ['font-family="{0}" font-size="{0}"', 'style="font-family: {0}; font-size: {0}"'],
)
def test_svg_font_family_and_size_css_wide_keywords(
    keyword, font, size, text, declaration
):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40">'
        '<g font-family="courier" font-size="20">'
        f"{text.format(declaration.format(keyword))}</g></svg>"
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    # the last text drawn is the one with the keyword
    assert re.findall(r"/BaseFont /(\w+)", output)[-1] == font
    assert re.findall(r"/F\d+ ([\d.]+) Tf", output)[-1] == size


@pytest.mark.parametrize(
    "attributes",
    [
        'opacity="inherit"',
        'opacity="INHERIT"',
        'style="opacity: inherit"',
    ],
)
def test_svg_opacity_inherit(attributes):
    pdf = fpdf.FPDF()
    pdf.add_page()
    svg = (
        '<svg width="100" height="100" xmlns="http://www.w3.org/2000/svg">'
        f'<g opacity="0.5"><rect width="50" height="50" {attributes}/></g>'
        f'<rect x="50" width="50" height="50" fill="red" {attributes}/>'
        "</svg>"
    )
    pdf.image(BytesIO(svg.encode()))
    pdf_bytes = bytes(pdf.output())
    # the rect in the group keeps the opacity of the group, the other has none
    assert pdf_bytes.count(b"/ca 0.5") == 1
    assert pdf_bytes.count(b"/CA 0.5") == 1


def test_svg_stroke_percentages(tmp_path):
    # The reference uses 0.1 * sqrt((200² + 100²) / 2) for each 10% length.
    svg = b"""
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">
        <line x1="0" y1="20" x2="200" y2="20" stroke="black" stroke-width="10%"/>
        <g stroke-width="10%">
            <line x1="0" y1="50" x2="200" y2="50" stroke="black"/>
        </g>
        <line x1="0" y1="80" x2="200" y2="80" stroke="black" style="stroke-dasharray: 10%, 5"/>
    </svg>
    """
    pdf = FPDF()
    pdf.add_page()
    pdf.image(io.BytesIO(svg), w=100)
    assert_pdf_equal(pdf, HERE / "stroke_percentages.pdf", tmp_path)


@pytest.mark.parametrize("value", ["nan%", "inf%"])
def test_svg_percentage_that_is_not_finite(value):
    with pytest.raises(ValueError):
        fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            f'<line x2="{value}" y2="10" stroke="black"/></svg>'
        )


@pytest.mark.parametrize(
    "defs, use",
    [
        ('<rect id="r" width="100%" height="50%"/>', '<use href="#r"/>'),
        (
            '<clipPath id="c"><rect width="100%" height="50%"/></clipPath>',
            '<rect width="30" height="30" clip-path="url(#c)"/>',
        ),
        (
            (
                '<clipPath id="c"><rect width="100%" height="50%"/></clipPath>'
                '<g id="g"><rect width="30" height="30" clip-path="url(#c)"/></g>'
            ),
            '<use href="#g"/>',
        ),
        (
            (
                '<clipPath id="c"><rect width="100%" height="50%"/></clipPath>'
                '<g id="g"><rect width="30" height="30" style="clip-path:url(#c)"/></g>'
            ),
            '<use href="#g"/>',
        ),
    ],
)
def test_svg_percentage_in_the_viewport_where_it_is_used(defs, use):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">'
        f'<defs>{defs}</defs><symbol id="s" viewBox="0 0 20 10">{use}</symbol>'
        '<use href="#s" width="20" height="10"/></svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    assert "0 0 20 5 re" in output
    assert "0 0 200 50 re" not in output


def test_svg_percentage_without_root_size_in_millimeters():
    pdf = fpdf.FPDF(unit="mm")
    pdf.compress = False
    pdf.add_page()
    svg = fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg">'
        '<rect width="100%" height="100%"/></svg>'
    )
    width, height, _ = svg.transform_to_page_viewport(pdf)
    assert (width, height) == pytest.approx((pdf.epw, pdf.eph))
    assert svg.pattern_viewport == pytest.approx((pdf.epw * pdf.k, pdf.eph * pdf.k))


_BOX = '<rect width="5" height="5" fill="red" stroke="blue"'


@pytest.mark.parametrize(
    "content, stroke_first",
    [
        (f'<g paint-order="stroke"><g paint-order="inherit">{_BOX}/></g></g>', True),
        (f'<g paint-order="stroke"><g paint-order="unset">{_BOX}/></g></g>', True),
        (f'<g paint-order="stroke">{_BOX} id="r"/></g><use href="#r"/>', None),
        (
            "<style>rect { paint-order: stroke }</style>"
            f'{_BOX} style="paint-order: bogus"/>',
            True,
        ),
    ],
)
def test_svg_paint_order_cascade(content, stroke_first):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
        f"{content}</svg>"
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    # the paint operators of the paths: S strokes, f fills and B does both
    operators = re.findall(r"re (S|f|B)\b", output)
    if stroke_first:
        assert operators == ["S", "f"]
    else:
        # the shape where it is defined, then the copy of the <use>
        assert operators == ["S", "f", "B"]


@pytest.mark.parametrize("selector", ["defs rect", "#d > rect"])
def test_svg_css_ancestor_selector_does_not_match_a_use_copy(selector):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
        f"<style>{selector} {{ fill: red }}</style>"
        '<defs id="d"><rect id="r" width="5" height="5"/></defs>'
        '<use href="#r"/></svg>'
    ).draw_to_page(pdf)
    assert "1 0 0 rg" not in bytes(pdf.output()).decode("latin-1")


@pytest.mark.parametrize("use_first", [False, True])
@pytest.mark.parametrize("combinator", ["+", "~"])
def test_svg_css_sibling_selectors_in_a_use_copy(combinator, use_first):
    definition = (
        '<g class="a"/><g id="r"><rect class="a" width="1" height="1"/>'
        '<rect width="1" height="1"/></g>'
    )
    use = '<use href="#r"/>'
    content = use + definition if use_first else definition + use
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
        f"<style>.a {combinator} g > rect {{ fill: red }} "
        f"g > .a {combinator} rect {{ fill: lime }}</style>{content}</svg>"
    ).draw_to_page(pdf)
    output = bytes(pdf.output())
    red, lime = b"1 0 0", b"0 1 0"
    assert re.findall(rb"(1 0 0|0 1 0) rg\b", output) == (
        [lime, red, lime] if use_first else [red, lime, lime]
    )


def _clipped_content(body, root=""):
    pdf = fpdf.FPDF(unit="pt", format=(100, 100))
    pdf.compress = False
    pdf.add_page()
    pdf.image(
        BytesIO(
            (
                '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
                f'viewBox="0 0 100 100" {root}>{body}'
                '<rect width="100" height="100" fill="red" clip-path="url(#c)"/></svg>'
            ).encode()
        ),
        x=0,
        y=0,
        w=100,
        h=100,
    )
    return bytes(pdf.output())


def test_svg_clip_path_with_a_scale_that_rounds():
    # a matrix of 0.00006 and its inverse, each rounded, did not cancel out
    content = _clipped_content(
        '<clipPath id="c"><rect width="1000000" height="100" '
        'transform="scale(.00006 1)"/></clipPath>'
    )
    assert b"0 0 m 60 0 l 60 100 l 0 100 l h W n" in content
    assert b"16666.6667" not in content


def test_svg_use_symbol_without_size():
    def draw(body):
        pdf = FPDF()
        pdf.add_page()
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">{body}</svg>'
        pdf.image(io.BytesIO(svg.encode()), w=100)
        return bytes(pdf.pages[1].contents)

    assert draw(
        '<symbol id="s" viewBox="0 0 10 10"><rect width="5" height="5"/></symbol><use href="#s"/>'
    ) == draw(
        '<symbol id="s" viewBox="0 0 10 10"><rect width="5" height="5"/></symbol><use'
        ' href="#s" width="200" height="100"/>'
    )
    assert draw(
        '<symbol id="s" viewBox="0 0 10 10"><rect width="5" height="5"/></symbol><use'
        ' href="#s" width="50%" height="50%"/>'
    ) == draw(
        '<symbol id="s" viewBox="0 0 10 10"><rect width="5" height="5"/></symbol><use'
        ' href="#s" width="100" height="50"/>'
    )
    # a zero is not a missing size, and spaces around a percentage do not matter
    symbol = '<symbol id="s" viewBox="0 0 10 10"><rect width="5" height="5"/></symbol>'
    for dimension in ("width", "height"):
        for zero in ("0", "0%"):
            # no rectangle is drawn
            assert b" re" not in draw(f'{symbol}<use href="#s" {dimension}="{zero}"/>')
        assert draw(f'{symbol}<use href="#s" {dimension}=" 50% "/>') == draw(
            f'{symbol}<use href="#s" {dimension}="50%"/>'
        )


def test_svg_root_clip_path_keeps_the_root_transform():
    content = _clipped_content(
        '<clipPath id="c"><rect width="20" height="20"/></clipPath>',
        root='transform="translate(30 10)"',
    )
    assert b"1 0 0 1 30 10 cm" in content


@pytest.mark.parametrize(
    "prop, initial",
    [
        ("fill", "black"),
        ("fill-rule", "nonzero"),
        ("fill-opacity", "1"),
        ("stroke", "none"),
        ("stroke-width", "1"),
        ("stroke-dasharray", "none"),
        ("stroke-dashoffset", "0"),
        ("stroke-linecap", "butt"),
        ("stroke-linejoin", "miter"),
        ("stroke-miterlimit", "4"),
        ("stroke-opacity", "1"),
    ],
)
@pytest.mark.parametrize("keyword", ["unset", "initial", "Unset", "INITIAL"])
@pytest.mark.parametrize("declaration", ['{}="{}"', 'style="{}: {}"'])
def test_svg_css_wide_keywords_unset_and_initial(prop, initial, keyword, declaration):
    # as in CSS: unset is inherit, and initial is the initial value of the property

    def style_of(value):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg"><g fill="red" stroke="blue" '
            'stroke-width="2" stroke-dasharray="3" stroke-linecap="round" '
            'stroke-linejoin="bevel" stroke-miterlimit="8" fill-rule="evenodd" '
            'fill-opacity="0.5" stroke-opacity="0.5" stroke-dashoffset="2">'
            f"<rect width='5' height='5' {declaration.format(prop, value)}/></g></svg>"
        )
        return svg.base_group.path_items[0].path_items[0].style

    attribute = fpdf.svg.svg_attr_map[prop](initial)[0]
    expected = style_of("inherit" if keyword.lower() == "unset" else initial)
    assert getattr(style_of(keyword), attribute) == getattr(expected, attribute)


@pytest.mark.parametrize("keyword", ["unset", "initial"])
@pytest.mark.parametrize("attributes", ['opacity="{}"', 'style="opacity: {}"'])
@pytest.mark.parametrize(
    "group",
    ['opacity="0.5"', 'fill-opacity=".25" stroke-opacity=".75" stroke="blue"'],
)
def test_svg_opacity_unset_and_initial(keyword, attributes, group):
    # the same PDF as without the property: the opacities of the group are kept
    def render(rect_attributes):
        pdf = fpdf.FPDF()
        pdf.creation_date = EPOCH
        pdf.add_page()
        pdf.image(
            BytesIO(
                (
                    '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
                    f'<g {group}><rect width="10" height="10" {rect_attributes}/></g>'
                    "</svg>"
                ).encode()
            )
        )
        return bytes(pdf.output())

    assert render(attributes.format(keyword)) == render("")


@pytest.mark.parametrize("prop", ["fill", "stroke"])
@pytest.mark.parametrize("declaration", ['{}="{}"', 'style="{}: {}"'])
def test_svg_unset_paint_inherits_current_color_like_inherit(prop, declaration):
    # unset is inherit for fill and stroke: a currentColor of the parent is the color
    # of the element, not the color of the parent

    def style_of(value):
        svg = fpdf.svg.SVGObject(
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<g color="red" fill="currentColor" stroke="currentColor">'
            f'<rect width="5" height="5" color="blue" {declaration.format(prop, value)}/>'
            "</g></svg>"
        )
        return svg.base_group.path_items[0].path_items[0].style

    attribute = fpdf.svg.svg_attr_map[prop]("none")[0]
    assert getattr(style_of("unset"), attribute) == getattr(
        style_of("inherit"), attribute
    )


def test_svg_same_dash_pattern_as_group():
    pdf = fpdf.FPDF(unit="pt")
    pdf.add_page()
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<g stroke="red" stroke-dasharray="4 2" stroke-dashoffset="1">'
        '<path stroke-dasharray="4 2" d="M10 10 L90 90"/></g></svg>'
    )
    pdf.image(BytesIO(svg.encode()), x=0, y=0, w=100)
    assert b" gs [4 2] 1 d 10 10 m 90 90 l" in pdf.pages[1].contents


@pytest.mark.parametrize("keyword", ["unset", "initial"])
@pytest.mark.parametrize("attributes", ['opacity="{}"', 'style="opacity: {}"'])
def test_svg_opacity_unset_and_initial_keep_fill_and_stroke_opacity(
    keyword, attributes
):
    # an opacity of 1 does not change the fill-opacity and the stroke-opacity
    svg = fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg"><g opacity="0.5">'
        '<rect width="5" height="5" fill-opacity=".25" stroke-opacity=".75" '
        f"{attributes.format(keyword)}/></g></svg>"
    )
    style = svg.base_group.path_items[0].path_items[0].style
    assert (style.fill_opacity, style.stroke_opacity) == (0.25, 0.75)


@pytest.mark.parametrize(
    "preserve, overflow, clipped",
    [
        ("xMidYMid meet", "", True),
        ("none", "", True),
        ("xMidYMid slice", "", True),
        ("xMidYMid slice", 'overflow="visible"', False),
        ("xMidYMid meet", 'style="overflow: visible"', False),
    ],
)
def test_svg_symbol_overflow(preserve, overflow, clipped):
    # the artwork extends past the viewBox of the symbol
    pdf = fpdf.FPDF(unit="pt", format=(100, 100))
    pdf.compress = False
    pdf.add_page()
    pdf.image(
        BytesIO(
            (
                '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">'
                f'<symbol id="s" viewBox="0 0 10 10" preserveAspectRatio="{preserve}" '
                f'{overflow}><rect x="-5" width="20" height="10"/></symbol>'
                '<use href="#s" x="20" y="20" width="40" height="20"/></svg>'
            ).encode()
        ),
        x=0,
        y=0,
        w=100,
        h=100,
    )
    assert (b" W n" in bytes(pdf.output())) == clipped


def test_svg_root_custom_properties():
    def draw(body):
        pdf = FPDF()
        pdf.add_page()
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">{body}</svg>'
        pdf.image(io.BytesIO(svg.encode()), w=100)
        return bytes(pdf.pages[1].contents)

    assert draw(
        "<style>:root { --main: #ff0000 } rect { fill: var(--main) }</style><rect"
        ' width="40" height="40" />'
    ) == draw('<rect width="40" height="40" fill="#ff0000"/>')
    assert draw(
        '<style>:root { --main: #00ff00 }</style><rect width="40" height="40"'
        ' style="fill: var(--main)"/>'
    ) == draw('<rect width="40" height="40" style="fill: #00ff00"/>')

    # :root is not a nested <svg>, which inherits from its own ancestors: a nested
    # <svg> is not drawn, but a pattern defined in one is
    def paint(color):
        pdf = FPDF()
        pdf.compress = False
        pdf.creation_date = datetime(2000, 1, 1, tzinfo=timezone.utc)
        pdf.add_page()
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">'
            "<style>:root { --main: #ff0000 }</style>"
            '<g style="--main: #0000ff"><svg><pattern id="p" width="1" height="1">'
            f'<rect width="40" height="40" fill="{color}"/></pattern></svg></g>'
            '<rect width="40" height="40" fill="url(#p)"/></svg>'
        )
        pdf.image(io.BytesIO(svg.encode()), w=100)
        return bytes(pdf.output())

    assert paint("var(--main)") == paint("#0000ff")


@pytest.mark.parametrize(
    "properties",
    [
        "--a: var(--b) var(--c); --b: var(--a); --c: var(--b, lime)",
        "--c: var(--b, lime); --b: var(--a); --a: var(--b) var(--c)",
    ],
)
def test_svg_css_var_overlapping_cycles(properties):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
        f'<rect width="5" height="5" style="{properties}; fill: var(--c, red)"/></svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    assert "1 0 0 rg" in output
    assert "0 1 0 rg" not in output


@pytest.mark.parametrize(
    "stop, color",
    [
        ('<stop stop-color="var(--bad)"/>', "0 0 0"),
        ('<stop style="stop-color: var(--bad)"/>', "0 0 0"),
        ('<stop class="hot"/>', "0 1 0"),
    ],
)
def test_svg_css_var_gradient_stops(stop, color):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" '
        'style="--bad: bogus; --lime: lime">'
        "<style>.hot { stop-color: var(--lime) }</style>"
        f'<linearGradient id="g">{stop}<stop offset="1" stop-color="blue"/>'
        '</linearGradient><rect width="5" height="5" fill="url(#g)"/></svg>'
    ).draw_to_page(pdf)
    assert f"/C0 [{color}]" in bytes(pdf.output()).decode("latin-1")


@pytest.mark.parametrize(
    "gradient, units, coords",
    [
        (
            '<linearGradient id="g" gradientUnits="{}" x1="20%" x2="80%">',
            "userSpaceOnUse",
            (40, 0, 160, 0),
        ),
        (
            '<linearGradient id="g" gradientUnits="{}" y1="10%" y2="50%">',
            "userSpaceOnUse",
            (0, 10, 200, 50),
        ),
        # the default coordinates are percentages as well
        (
            '<linearGradient id="g" gradientUnits="{}">',
            "userSpaceOnUse",
            (0, 0, 200, 0),
        ),
        (
            '<radialGradient id="g" gradientUnits="{}">',
            "userSpaceOnUse",
            (100, 50, 0, 100, 50, 79.05694150420949),
        ),
        (
            '<radialGradient id="g" gradientUnits="{}" cx="25%" cy="75%" r="10%" fx="30%">',
            "userSpaceOnUse",
            (60, 75, 0, 50, 75, 15.811388300841896),
        ),
        # in the bounding box of a shape, a percentage is a fraction of 1
        (
            '<linearGradient id="g" gradientUnits="{}" x1="20%" x2="80%">',
            "objectBoundingBox",
            (0.2, 0, 0.8, 0),
        ),
    ],
)
def test_svg_gradient_percentages_in_user_space(gradient, units, coords):
    svg = fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100" '
        'viewBox="0 0 200 100"><defs>'
        + gradient.format(units)
        + '<stop offset="0" stop-color="red"/><stop offset="1" stop-color="blue"/>'
        + ("</linearGradient>" if "linear" in gradient else "</radialGradient>")
        + '</defs><rect width="5" height="5" fill="url(#g)"/></svg>'
    )
    assert svg.gradient_definitions["#g"].gradient.coords == pytest.approx(coords)


@pytest.mark.parametrize(
    "size, viewports, coords",
    [
        ('width="100%" height="100%"', [(400, 200)], (0, 0, 400, 0)),
        ('width="50%" height="100%"', [(400, 200)], (0, 0, 200, 0)),
        # the size of the viewport that the SVG is drawn to is the one that counts
        ('width="100%" height="100%"', [(400, 200), (600, 300)], (0, 0, 600, 0)),
        # an absolute size does not depend on the viewport
        ('width="100" height="100"', [(400, 200)], (0, 0, 100, 0)),
        # without a size, the SVG takes the size of the viewport
        ("", [(400, 200)], (0, 0, 400, 0)),
        ("", [(400, 200), (600, 300)], (0, 0, 600, 0)),
        ('height="100"', [(400, 200)], (0, 0, 400, 0)),
        ('width="100"', [(400, 200)], (0, 0, 100, 0)),
    ],
)
def test_svg_percentage_in_user_space_of_a_percentage_sized_svg(
    size, viewports, coords
):
    svg = fpdf.svg.SVGObject(
        f'<svg xmlns="http://www.w3.org/2000/svg" {size}><defs>'
        '<linearGradient id="g" gradientUnits="userSpaceOnUse">'
        '<stop offset="0" stop-color="red"/><stop offset="1" stop-color="blue"/>'
        '</linearGradient></defs><rect width="5" height="5" fill="url(#g)"/></svg>'
    )
    for width, height in viewports:
        svg.transform_to_rect_viewport(1, width, height)
    assert svg.gradient_definitions["#g"].gradient.coords == pytest.approx(coords)


@pytest.mark.parametrize(
    "size, direction, coords",
    [
        ('width="100"', "", "0 0 400 0"),
        ('height="100"', 'x2="0%" y2="100%"', "0 0 0 200"),
        ('width="100" height="50%"', "", "0 0 400 0"),
        ('width="50%" height="100"', 'x2="0%" y2="100%"', "0 0 0 200"),
    ],
)
def test_svg_gradient_uses_image_viewport(size, direction, coords):
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" {size}><defs>'
        f'<linearGradient id="g" gradientUnits="userSpaceOnUse" {direction}>'
        '<stop offset="0" stop-color="red"/><stop offset="1" stop-color="blue"/>'
        "</linearGradient></defs>"
        '<rect width="100%" height="100%" fill="url(#g)"/></svg>'
    )
    pdf = fpdf.FPDF(unit="pt")
    pdf.compress = False
    pdf.add_page()
    pdf.image(BytesIO(svg.encode()), x=0, y=0, w=400, h=200)
    output = bytes(pdf.output()).decode("latin-1")
    assert "0 0 400 200 re" in output
    assert f"/Coords [{coords}]" in output


@pytest.mark.parametrize(
    "offsets, bounds",
    [
        # two stops at the same offset make a hard edge
        ((0.5, 0.5), "/Bounds [0.499999 0.5]"),
        ((1, 1), "/Bounds [0.999999]"),
        # an offset above 1 is 1
        ((2, 3), "/Bounds [0.999999]"),
        # an offset below that of the previous stop is that of the previous stop
        ((1, 0), "/Bounds [0.999999]"),
        ((0.6, 0.2, 0.9), "/Bounds [0.599999 0.6 0.9]"),
        # offsets in order are left alone
        ((0, 1), None),
        ((0.25, 0.75), "/Bounds [0.25 0.75]"),
    ],
)
def test_svg_gradient_stop_offsets(offsets, bounds):
    stops = "".join(
        f'<stop offset="{offset}" stop-color="{color}"/>'
        for offset, color in zip(offsets, ("red", "lime", "blue"))
    )
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
        f'<linearGradient id="g">{stops}</linearGradient>'
        '<rect width="5" height="5" fill="url(#g)"/></svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    if bounds is None:
        assert "/Bounds" not in output
    else:
        assert bounds in output


@pytest.mark.parametrize("offset", [0, 0.5, 1])
def test_svg_gradient_stops_at_the_same_offset_keep_the_first_and_last_colors(offset):
    # three stops at one offset make a hard edge from red to blue: the lime has no width
    stops = "".join(
        f'<stop offset="{offset}" stop-color="{color}"/>'
        for color in ("red", "lime", "blue")
    )
    gradient = parse_xml_str(f"<linearGradient>{stops}</linearGradient>")
    parsed = fpdf.svg.SVGObject._parse_gradient_stops(gradient)
    assert [(color.r, color.g, color.b) for _, color in parsed] == [
        (1, 0, 0),
        (0, 0, 1),
    ]
    assert all(abs(position - offset) < 1e-5 for position, _ in parsed)


@pytest.mark.parametrize(
    "positions",
    [
        ("0.499999", "0.5", "0.5"),  # nudge backward
        ("0", "0", "0.0000005"),  # nudge forward
    ],
)
def test_svg_gradient_stops_close_to_a_hard_edge_keep_their_colors(positions):
    stops = "".join(
        f'<stop offset="{offset}" stop-color="{color}"/>'
        for offset, color in zip(positions, ("red", "lime", "blue"))
    )
    gradient = parse_xml_str(f"<linearGradient>{stops}</linearGradient>")
    parsed = fpdf.svg.SVGObject._parse_gradient_stops(gradient)
    assert [(color.r, color.g, color.b) for _, color in parsed] == [
        (1, 0, 0),
        (0, 1, 0),
        (0, 0, 1),
    ]
    offsets = [position for position, _ in parsed]
    assert offsets == sorted(set(offsets))


@pytest.mark.parametrize(
    "root, gradient_attrs, stop_attrs, color",
    [
        # the color of the stop is inherited from the SVG, a gradient or the stop itself
        (' color="lime"', "", "", "0 1 0"),
        ("", ' color="lime"', "", "0 1 0"),
        ("", "", ' color="lime"', "0 1 0"),
        ("", "", ' style="color: lime"', "0 1 0"),
        (' style="color: lime"', ' color="red"', ' color="lime"', "0 1 0"),
        # currentColor as the color is that of the parent, and is black without any
        (' color="lime"', ' color="currentColor"', "", "0 1 0"),
        ("", "", "", "0 0 0"),
        # an inline declaration wins over the attribute, also when it asks the parent
        ("", ' color="lime"', ' color="red" style="color: inherit"', "0 1 0"),
        ("", ' color="lime"', ' color="red" style="color: currentColor"', "0 1 0"),
        ("", ' color="lime"', ' color="red" style="color: yellow"', "1 1 0"),
        ("", ' color="lime"', ' color="inherit"', "0 1 0"),
    ],
)
def test_svg_gradient_stop_current_color(root, gradient_attrs, stop_attrs, color):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"{root}>'
        f'<linearGradient id="g"{gradient_attrs}>'
        f'<stop offset="0" stop-color="currentColor"{stop_attrs}/>'
        '<stop offset="1" stop-color="blue"/></linearGradient>'
        '<rect width="5" height="5" fill="url(#g)"/></svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    assert f"/C0 [{color}]" in output
    assert "/C1 [0 0 1]" in output


@pytest.mark.parametrize(
    "body, drawn",
    [
        ('<rect width="5" height="5" fill="red" visibility="hidden"/>', set()),
        ('<rect width="5" height="5" fill="red" style="visibility: collapse"/>', set()),
        ('<rect width="5" height="5" fill="red" visibility="visible"/>', {"red"}),
        ('<g visibility="hidden"><rect width="5" height="5" fill="red"/></g>', set()),
        (
            (
                '<g visibility="hidden"><rect width="5" height="5" fill="red"/>'
                '<rect width="5" height="5" fill="blue" visibility="visible"/></g>'
            ),
            {"blue"},
        ),
        (
            (
                '<g visibility="hidden"><g visibility="inherit">'
                '<rect width="5" height="5" fill="red"/></g></g>'
            ),
            set(),
        ),
        (
            (
                "<style>.h { visibility: hidden }</style>"
                '<path d="M0 0h5v5z" fill="red" class="h"/>'
            ),
            set(),
        ),
        (
            (
                '<defs><rect id="r" width="5" height="5" fill="red"/></defs>'
                '<use href="#r" visibility="hidden"/>'
            ),
            set(),
        ),
        (
            (
                '<defs><rect id="r" width="5" height="5" fill="red"/></defs>'
                '<use href="#r" visibility="hidden"/><use href="#r" x="5"/>'
            ),
            {"red"},
        ),
        # the content of a <use> has the visibility that it declares, else the one of
        # the <use>
        (
            (
                '<defs><rect id="r" width="5" height="5" fill="red" visibility="visible"/>'
                '</defs><use href="#r" visibility="hidden"/>'
            ),
            {"red"},
        ),
        (
            (
                '<defs><rect id="r" width="5" height="5" fill="red" visibility="hidden"/>'
                '</defs><use href="#r"/>'
            ),
            set(),
        ),
        (
            (
                '<defs><rect id="r" width="5" height="5" fill="red" visibility="hidden"/>'
                '</defs><use href="#r" visibility="visible"/>'
            ),
            set(),
        ),
        (
            (
                '<defs><g id="g"><rect width="5" height="5" fill="red"/>'
                '<rect width="5" height="5" fill="blue" visibility="visible"/></g></defs>'
                '<use href="#g" visibility="hidden"/>'
            ),
            {"blue"},
        ),
        (
            (
                '<defs><rect id="r" width="5" height="5" fill="red"/></defs>'
                '<g visibility="hidden"><use href="#r"/>'
                '<use href="#r" visibility="visible" x="5"/></g>'
            ),
            {"red"},
        ),
        # what a <use> draws is not hidden by the ancestors of the element it references
        (
            (
                '<g visibility="hidden"><g id="g"><rect width="5" height="5" fill="red"/>'
                '</g></g><use href="#g" x="5" visibility="visible"/>'
            ),
            {"red"},
        ),
        (
            (
                '<g visibility="hidden"><g id="g"><rect width="5" height="5" fill="red"/>'
                '</g></g><use href="#g" x="5"/>'
            ),
            {"red"},
        ),
        (
            (
                '<g visibility="hidden"><g id="g" visibility="inherit">'
                '<rect width="5" height="5" fill="red"/></g></g>'
                '<use href="#g" x="5"/>'
            ),
            {"red"},
        ),
        (
            (
                '<g visibility="hidden"><g id="g"><rect width="5" height="5" fill="red"/>'
                '</g><use href="#g" x="5"/></g>'
            ),
            set(),
        ),
        (
            (
                '<g visibility="hidden"><g id="g"><rect width="5" height="5" fill="red"/>'
                '</g></g><use href="#g" x="5" visibility="hidden"/>'
            ),
            set(),
        ),
    ],
)
def test_svg_visibility(body, drawn):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">{body}</svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    assert {
        name
        for name, operator in (("red", "1 0 0 rg"), ("blue", "0 0 1 rg"))
        if operator in output
    } == drawn


@pytest.mark.parametrize(
    "text, modes",
    [
        # 3 is the invisible text rendering mode, 0 paints the fill
        ('<text y="5" visibility="hidden">Hi</text>', ["3"]),
        ('<text y="5">Hi</text>', ["0"]),
        (
            '<text y="5" visibility="hidden">a<tspan visibility="visible">b</tspan>c</text>',
            ["3", "0", "3"],
        ),
        (
            '<text y="5">a<tspan visibility="hidden">b</tspan>c</text>',
            ["0", "3", "0"],
        ),
        (
            '<text y="5" visibility="hidden">a<tspan>b</tspan></text>',
            ["3", "3"],
        ),
        (
            (
                '<defs><text id="t" y="5">a<tspan visibility="hidden">b</tspan>'
                '<tspan visibility="visible">c</tspan></text></defs>'
                '<use href="#t" visibility="hidden"/>'
            ),
            ["3", "3", "0"],
        ),
    ],
)
def test_svg_text_visibility_of_each_text_run(text, modes):
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">{text}</svg>'
    ).draw_to_page(pdf)
    assert re.findall(r"(\d) Tr", bytes(pdf.output()).decode("latin-1")) == modes


@pytest.mark.parametrize(
    "offset, expected",
    [
        ("0.25", 0.25),
        (".5", 0.5),
        ("+5e-1", 0.5),
        ("1.", 1.0),
        ("50%", 0.5),
        ("150%", 1.0),
        ("-1", 0.0),
        ("abc", 0.0),
        ("50 %", 0.0),
        ("0.5px", 0.0),
        ("0,5", 0.0),
        ("%", 0.0),
        ("", 0.0),
        ("nan", 0.0),
        ("inf", 0.0),
    ],
)
def test_svg_gradient_stop_offset_syntax(offset, expected):
    # An offset that is not a number or a percentage has the initial value, 0
    gradient = parse_xml_str(
        f'<linearGradient><stop offset="{offset}" stop-color="red"/></linearGradient>'
    )
    stops = fpdf.svg.SVGObject._parse_gradient_stops(gradient)
    assert [offset for offset, _ in stops] == [expected]


def test_svg_gradient_stop_offset_of_many_digits_is_read_in_linear_time():
    # a malformed offset used to take a time quadratic in its length: 20000 digits
    # took about 16 seconds
    gradient = parse_xml_str(
        f'<linearGradient><stop offset="{"1" * 20000}x" stop-color="red"/>'
        "</linearGradient>"
    )
    started = time.perf_counter()
    stops = fpdf.svg.SVGObject._parse_gradient_stops(gradient)
    assert time.perf_counter() - started < 2
    assert [offset for offset, _ in stops] == [0.0]


@pytest.mark.parametrize(
    "color, expected",
    [
        ("rgb(300,0,0)", (1, 0, 0)),
        ("rgb(-5,0,255)", (0, 0, 1)),
        ("rgb(0,0,256)", (0, 0, 1)),
        ("rgb(0%,120%,-10%)", (0, 1, 0)),
        ("rgba(300,0,-4,0.5)", (1, 0, 0)),
        ("rgb(255,0,0)", (1, 0, 0)),
        ("rgb(100%,0%,0%)", (1, 0, 0)),
    ],
)
def test_svg_comma_rgb_channels_out_of_range_are_clamped(color, expected):
    # as in CSS, rather than failing with "1.17 not in range [0.0, 1.0]"
    rgb = fpdf.svg.svgcolor(color)
    assert (rgb.r, rgb.g, rgb.b) == pytest.approx(expected)


def test_svg_clamping_rgb_preserves_percentage_rounding():
    assert fpdf.svg.svgcolor("rgb(120%,50%,0%)") == fpdf.svg.svgcolor(
        "rgb(100%,50%,0%)"
    )


def test_svg_clamping_rgb_preserves_integer_alpha():
    rgb = fpdf.svg.svgcolor("rgb(300,0,0,128)")
    assert rgb.r == 1
    assert rgb.a == pytest.approx(128 / 255)


@pytest.mark.parametrize(
    "gradient",
    [
        '<radialGradient id="g" r="0">{stops}</radialGradient>',
        '<radialGradient id="g" r="0%" spreadMethod="repeat">{stops}</radialGradient>',
        '<linearGradient id="g" x1="0.5" x2="0.5">{stops}</linearGradient>',
        (
            '<linearGradient id="g" gradientUnits="userSpaceOnUse" x1="5" y1="2" '
            'x2="5" y2="2" spreadMethod="reflect">{stops}</linearGradient>'
        ),
    ],
)
def test_svg_degenerate_gradient_is_the_color_of_the_last_stop(gradient):
    stops = '<stop offset="0" stop-color="red"/><stop offset="1" stop-color="blue"/>'
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs>'
        f'{gradient.format(stops=stops)}</defs><rect width="5" height="5" fill="url(#g)"/></svg>'
    ).draw_to_page(pdf)
    output = bytes(pdf.output()).decode("latin-1")
    assert "/C0 [0 0 1]" in output
    assert "/C0 [1 0 0]" not in output


@pytest.mark.parametrize(
    "attributes, coords",
    [
        ('fx="0.1" fy="0.9" fr="0.3"', "0.5 0.5 0 0.5 0.5 1"),
        ('cx="0.4" cy="0.6" fx="0.1" fy="0.9" fr="0.3"', "0.4 0.6 0 0.4 0.6 1"),
    ],
)
def test_svg_degenerate_radial_gradient_has_no_focal_circle(attributes, coords):
    # The replacement gradient is a single circle at the center, whatever the focal
    # point and radius were: a focal circle could leave part of the shape unpainted
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs>'
        f'<radialGradient id="g" r="0" {attributes}>'
        '<stop offset="0" stop-color="red"/><stop offset="1" stop-color="blue"/>'
        '</radialGradient></defs><rect width="5" height="5" fill="url(#g)"/></svg>'
    ).draw_to_page(pdf)
    assert f"/Coords [{coords}]" in bytes(pdf.output()).decode("latin-1")


def test_svg_radial_gradient_with_a_negative_radius_is_skipped():
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><defs>'
        '<radialGradient id="g" r="-1"><stop offset="0" stop-color="red"/>'
        '<stop offset="1" stop-color="blue"/></radialGradient></defs>'
        '<rect width="5" height="5" fill="url(#g)"/></svg>'
    ).draw_to_page(pdf)
    assert "/ShadingType" not in bytes(pdf.output()).decode("latin-1")


def test_svg_css_var_invalid_gradient_stop_opacity():
    svg = fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" '
        'style="--bad: bogus"><linearGradient id="g">'
        '<stop stop-opacity=".3" style="stop-opacity: var(--bad)"/>'
        "</linearGradient></svg>"
    )
    style = svg._style_map_for(svg._elements_by_id["#g"][0])
    assert style["stop-opacity"] == "1"


def test_svg_clip_path_is_transformed_before_rounding():
    # .00006 is written as 0.0001 in the PDF, so the points must be transformed first
    pdf = fpdf.FPDF(unit="pt", format=(200, 200))
    pdf.compress = False
    pdf.add_page()
    pdf.image(
        BytesIO(
            b'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="200">'
            b'<clipPath id="c"><rect width=".00006" height="100" '
            b'transform="scale(1000000 1)"/></clipPath>'
            b'<rect width="200" height="200" fill="red" clip-path="url(#c)"/></svg>'
        ),
        x=0,
        y=0,
    )
    assert b"0 0 m 60 0 l 60 100 l 0 100 l h" in bytes(pdf.output())


_PATTERN = (
    '<defs><pattern id="p" width="2" height="2" patternUnits="userSpaceOnUse">'
    '<rect width="1" height="1" fill="red"/></pattern>'
    '<rect id="r" width="5" height="5"/>'
    '<rect id="c" width="5" height="5" fill="context-fill"/></defs>'
)


@pytest.mark.parametrize(
    "content",
    [
        '<g fill="url(#p)"><rect width="5" height="5" fill="{}"/></g>',
        '<g fill="url(#p)"><g fill="{}"><rect width="5" height="5"/></g></g>',
        '<g fill="url(#p)"><switch fill="{}"><rect width="5" height="5"/></switch></g>',
        '<g fill="url(#p)"><use href="#r" fill="{}"/></g>',
        '<g fill="url(#p)"><text y="5" fill="{}">a</text></g>',
        '<g color="red" fill="currentColor"><g fill="{}">'
        + '<rect width="5" height="5" color="blue"/></g></g>',
        '<g color="red" fill="currentColor"><text y="5" color="blue" fill="{}">a</text>'
        + "</g>",
        '<g fill="blue"><use href="#c" fill="{}"/></g>',
        '<g fill="blue"><g fill="{}"><use href="#c"/></g></g>',
    ],
    ids=[
        "shape",
        "group",
        "switch",
        "use",
        "text",
        "current-group",
        "current-text",
        "context-use",
        "context-ancestor",
    ],
)
def test_svg_unset_renders_like_inherit(content):
    def render(value):
        pdf = fpdf.FPDF()
        pdf.creation_date = EPOCH
        pdf.set_font("helvetica", size=8)
        pdf.add_page()
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
            f"{_PATTERN}{content.format(value)}</svg>"
        )
        pdf.image(BytesIO(svg.encode()))
        return bytes(pdf.output())

    assert render("unset") == render("inherit")


@pytest.mark.parametrize(
    "style, drawn",
    [
        ("defs rect { display: none }", True),
        ("rect { display: none } defs rect { display: inline }", False),
        ("#r { display: none } defs #r { display: inline }", False),
        ("#r { display: none }", False),
    ],
)
@pytest.mark.parametrize("rect", ['<rect id="r" {}/>', '<g id="r"><rect {}/></g>'])
def test_svg_use_display_none_is_matched_in_the_copy(style, drawn, rect):
    shape = rect.format('width="5" height="5" fill="red"')
    pdf = fpdf.FPDF()
    pdf.compress = False
    pdf.add_page()
    fpdf.svg.SVGObject(
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
        f'<style>{style}</style><defs>{shape}</defs><use href="#r"/></svg>'
    ).draw_to_page(pdf)
    assert (b"0 0 5 5 re" in bytes(pdf.output())) is drawn


@pytest.mark.parametrize("unit", ["pt", "mm", "in"])
def test_svg_root_transform_does_not_depend_on_the_document_unit(unit):
    pdf = fpdf.FPDF(unit=unit)
    pdf.compress = False
    pdf.add_page()
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
        'viewBox="0 0 100 100" transform="translate(30 10)">'
        '<rect width="10" height="10"/></svg>'
    )
    pdf.image(BytesIO(svg.encode()), x=0, y=0, w=100 / pdf.k, h=100 / pdf.k)
    content = pdf.pages[1].contents.decode("latin-1")
    match = re.search(r"([\d.]+) 0 0 [\d.]+ ([\d.]+) ([\d.]+) cm /GS0", content)
    # the translation is 30 x 10 points, whatever the unit it is written in
    assert float(match[2]) * pdf.k == pytest.approx(30, abs=0.01)
    assert float(match[3]) * pdf.k == pytest.approx(10, abs=0.01)


@pytest.mark.parametrize(
    "viewbox, size",
    [("0 0 0 0", {"w": 50}), ("0 0 0 0", {"h": 50}), ("0 0 100 0", {"h": 50})],
)
def test_svg_image_with_zero_size_viewbox_and_one_dimension(viewbox, size):
    pdf = FPDF()
    pdf.add_page()
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}"><rect width="5" height="5"/></svg>'
    info = pdf.image(BytesIO(svg.encode()), **size)
    # nothing is rendered, as in browsers
    assert 0 in (info.rendered_width, info.rendered_height)
    assert b" re" not in bytes(pdf.pages[1].contents)


@pytest.mark.parametrize("viewbox", ["0 0 0 0", "0 0 100 0", "0 0 0 100"])
@pytest.mark.parametrize("size", [{"w": 50}, {"h": 50}, {"w": 50, "h": 50}])
def test_svg_image_with_zero_size_viewbox_keeping_aspect_ratio(viewbox, size):
    pdf = FPDF()
    pdf.add_page()
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}"><rect width="5" height="5"/></svg>'
    pdf.image(BytesIO(svg.encode()), keep_aspect_ratio=True, **size)
    assert b" re" not in bytes(pdf.pages[1].contents)


def test_svg_clip_path_with_several_shapes():
    # it clips with the area covered by any of its shapes, not only by the last one
    assert b"0 0 m 10 10 20 20 re 0 0 m 60 60 30 30 re W n" in _clipped_content(
        '<clipPath id="c"><rect x="10" y="10" width="20" height="20"/>'
        '<rect x="60" y="60" width="30" height="30"/></clipPath>'
    )


def test_svg_clip_path_with_several_shapes_and_transforms():
    content = _clipped_content(
        '<clipPath id="c" transform="translate(5)"><rect width="20" height="20"/>'
        '<rect width="10" height="10" transform="translate(40 40)"/></clipPath>'
    )
    clip = content[: content.index(b" W n")]
    assert b"5 0 m 25 0 l 25 20 l 5 20 l h" in clip
    assert b"45 40 m 55 40 l 55 50 l 45 50 l h" in clip


def test_svg_clip_path_with_several_styled_shapes():
    # no operator that sets a color or a graphics state is allowed inside a path
    shapes = '<rect width="20" height="20"{0}/><circle cx="60" cy="60" r="20"{0}/>'
    style = ' fill="blue" stroke="red" stroke-width="5" opacity="0.5"'
    contents = [
        _clipped_content(f'<clipPath id="c">{shapes.format(attrs)}</clipPath>')
        for attrs in (style, "")
    ]
    styled, plain = (
        content[content.index(b"stream") : content.index(b"endstream")]
        for content in contents
    )
    assert styled == plain


def _is_clipped_out(content, x, y):
    """Tell if the clipping path, the last one of the content, leaves a point out."""
    clip = content[content.index(b"stream") : content.rindex(b" W n")]
    path = clip[clip.rindex(b"\n") :].decode()
    path = path[re.search(r"[-\d.]+ [-\d.]+ m ", path).start() :]
    winding = 0
    for contour in parse_contours(path):
        for (ax, ay), (bx, by) in flatten(contour):
            if (ay <= y) != (by <= y) and ax + (y - ay) / (by - ay) * (bx - ax) > x:
                winding += 1 if by > ay else -1
    return winding == 0


FRAME = "M0 0H50V50H0zM10 10H40V40H10z"  # both squares in the same direction
STAR = "M25 0L40 48L0 18H50L10 48z"  # crosses itself
SMALL_SQUARE = '<rect x="60" y="60" width="10" height="10" clip-rule="{}"/>'


@pytest.mark.parametrize("path", [FRAME, STAR], ids=["frame", "star"])
@pytest.mark.parametrize("rule", ["nonzero", "evenodd"])
@pytest.mark.parametrize("other_rule", ["nonzero", "evenodd"])
def test_svg_clip_path_with_several_shapes_and_clip_rules(path, rule, other_rule):
    # the clip-rule of a shape does not change the area of the other ones
    shape = f'<path clip-rule="{rule}" d="{path}"/>'
    square = SMALL_SQUARE.format(other_rule)
    for shapes in (shape + square, square + shape):
        content = _clipped_content(f'<clipPath id="c">{shapes}</clipPath>')
        assert b"W*" not in content
        assert _is_clipped_out(content, 25, 25) == (rule == "evenodd")
        assert not _is_clipped_out(content, 25, 5)
        assert not _is_clipped_out(content, 65, 65)
        assert _is_clipped_out(content, 55, 55)


def test_svg_clip_path_with_overlapping_shapes():
    # evenodd or opposite directions do not cancel out where shapes overlap
    for first, second in (
        ("M0 0H40V40H0z", "M20 20H60V60H20z"),
        ("M0 0H40V40H0z", "M20 20V60H60V20z"),
        ("M0 0V40H40V0z", "M20 20V60H60V20z"),
    ):
        for rule in ("nonzero", "evenodd"):
            content = _clipped_content(
                f'<clipPath id="c" clip-rule="{rule}"><path d="{first}"/>'
                f'<path d="{second}"/></clipPath>'
            )
            for point in (10, 30, 50):
                assert not _is_clipped_out(content, point, point)
            assert _is_clipped_out(content, 50, 10)


def test_svg_clip_path_with_several_shapes_keeps_curves():
    # contours that do not meet are reversed, not replaced by lines
    ring = (
        '<path clip-rule="evenodd" d="M50 25A25 25 0 1 1 0 25A25 25 0 1 1 50 25z'
        'M40 25A15 15 0 1 1 10 25A15 15 0 1 1 40 25z"/>'
    )
    content = _clipped_content(
        f'<clipPath id="c">{ring}{SMALL_SQUARE.format("nonzero")}</clipPath>'
    )
    clip = content[content.index(b"stream") : content.index(b" W n")]
    assert clip.count(b" c ") == 8
    assert b" l " not in clip
    assert _is_clipped_out(content, 25, 25)
    assert not _is_clipped_out(content, 5, 25)


def test_svg_clip_path_with_a_shape_too_complex_to_combine(caplog, monkeypatch):
    monkeypatch.setattr("fpdf.clip_outline._MAX_COMPARISONS", 5)
    outline_for_union.cache_clear()
    content = _clipped_content(
        f'<clipPath id="c"><path clip-rule="evenodd" d="{STAR}"/>'
        f'{SMALL_SQUARE.format("nonzero")}</clipPath>'
    )
    outline_for_union.cache_clear()
    assert "too complex" in caplog.text
    assert not _is_clipped_out(content, 65, 65)


@pytest.mark.parametrize(
    "path",
    [
        # edges in common, in the same direction and in the opposite one
        "0 0 m 9 0 l 9 9 l 0 9 l h 9 0 m 18 0 l 18 9 l 9 9 l h",
        "0 0 m 9 0 l 9 9 l 0 9 l h 9 3 m 9 6 l 18 6 l 18 3 l h",
        # the same contour twice, and a spike
        "0 0 9 9 re 0 0 9 9 re",
        "0 0 m 9 0 l 20 0 l 9 0 l 9 9 l h",
        # three edges that cross in one point
        "0 0 m 9 9 l 9 0 l 0 9 l 0 3 l 9 6 l h",
        # curves that cross
        "0 0 m 0 20 20 20 20 0 c h 0 10 m 0 -10 20 -10 20 10 c h",
    ],
)
@pytest.mark.parametrize("rule", list(IntersectionRule))
def test_outline_for_union(path, rule):
    def winding(contours, x, y):
        return sum(
            1 if by > ay else -1
            for contour in contours
            for (ax, ay), (bx, by) in flatten(contour)
            if (ay <= y) != (by <= y) and ax + (y - ay) / (by - ay) * (bx - ax) > x
        )

    before, after = parse_contours(path), parse_contours(outline_for_union(path, rule))
    for x in range(-1, 22):
        for y in range(-1, 22):
            x1, y1 = x + 0.37, y + 0.41
            expected = winding(before, x1, y1)
            if rule is IntersectionRule.EVENODD:
                expected %= 2
            assert winding(after, x1, y1) >= 0
            assert bool(winding(after, x1, y1)) == bool(expected), (x1, y1)


@pytest.mark.parametrize(
    "empty",
    [
        '<rect width="0" height="9"/>',
        '<rect width="9" height="9" transform="scale(0)"/>',
    ],
)
def test_svg_clip_path_with_several_shapes_without_area(empty):
    square = '<rect x="10" y="10" width="20" height="20"/>'
    # a shape without area adds nothing to the other ones
    content = _clipped_content(f'<clipPath id="c">{square}{empty}</clipPath>')
    assert b"0 0 m 10 10 20 20 re W n" in content
    # and if none has an area, everything is clipped away
    content = _clipped_content(f'<clipPath id="c">{empty}{empty}</clipPath>')
    assert b"re W n" not in content
    assert b" W n" in content
