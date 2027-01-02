from io import BytesIO, StringIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from xml.etree.ElementTree import ParseError
from xml.parsers.expat import errors

import fpdf
from test.conftest import assert_pdf_equal

HERE = Path(__file__).resolve().parent
SVG_SRCDIR = HERE.parent / "svg/svg_sources"


def test_svg_image(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    # This image has a 300x300 viewbox and width=100% and height=100%:
    pdf.image(SVG_SRCDIR / "SVG_logo.svg")
    assert_pdf_equal(pdf, HERE / "svg_image.pdf", tmp_path)


def test_svg_image_fixed_dimensions(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    # This image has a 300x300 viewbox and width=100 and height=100:
    img = pdf.image(SVG_SRCDIR / "SVG_logo_fixed_dimensions.svg")
    # width/height are in points, converted to document units (mm by default):
    assert img["rendered_width"] == 100 / pdf.k
    assert img["rendered_height"] == 100 / pdf.k
    assert_pdf_equal(pdf, HERE / "svg_image_fixed_dimensions.pdf", tmp_path)


def test_svg_image_without_dimensions_uses_document_units():
    # https://github.com/py-pdf/fpdf2/issues/2463
    # Without w=/h=, the SVG size (in points) must be converted to the
    # document units, instead of being used as if it were in document units:
    svg = (
        b'<svg xmlns="http://www.w3.org/2000/svg" width="50mm" height="20mm" '
        b'viewBox="0 0 50 20"><rect width="50" height="20"/></svg>'
    )
    for unit, expected_w, expected_h in [
        ("mm", 50, 20),
        ("in", 50 / 25.4, 20 / 25.4),
        ("pt", 50 * 72 / 25.4, 20 * 72 / 25.4),
    ]:
        pdf = fpdf.FPDF(unit=unit)
        pdf.add_page()
        img = pdf.image(BytesIO(svg))
        assert img["rendered_width"] == pytest.approx(expected_w)
        assert img["rendered_height"] == pytest.approx(expected_h)
    # Same for an SVG whose size only comes from its viewBox:
    svg_no_dimensions = (
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 20">'
        b'<rect width="50" height="20"/></svg>'
    )
    pdf = fpdf.FPDF(unit="mm")
    pdf.add_page()
    img = pdf.image(BytesIO(svg_no_dimensions))
    assert img["rendered_width"] == pytest.approx(50 / pdf.k)
    assert img["rendered_height"] == pytest.approx(20 / pdf.k)


def test_svg_image_no_dimensions(tmp_path):
    pdf = fpdf.FPDF(format=(350, 350))
    pdf.add_page()
    # This image has a 300x300 viewbox but no width/height:
    pdf.image(SVG_SRCDIR / "SVG_logo_no_dimensions.svg")
    assert_pdf_equal(pdf, HERE / "svg_image_no_dimensions.pdf", tmp_path)


def test_svg_image_no_viewbox(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    # This image has no viewbox and width=100 and height=200:
    img = pdf.image(SVG_SRCDIR / "simple_rect_no_viewbox.svg")
    assert img["rendered_width"] == 100 / pdf.k
    assert img["rendered_height"] == 200 / pdf.k
    assert_pdf_equal(pdf, HERE / "svg_image_no_viewbox.pdf", tmp_path)


def test_svg_image_with_custom_width(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    # This image has a 300x300 viewbox and width=100% and height=100%:
    img = pdf.image(SVG_SRCDIR / "SVG_logo.svg", w=60)
    assert img["rendered_width"] == 60
    assert_pdf_equal(pdf, HERE / "svg_image_with_custom_width.pdf", tmp_path)


def test_svg_image_with_custom_width_and_no_dimensions(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    # This image has a 300x300 viewbox but no width/height:
    img = pdf.image(SVG_SRCDIR / "SVG_logo_no_dimensions.svg", w=60)
    assert img["rendered_width"] == 60
    assert_pdf_equal(
        pdf, HERE / "svg_image_with_custom_width_and_no_dimensions.pdf", tmp_path
    )


def test_svg_image_with_custom_width_and_no_viewbox(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    # This image has no viewbox and width=100 and height=200:
    img = pdf.image(SVG_SRCDIR / "simple_rect_no_viewbox.svg", w=60)
    assert img["rendered_width"] == 60
    assert_pdf_equal(
        pdf, HERE / "svg_image_with_custom_width_and_no_viewbox.pdf", tmp_path
    )


def test_svg_image_with_no_dimensions_and_custom_width(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    # This image has a 300x300 viewbox but no width/height:
    img = pdf.image(SVG_SRCDIR / "SVG_logo_no_dimensions.svg", w=60)
    assert img["rendered_width"] == 60
    assert_pdf_equal(
        pdf, HERE / "svg_image_with_no_dimensions_and_custom_width.pdf", tmp_path
    )


def test_svg_image_with_custom_size(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    # This image has a 300x300 viewbox but no width/height:
    pdf.image(SVG_SRCDIR / "SVG_logo_no_dimensions.svg", x=50, y=50, w=30, h=60)
    pdf.rect(x=50, y=50, w=30, h=60)  # Displays the bounding box
    assert_pdf_equal(pdf, HERE / "svg_image_with_custom_size.pdf", tmp_path)


def test_svg_image_with_custom_size_and_no_viewbox(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    # This image has no viewbox and width=100 and height=200:
    img = pdf.image(SVG_SRCDIR / "simple_rect_no_viewbox.svg", x=50, y=50, w=30, h=60)
    assert img["rendered_width"] == 30
    assert img["rendered_height"] == 60
    pdf.rect(x=50, y=50, w=30, h=60)  # Displaying the bounding box
    assert_pdf_equal(
        pdf, HERE / "svg_image_with_custom_size_and_no_viewbox.pdf", tmp_path
    )


def test_svg_image_no_viewbox_nor_width_and_height():
    pdf = fpdf.FPDF()
    pdf.add_page()
    fname = "simple_rect_no_viewbox_nor_width_and_height.svg"
    with pytest.raises(ValueError) as error:
        pdf.image(SVG_SRCDIR / fname)
    assert fname in str(error.value)
    with pytest.raises(ValueError) as error:
        pdf.image(SVG_SRCDIR / fname, w=60)


def test_svg_image_with_unsupported_color():
    pdf = fpdf.FPDF()
    pdf.add_page()
    fname = "unsupported-color.svg"
    with pytest.raises(ValueError) as error:
        pdf.image(SVG_SRCDIR / fname)
    assert fname in str(error.value)


def test_svg_image_style_inherited_from_fpdf(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.set_draw_color(255, 128, 0)
    pdf.set_fill_color(0, 128, 255)
    pdf.image(
        BytesIO(
            b'<svg width="180" height="180" xmlns="http://www.w3.org/2000/svg">'
            b'  <rect x="60" y="60" width="60" height="60" stroke-width="2"/>'
            b"</svg>"
        )
    )
    assert_pdf_equal(pdf, HERE / "svg_image_style_inherited_from_fpdf.pdf", tmp_path)


def test_svg_image_from_bytesio(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.image(
        BytesIO(
            b'<svg width="180" height="180" xmlns="http://www.w3.org/2000/svg">'
            b'  <rect x="60" y="60" width="60" height="60"/>'
            b"</svg>"
        )
    )
    assert_pdf_equal(pdf, HERE / "svg_image_from_bytesio.pdf", tmp_path)


def test_svg_image_from_file_object(tmp_path):
    svg_path = tmp_path / "square.svg"
    svg_path.write_bytes(
        b'<svg width="180" height="180" xmlns="http://www.w3.org/2000/svg">'
        b'  <rect x="60" y="60" width="60" height="60"/>'
        b"</svg>"
    )
    pdf = fpdf.FPDF()
    pdf.add_page()
    with svg_path.open("rb") as svg_file:
        svg_file.seek(5)
        pdf.image(svg_file)
        assert svg_file.tell() == 5
    assert_pdf_equal(pdf, HERE / "svg_image_from_bytesio.pdf", tmp_path)


def test_raster_image_from_file_object_drawn_twice():
    pdf = fpdf.FPDF()
    pdf.add_page()
    png = HERE / "png_images" / "c636287a4d7cb1a36362f7f236564cef.png"
    with png.open("rb") as image:
        pdf.image(image)
        pdf.image(image)  # the first call closed the file
    assert [info["usages"] for info in pdf.image_cache.images.values()] == [2]


@pytest.mark.parametrize(
    "data, read_size",
    [
        (b"\x89PNG" + bytes(5000), 1024),
        (b" " * 2000 + b"<svg/>", 2006),
        (b"<!--" + b"a" * 2000 + b"--><svg/>", 2013),
    ],
    ids=["raster", "leading-whitespace", "leading-comment"],
)
def test_svg_detection_only_reads_what_it_needs(data, read_size):
    sizes = []

    class Stream(BytesIO):
        def read(self, size=-1):
            chunk = super().read(size)
            sizes.append(len(chunk))
            return chunk

    # pylint: disable=protected-access
    svg = fpdf.image_parsing._read_svg_stream(Stream(data))
    assert (svg is None) == data.startswith(b"\x89PNG")
    assert sum(sizes) == read_size


@pytest.mark.parametrize(
    "stream",
    [StringIO("<svg/>"), SimpleNamespace(read=lambda *_: b"<svg/>")],
    ids=["text", "not-seekable"],
)
def test_svg_detection_ignores_unusable_streams(stream):
    # pylint: disable=protected-access
    assert fpdf.image_parsing._read_svg_stream(stream) is None


def test_svg_image_from_bytes(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.image(
        b'<svg width="180" height="180" xmlns="http://www.w3.org/2000/svg">'
        b'  <rect x="60" y="60" width="60" height="60"/>'
        b"</svg>"
    )
    assert_pdf_equal(pdf, HERE / "svg_image_from_bytesio.pdf", tmp_path)


@pytest.mark.parametrize("as_stream", [False, True])
@pytest.mark.parametrize(
    "prefix",
    [
        b"<svg\n",
        b"<svg\t",
        b"\xef\xbb\xbf<svg ",
        b'<?xml\nversion="1.0"?>\n<svg ',
        b"<!-- Generator: Inkscape -->\n<!-- second comment -->\n<svg ",
        b'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "svg11.dtd">\n<svg ',
        b"<!-- comment -->\n<!DOCTYPE svg>\n<svg ",
    ],
)
def test_svg_image_from_bytes_with_xml_whitespace(tmp_path, as_stream, prefix):
    data = (
        prefix
        + b'width="180" height="180" xmlns="http://www.w3.org/2000/svg">'
        + b'<rect x="60" y="60" width="60" height="60"/></svg>'
    )
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.image(BytesIO(data) if as_stream else data)
    assert_pdf_equal(pdf, HERE / "svg_image_from_bytesio.pdf", tmp_path)


@pytest.mark.parametrize("as_path", [False, True])
def test_svg_image_with_uppercase_extension(tmp_path, as_path):
    svg_path = tmp_path / "SQUARE.SVG"
    svg_path.write_bytes(
        b'<svg width="180" height="180" xmlns="http://www.w3.org/2000/svg">'
        b'  <rect x="60" y="60" width="60" height="60"/>'
        b"</svg>"
    )
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.image(svg_path if as_path else str(svg_path))
    assert_pdf_equal(pdf, HERE / "svg_image_from_bytesio.pdf", tmp_path)


def test_svg_image_from_url_with_query_string(tmp_path, monkeypatch):
    svg = (
        b'<svg width="180" height="180" xmlns="http://www.w3.org/2000/svg">'
        b'  <rect x="60" y="60" width="60" height="60"/>'
        b"</svg>"
    )
    monkeypatch.setattr(
        "fpdf.image_parsing.load_image", lambda *args, **kwargs: BytesIO(svg)
    )
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.image("https://example.com/square.svg?branch=main")
    assert_pdf_equal(pdf, HERE / "svg_image_from_bytesio.pdf", tmp_path)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/badge.svg?format=png",
        "https://example.com/icon.png?source=LOGO.SVG",
        "https://example.com/icon.png?source=logo.svg",
        "https://example.com/icon.svg?format=png&source=LOGO.SVG",
    ],
)
def test_raster_image_from_url_mentioning_svg(monkeypatch, url):
    loaded = []
    png = (HERE / "png_images/6c853ed9dacd5716bc54eb59cec30889.png").read_bytes()

    def load_image(filename, **_):
        loaded.append(filename)
        return BytesIO(png)

    monkeypatch.setattr("fpdf.image_parsing.load_image", load_image)
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.image(url)
    pdf.image(url)
    assert loaded == [url]
    assert [info["usages"] for info in pdf.image_cache.images.values()] == [2]


def test_svg_image_from_url_ending_in_svg_in_its_query_string(tmp_path, monkeypatch):
    svg = (
        b'<svg width="180" height="180" xmlns="http://www.w3.org/2000/svg">'
        b'  <rect x="60" y="60" width="60" height="60"/>'
        b"</svg>"
    )
    monkeypatch.setattr(
        "fpdf.image_parsing.load_image", lambda *args, **kwargs: BytesIO(svg)
    )
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.image("https://example.com/render?file=square.svg")
    assert_pdf_equal(pdf, HERE / "svg_image_from_bytesio.pdf", tmp_path)


def test_svg_image_billion_laughs():
    "cf. https://docs.python.org/3/library/xml.html#xml-security"
    # Potential expansion: 30 MB, bounded even on an unprotected runtime.
    declarations = ['<!ENTITY e0 "lol">']
    for level in range(1, 8):
        references = f"&e{level - 1};" * 10
        declarations.append(f'<!ENTITY e{level} "{references}">')
    svg = (
        '<?xml version="1.0"?>'
        f'<!DOCTYPE svg [{"".join(declarations)}]>'
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
        '<desc>&e7;</desc><rect width="10" height="10"/></svg>'
    ).encode("utf-8")
    pdf = fpdf.FPDF()
    pdf.add_page()
    with pytest.raises(ParseError) as exc:
        pdf.image(BytesIO(svg))
    # Expat populates these module attributes dynamically.
    # pylint: disable-next=no-member
    assert exc.value.code == errors.codes[errors.XML_ERROR_AMPLIFICATION_LIMIT_BREACH]


def test_svg_image_quadratic_entity_expansion():
    # Repeat one large entity without nesting: potential expansion is 32 MiB.
    entity = "x" * 4096
    references = "&large;" * 8192
    svg = (
        '<?xml version="1.0"?>'
        f'<!DOCTYPE svg [<!ENTITY large "{entity}">]>'
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
        f"<desc>{references}</desc>"
        '<rect width="10" height="10"/>'
        "</svg>"
    ).encode("utf-8")

    pdf = fpdf.FPDF()
    pdf.add_page()

    with pytest.raises(ParseError) as exc:
        pdf.image(BytesIO(svg))

    # Expat populates these module attributes dynamically.
    # pylint: disable-next=no-member
    assert exc.value.code == errors.codes[errors.XML_ERROR_AMPLIFICATION_LIMIT_BREACH]


@pytest.mark.parametrize("resource", ["file", "http"])
def test_svg_image_external_entity(tmp_path, resource):
    sentinel = tmp_path / "entity.txt"
    sentinel.write_text("EXTERNAL_ENTITY_SENTINEL", encoding="utf-8")
    uri = sentinel.as_uri() if resource == "file" else "http://127.0.0.1:9/entity.txt"
    svg = (
        '<?xml version="1.0"?>'
        f'<!DOCTYPE svg [<!ENTITY external SYSTEM "{uri}">]>'
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
        '<desc>&external;</desc><rect width="10" height="10"/></svg>'
    ).encode("utf-8")
    pdf = fpdf.FPDF()
    pdf.add_page()
    with pytest.raises(ParseError) as exc:
        pdf.image(BytesIO(svg))
    # Expat populates these module attributes dynamically.
    # pylint: disable-next=no-member
    assert exc.value.code == errors.codes[errors.XML_ERROR_UNDEFINED_ENTITY]


def test_svg_image_bounded_internal_entity():
    svg = (
        '<?xml version="1.0"?>'
        '<!DOCTYPE svg [<!ENTITY size "10">]>'
        '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
        '<rect width="&size;" height="&size;"/></svg>'
    ).encode("utf-8")
    pdf = fpdf.FPDF()
    pdf.add_page()
    image = pdf.image(BytesIO(svg))
    assert image.rendered_width == 10 / pdf.k
    assert image.rendered_height == 10 / pdf.k


@pytest.mark.parametrize(
    "size, expected",
    [
        ({"w": 50}, (50, 25)),
        ({"h": 50}, (100, 50)),
        ({"w": 50, "h": 50, "keep_aspect_ratio": True}, (50, 25)),
    ],
)
@pytest.mark.parametrize(
    "attributes",
    [
        "",
        'width="100%" height="100%"',
        'width="100%" height="80"',
        'width="80" height="100%"',
        'width="100%"',
        'width="80"',
        'height="80"',
    ],
)
def test_svg_image_proportions_from_viewbox(attributes, size, expected):
    "Without both an absolute width and height, the viewBox gives the proportions"
    pdf = fpdf.FPDF()
    pdf.add_page()
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" {attributes} viewBox="0 0 200 100">'
        '<rect width="200" height="100"/></svg>'
    )
    img = pdf.image(svg.encode(), **size)
    assert (img.rendered_width, img.rendered_height) == pytest.approx(expected)


@pytest.mark.parametrize(
    "attributes",
    [
        'width="80" height="80" viewBox="0 0 200 100"',
        'width="100%" height="100%"',
    ],
)
@pytest.mark.parametrize("size", [{"w": 50}, {"h": 50}])
def test_svg_image_proportions_from_width_and_height(attributes, size):
    "Two absolute dimensions win over the viewBox, and percentages are used without one"
    pdf = fpdf.FPDF()
    pdf.add_page()
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" {attributes}>'
        '<rect width="50" height="50"/></svg>'
    )
    img = pdf.image(svg.encode(), **size)
    assert (img.rendered_width, img.rendered_height) == pytest.approx((50, 50))


@pytest.mark.parametrize("viewbox", ["0 0 0 100", "0 0 100 0"])
@pytest.mark.parametrize("attributes", ['width="80"', 'height="80"'])
@pytest.mark.parametrize("size, expected", [({"w": 50}, (50, 0)), ({"h": 50}, (0, 50))])
def test_svg_image_with_zero_size_viewbox_and_width_or_height(
    viewbox, attributes, size, expected
):
    "A viewBox with a zero side disables the rendering: the other dimension is 0"
    pdf = fpdf.FPDF()
    pdf.add_page()
    y = pdf.y
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" {attributes} viewBox="{viewbox}">'
        '<rect width="50" height="50"/></svg>'
    )
    img = pdf.image(svg.encode(), **size)
    assert (img.rendered_width, img.rendered_height) == expected
    assert pdf.y == y + expected[1]


@pytest.mark.parametrize(
    "size, expected", [({"w": 50}, (50, 25)), ({"h": 50}, (100, 50))]
)
@pytest.mark.parametrize(
    "attributes",
    [
        'width="1e308"',
        'height="1e308"',
        'width="1e308" height="100%"',
        'width="100%" height="5e307"',
    ],
)
def test_svg_image_proportions_with_huge_width_or_height(attributes, size, expected):
    "The ratio is computed first, so that no intermediate result is infinite"
    pdf = fpdf.FPDF()
    pdf.add_page()
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" {attributes} viewBox="0 0 200 100">'
        '<rect width="200" height="100"/></svg>'
    )
    img = pdf.image(svg.encode(), **size)
    assert (img.rendered_width, img.rendered_height) == pytest.approx(expected)


def test_svg_image_fit_rect(tmp_path):
    """
    Scale the image to fill the rectangle, keeping its aspect ratio,
    and ensure it does overflow the rectangle width or height in the process.
    """
    pdf = fpdf.FPDF()
    pdf.add_page()
    test_file = SVG_SRCDIR / "SVG_logo.svg"

    rect1 = 30, 30, 60, 100
    pdf.rect(*rect1)
    pdf.image(test_file, *rect1, keep_aspect_ratio=True)

    rect2 = 100, 30, 100, 60
    pdf.rect(*rect2)
    pdf.image(test_file, *rect2, keep_aspect_ratio=True)

    assert_pdf_equal(pdf, HERE / "svg_image_fit_rect.pdf", tmp_path)


IMG_DESCRIPTION = "The Mighty SVG Logo"


def test_svg_image_alt_text_title(tmp_path):
    test_file = SVG_SRCDIR / "SVG_logo.svg"
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.image(test_file, alt_text=IMG_DESCRIPTION, w=50, h=50)
    pdf.image(test_file, title=IMG_DESCRIPTION, w=50, h=50)
    pdf.image(test_file, alt_text=IMG_DESCRIPTION, title=IMG_DESCRIPTION, w=50, h=50)
    assert_pdf_equal(pdf, HERE / "svg_image_alt_text_title.pdf", tmp_path)


def test_svg_image_alt_text_two_pages(tmp_path):
    test_file = SVG_SRCDIR / "SVG_logo.svg"
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.image(test_file, alt_text=IMG_DESCRIPTION, w=50, h=50)
    pdf.add_page()
    pdf.image(test_file, alt_text=IMG_DESCRIPTION, w=50, h=50)
    assert_pdf_equal(pdf, HERE / "svg_image_alt_text_two_pages.pdf", tmp_path)
