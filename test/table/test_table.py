import logging
import re
from decimal import Decimal
from pathlib import Path

import pytest

from fpdf import FPDF, FPDFException
from fpdf.drawing import DeviceRGB
from fpdf.enums import (
    TableBordersLayout,
    TableBorderStyle,
    TableCellFillMode,
    TableCellStyle,
    TableSpan,
    TextEmphasis,
    VAlign,
)
from fpdf.fonts import FontFace
from test.conftest import EPOCH, LOREM_IPSUM, assert_pdf_equal

HERE = Path(__file__).resolve().parent

TABLE_DATA = (
    ("First name", "Last name", "Age", "City"),
    ("Jules", "Smith", "34", "San Juan"),
    ("Mary", "Ramos", "45", "Orlando"),
    ("Carlson", "Banks", "19", "Los Angeles"),
    ("Lucas", "Cimon", "31", "Angers"),
)

MULTILINE_TABLE_DATA = (
    ("Extract", "Text length"),
    (LOREM_IPSUM[:200], str(len(LOREM_IPSUM[:200]))),
    (LOREM_IPSUM[200:400], str(len(LOREM_IPSUM[200:400]))),
    (LOREM_IPSUM[400:600], str(len(LOREM_IPSUM[400:600]))),
    (LOREM_IPSUM[600:800], str(len(LOREM_IPSUM[600:800]))),
    (LOREM_IPSUM[800:1000], str(len(LOREM_IPSUM[800:1000]))),
    (LOREM_IPSUM[1000:1200], str(len(LOREM_IPSUM[1000:1200]))),
)

MULTI_HEADING_TABLE_DATA = (
    ("Fruits", "Dairy"),
    ("Apple", "Banana", "Cherry", "Cheese", "Milk", "Yogurt"),
    ("1", "2", "3", "4", "5", "6"),
    ("2", "3", "4", "5", "6", "7"),
    ("3", "4", "5", "6", "7", "8"),
)


def test_table_simple(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table() as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum)
    assert_pdf_equal(pdf, HERE / "table_simple.pdf", tmp_path)


def test_table_with_no_row():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table():
        pass


def test_table_with_no_column():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table() as table:
        for _ in TABLE_DATA:
            table.row()


