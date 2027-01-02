from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from fpdf import FPDF
from fpdf.annotations import AnnotationDict
from fpdf.actions import (
    GoToAction,
    GoToRemoteAction,
    LaunchAction,
    NamedAction,
    URIAction,
)
from fpdf.enums import AnnotationFlag, AnnotationName
from fpdf.syntax import DestinationXYZ

from test.conftest import assert_pdf_equal, EPOCH, LOREM_IPSUM

HERE = Path(__file__).resolve().parent


@pytest.mark.parametrize(
    "flags, expected",
    [
        (("PRINT", "PRINT"), 4),
        ((AnnotationFlag.PRINT, "PRINT"), 4),
        (("PRINT", "NO_ZOOM", "PRINT"), 12),
        ((), 0),
    ],
)
def test_text_annotation_repeated_flags(flags, expected):
    pdf = FPDF()
    pdf.add_page()
    pdf.text_annotation(x=20, y=20, text="Annotation", flags=flags)

    annotation = pdf.pages[1].annots[0]
    assert annotation.f == expected
    assert f"/F {expected}" in annotation.serialize()


def test_text_annotation(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    all_visible_flags = (
        "PRINT",
        "NO_ZOOM",
        "NO_ROTATE",
        "READ_ONLY",
        "LOCKED",
        "TOGGLE_NO_VIEW",
        "LOCKED_CONTENTS",
    )
    for i, flags in enumerate((("PRINT",), all_visible_flags)):
        for j, flag in enumerate(flags):
            pdf.text(x=15 + 50 * i, y=10 + 5 * j, text=flag)
        for j, name in enumerate(
            (None,)
            + tuple(AnnotationName.__members__.keys())
            + tuple(AnnotationName.__members__.values())
        ):
            pdf.text_annotation(
                x=20 + 50 * i,
                y=50 + 15 * j,
                text=f"This is a {name or 'default'} annotation.",
                name=name,
                flags=flags,
            )
    assert_pdf_equal(pdf, HERE / "text_annotation.pdf", tmp_path)


def test_named_actions(tmp_path):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=24)
    pdf.add_page()
    pdf.text(x=80, y=140, text="First page")
    pdf.add_page()
    pdf.underline = True
    for x, y, named_action in (
        (40, 80, "NextPage"),
        (120, 80, "PrevPage"),
        (40, 200, "FirstPage"),
        (120, 200, "LastPage"),
    ):
        pdf.text(x=x, y=y, text=named_action)
        pdf.add_action(
            NamedAction(named_action),
            x=x,
            y=y - pdf.font_size,
            w=pdf.get_string_width(named_action),
            h=pdf.font_size,
        )
    pdf.underline = False
    pdf.add_page()
    pdf.text(x=80, y=140, text="Last page")
    assert_pdf_equal(pdf, HERE / "named_actions.pdf", tmp_path)


def test_goto_action(tmp_path):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=24)
    pdf.add_page()
    x, y, text = 80, 140, "GoTo action"
    pdf.text(x=x, y=y, text=text)
    pdf.add_action(
        GoToAction(dest=DestinationXYZ(page=2, top=pdf.h_pt)),
        x=x,
        y=y - pdf.font_size,
        w=pdf.get_string_width(text),
        h=pdf.font_size,
    )
    pdf.add_page()
    pdf.text(x=80, y=140, text="Page 2")
    assert_pdf_equal(pdf, HERE / "goto_action.pdf", tmp_path)


def test_goto_action_named_destination(tmp_path):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=24)
    pdf.add_page()
    x, y, text = 80, 140, "GoTo action"
    pdf.text(x=x, y=y, text=text)
    pdf.add_action(
        GoToAction(dest="#page2"),
        x=x,
        y=y - pdf.font_size,
        w=pdf.get_string_width(text),
        h=pdf.font_size,
    )
    pdf.add_page()
    pdf.add_link(y=140, name="page2")
    pdf.text(x=80, y=140, text="Page 2")
    assert_pdf_equal(pdf, HERE / "goto_action_named_destination.pdf", tmp_path)


def test_goto_remote_action(tmp_path):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=24)
    pdf.add_page()
    x, y, text = 80, 140, "GoTo-Remote action"
    pdf.text(x=x, y=y, text=text)
    dest = DestinationXYZ(page=1, top=pdf.h_pt)
    pdf.add_action(
        GoToRemoteAction("goto_action.pdf", dest=dest),
        x=x,
        y=y - pdf.font_size,
        w=pdf.get_string_width(text),
        h=pdf.font_size,
    )
    assert_pdf_equal(pdf, HERE / "goto_remote_action.pdf", tmp_path)


