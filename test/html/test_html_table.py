from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from fpdf import FPDF, FPDFException, HTML2FPDF, TextStyle
from fpdf.actions import URIAction
from fpdf.table import Table
from test.conftest import EPOCH, assert_pdf_equal
from test.table.test_table import MULTILINE_TABLE_DATA

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


def test_html_table_simple(tmp_path):
    pdf = FPDF()
    pdf.set_font_size(30)
    pdf.add_page()
    pdf.write_html("""<table><thead><tr>
        <th width="25%">left</th><th width="50%">center</th><th width="25%">right</th>
    </tr></thead><tbody><tr>
        <td>1</td><td>2</td><td>3</td>
    </tr><tr>
        <td>4</td><td>5</td><td>6</td>
    </tr></tbody></table>""")
    assert_pdf_equal(pdf, HERE / "html_table_simple.pdf", tmp_path)


def test_html_table_link_does_not_leak_to_adjacent_cells():
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<table><tr><td><a href="https://example.com">Example</a></td>'
        "<td>Plain</td></tr></table>"
    )

    annotations = pdf.pages[1].annots
    assert annotations is not None
    assert len(annotations) == 1
    action = annotations[0].a
    assert isinstance(action, URIAction)
    assert action.uri == "https://example.com"


def test_html_table_line_separators(tmp_path):
    pdf = FPDF()
    pdf.set_font_size(30)
    pdf.add_page()
    pdf.write_html(
        """<table><thead><tr>
        <th width="25%">left</th><th width="50%">center</th><th width="25%">right</th>
    </tr></thead><tbody><tr>
        <td>1</td><td>2</td><td>3</td>
    </tr><tr>
        <td>4</td><td>5</td><td>6</td>
    </tr></tbody></table>""",
        table_line_separators=True,
    )
    assert_pdf_equal(pdf, HERE / "html_table_line_separators.pdf", tmp_path)


def test_html_table_th_inside_tr_issue_137(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""<table border="1">
    <tr>
        <th width="40%">header1</th>
        <th width="60%">header2</th>
    </tr>
    <tr>
        <th>value1</th>
        <td>value2</td>
    </tr>
</table>""")
    assert_pdf_equal(pdf, HERE / "html_table_th_inside_tr_issue_137.pdf", tmp_path)


def test_html_table_with_border(tmp_path):
    pdf = FPDF()
    pdf.set_font_size(30)
    pdf.add_page()
    pdf.write_html("""<table border="1"><thead><tr>
        <th width="25%">left</th><th width="50%">center</th><th width="25%">right</th>
    </tr></thead><tbody><tr>
        <td>1</td><td>2</td><td>3</td>
    </tr><tr>
        <td>4</td><td>5</td><td>6</td>
    </tr></tbody></table>""")
    assert_pdf_equal(pdf, HERE / "html_table_with_border.pdf", tmp_path)


def test_html_table_with_img(caplog, tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""<table>
        <tr>
            <td width="50%">
                <img src="{}/test/image/png_images/affc57dfffa5ec448a0795738d456018.png" height="235" width="435"/>
            </td>
            <td width="50%">
                <img src="{}/test/image/image_types/insert_images_insert_png.png" height="162" width="154"/>
            </td>
        </tr>
    </table>""".replace("{}", str(ROOT)))
    assert_pdf_equal(pdf, HERE / "html_table_with_img.pdf", tmp_path)
    assert 'Ignoring unsupported "width" / "height" set on <img> element' in caplog.text


def test_html_table_with_img_without_explicit_dimensions(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""<table>
        <tr>
            <td width="50%">
                <img src="{}/test/image/png_images/affc57dfffa5ec448a0795738d456018.png"/>
            </td>
            <td width="50%">
                <img src="{}/test/image/image_types/insert_images_insert_png.png"/>
            </td>
        </tr>
    </table>""".replace("{}", str(ROOT)))
    assert_pdf_equal(
        pdf,
        HERE / "html_table_with_img_without_explicit_dimensions.pdf",
        tmp_path,
    )


@pytest.mark.parametrize("row_or_cell", ["tr", "td"])
def test_html_table_unknown_align_is_ignored(tmp_path, row_or_cell):
    "Like browsers, an align value that is not supported, such as middle, is ignored."
    tr_attr = ' align="middle"' if row_or_cell == "tr" else ""
    td_attr = ' align="middle"' if row_or_cell == "td" else ""
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(f"<table><tr{tr_attr}><td{td_attr}>a</td><td>b</td></tr></table>")
    expected = FPDF()
    expected.add_page()
    expected.write_html("<table><tr><td>a</td><td>b</td></tr></table>")
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize("row_or_cell", ["tr", "th"])
def test_html_table_unknown_align_keeps_th_centered(tmp_path, row_or_cell):
    "An ignored align value keeps the default centered alignment of <th> cells."
    tr_attr = ' align="middle"' if row_or_cell == "tr" else ""
    th_attr = ' align="middle"' if row_or_cell == "th" else ""
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        f"<table><tr{tr_attr}><th{th_attr}>header</th><th>b</th></tr>"
        "<tr><td>c</td><td>d</td></tr></table>"
    )
    expected = FPDF()
    expected.add_page()
    expected.write_html(
        "<table><tr><th>header</th><th>b</th></tr><tr><td>c</td><td>d</td></tr></table>"
    )
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_table_with_imgs_captions_and_colspan(caplog, tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""<table border="0">
        <tr>
            <td colspan="2" align="center"><b>Side by side centered pictures and captions</b></td>
        </tr>
        <tr>
            <td width="50%" align="center"><img src="{}/docs/fpdf2-logo.png"/></td>
            <td width="50%" align="center"><img src="{}/docs/fpdf2-logo.png"/></td>
        </tr>
        <tr>
            <td width="50%" align="center">left caption</td>
            <td width="50%" align="center">right caption</td>
        </tr>
    </table>""".replace("{}", str(ROOT)))
    assert_pdf_equal(
        pdf, HERE / "html_table_with_imgs_captions_and_colspan.pdf", tmp_path
    )
    assert (
        'Ignoring width="50%" specified on a <td> that is not in the first <tr>'
        in caplog.text
    )


