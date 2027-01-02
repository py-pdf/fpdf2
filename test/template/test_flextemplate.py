import re
from pathlib import Path
from pytest import raises
import qrcode
from fpdf.errors import FPDFException
from fpdf.fpdf import FPDF
from fpdf.template import FlexTemplate
from ..conftest import assert_pdf_equal, EPOCH
from test.template.charwrap_test_elements import elements as charwrap_elements
import pytest

HERE = Path(__file__).resolve().parent


def test_flextemplate_offset(tmp_path):
    elements = [
        {
            "name": "box",
            "type": "B",
            "x1": 0,
            "y1": 0,
            "x2": 50,
            "y2": 50,
        },
        {
            "name": "d1",
            "type": "L",
            "x1": 0,
            "y1": 0,
            "x2": 50,
            "y2": 50,
        },
        {
            "name": "d2",
            "type": "L",
            "x1": 0,
            "y1": 50,
            "x2": 50,
            "y2": 0,
        },
        {
            "name": "label",
            "type": "T",
            "x1": 0,
            "y1": 52,
            "x2": 50,
            "y2": 57,
            "text": "Label",
        },
    ]
    pdf = FPDF()
    pdf.add_page()
    templ = FlexTemplate(pdf, elements)
    templ["label"] = "Offset: 50 / 50 mm"
    templ.render(offsetx=50, offsety=50)
    templ["label"] = "Offset: 50 / 120 mm"
    templ.render(offsetx=50, offsety=120)
    templ["label"] = "Offset: 120 / 50 mm, Scale: 0.5"
    templ.render(offsetx=120, offsety=50, scale=0.5)
    templ["label"] = "Offset: 120 / 120 mm, Rotate: 30°, Scale: 0.5"
    templ.render(offsetx=120, offsety=120, rotate=30.0, scale=0.5)
    assert_pdf_equal(pdf, HERE / "flextemplate_offset.pdf", tmp_path)


def test_flextemplate_multipage(tmp_path):
    elements = [
        {
            "name": "box",
            "type": "B",
            "x1": 0,
            "y1": 0,
            "x2": 50,
            "y2": 50,
        },
        {
            "name": "d1",
            "type": "L",
            "x1": 0,
            "y1": 0,
            "x2": 50,
            "y2": 50,
        },
        {
            "name": "d2",
            "type": "L",
            "x1": 0,
            "y1": 50,
            "x2": 50,
            "y2": 0,
        },
        {
            "name": "e",
            "type": "E",
            "x1": 0,
            "y1": 50,
            "x2": 50,
            "y2": 0,
        },
        {
            "name": "label",
            "type": "T",
            "x1": 0,
            "y1": 52,
            "x2": 50,
            "y2": 57,
            "text": "Label",
        },
    ]
    pdf = FPDF()
    pdf.add_page()
    tmpl_0 = FlexTemplate(pdf, elements)
    tmpl_0["label"] = "Offset: 50 / 50 mm"
    tmpl_0.render(offsetx=50, offsety=50)
    tmpl_0["label"] = "Offset: 50 / 120 mm"
    tmpl_0.render(offsetx=50, offsety=120)
    tmpl_0["label"] = "Offset: 120 / 50 mm"
    tmpl_0.render(offsetx=120, offsety=50)
    tmpl_0["label"] = "Offset: 120 / 120 mm"
    tmpl_0.render(offsetx=120, offsety=120, rotate=30.0)
    pdf.add_page()
    tmpl_0["label"] = "Offset: 120 / 50 mm"
    tmpl_0.render(offsetx=120, offsety=50)
    tmpl_0["label"] = "Offset: 120 / 120 mm"
    tmpl_0.render(offsetx=120, offsety=120, rotate=30.0)
    tmpl_1 = FlexTemplate(pdf)
    tmpl_1.parse_csv(HERE / "template_definition.csv", delimiter=";")
    tmpl_1.render()
    assert_pdf_equal(pdf, HERE / "flextemplate_multipage.pdf", tmp_path)


def test_flextemplate_multipage_parse_json(tmp_path):
    pdf = FPDF()
    tmpl = FlexTemplate(pdf)
    tmpl.parse_json(HERE / "template_definition.json")
    # Repeat on 5 pages, changing a single setting for each page:
    for n in range(1, 6):
        pdf.add_page()
        tmpl["numeric_text"] = f"{n:03d}"
        tmpl.render()
    assert_pdf_equal(pdf, HERE / "flextemplate_multipage_parse_json.pdf", tmp_path)


def test_flextemplate_rotation(tmp_path):
    elements = [
        {
            "name": "box",
            "type": "B",
            "x1": 30,
            "y1": 0,
            "x2": 80,
            "y2": 20,
            "rotate": 10.0,
        },
        {
            "name": "line",
            "type": "L",
            "x1": 0,
            "y1": 0,
            "x2": 50,
            "y2": 20,
            "rotate": 15.0,
        },
        {
            "name": "text!",
            "type": "T",
            "x1": 40,
            "y1": 10,
            "x2": 60,
            "y2": 15,
            "text": "rotatapalooza!",
            "rotate": -15.0,
        },
        {
            "name": "multi",
            "type": "T",
            "x1": 80,
            "y1": 10,
            "x2": 100,
            "y2": 15,
            "text": "Lorem ipsum dolor sit amet, consectetur adipisici elit",
            "rotate": 90.0,
            "background": 0xEEFFFF,
            "multiline": True,
        },
        {
            "name": "write",
            "type": "W",
            "x1": 35,
            "y1": 0,
            "x2": 45,
            "y2": 5,
            "text": "Writing",
            "rotate": -30.0,
        },
        {
            "name": "barcode",
            "type": "BC",
            "x1": 60,
            "y1": 00,
            "y2": 10,
            "text": "123456",
            "size": 1,
            "rotate": 30.0,
        },
        {
            "name": "code39",
            "type": "C39",
            "x1": 80,
            "y1": 10,
            "y2": 15,
            "text": "*987*",
            "size": 1,
            "rotate": 60.0,
        },
        {
            "name": "qrcode",
            "type": "I",
            "x1": 20,
            "y1": 0,
            "x2": 30,
            "y2": 10,
            "rotate": 45,
        },
        {
            "name": "ellipse",
            "type": "E",
            "x1": 45,
            "y1": -10,
            "x2": 65,
            "y2": 0,
            "background": 0x88FFFF,
            "rotate": -45,
        },
    ]
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("courier", size=10)
    templ = FlexTemplate(pdf, elements)
    templ["qrcode"] = qrcode.make("Test 0").get_image()
    templ.render(offsetx=100, offsety=100, rotate=5)
    pdf.add_page()
    scale = 1.2
    for i in range(0, 360, 6):
        templ["qrcode"] = qrcode.make("Test 0").get_image()
        templ.render(offsetx=100, offsety=130, rotate=i, scale=scale)
        scale -= 0.01
    assert_pdf_equal(pdf, HERE / "flextemplate_rotation.pdf", tmp_path)


def test_flextemplate_badinput():
    with raises(TypeError):
        FlexTemplate("NotAnFPDF()Instance")