def test_launch_action(tmp_path):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=24)
    pdf.add_page()
    x, y, text = 80, 140, "Launch action"
    pdf.text(x=x, y=y, text=text)
    pdf.add_action(
        LaunchAction(file="goto_action.pdf"),
        x=x,
        y=y - pdf.font_size,
        w=pdf.get_string_width(text),
        h=pdf.font_size,
    )
    assert_pdf_equal(pdf, HERE / "launch_action.pdf", tmp_path)


def test_goto_remote_action_page_of_the_other_document():
    pdf = FPDF()
    pdf.add_page()
    # The same destination can be used in this document & in the other one:
    dest = DestinationXYZ(page=2, top=pdf.h_pt)
    pdf.add_action(GoToRemoteAction("other.pdf", dest), x=10, y=10, w=50, h=10)
    pdf.add_action(GoToAction(dest), x=10, y=30, w=50, h=10)
    # This document has less pages than the other one:
    dest = DestinationXYZ(page=12, top=pdf.h_pt)
    pdf.add_action(GoToRemoteAction("other.pdf", dest), x=10, y=50, w=50, h=10)
    pdf.add_page()

    reader = PdfReader(BytesIO(pdf.output()))
    remote, local, remote_page_12 = (
        annot["/A"]["/D"][0] for annot in reader.pages[0]["/Annots"]
    )
    # In another document, the first page is the page 0:
    assert remote == 1
    assert reader.get_page_number(local.get_object()) == 1
    assert remote_page_12 == 11


@pytest.mark.parametrize(
    "action",
    (
        NamedAction("NextPage"),
        LaunchAction("other.pdf"),
        URIAction("https://py-pdf.github.io/fpdf2/"),
        GoToRemoteAction("other.pdf", DestinationXYZ(page=1, top=0)),
    ),
)
def test_add_action_is_a_link(action):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_action(action, x=10, y=10, w=50, h=10)
    (annot,) = PdfReader(BytesIO(pdf.output())).pages[0]["/Annots"]
    assert annot["/Subtype"] == "/Link"


def test_highlighted(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=24)
    with pdf.highlight("Highlight comment", type="Squiggly", modification_time=EPOCH):
        pdf.text(50, 50, "Line 1")
        pdf.set_y(50)
        pdf.multi_cell(w=30, text="Line 2")
    pdf.cell(w=60, text="Not highlighted", border=1)
    assert_pdf_equal(pdf, HERE / "highlighted.pdf", tmp_path)


def test_highlighted_over_page_break(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=24)
    pdf.write(text=LOREM_IPSUM)
    pdf.ln()
    with pdf.highlight("Comment", title="Freddy Mercury", modification_time=EPOCH):
        pdf.write(text=LOREM_IPSUM)
    assert_pdf_equal(pdf, HERE / "highlighted_over_page_break.pdf", tmp_path)


def test_ink_annotation(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=24)
    pdf.text(50, 50, "Some text")
    pdf.ink_annotation(
        [(40, 50), (70, 25), (100, 50), (70, 75), (40, 50)],
        title="Lucas",
        text="Hello world!",
    )
    assert_pdf_equal(pdf, HERE / "ink_annotation.pdf", tmp_path)


def test_ink_annotation_empty_coords():
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(ValueError, match="coords must contain at least one point"):
        pdf.ink_annotation([])


@pytest.mark.parametrize(
    "coords",
    [[(10, 10), (float("nan"), 20)], [(float("inf"), 10)], [(10, float("-inf"))]],
    ids=["nan", "inf", "-inf"],
)
def test_ink_annotation_non_finite_coords(coords):
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(ValueError, match="coords must contain finite numbers"):
        pdf.ink_annotation(coords, title="Ink")


@pytest.mark.parametrize("make", [iter, tuple, list], ids=["iterator", "tuple", "list"])
def test_ink_annotation_accepts_any_iterable_of_coords(make):
    pdf = FPDF(unit="pt")
    pdf.add_page()
    annotation = pdf.ink_annotation(make([(10, 10), (20, 30)]), title="Ink")
    # page height is 841.89pt: y=10 and y=30 become 831.89 and 811.89
    assert annotation.ink_list == "[[10 831.89 20 811.89]]"
    assert annotation.rect == "[10 811.89 20 831.89]"


def test_ink_annotation_empty_iterator():
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(ValueError, match="coords must contain at least one point"):
        pdf.ink_annotation(iter([]))


def test_ink_annotation_rect_encloses_the_path():
    pdf = FPDF(unit="pt")
    pdf.add_page()
    annotation = pdf.ink_annotation([(100, 50), (200, 150)])
    # page height is 841.89pt: y=150 and y=50 become 691.89 and 791.89
    assert annotation.rect == "[100 691.89 200 791.89]"


