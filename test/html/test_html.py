import logging
import re
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from fpdf import FPDF, FontFace, HTMLMixin, TextStyle, TitleStyle
from fpdf.drawing import DeviceRGB
from fpdf.errors import FPDFException, PDFAComplianceError
from fpdf.html import ol_prefix, ul_prefix
from fpdf.text_region import Paragraph
from fpdf.util import int_to_letters
from test.conftest import assert_pdf_equal, LOREM_IPSUM, assert_same_file

HERE = Path(__file__).resolve().parent
FONT_DIR = HERE / ".." / "fonts"


def test_html_images(tmp_path):
    pdf = FPDF()
    pdf.add_page()

    initial = 10
    mm_after_image = initial + 300 / pdf.k
    assert round(pdf.get_x()) == 10
    assert round(pdf.get_y()) == 10
    assert round(pdf.w) == 210

    img_path = HERE.parent / "image/png_images/c636287a4d7cb1a36362f7f236564cef.png"
    pdf.write_html(
        f"<center><img src=\"{img_path}\" height='300' width='300'></center>"
    )
    # Unable to text position of the image as write html moves to a new line after
    # adding the image but it can be seen in the resulting html_images.pdf file.
    assert round(pdf.get_x()) == 10
    assert pdf.get_y() == pytest.approx(mm_after_image, abs=0.01)

    assert_pdf_equal(pdf, HERE / "html_images.pdf", tmp_path)


def test_html_features(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("<p><b>hello</b> world. i am <i>tired</i>.</p>")
    pdf.write_html("<p><u><b>hello</b> world. i am <i>tired</i>.</u></p>")
    pdf.write_html("<p><u><strong>hello</strong> world. i am <em>tired</em>.</u></p>")
    pdf.write_html('<p><a href="https://github.com">github</a></p>')
    pdf.write_html('<p align="right">right aligned text</p>')
    pdf.write_html("<p>i am a paragraph <br />in two parts.</p>")
    pdf.write_html('<font color="#00ff00"><p>hello in green</p></font>')
    pdf.write_html('<font size="7"><p>hello small</p></font>')
    pdf.write_html('<font face="helvetica"><p>hello helvetica</p></font>')
    pdf.write_html('<font face="times"><p>hello times</p></font>')
    pdf.write_html("<h1>h1</h1>")
    pdf.write_html("<h2>h2</h2>")
    pdf.write_html("<h3>h3</h3>")
    pdf.write_html("<h4>h4</h4>")
    pdf.write_html("<h5>h5</h5>")
    pdf.write_html("<h6>h6</h6>")
    pdf.write_html("<p>Rendering two &lt;hr&gt; tags:</p>")
    pdf.write_html('<hr style="width: 50%">')
    pdf.write_html("<hr>")
    # Now inserting <br> tags until a page jump is triggered:
    for _ in range(24):
        pdf.write_html("<br>")
    pdf.write_html("<pre>i am preformatted text.</pre>")
    pdf.write_html("<blockquote>hello blockquote</blockquote>")
    pdf.write_html("<ul><li>li1</li><li>another</li><li>l item</li></ul>")
    pdf.write_html("<ol><li>li1</li><li>another</li><li>l item</li></ol>")
    pdf.write_html("<dl><dt>description title</dt><dd>description details</dd></dl>")
    pdf.write_html("<br><br>")
    pdf.write_html(
        "<table>"
        "  <thead>"
        "    <tr>"
        '      <th  width="30%">ID</th>'
        '      <th  width="70%">Name</th>'
        "    </tr>"
        "  </thead>"
        "  <tbody>"
        "    <tr>"
        "      <td>1</td>"
        "      <td>Alice</td>"
        "    </tr>"
        "    <tr>"
        "      <td>2</td>"
        "      <td>Bob</td>"
        "    </tr>"
        "  </tbody>"
        "  <tfoot>"
        "    <tr>"
        "      <td>id</td>"
        "      <td>name</td>"
        "    </tr>"
        "  </tfoot>"
        "</table>"
    )
    pdf.write_html("<br>")
    pdf.write_html(
        '<table width="50%">'
        "  <thead>"
        "    <tr>"
        '      <th  width="30%">ID</th>'
        '      <th  width="70%">Name</th>'
        "    </tr>"
        "  </thead>"
        "  <tbody>"
        "    <tr>"
        "      <td>1</td>"
        "      <td>Alice</td>"
        "    </tr>"
        "    <tr>"
        "      <td>2</td>"
        "      <td>Bob</td>"
        "    </tr>"
        "  </tbody>"
        "  <tfoot>"
        "    <tr>"
        "      <td>id</td>"
        "      <td>name</td>"
        "    </tr>"
        "  </tfoot>"
        "</table>"
    )

    name = [
        "Alice",
        "Carol",
        "Chuck",
        "Craig",
        "Dan",
        "Erin",
        "Eve",
        "Faythe",
        "Frank",
        "Grace",
        "Heidi",
        "Ivan",
        "Judy",
        "Mallory",
        "Michael",
        "Niaj",
        "Olivia",
        "Oscar",
        "Peggy",
        "Rupert",
        "Sybil",
        "Trent",
        "Trudy",
        "Victor",
        "Walter",
        "Wendy",
    ]

    def getrow(i):
        return f"<tr><td>{i}</td><td>{name[i]}</td></tr>"

    pdf.write_html(
        (
            '<table width="50%">'
            "  <thead>"
            "    <tr>"
            '      <th  width="30%">ID</th>'
            '      <th  width="70%">Name</th>'
            "    </tr>"
            "  </thead>"
            "  <tbody>"
            "    <tr>"
            '      <td colspan="2" align="center">Alice</td>'
            "    </tr>"
        )
        + "".join(getrow(i) for i in range(26))
        + "  </tbody>"
        + "</table>"
    )

    pdf.add_page()
    img_path = HERE.parent / "image/png_images/c636287a4d7cb1a36362f7f236564cef.png"
    pdf.write_html(f"<img src=\"{img_path}\" height='300' width='300'>")
    # With an (incorrect) trailing slash:
    pdf.write_html(f"<img src=\"{img_path}\" height='300' width='300'/>")
    # With an (incorrect) end tag:
    pdf.write_html(f"<img src=\"{img_path}\" height='300' width='300'></img>")

    assert_pdf_equal(pdf, HERE / "html_features.pdf", tmp_path)


def test_html_bold_italic_underline(tmp_path):
    pdf = FPDF()
    pdf.set_font_size(30)
    pdf.add_page()
    pdf.write_html("""<B>bold</B>
           <I>italic</I>
           <U>underlined</U>
           <b><i><u>all at once!</u></i></b>""")
    assert_pdf_equal(pdf, HERE / "html_bold_italic_underline.pdf", tmp_path)


def test_html_strikethrough(tmp_path):
    pdf = FPDF()
    pdf.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    pdf.set_font_size(30)
    pdf.add_page()
    pdf.write_html("<s>strikethrough</s>")
    pdf.write_html('<font face="DejaVuSans"><s>strikethrough</s></font>')
    assert_pdf_equal(pdf, HERE / "html_strikethrough.pdf", tmp_path)


def test_html_strikethrough_ends_with_del_end_tag(tmp_path):
    "<del> is rendered like <s>: the text after its end tag is not struck through"
    html = (
        "<{tag}>old</{tag}> price"
        "<p>some <b><{tag}>old</{tag}> bold</b> text</p>"
        "<ul><li><{tag}>done</{tag}> item</li></ul>"
        "last line"
    )
    pdf_del, pdf_s = FPDF(), FPDF()
    for pdf, tag in ((pdf_del, "del"), (pdf_s, "s")):
        pdf.add_page()
        pdf.write_html(html.format(tag=tag))
    assert_pdf_equal(pdf_del, pdf_s, tmp_path)


def test_html_text_decoration_with_several_font_sizes(tmp_path):
    "Underlines, strikethroughs & link areas follow the size of their own text"
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<p><font size="40">Total</font> <u>underlined</u> <s>struck</s>'
        ' <a href="https://py-pdf.github.io/fpdf2/">link</a></p>'
        '<p><u>small</u> <font size="40"><u>big</u> <s>big</s>'
        ' <a href="https://py-pdf.github.io/fpdf2/">link</a></font></p>'
    )
    assert_pdf_equal(
        pdf, HERE / "html_text_decoration_with_several_font_sizes.pdf", tmp_path
    )


def test_html_customize_ul(tmp_path):
    html = """<ul>
        <li><b>term1</b>: definition1</li>
        <li><b>term2</b>: definition2</li>
    </ul>"""
    pdf = FPDF()
    pdf.set_font_size(30)
    pdf.add_page()
    # Customizing through optional method arguments:
    for indent, bullet in ((5, "\x86"), (10, "\x9b"), (15, "\xac"), (20, "\xb7")):
        pdf.write_html(
            html,
            tag_styles={"li": TextStyle(l_margin=indent, b_margin=2)},
            ul_bullet_char=bullet,
        )
        pdf.ln()
    assert_pdf_equal(pdf, HERE / "html_customize_ul.pdf", tmp_path)


def test_html_customize_ul_deprecated(tmp_path):
    html = """<ul>
        <li><b>term1</b>: definition1</li>
        <li><b>term2</b>: definition2</li>
    </ul>"""
    pdf = FPDF()
    pdf.set_font_size(30)
    pdf.add_page()
    with pytest.warns(DeprecationWarning):  # li_tag_indent
        # Customizing through optional method arguments:
        for indent, bullet in ((5, "\x86"), (10, "\x9b"), (15, "\xac"), (20, "\xb7")):
            pdf.write_html(html, li_tag_indent=indent, ul_bullet_char=bullet)
            pdf.ln()
    assert_pdf_equal(pdf, HERE / "html_customize_ul_deprecated.pdf", tmp_path)


