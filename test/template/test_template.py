import json
import locale
from pathlib import Path
from pytest import mark, raises, warns
import qrcode
from fpdf.template import Template, FPDFException
from ..conftest import assert_pdf_equal
from test.template.charwrap_test_elements import elements as charwrap_elements

HERE = Path(__file__).resolve().parent


def test_template_nominal_hardcoded(tmp_path):
    """Taken from docs/Templates.md"""
    elements = [
        {
            "name": "company_logo",
            "type": "I",
            "x1": 20,
            "y1": 20,
            "x2": 70,
            "y2": 70,
            "font": None,
            "size": 0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "foreground": 0,
            "text": "logo",
            "priority": 2,
        },
        {
            "name": "company_name",
            "type": "T",
            "x1": 20,
            "y1": 75,
            "x2": 118,
            "y2": 90,
            "font": "helvetica",
            "size": 12,
            "bold": 1,
            "italic": 1,
            "underline": 1,
            "foreground": 0,
            "text": "",
            "priority": 2,
            # multiline is optional, so we test some items without it.
        },
        {
            "name": "multiline_text",
            "type": "T",
            "x1": 20,
            "y1": 100,
            "x2": 40,
            "y2": 105,
            "font": "helvetica",
            "size": 12,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "foreground": 0,
            "background": 0x88FF00,
            "text": "Lorem ipsum dolor sit amet, consectetur adipisici elit",
            "priority": 2,
            "multiline": True,
        },
        {
            "name": "box",
            "type": "B",
            "x1": 15,
            "y1": 15,
            "x2": 185,
            "y2": 260,
            "font": "helvetica",
            "size": 0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "foreground": 0,
            "text": None,
            "priority": 0,
        },
        {
            "name": "box_x",
            "type": "B",
            "x1": 95,
            "y1": 15,
            "x2": 105,
            "y2": 25,
            "font": "helvetica",
            "size": 0,
            "bold": 1,
            "italic": 0,
            "underline": 0,
            "foreground": 0,
            "text": None,
            "priority": 2,
        },
        {
            "name": "line1",
            "type": "L",
            "x1": 100,
            "y1": 25,
            "x2": 100,
            "y2": 57,
            "font": "helvetica",
            "size": 0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "foreground": 0,
            "text": None,
            "priority": 3,
            "multiline": False,
        },
        {
            "name": "barcode",
            "type": "BC",
            "x1": 20,
            "y1": 246.5,
            "x2": 140,
            "y2": 254,
            "font": "Interleaved 2of5 NT",
            "size": 0.75,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "foreground": 0,
            "text": "200000000001000159053338016581200810081",
            "priority": 3,
            "multiline": False,
        },
    ]
    tmpl = Template(format="A4", elements=elements, title="Sample Invoice")
    tmpl.add_page()
    tmpl["company_name"] = "Sample Company"
    assert tmpl["company_name"] == "Sample Company"  # testing Template.__getitem__
    tmpl["company_logo"] = HERE.parent.parent / "docs/fpdf2-logo.png"
    assert_pdf_equal(tmpl, HERE / "template_nominal_hardcoded.pdf", tmp_path)


def test_template_nominal_json(tmp_path):
    """The contents of "nominal.json" must be exactly equivalent to the
    literal dict in test_template_nominal_hardcoded() above, since
    the same test file is used.
    When changes are necessary, ideally edit the JSON, then generate the Python
    list-of-dicts from that.
    """
    tmpl = Template(format="A4", title="Sample Invoice")
    tmpl.add_page()
    tmpl.parse_json(HERE / "nominal.json")
    tmpl["company_name"] = "Sample Company"
    assert tmpl["company_name"] == "Sample Company"  # testing Template.__getitem__
    tmpl["company_logo"] = HERE.parent.parent / "docs/fpdf2-logo.png"
    assert_pdf_equal(tmpl, HERE / "template_nominal_hardcoded.pdf", tmp_path)


