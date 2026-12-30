from pathlib import Path

from fpdf import FPDF
from test.conftest import assert_pdf_equal

import pytest

HERE = Path(__file__).resolve().parent


def test_hyperlinks(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=24)

    pdf.y = 50
    pdf.cell(
        text="Link from FPDF.cell()",
        center=True,
        link="https://github.com/py-pdf/fpdf2",
    )

    pdf.set_xy(60, 100)
    pdf.write_html('<a href="https://py-pdf.github.io/fpdf2/">Link defined as HTML</a>')

    text = "Link set over an arbitrary area with FPDF.link()"
    x, y = 20, 150
    pdf.text(x=x, y=y, text=text)
    width = pdf.get_string_width(text)
    pdf.link(
        x=x,
        y=y - pdf.font_size,
        w=width,
        h=pdf.font_size,
        link="https://github.com/py-pdf/fpdf2/discussions",
    )

    assert_pdf_equal(pdf, HERE / "hyperlinks.pdf", tmp_path)


def test_link_alt_text(tmp_path):
    """
    It can be tested that the reference file for this test
    has the link description read out loud by the NVDA screen reader
    when opened with Adobe Acrobat Reader.
    """
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=24)
    text = "py-pdf/fpdf2"
    pdf.text(x=80, y=150, text=text)
    width = pdf.get_string_width(text)
    line_height = 10
    pdf.link(
        x=80,
        y=150 - line_height,
        w=width,
        h=line_height,
        link="https://github.com/py-pdf/fpdf2",
        alt_text="GitHub repository of the fpdf2 library",
    )
    assert_pdf_equal(pdf, HERE / "link_alt_text.pdf", tmp_path)


def test_link_with_zoom_and_shift(tmp_path):
    pdf = FPDF()
    pdf.set_font("helvetica", size=24)
    pdf.add_page()
    link = pdf.add_link()
    pdf.set_link(link, page=2, x=pdf.epw / 4, y=pdf.epw / 3, zoom=4)
    pdf.set_xy(30, 50)
    pdf.cell(
        w=140,
        h=10,
        text="Link to 2nd page zoomed & shifted",
        border=1,
        align="C",
        link=link,
    )
    pdf.add_page()
    pdf.multi_cell(
        pdf.epw,
        text="Lorem ipsum dolor sit amet, consectetur adipiscing elit,"
        " sed do eiusmod tempor incididunt ut labore et dolore magna aliqua."
        " Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat."
        " Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla pariatur."
        " Excepteur sint occaecat cupidatat non proident, sunt in culpa qui officia deserunt mollit anim id est laborum.",
    )
    # Drawing Adobe Reader viewport after clicking on the link,
    # with the right panel open. The initial zoom level does not matter.
    pdf.set_draw_color(r=255, g=0, b=0)
    pdf.rect(x=pdf.epw / 4, y=pdf.epw / 3, w=53.5, h=31)
    assert_pdf_equal(pdf, HERE / "link_with_zoom_and_shift.pdf", tmp_path)


@pytest.mark.parametrize("zoom", ["1.5", "invalid", float("nan"), float("inf"), True])
def test_link_rejects_invalid_zoom(zoom):
    pdf = FPDF()
    pdf.add_page()
    link = pdf.add_link(x=10, y=20, zoom=1.5)
    destination = pdf.links[link]
    original = destination.replace()

    with pytest.raises(ValueError, match="zoom must be a finite number"):
        pdf.add_link(zoom=zoom, name="new")
    with pytest.raises(ValueError, match="zoom must be a finite number"):
        pdf.set_link(name="named", zoom=zoom)
    with pytest.raises(ValueError, match="zoom must be a finite number"):
        pdf.set_link(link, page=2, x=30, y=40, zoom=zoom)

    assert pdf.links == {link: original}
    assert pdf.links[link] is destination
    assert not pdf.named_destinations