def test_html_li_tag_indent_deprecated(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    with pytest.warns(DeprecationWarning):
        pdf.write_html("<ul><li>item 1</li></ul>", li_tag_indent=40)
        pdf.write_html("<ul><li>item 2</li></ul>", li_tag_indent=50)
        pdf.write_html("<ul><li>item 3</li></ul>", li_tag_indent=60)
    assert_pdf_equal(pdf, HERE / "html_li_tag_indent.pdf", tmp_path)


@pytest.mark.parametrize("style", ["B", "I", "BIU", "S"])
def test_html_keeps_font_emphasis(style):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", style=style)
    emphasis = pdf.emphasis
    pdf.write_html("<p>Hello</p>")
    assert pdf.emphasis == emphasis


def test_html_ol_start_and_type(tmp_path):
    pdf = FPDF()
    pdf.set_font_size(30)
    pdf.add_page()
    pdf.write_html("""<ol start="2" type="i">
            <li>item</li>
            <li>item</li>
            <li>item</li>
        </ol>""")
    assert_pdf_equal(pdf, HERE / "html_ol_start_and_type.pdf", tmp_path)


def test_html_ul_type(tmp_path):
    pdf = FPDF()
    pdf.set_font_size(30)
    pdf.add_page()
    pdf.write_html(text="""
        <ul type="circle">
          <li>a list item</li>
        </ul>
        <ul type="disc">
          <li>another list item</li>
        </ul>""")
    pdf.ln()
    pdf.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    pdf.set_font("DejaVuSans")
    pdf.write_html("""
        <ul type="■">
          <li>a list item</li>
          <li>another list item</li>
        </ul>""")
    assert_pdf_equal(pdf, HERE / "html_ul_type.pdf", tmp_path)


def test_html_list_with_custom_font(caplog, tmp_path):  # cf. issue #1496
    pdf = FPDF()
    pdf.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    pdf.set_font("DejaVuSans")
    pdf.add_page()
    pdf.write_html("""<ul>
          <li>item</li>
        </ul>
        <ul type="circle">
          <li>item</li>
        </ul>
        <ul type="disc">
          <li>item</li>
        </ul>""")
    assert_pdf_equal(pdf, HERE / "html_list_with_custom_font.pdf", tmp_path)
    assert "WARN" not in caplog.text


def test_html_ul_type_square(tmp_path):
    '<ul type="square"> renders like a list using the square bullet character.'
    pdf = FPDF()
    pdf.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    pdf.set_font("DejaVuSans")
    pdf.add_page()
    pdf.write_html('<ul type="square"><li>item</li></ul>')
    expected = FPDF()
    expected.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    expected.set_font("DejaVuSans")
    expected.add_page()
    expected.write_html('<ul type="\u25aa"><li>item</li></ul>')
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_ul_type_square_core_font(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html('<ul type="square"><li>item</li></ul>')
    expected = FPDF()
    expected.add_page()
    expected.write_html("<ul><li>item</li></ul>")
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize("ul_type", ["disc", "circle", "square"])
def test_html_ul_type_case_insensitive(tmp_path, ul_type):
    "Like browsers, <ul type> keywords are case-insensitive."
    pdf = FPDF()
    pdf.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    pdf.set_font("DejaVuSans")
    pdf.add_page()
    pdf.write_html(f'<ul type="{ul_type.upper()}"><li>a</li></ul>')
    pdf.write_html(f'<ul type="{ul_type.title()}"><li>b</li></ul>')
    expected = FPDF()
    expected.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    expected.set_font("DejaVuSans")
    expected.add_page()
    expected.write_html(f'<ul type="{ul_type}"><li>a</li></ul>')
    expected.write_html(f'<ul type="{ul_type}"><li>b</li></ul>')
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_ul_type_none(tmp_path):
    '<ul type="none"> renders its items without a marker, like browsers.'
    assert ul_prefix("none", is_ttf_font=False) == ""
    assert ul_prefix("None", is_ttf_font=True) == ""
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html('<ul type="none"><li>first item</li><li>second item</li></ul>')
    assert_pdf_equal(pdf, HERE / "html_ul_type_none.pdf", tmp_path)


@pytest.mark.parametrize("ul_type", ["", "  ", "disk", "triangle"])
def test_html_ul_type_unknown(tmp_path, ul_type):
    "Like browsers, an empty or unknown <ul type> keeps the default disc marker."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(f'<ul type="{ul_type}"><li>a</li></ul>')
    expected = FPDF()
    expected.add_page()
    expected.write_html("<ul><li>a</li></ul>")
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_ul_type_unknown_keeps_custom_default(tmp_path):
    "An unknown <ul type> falls back to the ul_bullet_char given to write_html()."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html('<ul type="disk"><li>a</li></ul>', ul_bullet_char="circle")
    expected = FPDF()
    expected.add_page()
    expected.write_html('<ul type="circle"><li>a</li></ul>')
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_ul_type_single_character_keeps_case():
    "A one-character type is used as the bullet as-is, so its case is kept."
    assert ul_prefix("X", is_ttf_font=False) == "X"
    assert ul_prefix("x", is_ttf_font=False) == "x"


def test_html_li_prefix_color(tmp_path):
    html = """<ul>
        <li>item1</li>
        <li>item2</li>
        <li>item3</li>
    </ul>"""

    pdf = FPDF()
    pdf.set_font_size(30)
    pdf.add_page()
    pdf.write_html(html, li_prefix_color=0)  # black
    pdf.ln()
    pdf.write_html(html, li_prefix_color="green")
    pdf.ln()
    pdf.write_html(html, li_prefix_color=DeviceRGB(r=0.5, g=1, b=0))
    pdf.ln()
    assert_pdf_equal(pdf, HERE / "html_li_prefix_color.pdf", tmp_path)


def test_html_align_paragraph(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_margins(50, 20)
    pdf.write_html(f"""
        No align given, default left:
        <p>{LOREM_IPSUM[:200]}"</p>
        align=justify:
        <p align="justify">{LOREM_IPSUM[:200]}"</p>
        align=right:
        <p align="right">{LOREM_IPSUM[200:400]}"</p>
        align=left:
        <p align="left">{LOREM_IPSUM[400:600]}"</p>
        align=center:
        <p align="center">{LOREM_IPSUM[600:800]}"</p>
        <!-- ignore invalid align -->
        align=invalid, ignore and default left:
        <p align="invalid">{LOREM_IPSUM[800:1000]}"</p>""")
    assert_pdf_equal(pdf, HERE / "html_align_paragraph.pdf", tmp_path)


def test_issue_156(tmp_path):
    pdf = FPDF()
    pdf.add_font("Roboto", style="B", fname=FONT_DIR / "Roboto-Bold.ttf")
    pdf.set_font("Roboto", style="B")
    pdf.add_page()
    with pytest.raises(FPDFException) as error:
        pdf.write_html("Regular text<br><b>Bold text</b>")
    assert (
        str(error.value)
        == "Undefined font: roboto - Use built-in fonts or FPDF.add_font() beforehand"
    )
    pdf.add_font("Roboto", fname=FONT_DIR / "Roboto-Regular.ttf")
    pdf.write_html("Regular text<br><b>Bold text</b>")
    assert_pdf_equal(pdf, HERE / "issue_156.pdf", tmp_path)


def test_html_font_color_name(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<font color="crimson"><p>hello in crimson</p></font>'
        '<font color="#f60"><p>hello in orange</p></font>'
        '<font color="LIGHTBLUE"><p><b>bold hello in light blue</b></p></font>'
        '<font color="royalBlue"><p>hello in royal blue</p></font>'
        '<font color="#000"><p>hello in black</p></font>'
        '<font color="beige"><p><i>italic hello in beige</i></p></font>'
    )
    assert_pdf_equal(pdf, HERE / "html_font_color_name.pdf", tmp_path)


def test_html_heading_hebrew(tmp_path):
    pdf = FPDF()
    pdf.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    pdf.set_font("DejaVuSans")
    pdf.add_page()
    pdf.write_html("<h1>Hebrew: שלום עולם</h1>")
    assert_pdf_equal(pdf, HERE / "html_heading_hebrew.pdf", tmp_path)


def test_html_headings_line_height(tmp_path):  # issue-223
    pdf = FPDF()
    pdf.add_page()
    long_title = "The Quick Brown Fox Jumped Over The Lazy Dog "
    pdf.write_html(f"""
        <h1>H1   {long_title*2}</h1>
        <h2>H2   {long_title*2}</h2>
        <h3>H3   {long_title*2}</h3>
        <h4>H4   {long_title*3}</h4>
        <h5>H5   {long_title*3}</h5>
        <h6>H6   {long_title*4}</h6>
        <p>P   {long_title*5}</p>""")
    assert_pdf_equal(pdf, HERE / "html_headings_line_height.pdf", tmp_path)


def test_html_custom_heading_sizes(tmp_path):  # issue-223
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        """<h1>This is a H1</h1>
        <h2>This is a H2</h2>
        <h3>This is a H3</h3>
        <h4>This is a H4</h4>
        <h5>This is a H5</h5>
        <h6>This is a H6</h6>""",
        tag_styles={
            "h1": TextStyle(
                color="#960000", t_margin=5 + 834 / 900, b_margin=0.4, font_size_pt=6
            ),
            "h2": TextStyle(
                color="#960000", t_margin=5 + 453 / 900, b_margin=0.4, font_size_pt=12
            ),
            "h3": TextStyle(
                color="#960000", t_margin=5 + 199 / 900, b_margin=0.4, font_size_pt=18
            ),
            "h4": TextStyle(
                color="#960000", t_margin=5 + 72 / 900, b_margin=0.4, font_size_pt=24
            ),
            "h5": TextStyle(
                color="#960000", t_margin=5 - 55 / 900, b_margin=0.4, font_size_pt=30
            ),
            "h6": TextStyle(
                color="#960000", t_margin=5 - 182 / 900, b_margin=0.4, font_size_pt=36
            ),
        },
    )
    assert_pdf_equal(pdf, HERE / "html_custom_heading_sizes.pdf", tmp_path)


def test_html_custom_heading_sizes_deprecated(tmp_path):  # issue-223
    pdf = FPDF()
    pdf.add_page()
    with pytest.warns(DeprecationWarning):
        pdf.write_html(
            """<h1>This is a H1</h1>
            <h2>This is a H2</h2>
            <h3>This is a H3</h3>
            <h4>This is a H4</h4>
            <h5>This is a H5</h5>
            <h6>This is a H6</h6>""",
            heading_sizes=dict(h1=6, h2=12, h3=18, h4=24, h5=30, h6=36),
        )
    assert_pdf_equal(pdf, HERE / "html_custom_heading_sizes.pdf", tmp_path)


def test_html_superscript(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        "<h1>Superscript/Subscript test</h1>"
        "2<sup>56</sup> more line text<sub>(idx)</sub>"
    )
    assert_pdf_equal(pdf, HERE / "html_superscript.pdf", tmp_path)


def test_html_description(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""
        <dt>description title</dt>
        <dd>description details</dd>
        <dl>
            <dt>description title</dt>
            <dd>description details</dd>
        </dl>""")
    assert_pdf_equal(pdf, HERE / "html_description.pdf", tmp_path)


def test_html_HTMLMixin_deprecation_warning(tmp_path):
    class PDF(FPDF, HTMLMixin):
        pass

    msg = (
        "The HTMLMixin class is deprecated since v2.6.0. "
        "Simply use the FPDF class as a replacement."
    )

    with pytest.warns(DeprecationWarning, match=msg) as record:
        pdf = PDF()
        pdf.add_page()
        pdf.write_html("""
           <dt>description title</dt>
           <dd>description details</dd>
            <dl>
                <dt>description title</dt>
                <dd>description details</dd>
            </dl>""")
        assert_pdf_equal(pdf, HERE / "html_description.pdf", tmp_path)

    assert len(record) == 1
    assert_same_file(record[0].filename, __file__)


def test_html_whitespace_handling(tmp_path):  # Issue 547
    """Testing whitespace handling for write_html()."""
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""
<body>
<h1>Issue 547 Test</h1>
<p>
<b>Testing   </b> paragraph blocks
        that <i>span</i> <b>multiple lines</b>.
    Testing tabs       and    spaces
    <br>and break tags.
</p>
<code>Testing code blocks with tabs      and    spaces.</code>
<br>
<pre>
Testing pre blocks
that span multiple lines
and have tabs    and    spaces.
</pre>

<pre><code>
Testing pre-code blocks
that span multiple lines
and have tabs    and    spaces.
</code></pre>

<p>Testing unicode nbsp \u00a0\u00a0\u00a0\u00a0,
and html nbsp &nbsp;&nbsp;&nbsp;&nbsp;.
<br>\u00a0&nbsp;&nbsp;Testing leading nbsp
</p>
</body>
""")
    assert_pdf_equal(pdf, HERE / "html_whitespace_handling.pdf", tmp_path)


def test_html_pre_code_leading_spaces(tmp_path):  # issue 1063
    """Leading spaces on new lines inside <pre><code> must be preserved."""
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""
<pre><code>
Testing pre-code blocks
    that span multiple lines
and have tabs    and    spaces.
</code></pre>
""")
    assert_pdf_equal(pdf, HERE / "html_pre_code_leading_spaces.pdf", tmp_path)


def test_html_custom_line_height(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""<p line-height=3>
text-text-text-text-text-text-text-text-text-text-
text-text-text-text-text-text-text-text-text-text-
text-text-text-text-text-text-text-text-text-text</p>
<p line-height="2">
text-text-text-text-text-text-text-text-text-text-
text-text-text-text-text-text-text-text-text-text-
text-text-text-text-text-text-text-text-text-text-</p>
<p line-height="x"><!-- invalid line-height ignored, default value of 1 will be used -->
text-text-text-text-text-text-text-text-text-text-
text-text-text-text-text-text-text-text-text-text-
text-text-text-text-text-text-text-text-text-text-</p>
""")
    assert_pdf_equal(pdf, HERE / "html_custom_line_height.pdf", tmp_path)


@pytest.mark.parametrize("line_height", ["nan", "inf", "-inf"])
@pytest.mark.parametrize(
    "html",
    [
        '<p line-height="{line_height}">a</p><p>b</p>',
        '<ul line-height="{line_height}"><li>a</li><li>b</li></ul>',
        '<ol line-height="{line_height}"><li>a</li><li>b</li></ol>',
    ],
)
def test_html_non_finite_line_height(tmp_path, html, line_height):
    "A NaN or infinite line-height is ignored, like an invalid one."
    assert_pdf_equal(
        render_html(html.format(line_height=line_height)),
        render_html(html.format(line_height="x")),
        tmp_path,
    )


@pytest.mark.parametrize(
    "html",
    [
        '<p style="line-height: {line_height}">a<br>b</p>',
        '<ul style="line-height: {line_height}"><li>a</li><li>b</li></ul>',
        '<ol line-height="{line_height}"><li>a</li><li>b</li></ol>',
    ],
)
def test_html_percentage_line_height(tmp_path, html):
    "Like in CSS, a percentage line-height is a multiple of the font size."
    assert_pdf_equal(
        render_html(html.format(line_height="200%")),
        render_html(html.format(line_height="2")),
        tmp_path,
    )


def test_html_negative_percentage_line_height(tmp_path):
    "Like in CSS, a negative line-height is invalid: the default spacing is used."
    assert_pdf_equal(
        render_html('<p style="line-height: -100%">a<br>b</p>'),
        render_html("<p>a<br>b</p>"),
        tmp_path,
    )


def test_html_img_not_overlapping(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        """<img src="test/image/png_images/affc57dfffa5ec448a0795738d456018.png"/>
           <p>text</p>"""
    )
    assert_pdf_equal(
        pdf,
        HERE / "html_img_not_overlapping.pdf",
        tmp_path,
    )


def test_html_img_without_height_at_page_bottom_triggers_page_break(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.y = 200
    img_path = HERE.parent / "image/png_images/c636287a4d7cb1a36362f7f236564cef.png"
    pdf.write_html(f'<img width="500" src="{img_path}">')
    assert_pdf_equal(
        pdf,
        HERE / "html_img_without_height_at_page_bottom_triggers_page_break.pdf",
        tmp_path,
    )


def test_html_void_elements_need_no_end_tag(caplog):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<html><head><meta charset="utf-8"><link rel="stylesheet" href="style.css">'
        "<title>Invoice</title></head><body>"
        '<p>Long<wbr>word <input type="checkbox"> done</p>'
        '<table><colgroup><col width="30%"><col width="70%"></colgroup>'
        "<tr><td>a</td><td>b</td></tr></table>"
        "</body></html>"
    )
    assert "end tag" not in caplog.text


def test_warn_on_tags_not_matching(caplog):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("<p>")
    assert "Missing HTML end tag for <p>" in caplog.text
    pdf.write_html("</p>")
    assert " Unexpected HTML end tag </p>" in caplog.text
    pdf.write_html("<p></a>")
    assert " Unexpected HTML end tag </a>" in caplog.text


def test_html_unorthodox_headings_hierarchy(tmp_path):  # issue 631
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""<h1>H1</h1>
           <h5>H5</h5>""")
    assert_pdf_equal(pdf, HERE / "html_unorthodox_headings_hierarchy.pdf", tmp_path)


def test_html_custom_pre_code_font(tmp_path):  # issue 770
    pdf = FPDF()
    pdf.add_font(fname=FONT_DIR / "DejaVuSansMono.ttf")
    pdf.add_page()
    pdf.write_html(
        "<code> Cześć! </code>",
        tag_styles={"code": TextStyle(font_family="DejaVuSansMono")},
    )
    assert_pdf_equal(pdf, HERE / "html_custom_pre_code_font.pdf", tmp_path)


def test_html_custom_pre_code_font_deprecated(tmp_path):  # issue 770
    pdf = FPDF()
    pdf.add_font(fname=FONT_DIR / "DejaVuSansMono.ttf")
    pdf.add_page()
    with pytest.warns(DeprecationWarning):
        pdf.write_html("<code> Cześć! </code>", pre_code_font="DejaVuSansMono")
    assert_pdf_equal(pdf, HERE / "html_custom_pre_code_font.pdf", tmp_path)


@pytest.mark.parametrize(
    "html",
    [
        '<font color="rgb(255, 0, 0)">red</font>',
        '<font color="RGB(255,0,0)">red</font>',
        '<font color=" #ff0000 ">red</font>',
    ],
)
def test_html_font_color_rgb_function(tmp_path, html):
    "A css rgb() color, or one with surrounding spaces, renders like its hex value."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    expected = FPDF()
    expected.add_page()
    expected.write_html('<font color="#ff0000">red</font>')
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_table_bgcolor_rgb_function(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html('<table><tr bgcolor="rgb(238, 238, 238)"><td>a</td></tr></table>')
    expected = FPDF()
    expected.add_page()
    expected.write_html('<table><tr bgcolor="#eeeeee"><td>a</td></tr></table>')
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize(
    "html", ['<font color="ff0000">red</font>', '<font color="FF0000">red</font>']
)
def test_html_font_color_without_hash(tmp_path, html):
    "Like browsers, six hex digits without the leading # are a hex color."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    expected = FPDF()
    expected.add_page()
    expected.write_html('<font color="#ff0000">red</font>')
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize(
    "html, equivalent",
    [
        ('<font style="font-size: 14pt">text</font>', '<font size="14">text</font>'),
        ('<font style="font-size: 12px">text</font>', '<font size="9">text</font>'),
        ('<font style="font-size: 0.25in">text</font>', '<font size="18">text</font>'),
        ('<font style="font-size: 20">text</font>', '<font size="20">text</font>'),
        ('<font style="font-size: 1.5em">text</font>', "<font>text</font>"),
    ],
)
def test_html_font_css_font_size(tmp_path, html, equivalent):
    "Like browsers, a CSS font-size is read with its unit; a number alone is in points."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    expected = FPDF()
    expected.add_page()
    expected.write_html(equivalent)
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize(
    "html",
    [
        '<font size="-3">text</font>',
        '<font style="font-size: -5px">text</font>',
        '<font size="inf">text</font>',
        '<font size="+2">text</font>',
        '<font size=" +1">text</font>',
    ],
)
def test_html_font_negative_size_is_ignored(tmp_path, html):
    "A negative, relative or infinite font size is ignored: the current size is kept."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    expected = FPDF()
    expected.add_page()
    expected.write_html("<font>text</font>")
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_table_bgcolor_without_hash(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html('<table><tr bgcolor="eeeeee"><td>a</td></tr></table>')
    expected = FPDF()
    expected.add_page()
    expected.write_html('<table><tr bgcolor="#eeeeee"><td>a</td></tr></table>')
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_color_without_hash_needs_six_hex_digits(caplog):
    pdf = FPDF()
    pdf.add_page()
    for color in ("f00", "ff000", "gg0000"):
        pdf.write_html(f'<font color="{color}">red</font>')
        assert f'Ignoring invalid CSS color "{color}"' in caplog.text


@pytest.mark.parametrize(
    "html, plain",
    [
        ('<font color="transparent">a</font>', "a"),
        (
            '<font color="red">a<font color="Transparent">b</font>c</font>',
            '<font color="red">a<font color="red">b</font>c</font>',
        ),
        (
            '<table><tr bgcolor="transparent"><td>a</td></tr></table>',
            "<table><tr><td>a</td></tr></table>",
        ),
        (
            '<table><tr bgcolor="red"><td bgcolor="TRANSPARENT">a</td></tr></table>',
            '<table><tr bgcolor="red"><td>a</td></tr></table>',
        ),
        (
            '<table><tr bgcolor="red"><td bgcolor="transparent"></td></tr></table>',
            '<table><tr bgcolor="red"><td></td></tr></table>',
        ),
    ],
)
def test_html_transparent_color_is_ignored(tmp_path, html, plain):
    "Like browsers, color or bgcolor set to transparent is ignored: the inherited color is kept."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    expected = FPDF()
    expected.add_page()
    expected.write_html(plain)
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize(
    "html, plain",
    [
        ('<h1 style="color: nope">a</h1>', "<h1>a</h1>"),
        (
            '<h2 style="color: #zz0000" color="#00ff00">a</h2>',
            '<h2 color="#00ff00">a</h2>',
        ),
    ],
)
def test_html_invalid_css_color_is_ignored(caplog, tmp_path, html, plain):
    "Like browsers, an invalid CSS color is ignored: the color it would replace is kept."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    assert "Ignoring invalid CSS color" in caplog.text
    expected = FPDF()
    expected.add_page()
    expected.write_html(plain)
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize(
    "html, lowercase",
    [
        ('<h1 style="COLOR: #ff0000">a</h1>', '<h1 style="color: #ff0000">a</h1>'),
        (
            '<font style="Font-Size: 14pt">text</font>',
            '<font style="font-size: 14pt">text</font>',
        ),
        (
            '<p style="LINE-HEIGHT: 2">a<br>b</p>',
            '<p style="line-height: 2">a<br>b</p>',
        ),
    ],
)
def test_html_css_property_names_are_case_insensitive(tmp_path, html, lowercase):
    "Like browsers, CSS property names are read without regard to case."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    expected = FPDF()
    expected.add_page()
    expected.write_html(lowercase)
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize(
    ("html", "without_flag"),
    [
        (
            '<p style="line-height: 2 !important">a<br>b</p>',
            '<p style="line-height: 2">a<br>b</p>',
        ),
        (
            '<h2 style="color: #00f!IMPORTANT">a</h2>',
            '<h2 style="color: #00f">a</h2>',
        ),
        (
            '<p style="line-height: 2 !important; line-height: 4">a<br>b</p>',
            '<p style="line-height: 2">a<br>b</p>',
        ),
        (
            '<p>a</p><p style="break-before: page ! important">b</p>',
            '<p>a</p><p style="break-before: page">b</p>',
        ),
        (
            '<p style="line-height: 4; line-height: 2 !important">a<br>b</p>',
            '<p style="line-height: 2">a<br>b</p>',
        ),
        (
            '<p style="line-height: 4 !important; line-height: 2 !important">a<br>b</p>',
            '<p style="line-height: 2">a<br>b</p>',
        ),
    ],
)
def test_html_style_attribute_important(tmp_path, html, without_flag):
    "Like browsers, a declaration marked !important is applied."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    expected = FPDF()
    expected.add_page()
    expected.write_html(without_flag)
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_preserve_initial_text_color(tmp_path):  # issue 846
    pdf = FPDF()
    pdf.add_page()
    pdf.set_text_color(200, 50, 50)
    pdf.set_font(family="Helvetica", size=13)
    pdf.write_html("one <font size=8>two</font> three")
    assert_pdf_equal(pdf, HERE / "html_preserve_initial_text_color.pdf", tmp_path)


def test_html_heading_color_attribute(tmp_path):  # discussion 880
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""
        <h1>Title</h1>
        Content
        <h2 color="#00ff00">Subtitle in green</h2>
        Content
        """)
    assert_pdf_equal(pdf, HERE / "html_heading_color_attribute.pdf", tmp_path)