def test_template_csv_barcode_type_with_padding():
    """A barcode row needs no x2, whatever whitespace surrounds its type.

    The type is stripped before it is converted, but the check that exempts
    BC and C39 from the mandatory x2 read the raw field, so a space after the
    delimiter made an optional x2 mandatory.
    """
    tmpl = Template()
    tmpl.parse_csv(HERE / "barcode_padded_type.csv", delimiter=";")
    (element,) = tmpl.elements
    assert element["type"] == "BC"
    assert element["x2"] == 0  # load_elements() defaults missing barcode x2 to zero.


def test_template_getitem_case_insensitive():
    """Element names are case-insensitive for "in" and for setting a value,
    so reading a value must be too."""
    elements = [
        {
            "name": "Title",
            "type": "T",
            "x1": 20,
            "y1": 20,
            "x2": 100,
            "y2": 30,
            "font": "helvetica",
            "size": 12,
            "text": "default title",
        }
    ]
    tmpl = Template(elements=elements)
    assert "Title" in tmpl and "TITLE" in tmpl
    assert tmpl["Title"] == "default title"
    assert tmpl["TITLE"] == "default title"
    tmpl["Title"] = "new title"
    assert tmpl["Title"] == "new title"
    assert tmpl["title"] == "new title"
    with raises(KeyError):
        tmpl["missing"]  # pylint: disable=pointless-statement


def test_template_csv_barcode_type_in_lower_case():
    """A barcode row needs no x2, whatever case its type is written in.

    render() looks the handler up by the upper-cased type, so "bc" draws a
    barcode, but the check that exempts BC and C39 from the mandatory x2
    compared the type as written.
    """
    tmpl = Template()
    tmpl.parse_csv(HERE / "barcode_lowercase_type.csv", delimiter=";")
    (element,) = tmpl.elements
    assert element["type"] == "bc"
    assert element["x2"] == 0  # load_elements() defaults missing barcode x2 to zero.


def test_template_barcode_type_in_lower_case():
    """The x2 and size defaults of a barcode element ignore the type's case."""
    tmpl = Template(
        elements=[
            {"name": "bc", "type": "bc", "x1": 20, "y1": 20, "y2": 30},
            {"name": "c39", "type": "c39", "x1": 20, "y1": 40, "y2": 50},
        ]
    )
    bc, c39 = tmpl.elements
    assert bc["x2"] == 0
    assert c39["x2"] == 0


def test_template_code39_legacy_lower_case(tmp_path):
    """The legacy x/y/w/h keys of a C39 element are read whatever its case.

    Same values and reference file as test_template_code39_legacy.
    """
    elements = [
        {
            "name": "code39",
            "type": "c39",
            "x": 40,
            "y": 50,
            "w": 1.5,
            "h": 20,
            "text": "*Code 39 barcode*",
            "priority": 1,
        },
    ]
    with warns(DeprecationWarning):
        tmpl = Template(format="A4", title="Sample Code 39 barcode", elements=elements)
        tmpl.add_page()
        assert_pdf_equal(tmpl, HERE / "template_code39.pdf", tmp_path)


def test_template_nominal_csv(tmp_path):
    """Same data as in docs/Templates.md
    The numeric_text tests for a regression."""
    tmpl = Template(format="A4", title="Sample Invoice")
    tmpl.parse_csv(HERE / "template_definition.csv", delimiter=";")
    tmpl.add_page()
    tmpl["empty_fields"] = "empty"
    assert_pdf_equal(tmpl, HERE / "template_nominal_csv.pdf", tmp_path)

    tmpl = Template(format="A4", title="Sample Invoice")
    tmpl.parse_csv(HERE / "template_definition.csv", delimiter=";", encoding="utf-8")
    tmpl.add_page()
    tmpl["empty_fields"] = "empty"
    assert_pdf_equal(tmpl, HERE / "template_nominal_csv.pdf", tmp_path)