def test_flextemplate_elements(tmp_path):
    """Check that all elements end up in the right place."""
    grid_elements = (
        dict(name="v02", type="L", x1=20, y1=20, x2=20, y2=280),
        dict(name="v04", type="L", x1=40, y1=20, x2=40, y2=280),
        dict(name="v06", type="L", x1=60, y1=20, x2=60, y2=280),
        dict(name="v08", type="L", x1=80, y1=20, x2=80, y2=280),
        dict(name="v10", type="L", x1=100, y1=20, x2=100, y2=280),
        dict(name="v12", type="L", x1=120, y1=20, x2=120, y2=280),
        dict(name="v14", type="L", x1=140, y1=20, x2=140, y2=280),
        dict(name="v15", type="L", x1=160, y1=20, x2=160, y2=280),
        dict(name="v18", type="L", x1=180, y1=20, x2=180, y2=280),
        dict(name="h02", type="L", x1=20, y1=20, x2=180, y2=20),
        dict(name="h04", type="L", x1=20, y1=40, x2=180, y2=40),
        dict(name="h06", type="L", x1=20, y1=60, x2=180, y2=60),
        dict(name="h08", type="L", x1=20, y1=80, x2=180, y2=80),
        dict(name="h10", type="L", x1=20, y1=100, x2=180, y2=100),
        dict(name="h12", type="L", x1=20, y1=120, x2=180, y2=120),
        dict(name="h14", type="L", x1=20, y1=140, x2=180, y2=140),
        dict(name="h16", type="L", x1=20, y1=160, x2=180, y2=160),
        dict(name="h18", type="L", x1=20, y1=180, x2=180, y2=180),
        dict(name="h20", type="L", x1=20, y1=200, x2=180, y2=200),
        dict(name="h22", type="L", x1=20, y1=220, x2=180, y2=220),
        dict(name="h24", type="L", x1=20, y1=240, x2=180, y2=240),
        dict(name="h26", type="L", x1=20, y1=260, x2=180, y2=260),
        dict(name="h28", type="L", x1=20, y1=280, x2=180, y2=280),
    )
    text_elements = (
        dict(
            name="t",
            type="T",
            x1=0,
            y1=0,
            x2=10,
            y2=4,
            text="text0",
            background=0xFFFF00,
        ),
        dict(
            name="t2",
            type="T",
            x1=20,
            y1=0,
            x2=30,
            y2=4,
            text="text2",
            background=0xFFBB00,
        ),
        dict(
            name="t3",
            type="T",
            x1=00,
            y1=30,
            x2=10,
            y2=34,
            text="text3",
            background=0xBBBF00,
            rotate=10,
        ),
    )
    ml_elements = (
        dict(
            name="ml",
            type="T",
            x1=0,
            y1=0,
            x2=15,
            y2=4,
            text="Lorem ipsum dolor sit amet",
            multiline=True,
        ),
        dict(
            name="ml2",
            type="T",
            x1=20,
            y1=0,
            x2=35,
            y2=4,
            text="Lorem ipsum dolor sit amet",
            multiline=True,
        ),
        dict(
            name="ml3",
            type="T",
            x1=00,
            y1=30,
            x2=15,
            y2=34,
            text="Lorem ipsum dolor sit amet",
            multiline=True,
            rotate=10,
        ),
    )
    write_elements = (
        dict(
            name="w",
            type="W",
            x1=0,
            y1=0,
            x2=10,
            y2=4,
            text="write0",
            background=0xFFFF00,
        ),
        dict(
            name="w2",
            type="W",
            x1=20,
            y1=0,
            x2=30,
            y2=4,
            text="write2",
            background=0xFFBB00,
        ),
        dict(
            name="w3",
            type="W",
            x1=00,
            y1=30,
            x2=10,
            y2=34,
            text="write3",
            background=0xBBBF00,
            rotate=10,
        ),
    )
    line_elements = (
        dict(name="l", type="L", x1=0, y1=0, x2=10, y2=0, size=2),
        dict(name="l2", type="L", x1=20, y1=0, x2=30, y2=0, size=2),
        dict(name="l3", type="L", x1=00, y1=30, x2=10, y2=30, size=2, rotate=10),
    )
    box_elements = (
        dict(name="b", type="B", x1=0, y1=0, x2=10, y2=4),
        dict(name="b2", type="B", x1=20, y1=0, x2=30, y2=4),
        dict(name="b3", type="B", x1=00, y1=30, x2=10, y2=34, rotate=10),
    )
    ellipse_elements = (
        dict(name="e", type="E", x1=0, y1=0, x2=10, y2=4),
        dict(name="e2", type="E", x1=20, y1=0, x2=30, y2=4),
        dict(name="e3", type="E", x1=00, y1=30, x2=10, y2=34, rotate=10),
    )
    bc_elements = (
        dict(name="bc", type="BC", x1=0, y1=0, x2=10, y2=4, text="98", size=1),
        dict(name="bc2", type="BC", x1=20, y1=0, x2=30, y2=4, text="01", size=1),
        dict(
            name="bc3",
            type="BC",
            x1=00,
            y1=30,
            x2=10,
            y2=34,
            text="01",
            size=1,
            rotate=10,
        ),
    )
    c39_elements = (
        dict(name="c39", type="C39", x1=0, y1=0, x2=10, y2=4, text="*xy*", size=0.7),
        dict(name="c39_2", type="C39", x1=20, y1=0, x2=30, y2=4, text="*01*", size=0.7),
        dict(
            name="c39_3",
            type="C39",
            x1=00,
            y1=30,
            x2=10,
            y2=34,
            text="*01*",
            size=0.7,
            rotate=10,
        ),
    )
    img_elements = (
        dict(name="i", type="I", x1=0, y1=0, x2=10, y2=10, size=0.7),
        dict(name="i2", type="I", x1=20, y1=0, x2=30, y2=10, size=0.7),
        dict(name="i3", type="I", x1=00, y1=30, x2=10, y2=40, size=0.7, rotate=10),
    )
    pdf = FPDF()
    grid_t = FlexTemplate(pdf, grid_elements)
    pdf.add_page()
    grid_t.render()
    text_t = FlexTemplate(pdf, text_elements)
    text_t.render(offsetx=40, offsety=40)
    text_t.render(offsetx=40, offsety=100, rotate=30)
    text_t.render(offsetx=80, offsety=200, rotate=45)
    pdf.add_page()
    grid_t.render()
    ml_t = FlexTemplate(pdf, ml_elements)
    ml_t.render(offsetx=40, offsety=40)
    ml_t.render(offsetx=40, offsety=100, rotate=30)
    ml_t.render(offsetx=80, offsety=200, rotate=45)
    pdf.add_page()
    grid_t.render()
    write_t = FlexTemplate(pdf, write_elements)
    write_t.render(offsetx=40, offsety=40)
    write_t.render(offsetx=40, offsety=100, rotate=30)
    write_t.render(offsetx=80, offsety=200, rotate=45)
    pdf.add_page()
    grid_t.render()
    line_t = FlexTemplate(pdf, line_elements)
    line_t.render(offsetx=40, offsety=40)
    line_t.render(offsetx=40, offsety=100, rotate=30)
    line_t.render(offsetx=80, offsety=200, rotate=45)
    pdf.add_page()
    grid_t.render()
    box_t = FlexTemplate(pdf, box_elements)
    box_t.render(offsetx=40, offsety=40)
    box_t.render(offsetx=40, offsety=100, rotate=30)
    box_t.render(offsetx=80, offsety=200, rotate=45)
    pdf.add_page()
    grid_t.render()
    ell_t = FlexTemplate(pdf, ellipse_elements)
    ell_t.render(offsetx=40, offsety=40)
    ell_t.render(offsetx=40, offsety=100, rotate=30)
    ell_t.render(offsetx=80, offsety=200, rotate=45)

    pdf.add_page()
    grid_t.render()
    bc_t = FlexTemplate(pdf, bc_elements)
    bc_t.render(offsetx=40, offsety=40)
    bc_t.render(offsetx=40, offsety=100, rotate=30)
    bc_t.render(offsetx=80, offsety=200, rotate=45)

    pdf.add_page()
    grid_t.render()
    c39_t = FlexTemplate(pdf, c39_elements)
    c39_t.render(offsetx=40, offsety=40)
    c39_t.render(offsetx=40, offsety=100, rotate=30)
    c39_t.render(offsetx=80, offsety=200, rotate=45)

    pdf.add_page()
    grid_t.render()
    img = qrcode.make("Test 0").get_image()
    img_t = FlexTemplate(pdf, img_elements)
    img_t["i"] = img
    img_t["i2"] = img
    img_t["i3"] = img
    img_t.render(offsetx=40, offsety=40)
    img_t["i"] = img
    img_t["i2"] = img
    img_t["i3"] = img
    img_t.render(offsetx=40, offsety=100, rotate=30)
    img_t["i"] = img
    img_t["i2"] = img
    img_t["i3"] = img
    img_t.render(offsetx=80, offsety=200, rotate=45)
    assert_pdf_equal(pdf, HERE / "flextemplate_elements.pdf", tmp_path)


