from pathlib import Path

import pytest

from fpdf import FPDF, FontFace, TextStyle

from test.conftest import assert_pdf_equal

HERE = Path(__file__).resolve().parent


def test_header_footer_and_use_font_face(tmp_path):  # issue 1204
    class PDF(FPDF):
        def header(self):
            with self.use_font_face(FontFace(color="#00ff00", size_pt=12)):  # LABEL A
                self.cell(text=f"Header {self.page_no()}")
            self.ln()

        def footer(self):
            self.set_y(-15)
            with self.use_font_face(FontFace(color="#0000ff", size_pt=12)):  # LABEL B
                self.cell(text=f"Footer {self.page_no()}")

    pdf = PDF()
    pdf.set_font(family="helvetica", size=12)
    pdf.add_page()
    with pdf.use_font_face(FontFace(size_pt=36)):  # LABEL C
        pdf.multi_cell(w=0, text="\n".join(f"Line {i + 1}" for i in range(21)))
    assert pdf.font_size_pt == 12
    assert_pdf_equal(pdf, HERE / "header_footer_and_use_font_face.pdf", tmp_path)


@pytest.mark.parametrize("style", ["U", "S", "BIUS"])
def test_use_font_face_keeps_underline_and_strikethrough(style):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", style=style)
    emphasis = pdf.emphasis
    with pdf.use_font_face(FontFace(color="#ff0000")):
        assert pdf.emphasis == emphasis
    assert pdf.emphasis == emphasis
    with pdf.table() as table:
        table.row(["heading"])
    assert pdf.emphasis == emphasis
    pdf.set_section_title_styles(TextStyle(font_size_pt=14))
    pdf.start_section("title")
    assert pdf.emphasis == emphasis