def test_free_text_annotation_all_parameters(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=24)
    pdf.text(x=50, y=50, text="Some text.")
    pdf.set_font_size(12)
    pdf.set_draw_color(255, 0, 0)
    pdf.free_text_annotation(
        x=100,
        y=130,
        text="This is a free text annotation.",
        w=150,
        h=15,
    )
    assert_pdf_equal(pdf, HERE / "free_text_annotation_all_parameters.pdf", tmp_path)


def test_free_text_annotation_text_parameter(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=24)
    pdf.text(x=50, y=50, text="Some text.")
    pdf.set_font_size(12)
    pdf.free_text_annotation(text="This is a free text annotation.")
    assert_pdf_equal(pdf, HERE / "free_text_annotation_text_parameter.pdf", tmp_path)


def test_free_text_annotation_width_parameter(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=24)
    pdf.text(x=50, y=50, text="Some text.")
    pdf.set_font_size(12)
    pdf.free_text_annotation(text="This is a free text annotation.", w=80)
    assert_pdf_equal(pdf, HERE / "free_text_annotation_width_parameter.pdf", tmp_path)


def test_annotation_numbers_preserve_rounding():
    annotation = AnnotationDict(
        subtype="Ink",
        x=10.0,
        y=20.1234,
        width=30.0,
        height=5.0,
        border_width=1.0,
        color=(0.0, 0.123456789012345, 1.0),
        quad_points=(10.0, 20.1234),
        ink_list=(10.0, 20.1234),
    )
    assert annotation.rect == "[10 15.12 40 20.12]"
    assert annotation.border == "[0 0 1]"
    assert annotation.c == "[0 0.123456789012345 1]"
    assert annotation.quad_points == "[10 20.12]"
    assert annotation.ink_list == "[[10 20.12]]"


@pytest.mark.parametrize(
    "color, border_width",
    [((1e-5, 0.5, 1.0), 0), ((0.0, 0.5, 1.0), 1e-5)],
)
def test_annotation_small_numbers_are_valid_pdf_numbers(color, border_width):
    pdf = FPDF()
    pdf.add_page()
    pdf.text_annotation(x=10, y=10, text="Note", color=color, border_width=border_width)
    reader = PdfReader(BytesIO(pdf.output()))
    annotation = reader.get_page(0)["/Annots"][0].get_object()
    assert list(annotation["/C"]) == pytest.approx(color)
    assert list(annotation["/Border"]) == pytest.approx([0, 0, border_width])


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "add_annotation",
    [
        lambda pdf, value: pdf.link(
            x=value, y=10, w=20, h=5, link="https://py-pdf.github.io"
        ),
        lambda pdf, value: pdf.link(
            x=10, y=10, w=value, h=5, link="https://py-pdf.github.io"
        ),
        lambda pdf, value: pdf.text_annotation(x=10, y=value, text="Note"),
        lambda pdf, value: pdf.free_text_annotation("Note", x=10, y=10, w=value, h=5),
    ],
)
def test_annotation_non_finite_position_or_size(add_annotation, value):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica")
    with pytest.raises(ValueError, match="must be finite numbers"):
        add_annotation(pdf, value)


@pytest.mark.parametrize("border_width", [-1, float("nan"), float("inf")])
@pytest.mark.parametrize(
    "add_annotation",
    [
        lambda pdf, border_width: pdf.link(
            10, 10, 20, 5, "https://py-pdf.github.io", border_width=border_width
        ),
        lambda pdf, border_width: pdf.ink_annotation(
            [(10, 10), (20, 20)], border_width=border_width
        ),
    ],
    ids=["link", "ink_annotation"],
)
def test_annotation_invalid_border_width(add_annotation, border_width):
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(ValueError, match="border width must be zero or a positive"):
        add_annotation(pdf, border_width)


def test_text_markup_annotation_rect_encloses_quad_points():
    pdf = FPDF()
    pdf.add_page()
    # one quadrilateral: x from 100 to 200, y from 600 to 620
    quad_points = (100, 620, 200, 620, 100, 600, 200, 600)
    annotation = pdf.add_text_markup_annotation(
        "Highlight", "Comment", quad_points=quad_points
    )
    assert annotation.rect == "[100 600 200 620]"


@pytest.mark.parametrize(
    "color,expected",
    (("#ff0000", [1, 0, 0]), ("#000", [0, 0, 0]), ((0, 1, 0), [0, 1, 0])),
)
def test_annotation_color_as_hex_string(color, expected):
    pdf = FPDF()
    pdf.set_font("helvetica")
    pdf.add_page()
    with pdf.highlight("highlight", color=color):
        pdf.cell(text="text")
    pdf.ink_annotation([(10, 10), (20, 20)], color=color)
    pdf.free_text_annotation("free text", 10, 30, color=color)
    annots = PdfReader(BytesIO(pdf.output())).pages[0]["/Annots"]
    assert [list(annot.get_object()["/C"]) for annot in annots] == [expected] * 3
