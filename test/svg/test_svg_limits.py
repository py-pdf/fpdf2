from pathlib import Path

import pytest

import fpdf
from fpdf.errors import FPDFSvgLimitExceeded
from fpdf.svg import SVGObject, SVGLimits


def _nested_use_svg(level: int, fanout: int = 2) -> bytes:
    groups = ['<g id="g0"><rect width="1" height="1"/></g>']
    for current_level in range(1, level + 1):
        uses = f'<use href="#g{current_level - 1}"/>' * fanout
        groups.append(f'<g id="g{current_level}">{uses}</g>')
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1">'
        "<defs>" + "".join(groups) + f'</defs><use href="#g{level}"/></svg>'
    ).encode()


def _reverse_nested_use_svg(level: int) -> bytes:
    groups = [
        f'<g id="g{current_level}"><use href="#g{current_level - 1}"/></g>'
        for current_level in range(level, 0, -1)
    ]
    groups.append('<g id="g0"><rect width="1" height="1"/></g>')
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1">'
        "<defs>" + "".join(groups) + f'</defs><use href="#g{level}"/></svg>'
    ).encode()


def test_default_svg_limits() -> None:
    pdf = fpdf.FPDF()

    assert isinstance(pdf.svg_limits, SVGLimits)
    assert pdf.svg_limits == SVGLimits()


def test_fpdf_svg_limits_can_be_replaced() -> None:
    pdf = fpdf.FPDF()
    custom_limits = SVGLimits(
        max_use_depth=64,
        max_resolved_elements=500_000,
    )

    pdf.svg_limits = custom_limits

    assert pdf.svg_limits is custom_limits


@pytest.mark.parametrize("max_use_depth", [0, -1])
def test_svg_limits_reject_non_positive_use_depth(max_use_depth: int) -> None:
    with pytest.raises(ValueError, match="must be a positive integer or None"):
        SVGLimits(max_use_depth=max_use_depth)


@pytest.mark.parametrize("max_resolved_elements", [0, -1])
def test_svg_limits_reject_non_positive_resolved_elements(
    max_resolved_elements: int,
) -> None:
    with pytest.raises(ValueError, match="must be a positive integer or None"):
        SVGLimits(max_resolved_elements=max_resolved_elements)


def test_svg_limits_reject_use_cycles() -> None:
    svg = b"""
    <svg xmlns="http://www.w3.org/2000/svg" width="1" height="1">
      <defs>
        <g id="a"><use href="#b"/></g>
        <g id="b"><use href="#a"/></g>
      </defs>
      <use href="#a"/>
    </svg>
    """

    with pytest.raises(fpdf.FPDFException, match="cycle"):
        SVGObject(svg)


def test_svg_limits_reject_excessive_use_depth() -> None:
    with pytest.raises(FPDFSvgLimitExceeded, match="max_use_depth"):
        SVGObject(_nested_use_svg(level=2), svg_limits=SVGLimits(max_use_depth=1))


def test_svg_limits_reject_deep_reverse_ordered_use_chain() -> None:
    with pytest.raises(FPDFSvgLimitExceeded, match="max_use_depth"):
        SVGObject(_reverse_nested_use_svg(level=1100))


def test_image_uses_svg_resolved_element_limit() -> None:
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.svg_limits = SVGLimits(max_resolved_elements=20)

    with pytest.raises(fpdf.FPDFException, match="max_resolved_elements"):
        pdf.image(_nested_use_svg(level=2, fanout=4), w=10)