@pytest.mark.parametrize(
    "x,y",
    [(float("nan"), 20), (float("inf"), 20), (10, float("nan")), (10, float("-inf"))],
)
def test_link_rejects_non_finite_coordinates(x, y):
    pdf = FPDF()
    pdf.add_page()
    link = pdf.add_link(x=10, y=20, zoom=1.5)
    destination = pdf.links[link]
    original = destination.replace()

    with pytest.raises(ValueError, match="must be a finite number"):
        pdf.add_link(x=x, y=y, name="new")
    with pytest.raises(ValueError, match="must be a finite number"):
        pdf.set_link(name="named", x=x, y=y)
    with pytest.raises(ValueError, match="must be a finite number"):
        pdf.set_link(link, page=2, x=x, y=y, zoom=2)

    assert pdf.links == {link: original}
    assert pdf.links[link] is destination
    assert not pdf.named_destinations


def test_link_border(tmp_path):
    "Acrobat renders this border it but not Sumatra"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=24)

    text = "https://github.com/py-pdf/fpdf2"
    height = 10
    x, y = 50, 150

    pdf.text(x=x, y=y, text=text)
    pdf.link(
        x=x,
        y=y - height,
        w=pdf.get_string_width(text),
        h=height,
        link="https://github.com/py-pdf/fpdf2",
        border_width=4,
    )

    assert_pdf_equal(pdf, HERE / "link_border.pdf", tmp_path)


def test_inserting_same_page_link_twice(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.link(
        x=pdf.l_margin,
        y=pdf.t_margin,
        w=pdf.epw,
        h=pdf.eph,
        link=pdf.add_link(page=2),
    )
    pdf.add_page()
    pdf.link(
        x=pdf.l_margin,
        y=pdf.t_margin,
        w=pdf.epw,
        h=pdf.eph,
        link=pdf.add_link(page=2),
    )
    assert_pdf_equal(pdf, HERE / "inserting_same_page_link_twice.pdf", tmp_path)


def test_inserting_link_to_non_existing_page():
    pdf = FPDF()
    pdf.add_page()
    pdf.link(
        x=pdf.l_margin,
        y=pdf.t_margin,
        w=pdf.epw,
        h=pdf.eph,
        link=pdf.add_link(page=2),
    )
    with pytest.raises(ValueError):
        pdf.output()


def test_inserting_link_with_an_invalid_index():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=12)
    with pytest.raises(ValueError) as error:
        pdf.cell(text="Page 1", link=999)
    assert str(error.value) == (
        "Link with an invalid index: 999 (doc #links=0)"
        " - internal links must be created with add_link()"
    )


@pytest.mark.parametrize("page", [-2, -5])
def test_link_to_negative_page(page):
    """A negative page other than -1 (the current page) raises, for every way of setting a link destination."""
    pdf = FPDF()
    for _ in range(3):
        pdf.add_page()
    link = pdf.add_link()
    for set_destination in (
        lambda: pdf.add_link(page=page),
        lambda: pdf.set_link(link, page=page),
        lambda: pdf.set_link(name="target", page=page),
    ):
        with pytest.raises(ValueError, match=f"Invalid page number for a link: {page}"):
            set_destination()
    assert pdf.links[link].page_number == 3
    assert "target" not in pdf.named_destinations


def test_inserting_link_with_no_page_number():
    pdf = FPDF()
    link = pdf.add_link()
    pdf.add_page()
    pdf.set_font("helvetica", size=12)
    with pytest.raises(ValueError):
        pdf.cell(text="Page 1", link=link)


def test_later_call_to_set_link(tmp_path):  # v2.6.1 bug spotted in discussion 729
    pdf = FPDF()
    pdf.set_font("helvetica")

    pdf.add_page()  # page 1
    link_to_section1 = pdf.add_link()
    pdf.cell(text="Section 1", link=link_to_section1)

    pdf.add_page()  # page 2
    pdf.set_link(link_to_section1, page=pdf.page)
    pdf.cell(text="Section 1: Bla bla bla")

    assert_pdf_equal(pdf, HERE / "later_call_to_set_link.pdf", tmp_path)