def test_html_table_with_empty_cell_contents(tmp_path):  # issue 349
    pdf = FPDF()
    pdf.set_font_size(30)
    pdf.add_page()
    # Reference table cells positions:
    pdf.write_html("""<table><thead><tr>
        <th width="25%">left</th><th width="50%">center</th><th width="25%">right</th>
    </tr></thead><tbody><tr>
        <td>1</td><td>2</td><td>3</td>
    </tr><tr>
        <td>4</td><td>5</td><td>6</td>
    </tr></tbody></table>""")
    # Table with empty cells:
    pdf.write_html("""<table><thead><tr>
        <th width="25%">left</th><th width="50%">center</th><th width="25%">right</th>
    </tr></thead><tbody><tr>
        <td>1</td><td></td><td>3</td>
    </tr><tr>
        <td></td><td>5</td><td></td>
    </tr></tbody></table>""")
    assert_pdf_equal(pdf, HERE / "html_table_with_empty_cell_contents.pdf", tmp_path)


def test_html_table_with_bgcolor(tmp_path):  # issue-512
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""<table>
    <thead>
        <tr>
            <th width="25%">Career</th>
            <th width="75%">Quote</th>
        </tr>
    </thead>
    <tbody>
        <tr bgcolor="grey"><td>Engineer</td><td>The engineer has been, and is, a maker of history.</td></tr>
        <tr bgcolor="white"><td>Developer</td><td>Logical thinking, passion and perseverance is the paint on your palette.</td></tr>
        <tr bgcolor="grey"><td>Analyst</td><td>Seeing what other people can't see gives you great vision.</td></tr>
        <tr bgcolor="white"><td><i>None of the above</i></td><td>I'm sorry. We could not find a quote for your job.</td></tr>
    </tbody>
</table>""")
    assert_pdf_equal(pdf, HERE / "html_table_with_bgcolor.pdf", tmp_path)


def test_html_table_with_only_tds(tmp_path):  # issue-740
    pdf = FPDF()
    pdf.set_font_size(30)
    pdf.add_page()
    pdf.write_html("""<table><tr>
        <td>left</td><td>center</td><td>right</td>
    </tr><tr>
        <td>1</td><td>2</td><td>3</td>
    </tr><tr>
        <td>4</td><td>5</td><td>6</td>
    </tr></table>""")
    assert_pdf_equal(pdf, HERE / "html_table_with_only_tds.pdf", tmp_path)


def test_html_table_with_multi_lines_text(tmp_path):  # issue-91
    pdf = FPDF()
    pdf.set_font_size(30)
    pdf.add_page()
    pdf.write_html("""<table border="1"><thead><tr>
    <th width="30%">First name</th><th width="30%">Last name</th><th width="15%">Age</th><th width="25%">City</th>
</tr></thead><tbody><tr>
    <td>Jean Abdul William</td><td>Smith</td><td>34</td><td>San Juan</td>
</tr></tbody></table>""")
    assert_pdf_equal(pdf, HERE / "html_table_with_multi_lines_text.pdf", tmp_path)


def test_html_table_with_multiline_cells_and_split_over_page(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Times", size=16)
    html = "<table><thead><tr>"
    # pylint: disable=consider-using-join
    for cell_text in MULTILINE_TABLE_DATA[0]:
        html += f"\n<th>{cell_text}</th>"
    html += "\n</tr></thead><tbody>"
    for data_row in MULTILINE_TABLE_DATA[1:-1] + MULTILINE_TABLE_DATA[1:]:
        html += "\n<tr>"
        for cell_text in data_row:
            html += f"\n<td>{cell_text}</td>"
        html += "</tr>"
    html += "\n</tbody></table>"
    pdf.write_html(html)
    assert_pdf_equal(
        pdf, HERE / "html_table_with_multiline_cells_and_split_over_page.pdf", tmp_path
    )


def test_html_table_with_width_and_align(tmp_path):
    pdf = FPDF()
    pdf.set_font_size(24)
    pdf.add_page()
    pdf.write_html("""<table width=50% align=right><thead><tr>
        <th width="25%">left</th><th width="50%">center</th><th width="25%">right</th>
    </tr></thead><tbody><tr>
        <td>1</td><td>2</td><td>3</td>
    </tr><tr>
        <td>4</td><td>5</td><td>6</td>
    </tr></tbody></table>""")
    assert_pdf_equal(pdf, HERE / "html_table_with_width_and_align.pdf", tmp_path)


def test_html_table_invalid(caplog):
    pdf = FPDF()
    pdf.set_font_size(30)
    pdf.add_page()
    # OK with empty tables:
    pdf.write_html("<table></table>")
    pdf.write_html("<table><tr></tr></table>")
    pdf.write_html("<table><tr><td></td></tr></table>")
    # KO if some elements are missing:
    with pytest.raises(FPDFException) as error:
        pdf.write_html("<table><td></td></table>")
    assert str(error.value) == "Invalid HTML: <td> used outside any <tr>"
    with pytest.raises(FPDFException) as error:
        pdf.write_html("<table><th></th></table>")
    assert str(error.value) == "Invalid HTML: <th> used outside any <tr>"
    with pytest.raises(FPDFException) as error:
        pdf.write_html("<tr></tr>")
    assert str(error.value) == "Invalid HTML: <tr> used outside any <table>"
    assert caplog.text == ""


def test_html_table_with_nested_tags(tmp_path):  # issue 845
    pdf = FPDF()
    pdf.set_font_size(24)
    pdf.add_page()
    pdf.write_html("""<table><tr>
            <th>LEFT</th>
            <th>RIGHT <i>italics</i></th>
        </tr><tr>
            <td><font size=7>This is supported</font></td>
            <td>This <font size=20 color="red">is</font> <b>supported <i>as</i></b>
                <a href="https://py-pdf.github.io/fpdf2/">well</a>, m<sup>2</sup> &amp; H<sub>2</sub>O</td>
        </tr></table>""")
    assert_pdf_equal(pdf, HERE / "html_table_with_nested_tags.pdf", tmp_path)


@pytest.mark.parametrize("cell", ["td", "th"])
def test_html_table_nested_in_a_cell(cell):
    "A table inside a table cell is unsupported: this says so, like for other nested tags."
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(NotImplementedError) as error:
        pdf.write_html(
            f"<table><tr><{cell}><table><tr><td>inner</td></tr></table></{cell}></tr></table>"
        )
    assert (
        str(error.value)
        == f"Unsupported nested HTML tags inside <{cell}> element: <table>"
    )


def test_html_table_with_font_tags_used_to_set_text_color(tmp_path):  # issue 1013
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=8)
    pdf.write_html("""<table>
    <thead>
        <tr bgcolor="#711C45">
            <th width="25%"><font color="#711C45">Mark</font></th>
        </tr>
    </thead>
    <tbody>
        <tr bgcolor="#E4E4E4">
            <td align="center"><font color="#E4E4E4">less than 2</font></td>
        </tr>
    </tbody>
    </table>""")
    assert_pdf_equal(
        pdf,
        HERE / "html_table_with_font_tags_used_to_set_text_color.pdf",
        tmp_path,
    )


def test_html_table_with_data_that_contains_entity_names(tmp_path):  # issue 1010
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=8)
    pdf.write_html("""<table>
    <thead>
        <tr>
            <th>Value</th>
        </tr>
    </thead>
    <tbody>
        <tr>
            <td>Pi &lt; 22 &divide; 7</td>
        </tr>
    </tbody>
    </table>""")
    assert_pdf_equal(
        pdf,
        HERE / "html_table_with_data_that_contains_entity_names.pdf",
        tmp_path,
    )


def test_html_table_honoring_align(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""<table>
          <tr>
            <th align="right">Foo</th>
            <th align="center">Bar</th>
            <th align="left">Baz</th>
          </tr>
          <tr>
            <td align="right">Foo</td>
            <td align="center">Bar</td>
            <td align="left">Baz</td>
          </tr>
        </table>""")
    assert_pdf_equal(pdf, HERE / "html_table_honoring_align.pdf", tmp_path)