def test_flextempalte_floating(tmp_path):
    a = "2026-10-10"
    b = "S0000"
    c = ("test " * 50).strip()

    pdf_mc = FPDF()
    pdf_mc.add_page()

    pdf_mc.set_font("helvetica", size=12)
    pdf_mc.set_left_margin(20)

    pdf_mc.set_xy(20, 10)
    pdf_mc.multi_cell(text=a, w=115, h=5, align="L", new_y="TOP")

    pdf_mc.set_x(80)
    pdf_mc.multi_cell(w=110.0, h=5.0, align="R", text=b, new_x="LMARGIN", new_y="NEXT")
    #
    pdf_mc.multi_cell(text=c, w=170, h=5, align="L", new_x="LEFT", new_y="NEXT")
    pdf_mc.multi_cell(text="", w=12, h=5, align="L", new_x="LMARGIN", new_y="NEXT")
    pdf_mc.multi_cell(
        text="LMARING", w=30, h=5, align="L", new_x="CENTER", new_y="NEXT"
    )
    pdf_mc.multi_cell(text="CENTER", w=30, h=5, align="L", new_x="END", new_y="NEXT")
    pdf_mc.multi_cell(text="END", w=30, h=5, align="L", new_x="RIGHT", new_y="NEXT")
    pdf_mc.multi_cell(text="RIGHT", w=30, h=5, align="L", new_x="START", new_y="NEXT")
    pdf_mc.multi_cell(text="START", w=30, h=5, align="L", new_x="LEFT", new_y="NEXT")
    pdf_mc.multi_cell(text="LEFT", w=30, h=5, align="L", new_x="RMARGIN", new_y="NEXT")
    pdf_mc.multi_cell(
        text="RMARGIN", w=30, h=5, align="L", new_x="LMARGIN", new_y="NEXT"
    )

    pdf_mc.multi_cell(text="LMARING", w=30, h=5, align="L", new_x="END", new_y="TOP")
    pdf_mc.multi_cell(text="TOP", w=10, h=5, align="L", new_x="END", new_y="LAST")
    pdf_mc.multi_cell(text="LAST", w=10, h=5, align="L", new_x="END", new_y="LAST")

    elements = [
        {
            "name": "a",
            "type": "T",
            "x1": 20,
            "y1": 10,
            "w": 115,
            "h": 5.0,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": a,
            "priority": 2,
            "multiline": False,
        },
        {
            "name": "b",
            "type": "T",
            "x1": 80.0,
            "w": 110,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "R",
            "text": b,
            "priority": 2,
            "multiline": False,
            "new_x": "LMARGIN",
            "new_y": "NEXT",
        },
        {
            "name": "c",
            "type": "T",
            "w": 170,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": c,
            "priority": 2,
            "multiline": True,
            "wrapmode": "WORD",
            "new_x": "LMARGIN",
            "new_y": "NEXT",
        },
        {
            "name": "xxx",
            "type": "T",
            "w": 170,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": "",
            "priority": 2,
            "multiline": False,
            "new_x": "LMARGIN",
            "new_y": "NEXT",
        },
        {
            "name": "d",
            "type": "T",
            "w": 30,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": "LMARGIN",
            "priority": 2,
            "multiline": False,
            "new_x": "CENTER",
            "new_y": "NEXT",
        },
        {
            "name": "d",
            "type": "T",
            "w": 30,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": "CENTER",
            "priority": 2,
            "multiline": False,
            "new_x": "END",
            "new_y": "NEXT",
        },
        {
            "name": "d",
            "type": "T",
            "w": 30,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": "END",
            "priority": 2,
            "multiline": False,
            "new_x": "RIGHT",
            "new_y": "NEXT",
        },
        {
            "name": "d",
            "type": "T",
            "w": 30,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": "RIGHT",
            "priority": 2,
            "multiline": False,
            "new_x": "START",
            "new_y": "NEXT",
        },
        {
            "name": "d",
            "type": "T",
            "w": 30,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": "START",
            "priority": 2,
            "multiline": False,
            "new_x": "LEFT",
            "new_y": "NEXT",
        },
        {
            "name": "d",
            "type": "T",
            "w": 30,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": "LEFT",
            "priority": 2,
            "multiline": False,
            "new_x": "RMARGIN",
            "new_y": "NEXT",
        },
        {
            "name": "d",
            "type": "T",
            "w": 30,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": "RMARGIN",
            "priority": 2,
            "multiline": False,
            "new_x": "LMARGIN",
            "new_y": "NEXT",
        },
        {
            "name": "d",
            "type": "T",
            "w": 30,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": "LMARGIN",
            "priority": 2,
            "multiline": True,
            "new_x": "END",
            "new_y": "TOP",
        },
        {
            "name": "d",
            "type": "T",
            "w": 10,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": "TOP",
            "priority": 2,
            "multiline": True,
            "new_x": "END",
            "new_y": "LAST",
        },
        {
            "name": "d",
            "type": "T",
            "w": 10,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": "LAST",
            "priority": 2,
            "multiline": True,
            "new_x": "END",
            "new_y": "NEXT",
        },
    ]

    pdf_temp = FPDF()
    pdf_temp.add_page()
    pdf_temp.set_font("helvetica", size=12)
    pdf_temp.set_left_margin(20)

    f = FlexTemplate(pdf_temp, elements=elements)
    f.render()

    assert_pdf_equal(pdf_temp, HERE / "flextemplate_floating_template.pdf", tmp_path)
    assert_pdf_equal(pdf_mc, HERE / "flextemplate_floating_multicell.pdf", tmp_path)
    # the following test does not work even though the two pdfs are visually
    # equal. In the template case, the output is wrapped by "q" ... "Q"
    # used to store the and restore the graphics state.
    # assert_pdf_equal(pdf_temp, pdf_mc, tmp_path)

    pdf_csv = FPDF()
    pdf_csv.add_page()
    pdf_csv.set_font("helvetica", size=12)
    pdf_csv.set_left_margin(20)
    t = FlexTemplate(pdf_csv)
    t.parse_csv(HERE / "template_floating.csv", delimiter=";")
    t.render()
    assert_pdf_equal(pdf_csv, HERE / "flextemplate_floating_template.pdf", tmp_path)