def test_table_with_syntactic_sugar(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(TABLE_DATA):
        pass
    assert_pdf_equal(pdf, HERE / "table_simple.pdf", tmp_path)

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table() as table:
        table.row(TABLE_DATA[0])
        table.row(TABLE_DATA[1])
        table.row(TABLE_DATA[2])
        table.row(TABLE_DATA[3])
        table.row(TABLE_DATA[4])
    assert_pdf_equal(pdf, HERE / "table_simple.pdf", tmp_path)


def test_table_with_fixed_col_width(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(TABLE_DATA, col_widths=pdf.epw / 5):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_fixed_col_width.pdf", tmp_path)


def test_table_with_fixed_col_width_and_align(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(TABLE_DATA, col_widths=pdf.epw / 5, align="L"):
        pass
    with pdf.table(TABLE_DATA, col_widths=pdf.epw / 5, align="C"):
        pass
    with pdf.table(TABLE_DATA, col_widths=pdf.epw / 5, align="R"):
        pass
    pdf.add_page()
    with pdf.table(TABLE_DATA, width=150, col_widths=(1, 1, 1, 1), align="L"):
        pass
    with pdf.table(TABLE_DATA, width=150, col_widths=(1, 1, 1, 1), align="C"):
        pass
    with pdf.table(TABLE_DATA, width=150, col_widths=(1, 1, 1, 1), align="R"):
        pass
    pdf.add_page()
    with pdf.table(TABLE_DATA, col_widths=(1, 1, 1, 1), align="L"):
        pass
    with pdf.table(TABLE_DATA, col_widths=(1, 1, 1, 1), align="C"):
        pass
    with pdf.table(TABLE_DATA, col_widths=(1, 1, 1, 1), align="R"):
        pass
    pdf.add_page()
    with pdf.table(TABLE_DATA, width=150, col_widths=(1, 1, 1, 1), align="L"):
        pass
    with pdf.table(TABLE_DATA, width=150, col_widths=(1, 1, 1, 1), align="C"):
        pass
    with pdf.table(TABLE_DATA, width=150, col_widths=(1, 1, 1, 1), align="R"):
        pass
    pdf.add_page()
    with pdf.table(TABLE_DATA, width=150, col_widths=37.5, align="L"):
        pass
    with pdf.table(TABLE_DATA, width=150, col_widths=37.5, align="C"):
        pass
    with pdf.table(TABLE_DATA, width=150, col_widths=37.5, align="R"):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_fixed_col_width_and_align.pdf", tmp_path)


def test_table_with_varying_col_widths(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(TABLE_DATA, col_widths=(30, 30, 10, 30)):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_varying_col_widths.pdf", tmp_path)


def test_table_col_widths_with_rounding_error():
    "3 * 40.2 and 3 * (pdf.epw / 3) are slightly more than 120.6 and pdf.epw"
    pdf = FPDF(unit="in", format="letter")
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    with pdf.table([["A", "B", "C"]], col_widths=pdf.epw / 3):
        pass
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    with pdf.table([["A", "B", "C"]], width=120.6, col_widths=40.2):
        pass


def test_table_with_invalid_col_widths():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pytest.raises(ValueError):
        with pdf.table(TABLE_DATA, col_widths=(20, 30, 50)):
            pass


@pytest.mark.parametrize(
    "kwargs, error",
    [
        ({"width": -50}, "width=-50: it must be a positive number"),
        ({"width": 0}, "width=0: it must be a positive number"),
        ({"col_widths": -30}, "col_widths=-30: it must be a positive number"),
        ({"col_widths": (-10, 30, 40, 40)}, "column widths can not be negative"),
        ({"width": float("nan")}, "width=nan: it must be a positive number"),
        ({"width": float("inf")}, "width=inf: it must be a positive number"),
        ({"col_widths": float("nan")}, "col_widths=nan: it must be a positive number"),
        (
            {"col_widths": (float("nan"), 30, 40, 40)},
            "column widths can not be negative",
        ),
    ],
)
def test_table_with_negative_widths(kwargs, error):
    """A negative table or column width raises a ValueError naming it."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pytest.raises(ValueError, match=re.escape(error)):
        with pdf.table(TABLE_DATA, **kwargs):
            pass


def test_table_with_fixed_row_height(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(TABLE_DATA, line_height=2.5 * pdf.font_size):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_fixed_row_height.pdf", tmp_path)


def test_table_with_multiline_cells(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table() as table:
        for data_row in MULTILINE_TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum)
    assert pdf.pages_count == 2
    assert_pdf_equal(pdf, HERE / "table_with_multiline_cells.pdf", tmp_path)


def test_table_with_multiline_cells_and_fixed_row_height(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(line_height=2.5 * pdf.font_size) as table:
        for data_row in MULTILINE_TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum)
    assert pdf.pages_count == 2

    assert_pdf_equal(
        pdf, HERE / "table_with_multiline_cells_and_fixed_row_height.pdf", tmp_path
    )


def test_table_with_fixed_width(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(TABLE_DATA, width=150):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_fixed_width.pdf", tmp_path)


def test_table_with_invalid_width():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pytest.raises(ValueError):
        with pdf.table(TABLE_DATA, width=200):
            pass


def test_table_without_headings(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(TABLE_DATA, first_row_as_headings=False):
        pass
    assert_pdf_equal(pdf, HERE / "table_without_headings.pdf", tmp_path)


def test_table_with_multiline_cells_and_without_headings(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(first_row_as_headings=False) as table:
        for data_row in MULTILINE_TABLE_DATA + MULTILINE_TABLE_DATA[1:]:
            row = table.row()
            for datum in data_row:
                row.cell(datum)
    assert pdf.pages_count == 4
    assert_pdf_equal(
        pdf,
        HERE / "table_with_multiline_cells_and_without_headings.pdf",
        tmp_path,
    )


def test_table_with_headings_styled(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    blue = DeviceRGB(r=0, g=0, b=1)
    grey = 128
    headings_style = FontFace(
        emphasis=TextEmphasis.I | TextEmphasis.U, color=blue, fill_color=grey
    )
    with pdf.table(TABLE_DATA, headings_style=headings_style):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_headings_styled.pdf", tmp_path)


def test_table_with_multiline_cells_and_split_over_3_pages(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table() as table:
        for data_row in MULTILINE_TABLE_DATA + MULTILINE_TABLE_DATA[1:]:
            row = table.row()
            for datum in data_row:
                row.cell(datum)
    assert pdf.pages_count == 4
    assert_pdf_equal(
        pdf, HERE / "table_with_multiline_cells_and_split_over_3_pages.pdf", tmp_path
    )


def test_table_with_cell_fill(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    greyscale = 200
    with pdf.table(TABLE_DATA, cell_fill_color=greyscale, cell_fill_mode="ROWS"):
        pass
    pdf.ln()
    lightblue = (173, 216, 230)
    with pdf.table(TABLE_DATA, cell_fill_color=lightblue, cell_fill_mode="COLUMNS"):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_cell_fill.pdf", tmp_path)


class EvenOddCellFillMode:
    @staticmethod
    def should_fill_cell(i, j):
        return i % 2 and j % 2


def test_table_with_cell_fill_custom_class(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    lightblue = (173, 216, 230)
    with pdf.table(
        TABLE_DATA, cell_fill_color=lightblue, cell_fill_mode=EvenOddCellFillMode()
    ):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_cell_fill_custom_class.pdf", tmp_path)


def test_table_with_internal_layout(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(TABLE_DATA, borders_layout="INTERNAL"):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_internal_layout.pdf", tmp_path)


def test_empty_table_with_internal_layout(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(borders_layout="INTERNAL") as table:
        for y in range(3):
            row = table.row()
            for x in range(3):
                row.cell()
    assert_pdf_equal(pdf, HERE / "empty_table_with_internal_layout.pdf", tmp_path)


def test_table_with_minimal_layout(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    pdf.set_draw_color(100)  # dark grey
    pdf.set_line_width(1)
    with pdf.table(TABLE_DATA, borders_layout="MINIMAL"):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_minimal_layout.pdf", tmp_path)


def test_table_with_single_top_line_layout(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    pdf.set_draw_color(50)  # very dark grey
    pdf.set_line_width(0.5)
    with pdf.table(TABLE_DATA, borders_layout="SINGLE_TOP_LINE"):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_single_top_line_layout.pdf", tmp_path)


def test_table_with_single_top_line_layout_and_page_break(tmp_path):  # PR #912
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    pdf.set_draw_color(50)  # very dark grey
    pdf.set_line_width(0.5)
    data = list(MULTILINE_TABLE_DATA)
    # Reducing the text content on the 3rd line
    # so that there is an even number of rows on the 1st page:
    data[2] = (data[2][0][:-30], data[2][1])
    with pdf.table(
        borders_layout="SINGLE_TOP_LINE", cell_fill_color=230, cell_fill_mode="ROWS"
    ) as table:
        for data_row in data:
            row = table.row()
            for datum in data_row:
                row.cell(datum)
    assert_pdf_equal(
        pdf, HERE / "table_with_single_top_line_layout_and_page_break.pdf", tmp_path
    )


def test_table_with_page_break_and_headings_repeated(tmp_path):  # issue 1151
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    pdf.cell(text="repeat_headings=1:", new_y="NEXT")
    with pdf.table(
        MULTILINE_TABLE_DATA,
        repeat_headings=1,
    ):
        pass
    pdf.cell(text='repeat_headings="NONE":', new_y="NEXT")
    with pdf.table(
        MULTILINE_TABLE_DATA,
        repeat_headings="NONE",
    ):
        pass
    pdf.cell(text='repeat_headings="ON_TOP_OF_EVERY_PAGE":', new_y="NEXT")
    with pdf.table(
        MULTILINE_TABLE_DATA,
        repeat_headings="ON_TOP_OF_EVERY_PAGE",
    ):
        pass
    assert_pdf_equal(
        pdf, HERE / "table_with_page_break_and_headings_repeated.pdf", tmp_path
    )


def test_table_with_custom_border_layout(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font(family="helvetica", size=11)

    # generate a custom layout with most of the available features: changes in thickness, color,
    # and dash
    class CustomLayout(TableBordersLayout):
        def cell_style_getter(
            self,
            row_idx,
            col_idx,
            col_pos,
            num_heading_rows,
            num_rows,
            num_col_idx,
            num_col_pos,
        ):
            return TableCellStyle(
                left=(
                    TableBorderStyle(thickness=2)
                    if col_idx == 0
                    else TableBorderStyle(thickness=1.0, color=(0, 255, 125))
                ),
                bottom=(
                    TableBorderStyle(thickness=2) if row_idx == num_rows - 1 else False
                ),
                right=(
                    TableBorderStyle(thickness=2)
                    if col_idx == num_col_idx - 1
                    else False
                ),
                top=(
                    TableBorderStyle(thickness=2)
                    if row_idx in (0, num_heading_rows)
                    else (
                        True
                        if (row_idx - num_heading_rows) % 2 == 0
                        else TableBorderStyle(color=(255, 0, 0), dash=2)
                    )
                ),
            )

    with pdf.table(rows=TABLE_DATA, borders_layout=CustomLayout()):
        pass

    assert_pdf_equal(pdf, HERE / "table_with_custom_layout.pdf", tmp_path)


def test_table_align(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(TABLE_DATA, text_align="CENTER"):
        pass
    pdf.ln()
    with pdf.table(TABLE_DATA, text_align=("CENTER", "CENTER", "RIGHT", "LEFT")):
        pass
    assert_pdf_equal(pdf, HERE / "table_align.pdf", tmp_path)


@pytest.mark.parametrize("borders_layout", ["BOGUS", "ALL_LINES"])
def test_table_with_invalid_borders_layout(borders_layout):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pytest.raises(ValueError) as error:
        with pdf.table(TABLE_DATA, borders_layout=borders_layout):
            pass
    assert str(error.value) == f"{borders_layout} is not a valid TableBordersLayout"


@pytest.mark.parametrize("gutter", ["gutter_height", "gutter_width"])
@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_table_with_not_finite_gutter(gutter, value):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pytest.raises(ValueError) as error:
        with pdf.table(TABLE_DATA, **{gutter: value}):
            pass
    assert str(error.value) == f"{gutter} must be zero or a positive number: {value}"


@pytest.mark.parametrize("gutter", ["gutter_height", "gutter_width"])
def test_table_with_negative_gutter(gutter):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pytest.raises(ValueError) as error:
        with pdf.table(TABLE_DATA, **{gutter: -2}):
            pass
    assert str(error.value) == f"{gutter} must be zero or a positive number: -2"


def test_table_text_align_tuple_too_short():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pytest.raises(ValueError) as error:
        with pdf.table(TABLE_DATA, text_align=("CENTER", "RIGHT")):
            pass
    assert (
        str(error.value)
        == "Invalid .text_align specified: missing alignment for table() column 3 on row 1"
    )


@pytest.mark.parametrize("colspan", [0, -1])
def test_table_colspan_below_one(tmp_path, colspan):
    "A colspan below 1 spans one column, like a rowspan below 1 spans one row."
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table() as table:
        row = table.row()
        row.cell("A", colspan=colspan)
        row.cell("B")
        row = table.row()
        row.cell("C")
        row.cell("D")
    with pdf.table(first_row_as_headings=False) as table:
        table.row().cell("only cell", colspan=colspan)
    expected = FPDF()
    expected.add_page()
    expected.set_font("Times", size=16)
    with expected.table() as table:
        row = table.row()
        row.cell("A")
        row.cell("B")
        row = table.row()
        row.cell("C")
        row.cell("D")
    with expected.table(first_row_as_headings=False) as table:
        table.row().cell("only cell")
    assert_pdf_equal(pdf, expected, tmp_path)


def test_table_capture_font_settings(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    black = (0, 0, 0)
    lightblue = (173, 216, 230)
    with pdf.table(headings_style=FontFace(color=black, emphasis="B")) as table:
        for row_num, data_row in enumerate(TABLE_DATA):
            with pdf.local_context(text_color=lightblue):
                row = table.row()
                for col_num, datum in enumerate(data_row):
                    font_style = FontFace(
                        emphasis="I" if row_num > 0 and col_num == 0 else None
                    )
                    row.cell(datum, style=font_style)
    assert_pdf_equal(pdf, HERE / "table_capture_font_settings.pdf", tmp_path)


def test_table_with_ttf_font(caplog, tmp_path):  # issue 749
    caplog.set_level(logging.ERROR)  # hides fonttool warnings
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(fname=HERE / "../fonts/cmss12.ttf")
    pdf.set_font("cmss12", size=16)
    with pdf.table(TABLE_DATA, first_row_as_headings=False):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_ttf_font.pdf", tmp_path)


def test_table_with_ttf_font_and_headings(caplog, tmp_path):
    caplog.set_level(logging.ERROR)  # hides fonttool warnings
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("Roboto", fname=HERE / "../fonts/Roboto-Regular.ttf")
    pdf.add_font("Roboto", style="BI", fname=HERE / "../fonts/Roboto-BoldItalic.TTF")
    pdf.set_font("Roboto", size=16)
    with pdf.table(TABLE_DATA, headings_style=FontFace(emphasis="IB")):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_ttf_font_and_headings.pdf", tmp_path)


def test_table_with_ttf_font_and_headings_but_missing_bold_font():
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("Quicksand", fname=HERE / "../fonts/Quicksand-Regular.otf")
    pdf.set_font("Quicksand", size=16)
    with pytest.raises(FPDFException) as error:
        with pdf.table(TABLE_DATA):
            pass
    assert (
        str(error.value)
        == "Using font 'quicksand' with emphasis 'B' in table headings require the corresponding font style to be added using add_font()"
    )


def test_table_with_cell_overflow(tmp_path):
    pdf = FPDF()
    pdf.set_font("Times", size=30)
    pdf.add_page()
    with pdf.table(width=pdf.epw / 2, col_widths=(1, 2, 1)) as table:
        row = table.row()
        row.cell("left")
        row.cell("center")
        row.cell("right")  # triggers header cell overflow on last column
        row = table.row()
        row.cell("A1")
        row.cell("A2")
        row.cell("A33333333")  # triggers cell overflow on last column
        row = table.row()
        row.cell("B1")
        row.cell("B2")
        row.cell("B3")
    assert_pdf_equal(pdf, HERE / "table_with_cell_overflow.pdf", tmp_path)


def test_table_with_gutter(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(TABLE_DATA, gutter_height=3, gutter_width=3):
        pass
    pdf.ln(10)
    with pdf.table(
        TABLE_DATA, borders_layout="SINGLE_TOP_LINE", gutter_height=3, gutter_width=3
    ):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_gutter.pdf", tmp_path)


def test_table_with_gutter_and_width(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    pdf.cell(text="Without gutter:", new_y="NEXT")
    pdf.ln()
    with pdf.table(TABLE_DATA, width=150):
        pass
    pdf.ln()
    pdf.cell(text="With gutter:", new_y="NEXT")
    pdf.ln()
    with pdf.table(TABLE_DATA, width=150, gutter_height=3, gutter_width=3):
        pass
    assert_pdf_equal(pdf, HERE / "table_with_gutter_and_width.pdf", tmp_path)


def test_table_span_placeholder_after_colspan(tmp_path):
    "TableSpan.COL widens the cell before it, also after a cell with a colspan"
    pdf = FPDF()
    pdf.set_font("Times", size=16)
    pdf.add_page()
    with pdf.table() as table:
        table.row(["1", "2", "3", "4", "5"])
        row = table.row()
        row.cell("A", colspan=2)
        row.cell("B")
        row.cell("C")
        row.cell(TableSpan.COL)
        row = table.row()
        row.cell("D", colspan=2, rowspan=2)
        row.cell("E")
        row.cell(TableSpan.COL)
        row.cell("F", rowspan=2)
        row = table.row()
        row.cell("G")
        row.cell(TableSpan.COL)
    expected = FPDF()
    expected.set_font("Times", size=16)
    expected.add_page()
    with expected.table() as table:
        table.row(["1", "2", "3", "4", "5"])
        row = table.row()
        row.cell("A", colspan=2)
        row.cell("B")
        row.cell("C", colspan=2)
        row = table.row()
        row.cell("D", colspan=2, rowspan=2)
        row.cell("E", colspan=2)
        row.cell("F", rowspan=2)
        row = table.row()
        row.cell("G", colspan=2)
    assert_pdf_equal(pdf, expected, tmp_path)


def test_table_with_colspan_and_gutter(tmp_path):  # issue 808
    pdf = FPDF()
    pdf.set_font("Times", size=30)
    pdf.add_page()
    with pdf.table(col_widths=(1, 2, 1, 1), gutter_height=5, gutter_width=5) as table:
        row = table.row()
        row.cell("0")
        row.cell("1")
        row.cell("2")
        row.cell("3")
        row = table.row()
        row.cell("A1")
        row.cell("A2", colspan=2)
        row.cell("A3")
        row = table.row()
        row.cell("B1", colspan=2)
        row.cell("B2")
        row.cell("B3")
    assert_pdf_equal(pdf, HERE / "table_with_colspan_and_gutter.pdf", tmp_path)


def test_table_with_capitalized_font_family_and_emphasis():  # issue 828
    pdf = FPDF()
    pdf.add_page()
    with pdf.table(
        TABLE_DATA, headings_style=FontFace(family="Helvetica", emphasis="ITALICS")
    ):
        pass


def test_table_with_no_headers_nor_horizontal_lines(tmp_path):  # discussion 924
    pdf = FPDF()
    pdf.set_font("Helvetica")
    pdf.add_page()
    with pdf.table(
        TABLE_DATA,
        cell_fill_color=200,
        cell_fill_mode="ROWS",
        text_align="LEFT",
        borders_layout="NO_HORIZONTAL_LINES",
        first_row_as_headings=False,
    ):
        pass
    assert_pdf_equal(
        pdf, HERE / "table_with_no_headers_nor_horizontal_lines.pdf", tmp_path
    )


def test_table_page_break_with_table_in_header(tmp_path):  # issue 943
    class PDF(FPDF):
        def header(self):
            with self.table() as t:
                r = t.row()
                r.cell("headertext")

    pdf = PDF()
    pdf.set_font("helvetica", style="B", size=8)
    pdf.add_page()
    with pdf.table() as table:
        for _ in range(1, 15):
            for data_row in TABLE_DATA:
                table.row(data_row)
    assert_pdf_equal(pdf, HERE / "table_page_break_with_table_in_header.pdf", tmp_path)


def test_table_with_multiple_headings_and_pagebreak(tmp_path):
    pdf = FPDF()
    pdf.set_font("Times", size=12)
    pdf.add_page()
    pdf.set_y(240)
    with pdf.table(
        num_heading_rows=2,
    ) as table:
        for j, rowdata in enumerate(MULTI_HEADING_TABLE_DATA):
            if j == 0:
                # row with colspan
                row = table.row()
                for cell in rowdata:
                    row.cell(text=cell, colspan=3)
            else:
                table.row(cells=rowdata)
    assert_pdf_equal(
        pdf,
        HERE / "table_with_multiple_headings_and_pagebreak.pdf",
        tmp_path,
    )


def test_table_num_heading_rows_and_first_row_as_headings():
    pdf = FPDF()
    pdf.set_font("Times", size=12)
    pdf.add_page()
    with pytest.raises(ValueError):
        with pdf.table(TABLE_DATA, first_row_as_headings=True, num_heading_rows=0):
            pass
    with pytest.raises(ValueError):
        with pdf.table(TABLE_DATA, first_row_as_headings=False, num_heading_rows=2):
            pass


def test_table_with_multiple_headings_and_no_horizontal_lines(tmp_path):
    pdf = FPDF()
    pdf.set_font("Times", size=12)
    pdf.add_page()
    with pdf.table(
        borders_layout="NO_HORIZONTAL_LINES",
        num_heading_rows=2,
    ) as table:
        for j, rowdata in enumerate(MULTI_HEADING_TABLE_DATA):
            if j == 0:
                # row with colspan
                row = table.row()
                for cell in rowdata:
                    row.cell(text=cell, colspan=3)
            else:
                table.row(cells=rowdata)
    assert_pdf_equal(
        pdf,
        HERE / "table_with_multiple_headings_and_no_horizontal_lines.pdf",
        tmp_path,
    )


def test_table_with_minimal_layout_and_multiple_headings(tmp_path):
    pdf = FPDF()
    pdf.set_font("Times", size=12)
    pdf.add_page()
    pdf.set_draw_color(100)  # dark grey
    pdf.set_line_width(1)
    with pdf.table(borders_layout="MINIMAL", num_heading_rows=2) as table:
        for j, rowdata in enumerate(MULTI_HEADING_TABLE_DATA):
            if j == 0:
                # row with colspan
                row = table.row()
                for cell in rowdata:
                    row.cell(text=cell, colspan=3)
            else:
                table.row(cells=rowdata)
    assert_pdf_equal(
        pdf, HERE / "table_with_minimal_layout_and_multiple_headings.pdf", tmp_path
    )


def test_table_with_single_top_line_layout_and_multiple_headings(tmp_path):
    pdf = FPDF()
    pdf.set_font("Times", size=12)
    pdf.add_page()
    with pdf.table(
        borders_layout="SINGLE_TOP_LINE",
        num_heading_rows=2,
    ) as table:
        for j, rowdata in enumerate(MULTI_HEADING_TABLE_DATA):
            if j == 0:
                # row with colspan
                row = table.row()
                for cell in rowdata:
                    row.cell(text=cell, colspan=3)
            else:
                table.row(cells=rowdata)

    assert_pdf_equal(
        pdf,
        HERE / "table_with_single_top_line_layout_and_multiple_headings.pdf",
        tmp_path,
    )


def test_table_with_no_horizontal_lines_layout(tmp_path):
    pdf = FPDF()
    pdf.set_font("Times", size=12)
    pdf.add_page()
    with pdf.table(
        TABLE_DATA,
        borders_layout="NO_HORIZONTAL_LINES",
        num_heading_rows=1,
    ):
        pass
    assert_pdf_equal(
        pdf,
        HERE / "table_with_no_horizontal_lines_layout.pdf",
        tmp_path,
    )


def test_table_with_heading_style_overrides(tmp_path):
    pdf = FPDF()
    pdf.set_font(family="helvetica", size=10)
    pdf.add_page()

    with pdf.table(
        headings_style=FontFace(emphasis="B", size_pt=18), num_heading_rows=2
    ) as table:
        # should be Helvetica bold size 18
        table.row().cell("Big Heading", colspan=3)
        second_header = table.row()
        # should be Helvetica bold size 14:
        second_header_style_1 = FontFace(size_pt=14)
        second_header.cell("First", style=second_header_style_1)
        # should be Times italic size 14
        second_header_style_2_3 = FontFace(family="times", emphasis="I", size_pt=14)
        second_header.cell("Second", style=second_header_style_2_3)
        second_header.cell("Third", style=second_header_style_2_3)
        # should be helvetica normal size 10
        table.row(("Some", "Normal", "Data"))

    assert_pdf_equal(pdf, HERE / "table_with_heading_style_overrides.pdf", tmp_path)


def test_table_with_set_fill_color(tmp_path):  # issue 963
    pdf = FPDF()
    pdf.set_font("helvetica", size=10)
    pdf.add_page()
    with pdf.table(first_row_as_headings=False) as table:
        row = table.row()
        pdf.set_fill_color(200)
        pdf.set_fill_color(200, 200, 200)
        row.cell("Hello")
    assert_pdf_equal(pdf, HERE / "table_with_set_fill_color.pdf", tmp_path)


def test_table_with_fill_color_set_beforehand(tmp_path):  # issue 932
    pdf = FPDF()
    pdf.set_font("Helvetica")
    pdf.set_fill_color((126, 217, 87))  # green
    pdf.add_page()
    with pdf.table(
        cell_fill_color=(200, 200, 200),  # light grey
        cell_fill_mode="COLUMNS",
        headings_style=FontFace(fill_color=(255, 255, 255)),  # white
    ) as table:
        for i, data_row in enumerate(TABLE_DATA):
            if i == 2:
                style = FontFace(fill_color=(250, 128, 114))  # salmon
            else:
                style = None
            row = table.row(style=style)
            for j, datum in enumerate(data_row):
                if i == 2 and j == 2:
                    style = FontFace(fill_color=(50, 50, 50))  # very dark grey
                else:
                    style = None
                row.cell(datum, style=style)
    assert_pdf_equal(pdf, HERE / "table_with_fill_color_set_beforehand.pdf", tmp_path)


def test_table_with_links(tmp_path):  # issue 1031
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table() as table:
        for i, data_row in enumerate(TABLE_DATA):
            row = table.row()
            for j, datum in enumerate(data_row):
                if j == 2 and i > 0:
                    row.cell(text=datum, link="https://py-pdf.github.io/fpdf2/")
                else:
                    row.cell(datum)
    assert_pdf_equal(pdf, HERE / "table_with_links.pdf", tmp_path)


def test_table_with_varying_col_count(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica")
    # test table with reducing number of rows
    with pdf.table() as table:
        for i, data_row in enumerate(TABLE_DATA):
            subset = data_row[:-i] if i else data_row
            table.row(subset)
    pdf.ln(3)
    # table with less columns in first row
    with pdf.table(first_row_as_headings=False) as table:
        for i, data_row in enumerate(TABLE_DATA[1:], start=1):
            subset = data_row[:i]
            table.row(subset)

    assert_pdf_equal(pdf, HERE / "table_with_varying_col_count.pdf", tmp_path)


def test_table_cell_fill_mode(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica")
    light_sky_blue = (150, 200, 255)
    headings_style = FontFace(fill_color=128)  # grey
    for mode in ("ROWS", "COLUMNS", "EVEN_ROWS", "EVEN_COLUMNS"):
        pdf.cell(text=f"cell_fill_mode=TableCellFillMode.{mode}:")
        pdf.ln(10)
        with pdf.table(
            TABLE_DATA,
            headings_style=headings_style,
            cell_fill_mode=getattr(TableCellFillMode, mode),
            cell_fill_color=light_sky_blue,
        ):
            pass
        pdf.ln()
    assert_pdf_equal(pdf, HERE / "table_cell_fill_mode.pdf", tmp_path)


@pytest.mark.parametrize(
    "mode, expected_grid",
    [
        # one string per row i, one character per column j: X = filled
        (TableCellFillMode.NONE, ("...", "...", "...")),
        (TableCellFillMode.ALL, ("XXX", "XXX", "XXX")),
        (TableCellFillMode.ROWS, ("...", "XXX", "...")),
        (TableCellFillMode.COLUMNS, (".X.", ".X.", ".X.")),
        (TableCellFillMode.EVEN_ROWS, ("XXX", "...", "XXX")),
        (TableCellFillMode.EVEN_COLUMNS, ("X.X", "X.X", "X.X")),
    ],
)
def test_table_cell_fill_mode_should_fill_cell(mode, expected_grid):
    grid = tuple(
        "".join("X" if mode.should_fill_cell(i, j) else "." for j in range(3))
        for i in range(3)
    )
    assert grid == expected_grid


def test_table_cell_fill_mode_all_members_covered():
    for mode in TableCellFillMode:
        assert isinstance(mode.should_fill_cell(0, 0), bool)


def test_table_with_very_long_text():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica")
    with pytest.raises(ValueError) as error:
        with pdf.table() as table:
            row = table.row()
            row.cell(LOREM_IPSUM)
            # Adding columns to have the content of the 1st cell to overflow:
            row.cell("")
            row.cell("")
    assert (
        str(error.value)
        == "The row with index 0 is too high and cannot be rendered on a single page"
    )
    with pytest.raises(ValueError) as error:
        with pdf.table() as table:
            row = table.row()
            row.cell("")
            row.cell("")
            row.cell(LOREM_IPSUM)
    assert (
        str(error.value)
        == "The row with index 0 is too high and cannot be rendered on a single page"
    )


def test_table_cell_border_none(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border="None")
    assert_pdf_equal(pdf, HERE / "test_table_cell_border_none.pdf", tmp_path)


def test_table_cell_different_borders(tmp_path):
    pdf = FPDF()
    pdf.set_font("Times", size=20)
    pdf.add_page()
    pdf.cell(
        0,
        10,
        "border = left",
    )
    pdf.ln(20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border="left")
    pdf.add_page()
    pdf.cell(0, 10, "border = right")
    pdf.ln(20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border="right")
    pdf.add_page()
    pdf.cell(0, 10, "border = top")
    pdf.ln(20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border="top")
    pdf.add_page()
    pdf.cell(0, 10, "border = bottom")
    pdf.ln(20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border="bottom")
    pdf.add_page()
    pdf.cell(0, 10, "border = [left, right]")
    pdf.ln(20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border=3)
    pdf.add_page()
    pdf.cell(0, 10, "border =[left, top]")
    pdf.ln(20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border=5)
    pdf.add_page()
    pdf.cell(0, 10, "border =[left, bottom]")
    pdf.ln(20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border=9)
    pdf.add_page()
    pdf.cell(0, 10, "border =[right, top]")
    pdf.ln(20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border=6)
    pdf.add_page()
    pdf.cell(0, 10, "border =[right, bottom]")
    pdf.ln(20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border=10)
    pdf.add_page()
    pdf.cell(0, 10, "border =[top, bottom]")
    pdf.ln(20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border=12)
    pdf.add_page()
    pdf.cell(0, 10, "border =[left, right, top]")
    pdf.ln(20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border=7)
    pdf.add_page()
    pdf.cell(0, 10, "border =[left, right, bottom]")
    pdf.ln(20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border=11)
    pdf.add_page()
    pdf.cell(0, 10, "border =[left, right, top, bottom]")
    pdf.ln(20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border=15)
    assert_pdf_equal(pdf, HERE / "test_table_cell_different_borders.pdf", tmp_path)


def test_table_cell_border_all(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=20)
    with pdf.table(gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                print(datum, end=" ")
                row.cell(datum, border="all")
    assert_pdf_equal(pdf, HERE / "test_table_cell_border_all.pdf", tmp_path)


def test_table_cell_border_inherit(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=20)
    pdf.cell(0, 10, "border = 'inherit' and borders_layout = 'none'")
    pdf.ln(20)
    with pdf.table(borders_layout="none", gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border="inherit")
    pdf.add_page()
    pdf.cell(0, 10, "border = 'inherit' and borders_layout = 'all'")
    pdf.ln(20)
    with pdf.table(borders_layout="all", gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                print(datum, end=" ")
                row.cell(datum, border="inherit")
    pdf.add_page()
    pdf.cell(0, 10, "border = 'inherit' and borders_layout = 'horizontal_lines'")
    pdf.ln(20)
    with pdf.table(
        borders_layout="horizontal_lines", gutter_height=3, gutter_width=3
    ) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border="inherit")
    pdf.add_page()
    pdf.cell(0, 10, "border = 'inherit' and borders_layout = 'internal' ")
    pdf.ln(20)
    with pdf.table(borders_layout="internal", gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border="inherit")
    pdf.add_page()
    pdf.cell(0, 10, "border = 'inherit' and borders_layout = 'minimal'")
    pdf.ln(20)
    with pdf.table(borders_layout="minimal", gutter_height=3, gutter_width=3) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border="inherit")
    pdf.add_page()
    pdf.cell(0, 10, "border = 'inherit' and borders_layout = 'no_horizontal_lines'")
    pdf.ln(20)
    with pdf.table(
        borders_layout="no_horizontal_lines", gutter_height=3, gutter_width=3
    ) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border="inherit")
    pdf.add_page()
    pdf.cell(0, 10, "border = 'inherit' and borders_layout = 'single_top_line'")
    pdf.ln(20)
    with pdf.table(
        borders_layout="single_top_line", gutter_height=3, gutter_width=3
    ) as table:
        for data_row in TABLE_DATA:
            row = table.row()
            for datum in data_row:
                row.cell(datum, border="inherit")
    assert_pdf_equal(pdf, HERE / "test_table_cell_border_inherit.pdf", tmp_path)


def test_table_min_row_height(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=20)
    with pdf.table(min_row_height=30) as table:
        table.row(("A", "B"))
        table.row(("C", "D"), min_height=50)
    assert_pdf_equal(pdf, HERE / "table_min_row_height.pdf", tmp_path)


def test_table_with_repeated_headings_and_row_too_high_for_them(tmp_path):
    "A row too high to fit below the repeated headings is rendered whole, alone."
    pdf = FPDF(format=(100, 120))
    pdf.set_font("Times", size=12)
    pdf.add_page()
    with pdf.table(num_heading_rows=2, line_height=10, gutter_height=10) as table:
        table.row(("Heading 1", "Heading 2"))
        table.row(("Heading 3", "Heading 4"))
        table.row(("A", "B"))
        table.row(("C", "D"))
        table.row(("1\n2\n3\n4\n5\n6", "E"))
    assert pdf.pages_count == 2
    assert_pdf_equal(
        pdf,
        HERE / "table_with_repeated_headings_and_row_too_high_for_them.pdf",
        tmp_path,
    )


@pytest.mark.parametrize("value", [0, 42, 2.5, Decimal("1.20")])
def test_table_numeric_cell_text(value):
    def render(text):
        pdf = FPDF()
        pdf.set_creation_date(EPOCH)
        pdf.add_page()
        pdf.set_font("helvetica", size=12)
        with pdf.table(first_row_as_headings=False) as table:
            table.row().cell(text)
            table.row((text, "other"))
        return pdf.output()

    assert render(value) == render(str(value))


@pytest.mark.parametrize("cell_fill_color", (0, "#000", (0, 0, 0)))
def test_table_with_black_cell_fill_color(cell_fill_color):
    pdf = FPDF()
    pdf.compress = False
    pdf.set_font("helvetica")
    pdf.add_page()
    pdf.set_fill_color(255, 0, 0)
    with pdf.table(
        cell_fill_color=cell_fill_color,
        cell_fill_mode="ALL",
        first_row_as_headings=False,
    ) as table:
        table.row(["a", "b"])
    contents = bytes(pdf.pages[1].contents)
    assert contents.count(b"q 0 g ") == 2


def test_table_with_rotated_headings(tmp_path):
    "cf. https://github.com/py-pdf/fpdf2/issues/1140"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    with pdf.table(col_widths=(40, 10, 10, 10, 25), text_align="CENTER") as table:
        row = table.row()
        row.cell("Name", v_align="BOTTOM")
        row.cell("Vegetarian menu", rotate=90, v_align="BOTTOM")
        row.cell("Needs a parking space", rotate=90)
        row.cell("Paid", rotate=-90, v_align="TOP")
        row.cell("Number of\nnights", rotate=-90)
        table.row(("Jules Smith", "x", "", "x", "2"))
        table.row(("Mary Ramos", "", "x", "", "3"))
    assert_pdf_equal(pdf, HERE / "table_with_rotated_headings.pdf", tmp_path)


def test_table_with_rotated_cells_alignment(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)
    for v_align in ("TOP", "MIDDLE", "BOTTOM"):
        for rotate in (90, -90):
            with pdf.table(
                first_row_as_headings=False,
                markdown=True,
                min_row_height=36,
                padding=(0, 2, 5, 0),
                v_align=v_align,
            ) as table:
                row = table.row()
                for align in ("LEFT", "CENTER", "RIGHT", "JUSTIFY"):
                    row.cell(f"**{align}**\n{v_align}: {rotate}", align, rotate=rotate)
                row.cell("Not rotated")
            pdf.ln(3)
    assert_pdf_equal(pdf, HERE / "table_with_rotated_cells_alignment.pdf", tmp_path)


def test_table_with_rotated_cells_and_spans(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pdf.table(
        col_widths=(10, 30, 30), gutter_height=2, gutter_width=2, num_heading_rows=1
    ) as table:
        table.row(("", "Item", "Price"))
        row = table.row()
        row.cell("Fruits and vegetables", rotate=90, rowspan=2, align="CENTER")
        row.cell("Apple")
        row.cell("1")
        table.row(("Leek", "2"))
        row = table.row()
        row.cell("Two columns", rotate=-90, colspan=2, align="CENTER")
        row.cell("3")
    assert_pdf_equal(pdf, HERE / "table_with_rotated_cells_and_spans.pdf", tmp_path)


def test_table_with_rotated_markdown_list(tmp_path):
    "The markers must be next to their items, whatever the vertical alignment"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=16)
    with pdf.table(first_row_as_headings=False, markdown=True) as table:
        for v_align in ("TOP", "MIDDLE", "BOTTOM"):
            row = table.row(min_height=50, v_align=v_align)
            row.cell("- one\n- __twenty-two__", rotate=90)
            row.cell("- one\n- __twenty-two__", rotate=-90)
    assert_pdf_equal(pdf, HERE / "table_with_rotated_markdown_list.pdf", tmp_path)


@pytest.mark.parametrize("rotate", (90, -90))
def test_table_with_rotated_cell_without_enough_width(rotate):
    "The lines must fit in the width of the cell, but not the spacing around them"
    pdf = FPDF(unit="pt")
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.c_margin = 1
    # 3 lines with a line height of 24, and the margins: 2 * 24 + 12 + 2 * 1 = 62
    with pdf.table(col_widths=(62, 63), width=125) as table:
        table.row().cell("ABC\nDEF\nGHI", rotate=rotate)
    position = (pdf.x, pdf.y, pdf.l_margin)
    with pytest.raises(FPDFException) as error:
        with pdf.table(col_widths=(61, 64), width=125) as table:
            table.row().cell("ABC\nDEF\nGHI", rotate=rotate)
    assert (
        str(error.value)
        == "Not enough horizontal space to render the lines of a rotated text"
    )
    # the position on the page and the margins are not altered by the error:
    assert (pdf.x, pdf.y, pdf.l_margin) == position


def test_table_with_rotated_cell_as_wide_as_its_lines():
    "Rounding errors must not make the lines too wide for the cell"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    pdf.c_margin = 0
    with pdf.table(width=5 * pdf.font_size, first_row_as_headings=False) as table:
        table.row().cell("i\ni\ni", rotate=90)
    assert pdf.pages[1].contents.count(b"(i) Tj") == 3


@pytest.mark.parametrize("rotate", (90, -90))
def test_table_with_negative_char_spacing_in_rotated_cell(rotate):
    "The beginning of the text is longer than the whole text"
    pdf = FPDF(unit="pt")
    pdf.add_page()
    pdf.set_font("Helvetica", size=8)
    pdf.set_char_spacing(-2)
    with pdf.table(first_row_as_headings=False) as table:
        table.row().cell("Wi", rotate=rotate)
    assert b"(Wi) Tj" in pdf.pages[1].contents
    pdf.set_char_spacing(-20)
    with pdf.table(first_row_as_headings=False, padding=1) as table:
        table.row().cell("Wi", rotate=rotate)
        table.row().cell("Next")
    y1, y2 = (y for _, y in table.row_positions)
    assert y2 == y1 + 2


@pytest.mark.parametrize("text", ("foo bar\u00ad", "Vegetar\u00adi", "Total\u00ad."))
def test_table_with_soft_hyphen_in_rotated_cell(text):
    "Soft hyphens are ignored, as the lines are never broken automatically"
    documents = []
    for cell_text in (text, text.replace("\u00ad", "")):
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", size=12)
        with pdf.table(first_row_as_headings=False) as table:
            table.row().cell(cell_text, rotate=90)
        documents.append(pdf.pages[1].contents)
    assert documents[0] == documents[1]


def test_table_with_rotated_cells_in_unbreakable_block():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.set_y(pdf.page_break_trigger - 60)
    with pdf.unbreakable() as doc:
        with doc.table(first_row_as_headings=False) as table:
            for _ in range(2):
                table.row().cell("A long rotated text", rotate=90)
    assert pdf.pages_count == 2
    assert b"Tj" not in pdf.pages[1].contents
    assert pdf.pages[2].contents.count(b"Tj") == 2


def test_table_with_rotated_cells_and_page_break():
    "A row with rotated text is moved as a whole on the next page"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.set_y(pdf.page_break_trigger - 40)
    with pdf.table(first_row_as_headings=False) as table:
        table.row(("A", "B"))
        row = table.row()
        # its lines are too many to fit on the 1st page if they were not rotated:
        row.cell("\n".join("abcde"), rotate=90)
        row.cell("C")
        row = table.row()
        row.cell("A text longer than the space left", rotate=90)
        row.cell("D")
    assert [page for page, _ in table.row_positions] == [1, 1, 2]
    assert pdf.pages_count == 2


@pytest.mark.parametrize("rotate", (90, -90))
def test_table_with_text_shaping_in_rotated_cell(rotate):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(fname=HERE / "../fonts/DejaVuSans.ttf")
    pdf.set_font("DejaVuSans", size=12)
    pdf.set_text_shaping(True)
    with pdf.table(first_row_as_headings=False) as table:
        table.row().cell("Office AVATAR", rotate=rotate)
        table.row().cell("Office", rotate=rotate)
    y1, y2 = (y for _, y in table.row_positions)
    expected_height = pdf.get_string_width("Office AVATAR") + 2 * pdf.c_margin
    assert y2 - y1 == pytest.approx(expected_height, abs=0.001)


def test_table_with_rotated_cell_too_high():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pytest.raises(ValueError) as error:
        with pdf.table(first_row_as_headings=False) as table:
            table.row().cell("Longer than the page " * 10, rotate=90)
    assert (
        str(error.value)
        == "The row with index 0 is too high and cannot be rendered on a single page"
    )


@pytest.mark.parametrize("rotate", (90, -90))
@pytest.mark.parametrize("v_align, y", (("TOP", 22), ("MIDDLE", 40), ("BOTTOM", 58)))
def test_table_with_link_in_rotated_cell(rotate, v_align, y):
    "The clickable area covers the text as it is displayed, and stays in the cell"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    text = "fpdf2"
    pdf.set_y(20)
    # the line height is lower than the font size of the cell:
    with pdf.table(
        first_row_as_headings=False, line_height=8, padding=2, v_align=v_align
    ) as table:
        row = table.row(min_height=40)
        row.cell(
            text,
            align="LEFT",
            link="https://py-pdf.github.io",
            rotate=rotate,
            style=FontFace(size_pt=36),
        )
        row.cell("Not rotated")
    pdf.set_font_size(36)
    text_length = pdf.get_string_width(text)
    top = {"TOP": y, "MIDDLE": y - text_length / 2, "BOTTOM": y - text_length}[v_align]
    center = pdf.l_margin + 2 + 36 / pdf.k / 2
    (link,) = pdf.pages[1].annots
    rect = [float(value) for value in re.findall(r"[\d.]+", link.rect)]
    assert rect == pytest.approx(
        [
            center * pdf.k - 18,
            pdf.h_pt - (top + text_length) * pdf.k,
            center * pdf.k + 18,
            pdf.h_pt - top * pdf.k,
        ],
        abs=0.02,
    )


@pytest.mark.parametrize("rotate", (90, -90))
def test_table_with_highlighted_rotated_cell(rotate):
    "The areas highlighted cover the lines as they are displayed, after the rotation"
    pdf = FPDF(unit="pt")
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pdf.highlight("Note", type="StrikeOut"):
        with pdf.table(
            first_row_as_headings=False, line_height=20, padding=5, v_align="TOP"
        ) as table:
            table.row(min_height=100).cell("Rotate\nme", align="LEFT", rotate=rotate)
    (highlight,) = pdf.pages[1].annots
    quad_points = [float(n) for n in re.findall(r"[\d.]+", highlight.quad_points)]
    x, top = pdf.l_margin + 5, pdf.h - pdf.t_margin - 5
    expected = []
    for text, left in zip(
        ("Rotate", "me"), (x, x + 20) if rotate == 90 else (x + 20, x)
    ):
        right, bottom = left + 12, top - pdf.get_string_width(text)
        # corners in the direction of the text: top left, top right, bottom left, bottom right
        if rotate == 90:
            expected += [left, bottom, left, top, right, bottom, right, top]
        else:
            expected += [right, top, right, bottom, left, top, left, bottom]
    assert quad_points == pytest.approx(expected, abs=0.02)


@pytest.mark.parametrize("rotate", (90, -90))
def test_table_with_soft_hyphen_in_link_of_rotated_cell(rotate):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pdf.table(first_row_as_headings=False, markdown=True) as table:
        table.row().cell("[Label](https://example.com/a\u00adb)", rotate=rotate)
    (link,) = pdf.pages[1].annots
    assert "a\u00adb" in link.a.uri


@pytest.mark.parametrize("rotate", (45, 180, 270))
def test_table_with_unsupported_rotation(rotate):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pdf.table() as table:
        row = table.row()
        with pytest.raises(ValueError) as error:
            row.cell("A", rotate=rotate)
    assert (
        str(error.value)
        == f"Invalid value provided rotate={rotate}: only 0, 90 & -90 are supported"
    )


def test_table_with_rotated_image():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pdf.table() as table:
        row = table.row()
        with pytest.raises(NotImplementedError):
            row.cell(
                img=HERE / "../image/image_types/insert_images_insert_png.png",
                rotate=90,
            )


def test_table_cell_with_zero_and_image():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=12)
    with pytest.raises(NotImplementedError):
        with pdf.table() as table:
            table.row().cell(
                0, img=HERE.parent / "image/image_types/insert_images_insert_png.png"
            )


def test_table_with_gutter_height_and_page_break():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pdf.table(gutter_height=4) as table:
        table.row(("Heading 1", "Heading 2"))
        for i in range(40):
            table.row((f"Row {i}", "Value"))
    # each row starts low enough on its page for the whole row to fit:
    row_height = table.row_positions[2][1] - table.row_positions[1][1] - 4
    for page, y in table.row_positions:
        assert y + row_height <= pdf.page_break_trigger, f"row on page {page} at {y=}"
    # and the headings are repeated on top of the second page:
    assert "(Heading 1) Tj" in pdf.pages[2].contents.decode("latin-1")


def test_table_gutter_keeps_heading_with_first_row():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    # Two 8 mm rows fit in the remaining 18 mm, but not their 4 mm gutter.
    pdf.set_y(pdf.page_break_trigger - 18)
    with pdf.table(line_height=8, gutter_height=4) as table:
        table.row(("Heading",))
        table.row(("Value",))
    assert [page for page, _ in table.row_positions] == [2, 2]


def test_table_heading_with_rowspan_fits_at_the_bottom_of_the_page():
    "The height of the rows merged in the headings must not be counted twice"
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    pdf.set_y(pdf.page_break_trigger - 35)
    rows = [["Item", "Stock"], [TableSpan.ROW, "Qty"], ["Apples", "4"]]
    with pdf.table(rows, num_heading_rows=2, line_height=10):
        pass
    assert pdf.page == 1


@pytest.mark.parametrize("y", [10, 100])
def test_table_row_too_high_to_follow_the_heading_leaves_no_blank_page(y):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    pdf.set_y(y)
    with pdf.table(line_height=10) as table:
        table.row(["Heading"])
        table.row(["\n".join("x" * 26)])  # fits in a page, but not below the heading
    assert [page for page, _ in table.row_positions] == [1, 2]
    assert len(pdf.pages) == 2


@pytest.mark.parametrize(
    "v_align, expected", [("top", "T"), ("Middle", "M"), ("bottom", "B")]
)
def test_table_v_align_in_any_case(v_align, expected, tmp_path):
    def render(value):
        pdf = FPDF()
        pdf.set_font("helvetica", size=12)
        pdf.add_page()
        with pdf.table(v_align=value) as table:
            row = table.row()
            row.cell("a")
            row.cell("b\nb\nb")
        return pdf

    assert_pdf_equal(render(v_align), render(VAlign[expected]), tmp_path)