def test_html_table_with_null_text_in_span_cell(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        """<table border="1">
        <tr>
            <td rowspan=2></td>
            <td>cell 2</td>
            <td>cell 3</td>
        </tr>
        <tr>
            <td>cell 4</td>
            <td>cell 5</td>
        </tr>
        <tr>
            <td colspan=2></td>
            <td>cell 7</td>
        </tr>
    </table>
        """,
        table_line_separators=True,
    )
    assert_pdf_equal(
        pdf,
        HERE / "html_table_with_null_text_in_span_cell.pdf",
        tmp_path,
    )


def test_html_table_inside_paragraph(tmp_path):  # issue 1453
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        """
<h1>This is a &lt;h1&gt;</h1>
<p>This is a &lt;p&gt;</p>
Table outside paragraph:
<table>
 <tr><th>th1</th><th>th2</th></tr>
 <tr align="C"><td>td1</td><td>td2</td></tr>
</table>
<p>
  Table inside paragraph:
  <table>
   <tr><th>th1</th><th>th2</th></tr>
   <tr align="C"><td>td1</td><td>td2</td></tr>
  </table>
</p>""",
        tag_styles={
            "h1": TextStyle(font_size_pt=32),
            "p": TextStyle(font_size_pt=16),
        },
    )
    assert_pdf_equal(pdf, HERE / "html_table_inside_paragraph.pdf", tmp_path)


@pytest.mark.parametrize(
    "width_attr,expected_width",
    [
        ('width="100"', 100.0),
        ('width="96px"', 72.0),
        ('width=" 96 px "', 72.0),
        ('width="80pt"', 80.0),
        ('width="1in"', 72.0),
        ('width="25.4mm"', 72.0),
        ('width="50%"', 50.0),
    ],
)
def test_html_table_td_th_dimension_units(width_attr, expected_width):
    pdf = FPDF()
    pdf.add_page()
    parser = HTML2FPDF(pdf)
    parser.feed(
        f'<table><tr><th {width_attr}>Header</th><td width="100">Data</td></tr>'
    )
    # pylint: disable=protected-access
    assert parser.table._col_widths[0] == pytest.approx(expected_width)

    pdf2 = FPDF()
    pdf2.add_page()
    pdf2.write_html(
        f'<table><tr><th {width_attr}>Header</th><td width="100">Data</td></tr></table>'
    )
    assert len(pdf2.pages) == 1


@pytest.mark.parametrize(
    "table_attrs",
    [
        'width="300px"',
        'width="300pt"',
        'cellpadding="5px" cellspacing="2px"',
        'cellpadding=" 5 px "',
    ],
)
def test_html_table_dimension_units(table_attrs):
    pdf = FPDF()
    pdf.add_page()
    html = f"""
    <table {table_attrs}>
        <tr>
            <td>Cell</td>
        </tr>
    </table>
    """
    pdf.write_html(html)
    assert len(pdf.pages) == 1