def test_flextemplate_elements_scale(tmp_path):
    grid_elements = (
        dict(name="v02", type="L", x1=20, y1=20, x2=20, y2=280),
        dict(name="v04", type="L", x1=40, y1=20, x2=40, y2=280),
        dict(name="v06", type="L", x1=60, y1=20, x2=60, y2=280),
        dict(name="v08", type="L", x1=80, y1=20, x2=80, y2=280),
        dict(name="v10", type="L", x1=100, y1=20, x2=100, y2=280),
        dict(name="v12", type="L", x1=120, y1=20, x2=120, y2=280),
        dict(name="v14", type="L", x1=140, y1=20, x2=140, y2=280),
        dict(name="v15", type="L", x1=160, y1=20, x2=160, y2=280),
        dict(name="v18", type="L", x1=180, y1=20, x2=180, y2=280),
        dict(name="h02", type="L", x1=20, y1=20, x2=180, y2=20),
        dict(name="h04", type="L", x1=20, y1=40, x2=180, y2=40),
        dict(name="h06", type="L", x1=20, y1=60, x2=180, y2=60),
        dict(name="h08", type="L", x1=20, y1=80, x2=180, y2=80),
        dict(name="h10", type="L", x1=20, y1=100, x2=180, y2=100),
        dict(name="h12", type="L", x1=20, y1=120, x2=180, y2=120),
        dict(name="h14", type="L", x1=20, y1=140, x2=180, y2=140),
        dict(name="h16", type="L", x1=20, y1=160, x2=180, y2=160),
        dict(name="h18", type="L", x1=20, y1=180, x2=180, y2=180),
        dict(name="h20", type="L", x1=20, y1=200, x2=180, y2=200),
        dict(name="h22", type="L", x1=20, y1=220, x2=180, y2=220),
        dict(name="h24", type="L", x1=20, y1=240, x2=180, y2=240),
        dict(name="h26", type="L", x1=20, y1=260, x2=180, y2=260),
        dict(name="h28", type="L", x1=20, y1=280, x2=180, y2=280),
    )

    text_elements_abs = (
        dict(
            name="t",
            type="T",
            x1=0,
            y1=0,
            x2=10,
            y2=4,
            text="text0",
            background=0xFFFF00,
        ),
        dict(
            name="t2",
            type="T",
            x1=20,
            y1=0,
            x2=30,
            y2=4,
            text="text2",
            background=0xFFBB00,
        ),
        dict(
            name="t3",
            type="T",
            x1=00,
            y1=30,
            x2=10,
            y2=34,
            text="text3",
            background=0xBBBF00,
            rotate=10,
        ),
    )
    ml_elements_abs = (
        dict(
            name="ml",
            type="T",
            x1=0,
            y1=0,
            x2=15,
            y2=4,
            text="Lorem ipsum dolor sit amet",
            multiline=True,
        ),
        dict(
            name="ml2",
            type="T",
            x1=20,
            y1=0,
            x2=35,
            y2=4,
            text="Lorem ipsum dolor sit amet",
            multiline=True,
        ),
        dict(
            name="ml3",
            type="T",
            x1=00,
            y1=30,
            x2=15,
            y2=34,
            text="Lorem ipsum dolor sit amet",
            multiline=True,
            rotate=10,
        ),
    )

    text_elements = (
        dict(
            name="t",
            type="T",
            x1=0,
            y1=0,
            w=10,
            h=4,
            text="text0",
            background=0xFFFF00,
            new_y="TOP",
        ),
        dict(
            name="t2",
            type="T",
            x1=20,
            w=10,
            h=4,
            text="text2",
            background=0xFFBB00,
            new_x="LMARGIN",
            new_y="NEXT",
        ),
        dict(
            name="t3",
            type="T",
            y1=30,
            w=10,
            h=4,
            text="text3",
            background=0xBBBF00,
            rotate=10,
            new_x="END",
            new_y="TOP",
        ),
    )
    ml_elements = (
        dict(
            name="ml",
            type="T",
            x1=0,
            y1=0,
            w=15,
            h=4,
            text="Lorem ipsum dolor sit amet",
            multiline=True,
            new_y="TOP",
        ),
        dict(
            name="ml2",
            type="T",
            x1=20,
            w=15,
            h=4,
            text="Lorem ipsum dolor sit amet",
            multiline=True,
            new_x="LMARGIN",
        ),
        dict(
            name="ml3",
            type="T",
            y1=30,
            w=15,
            h=4,
            text="Lorem ipsum dolor sit amet",
            multiline=True,
            rotate=10,
            new_x="END",
            new_y="TOP",
        ),
    )

    pdf_abs = FPDF()
    grid_t = FlexTemplate(pdf_abs, grid_elements)
    pdf_abs.add_page()
    grid_t.render()
    text_t = FlexTemplate(pdf_abs, text_elements_abs)
    text_t.render(offsetx=40, offsety=40)
    text_t.render(offsetx=40, offsety=100, rotate=30)
    text_t.render(offsetx=80, offsety=200, rotate=45)
    pdf_abs.add_page()
    grid_t.render()
    ml_t = FlexTemplate(pdf_abs, ml_elements_abs)
    ml_t.render(offsetx=40, offsety=40)
    ml_t.render(offsetx=40, offsety=100, rotate=30)
    ml_t.render(offsetx=80, offsety=200, rotate=45)

    assert_pdf_equal(pdf_abs, HERE / "flextemplate_float_scaled_abs.pdf", tmp_path)

    pdf_rel = FPDF()
    pdf_rel.set_left_margin(0)
    pdf_rel.set_top_margin(0)
    grid_t = FlexTemplate(pdf_rel, grid_elements)
    pdf_rel.add_page()
    grid_t.render()
    text_t = FlexTemplate(pdf_rel, text_elements)
    text_t.render(offsetx=40, offsety=40)
    text_t.render(offsetx=40, offsety=100, rotate=30)
    text_t.render(offsetx=80, offsety=200, rotate=45)
    pdf_rel.add_page()
    grid_t.render()
    ml_t = FlexTemplate(pdf_rel, ml_elements)
    ml_t.render(offsetx=40, offsety=40)
    ml_t.render(offsetx=40, offsety=100, rotate=30)
    ml_t.render(offsetx=80, offsety=200, rotate=45)

    assert_pdf_equal(pdf_rel, HERE / "flextemplate_float_scaled_rel.pdf", tmp_path)

    assert_pdf_equal(pdf_abs, pdf_rel, tmp_path)


