from pathlib import Path
import re

import pytest
from fpdf import FPDF, FPDFException
from test.conftest import assert_pdf_equal, LOREM_IPSUM

HERE = Path(__file__).resolve().parent
FONTS_DIR = HERE.parent / "fonts"
PNG_DIR = HERE.parent / "image/png_images"
SVG_DIR = HERE.parent / "svg/svg_sources"


@pytest.mark.parametrize("bullet", ["", "*"])
@pytest.mark.parametrize("top_margin", [0, 10])
def test_paragraph_top_margin_with_bullet(monkeypatch, bullet, top_margin):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    positions = {}
    render = pdf._render_styled_text_line  # pylint: disable=protected-access

    def record(line, *args, **kwargs):
        text = "".join(fragment.string for fragment in line.fragments)
        positions[text] = pdf.y
        return render(line, *args, **kwargs)

    monkeypatch.setattr(pdf, "_render_styled_text_line", record)
    with pdf.text_columns() as cols:
        with cols.paragraph(top_margin=10, bullet_string=bullet) as paragraph:
            paragraph.write("First")
        with cols.paragraph(top_margin=top_margin, bullet_string=bullet) as paragraph:
            paragraph.write("Second")
    assert positions["First"] == pytest.approx(pdf.t_margin)
    assert positions["Second"] == pytest.approx(
        pdf.t_margin + pdf.font_size + top_margin
    )


@pytest.mark.parametrize("align", ["L", "C", "R", "J"])
@pytest.mark.parametrize("bullet", ["", "*"])
def test_paragraph_indent_preserves_right_boundary(monkeypatch, align, bullet):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    lines = []
    render = pdf._render_styled_text_line  # pylint: disable=protected-access

    def record(line, *args, **kwargs):
        lines.append((pdf.x, line))
        return render(line, *args, **kwargs)

    monkeypatch.setattr(pdf, "_render_styled_text_line", record)
    with pdf.text_columns(text_align=align, ncols=2) as cols:
        with cols.paragraph(
            indent=10, first_line_indent=5, bullet_string=bullet
        ) as paragraph:
            paragraph.write(LOREM_IPSUM[:300])
    right = pdf.l_margin + (pdf.epw - 10) / 2
    for x, line in lines:
        assert x + line.max_width == pytest.approx(right)
        assert line.text_width <= line.max_width - 2 * pdf.c_margin


def test_bullet_top_margin_after_page_break(monkeypatch):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.set_y(pdf.h - pdf.b_margin - 2)
    positions = []
    render = pdf._render_styled_text_line  # pylint: disable=protected-access

    def record(line, *args, **kwargs):
        positions.append((pdf.page, pdf.y))
        return render(line, *args, **kwargs)

    monkeypatch.setattr(pdf, "_render_styled_text_line", record)
    with pdf.text_columns() as cols:
        with cols.paragraph(top_margin=10, indent=10, bullet_string="*") as paragraph:
            paragraph.write("Next page")
    assert positions == [(2, pdf.t_margin), (2, pdf.t_margin)]