def test_link_to_other_document(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=24)

    pdf.set_xy(80, 50)
    pdf.cell(
        text="Link defined with FPDF.cell",
        border=1,
        align="C",
        link="links.pdf",
    )

    pdf.set_y(100)
    pdf.multi_cell(
        w=pdf.epw,
        text="Link defined with FPDF.multi_cell",
        border=1,
        align="C",
        link="links.pdf",
    )

    pdf.set_y(150)
    pdf.multi_cell(
        w=pdf.epw,
        text="Link defined with FPDF.multi_cell and markdown=True: [links.pdf](links.pdf)",
        border=1,
        align="C",
        markdown=True,
    )

    pdf.set_xy(60, 200)
    pdf.write_html('<a href="links.pdf">Link defined with FPDF.write_html</a>')

    text = "Link defined with FPDF.link"
    pdf.text(x=80, y=250, text=text)
    width = pdf.get_string_width(text)
    pdf.link(
        x=80,
        y=250 - pdf.font_size,
        w=width,
        h=pdf.h - 250,
        link="links.pdf",
    )

    assert_pdf_equal(pdf, HERE / "link_to_other_document.pdf", tmp_path)


def test_internal_links(tmp_path):
    pdf = FPDF()
    pdf.set_font("helvetica", size=24)

    pdf.add_page()
    pdf.y = 100
    pdf.cell(text="Page 1", center=True)

    pdf.add_page()

    pdf.set_xy(80, 50)
    pdf.cell(
        text="Link defined with FPDF.cell",
        border=1,
        align="C",
        link=pdf.add_link(page=1),
    )

    pdf.set_y(100)
    pdf.multi_cell(
        w=pdf.epw,
        text="Link defined with FPDF.multi_cell",
        border=1,
        align="C",
        link=pdf.add_link(page=1),
    )

    pdf.set_y(150)
    pdf.multi_cell(
        w=pdf.epw,
        text="Link defined with FPDF.multi_cell and markdown=True: [page 1](1)",
        border=1,
        align="C",
        markdown=True,
    )

    pdf.set_xy(60, 200)
    pdf.write_html('<a href="1">Link defined with FPDF.write_html</a>')

    text = "Link defined with FPDF.link"
    pdf.text(x=80, y=250, text=text)
    width = pdf.get_string_width(text)
    pdf.link(
        x=80,
        y=250 - pdf.font_size,
        w=width,
        h=pdf.h - 250,
        link=pdf.add_link(page=1),
    )

    assert_pdf_equal(pdf, HERE / "internal_links.pdf", tmp_path)


def _links_right_edges(pdf):
    "Right edge of each link of the 1st page, in points"
    return [float(annot.rect.strip("[]").split()[2]) for annot in pdf.pages[1].annots]


@pytest.mark.parametrize("font", ("core", "ttf", "ttf with text shaping"))
@pytest.mark.parametrize("font_stretching", (100, 80))
def test_link_covers_the_whole_width_of_justified_lines(font, font_stretching):
    pdf = FPDF()
    pdf.add_page()
    if font == "core":
        pdf.set_font("Helvetica", size=12)
    else:
        pdf.add_font(fname=HERE / "fonts" / "DejaVuSans.ttf")
        pdf.set_font("DejaVuSans", size=12)
        pdf.set_text_shaping(font == "ttf with text shaping")
    pdf.set_stretching(font_stretching)
    pdf.multi_cell(
        w=80,
        text="Read the terms of sale online before you sign this quote, then send it back",
        link="https://github.com/py-pdf/fpdf2",
    )
    *justified_lines, last_line = _links_right_edges(pdf)
    text_right_edge = (pdf.l_margin + 80 - pdf.c_margin) * pdf.k
    assert justified_lines
    assert justified_lines == pytest.approx(
        [text_right_edge] * len(justified_lines), abs=0.02
    )
    # The last line is not justified, its link ends with its text:
    assert last_line < text_right_edge - 1


def test_link_covers_the_whole_width_of_justified_lines_in_a_table():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pdf.table(first_row_as_headings=False, width=80, align="LEFT") as table:
        table.row().cell(
            "Read the terms of sale online before you sign this quote, then send it back",
            link="https://github.com/py-pdf/fpdf2",
        )
    *justified_lines, _ = _links_right_edges(pdf)
    text_right_edge = (pdf.l_margin + 80 - pdf.c_margin) * pdf.k
    assert justified_lines
    assert justified_lines == pytest.approx(
        [text_right_edge] * len(justified_lines), abs=0.02
    )