def test_flextemplate_floating_rotation(tmp_path):
    elements_abs = [
        {
            "name": "text!",
            "type": "T",
            "x1": 40,
            "y1": 10,
            "x2": 60,
            "y2": 15,
            "text": "rotatapalooza!",
            "rotate": -15.0,
        },
        {
            "name": "multi",
            "type": "T",
            "x1": 80,
            "y1": 10,
            "x2": 100,
            "y2": 15,
            "text": "Lorem ipsum dolor sit amet, consectetur adipisici elit",
            "rotate": 90.0,
            "background": 0xEEFFFF,
            "multiline": True,
        },
    ]
    elements_rel = [
        {
            "name": "text!",
            "type": "T",
            "x1": 40,
            "y1": 10,
            "w": 40,
            "h": 5,
            "text": "rotatapalooza!",
            "rotate": -15.0,
            "new_x": "RIGHT",
            "new_y": "TOP",
        },
        {
            "name": "multi",
            "type": "T",
            # "x1": 80,
            # "y1": 10,
            "w": 20,
            "h": 5,
            "text": "Lorem ipsum dolor sit amet, consectetur adipisici elit",
            "rotate": 90.0,
            "background": 0xEEFFFF,
            "multiline": True,
        },
    ]

    pdf_abs = FPDF()
    pdf_abs.add_page()
    pdf_abs.set_font("courier", size=10)
    templ = FlexTemplate(pdf_abs, elements_abs)
    templ.render(offsetx=100, offsety=100, rotate=5)
    pdf_abs.add_page()
    scale = 1.2
    for i in range(0, 360, 6):
        templ.render(offsetx=100, offsety=130, rotate=i, scale=scale)
        scale -= 0.01
    assert_pdf_equal(pdf_abs, HERE / "flextemplate_rotation_abs.pdf", tmp_path)

    pdf_rel = FPDF()
    pdf_rel.add_page()
    pdf_rel.set_font("courier", size=10)
    templ = FlexTemplate(pdf_rel, elements_rel)
    templ.render(offsetx=100, offsety=100, rotate=5)
    pdf_rel.add_page()
    scale = 1.2
    for i in range(0, 360, 6):
        templ.render(offsetx=100, offsety=130, rotate=i, scale=scale)
        scale -= 0.01
    assert_pdf_equal(pdf_rel, HERE / "flextemplate_rotation_rel.pdf", tmp_path)

    assert_pdf_equal(pdf_abs, pdf_rel, tmp_path)


def test_flextempalte_floating_scaled(tmp_path):
    elements = [
        {
            "name": "xxx",
            "type": "T",
            "w": 170,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": "cursor",
            "priority": 2,
            "multiline": False,
            "new_x": "LEFT",
            "new_y": "NEXT",
        },
        {
            "name": "d",
            "type": "T",
            "w": 30,
            "h": 5,
            "font": "helvetica",
            "size": 12.0,
            "bold": 0,
            "italic": 0,
            "underline": 0,
            "align": "L",
            "text": "LEFT",
            "priority": 2,
            "multiline": False,
        },
    ]

    pdf_temp = FPDF()
    pdf_temp.add_page()
    pdf_temp.set_font("helvetica", size=12)
    pdf_temp.set_left_margin(20)
    pdf_temp.set_y(50)

    f = FlexTemplate(pdf_temp, elements=elements)
    f.render(scale=2.0)

    assert_pdf_equal(
        pdf_temp, HERE / "flextemplate_floating_template_scaled.pdf", tmp_path
    )


def test_flextemplate_leak(tmp_path):  # issue #570
    # rendering a template should not change the current graphics context.
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=10)
    pdf.cell(text="before", new_x="LEFT", new_y="NEXT")
    tmpldata = [
        {
            "name": "template",
            "type": "T",
            "x1": 0,
            "y1": 0,
            "x2": 50,
            "y2": 10,
            "bold": True,
            "underline": True,
            "text": "Template",
        },
    ]
    templ = FlexTemplate(pdf, elements=tmpldata)
    templ.render(offsetx=pdf.x, offsety=pdf.y)
    pdf.ln()
    pdf.cell(text="after", new_x="LEFT", new_y="NEXT")
    assert_pdf_equal(pdf, HERE / "flextemplate_leak.pdf", tmp_path)


def test_flextemplate_split_multicell_with_registered_font():
    pdf = FPDF()
    template = FlexTemplate(
        pdf,
        elements=[
            {
                "name": "address",
                "type": "T",
                "x1": 10,
                "y1": 10,
                "x2": 54,
                "y2": 17,
                "font": "Invoice",
                "size": 11,
                "bold": True,
                "italic": True,
                "underline": True,
            }
        ],
    )
    text = "İstanbul, Çanakkale, Eskişehir, Iğdır"
    with raises(FPDFException, match="Undefined font: invoiceBI"):
        template.split_multicell(text, "address")

    pdf.add_font("Invoice", "BI", HERE.parent / "fonts" / "DejaVuSans-BoldOblique.ttf")
    font = pdf.fonts["invoiceBI"]
    glyphs = list(font.subset.items())
    assert template.split_multicell(text, "address") == [
        "İstanbul,",
        "Çanakkale,",
        "Eskişehir, Iğdır",
    ]
    assert list(font.subset.items()) == glyphs
    assert pdf.page_no() == 0


def test_flextemplate_wrapmode(tmp_path):
    """Test that wrap mode can optionally be used to set wrapping using characters instead of words"""

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("courier", size=10)
    templ = FlexTemplate(pdf, charwrap_elements)
    templ.render()
    assert_pdf_equal(pdf, HERE / "flextemplate_wrapmode.pdf", tmp_path)