def test_tcols_align(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    col = pdf.text_columns()
    with col:
        col.write(text=LOREM_IPSUM[:100])
        pdf.set_font("Times", size=12)
        col.write(text=LOREM_IPSUM[100:200])
        pdf.set_font("Courier", size=12)
        col.write(text=LOREM_IPSUM[200:300])
    pdf.set_font("Helvetica", style="I", size=12)
    with col:
        with col.paragraph(text_align="J", top_margin=pdf.font_size * 2) as par:
            par.write(text=LOREM_IPSUM[:100])
            pdf.set_font("Times", style="I", size=12)
            par.write(text=LOREM_IPSUM[100:200])
            pdf.set_font("Courier", style="I", size=12)
            par.write(text=LOREM_IPSUM[200:300])
    pdf.set_font("Helvetica", style="B", size=12)
    with col:
        with col.paragraph(text_align="R", top_margin=pdf.font_size * 2) as par:
            par.write(text=LOREM_IPSUM[:100])
            pdf.set_font("Times", style="B", size=12)
            par.write(text=LOREM_IPSUM[100:200])
            pdf.set_font("Courier", style="B", size=12)
            par.write(text=LOREM_IPSUM[200:300])
    pdf.set_font("Helvetica", style="BI", size=12)
    with col:
        with col.paragraph(text_align="C", top_margin=pdf.font_size * 2) as par:
            par.write(text=LOREM_IPSUM[:100])
            pdf.set_font("Times", style="BI", size=12)
            par.write(text=LOREM_IPSUM[100:200])
            pdf.set_font("Courier", style="BI", size=12)
            par.write(text=LOREM_IPSUM[200:300])
    assert_pdf_equal(pdf, HERE / "tcols_align.pdf", tmp_path)


def test_tcols_3cols(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.t_margin = 50
    pdf.set_auto_page_break(True, 100)
    pdf.set_font("Helvetica", size=6)
    cols = pdf.text_columns(
        text=LOREM_IPSUM,
        text_align="J",
        img=SVG_DIR / "SVG_logo.svg",
        img_fill_width=True,
        ncols=3,
        gutter=5,
    )
    with cols:
        pdf.set_font("Times", size=8)
        cols.write(text=LOREM_IPSUM)
        pdf.set_font("Courier", size=10)
        cols.write(text=LOREM_IPSUM)
        pdf.set_font("Helvetica", size=12)
        cols.write(text=LOREM_IPSUM)
        pdf.set_font("Times", size=14)
        cols.write(text=LOREM_IPSUM)
        pdf.set_font("Courier", size=16)
        cols.write(text=LOREM_IPSUM)
    assert_pdf_equal(pdf, HERE / "tcols_3cols.pdf", tmp_path)


def test_tcols_balance(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(True, 100)
    pdf.set_font("Helvetica", size=6)
    cols_2 = pdf.text_columns(text_align="J", ncols=2, gutter=10, balance=True)
    cols_3 = pdf.text_columns(text_align="J", ncols=3, gutter=5, balance=True)
    with cols_2:
        pdf.set_font("Times", size=8)
        cols_2.write(text=LOREM_IPSUM[:300])
    with cols_3:
        pdf.set_font("Courier", size=10)
        cols_3.write(text=LOREM_IPSUM[300:600])
    with cols_2:
        pdf.set_font("Helvetica", size=12)
        cols_2.write(text=LOREM_IPSUM[600:900])
    with cols_3:
        pdf.set_font("Times", size=14)
        cols_3.write(text=LOREM_IPSUM[:300])
    assert_pdf_equal(pdf, HERE / "tcols_balance.pdf", tmp_path)


def test_tcols_charwrap(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("courier", size=16)
    col = pdf.text_columns(l_margin=50, r_margin=50)
    # wrapmode on paragraph
    with col.paragraph(wrapmode="CHAR", bottom_margin=pdf.font_size) as par:
        par.write(text=LOREM_IPSUM[:500])
    col.render()
    # wrapmode on column
    with pdf.text_columns(
        l_margin=50,
        r_margin=50,
        wrapmode="CHAR",
    ) as col:
        with col.paragraph() as par:
            par.write(text=LOREM_IPSUM[500:1000])
    assert_pdf_equal(pdf, HERE / "tcols_charwrap.pdf", tmp_path)


def test_tcols_images(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    cols = pdf.text_columns(ncols=3, text_align="J")
    left, right = cols.current_x_extents(pdf.y, 0)
    pdf.line(left, pdf.t_margin, left, pdf.h - pdf.b_margin)
    pdf.line(right, pdf.t_margin, right, pdf.h - pdf.b_margin)
    with cols:
        cols.write(text="Images at Native Size\n(Raster 72 dpi, SVG 90 dpi)\n\n")
        cols.write(text=LOREM_IPSUM[:100])
        cols.image(PNG_DIR / "ac6343a98f8edabfcc6e536dd75aacb0.png")
        cols.write(text=LOREM_IPSUM[100:200])
        cols.image(SVG_DIR / "SVG_logo.svg")
        cols.write(text=LOREM_IPSUM[200:300])

        cols.new_column()
        cols.write(text="Images at Full Column Width\n\n")
        cols.write(text=LOREM_IPSUM[:100])
        cols.image(
            PNG_DIR / "ac6343a98f8edabfcc6e536dd75aacb0.png",
            fill_width=True,
        )
        cols.write(text=LOREM_IPSUM[100:200])
        cols.image(SVG_DIR / "SVG_logo.svg", fill_width=True)
        cols.write(text=LOREM_IPSUM[200:300])

        cols.new_column()
        cols.write(text="Images Aligned Right and Center\n\n")
        cols.write(text=LOREM_IPSUM[:100])
        cols.image(
            PNG_DIR / "ac6343a98f8edabfcc6e536dd75aacb0.png",
            align="RIGHT",
        )
        cols.write(text=LOREM_IPSUM[100:200])
        cols.image(SVG_DIR / "SVG_logo.svg", align="CENTER")
        cols.write(text=LOREM_IPSUM[200:300])

        cols.new_column()
        cols.write(text="Images at Size 50x20\ntop/bottom margin\n\n")
        cols.write(text=LOREM_IPSUM[:100])
        cols.image(
            PNG_DIR / "ac6343a98f8edabfcc6e536dd75aacb0.png",
            width=50,
            height=20,
            top_margin=10,
        )
        cols.write(text=LOREM_IPSUM[100:200])
        cols.image(
            SVG_DIR / "SVG_logo.svg",
            width=50,
            height=20,
            bottom_margin=10,
        )
        cols.write(text=LOREM_IPSUM[200:300])

        cols.new_column()
        cols.write(text="Images at Size 50x20 and keep_aspect_ratio=True\n\n")
        cols.write(text=LOREM_IPSUM[:100])
        cols.image(
            PNG_DIR / "ac6343a98f8edabfcc6e536dd75aacb0.png",
            width=50,
            height=20,
            keep_aspect_ratio=True,
        )
        cols.write(text=LOREM_IPSUM[100:200])
        cols.image(
            SVG_DIR / "SVG_logo.svg",
            width=50,
            height=20,
            keep_aspect_ratio=True,
        )
        cols.write(text=LOREM_IPSUM[200:300])

        cols.new_column()
        cols.write(text="Images at Size 20x50 and keep_aspect_ratio=True\n\n")
        cols.write(text=LOREM_IPSUM[:100])
        cols.image(
            PNG_DIR / "ac6343a98f8edabfcc6e536dd75aacb0.png",
            width=20,
            height=50,
            keep_aspect_ratio=True,
        )
        cols.write(text=LOREM_IPSUM[100:200])
        cols.image(
            SVG_DIR / "SVG_logo.svg",
            width=20,
            height=50,
            keep_aspect_ratio=True,
        )
        cols.write(text=LOREM_IPSUM[200:300])

        cols.new_column()
        cols.write(text="Column break by image\n\n")
        cols.write(text=LOREM_IPSUM[:100])
        cols.image(
            PNG_DIR / "ac6343a98f8edabfcc6e536dd75aacb0.png",
            fill_width=True,
        )
        cols.write(text=LOREM_IPSUM[100:200])
        cols.image(SVG_DIR / "SVG_logo.svg", fill_width=True)
        cols.write(text=LOREM_IPSUM[200:300])
        cols.image(
            PNG_DIR / "ac6343a98f8edabfcc6e536dd75aacb0.png",
            fill_width=True,
        )
        cols.image(SVG_DIR / "SVG_logo.svg", fill_width=True)

    assert_pdf_equal(pdf, HERE / "tcols_images.pdf", tmp_path)


@pytest.mark.parametrize(
    "image_path",
    [
        PNG_DIR / "ac6343a98f8edabfcc6e536dd75aacb0.png",
        SVG_DIR / "SVG_logo.svg",
    ],
)
def test_tcols_image_with_only_one_dimension(image_path):
    "The other dimension is computed from the image ratio, as FPDF.image() does"

    def column_image(**kwargs):
        pdf = FPDF()
        pdf.add_page()
        with pdf.text_columns(ncols=2) as cols:
            cols.image(image_path, **kwargs)
        return pdf.pages[1].contents

    def page_image(**kwargs):
        pdf = FPDF()
        pdf.add_page()
        pdf.image(image_path, **kwargs)
        return pdf.pages[1].contents

    assert column_image(width=40) == page_image(w=40)
    assert column_image(height=20) == page_image(h=20)
    # An image wider than the column is reduced proportionally:
    assert column_image(height=200) == column_image(fill_width=True)


@pytest.mark.parametrize(
    "kwargs", [{}, {"width": 40}, {"height": 20}, {"fill_width": True}]
)
@pytest.mark.parametrize("attributes", ["", 'width="10"', 'height="10"'])
def test_tcols_svg_without_aspect_ratio(tmp_path, attributes, kwargs):
    svg_path = tmp_path / "no_ratio.svg"
    svg_path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" {attributes}>'
        '<rect width="5" height="5"/></svg>',
        encoding="utf-8",
    )
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(ValueError, match="aspect ratio of .* cannot be determined"):
        with pdf.text_columns() as cols:
            cols.image(svg_path, **kwargs)


@pytest.mark.parametrize("kwargs", [{"width": 40}, {"fill_width": True}])
def test_tcols_svg_without_aspect_ratio_but_both_dimensions(tmp_path, kwargs):
    svg_path = tmp_path / "no_ratio.svg"
    svg_path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><rect width="5" height="5"/></svg>',
        encoding="utf-8",
    )
    pdf = FPDF()
    pdf.add_page()
    y = pdf.y
    with pdf.text_columns() as cols:
        cols.image(svg_path, height=20, **kwargs)
    assert pdf.y == pytest.approx(y + 20)


@pytest.mark.parametrize("kwargs", [{"width": 40}, {"height": 20}])
def test_tcols_svg_sized_in_percentages(kwargs):
    "The other dimension is computed from the viewBox"
    svg = (
        b'<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" '
        b'viewBox="0 0 200 100"><rect width="200" height="100"/></svg>'
    )
    pdf = FPDF()
    pdf.add_page()
    with pdf.text_columns() as cols:
        cols.image(svg, **kwargs)
    expected = FPDF()
    expected.add_page()
    expected.image(svg, w=40, h=20)
    assert pdf.pages[1].contents == expected.pages[1].contents


def test_tcols_no_font():
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(FPDFException) as error:
        col = pdf.text_columns()
        col.write("something")
    expected_msg = "No font set, you need to call set_font() beforehand"
    assert str(error.value) == expected_msg
    with pytest.raises(FPDFException) as error:
        col.ln()
    expected_msg = "No font set, you need to call set_font() beforehand"
    assert str(error.value) == expected_msg


def test_tcols_bad_uses():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("courier", size=16)
    col = pdf.text_columns()
    # recursive text region context
    with col:
        col.write("something")
        with pytest.raises(FPDFException) as error:
            with col:
                pass
    expected_msg = "Unable to enter the same TextColumns context recursively."
    assert str(error.value) == expected_msg
    # recursive use of paragraph context
    with col.paragraph() as par:
        par.write("something")
        with pytest.raises(FPDFException) as error:
            col.paragraph()
    expected_msg = "Unable to nest paragraphs."
    assert str(error.value) == expected_msg
    # writing to column while we have an explicit paragraph active
    with col.paragraph() as par:
        par.write("something")
        with pytest.raises(FPDFException) as error:
            col.write("else")
    expected_msg = "Conflicts with active paragraph. Either close the current paragraph or write your text inside it."
    assert str(error.value) == expected_msg
    # ending a non-existent paragraph
    with pytest.raises(FPDFException) as error:
        col.end_paragraph()
    expected_msg = "No active paragraph to end."
    assert str(error.value) == expected_msg
    # column with negative width
    with pytest.raises(FPDFException) as error:
        col = pdf.text_columns(l_margin=150, r_margin=150)
    expected_msg = (
        "TextColumns(): Right limit (60.00155555555551) lower than left limit (150)."
    )
    assert str(error.value) == expected_msg
    # invalid alignment values
    with pytest.raises(ValueError) as error:
        col = pdf.text_columns(text_align="X_CENTER")
    expected_msg = (
        "Text_align must be 'LEFT', 'CENTER', 'RIGHT', or 'JUSTIFY', not 'X_CENTER'."
    )
    assert str(error.value) == expected_msg
    with pytest.raises(ValueError) as error:
        with pdf.text_columns() as col:
            par = col.paragraph(text_align="X_CENTER")
    assert str(error.value) == expected_msg
    with pytest.raises(ValueError) as error:
        with pdf.text_columns() as col:
            col.image(name="foo", align="JUSTIFY")
    expected_msg = "Align must be 'LEFT', 'CENTER', or 'RIGHT', not 'JUSTIFY'."
    assert str(error.value) == expected_msg
    # Wrong call sequence for ImageParagraph.
    with pdf.text_columns() as col:
        col.image(name=PNG_DIR / "ac6343a98f8edabfcc6e536dd75aacb0.png")
        with pytest.raises(RuntimeError) as error:
            col._paragraphs[-1].render(1, 2, 3)  # pylint: disable=protected-access
    expected_msg = "ImageParagraph.build_line() must be called before render()."
    assert str(error.value) == expected_msg


def test_tcols_image_too_high_for_a_page():
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(FPDFException) as error:
        with pdf.text_columns() as cols:
            cols.image(SVG_DIR / "SVG_logo.svg", width=100, height=280)
    expected_msg = "Not enough vertical space on a page to render an image"
    assert str(error.value) == expected_msg
    assert pdf.page == 2


def test_tcols_line_too_high_for_a_page():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pytest.raises(FPDFException) as error:
        with pdf.text_columns(line_height=70) as cols:
            cols.write("Hello")
    expected_msg = "Not enough vertical space on a page to render a line of text"
    assert str(error.value) == expected_msg
    assert pdf.page == 2


def test_tcols_images_that_do_not_fit_below_the_header_of_even_pages():
    class PDF(FPDF):
        def header(self):
            if self.page % 2 == 0:
                self.set_y(100)

    pdf = PDF()
    pdf.add_page()
    with pdf.text_columns() as cols:
        for _ in range(3):
            cols.image(SVG_DIR / "SVG_logo.svg", width=100, height=250)
    assert pdf.page == 5


def test_tcols_image_that_does_not_fit_below_several_headers_in_a_row():
    class PDF(FPDF):
        def header(self):
            if self.page in (2, 3):
                self.set_y(100)

    pdf = PDF()
    pdf.add_page()
    pdf.set_y(100)
    with pdf.text_columns() as cols:
        cols.image(SVG_DIR / "SVG_logo.svg", width=100, height=250)
    assert pdf.page == 4


def test_tcols_image_that_never_fits_below_the_header():
    class PDF(FPDF):
        def header(self):
            self.set_y(100)

    pdf = PDF()
    pdf.add_page()
    with pytest.raises(FPDFException) as error:
        with pdf.text_columns() as cols:
            cols.image(SVG_DIR / "SVG_logo.svg", width=100, height=250)
    expected_msg = "Not enough vertical space on a page to render an image"
    assert str(error.value) == expected_msg
    assert pdf.page == 101  # tried on 100 more pages


def test_tcols_break_top_margin(tmp_path):  # regression test for #1214
    """Ensure that the top/bottom margins of a paragraph trigger
    a column break.
    """
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=14)
    pdf.set_top_margin(50)
    pdf.set_auto_page_break(True, 50)
    pdf.rect(pdf.l_margin, pdf.t_margin, pdf.epw, pdf.eph)

    with pdf.text_columns(text_align="J", ncols=2) as cols:
        for _ in range(3):
            with cols.paragraph(
                text_align="J",
                bottom_margin=pdf.font_size * 5,
                top_margin=pdf.font_size * 5,
            ) as par:
                par.write(text=LOREM_IPSUM)
    assert_pdf_equal(pdf, HERE / "tcols_break_top_margin.pdf", tmp_path)


def test_paragraph_emphasis(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=32)
    column = pdf.text_columns()
    # Paragraph 1:
    par = column.paragraph()
    par.write(text="Un.")
    column.end_paragraph()
    # Paragraph 2:
    pdf.set_font(style="B")
    par = column.paragraph()
    par.write(text="Deux.")
    pdf.set_font(style="I")
    par.write(text="Trois.")
    column.end_paragraph()
    column.render()
    assert_pdf_equal(pdf, HERE / "paragraph_emphasis.pdf", tmp_path)


def test_paragraph_first_line_indent(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=12)
    with pdf.text_columns() as cols:
        with cols.paragraph(first_line_indent=10, text_align="J") as paragraph:
            paragraph.write(text=LOREM_IPSUM)
    assert_pdf_equal(pdf, HERE / "paragraph_first_line_indent.pdf", tmp_path)


def test_text_columns_with_text_shaping(tmp_path):  # issue 1439
    pdf = FPDF()
    pdf.add_page()
    pdf.set_text_shaping(True)
    pdf.set_font("Times", "", 14)
    with pdf.text_columns(ncols=2) as cols:
        cols.write("Lorem ipsum dolor sit amet")
        cols.new_column()
        cols.write("Lorem ipsum dolor sit amet")
    assert_pdf_equal(pdf, HERE / "text_columns_with_text_shaping.pdf", tmp_path)


def test_text_columns_with_shorter_2nd_column(tmp_path):  # issue 1442
    pdf = FPDF()
    pdf.add_page()
    pdf.set_text_shaping(True)
    pdf.set_font("Times", size=14)
    pdf.write(text="Headline")
    pdf.ln()
    pdf.ln()
    with pdf.text_columns(ncols=2) as cols:
        cols.write(
            "Lorem ipsum dolor sit amet, consetetur sadipscing elitr,"
            " sed diam nonumy eirmod tempor invidunt ut labore"
            " et dolore magna aliquyam erat, sed diam voluptua."
        )
        cols.new_column()
        cols.write("Lorem ipsum dolor sit amet")
    pdf.ln()
    pdf.write(text="More text after columns.")
    pdf.ln()
    assert_pdf_equal(pdf, HERE / "text_columns_with_shorter_2nd_column.pdf", tmp_path)


def test_tcols_font_size_does_not_leak():
    """Regression test for issue #1804.

    When a text_columns() block is the first text rendered on a page and
    the paragraphs inside it change the font size, the caller's
    font_size_pt should be unchanged after the context manager exits.
    """
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    size_before = pdf.font_size_pt

    cols = pdf.text_columns()
    with cols:
        pdf.set_font("Helvetica", size=24)
        with cols.paragraph() as p:
            p.write("Large heading")
        pdf.set_font("Helvetica", size=10)
        with cols.paragraph() as p:
            p.write("Small body text")

    assert pdf.font_size_pt == size_before


def test_text_columns_restore_page_font_after_context(tmp_path):
    """Second-layer regression test for issue #1804.

    Even with the Python-side font_size_pt restored, the PDF content stream
    must also re-emit a `Tf` operator for the restored font on the next
    text operation. Otherwise the page state still carries the last
    paragraph's font selection and a following `pdf.cell()` silently
    renders at the wrong size. This test exercises the full render path
    rather than just the attribute, so the assertion is on the output PDF.
    """
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)

    with pdf.text_columns() as cols:
        pdf.set_font("Helvetica", size=24)
        cols.write("Large heading")
        pdf.set_font("Helvetica", size=10)
        cols.write("Small body text")

    pdf.cell(text="after columns")
    assert_pdf_equal(
        pdf,
        HERE / "text_columns_restore_page_font_after_context.pdf",
        tmp_path,
    )


def test_tcols_images_are_drawn_once():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    cols = pdf.text_columns()
    with cols:
        cols.write("Text before the image")
        cols.image(PNG_DIR / "ac6343a98f8edabfcc6e536dd75aacb0.png")
    with cols:
        cols.write("Text after the image")
    assert pdf.pages[1].contents.count(b" Do ") == 1


def test_tcols_ln_with_custom_height():
    """Regression test for issue #1786.

    Paragraph.ln(h) carries the custom height on the "\\n" fragment it
    appends. That fragment is consumed by the line it terminates, but the
    height was applied to the *following* line instead, so the extra spacing
    appeared inside the next paragraph (between its first and second line)
    rather than before it.
    """
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=16)
    with pdf.text_columns() as cols:
        cols.write(text="A\nA")
        cols.ln(16)
        cols.write(text="B\nB")
        # pylint: disable=protected-access
        heights = [w.line.height for w in cols._paragraphs[-1].build_lines(False)]

    # The 16pt gap belongs to the line the ln() terminates (the 2nd "A"),
    # not to the first line of the next paragraph.
    assert heights[1] == 16
    assert heights[2] == heights[3] == heights[0]


