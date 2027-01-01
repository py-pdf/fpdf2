import pytest

from fpdf import FPDF, FPDFException


def test_table_column_limit():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pytest.raises(FPDFException, match="at most 1000 columns"):
        with pdf.table() as table:
            table.row().cell("a", colspan=1001)


def test_table_widths_scanned_once_for_validation_and_once_for_total():
    class Widths(list):
        scans = 0

        def __iter__(self):
            self.scans += 1
            return super().__iter__()

    widths = Widths([1] * 10)
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pdf.table(col_widths=widths) as table:
        table.row().cell("a", colspan=len(widths))
    assert widths.scans <= 2