def test_html_format_within_p(tmp_path):  # discussion 880
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("times", size=18)
    pdf.set_margins(20, 20, 100)
    pdf.write_html("""
<p align="justify">This is a sample text that will be justified
in the PDF. <u>This</u> is a <font color="red">sample text</font> that will be justified
in the PDF. <b>This</b> is a sample text that will be justified in the PDF.
<i>This</i> is a sample text that will be justified in the PDF.</p>
        """)
    assert_pdf_equal(pdf, HERE / "html_format_within_p.pdf", tmp_path)


@pytest.mark.parametrize(
    "face, family",
    [
        ("Arial, Helvetica, sans-serif", "helvetica"),
        ("'Comic Sans MS', Times, serif", "times"),
        ("Verdana, sans-serif", "helvetica"),
        ("Consolas, monospace", "courier"),
        (" Times ", "times"),
    ],
)
def test_html_font_face_list(tmp_path, face, family):
    "Like browsers, the first available font of a font face list is used."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(f'<font face="{face}"><p>hello</p></font>')
    expected = FPDF()
    expected.add_page()
    expected.write_html(f'<font face="{family}"><p>hello</p></font>')
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_font_face_list_with_added_font(tmp_path):
    pdf = FPDF()
    pdf.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    pdf.add_page()
    pdf.write_html('<font face="Noto Sans, DejaVuSans, sans-serif"><p>hello</p></font>')
    expected = FPDF()
    expected.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    expected.add_page()
    expected.write_html('<font face="DejaVuSans"><p>hello</p></font>')
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_font_face_list_prefers_an_earlier_added_font(tmp_path):
    pdf = FPDF()
    pdf.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    pdf.add_page()
    pdf.write_html('<font face="DejaVuSans, Helvetica"><p>hello</p></font>')
    expected = FPDF()
    expected.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    expected.add_page()
    expected.write_html('<font face="DejaVuSans"><p>hello</p></font>')
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize("tag", ["b", "i"])
def test_html_font_face_list_keeps_bold_and_italic(tmp_path, tag):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(f'<{tag}><font face="Verdana, sans-serif">hello</font></{tag}>')
    expected = FPDF()
    expected.add_page()
    expected.write_html(f'<{tag}><font face="helvetica">hello</font></{tag}>')
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_font_face_list_with_only_a_bold_added_font(tmp_path):
    "A font added only in bold is found for bold text."
    pdf = FPDF()
    pdf.add_font("DejaVuSans", style="B", fname=FONT_DIR / "DejaVuSans-Bold.ttf")
    pdf.add_page()
    pdf.write_html('<b><font face="Noto Sans, DejaVuSans">hello</font></b>')
    expected = FPDF()
    expected.add_font("DejaVuSans", style="B", fname=FONT_DIR / "DejaVuSans-Bold.ttf")
    expected.add_page()
    expected.write_html('<b><font face="DejaVuSans">hello</font></b>')
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_font_face_list_in_pdfa_still_rejects_core_fonts():
    "PDF/A requires embedded fonts: picking a core font from the list still raises."
    pdf = FPDF(enforce_compliance="PDF/A-2B")
    pdf.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    pdf.set_font("DejaVuSans")
    pdf.add_page()
    with pytest.raises(PDFAComplianceError):
        pdf.write_html('<font face="Arial, Helvetica, sans-serif">hello</font>')