@pytest.mark.parametrize("line_height", (0.8, 1, 1.5, 2))
def test_tcols_ln_with_line_height(line_height):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=16)

    def rendered_height(paragraph, h):
        y = pdf.y
        with pdf.text_columns(line_height=line_height) as cols:
            if paragraph:
                with cols.paragraph() as par:
                    par.write("A\n")
                    par.ln(h)
            else:
                cols.write("A\n")
                cols.ln(h)
        return pdf.y - y

    text_height = pdf.font_size * line_height
    for paragraph in (False, True):
        # without a height, the same as a line of text:
        assert rendered_height(paragraph, None) == pytest.approx(2 * text_height)
        # the given height is not multiplied by line_height:
        assert rendered_height(paragraph, 30) == pytest.approx(text_height + 30)


def test_tcols_bullets_indent(tmp_path):
    """Ensure that the top/bottom margins work with indented/bulleted
    paragraphs.
    Ensure that indented paragraphs have a reduced total width.
    """
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "", 14)
    pdf.set_top_margin(50)
    pdf.set_auto_page_break(True, 50)
    pdf.rect(pdf.l_margin, pdf.t_margin, pdf.epw, pdf.eph)
    with pdf.text_columns(text_align="L", ncols=2) as cols:
        cols.write("Paragraphs with Top Margin\n\n")
        for _ in range(4):
            with cols.paragraph(
                text_align="J",
                top_margin=pdf.font_size * 4,
            ) as par:
                par.write(text=LOREM_IPSUM[:100])
        for _ in range(5):
            with cols.paragraph(
                text_align="J",
                top_margin=pdf.font_size * 4,
                indent=10,
                bullet_string="\x95",
            ) as par:
                par.write(text=LOREM_IPSUM[:100])
    pdf.add_page()
    pdf.rect(pdf.l_margin, pdf.t_margin, pdf.epw, pdf.eph)
    with pdf.text_columns(text_align="L", ncols=2) as cols:
        cols.write("Paragraphs with Bottom Margin\n\n")
        for _ in range(4):
            with cols.paragraph(
                text_align="J",
                bottom_margin=pdf.font_size * 4,
            ) as par:
                par.write(text=LOREM_IPSUM[:100])
        for _ in range(5):
            with cols.paragraph(
                text_align="J",
                bottom_margin=pdf.font_size * 4,
                indent=10,
                bullet_string="\x95",
            ) as par:
                par.write(text=LOREM_IPSUM[:100])
    pdf.add_page()
    pdf.rect(pdf.l_margin, pdf.t_margin, pdf.epw, pdf.eph)
    with pdf.text_columns(text_align="L", ncols=2) as cols:
        cols.write("Paragraphs with Top and Bottom Margin\n\n")
        for _ in range(4):
            with cols.paragraph(
                text_align="J",
                top_margin=pdf.font_size * 1.5,
                bottom_margin=pdf.font_size * 2.5,
            ) as par:
                par.write(text=LOREM_IPSUM[:100])
        for _ in range(5):
            with cols.paragraph(
                text_align="J",
                top_margin=pdf.font_size * 1.5,
                bottom_margin=pdf.font_size * 2.5,
                indent=10,
                bullet_string="\x95",
            ) as par:
                par.write(text=LOREM_IPSUM[:100])
    assert_pdf_equal(pdf, HERE / "tcols_bullets_indent.pdf", tmp_path)