@pytest.mark.parametrize(
    "second_x, limit, rejected",
    [(0, 9, False), (2, 9, True), (2, 12, False), (2, None, False)],
)
def test_image_counts_new_svg_pattern_tiles(
    second_x: int, limit: int | None, rejected: bool
) -> None:
    svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 2">
      <defs>
        <pattern id="p" width=".5" height=".5" patternContentUnits="objectBoundingBox">
          <rect width=".25" height=".25"/>
          <rect x=".25" width=".25" height=".25"/>
        </pattern>
      </defs>
      <rect width="2" height="2" fill="url(#p)"/>
      <rect x="{second_x}" width="2" height="2" fill="url(#p)"/>
    </svg>
    """.encode()
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.svg_limits = SVGLimits(max_resolved_elements=limit)

    # Conversion uses six elements. Each new tile adds its group and two shapes.
    if rejected:
        with pytest.raises(FPDFSvgLimitExceeded, match="max_resolved_elements"):
            pdf.image(svg, w=10)
    else:
        pdf.image(svg, w=10)
        assert pdf.output()


def test_image_preserves_limit_exception(tmp_path: Path) -> None:
    svg_file = tmp_path / "heavy.svg"
    svg_file.write_bytes(_nested_use_svg(level=2, fanout=4))
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.svg_limits = SVGLimits(max_resolved_elements=20)

    with pytest.raises(fpdf.FPDFException, match="max_resolved_elements"):
        pdf.image(svg_file, w=10)


def test_svg_limits_count_switch_elements() -> None:
    svg = b"""
    <svg xmlns="http://www.w3.org/2000/svg" width="1" height="1">
      <switch>
        <rect width="1" height="1"/>
      </switch>
    </svg>
    """

    with pytest.raises(FPDFSvgLimitExceeded, match="max_resolved_elements"):
        SVGObject(svg, svg_limits=SVGLimits(max_resolved_elements=2))


def test_svg_limits_ignore_skipped_switch_children() -> None:
    svg = b"""
    <svg xmlns="http://www.w3.org/2000/svg" width="1" height="1">
      <switch>
        <g requiredFeatures="http://example.invalid/feature">
          <rect width="1" height="1"/>
          <rect width="1" height="1"/>
          <rect width="1" height="1"/>
        </g>
        <circle cx="0.5" cy="0.5" r="0.5"/>
      </switch>
    </svg>
    """

    assert SVGObject(svg, svg_limits=SVGLimits(max_resolved_elements=3))


def test_disable_complexity_limits() -> None:
    svg = SVGObject(
        _nested_use_svg(level=3, fanout=4),
        svg_limits=SVGLimits(max_use_depth=None, max_resolved_elements=None),
    )

    assert svg.base_group is not None


# pylint: disable=protected-access
@pytest.mark.parametrize(
    "css, expected",
    [
        ("", ""),
        (".a{/* x */fill:red}", ".a{fill:red}"),
        ("/**/.a/* {} */{}", ".a{}"),
        ("a/* one\ntwo *//**/b", "ab"),
        (".a{}/* x", ".a{}/* x"),
        ("/*/.a{}", "/*/.a{}"),
        ("/* x */.a{}/* y", ".a{}/* y"),
    ],
)
def test_strip_css_comments(css: str, expected: str) -> None:
    assert fpdf.svg._strip_css_comments(css) == expected


def test_css_comments_in_stylesheet() -> None:
    assert fpdf.svg._extract_css_rules("/* rect{fill:blue} */ .a{fill:/* x */red}") == [
        (".a", {"fill": "red"})
    ]


def test_css_unterminated_comment_scanned_once() -> None:
    class Stylesheet(str):
        searches = 0

        def find(self, sub: str, *args: int) -> int:
            if sub == "*/":
                self.searches += 1
            return super().find(sub, *args)

    css = Stylesheet("/* a /* b /* c")
    assert fpdf.svg._strip_css_comments(css) == css
    assert css.searches == 1


@pytest.mark.parametrize("limit", [0, -1])
def test_invalid_reused_segment_limit(limit: int) -> None:
    with pytest.raises(ValueError, match="max_reused_path_segments"):
        SVGLimits(max_reused_path_segments=limit)


@pytest.mark.parametrize(
    "content, cost",
    [
        ('<path d="M0 0 L1 1 L2 2"/>', 0),
        ('<use href="#p"/><use href="#p"/>', 6),
        ('<g clip-path="url(#c)"/><g clip-path="url(#c)"/>', 6),
        ('<g id="g" clip-path="url(#c)"><use href="#p"/></g><use href="#g"/>', 12),
        ('<g clip-path="url(#two)"/><g clip-path="url(#two)"/>', 12),
    ],
)
def test_reused_segment_limit(content: str, cost: int) -> None:
    svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 3 3">
      <defs>
        <path id="p" d="M0 0 L1 1 L2 2"/>
        <clipPath id="c"><path d="M0 0 L1 1 L2 2"/></clipPath>
        <clipPath id="two">
          <path d="M0 0 L1 1 L2 2"/><path d="M0 0 L1 1 L2 2"/>
        </clipPath>
      </defs>
      {content}
    </svg>"""
    assert SVGObject(svg, svg_limits=SVGLimits(max_reused_path_segments=cost or 1))
    assert SVGObject(svg, svg_limits=SVGLimits(max_reused_path_segments=None))
    if cost:
        with pytest.raises(FPDFSvgLimitExceeded, match="max_reused_path_segments"):
            SVGObject(
                svg,
                svg_limits=SVGLimits(
                    max_reused_path_segments=cost - 1, max_resolved_elements=None
                ),
            )