def test_html_font_face_list_in_pdfa_with_an_added_font():
    pdf = FPDF(enforce_compliance="PDF/A-2B")
    pdf.add_font(fname=FONT_DIR / "DejaVuSans.ttf")
    pdf.set_font("DejaVuSans")
    pdf.add_page()
    pdf.write_html('<font face="Noto Sans, DejaVuSans">hello</font>')
    assert sorted(pdf.fonts) == ["dejavusans"]


def test_html_font_face_list_without_an_available_font():
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(FPDFException, match="no_such_font"):
        pdf.write_html('<font face="no_such_font, other_font"><p>hello</p></font>')


def test_html_bad_font():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("times", size=18)
    with pytest.raises(FPDFException):
        pdf.write_html('<font face="no_such_font"><p>hello helvetica</p></font>')


def test_html_ln_outside_p(tmp_path):
    # Edge case. The <li> must come right after the </p> without anything
    # else in between (which would cause a new paragraph to be started).
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("times", size=18)
    pdf.write_html(
        "<p>something in paragraph</p><li>causing _ln() outside paragraph</li>"
    )
    assert_pdf_equal(pdf, HERE / "html_ln_outside_p.pdf", tmp_path)


def test_html_sections(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.write_html("""
        <section>
           <h2>Subtitle 1</h2>
            <section>
              <h3>Subtitle 1.1</h3>
              Lorem ipsum dolor sit amet, consectetur adipiscing elit,
              sed do eiusmod tempor incididunt ut labore et dolore magna aliqua.
            </section>
            <section>
              <h3>Subtitle 1.2</h3>
              Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat.
            </section>
        </section>
        """)
    assert_pdf_equal(pdf, HERE / "html_sections.pdf", tmp_path)


def test_html_and_section_title_styles():  # issue 1080
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)
    pdf.set_section_title_styles(TextStyle("Helvetica", "B", 20, (0, 0, 0)))
    with pytest.raises(NotImplementedError):
        pdf.write_html("""
            <h1>Heading One</h1>
            <p>Just enough text to show how bad the situation really is</p>
            <h2>Heading Two</h2>
            <p>This will not overflow</p>
            """)


def test_html_and_section_title_styles_with_deprecated_TitleStyle():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)
    with pytest.warns(DeprecationWarning):
        pdf.set_section_title_styles(TitleStyle("Helvetica", "B", 20, (0, 0, 0)))
    with pytest.raises(NotImplementedError):
        pdf.write_html("""
            <h1>Heading One</h1>
            <p>Just enough text to show how bad the situation really is</p>
            <h2>Heading Two</h2>
            <p>This will not overflow</p>
            """)


def test_html_link_underline(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<a href="https://py-pdf.github.io/fpdf2/">inside link</a> - outside link'
    )
    pdf.write_html(
        '<a href="https://www.flickr.com/photos/ryzom/14726336322/in/album-72157645935788203/">Tryker</a>'
        " - Ryzom"
        ' - <a href="https://creativecommons.org/licenses/by-sa/2.0/">CC BY-SA 2.0</a>'
    )
    assert_pdf_equal(pdf, HERE / "html_link_underline.pdf", tmp_path)


@pytest.mark.parametrize(
    "target",
    [
        '<h2 id="sec">Section</h2>',
        '<p id="sec">Section</p>',
        '<a name="sec">Section</a>',
    ],
)
def test_html_link_to_an_anchor_in_the_document(target):
    'Like browsers, an id or the name of an <a> is a target for an href="#..." link.'
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html('<a href="#sec">Go to the section</a>' + target)
    pdf.output()
    assert pdf.named_destinations["sec"].page_number == 1


@pytest.mark.parametrize(
    "fragment, target",
    [
        ("%E7%AB%A0%E8%8A%82", '<h2 id="章节">Chapter</h2>'),
        ("C++%2F17", '<a name="C++/17">C++</a>'),
        ("rate%2520", '<p id="rate%20">Rate</p>'),
    ],
)
def test_html_link_to_a_percent_encoded_anchor(fragment, target):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(f'<a href="#{fragment}">Go</a>')
    pdf.add_page()
    pdf.write_html(target)
    reader = PdfReader(BytesIO(pdf.output()))
    name = reader.get_page(0)["/Annots"][0].get_object()["/Dest"]
    assert reader.get_destination_page_number(reader.named_destinations[name]) == 1


def test_html_link_prefers_an_exact_fragment_match():
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html('<a href="#a%2Fb">Go</a><p id="a/b">Decoded</p>')
    pdf.add_page()
    pdf.write_html('<p id="a%2Fb">Literal</p>')
    reader = PdfReader(BytesIO(pdf.output()))
    name = reader.get_page(0)["/Annots"][0].get_object()["/Dest"]
    assert reader.get_destination_page_number(reader.named_destinations[name]) == 1


@pytest.mark.parametrize("text", ["", "Go"])
@pytest.mark.parametrize("manual_first", [True, False])
def test_html_fragment_does_not_change_a_manual_link(text, manual_first):
    pdf = FPDF()
    pdf.add_page()
    if manual_first:
        pdf.link(1, 1, 10, 10, "#a%2Fb")
    pdf.write_html(f'<a href="#a%2Fb">{text}</a><p id="a/b">Decoded</p>')
    if not manual_first:
        pdf.link(1, 1, 10, 10, "#a%2Fb")
    with pytest.raises(FPDFException, match="a%2Fb"):
        pdf.output()


def test_empty_html_link_requires_no_destination():
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html('<a href="#a%2Fb"></a>')
    reader = PdfReader(BytesIO(pdf.output()))
    assert not reader.get_page(0).get("/Annots")
    assert not reader.named_destinations


def test_html_link_does_not_decode_a_fragment_twice():
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<a href="#a%252Fb">Go</a><a href="#a%2Fb">Go</a><p id="a/b">End</p>'
    )
    with pytest.raises(FPDFException, match="a%252Fb"):
        pdf.output()


def test_html_link_to_an_anchor_on_a_later_page():
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<a href="#end">Go to the end</a>'
        + "<p>line</p>" * 60
        + '<h2 id="end">End</h2>'
    )
    pdf.output()
    assert pdf.pages_count == 2
    assert pdf.named_destinations["end"].page_number == 2