def test_flextemplate_dashed_elements(tmp_path):
    """Test that elements can be created with dashed lines and that the dash pattern does not leak."""

    elements = [
        {
            "name": "solid-line1",
            "type": "L",
            "x1": 10,
            "y1": 5,
            "x2": 100,
            "y2": 5,
            "size": 1,
        },
        {
            "name": "dashed-line",
            "type": "L",
            "x1": 10,
            "y1": 10,
            "x2": 100,
            "y2": 10,
            "size": 1,
            "dash_pattern": {"dash": 2, "gap": 4, "phase": 0.5},
        },
        {
            "name": "solid-line2",
            "type": "L",
            "x1": 10,
            "y1": 15,
            "x2": 100,
            "y2": 15,
            "size": 1,
        },
        {
            "name": "solid-rect1",
            "type": "B",
            "x1": 5,
            "y1": 25,
            "x2": 105,
            "y2": 55,
            "size": 1.5,
        },
        {
            "name": "dashed-rect",
            "type": "B",
            "x1": 10,
            "y1": 30,
            "x2": 100,
            "y2": 50,
            "size": 0.5,
            "dash_pattern": {"dash": 2},
        },
        {
            "name": "solid-rect2",
            "type": "B",
            "x1": 15,
            "y1": 35,
            "x2": 95,
            "y2": 45,
            "size": 0.5,
        },
        {
            "name": "solid-ellipse1",
            "type": "E",
            "x1": 15,
            "y1": 85,
            "x2": 95,
            "y2": 95,
            "size": 0.5,
        },
        {
            "name": "dashed-ellipse",
            "type": "E",
            "x1": 10,
            "y1": 80,
            "x2": 100,
            "y2": 100,
            "size": 0.5,
            "dash_pattern": {"dash": 2, "gap": 1},
        },
        {
            "name": "solid-ellipse2",
            "type": "E",
            "x1": 5,
            "y1": 75,
            "x2": 105,
            "y2": 105,
            "size": 0.5,
        },
    ]

    pdf = FPDF()
    template = FlexTemplate(pdf, elements)

    # First page has a solid dash_pattern before rendering the template.
    pdf.add_page()
    pdf.set_dash_pattern()
    template.render()

    # Second page has a dash_pattern applied prior to rendering the template.
    pdf.add_page()
    pdf.set_dash_pattern(5, 5, 1)
    template.render()

    assert_pdf_equal(pdf, HERE / "flextemplate_dashed_elements.pdf", tmp_path)


def test_flextemplate_scaled_dash_pattern(tmp_path):
    """A scaled template must look like one that was defined in the scaled size."""

    def render(factor, scale):
        elements = [
            {
                "name": f"dashed-{element_type}",
                "type": element_type,
                "x1": 10 * factor,
                "y1": y1 * factor,
                "x2": 100 * factor,
                "y2": (y1 + 20) * factor,
                "size": 1 * factor,
                "dash_pattern": {
                    "dash": 6 * factor,
                    "gap": 4 * factor,
                    "phase": 2 * factor,
                },
            }
            for element_type, y1 in (("L", 10), ("B", 40), ("E", 70))
        ]
        pdf = FPDF()
        pdf.add_page()
        template = FlexTemplate(pdf, elements)
        template.render(scale=scale)
        # The scale must not be applied to the definition of the template:
        template.render(offsety=100, scale=scale)
        return pdf

    assert_pdf_equal(render(factor=1, scale=0.5), render(factor=0.5, scale=1), tmp_path)


def test_flextemplate_dash_pattern_badinput():
    elements = [
        {
            "name": "bad-line",
            "type": "L",
            "x1": 100,
            "y1": 100,
            "x2": 200,
            "y2": 150,
            "dash_pattern": {"dash": 5, "bad_key": 6},
        }
    ]

    pdf = FPDF()
    with raises(KeyError):
        template = FlexTemplate(pdf, elements)
        template.render()


def test_flextemplate_keep_aspect_ratio(tmp_path):
    """
    Tries to render a square image inside a rectangle with keep_aspect_ratio=True.
    The image should fit the rectangle but should remain a square.
    """
    tmpl = [
        {
            "name": "box",
            "type": "B",
            "x1": 0,
            "y1": 0,
            "x2": 50,
            "y2": 25,
        },
        {
            "name": "img",
            "type": "I",
            "x1": 0,
            "y1": 0,
            "x2": 50,
            "y2": 25,
            "keep_aspect_ratio": True,
        },
    ]

    img = qrcode.make("Test keep_aspect_ratio").get_image()

    pdf = FPDF()
    pdf.add_page()
    templ1 = FlexTemplate(pdf, tmpl)
    templ1["img"] = img
    templ1.render(offsetx=20, offsety=20)

    templ2 = FlexTemplate(pdf)
    templ2.parse_csv(HERE / "keep_aspect_ratio.csv", delimiter=";")
    templ2["img"] = img
    templ2.render(offsetx=20, offsety=50)

    assert_pdf_equal(pdf, HERE / "flextemplate_keep_aspect_ratio.pdf", tmp_path)


def test_flextemplate_keep_aspect_ratio_badinput():
    tmpl = [
        {
            "name": "img",
            "type": "I",
            "x1": 0,
            "y1": 0,
            "x2": 50,
            "y2": 25,
            "keep_aspect_ratio": "invalid_type",
        },
    ]

    pdf = FPDF()
    with raises(TypeError):
        FlexTemplate(pdf, tmpl)


def test_y_pos_of_multiline():
    pdf = FPDF()
    pdf.add_page()
    FlexTemplate(
        pdf,
        elements=[
            {
                "name": "text",
                "type": "T",
                "x1": 20,
                "y1": 50,
                "x2": 80,
                "y2": 55,
                "text": "one\ntwo",
                "multiline": True,
            }
        ],
    ).render()

    assert pdf.get_x() == pytest.approx(80.0)
    assert pdf.get_y() == pytest.approx(60.0)


def test_xy_pos_for_non_text_template():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_xy(30, 40)
    FlexTemplate(
        pdf,
        elements=[
            {
                "name": "line",
                "type": "L",
                "x1": 0,
                "y1": 0,
                "x2": 10,
                "y2": 10,
            }
        ],
    ).render(offsetx=10, offsety=20, scale=2)

    assert pdf.get_x() == pytest.approx(30.0)
    assert pdf.get_y() == pytest.approx(40.0)


def test_xy_pos_for_empty_absolute_text():
    # An empty legacy (absolute) text element is skipped and must not
    # move the cursor, even when scale and offsets are applied.
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica")
    pdf.set_xy(20, 30)
    FlexTemplate(
        pdf,
        elements=[
            {
                "name": "blank",
                "type": "T",
                "x1": 10,
                "y1": 10,
                "x2": 50,
                "y2": 20,
                "text": "",
            }
        ],
    ).render(offsetx=40, offsety=50, scale=2)

    assert pdf.get_x() == pytest.approx(20.0)
    assert pdf.get_y() == pytest.approx(30.0)


def test_xy_pos_after_skipped_relative_text():
    # A skipped (empty) relative text element must not consume the initial
    # scaling/offset of the cursor: the next rendered element still starts
    # at the scaled and offset cursor position.
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica")
    pdf.set_xy(20, 30)
    FlexTemplate(
        pdf,
        elements=[
            {"name": "blank", "type": "T", "w": 10, "h": 5, "text": ""},
            {"name": "text", "type": "T", "w": 10, "h": 5, "text": "x", "priority": 1},
        ],
    ).render(offsetx=40, offsety=50, scale=2)

    # start at (20 * 2 + 40, 30 * 2 + 50), then move right by w * scale
    assert pdf.get_x() == pytest.approx(100.0)
    assert pdf.get_y() == pytest.approx(110.0)