@pytest.mark.parametrize("second_x", [0, 2])
def test_reused_segments_count_only_new_tiles(second_x: int) -> None:
    svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 2">
      <defs>
        <pattern id="p" width=".5" height=".5" patternContentUnits="objectBoundingBox">
          <path d="M0 0 L1 1 L1 0"/>
        </pattern>
      </defs>
      <rect width="2" height="2" fill="url(#p)"/>
      <rect x="{second_x}" width="2" height="2" fill="url(#p)"/>
    </svg>""".encode()
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.svg_limits = SVGLimits(max_reused_path_segments=3)
    if second_x:
        with pytest.raises(FPDFSvgLimitExceeded, match="max_reused_path_segments"):
            pdf.image(svg, w=10)
    else:
        pdf.image(svg, w=10)
        assert pdf.output()


@pytest.mark.parametrize(
    "content",
    [
        '<use href="#p"/><path id="p" d="M0 0 L1 1 L2 2"/>',
        '<defs><path id="p" d="M0 0 L1 1 L2 2"/></defs><use href="#p" paint-order="stroke"/>',
        '<style>defs path { display: none }</style><defs><g id="g"><path d="M0 0 L1 1 L2 2"/></g></defs><use href="#g"/>',
    ],
)
def test_use_counts_converted_geometry(content: str) -> None:
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 3 3">{content}</svg>'
    assert SVGObject(svg, svg_limits=SVGLimits(max_reused_path_segments=3))
    with pytest.raises(FPDFSvgLimitExceeded, match="max_reused_path_segments"):
        SVGObject(svg, svg_limits=SVGLimits(max_reused_path_segments=2))


def test_rebuilt_use_counts_clip_once_and_restores_definition() -> None:
    svg = """
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 3 3">
      <defs>
        <clipPath id="c"><path d="M0 0 L1 1 L2 2"/></clipPath>
        <path id="p" d="M0 0 L1 1 L2 2" clip-path="url(#c)"/>
      </defs>
      <use href="#p" paint-order="stroke"/>
      <use href="#p"/>
    </svg>"""
    # Definition clip (3), rebuilt path and clip (6), copied path and clip (6).
    assert SVGObject(svg, svg_limits=SVGLimits(max_reused_path_segments=15))
    with pytest.raises(FPDFSvgLimitExceeded, match="max_reused_path_segments"):
        SVGObject(svg, svg_limits=SVGLimits(max_reused_path_segments=14))


@pytest.mark.parametrize("style", ["", 'paint-order="stroke"'])
def test_use_counts_definition_and_instance_once(style: str) -> None:
    svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 3 3">
      <defs><path id="p" d="M0 0 L1 1"/></defs>
      <use href="#p" {style}/>
    </svg>"""
    # Root, definition, reference and its instance.
    assert SVGObject(svg, svg_limits=SVGLimits(max_resolved_elements=4))
    with pytest.raises(FPDFSvgLimitExceeded, match="max_resolved_elements"):
        SVGObject(svg, svg_limits=SVGLimits(max_resolved_elements=3))


@pytest.mark.parametrize("limit", [0, -1])
def test_invalid_svg_element_depth(limit: int) -> None:
    with pytest.raises(ValueError, match="max_element_depth"):
        SVGLimits(max_element_depth=limit)


def test_svg_element_depth_counts_levels_not_siblings() -> None:
    svg = """
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1">
      <g><rect width="1" height="1"/></g>
      <switch><g/></switch>
      <defs><symbol/></defs>
    </svg>"""
    assert SVGObject(svg, svg_limits=SVGLimits(max_element_depth=2))
    assert SVGObject(svg, svg_limits=SVGLimits(max_element_depth=None))
    with pytest.raises(FPDFSvgLimitExceeded, match="max_element_depth"):
        SVGObject(
            svg,
            svg_limits=SVGLimits(
                max_element_depth=1, max_use_depth=None, max_resolved_elements=None
            ),
        )


@pytest.mark.parametrize("depth", [128, 129])
def test_image_default_svg_element_depth(depth: int) -> None:
    groups = depth - 1
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1">'
        + "<g>" * groups
        + '<rect width="1" height="1"/>'
        + "</g>" * groups
        + "</svg>"
    ).encode()
    pdf = fpdf.FPDF()
    pdf.add_page()
    if depth == 128:
        pdf.image(svg, w=10)
        assert pdf.output()
    else:
        with pytest.raises(FPDFSvgLimitExceeded, match="max_element_depth"):
            pdf.image(svg, w=10)