def test_template_multipage(tmp_path):
    """Testing a Template() populating several pages."""
    tmpl = Template(format="A4", title="Sample Invoice")
    tmpl.parse_csv(HERE / "template_definition.csv", delimiter=";")
    tmpl.add_page()
    tmpl["name0"] = "Joe Doe"
    tmpl["title0"] = "Director"
    tmpl.add_page()
    tmpl["name0"] = "Jane Doe"
    tmpl["title0"] = "General Manager"
    tmpl.add_page()
    tmpl["name0"] = "Heinz Mustermann"
    tmpl["title0"] = "Worker"
    assert_pdf_equal(tmpl, HERE / "template_multipage.pdf", tmp_path)


def test_template_textstyles(tmp_path):
    """Testing bold, italic, underline in template and in tags."""
    elements = [
        {
            "name": "tb",
            "type": "T",
            "x1": 20,
            "y1": 20,
            "x2": 30,
            "y2": 25,
            "text": "text bold",
            "bold": True,
        },
        {
            "name": "ti",
            "type": "T",
            "x1": 20,
            "y1": 30,
            "x2": 30,
            "y2": 35,
            "text": "text italic",
            "italic": True,
        },
        {
            "name": "tu",
            "type": "T",
            "x1": 20,
            "y1": 40,
            "x2": 30,
            "y2": 45,
            "text": "text underline",
            "underline": True,
        },
        {
            "name": "tbiu",
            "type": "T",
            "x1": 20,
            "y1": 50,
            "x2": 30,
            "y2": 55,
            "text": "text all",
            "bold": True,
            "italic": True,
            "underline": True,
        },
        {
            "name": "wb",
            "type": "W",
            "x1": 20,
            "y1": 60,
            "x2": 30,
            "y2": 65,
            "text": "write bold",
            "bold": True,
        },
        {
            "name": "wi",
            "type": "W",
            "x1": 20,
            "y1": 70,
            "x2": 30,
            "y2": 75,
            "text": "write italic",
            "italic": True,
        },
        {
            "name": "wu",
            "type": "W",
            "x1": 20,
            "y1": 80,
            "x2": 30,
            "y2": 85,
            "text": "write underline",
            "underline": True,
        },
        {
            "name": "wbiu",
            "type": "W",
            "x1": 20,
            "y1": 90,
            "x2": 30,
            "y2": 95,
            "text": "write all",
            "bold": True,
            "italic": True,
            "underline": True,
        },
        {
            "name": "tbt",
            "type": "T",
            "x1": 20,
            "y1": 100,
            "x2": 30,
            "y2": 105,
            "text": "<B>text bold tags</B>",
        },
        {
            "name": "tit",
            "type": "T",
            "x1": 20,
            "y1": 110,
            "x2": 30,
            "y2": 115,
            "text": "<I>text italic tags</I>",
        },
        {
            "name": "tut",
            "type": "T",
            "x1": 20,
            "y1": 120,
            "x2": 30,
            "y2": 125,
            "text": "<U>text underline tags</U>",
        },
        {
            "name": "wbt",
            "type": "W",
            "x1": 20,
            "y1": 130,
            "x2": 30,
            "y2": 135,
            "text": "<B>write bold tags</B>",
        },
        {
            "name": "wit",
            "type": "W",
            "x1": 20,
            "y1": 140,
            "x2": 30,
            "y2": 145,
            "text": "<I>write italic tags</I>",
        },
        {
            "name": "wut",
            "type": "W",
            "x1": 20,
            "y1": 150,
            "x2": 30,
            "y2": 155,
            "text": "<U>write underline tags</U>",
        },
    ]
    tmpl = Template(elements=elements)
    tmpl.add_page()
    assert_pdf_equal(tmpl, HERE / "template_textstyles.pdf", tmp_path)