@pytest.mark.parametrize(
    "elements, expected_cell_xy",
    [
        # only x1 given: x from x1, y from the scaled/offset cursor
        (
            [{"name": "a", "type": "T", "x1": 10, "w": 20, "h": 5, "text": "x"}],
            (10 * 2 + 40, 30 * 2 + 50),
        ),
        # only y1 given: x from the scaled/offset cursor, y from y1
        (
            [{"name": "a", "type": "T", "y1": 10, "w": 20, "h": 5, "text": "x"}],
            (20 * 2 + 40, 10 * 2 + 50),
        ),
        # a skipped blank absolute element must not consume the cursor scaling
        (
            [
                {
                    "name": "b",
                    "type": "T",
                    "x1": 10,
                    "y1": 10,
                    "x2": 50,
                    "y2": 20,
                    "text": "",
                },
                {
                    "name": "a",
                    "type": "T",
                    "x1": 10,
                    "w": 20,
                    "h": 5,
                    "text": "x",
                    "priority": 1,
                },
            ],
            (10 * 2 + 40, 30 * 2 + 50),
        ),
    ],
    ids=["x1_only", "y1_only", "blank_abs_then_x1_only"],
)
def test_xy_pos_partially_relative_text(elements, expected_cell_xy):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica")
    pdf.set_xy(20, 30)
    cells = []
    orig_cell = pdf.cell

    def spy_cell(*args, **kwargs):
        cells.append((pdf.get_x(), pdf.get_y(), kwargs["w"], kwargs["h"]))
        return orig_cell(*args, **kwargs)

    pdf.cell = spy_cell
    FlexTemplate(pdf, elements=elements).render(offsetx=40, offsety=50, scale=2)

    assert len(cells) == 1
    x, y, w, h = cells[0]
    assert (x, y) == pytest.approx(expected_cell_xy)
    assert (w, h) == pytest.approx((40, 10))
    assert pdf.get_x() == pytest.approx(expected_cell_xy[0] + 40)
    assert pdf.get_y() == pytest.approx(expected_cell_xy[1])


def test_split_multicell_cursor_dependent_size():
    pdf = FPDF()
    pdf.add_page()
    templ = FlexTemplate(
        pdf,
        elements=[
            # x2 without x1: width depends on the cursor x position
            {
                "name": "no_x1",
                "type": "T",
                "x2": 80,
                "h": 5,
                "font": "helvetica",
                "size": 10,
            },
            # y2 without y1: height depends on the cursor y position
            {
                "name": "no_y1",
                "type": "T",
                "w": 60,
                "y2": 80,
                "font": "helvetica",
                "size": 10,
            },
            # neither h nor y2: default line height, not cursor dependent
            {"name": "no_h", "type": "T", "w": 60, "font": "helvetica", "size": 10},
            # w and h: size is fully defined
            {
                "name": "w_h",
                "type": "T",
                "w": 60,
                "h": 5,
                "font": "helvetica",
                "size": 10,
            },
        ],
    )
    with raises(ValueError, match="'x1' and 'x2'"):
        templ.split_multicell("some text", "no_x1")
    with raises(ValueError, match="'y1' and 'y2'"):
        templ.split_multicell("some text", "no_y1")
    assert templ.split_multicell("some text", "w_h") == ["some text"]
    assert len(templ.split_multicell("some text " * 20, "no_h")) > 1


@pytest.mark.parametrize(
    "new_x, new_y",
    [
        ("LMARGIN", "TMARGIN"),
        ("lmargin", "tmargin"),
        ("LMargin", "TMargin"),
    ],
)
def test_xy_pos_margin_values_case_insensitive(new_x, new_y):
    # FPDF.cell() accepts new_x/new_y case-insensitively,
    # the offsets must be applied for all spellings.
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica")
    FlexTemplate(
        pdf,
        elements=[
            {
                "name": "text",
                "type": "T",
                "x1": 0,
                "y1": 0,
                "w": 20,
                "h": 5,
                "text": "x",
                "new_x": new_x,
                "new_y": new_y,
            }
        ],
    ).render(offsetx=30, offsety=40)

    assert pdf.get_x() == pytest.approx(pdf.l_margin + 30)
    assert pdf.get_y() == pytest.approx(pdf.t_margin + 40)


def _spy_text_calls(pdf):
    """Record (method, x, y, w, h) of every outermost, non dry-run
    cell()/multi_cell() call."""
    calls = []
    depth = [0]  # multi_cell(dry_run=True) calls itself again internally
    for name in ("cell", "multi_cell"):
        orig = getattr(pdf, name)

        def spy(*args, _orig=orig, _name=name, **kwargs):
            if depth[0] == 0 and not kwargs.get("dry_run"):
                calls.append(
                    (_name, pdf.get_x(), pdf.get_y(), kwargs["w"], kwargs["h"])
                )
            depth[0] += 1
            try:
                return _orig(*args, **kwargs)
            finally:
                depth[0] -= 1

        setattr(pdf, name, spy)
    return calls


@pytest.mark.parametrize(
    "element, expected_method, expected_w",
    [
        # no w/x2: single line cell fits the text width
        ({"x1": 10}, "cell", None),
        ({}, "cell", None),
        # no w/x2: multi_cell extends up to the right margin
        ({"multiline": True}, "multi_cell", 0),
        ({"multiline": False}, "cell", 0),
        # given w is used as is
        ({"w": 20}, "cell", 20),
    ],
    ids=["x1_only", "relative", "multiline", "trimmed", "w_only"],
)
def test_text_size_defaults_without_w_h(element, expected_method, expected_w):
    # Without h/y2 (resp. w/x2) the size of a cursor-relative text element
    # must fall back to the defaults of cell()/multi_cell(), not be computed
    # relative to coordinate 0 (which gave negative sizes).
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica")
    pdf.set_xy(20, 100)
    calls = _spy_text_calls(pdf)
    FlexTemplate(
        pdf, elements=[{"name": "a", "type": "T", "text": "Hello", **element}]
    ).render()

    assert len(calls) == 1
    method, _, y, w, h = calls[0]
    assert method == expected_method
    assert y == pytest.approx(100)
    assert w == expected_w
    assert h is None


def test_text_override_with_empty_string_is_skipped():
    # Blanking an element with default text via template[name] = "" must
    # skip it, without consuming the initial scaling of the cursor.
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica")
    pdf.set_xy(20, 30)
    templ = FlexTemplate(
        pdf,
        elements=[
            {"name": "a", "type": "T", "w": 10, "h": 5, "text": "default"},
            {"name": "b", "type": "T", "w": 10, "h": 5, "text": "x", "priority": 1},
        ],
    )
    templ["a"] = ""
    calls = _spy_text_calls(pdf)
    templ.render(offsetx=40, offsety=50, scale=2)

    assert [c[1:3] for c in calls] == [pytest.approx((80, 110))]