def test_html_link_to_an_anchor_moved_to_the_next_page():
    "The destination is where the target is rendered, after a page break."
    pdf = FPDF()
    pdf.add_page()
    pdf.set_y(pdf.h - pdf.b_margin - 3)  # no room left for the heading
    pdf.write_html('<h2 id="end">End</h2><a href="#end">Back to the end</a>')
    pdf.output()
    assert pdf.pages_count == 2
    destination = pdf.named_destinations["end"]
    assert destination.page_number == 2
    assert destination.top == pytest.approx((pdf.h - pdf.t_margin) * pdf.k)


def test_html_link_to_an_anchor_with_id_and_name():
    "An <a> with both an id and a name is a target for both."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<a href="#legacy">go</a> <a href="#modern">go</a>'
        '<a id="modern" name="legacy">TARGET</a>'
    )
    pdf.output()
    assert pdf.named_destinations["modern"] == pdf.named_destinations["legacy"]


def test_html_link_to_the_top_of_the_document():
    'Like browsers, href="#" is a link to the top of the document.'
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("<p>line</p>" * 60 + '<a href="#">Back to top</a>')
    pdf.output()
    assert pdf.pages_count == 2
    assert len(pdf.links) == 1
    link = next(iter(pdf.links.values()))
    assert link.page_number == 1
    assert link.top == pytest.approx(pdf.h * pdf.k)


@pytest.mark.parametrize("name", ["top", "TOP"])
def test_html_link_to_top_without_an_element_of_this_id(name):
    'Like browsers, href="#top" is a link to the top of the document.'
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("<p>line</p>" * 60 + f'<a href="#{name}">Back to top</a>')
    pdf.output()
    destination = pdf.named_destinations[name]
    assert destination.page_number == 1
    assert destination.top == pytest.approx(pdf.h * pdf.k)


def test_html_link_to_top_after_an_unresolved_link_to_it():
    pdf = FPDF()
    pdf.add_page()
    pdf.link(10, 10, 10, 10, "#top")
    pdf.write_html('<a href="#top">Back to top</a>')
    pdf.output()
    assert pdf.named_destinations["top"].page_number == 1


def test_html_link_to_top_keeps_a_destination_already_set():
    pdf = FPDF()
    pdf.add_page()
    pdf.add_page()
    pdf.set_link(name="top")
    pdf.write_html('<a href="#top">go</a>')
    assert pdf.named_destinations["top"].page_number == 2


@pytest.mark.parametrize(
    "html",
    [
        '<p id="top">target</p><a href="#top">go</a>',
        '<a href="#top">go</a><p id="top">target</p>',
    ],
)
def test_html_link_to_an_element_named_top(html):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("<p>line</p>" * 60 + html)
    pdf.output()
    assert pdf.named_destinations["top"].page_number == 2


@pytest.mark.parametrize("orientation", ["portrait", "landscape"])
def test_html_link_to_the_top_of_the_document_from_another_orientation(orientation):
    # the top of the first page, whatever the height of the page with the link
    pdf = FPDF(orientation=orientation)
    pdf.add_page()
    first_page_height = pdf.h * pdf.k
    pdf.add_page(orientation="L" if orientation == "portrait" else "P")
    pdf.write_html('<a href="#">Back to top</a>')
    pdf.output()
    link = next(iter(pdf.links.values()))
    assert link.page_number == 1
    assert link.top == pytest.approx(first_page_height)


def test_html_link_to_a_table():
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<a href="#t">See the table</a><p>Intro</p>'
        '<table id="t"><tr><td>a</td></tr></table><p>After</p>'
    )
    y_after = pdf.y
    pdf.output()
    assert pdf.named_destinations["t"].page_number == 1
    assert pdf.named_destinations["t"].top > (pdf.h - y_after) * pdf.k


@pytest.mark.parametrize("space_left", [None, 5])
def test_html_link_to_an_image(space_left):
    "The destination of an <img id> is the top of the image, on the page where it is drawn."
    pdf = FPDF()
    pdf.add_page()
    if space_left:  # not enough room: the image goes to the next page
        pdf.set_y(pdf.h - pdf.b_margin - space_left)
    tops = []
    draw_image = pdf.image

    def image(*args, **kwargs):
        info = draw_image(*args, **kwargs)
        tops.append((pdf.page, pdf.y - info.rendered_height))
        return info

    pdf.image = image
    pdf.write_html(
        '<a href="#logo">go</a>'
        '<img id="logo" src="docs/fpdf2-logo.png" width="100" height="50">'
    )
    pdf.output()
    destination = pdf.named_destinations["logo"]
    page, top = tops[0]
    assert destination.page_number == page == (2 if space_left else 1)
    assert destination.top == pytest.approx((pdf.h - top) * pdf.k)


def test_html_inline_anchor_after_a_page_break():
    """An inline target points to its own line, not the paragraph's first line."""
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<a href="#target">Go to target</a>'
        "<p>" + "words " * 1100 + '<a id="target">TARGET</a></p>'
    )
    pdf.output()

    assert pdf.pages_count == 2
    assert pdf.named_destinations["target"].page_number == 2


def test_html_anchor_on_a_table_moved_to_the_next_page():
    """A table target follows the table when layout causes a page break."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_y(pdf.h - pdf.b_margin - 3)
    pdf.write_html(
        '<table id="target"><tr><td>TARGET</td></tr></table>'
        '<a href="#target">Back to table</a>'
    )
    pdf.output()

    assert pdf.pages_count == 2
    destination = pdf.named_destinations["target"]
    assert destination.page_number == 2
    assert destination.top == pytest.approx((pdf.h - pdf.t_margin) * pdf.k)


def test_html_anchor_on_a_row_or_cell_of_a_multi_page_table():
    """A row or cell target points to its own row, also on a later page."""
    rows = "".join(f"<tr><td>row {i}</td></tr>" for i in range(80))
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<a href="#row70">row 70</a> <a href="#cell75">cell 75</a>'
        f'<table id="table"><tr id="row0"><td>row</td></tr>{rows}'
        '<tr id="row70"><td>row 70</td></tr>'
        '<tr><td id="cell75">cell 75</td></tr></table>'
    )
    pdf.output()

    assert pdf.pages_count == 2
    destinations = pdf.named_destinations
    assert destinations["table"].page_number == 1
    assert destinations["row0"].top == destinations["table"].top
    for anchor in ("row70", "cell75"):
        assert destinations[anchor].page_number == 2
    # one row lower on the same page
    assert destinations["cell75"].top < destinations["row70"].top


def test_html_anchor_without_href(tmp_path):
    "An <a> without href, such as a named anchor, renders as plain text and is a link target."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html('<a name="intro">Introduction</a> and <a id="body">body</a>')
    expected = FPDF()
    expected.add_page()
    expected.set_link(name="intro", y=expected.y)
    expected.set_link(name="body", y=expected.y)
    expected.write_html("Introduction and body")
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize(
    "ol_type, index, expected",
    [
        ("a", 1, "a"),
        ("a", 26, "z"),
        ("a", 27, "aa"),
        ("a", 53, "ba"),
        ("a", 703, "aaa"),
        ("A", 28, "AB"),
        ("a", 0, 0),
    ],
)
def test_html_ol_letters_past_z(ol_type, index, expected):
    "Lettered list items continue past z like browsers do: aa, ab, ..."
    assert ol_prefix(ol_type, index) == expected


@pytest.mark.parametrize("ol_type", ["i", "I"])
def test_html_ol_roman_range(ol_type):
    assert ol_prefix(ol_type, -1) == -1
    assert ol_prefix(ol_type, 0) == 0
    assert ol_prefix(ol_type, 1) == ol_type
    assert ol_prefix(ol_type, 3999) == ("mmmcmxcix" if ol_type == "i" else "MMMCMXCIX")
    assert ol_prefix(ol_type, 4000) == 4000


@pytest.mark.parametrize(
    "n, expected",
    [(0, "A"), (25, "Z"), (26, "AA"), (701, "ZZ"), (702, "AAA"), (18278, "AAAA")],
)
def test_int_to_letters(n, expected):
    assert int_to_letters(n) == expected


@pytest.mark.parametrize("ol_type", ["z", "disc", "", " 1"])
def test_html_ol_unknown_type_uses_numbers(tmp_path, ol_type):
    "Like browsers, an <ol> with an unknown type is numbered 1, 2, 3."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(f'<ol type="{ol_type}"><li>a</li><li>b</li></ol>')
    expected = FPDF()
    expected.add_page()
    expected.write_html("<ol><li>a</li><li>b</li></ol>")
    assert_pdf_equal(pdf, expected, tmp_path)


@pytest.mark.parametrize(
    "html, equivalent",
    [
        (
            '<ol><li value="5">a</li><li>b</li></ol>',
            '<ol start="5"><li>a</li><li>b</li></ol>',
        ),
        (
            '<ol type="i"><li value="4">a</li><li>b</li></ol>',
            '<ol type="i" start="4"><li>a</li><li>b</li></ol>',
        ),
        (
            '<ol><li value="5junk">a</li><li>b</li></ol>',
            '<ol start="5"><li>a</li><li>b</li></ol>',
        ),
        (
            '<ol start="3"><li value="1_0">a</li><li>b</li></ol>',
            "<ol><li>a</li><li>b</li></ol>",
        ),
        (
            '<ol start="  -2junk"><li>a</li><li>b</li></ol>',
            '<ol start="-2"><li>a</li><li>b</li></ol>',
        ),
        (
            '<ol start="3"><li value="+0">a</li><li>b</li></ol>',
            '<ol start="0"><li>a</li><li>b</li></ol>',
        ),
        ('<ol><li value="x">a</li><li>b</li></ol>', "<ol><li>a</li><li>b</li></ol>"),
        ('<ul><li value="5">a</li></ul>', "<ul><li>a</li></ul>"),
    ],
)
def test_html_li_value(tmp_path, html, equivalent):
    "Like browsers, <li value> sets the number of the item and of the ones after it."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    expected = FPDF()
    expected.add_page()
    expected.write_html(equivalent)
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_li_value_restarts_the_numbering_mid_list():
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html('<ol><li>a</li><li value="10">b</li><li>c</li></ol>')
    page = PdfReader(BytesIO(pdf.output())).pages[0]
    text = page.extract_text()  # pylint: disable=no-member
    assert ["1.", "10.", "11."] == [line.split()[0] for line in text.splitlines()]


def test_html_ol_with_more_than_26_lettered_items():
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html('<ol type="a">' + "<li>item</li>" * 28 + "</ol>")


def test_html_link_style(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    html = '<a href="http://www.example.com">Link to www.example.com</a>'
    style = FontFace(color="#f00", family="Courier", size_pt=8, emphasis="BIU")
    pdf.write_html(html, tag_styles={"a": style})
    assert_pdf_equal(pdf, HERE / "html_link_style.pdf", tmp_path)


def test_html_blockquote_color(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    html = "Text before<blockquote>foo</blockquote>Text afterwards"
    blockquote_style = TextStyle(
        color=(125, 125, 0), font_style="ITALICS", t_margin=3, b_margin=3, l_margin=10
    )
    pdf.write_html(html, tag_styles={"blockquote": blockquote_style})
    assert_pdf_equal(pdf, HERE / "html_blockquote_color.pdf", tmp_path)


def test_html_headings_color(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    html = "<h1>foo</h1><h2>bar</h2>"
    pdf.write_html(
        html,
        tag_styles={
            "h1": TextStyle(
                color=(148, 139, 139),
                font_size_pt=24,
                t_margin=5 + 834 / 900,
                b_margin=0.4,
            ),
            "h2": TextStyle(
                color=(148, 139, 139),
                font_size_pt=18,
                t_margin=5 + 453 / 900,
                b_margin=0.4,
            ),
        },
    )
    assert_pdf_equal(pdf, HERE / "html_headings_color.pdf", tmp_path)


def test_html_unsupported_tag_color():
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(NotImplementedError):
        pdf.write_html("<p>foo</p><hr><p>bar</p>", tag_styles={"hr": TextStyle()})


def test_html_link_style_using_TextStyle(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    html = '<a href="http://www.example.com">Link to www.example.com</a>'
    style = TextStyle(
        color="#f00", font_family="Courier", font_size_pt=8, font_style="BIU"
    )
    pdf.write_html(html, tag_styles={"a": style})
    assert_pdf_equal(pdf, HERE / "html_link_style.pdf", tmp_path)


def test_html_blockquote_color_using_FontFace(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    html = "Text before<blockquote>foo</blockquote>Text afterwards"
    pdf.write_html(
        html,
        tag_styles={"blockquote": FontFace(color=(125, 125, 0), emphasis="ITALICS")},
    )
    assert_pdf_equal(pdf, HERE / "html_blockquote_color_using_FontFace.pdf", tmp_path)


def test_html_headings_color_using_FontFace(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    html = "<h1>foo</h1><h2>bar</h2>"
    pdf.write_html(
        html,
        tag_styles={
            "h1": FontFace(color=(148, 139, 139), size_pt=24),
            "h2": FontFace(color=(148, 139, 139), size_pt=18),
        },
    )
    assert_pdf_equal(pdf, HERE / "html_headings_color.pdf", tmp_path)


def test_html_unsupported_tag_color_using_FontFace():
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(NotImplementedError):
        pdf.write_html("<p>foo</p><hr><p>bar</p>", tag_styles={"hr": FontFace()})


def test_html_blockquote_indent(tmp_path):  # issue-1074
    pdf = FPDF()
    pdf.add_page()
    html = "Text before<blockquote>foo</blockquote>Text afterwards"
    pdf.write_html(
        html,
        tag_styles={
            "blockquote": TextStyle(
                color=(100, 0, 45), t_margin=3, b_margin=3, l_margin=20
            )
        },
    )
    html = (
        "<blockquote>Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod"
        "tempor incididunt ut labore et dolore magna aliqua. Ut enim ad minim veniam,"
        "quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat."
        "Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore eu"
        "fugiat nulla pariatur. Excepteur sint occaecat cupidatat non proident,"
        "sunt in culpa qui officia deserunt mollit anim id est laborum.</blockquote>"
    )
    pdf.write_html(
        html,
        tag_styles={
            "blockquote": TextStyle(
                color=(100, 0, 45), t_margin=3, b_margin=3, l_margin=40
            )
        },
    )
    assert_pdf_equal(pdf, HERE / "html_blockquote_indent.pdf", tmp_path)


def test_html_blockquote_indent_using_deprecated_tag_indents(tmp_path):  # issue-1074
    pdf = FPDF()
    pdf.add_page()
    html = "Text before<blockquote>foo</blockquote>Text afterwards"
    with pytest.warns(DeprecationWarning):
        pdf.write_html(html, tag_indents={"blockquote": 20})
    html = (
        "<blockquote>Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod"
        "tempor incididunt ut labore et dolore magna aliqua. Ut enim ad minim veniam,"
        "quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat."
        "Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore eu"
        "fugiat nulla pariatur. Excepteur sint occaecat cupidatat non proident,"
        "sunt in culpa qui officia deserunt mollit anim id est laborum.</blockquote>"
    )
    with pytest.warns(DeprecationWarning):
        pdf.write_html(html, tag_indents={"blockquote": 40})
    assert_pdf_equal(pdf, HERE / "html_blockquote_indent.pdf", tmp_path)


def test_html_ol_ul_line_height(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""<p>Default line-height:</p>
        <ul>
            <li>item</li>
            <li>item</li>
            <li>item</li>
        </ul>
        <p>1.5 line-height:</p>
        <ol line-height="1.5">
            <li>item</li>
            <li>item</li>
            <li>item</li>
        </ol>
        <p>Double line-height:</p>
        <ul line-height="2">
            <li>item</li>
            <li>item</li>
            <li>item</li>
        </ul>
        <p>1.5 line-height as "style":</p>
        <ol style="line-height: 1.5">
            <li>item</li>
            <li>item</li>
            <li>item</li>
        </ol>
        <p>Double line-height as "style":</p>
        <ul style="line-height: 2">
            <li>item</li>
            <li>item</li>
            <li>item</li>
        </ul>""")
    assert_pdf_equal(pdf, HERE / "html_ol_ul_line_height.pdf", tmp_path)