def test_template_item_access():
    """Testing Template() getitem/setitem."""
    elements = [
        {
            "name": "name",
            "type": "T",
            "x1": 20,
            "y1": 75,
            "x2": 30,
            "y2": 90,
            "text": "default text",
        }
    ]
    templ = Template(elements=elements)
    assert ("notthere" in templ) is False
    with raises(FPDFException):
        templ["notthere"] = "something"
    with raises(KeyError):
        # pylint: disable=pointless-statement
        templ["notthere"]
    defaultval = templ["name"]  # find in default data
    assert defaultval == "default text"
    templ["name"] = "new text"
    defaultval = templ["name"]  # find in text data
    assert defaultval == "new text"
    # bad type item access
    with raises(AssertionError):
        # pylint: disable=pointless-statement
        templ[7]
    with raises(AssertionError):
        templ[7] = 8
    with raises(AssertionError):
        # pylint: disable=pointless-statement
        7 in templ


def test_template_badinput():
    """Testing Template() with non-conforming definitions."""
    for arg in (
        "format",
        "orientation",
        "unit",
        "title",
        "author",
        "subject",
        "creator",
        "keywords",
    ):
        with raises(TypeError):
            Template(**{arg: 7})  # numeric instead of str
    elements = [{}]
    with raises(KeyError):
        tmpl = Template(elements=elements)
    elements = [{"name": "n", "type": "X"}]
    with raises(KeyError):
        tmpl = Template(elements=elements)
        tmpl.render()
    elements = [  # missing mandatory x2
        {
            "name": "n",
            "type": "T",
            "x1": 0,
            "y1": 0,
            "y2": 0,
            "text": "Hello!",
        }
    ]
    with raises(KeyError):
        tmpl = Template(elements=elements)
        tmpl["n"] = "hello"
        tmpl.render()
    elements = [  # malformed y2
        {
            "name": "n",
            "type": "T",
            "x1": 0,
            "y1": 0,
            "x2": 0,
            "y2": "x",
            "text": "Hello!",
        }
    ]
    with raises(TypeError):
        tmpl = Template(elements=elements)
        tmpl["n"] = "hello"
        tmpl.render()
    tmpl = Template()
    tmpl.add_page()
    with raises(KeyError):
        tmpl.parse_csv(HERE / "mandmissing.csv", delimiter=";")
    with raises(ValueError):
        tmpl.parse_csv(HERE / "badint.csv", delimiter=";")
    with raises(ValueError):
        tmpl.parse_csv(HERE / "badfloat.csv", delimiter=";")
    with raises(KeyError):
        tmpl.parse_csv(HERE / "badtype.csv", delimiter=";")
        tmpl.render()
    with warns(DeprecationWarning):
        Template(infile="whatever")
    with raises(AttributeError):
        with warns(DeprecationWarning):
            tmpl = Template()
            tmpl.render(dest="whatever")
    with raises(KeyError):
        tmpl.parse_json(HERE / "mandmissing.json")
    with raises(TypeError):
        tmpl.parse_json(HERE / "badtype.json")
    with raises(ValueError):
        tmpl.parse_json(HERE / "badcolor.json")


def test_template_code39(tmp_path):  # issue-161
    elements = [
        {
            "name": "code39",
            "type": "C39",
            "x1": 40,
            "y1": 50,
            "y2": 70,
            "size": 1.5,
            "text": "*Code 39 barcode*",
            "priority": 1,
        },
    ]
    tmpl = Template(format="A4", title="Sample Code 39 barcode", elements=elements)
    tmpl.add_page()
    assert_pdf_equal(tmpl, HERE / "template_code39.pdf", tmp_path)


def test_template_code39_legacy(tmp_path):
    # check that old parameters still work
    # This uses the same values as above, and compares to the same file.
    elements = [
        {
            "name": "code39",
            "type": "C39",
            "x": 40,
            "y": 50,
            "w": 1.5,
            "h": 20,
            "text": "*Code 39 barcode*",
            "priority": 1,
        },
    ]
    with warns(DeprecationWarning):
        tmpl = Template(format="A4", title="Sample Code 39 barcode", elements=elements)
        tmpl.add_page()
        assert_pdf_equal(tmpl, HERE / "template_code39.pdf", tmp_path)


