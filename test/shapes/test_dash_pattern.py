from pathlib import Path
from pytest import raises

import fpdf
from test.conftest import assert_pdf_equal

HERE = Path(__file__).resolve().parent


def test_dash_pattern(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=10)

    def draw_stuff(x, y):
        pdf.line(x, y, x + 50, y + 50)
        pdf.polyline(((x, y), (x + 40, y + 20), (x + 10, y + 30), (x + 50, y + 50)))
        pdf.polygon(((x + 5, y + 20), (x + 25, y + 45), (x + 40, y + 10)))
        pdf.rect(x, y, 50, 50)
        pdf.ellipse(x, y, 50, 50)
        pdf.set_xy(x, y + 55)
        pdf.cell(w=50, h=5, text="cell", border=1)

    # solid line
    draw_stuff(20, 20)
    # simple dash
    pdf.set_dash_pattern(3)
    draw_stuff(100, 20)
    # dashdot by overlap
    pdf.set_dash_pattern(4, 6)
    draw_stuff(20, 100)
    pdf.set_dash_pattern(0.5, 9.5, 3.25)
    # coverage: repeating the same pattern should not add it again
    pdf.set_dash_pattern(0.5, 9.5, 3.25)
    draw_stuff(20, 100)
    # reset to solid
    pdf.set_dash_pattern()
    draw_stuff(100, 100)

    assert_pdf_equal(pdf, HERE / "dash_pattern.pdf", tmp_path)


def test_dash_pattern_badinput():
    pdf = fpdf.FPDF()
    pdf.add_page()
    with raises(ValueError):
        pdf.set_dash_pattern(dash=-1)
    with raises(ValueError):
        pdf.set_dash_pattern(gap=-1)
    with raises(ValueError):
        pdf.set_dash_pattern(phase=-1)
    with raises(ValueError):
        pdf.set_dash_pattern(dash="yo")
    with raises(ValueError):
        pdf.set_dash_pattern(gap="hu")
    with raises(ValueError):
        pdf.set_dash_pattern(phase=None)
    for value in (float("nan"), float("inf")):
        with raises(ValueError):
            pdf.set_dash_pattern(dash=value)
        with raises(ValueError):
            pdf.set_dash_pattern(dash=1, gap=value)
        with raises(ValueError):
            pdf.set_dash_pattern(dash=1, phase=value)


def test_dash_pattern_set_in_header():
    class PDF(fpdf.FPDF):
        def header(self):
            self.set_dash_pattern(1, 1)
            self.line(10, 10, 200, 10)

    pdf = PDF(unit="pt")
    for _ in range(2):
        pdf.add_page()
        pdf.line(10, 20, 200, 20)
    header_and_body = [
        "[1.000 1.000] 0.000 d",
        "10.00 831.89 m 200.00 831.89 l S",
        "[] 0 d",
        "10.00 821.89 m 200.00 821.89 l S",
    ]
    for page in pdf.pages.values():
        assert page.contents.decode("latin-1").splitlines()[2:] == header_and_body


def test_dash_pattern_of_the_body_is_kept_after_the_header():
    class PDF(fpdf.FPDF):
        def header(self):
            self.set_dash_pattern(1, 1)
            self.line(10, 10, 200, 10)
            self.set_dash_pattern()

    pdf = PDF(unit="pt")
    pdf.set_font("Helvetica")
    pdf.add_page()
    pdf.set_dash_pattern(5, 3)
    pdf.add_page()
    pdf.line(10, 20, 200, 20)
    pdf.set_dash_pattern()
    pdf.line(10, 30, 200, 30)
    assert pdf.pages[2].contents.decode("latin-1").splitlines()[-4:] == [
        "[5.000 3.000] 0.000 d",
        "10.00 821.89 m 200.00 821.89 l S",
        "[] 0 d",
        "10.00 811.89 m 200.00 811.89 l S",
    ]


def test_dash_pattern_without_gap_in_drawings():
    contents = []
    for args in ((3,), (3, 3)):
        pdf = fpdf.FPDF()
        pdf.add_page()
        pdf.set_dash_pattern(*args)
        start = len(pdf.pages[1].contents)
        pdf.bezier([(10, 10), (40, 60), (90, 20)])
        with pdf.new_path(10, 80) as path:
            path.line_to(90, 80)
        contents.append(bytes(pdf.pages[1].contents[start:]))
    assert contents[0] == contents[1]
    assert contents[0].count(b"[3 3] 0 d") == 2