def test_html_ol_ul_invalid_line_height(tmp_path):
    # An invalid line-height on <ul> / <ol> must be ignored - just like on <p> -
    # and render exactly like a list without any line-height:
    def build(list_attrs, nested_attrs=""):
        pdf = FPDF()
        pdf.add_page()
        pdf.write_html(f"""<ul{list_attrs}>
            <li>item</li>
            <li>item
                <ol{nested_attrs}>
                    <li>nested item</li>
                </ol>
            </li>
            <li>item</li>
        </ul>
        <ol{list_attrs}>
            <li>item</li>
        </ol>""")
        return pdf

    for attrs in (' style="line-height: normal"', ' line-height="1.5em"'):
        assert_pdf_equal(build(attrs), build(""), tmp_path)
    # A nested list must not consume its parent list line-height either:
    assert_pdf_equal(
        build(' line-height="2"', ' style="line-height: inherit"'),
        build(' line-height="2"'),
        tmp_path,
    )


def test_html_long_list_entries(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    html = f"<ul><li>{'A ' * 200}</li></ul>"
    pdf.write_html(html)
    assert_pdf_equal(pdf, HERE / "html_long_list_entries.pdf", tmp_path)


def test_html_long_ol_bullets(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    html_arabic_indian = f"""
        <ol start="{10**100}">
            <li>Item 1</li>
            <li>Item 2</li>
            <li>Item 3</li>
        </ol>"""
    pdf.write_html(html_arabic_indian)
    html_roman = f"""
        <ol start="{10**5}" type="i">
            <li>Item 1</li>
            <li>Item 2</li>
            <li>Item 3</li>
        </ol>"""
    pdf.write_html(html_roman)
    pdf.write_html(
        html_arabic_indian, tag_styles={"li": TextStyle(l_margin=50, t_margin=2)}
    )
    pdf.write_html(html_roman, tag_styles={"li": TextStyle(l_margin=100, t_margin=2)})
    assert_pdf_equal(pdf, HERE / "html_long_ol_bullets.pdf", tmp_path)


def test_html_long_ol_bullets_deprecated(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    html_arabic_indian = f"""
        <ol start="{10**100}">
            <li>Item 1</li>
            <li>Item 2</li>
            <li>Item 3</li>
        </ol>"""
    pdf.write_html(html_arabic_indian)
    html_roman = f"""
        <ol start="{10**5}" type="i">
            <li>Item 1</li>
            <li>Item 2</li>
            <li>Item 3</li>
        </ol>"""
    pdf.write_html(html_roman)
    with pytest.warns(DeprecationWarning):
        pdf.write_html(html_arabic_indian, tag_indents={"li": 50})
        pdf.write_html(html_roman, tag_indents={"li": 100})
    assert_pdf_equal(pdf, HERE / "html_long_ol_bullets.pdf", tmp_path)


def test_html_measurement_units(tmp_path):
    for unit in ["pt", "mm", "cm", "in"]:
        pdf = FPDF(unit=unit)
        pdf.add_page()
        html = """
            <ul>
                <li>Item 1</li>
                <li>Item 2</li>
                <li>Item 3</li>
            </ul>
            <ol>
                <li>Item 1</li>
                <li>Item 2</li>
                <li>Item 3</li>
            </ol>
            <blockquote>Blockquote text</blockquote>
            <dt>Description title</dt>
            <dd>Description details</dd>"""
        pdf.write_html(html)
        assert_pdf_equal(pdf, HERE / "html_measurement_units.pdf", tmp_path)


def test_bulleted_paragraphs():
    pdf = FPDF()
    pdf.add_page()
    text_columns = pdf.text_columns(skip_leading_spaces=True)
    cases = [
        {"indent": 1, "bullet_string": None},
        {
            "indent": 10,
            "bullet_string": "",
            "bullet_r_margin": 2,
        },
        {
            "indent": 20,
            "bullet_string": "a",
            "bullet_r_margin": 0,
        },
        {
            "indent": -20,
            "bullet_string": "abcd",
            "bullet_r_margin": 4,
        },
        {
            "indent": 1000,
            "bullet_string": "abcd\nfghi",
            "bullet_r_margin": -3,
        },
    ]
    pdf.set_font("helvetica", style="B", size=16)
    for case in cases:
        try:
            text_columns.paragraph(
                indent=case.get("indent"),
                bullet_string=case.get("bullet_string"),
                bullet_r_margin=case.get("bullet_r_margin"),
            )
            text_columns.end_paragraph()
        except FPDFException as error:
            pytest.fail(
                f"case: (indent: {case['indent']}, bullet_string: {case['bullet']})\n"
                + str(error)
            )
    bad_bullet_string = "我"
    with pytest.raises(FPDFException) as error:
        text_columns.paragraph(indent=1, bullet_string=bad_bullet_string)
    # The message begins with a deterministic description of the offending
    # character; the trailing font suggestion varies with the fonts installed on
    # the host, so only the stable prefix and keyword are asserted.
    message = str(error.value)
    assert message.startswith(
        f'Character "{bad_bullet_string}" at index {0} in text is outside the range of characters '
        f'supported by the font used: "{pdf.font_family+pdf.font_style}".'
    )
    assert "Unicode font" in message


@pytest.mark.parametrize("margin", [0, 2, 10])
@pytest.mark.parametrize("tag", ["ul", "ol"])
def test_html_list_item_top_margin(monkeypatch, margin, tag):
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
    pdf.write_html(
        f"<{tag}><li>First</li><li>Second</li></{tag}>",
        tag_styles={"li": TextStyle(l_margin=10, t_margin=margin)},
    )
    assert positions["First"] == pytest.approx(pdf.t_margin)
    assert positions["Second"] - positions["First"] == pytest.approx(
        pdf.font_size + margin
    )


def test_html_ul_type_none_preserves_list_item_spacing(monkeypatch):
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
    for list_type in ("disc", "none"):
        pdf.write_html(
            f'<ul type="{list_type}"><li>First {list_type}</li>'
            f"<li>Second {list_type}</li></ul>",
            tag_styles={"li": TextStyle(t_margin=0)},
        )

    assert positions["Second disc"] - positions["First disc"] == pytest.approx(
        positions["Second none"] - positions["First none"]
    )


def test_html_list_vertical_margin(tmp_path):
    pdf = FPDF()
    for margin_value in (None, 4, 8, 16):
        pdf.add_page()
        html = f"""
            This page uses `t_margin={margin_value}` for &lt;ul&gt; tags:
            <ul>
                <li>Item 1</li>
                <li>Item 2</li>
                <li>Item 3</li>
            </ul>
            <ol>
                <li>Item 1</li>
                <li>Item 2</li>
                <li>Item 3</li>
            </ol>"""
        pdf.write_html(
            html,
            tag_styles={
                "ol": TextStyle(t_margin=margin_value),
                "ul": TextStyle(t_margin=margin_value),
            },
        )
    assert_pdf_equal(pdf, HERE / "html_list_vertical_margin.pdf", tmp_path)


def test_html_page_break_before(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""Content on first page.
        <br style="break-before: page">
        Content on second page, with some slight top margin.
        <p style="break-before: page">
        Content on third page.
        </p>""")
    assert_pdf_equal(pdf, HERE / "html_page_break_before.pdf", tmp_path)


def test_html_page_break_after(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""Content on first page.
        <br style="break-after: page">
        Content on second page.
        <p style="break-after: page">
        Other content on second page.
        </p>
        Content on third page.""")
    assert_pdf_equal(pdf, HERE / "html_page_break_after.pdf", tmp_path)


@pytest.mark.parametrize(
    "html",
    [
        '<ul style="{br}"><li>first</li><li>last</li></ul>next',
        '<blockquote style="{br}"><p>first</p><p>last</p></blockquote>next',
        '<p style="{br}"><b>first</b> last</p>next',
        '<h1 style="{br}">first <i>last</i></h1>next',
        '<p style="{br}">first<br>last</p>next',
        '<table style="{br}"><tr><td>last</td></tr></table><p>next</p>',
        '<table><tr style="{br}"><td>last</td></tr></table>next',
        '<div style="{br}"><p style="{br}">last</p></div>next',
        '<div><p style="{br}">last</div>next',
        # omitted end tags
        '<p style="{br}">last<p>next</p>',
        '<ul><li style="{br}">last<li>next</ul>',
        '<ul><li style="{br}">first<ul><li>last</li></ul></li></ul>next',
        '<dl><dt style="{br}">last<dd>next</dl>',
        '<ul><li style="{br}">last</bogus><li>next</ul>',
        '<ul><li style="{br}">last<ul><li><p>more</ul><li>next</ul>',
        '<div style="{br}">last<br style="{br}"></div>next',
        '<div style="{br}">last<hr style="{br}"></div>next',
    ],
)
def test_html_page_break_after_the_whole_element(html):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica")
    pdf.write_html(html.format(br="break-after: page"))
    assert len(pdf.pages) == 2
    assert b"last" in pdf.pages[1].contents
    assert b"next" not in pdf.pages[1].contents
    assert b"next" in pdf.pages[2].contents


def test_html_page_break_after_an_element_missing_its_end_tag():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica")
    pdf.write_html('<p style="break-after: page">last')
    assert len(pdf.pages) == 2
    assert b"last" in pdf.pages[1].contents


def test_html_heading_above_below(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        """
        <h1>Top heading</h1>
        <p>Lorem ipsum</p>
        <h2>First heading</h2>
        <p>Lorem ipsum</p>
        <h2>Second heading</h2>
        <p>Lorem ipsum</p>""",
        tag_styles={
            "h1": TextStyle(
                color="#960000", t_margin=10, b_margin=0.5, font_size_pt=24
            ),
            "h2": TextStyle(
                color="#960000", t_margin=10, b_margin=0.5, font_size_pt=18
            ),
        },
    )
    assert_pdf_equal(pdf, HERE / "html_heading_above_below.pdf", tmp_path)


def test_html_dd_tag_indent_deprecated(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        "<dl><dt>description title</dt><dd>description details</dd></dl>",
        tag_styles={"dd": TextStyle(l_margin=5)},
    )
    assert_pdf_equal(pdf, HERE / "html_dd_tag_indent_deprecated.pdf", tmp_path)
    pdf = FPDF()
    pdf.add_page()
    with pytest.warns(DeprecationWarning):
        pdf.write_html(
            "<dl><dt>description title</dt><dd>description details</dd></dl>",
            dd_tag_indent=5,
        )
    assert_pdf_equal(pdf, HERE / "html_dd_tag_indent_deprecated.pdf", tmp_path)


def test_html_font_family(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        "<p><b>hello</b> world. i am <i>sleepy</i>.</p>",
        font_family="Helvetica",
    )
    assert_pdf_equal(pdf, HERE / "html_font_family.pdf", tmp_path)


def test_html_footer_with_call_to_write_html_ko(tmp_path):  # issue-1222
    "This used to cause a RecursionError"

    class MyPDF(FPDF):
        def footer(self):
            self.set_y(-15)
            self.write_html("<p>Footer</p>")

    pdf = MyPDF()
    pdf.add_page()
    pdf.write_html("<p>Main content</p>")
    assert_pdf_equal(pdf, HERE / "html_footer_with_call_to_write_html_ko.pdf", tmp_path)


def test_html_footer_with_call_to_write_html_ok(tmp_path):  # issue-1222
    class MyPDF(FPDF):
        def footer(self):
            self.set_y(-30)
            self.write_html("<p>Footer</p>")

    pdf = MyPDF()
    pdf.add_page()
    pdf.write_html("<p>Main content</p>")
    assert_pdf_equal(pdf, HERE / "html_footer_with_call_to_write_html_ok.pdf", tmp_path)


def test_html_font_tag(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        '<font size="36">Large text in Times 1<p>Large text in Times 2</p></font>',
    )
    pdf.write_html("<br><hr><br>")
    pdf.write_html(
        """Text in Times 1
        <font face="helvetica">
            Text in Helvetica 1
            <font size="36">
                Large text in Helvetica 2
                <font face="times">
                Large text in Times 2
                <p>Large text in Times 3</p>
                </font>
            Large text in Helvetica 3
            <p>Large text in Helvetica 4</p>
            </font>
            Text in Helvetica 5
        </font>
        Text in Times 4""",
    )
    assert_pdf_equal(pdf, HERE / "html_font_tag.pdf", tmp_path)


def test_html_title(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""<head>
            <title>Document title</title>
        </head>""")
    assert_pdf_equal(pdf, HERE / "html_title.pdf", tmp_path)


def test_html_title_with_render_title_tag(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        """<head>
            <title>Document title</title>
        </head>""",
        render_title_tag=True,
    )
    assert_pdf_equal(pdf, HERE / "html_title_with_render_title_tag.pdf", tmp_path)


def test_html_title_in_body(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""<body>
            <title>Document title</title>
        </body>""")
    assert_pdf_equal(pdf, HERE / "html_title_in_body.pdf", tmp_path)


def test_html_title_duplicated(caplog, tmp_path):
    pdf = FPDF()
    pdf.add_page()
    with caplog.at_level(logging.WARN):
        pdf.write_html("""<head>
                <title>Hello</title>
                <title>World</title>
            </head>""")
    assert 'Ignoring repeated <title> "World"' in caplog.text
    assert_pdf_equal(pdf, HERE / "html_title_duplicated.pdf", tmp_path)


@pytest.mark.parametrize(
    "html",
    [
        "<head><style>p { color: red; }</style></head><body><p>Hello</p></body>",
        "<p>Hello</p><script>var x = 1;</script>",
        "<style>\n  .a { font-weight: bold }\n</style><p>Hello</p><script></script>",
    ],
)
def test_html_style_and_script_content_is_not_rendered(tmp_path, html):
    "Like browsers, the content of <style> and <script> elements is not displayed."
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    expected = FPDF()
    expected.add_page()
    expected.write_html("<p>Hello</p>")
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_ol_nested_in_ul(tmp_path):  # cf. issue #1358
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("""<ul>
          <li>item
          <ol>
            <li>sub-item</li>
          </ol>
          </li>
        </ul>""")
    assert_pdf_equal(pdf, HERE / "html_ol_nested_in_ul.pdf", tmp_path)


def test_html_list_after_h1(tmp_path):  # cf. issue #1921
    pdf = FPDF()
    pdf.add_page()
    html = """
    <h1>Header</h1>
    <ol>
        <li>Item 1</li>
        <li>Item 2</li>
    </ol>
    <br break-before="page">
    <h1>Header 2</h1>
    <ul>
        <li>Item A</li>
        <li>Item B</li>
    </ul>
    """
    pdf.write_html(html)
    assert_pdf_equal(pdf, HERE / "html_list_after_h1.pdf", tmp_path)


def test_html_list_heading_different_fonts(tmp_path):
    pdf = FPDF()
    pdf.add_font("roboto", fname=FONT_DIR / "Roboto-Regular.ttf")
    pdf.add_page()
    html = """
    <font face="courier"><h1>Courier Header 1</h1></font>
    <font face="times">
    <ul>
        <li>Times Regular Item A</li>
        <li>Times Regular Item B</li>
    </ul></font>
    <br break-before="page">
    <font face="courier"><h1>Courier Header 2</h1></font>
    <font face="roboto">
    <ol>
        <li>Roboto Regular Item 1</li>
        <li>Roboto Regular Item 2</li>
    </ol></font>
    """
    pdf.write_html(html)
    assert_pdf_equal(pdf, HERE / "html_list_heading_different_fonts.pdf", tmp_path)


@pytest.mark.parametrize(
    "html_snippet",
    [
        '<img src="docs/fpdf2-logo.png" width="100px" height="50px">',
        '<img src="docs/fpdf2-logo.png" width="80pt" height="40pt">',
        '<img src="docs/fpdf2-logo.png" width=" 100 px ">',
        '<hr width="200px">',
        '<hr width="150pt">',
        '<hr width=" 200 px ">',
    ],
)
def test_html_img_and_hr_dimension_units(html_snippet):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html_snippet)
    assert len(pdf.pages) == 1


@pytest.mark.parametrize("width, ratio", [("50%", 0.5), (" 100% ", 1)])
def test_html_img_percentage_width(width, ratio):
    pdf = render_html(
        f'<img src="{HERE / "../image/png_images/c636287a4d7cb1a36362f7f236564cef.png"}" width="{width}">'
    )
    # the image is square, so its height is its width
    assert pdf.y - pdf.t_margin == pytest.approx(pdf.epw * ratio)


@pytest.mark.parametrize(
    "dimensions, valid",
    [
        ('width="-50%"', ""),
        ('width="abc%"', ""),
        ('width="-2"', ""),
        ('height="-2"', ""),
        ('width="-2pt" height="20"', 'height="20"'),
        ('width="20" height="-2px"', 'width="20"'),
    ],
)
def test_html_img_invalid_dimensions(dimensions, valid, tmp_path):
    img = HERE / "../image/png_images/c636287a4d7cb1a36362f7f236564cef.png"
    assert_pdf_equal(
        render_html(f'<img src="{img}" {dimensions}>after'),
        render_html(f'<img src="{img}" {valid}>after'),
        tmp_path,
    )


@pytest.mark.parametrize("width", ["-2", "-2pt", "-50%"])
def test_html_hr_negative_width(tmp_path, width):
    assert_pdf_equal(
        render_html(f'<hr width="{width}">'), render_html("<hr>"), tmp_path
    )


@pytest.mark.parametrize("padding", ["-2", "-2pt"])
def test_html_table_negative_cellpadding(tmp_path, padding):
    row = "<tr><td>Cell</td></tr></table>"
    assert_pdf_equal(
        render_html(f'<table cellpadding="{padding}">{row}'),
        render_html(f"<table>{row}"),
        tmp_path,
    )


@pytest.mark.parametrize("width", ["0", "0%", "-2", "-2pt", "-50%"])
def test_html_table_nonpositive_cell_width(tmp_path, width):
    def table(attr):
        return render_html(
            f'<table><tr><td{attr}>A</td><td width="20">B</td></tr></table>'
        )

    assert_pdf_equal(table(f' width="{width}"'), table(""), tmp_path)


def render_html(html):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(html)
    return pdf


@pytest.mark.parametrize("width", ["x%", "%", "nan%", "inf%", "-inf%", "1e308in"])
def test_html_hr_invalid_width(tmp_path, width):
    assert_pdf_equal(
        render_html(f'<hr width="{width}">'),
        render_html('<hr width="invalid">'),
        tmp_path,
    )


@pytest.mark.parametrize("unit", ["mm", "pt", "in"])
@pytest.mark.parametrize(
    "scientific, decimal",
    [("1e0", "1"), ("1e1px", "10px"), ("1E-2pt", "0.01pt")],
)
@pytest.mark.parametrize(
    "template",
    [
        '<hr width="{value}">',
        '<table width="{value}"><tr><td></td><td></td></tr></table>',
        '<table cellpadding="{value}"><tr><td></td><td></td></tr></table>',
        '<table cellspacing="{value}"><tr><td></td><td></td></tr></table>',
        '<img src="{image}" width="{value}" height="10">',
        '<img src="{image}" width="10" height="{value}">',
    ],
)
def test_html_scientific_dimensions_match_decimals(
    tmp_path, unit, scientific, decimal, template
):
    image = HERE.parent / "image/png_images/c636287a4d7cb1a36362f7f236564cef.png"
    pdfs = []
    for value in (scientific, decimal):
        pdf = FPDF(unit=unit)
        pdf.add_page()
        pdf.write_html(template.format(value=value, image=image))
        pdfs.append(pdf)
    assert_pdf_equal(pdfs[0], pdfs[1], tmp_path)


def test_html_does_not_go_through_previous_paragraphs_again(monkeypatch):
    laid_out = []
    build_lines = Paragraph.build_lines

    def record(paragraph, *args, **kwargs):
        laid_out.append(paragraph)
        return build_lines(paragraph, *args, **kwargs)

    monkeypatch.setattr(Paragraph, "build_lines", record)
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("<p>Hello</p>" * 100)
    # Only the last paragraph is checked again for more text:
    assert len(laid_out) <= 2 * len(set(laid_out))


@pytest.mark.parametrize("tag", ("h1", "h6"))
@pytest.mark.parametrize("unit", ("pt", "cm", "in"))
def test_html_heading_spacing_does_not_depend_on_unit(unit, tag):
    positions = []
    for document_unit in ("mm", unit):
        pdf = FPDF(unit=document_unit)
        pdf.add_page()
        pdf.set_font("helvetica")
        pdf.write_html(f"<{tag}>Title</{tag}><p>Text</p>")
        positions.append(pdf.y * pdf.k)
    assert positions[1] == pytest.approx(positions[0])


@pytest.mark.parametrize(
    "html, plain",
    [
        ('<font color="#12">a</font>', "<font>a</font>"),
        ('<font color="nocolor">a</font>', "<font>a</font>"),
        ('<h1 color="#zz0000">a</h1>', "<h1>a</h1>"),
        (
            '<table><tr><td bgcolor="n/a">a</td></tr></table>',
            "<table><tr><td>a</td></tr></table>",
        ),
        (
            '<table><tr bgcolor="#ff0000"><td bgcolor="n/a">a</td></tr></table>',
            '<table><tr bgcolor="#ff0000"><td>a</td></tr></table>',
        ),
        (
            '<table><tr bgcolor="n/a"><td>a</td></tr></table>',
            "<table><tr><td>a</td></tr></table>",
        ),
    ],
)
def test_html_invalid_color_attribute_is_ignored(caplog, html, plain):
    outputs = []
    for source in (html, plain):
        pdf = FPDF()
        pdf.creation_date = datetime(2000, 1, 1, tzinfo=timezone.utc)
        pdf.add_page()
        pdf.set_font("helvetica")
        pdf.write_html(source)
        outputs.append(bytes(pdf.output()))
    assert "Ignoring invalid CSS color" in caplog.text
    assert outputs[0] == outputs[1]


@pytest.mark.parametrize(
    "html, expected",
    [
        ("I love R&D", "I love R&D"),
        ("<p>Terms</p>Q&A", "Terms\nQ&A"),
        ("<b>AT&T", "AT&T"),
        ("Fish &", "Fish &"),
        ("2026 &copy", "2026 ©"),
    ],
)
def test_html_ampersand_in_last_word(html, expected):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica")
    pdf.write_html(html)
    page = PdfReader(BytesIO(pdf.output())).pages[0]
    assert page.extract_text() == expected  # pylint: disable=no-member


@pytest.mark.parametrize(
    "with_p, without_p",
    [
        (
            "<ul><li><p>a</p></li><li><p>b</p></li></ul>",
            "<ul><li>a</li><li>b</li></ul>",
        ),
        (
            # as generated from Markdown when there are blank lines between the items:
            "<ol>\n<li>\n<p>a</p>\n<ul>\n<li>\n<p>b</p>\n</li>\n</ul>\n</li>\n<li>\n<p>c</p>\n</li>\n</ol>",
            "<ol><li>a<ul><li>b</li></ul></li><li>c</li></ol>",
        ),
        (
            f"<ol><li><p>{LOREM_IPSUM[:300]}</p></li></ol>",
            f"<ol><li>{LOREM_IPSUM[:300]}</li></ol>",
        ),
        (
            '<ul><li><p style="line-height: 2">a</p></li></ul>',
            '<ul style="line-height: 2"><li>a</li></ul>',
        ),
        (
            '<ul type="none"><li><p>a</p></li></ul>',
            '<ul type="none"><li>a</li></ul>',
        ),
        # the bullet is not given to a block that is not the start of an item:
        ("<ul><li>a</li></ul><p>b</p>", "<ul><li><p>a</p></li></ul><p>b</p>"),
        ("<ul><li></li></ul><p>b</p>", "<ul></ul><p>b</p>"),
        (
            '<ul type="none"><li>a</li></ul><p>b</p>',
            '<ul type="none"><li><p>a</p></li></ul><p>b</p>',
        ),
    ],
)
def test_html_list_item_starting_with_a_paragraph(tmp_path, with_p, without_p):
    "<li><p>...</p></li> has the same bullet and indentation as <li>...</li>"
    same_margin = {"li": TextStyle(l_margin=5, t_margin=3), "p": TextStyle(t_margin=3)}
    pdfs = []
    for html in (with_p, without_p):
        pdf = FPDF()
        pdf.add_page()
        pdf.write_html(html, tag_styles=same_margin)
        pdfs.append(pdf)
    assert_pdf_equal(pdfs[0], pdfs[1], tmp_path)


def test_html_img_alt():
    pdf = FPDF()
    pdf.add_page()
    img = HERE.parent / "image/png_images/c636287a4d7cb1a36362f7f236564cef.png"
    pdf.write_html(
        f'<img src="{img}" alt="Red &amp; blue"><img src="{img}" alt=""><img src="{img}">'
    )
    reader = PdfReader(BytesIO(pdf.output()))
    figures = reader.root_object["/StructTreeRoot"]["/K"][0]["/K"]
    assert [figure["/Alt"] for figure in figures] == ["Red & blue"]


@pytest.mark.parametrize("img", ['<img src="">', '<img src=" ">', "<img src>"])
def test_html_img_with_empty_source_is_ignored(img, tmp_path):
    assert_pdf_equal(
        render_html(f"<p>a{img}b</p>"), render_html("<p>a<img>b</p>"), tmp_path
    )


@pytest.mark.parametrize(
    "html",
    [
        "<p>before{img}after</p>",
        "before{img}after",
        '<p align="center">before<br>{img}<br>after</p>',
        "<ul><li>before{img}after</li></ul>",
        "<h1>before{img}after</h1>",
    ],
)
def test_html_img_between_texts(html):
    "Like in browsers, the image is below the text before it, and above the text after it."
    img = '<img src="docs/fpdf2-logo.png" width="100" height="50">'
    content = render_html(html.format(img=img)).pages[1].contents.decode("latin-1")
    before_y, after_y = (
        float(re.search(rf"BT \S+ (\S+) Td [^\n]*\({text}\) Tj", content).group(1))
        for text in ("before", "after")
    )
    img_h, img_y = (
        float(value)
        for value in re.search(r"(\S+) \S+ (\S+) cm /I\d+ Do", content).groups()
    )
    assert before_y > img_y + img_h
    assert after_y < img_y


def test_html_img_moved_to_the_next_page_after_a_text():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_y(pdf.h - pdf.b_margin - 10)
    pdf.write_html('<p>text<img src="docs/fpdf2-logo.png" width="100" height="50"></p>')
    pages = [page.contents.decode("latin-1") for page in pdf.pages.values()]
    assert ["(text) Tj" in page for page in pages] == [True, False]
    assert [" Do" in page for page in pages] == [False, True]


@pytest.mark.parametrize(
    "html",
    [
        "before{img}",
        "before{img} ",
        "before{img}{img}",
        "before{img}between{img}",
        "before{img}after",
        "{img}after",
    ],
)
def test_html_img_bottom_margin_of_the_paragraph(html):
    "The bottom margin is added once, also when the paragraph ends with an image."
    html = html.format(img='<img src="docs/fpdf2-logo.png" width="100" height="50">')
    ends = []
    for b_margin in (0, 20):
        pdf = FPDF()
        pdf.add_page()
        pdf.write_html(f"<p>{html}</p>", tag_styles={"p": TextStyle(b_margin=b_margin)})
        ends.append(pdf.y)
    assert ends[1] - ends[0] == pytest.approx(20)


def test_html_center_nested_blocks(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        "<center><p>paragraph</p>text after it<h2>heading</h2>"
        '<p align="left">explicitly left</p></center>'
        "<p>after center</p>"
    )
    assert_pdf_equal(pdf, HERE / "html_center_nested_blocks.pdf", tmp_path)


def test_html_div_starts_a_new_line(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html(
        "<div>first</div>\n<div><b>second</b></div>third"
        "<div>fourth<br></div><div>&nbsp;</div><div>sixth</div>"
        "<ul><li><div>item</div><div>more</div></li></ul>"
    )
    expected = FPDF()
    expected.add_page()
    expected.write_html(
        "first<br><b>second</b><br>third<br>fourth<br>&nbsp;<br>sixth"
        "<ul><li>item<br>more</li></ul>"
    )
    assert_pdf_equal(pdf, expected, tmp_path)


def test_html_div_keeps_the_white_space_of_pre(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.write_html("<div><pre>    <b>x</b></pre></div>")
    expected = FPDF()
    expected.add_page()
    expected.write_html("<pre>    <b>x</b></pre>")
    assert_pdf_equal(pdf, expected, tmp_path)