def test_template_code39_defaultheight(tmp_path):  # height <= 0 invokes default
    elements = [
        {
            "name": "code39",
            "type": "C39",
            "x1": 40,
            "y1": 50,
            "y2": 50,
            "size": 1.5,
            "text": "*Code 39 barcode*",
            "priority": 1,
        },
    ]
    tmpl = Template(format="A4", title="Sample Code 39 barcode", elements=elements)
    tmpl.add_page()
    assert_pdf_equal(tmpl, HERE / "template_code39_defaultheight.pdf", tmp_path)


def test_template_qrcode(tmp_path):  # issue-175
    elements = [
        {
            "name": "barcode_0",
            "type": "I",
            "x1": 50,
            "y1": 50,
            "x2": 100,
            "y2": 100,
            "priority": 0,
            "text": None,
        },
        {
            "name": "barcode_1",
            "type": "I",
            "x1": 150,
            "y1": 150,
            "x2": 200,
            "y2": 200,
            "priority": 0,
            "text": None,
        },
    ]
    tmpl = Template(format="letter", elements=elements)
    tmpl.add_page()
    tmpl["barcode_0"] = qrcode.make("Test 0").get_image()
    tmpl["barcode_1"] = qrcode.make("Test 1").get_image()
    assert_pdf_equal(tmpl, HERE / "template_qrcode.pdf", tmp_path)


def test_rect_background(tmp_path):  # issue-203
    elements = [
        {
            "name": "A rectangle",
            "type": "B",
            "background": 0x80FF00,
            "foreground": 0x80FF00,
            "text": None,
            "priority": 1,
            "x1": 50,
            "y1": 50,
            "x2": 150,
            "y2": 150,
        },
    ]
    tmpl = Template(format="A4", elements=elements)
    tmpl.add_page()
    assert_pdf_equal(tmpl, HERE / "template_rect_background.pdf", tmp_path)


def test_template_justify(tmp_path):  # issue-207
    elements = [
        {
            "name": "paragraph",
            "type": "T",
            "x1": 10,
            "y1": 15,
            "x2": 580,
            "y2": 45,
            "font": "helvetica",
            "size": 16,
            "align": "J",
            "text": "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore"
            " et dolore magna aliqua. Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi"
            " ut aliquip ex ea commodo consequat. Duis aute irure dolor in reprehenderit in voluptate velit"
            " esse cillum dolore eu fugiat nulla pariatur. Excepteur sint occaecat cupidatat non proident,"
            " sunt in culpa qui officia deserunt mollit anim id est laborum.",
            "priority": 1,
            "multiline": True,
        },
    ]
    tmpl = Template(format="A4", unit="pt", elements=elements)
    tmpl.add_page()
    assert_pdf_equal(tmpl, HERE / "template_justify.pdf", tmp_path)


@mark.parametrize(
    "unit, mm_to_unit",
    [("mm", 1), ("cm", 1 / 10), ("in", 1 / 25.4), ("pt", 72 / 25.4)],
)
def test_template_split_multicell(unit, mm_to_unit):
    # The element is 40 mm wide, whatever the unit used to define it:
    elements = [
        {
            "name": "multiline_text",
            "type": "T",
            "x1": 20 * mm_to_unit,
            "y1": 100 * mm_to_unit,
            "x2": 60 * mm_to_unit,
            "y2": 105 * mm_to_unit,
            "font": "helvetica",
            "size": 12,
            "text": "Lorem ipsum",
        }
    ]
    text = (
        "Lorem ipsum dolor sit amet, consetetur sadipscing elitr,"
        " sed diam nonumy eirmod tempor invidunt ut labore et dolore"
        " magna aliquyam erat, sed diam voluptua."
    )
    expected = [
        "Lorem ipsum dolor",
        "sit amet, consetetur",
        "sadipscing elitr, sed",
        "diam nonumy",
        "eirmod tempor",
        "invidunt ut labore et",
        "dolore magna",
        "aliquyam erat, sed",
        "diam voluptua.",
    ]
    tmpl = Template(format="A4", unit=unit, elements=elements)
    res = tmpl.split_multicell(text, "multiline_text")
    assert res == expected