def test_html_table_cellpadding_cellspacing_units():
    pdf = FPDF(unit="mm")
    pdf.add_page()
    parser = HTML2FPDF(pdf)
    parser.feed('<table cellpadding="72pt" cellspacing="36pt"><tr><td>Cell</td></tr>')
    # 72pt = 1 inch = 25.4mm; 36pt = 0.5 inch = 12.7mm
    # pylint: disable=protected-access
    assert parser.table._padding.top == pytest.approx(25.4)
    assert parser.table._gutter_width == pytest.approx(12.7)
    assert parser.table._gutter_height == pytest.approx(12.7)

    pdf2 = FPDF(unit="mm")
    pdf2.add_page()
    pdf2.write_html(
        '<table cellpadding="72pt" cellspacing="36pt"><tr><td>Cell</td></tr></table>'
    )
    assert len(pdf2.pages) == 1


@pytest.mark.parametrize("cellspacing", ["-2", "-2px"])
def test_html_table_negative_cellspacing_is_ignored(cellspacing):
    pdf = FPDF()
    pdf.add_page()
    parser = HTML2FPDF(pdf)
    parser.feed(f'<table cellspacing="{cellspacing}"><tr><td>Cell</td></tr>')
    # pylint: disable=protected-access
    assert parser.table._gutter_width == 0
    assert parser.table._gutter_height == 0


@pytest.mark.parametrize(
    "table_content",
    [
        '<tr><th width="invalid">Header</th><td width="100">Data</td></tr>',
        '<tr><th width="invalid">Header</th><td width="invalid">Data</td></tr>',
        '<tr><td width="invalid">Single cell</td></tr>',
        '<tr><th width="0">Header</th><td width="0">Data</td></tr>',
        '<tr><td width="0">Single cell</td></tr>',
        '<tr><th width="invalid">Header</th><td width="0">Data</td></tr>',
    ],
)
def test_html_table_invalid_or_zero_widths(table_content):
    pdf = FPDF()
    pdf.add_page()
    html = f"<table>{table_content}</table>"
    pdf.write_html(html)
    assert len(pdf.pages) == 1


@pytest.mark.parametrize(
    "table",
    [
        '<table width="{width}"><tr><td>a</td></tr></table>',
        '<table><tr><td width="{width}">a</td><td>b</td></tr></table>',
        '<table><tr><th width="{width}">a</th><td>b</td></tr></table>',
    ],
)
@pytest.mark.parametrize("width", ["x%", "%", "nan%", "inf%", "-inf%"])
def test_html_table_invalid_percentage_width(tmp_path, table, width):
    "An invalid percentage width is handled like any other invalid width."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(table.format(width=width))
    expected = FPDF()
    expected.add_page()
    expected.write_html(table.format(width="invalid"))
    assert_pdf_equal(pdf, expected, tmp_path)


SPAN_TABLES = {
    "colspan": "<table><tr><td{attr}>{text}</td><td>b</td></tr>"
    "<tr><td>c</td><td>d</td><td>e</td></tr></table>",
    "rowspan": "<table><tr><td{attr}>{text}</td><td>b</td></tr>"
    "<tr><td>c</td></tr></table>",
}


def render_span_table(span, attr, text):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(SPAN_TABLES[span].format(attr=attr, text=text))
    return pdf


@pytest.mark.parametrize("text", ["a", ""], ids=["cell", "empty_cell"])
@pytest.mark.parametrize("span", ["colspan", "rowspan"])
@pytest.mark.parametrize("value", ["+2", "2.5", "2abc", " 2"])
def test_html_table_span_leading_integer(tmp_path, span, value, text):
    "Like browsers, a span value is read from its leading integer."
    assert_pdf_equal(
        render_span_table(span, f' {span}="{value}"', text),
        render_span_table(span, f' {span}="2"', text),
        tmp_path,
    )


@pytest.mark.parametrize("text", ["a", ""], ids=["cell", "empty_cell"])
@pytest.mark.parametrize("span", ["colspan", "rowspan"])
@pytest.mark.parametrize("value", ["x", "-1", "0", "", None])
def test_html_table_invalid_span_counts_as_one(tmp_path, span, value, text):
    "Like browsers, a missing, invalid or zero colspan or rowspan spans a single cell."
    attr = f" {span}" if value is None else f' {span}="{value}"'
    assert_pdf_equal(
        render_span_table(span, attr, text),
        render_span_table(span, f' {span}="1"', text),
        tmp_path,
    )