def test_rotation_pivot_of_relative_text():
    # The rotation pivot of a cursor-relative element is the scaled and
    # offset cursor position.
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica")
    pdf.set_xy(20, 30)
    pivots = []
    orig_rotation = pdf.rotation

    def spy_rotation(angle, x=None, y=None):
        pivots.append((angle, x, y))
        return orig_rotation(angle, x, y)

    pdf.rotation = spy_rotation
    FlexTemplate(
        pdf,
        elements=[
            {"name": "a", "type": "T", "w": 10, "h": 5, "text": "x", "rotate": 90}
        ],
    ).render(offsetx=40, offsety=50, scale=2)

    assert pivots == [(90, pytest.approx(80), pytest.approx(110))]


def test_x2_without_x1_scaled():
    # Without x1, the cell spans from the (scaled) cursor to the scaled x2.
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica")
    pdf.set_xy(20, 30)
    calls = _spy_text_calls(pdf)
    FlexTemplate(
        pdf, elements=[{"name": "a", "type": "T", "x2": 60, "h": 5, "text": "x"}]
    ).render(offsetx=10, scale=2)

    _, x, y, w, h = calls[0]
    assert (x, y) == pytest.approx((50, 60))
    assert (w, h) == pytest.approx((80, 10))
    assert pdf.get_x() == pytest.approx(130)


def test_relative_text_from_csv(tmp_path):
    # CSV columns: name;type;x1;y1;x2;y2;font;size;bold;italic;underline;
    # foreground;background;align;text;priority;multiline;rotate;wrapmode;
    # keep_aspect_ratio;w;h;new_x;new_y
    csv_path = tmp_path / "relative.csv"
    rows = [
        "a;T;;;;;helvetica;10;0;0;0;0;;L;hello;0;;;;;20;5;lmargin;next",
        "b;T;;;;;helvetica;10;0;0;0;0;;L;world;1;;;;;20;5;;",
    ]
    csv_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica")
    pdf.set_xy(20, 30)
    templ = FlexTemplate(pdf)
    templ.parse_csv(csv_path, delimiter=";", encoding="utf-8")
    calls = _spy_text_calls(pdf)
    templ.render(offsetx=30)

    # "a" starts at the offset cursor; "lmargin" (lower case) gets the offset,
    # "next" moves below it; "b" (empty new_x/new_y) follows from there.
    assert [c[1:3] for c in calls] == [
        pytest.approx((50, 30)),
        pytest.approx((pdf.l_margin + 30, 35)),
    ]
    assert pdf.get_x() == pytest.approx(pdf.l_margin + 30 + 20)


def test_flextemplate_with_no_elements():
    # An empty list is a template with nothing in it, not a missing one
    pdf = FPDF()
    pdf.add_page()
    templ = FlexTemplate(pdf, elements=[])
    templ.render()

    assert not templ.keys
    assert "a" not in templ


@pytest.mark.parametrize("element_type", ["T", "W", "BC", "C39"])
@pytest.mark.parametrize("value", [0, 42])
def test_flextemplate_numeric_value(element_type, value):
    def render(text):
        pdf = FPDF()
        pdf.set_creation_date(EPOCH)
        pdf.add_page()
        template = FlexTemplate(
            pdf,
            [
                {
                    "name": "field",
                    "type": element_type,
                    "x1": 10,
                    "y1": 10,
                    "x2": 100,
                    "y2": 20,
                }
            ],
        )
        template["field"] = text
        template.render()
        return pdf.output()

    assert render(value) == render(str(value))


@pytest.mark.parametrize("unit", ("pt", "cm", "in"))
def test_flextemplate_write_position_does_not_depend_on_unit(unit):
    origins = []
    for document_unit in ("mm", unit):
        pdf = FPDF(unit=document_unit)
        pdf.add_page()
        x1, y1 = 72 / pdf.k, 144 / pdf.k
        element = {"name": "a", "type": "W", "x1": x1, "y1": y1, "x2": x1, "y2": y1}
        FlexTemplate(pdf, [element | {"text": "hi", "size": 12}]).render()
        content = pdf.pages[1].contents.decode("latin-1")
        origins.append(re.search(r"([\d.]+) ([\d.]+) Td", content).groups())
    assert origins[1] == origins[0]


def test_split_multicell_default_font_and_size():
    text = "The quick brown fox jumps over the lazy dog"
    element = {"name": "a", "type": "T", "x1": 10, "y1": 10, "x2": 40, "y2": 15}
    pdf = FPDF()
    lines = FlexTemplate(pdf, [dict(element)]).split_multicell(text, "a")
    explicit = FlexTemplate(pdf, [dict(element, font="helvetica", size=10)])
    assert lines == explicit.split_multicell(text, "a")
    assert len(lines) > 1


@pytest.mark.parametrize("scale", [0.5, 1, 2])
def test_flextemplate_write_element_line_height_is_scaled(scale):
    pdf = FPDF()
    pdf.add_page()
    element = dict(name="w", type="W", x1=10, y1=10, x2=100, y2=20, text="a\nb")
    FlexTemplate(pdf, elements=[element]).render(scale=scale)
    # the second line is 5 mm lower, times the scale
    assert pdf.y == pytest.approx((10 + 5) * scale)


@pytest.mark.filterwarnings("ignore:Code 39 input")
@pytest.mark.parametrize("kind", ["BC", "C39"])
def test_flextemplate_barcode_with_none_text(kind, tmp_path):
    def render(text, set_text=False):
        pdf = FPDF()
        pdf.add_page()
        element = {"name": "code", "type": kind, "x1": 10, "y1": 10, "x2": 60, "y2": 20}
        templ = FlexTemplate(pdf, [{**element, "text": text}])
        if set_text:
            templ["code"] = None  # e.g. a missing value in a database
        templ.render()
        return pdf

    assert_pdf_equal(render(None), render(""), tmp_path)
    assert_pdf_equal(render("1234", set_text=True), render(""), tmp_path)


@pytest.mark.parametrize("key", ["font", "align", "wrapmode"])
def test_flextemplate_none_is_like_an_absent_key(key):
    element = {"name": "a", "type": "T", "x1": 10, "y1": 10, "x2": 60, "y2": 20}
    element["text"] = "hello world " * 5
    element["multiline"] = True
    outputs, lines = [], []
    for extra in ({}, {key: None}):
        pdf = FPDF()
        pdf.creation_date = EPOCH
        pdf.add_page()
        template = FlexTemplate(pdf, [{**element, **extra}])
        lines.append(template.split_multicell(element["text"], "a"))
        template.render()
        outputs.append(pdf.output())
    assert outputs[0] == outputs[1]
    assert lines[0] == lines[1]


def test_flextemplate_empty_wrapmode_is_rejected():
    element = {"name": "a", "type": "T", "x1": 10, "y1": 10, "x2": 60, "y2": 20}
    element.update(text="hello world " * 5, multiline=True, wrapmode="")
    pdf = FPDF()
    pdf.add_page()
    template = FlexTemplate(pdf, [element])
    with pytest.raises(ValueError):
        template.split_multicell(element["text"], "a")
    with pytest.raises(ValueError):
        template.render()
