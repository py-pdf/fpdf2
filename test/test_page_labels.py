from io import BytesIO

from pypdf import PdfReader

from fpdf import FPDF


def test_pages_before_first_page_label_keep_their_number():
    pdf = FPDF()
    pdf.add_page()
    pdf.add_page()
    pdf.add_page(label_style="D", label_prefix="Appendix-", label_start=1)
    pdf.add_page()

    reader = PdfReader(BytesIO(pdf.output()))

    assert reader.page_labels == ["1", "2", "Appendix-1", "Appendix-2"]