@pytest.mark.parametrize("width", ["150%", "1000px", ' style="width: 120%"'])
def test_html_table_wider_than_the_page_uses_the_page_width(tmp_path, caplog, width):
    attribute = width if width.startswith(" ") else f' width="{width}"'
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(f"<table{attribute}><tr><td>a</td><td>b</td></tr></table>")
    assert "wider than the page" in caplog.text
    expected = FPDF()
    expected.add_page()
    expected.write_html('<table width="100%"><tr><td>a</td><td>b</td></tr></table>')
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize("width", ["-50%", "-10", "0", "0%", ' style="width: -50%"'])
def test_html_table_with_a_nonpositive_width_ignores_it(tmp_path, width):
    pdf = FPDF()
    pdf.add_page()
    attribute = width if width.startswith(" ") else f' width="{width}"'
    pdf.write_html(f"<table{attribute}><tr><td>a</td><td>b</td></tr></table>")
    expected = FPDF()
    expected.add_page()
    expected.write_html("<table><tr><td>a</td><td>b</td></tr></table>")
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize(
    "html, equivalent",
    [
        (
            '<table><tr><td rowspan="99">a</td><td>b</td></tr><tr><td>c</td></tr></table>',
            '<table><tr><td rowspan="2">a</td><td>b</td></tr><tr><td>c</td></tr></table>',
        ),
        (
            '<table><tr><td>a</td><td>b</td></tr><tr><td>c</td><td rowspan="3">d</td></tr></table>',
            "<table><tr><td>a</td><td>b</td></tr><tr><td>c</td><td>d</td></tr></table>",
        ),
    ],
)
def test_html_table_rowspan_past_the_last_row(tmp_path, html, equivalent):
    "Like browsers, a rowspan that goes past the last row stops at the last row."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    expected = FPDF()
    expected.add_page()
    expected.write_html(equivalent)
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize(
    "html, equivalent",
    [
        (
            (
                "<table><thead><tr><th rowspan='99'>A</th><th>B</th></tr></thead>"
                "<tbody><tr><td>C</td><td>D</td></tr></tbody></table>"
            ),
            (
                "<table><thead><tr><th rowspan='1'>A</th><th>B</th></tr></thead>"
                "<tbody><tr><td>C</td><td>D</td></tr></tbody></table>"
            ),
        ),
        (
            (
                "<table><tbody><tr><td rowspan='99'>A</td><td>B</td></tr><tr><td>C</td></tr></tbody>"
                "<tbody><tr><td>D</td><td>E</td></tr></tbody>"
                "<tfoot><tr><td rowspan='5'>F</td><td>G</td></tr></tfoot></table>"
            ),
            (
                "<table><tbody><tr><td rowspan='2'>A</td><td>B</td></tr><tr><td>C</td></tr></tbody>"
                "<tbody><tr><td>D</td><td>E</td></tr></tbody>"
                "<tfoot><tr><td rowspan='1'>F</td><td>G</td></tr></tfoot></table>"
            ),
        ),
        (
            (
                "<table><thead><tr><th rowspan='99'>A</th><th>B</th></tr></thead>"
                "<tr><td>C</td><td>D</td></tr></table>"
            ),
            (
                "<table><thead><tr><th rowspan='1'>A</th><th>B</th></tr></thead>"
                "<tr><td>C</td><td>D</td></tr></table>"
            ),
        ),
    ],
)
def test_html_table_rowspan_clamped_to_row_group(tmp_path, html, equivalent):
    "Oversized rowspans stop at the end of their containing row group."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    expected = FPDF()
    expected.add_page()
    expected.write_html(equivalent)
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize(
    "html, equivalent",
    [
        (
            '<table><tr><td width="50%">a</td><td>b</td></tr></table>',
            '<table><tr><td width="50%">a</td><td width="50%">b</td></tr></table>',
        ),
        (
            '<table><tr><td width="30%">a</td><td>b</td><td>c</td></tr></table>',
            '<table><tr><td width="30%">a</td><td width="35%">b</td><td width="35%">c</td></tr></table>',
        ),
        (
            '<table><tr><td>a</td><td width="25%">b</td></tr></table>',
            '<table><tr><td width="75%">a</td><td width="25%">b</td></tr></table>',
        ),
        (
            '<table><tr><th width="25%">a</th><th>b</th></tr><tr><td>1</td><td>2</td></tr></table>',
            '<table><tr><th width="25%">a</th><th width="75%">b</th></tr><tr><td>1</td><td>2</td></tr></table>',
        ),
        (
            '<table><tr><td width="100%">a</td><td>b</td></tr></table>',
            "<table><tr><td>a</td><td>b</td></tr></table>",
        ),
    ],
)
def test_html_table_cells_without_a_width_share_the_rest(tmp_path, html, equivalent):
    "Like browsers, cells of the first row without a width share the space the others leave."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    expected = FPDF()
    expected.add_page()
    expected.write_html(equivalent)
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_table_absolute_width_leaves_the_rest_to_the_other_cells(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html('<table><tr><td width="200">a</td><td>b</td></tr></table>')
    expected = FPDF()
    expected.add_page()
    rest = expected.epw * expected.k - 200
    expected.write_html(
        f'<table><tr><td width="200">a</td><td width="{rest}">b</td></tr></table>'
    )
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize(
    "html",
    [
        '<table><tr><td colspan="2" width="50%">a</td><td>b</td></tr><tr><td>c</td><td>d</td><td>e</td></tr></table>',
        '<table><tr><td colspan="2">a</td><td width="30%">b</td></tr><tr><td>c</td><td>d</td><td>e</td></tr></table>',
        '<table><tr><td colspan="2" width="50%">a</td><td width="50%">b</td></tr><tr><td>c</td><td>d</td><td>e</td></tr></table>',
    ],
    ids=["spanning-cell-has-width", "spanning-cell-has-none", "all-have-width"],
)
def test_html_table_widths_with_a_colspan_in_the_first_row(html):
    "A cell spanning several columns gives each of them a part of its width."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    pdf.output()


def test_html_table_widths_do_not_shrink_with_cellspacing(monkeypatch):
    "The cells without a width share what is left after the widths given and the gaps."
    widths = {}
    original = Table._get_col_width  # pylint: disable=protected-access

    def record(self, i, j, colspan=1):
        widths.setdefault(j, original(self, i, j, colspan))
        return widths[j]

    monkeypatch.setattr(Table, "_get_col_width", record)
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<table cellspacing="30"><tr><td width="200">a</td><td>b</td></tr></table>'
    )
    assert widths[0] * pdf.k == pytest.approx(200)
    assert sum(widths.values()) + 30 == pytest.approx(pdf.epw)


def _cells(monkeypatch, html):
    "The cells of the single row of a write_html() table"
    rows = []
    original_row = Table.row

    def row(self, *args, **kwargs):
        rows.append(original_row(self, *args, **kwargs))
        return rows[-1]

    monkeypatch.setattr(Table, "row", row)
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(f"<table><tr>{html}</tr></table>")
    assert len(rows) == 1
    return [cell for cell in rows[0].cells if hasattr(cell, "text")]


def _cell_texts(monkeypatch, html):
    "The text of the cells of the single row of a write_html() table"
    return [cell.text for cell in _cells(monkeypatch, html)]