@pytest.mark.parametrize("ncols", [0, -1])
def test_tcols_ncols_below_one(ncols):
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(ValueError) as error:
        pdf.text_columns(ncols=ncols)
    assert (
        str(error.value)
        == f"'ncols' parameter must be equal or greater than 1: {ncols}"
    )


@pytest.mark.parametrize("gutter", [-1, -0.5, float("nan"), float("inf")])
def test_tcols_negative_gutter(gutter):
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(ValueError) as error:
        pdf.text_columns(ncols=2, gutter=gutter)
    assert (
        str(error.value)
        == f"'gutter' parameter must be equal or greater than 0: {gutter}"
    )


@pytest.mark.parametrize("style", ["U", "S"])
@pytest.mark.parametrize("other_size", [8, 12, 40])
def test_tcols_text_decoration_next_to_another_font_size(style, other_size):
    "The line under or through a text does not depend on the text next to it"

    def decoration(size_before):
        "Returns the position (relatively to the baseline) & thickness of the line"
        pdf = FPDF()
        pdf.set_font("Helvetica", size=size_before)
        pdf.add_page()
        with pdf.text_columns() as cols:
            cols.write("before ")
            pdf.set_font(style=style, size=12)
            cols.write("decorated")
        content = pdf.pages[1].contents.decode("latin-1")
        baseline = float(re.search(r"BT \S+ (\S+) Td", content).group(1))
        y, thickness = re.search(r"(\S+) \S+ (\S+) re f", content).groups()
        return float(y) - baseline, float(thickness)

    assert decoration(other_size) == pytest.approx(decoration(12), abs=0.02)


