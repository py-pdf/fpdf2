import pytest

from fpdf import FPDF


@pytest.mark.parametrize(
    "method_name,args",
    [
        ("rect_clip", (10, 10, 100, 200)),
        ("elliptic_clip", (10, 10, 100, 200)),
        ("round_clip", (10, 10, 100)),
    ],
)
def test_clip_with_page_break(method_name, args):
    pdf = FPDF()
    pdf.compress = False
    pdf.set_font("helvetica", size=12)
    pdf.add_page()
    with getattr(pdf, method_name)(*args):
        pdf.multi_cell(0, 10, "line\n" * 40)
    assert pdf.pages_count == 2
    for page in pdf.pages.values():
        operators = bytes(page.contents).split()
        assert operators.count(b"q") == operators.count(b"Q")