@pytest.mark.parametrize(
    "html, texts",
    [
        ("<td>a<br>b</td><td>c</td>", ["a\nb", "c"]),
        ("<td>a<br/>b<br />c</td>", ["a\nb\nc"]),
        ("<td>a<br><br>b</td>", ["a\n\nb"]),
        ("<td><br>a</td>", ["\na"]),
        ("<td>a<br></td>", ["a"]),
        ("<th>a<br>b</th>", ["a\nb"]),
        ("<td><b>a<br>b</b></td>", ["a\nb"]),
        ('<td colspan="2">a<br>b</td>', ["a\nb"]),
    ],
)
def test_html_table_cell_with_br(monkeypatch, html, texts):
    "Like browsers, a <br> in a table cell starts a new line of the cell."
    assert _cell_texts(monkeypatch, html)[: len(texts)] == texts


def test_html_table_cell_with_br_renders():
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("<table><tr><td>a<br>b</td></tr></table>")
    page = PdfReader(BytesIO(pdf.output())).pages[0]
    text = page.extract_text()  # pylint: disable=no-member
    assert ["a", "b"] == text.split()


def _cell_runs(monkeypatch, html):
    "The parts of the text of the first cell, with their emphasis, size, color & link"
    cell = _cells(monkeypatch, html)[0]
    return [
        (
            run.text,
            run.font_face.emphasis.style,
            run.font_face.size_pt,
            run.font_face.color.serialize(),
            run.link,
        )
        for run in cell.text_runs
    ]


BLACK, RED, BLUE = "0 g", "1 0 0 rg", "0 0 1 rg"


@pytest.mark.parametrize(
    "html, runs",
    [
        (
            "<td><b>a</b><br>b</td>",
            [("a", "B", 12, BLACK, None), ("\nb", "", 12, BLACK, None)],
        ),
        (
            "<td>a<br><b>b</b></td>",
            [("a", "", 12, BLACK, None), ("\nb", "B", 12, BLACK, None)],
        ),
        (
            "<th>a <i>b</i></th>",
            [("a ", "B", 12, BLACK, None), ("b", "BI", 12, BLACK, None)],
        ),
        (
            '<td><font size="10" color="red">a</font>b</td>',
            [("a", "", 10, RED, None), ("b", "", 12, BLACK, None)],
        ),
        (
            '<td><a href="/first">First</a><br><a href="/second">Second</a></td>',
            [
                ("First", "U", 12, BLUE, "/first"),
                ("\nSecond", "U", 12, BLUE, "/second"),
            ],
        ),
        # like browsers, whitespaces are collapsed, but the ones between words are kept:
        (
            "<td>\n  <b> a </b>\n  <i> b</i>  c\n</td>",
            [
                ("a ", "B", 12, BLACK, None),
                ("b", "I", 12, BLACK, None),
                (" c", "", 12, BLACK, None),
            ],
        ),
    ],
)
def test_html_table_cell_with_several_styles_or_links(monkeypatch, html, runs):
    assert _cell_runs(monkeypatch, html) == runs


def test_html_table_cell_links_are_on_their_text():
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<table><tr><td>See <a href="https://a.org">A</a> or <a href="https://b.org">B</a>'
        "</td></tr></table>"
    )
    page = PdfReader(BytesIO(pdf.output())).pages[0]
    annots = [annot.get_object() for annot in page["/Annots"]]
    assert [annot["/A"]["/URI"] for annot in annots] == [
        "https://a.org",
        "https://b.org",
    ]
    assert annots[0]["/Rect"][2] < annots[1]["/Rect"][0]


@pytest.mark.parametrize(
    "tag", ["b", 'a href="https://example.org"', "sup", "sub", 'font color="red"']
)
def test_html_table_cell_with_unclosed_tag(tag):
    "Like browsers, a tag that is not closed in a cell has no effect on the next ones."
    pdf = FPDF()
    pdf.add_page()
    html = "<table><tr><td>{}<td>b</tr><tr><td>c <i>d</i></tr></table><p>after</p>"
    pdf.write_html(html.format(f"<{tag}>a"))
    expected = FPDF()
    expected.add_page()
    expected.write_html(html.format(f"<{tag}>a</{tag.split()[0]}>"))
    pdf.set_creation_date(EPOCH)
    expected.set_creation_date(EPOCH)
    assert pdf.output() == expected.output()


def test_html_table_cell_mixing_core_and_unicode_fonts():
    "The text of each font is only encoded with this font"
    pdf = FPDF()
    pdf.add_font("dejavu", fname=ROOT / "test/fonts/DejaVuSans.ttf")
    pdf.add_page()
    pdf.write_html(
        '<table><tr><td>A <font face="dejavu">\u03a9</font></td></tr></table>'
    )
    page = PdfReader(BytesIO(pdf.output())).pages[0]
    text = page.extract_text()  # pylint: disable=no-member
    assert text.split() == ["A", "\u03a9"]


@pytest.mark.parametrize("markup", ["a<p>b</p>", "<p>a</p><p>b</p>", "a<ul><li>b</ul>"])
def test_html_table_cell_with_several_blocks(markup):
    "Only inline tags are supported inside the text of a cell."
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(NotImplementedError) as error:
        pdf.write_html(f"<table><tr><td>{markup}</td></tr></table>")
    assert "Unsupported nested HTML tags inside <td> element" in str(error.value)


def test_html_table_cell_with_several_styles_and_page_break(tmp_path):
    pdf = FPDF(format=(100, 60))
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)
    row = (
        "<tr><td>A <b>bold</b> and <i>italic</i> text, <u>long</u> enough to be wrapped"
        '</td><td align="right"><s>12.00</s> <font color="#cc0000"><b>9.99</b></font></td></tr>'
    )
    pdf.write_html(f"<table border=1>{row * 5}</table><p>after <b>it</b></p>")
    assert_pdf_equal(
        pdf,
        HERE / "html_table_cell_with_several_styles_and_page_break.pdf",
        tmp_path,
    )