def test_template_wrapmode(tmp_path):
    # Test that wrap mode can optionally be used to set wrapping using characters instead of words.
    tmpl = Template(elements=charwrap_elements)
    tmpl.add_page()
    assert_pdf_equal(tmpl, HERE / "template_wrapmode.pdf", tmp_path)


@mark.parametrize("encoding", ["utf-8", "UTF8", "locale"])
def test_template_csv_and_json_with_a_byte_order_mark(tmp_path, monkeypatch, encoding):
    monkeypatch.setattr(locale, "getencoding", lambda: "utf-8")
    # as written by Excel for "CSV UTF-8"
    csv_path = tmp_path / "bom.csv"
    csv_path.write_text("name,T,10,10,50,20\n", encoding="utf-8-sig")
    tmpl = Template()
    tmpl.parse_csv(csv_path, encoding=encoding)
    assert tmpl.keys == ["name"]

    json_path = tmp_path / "bom.json"
    json_path.write_text(
        '[{"name": "name", "type": "T", "x1": 10, "y1": 10, "x2": 50, "y2": 20}]',
        encoding="utf-8-sig",
    )
    tmpl = Template()
    tmpl.parse_json(json_path, encoding=encoding)
    assert tmpl.keys == ["name"]


def test_template_csv_with_the_locale_encoding(tmp_path, monkeypatch):
    monkeypatch.setattr(locale, "getencoding", lambda: "cp1252")
    csv_path = tmp_path / "locale.csv"
    csv_path.write_text("na\u00efve,T,10,10,50,20\n", encoding="cp1252")
    tmpl = Template()
    tmpl.parse_csv(csv_path, encoding="locale")
    assert tmpl.keys == ["na\u00efve"]


@mark.parametrize(
    "color, expected", [("#f00", 0xFF0000), ("#0A8", 0x00AA88), ("#ff0000", 0xFF0000)]
)
def test_template_parse_json_hex_color(tmp_path, color, expected):
    element = {"name": "text", "type": "T", "x1": 10, "y1": 10, "x2": 60, "y2": 20}
    path = tmp_path / "template.json"
    path.write_text(
        json.dumps([{**element, "foreground": color, "background": color}]),
        encoding="utf-8",
    )
    template = Template()
    template.parse_json(path)
    assert template.elements[0]["foreground"] == expected
    assert template.elements[0]["background"] == expected


@mark.parametrize("blank", ["\n", ",,,,,,\n", "  \n"])
def test_template_csv_with_blank_rows(tmp_path, blank):
    # an empty line, or a row of empty fields, as spreadsheets export
    csv_path = tmp_path / "blank_rows.csv"
    csv_path.write_text(
        f"first,T,10,10,50,20\n{blank}second,T,10,30,50,40\n{blank}", encoding="utf-8"
    )
    tmpl = Template()
    tmpl.parse_csv(csv_path)
    assert tmpl.keys == ["first", "second"]


def test_template_with_no_elements():
    tmpl = Template(elements=[])
    tmpl.add_page()
    tmpl.render()

    assert not tmpl.keys
    assert "a" not in tmpl


def test_template_getitem_of_element_without_default_text(tmp_path):
    """An element with no text can be read before a value is set for it."""
    csv_file = tmp_path / "template.csv"
    csv_file.write_text("title,T,10,10,100,20,helvetica,12\n", encoding="utf-8")
    tmpl = Template()
    tmpl.parse_csv(csv_file, encoding="utf-8")
    assert "title" in tmpl
    assert tmpl["title"] is None
    tmpl["title"] = "new title"
    assert tmpl["title"] == "new title"