def test_text_columns_zero_gutter():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=12)
    with pdf.text_columns(ncols=2, gutter=0) as columns:
        cols = columns._cols  # pylint: disable=protected-access
    assert cols[0].right == cols[1].left


@pytest.mark.parametrize("unit", ("mm", "pt", "cm", "in"))
def test_text_columns_default_gutter_does_not_depend_on_the_unit(unit):
    pdf = FPDF(unit=unit)
    pdf.add_page()
    pdf.set_font("helvetica", size=12)
    with pdf.text_columns(ncols=3) as columns:
        columns.write("Some text")
        cols = columns._cols  # pylint: disable=protected-access
    for left, right in zip(cols, cols[1:]):
        assert (right.left - left.right) * pdf.k == pytest.approx(10 * 72 / 25.4)


def test_tcols_write_link():
    "The link applies to its own text only, as with Paragraph.write()"

    def links(write_all):
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", size=12)
        internal_link = pdf.add_link(page=1)
        with pdf.text_columns() as cols:
            write_all(cols, internal_link)
        return [
            (annot.rect, annot.a.serialize() if annot.a else annot.dest)
            for annot in pdf.pages[1].annots
        ]

    def write_all(target, internal_link):
        target.write("See the ")
        target.write("documentation", link="https://py-pdf.github.io/fpdf2/")
        target.write(" or go back to the ")
        target.write("first page", link=internal_link)

    def write_all_in_paragraph(cols, internal_link):
        with cols.paragraph() as paragraph:
            write_all(paragraph, internal_link)

    assert len(links(write_all)) == 2
    assert links(write_all) == links(write_all_in_paragraph)


@pytest.mark.parametrize("method", ["text_columns", "write_html"])
def test_text_in_the_bottom_margin_of_footer(tmp_path, method):
    def render(bottom_margin):
        class PDF(FPDF):
            def footer(self):
                self.set_y(-15)
                if method == "write_html":
                    self.write_html("<p>Footer</p>")
                else:
                    self.text_columns(text="Footer").render()

        pdf = PDF()
        pdf.set_auto_page_break(True, margin=bottom_margin)
        pdf.set_font("Helvetica", size=12)
        pdf.add_page()
        return pdf

    # without a bottom margin, the footer is above the page break trigger
    assert_pdf_equal(render(20), render(0), tmp_path)