def test_html_table_cell_with_several_styles_and_text_shaping(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    fonts = HERE / "../fonts"
    pdf.add_font("DejaVu", fname=fonts / "DejaVuSans.ttf")
    pdf.add_font("DejaVu", style="B", fname=fonts / "DejaVuSans-Bold.ttf")
    pdf.set_font("DejaVu", size=12)
    pdf.set_text_shaping(True)
    pdf.write_html(
        """<table border="1"><tr>
            <td>السلام <b>عليكم</b> 123 <a href="https://a.org">عالم</a></td>
            <td>abc <b>שלום</b> def</td>
        </tr></table>""",
        font_family="DejaVu",
    )
    assert_pdf_equal(
        pdf,
        HERE / "html_table_cell_with_several_styles_and_text_shaping.pdf",
        tmp_path,
    )


@pytest.mark.parametrize(
    "html, texts",
    [
        (
            '<td><a href="/first">First</a><br><a href="/first">Second</a></td>',
            ["First\nSecond"],
        ),
        (
            '<td><font size="10">First</font><br><font size="10">Second</font></td>',
            ["First\nSecond"],
        ),
    ],
)
def test_html_table_cell_with_br_and_the_same_link_or_font(monkeypatch, html, texts):
    "Text after a <br> with the same link and style goes on in the same cell."
    assert _cell_texts(monkeypatch, html)[: len(texts)] == texts


@pytest.mark.parametrize(
    ("html", "text"),
    [
        ("<td>a<!-- note -->b</td>", "<td>ab</td>"),
        ("<td>a <!-- note --> b</td>", "<td>a  b</td>"),
        ("<td> a<!-- x --> <!-- y -->b <!-- z --></td>", "<td>a b</td>"),
        ("<th>Total<!-- 2026 --> (EUR)</th>", "<th>Total (EUR)</th>"),
        ("<td>A\n<!-- note -->B</td>", "<td>A\nB</td>"),
        ("<td>A<!-- note -->\nB</td>", "<td>A\nB</td>"),
        ("<td>A<!-- x -->\n<!-- y -->B</td>", "<td>A\nB</td>"),
        ("<td>&nbsp;<!-- x -->item</td>", "<td>&nbsp;item</td>"),
        ("<td>&nbsp;<!-- x --> <!-- y -->item</td>", "<td>&nbsp; item</td>"),
    ],
)
def test_html_table_cell_text_split_by_a_comment(html, text, tmp_path):
    "Like browsers, a comment in the text of a cell is not shown and the text goes on."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(f"<table><tr>{html}<td>next</td></tr></table>")
    expected = FPDF()
    expected.add_page()
    expected.write_html(f"<table><tr>{text}<td>next</td></tr></table>")
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize(
    "html_without_cell_end_tags",
    (
        "<table><tr><th>A<th>B</tr><tr><td><td>d</tr></table><p>after</p>",
        "<table><tr><th>A<th>B<tr><td><td>d</table><p>after</p>",
        "<table><tr><th>A</th><th>B</tr><tr><td></td><td>d</table><p>after</p>",
    ),
)
def test_html_table_without_cell_end_tags(html_without_cell_end_tags, caplog):
    # like in browsers, the end tag of a <td> or <th> is optional: a cell ends at the
    # start of the next cell or row, or at the end of its row or table. An empty cell
    # without its end tag was dropped, and text after the table failed with IndexError.
    def render(html_text):
        pdf = FPDF()
        pdf.set_creation_date(EPOCH)
        pdf.add_page()
        pdf.write_html(html_text)
        return bytes(pdf.output())

    assert render(html_without_cell_end_tags) == render(
        "<table><tr><th>A</th><th>B</th></tr><tr><td></td><td>d</td></tr></table>"
        "<p>after</p>"
    )
    assert "end tag" not in caplog.text


def test_html_table_thead_with_two_rows_and_rowspan(tmp_path):
    "Like browsers, every row of a <thead> is a heading row, repeated on each page."
    rows = "".join(
        f"<tr><td>Region {i}</td><td>{i}</td><td>{2 * i}</td></tr>" for i in range(60)
    )
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(f"""<table border="1">
  <thead>
    <tr><th rowspan="2">Region</th><th colspan="2">2026</th></tr>
    <tr><th>Q1</th><th>Q2</th></tr>
  </thead>
  <tbody>{rows}</tbody>
</table>""")
    assert pdf.pages_count == 2
    assert_pdf_equal(pdf, HERE / "html_table_thead_with_two_rows.pdf", tmp_path)


def test_html_table_thead_with_one_row_is_unchanged(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        "<table><thead><tr><th>a</th><th>b</th></tr></thead>"
        "<tbody><tr><td>1</td><td>2</td></tr></tbody></table>"
    )
    expected = FPDF()
    expected.add_page()
    expected.write_html(
        "<table><tr><th>a</th><th>b</th></tr><tr><td>1</td><td>2</td></tr></table>"
    )
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_table_thead_starting_with_a_td_keeps_its_heading_rows(tmp_path):
    "An explicit <thead> sets the heading rows, even if its first cell is a <td>."
    rows = "".join(f"<tr><td>Region {i}</td><td>{i}</td></tr>" for i in range(60))
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(f"""<table border="1">
  <thead>
    <tr><td>Sales</td><th>2026</th></tr>
    <tr><th>Region</th><th>Q1</th></tr>
  </thead>
  <tbody>{rows}</tbody>
</table>""")
    assert pdf.pages_count == 2
    assert_pdf_equal(pdf, HERE / "html_table_thead_starting_with_a_td.pdf", tmp_path)


def test_html_table_thead_with_cellspacing_on_several_pages(tmp_path):
    "Repeated heading rows keep the same cellspacing between them as on the 1st page."
    rows = "".join(
        f"<tr><td>Region {i}</td><td>{i}</td><td>{2 * i}</td></tr>" for i in range(25)
    )
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(f"""<table border="1" cellspacing="12">
  <thead>
    <tr><th rowspan="2">Region</th><th colspan="2">2026</th></tr>
    <tr><th>Q1</th><th>Q2</th></tr>
  </thead>
  <tbody>{rows}</tbody>
</table>""")
    assert pdf.pages_count == 2
    assert_pdf_equal(
        pdf, HERE / "html_table_thead_with_cellspacing_on_several_pages.pdf", tmp_path
    )


@pytest.mark.parametrize("next_section", ["tbody", "tfoot"])
def test_html_table_thead_without_end_tag(next_section, tmp_path):
    "</thead> can be omitted before <tbody> or <tfoot>: only the <thead> rows repeat."
    rows = "".join(f"<tr><td>Region {i}</td><td>{i}</td></tr>" for i in range(60))
    html = (
        "<table><thead><tr><th>Region</th><th>Value</th></tr>{}"
        f"<{next_section}>{rows}</{next_section}></table>"
    )
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html.format(""))
    assert pdf.pages_count == 2
    expected = FPDF()
    expected.add_page()
    expected.write_html(html.format("</thead>"))
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_table_with_linked_img():
    pdf = FPDF()
    pdf.set_font("helvetica")
    pdf.add_page()
    url = "https://py-pdf.github.io/fpdf2/"
    img = HERE.parent / "image/png_images/c636287a4d7cb1a36362f7f236564cef.png"
    pdf.write_html(
        f'<table><tr><td><a href="{url}"><img src="{img}"></a></td>'
        f'<td><img src="{img}"></td></tr></table>'
    )
    annots = PdfReader(BytesIO(pdf.output())).pages[0]["/Annots"]
    assert [annot.get_object()["/A"]["/URI"] for annot in annots] == [url]


