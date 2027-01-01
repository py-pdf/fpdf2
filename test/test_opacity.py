from pathlib import Path

from fpdf import FPDF
from test.conftest import assert_pdf_equal

HERE = Path(__file__).resolve().parent


def test_transparency(tmp_path):
    "Inspired by https://github.com/digidigital/Extensions-and-Scripts-for-pyFPDF-fpdf2/tree/main/alpha"
    pdf = FPDF()
    pdf.set_font("Helvetica", style="B", size=24)
    pdf.set_line_width(1.5)
    pdf.add_page()

    # Draw an opaque red square:
    pdf.set_fill_color(255, 0, 0)
    pdf.rect(10, 10, 40, 40, "DF")

    # Set alpha to semi-transparency for shape lines & filled areas:
    with pdf.local_context(fill_opacity=0.5, stroke_opacity=0.5):
        # Draw a green square:
        pdf.set_fill_color(0, 255, 0)
        pdf.rect(20, 20, 40, 40, "DF")

    # Set transparency for images & text:
    with pdf.local_context(fill_opacity=0.25):
        # Insert an image:
        pdf.image(HERE / "../docs/fpdf2-logo.png", 30, 30, 40)
        # Print some text:
        pdf.text(22, 29, "You are...")

    # Print some text with full opacity:
    pdf.text(30, 45, "Over the top")

    assert_pdf_equal(pdf, HERE / "transparency.pdf", tmp_path)


def test_transparency_after_page_break():
    class PDF(FPDF):
        def header(self):
            self.cell(text="Header", new_x="LMARGIN", new_y="NEXT")

    pdf = PDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    with pdf.local_context(fill_opacity=0.25, blend_mode="MULTIPLY"):
        with pdf.local_context(font_style="B"):
            pdf.multi_cell(w=0, text="\n".join(["Text"] * 100))
        pdf.cell(text="End")
    pdf.cell(text="After")
    assert pdf.pages_count == 2
    first_page, second_page = (page.contents.decode() for page in pdf.pages.values())
    assert first_page.index("(Header)") < first_page.index("q /GS0 gs")
    header, _, transparent = second_page.partition("q /GS0 gs")
    assert "(Header)" in header
    assert "(Text)" not in header
    assert "(End)" in transparent
    # The style of the outer context must not be lost in the inner one, nor leak out of both:
    outer, _, after = transparent.rpartition("Q\n")
    assert "(Text)" in outer and "(End)" in outer
    assert "(After)" in after


def test_nested_transparency_after_page_break():
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    with pdf.local_context(fill_opacity=0.5):
        with pdf.local_context(fill_opacity=0.25):
            pdf.multi_cell(w=0, text="\n".join(["Text"] * 100))
    assert pdf.pages_count == 2
    for page in pdf.pages.values():
        contents = page.contents.decode()
        assert (
            0
            < contents.index("q /GS0 gs")
            < contents.index("q /GS1 gs")
            < contents.index("(Text)")
        )