@pytest.mark.parametrize("ext", ["png", "svg"])
def test_html_table_with_img_alt(ext):
    img = {
        "png": HERE.parent / "image/png_images/c636287a4d7cb1a36362f7f236564cef.png",
        "svg": HERE.parent / "svg/svg_sources/SVG_logo.svg",
    }[ext]
    pdf = FPDF()
    pdf.set_compression(False)
    pdf.add_page()
    pdf.write_html(
        f'<table><tr><td><img src="{img}" alt="Red &amp; blue"></td>'
        f'<td><img src="{img}" alt="Café"></td>'
        f'<td><img src="{img}" alt=""></td><td><img src="{img}"></td></tr></table>'
    )
    data = pdf.output()
    reader = PdfReader(BytesIO(data))
    # each image is described once, although table cells are rendered twice
    figures = reader.root_object["/StructTreeRoot"]["/K"][0]["/K"]
    assert [figure["/Alt"] for figure in figures] == ["Red & blue", "Café"]
    assert [figure["/K"] for figure in figures] == [[0], [1]]
    assert data.count(b"/MCID") == 2


@pytest.mark.parametrize(
    "align", ["middle", "justify", "bogus", "", "   ", "X", "X_CENTER"]
)
def test_html_table_invalid_align_is_ignored(align, tmp_path):
    def render(attributes):
        pdf = FPDF()
        pdf.set_font("helvetica", size=12)
        pdf.add_page()
        pdf.write_html(f'<table width="50%" {attributes}><tr><td>a</td></tr></table>')
        return pdf

    assert_pdf_equal(render(f'align="{align}"'), render(""), tmp_path)


@pytest.mark.parametrize(
    "rows",
    [
        '<tr><td colspan="1001">a</td></tr>',
        '<tr><th colspan="1001" width="100%">a</th></tr>',
        '<tr><td colspan="1000">a</td><td>b</td></tr>',
        '<tr><td>a</td></tr><tr><td colspan="1001"></td></tr>',
        '<tr><td rowspan="2">a</td></tr><tr><td colspan="1000">b</td></tr>',
    ],
)
def test_html_table_column_limit(rows):
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(FPDFException, match="at most 1000 columns"):
        pdf.write_html(f"<table>{rows}</table>")


def test_html_table_at_column_limit():
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html('<table><tr><td colspan="1000" width="100%">a</td></tr></table>')
    pdf.output()


@pytest.mark.parametrize("tag", ["td", "th"])
def test_html_table_cell_keeps_non_breaking_spaces(tag):
    pdf = FPDF()
    pdf.set_compression(False)
    pdf.set_font("helvetica", size=12)
    pdf.add_page()
    cell = f"<{tag}>\n  &nbsp;&nbsp;indented&nbsp;\n</{tag}>"
    pdf.write_html(f"<table><tr>{cell}</tr></table>")
    # non-breaking spaces are written as spaces in the PDF
    assert b"(  indented ) Tj" in bytes(pdf.pages[1].contents)


@pytest.mark.parametrize(
    "html, texts",
    [
        ("<td>&nbsp;<b>item</b></td>", [b"( ) Tj", b"(item) Tj"]),
        ("<td>&nbsp; <i>item</i></td>", [b"(  ) Tj", b"(item) Tj"]),
        ("<td>&nbsp;<p>item</p></td>", [b"( item) Tj"]),
    ],
)
def test_html_table_cell_keeps_non_breaking_spaces_before_a_tag(html, texts):
    pdf = FPDF()
    pdf.set_compression(False)
    pdf.set_font("helvetica", size=12)
    pdf.add_page()
    pdf.write_html(f"<table><tr>{html}</tr></table>")
    content = bytes(pdf.pages[1].contents)
    for text in texts:
        assert text in content


@pytest.mark.parametrize("cell", ["&nbsp;{img}", "{img}&nbsp;"])
def test_html_table_cell_with_img_and_non_breaking_space(cell, tmp_path):
    img = f'<img src="{HERE.parent / "image/png_images/c636287a4d7cb1a36362f7f236564cef.png"}">'

    def render(content):
        pdf = FPDF()
        pdf.set_font("helvetica", size=12)
        pdf.add_page()
        pdf.write_html(f"<table><tr><td>{content}</td></tr></table>")
        return pdf

    assert_pdf_equal(render(cell.format(img=img)), render(img), tmp_path)
