from pathlib import Path

import pytest

from fpdf import FPDF
from fpdf.drawing_primitives import DeviceCMYK, DeviceRGB
from fpdf.pattern import LinearGradient
from test.conftest import assert_pdf_equal

HERE = Path(__file__).resolve().parent


def test_linear_gradient_extend(tmp_path):
    pdf = FPDF()

    pdf.add_page()

    pdf.set_font("helvetica", "", 20)
    pdf.cell(
        text="Creating a gradient slightly smaller than the rectangle",
        new_x="LEFT",
        new_y="NEXT",
    )
    x = pdf.l_margin
    y = pdf.get_y()
    with pdf.use_pattern(
        LinearGradient(
            pdf.l_margin + 10,
            0,
            pdf.epw + pdf.l_margin - 10,
            0,
            ["#C33764", "#1D2671"],
        )
    ):
        pdf.rect(x=x, y=y, w=pdf.epw, h=20, style="FD")
        y += 25
        pdf.set_y(y)
        pdf.set_font("helvetica", "", 40)
        pdf.cell(
            text="LINEAR GRADIENT", align="C", w=pdf.epw, new_x="LEFT", new_y="NEXT"
        )

    pdf.ln()
    pdf.set_font("helvetica", "", 20)
    pdf.cell(text="Adding a background color", new_x="LEFT", new_y="NEXT")
    x = pdf.l_margin
    y = pdf.get_y()
    with pdf.use_pattern(
        LinearGradient(
            pdf.l_margin + 10,
            0,
            pdf.epw + pdf.l_margin - 10,
            0,
            ["#C33764", "#1D2671"],
            background="#868F96",
        )
    ):
        pdf.rect(x=x, y=y, w=pdf.epw, h=20, style="FD")
        y += 25
        pdf.set_y(y)
        pdf.set_font("helvetica", "", 40)
        pdf.cell(
            text="LINEAR GRADIENT", align="C", w=pdf.epw, new_x="LEFT", new_y="NEXT"
        )

    pdf.ln()
    pdf.set_font("helvetica", "", 20)
    pdf.cell(text="Adding extend before", new_x="LEFT", new_y="NEXT")
    x = pdf.l_margin
    y = pdf.get_y()
    with pdf.use_pattern(
        LinearGradient(
            pdf.l_margin + 10,
            0,
            pdf.epw + pdf.l_margin - 10,
            0,
            ["#C33764", "#1D2671"],
            background="#868F96",
            extend_before=True,
        )
    ):
        pdf.rect(x=x, y=y, w=pdf.epw, h=20, style="FD")
        y += 25
        pdf.set_y(y)
        pdf.set_font("helvetica", "", 40)
        pdf.cell(
            text="LINEAR GRADIENT", align="C", w=pdf.epw, new_x="LEFT", new_y="NEXT"
        )

    pdf.ln()
    pdf.set_font("helvetica", "", 20)
    pdf.cell(text="Adding extend after", new_x="LEFT", new_y="NEXT")
    x = pdf.l_margin
    y = pdf.get_y()
    with pdf.use_pattern(
        LinearGradient(
            pdf.l_margin + 10,
            0,
            pdf.epw + pdf.l_margin - 10,
            0,
            ["#C33764", "#1D2671"],
            background="#868F96",
            extend_before=True,
            extend_after=True,
        )
    ):
        pdf.rect(x=x, y=y, w=pdf.epw, h=20, style="FD")
        y += 25
        pdf.set_y(y)
        pdf.set_font("helvetica", "", 40)
        pdf.cell(
            text="LINEAR GRADIENT", align="C", w=pdf.epw, new_x="LEFT", new_y="NEXT"
        )

    assert_pdf_equal(
        pdf,
        HERE / "linear_gradient_extend.pdf",
        tmp_path,
    )


def test_linear_gradient_multiple_colors(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    x = pdf.l_margin
    y = pdf.get_y()
    with pdf.use_pattern(
        LinearGradient(
            pdf.l_margin,
            0,
            pdf.epw + pdf.l_margin,
            0,
            ["#868F96", "#596164", "#537895", "#09203F"],
        )
    ):
        pdf.rect(x=x, y=y, w=pdf.epw, h=20, style="FD")
    y += 25

    with pdf.use_pattern(
        LinearGradient(
            pdf.l_margin,
            0,
            pdf.epw + pdf.l_margin,
            0,
            ["#FFECD2", "#FCB69F", "#DD2476"],
        )
    ):
        pdf.rect(x=x, y=y, w=pdf.epw, h=20, style="FD")

    assert_pdf_equal(
        pdf,
        HERE / "linear_gradient_multiple_colors.pdf",
        tmp_path,
    )


def test_linear_gradient_vertical(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    x = pdf.l_margin
    y = pdf.get_y()
    with pdf.use_pattern(
        LinearGradient(
            0,
            y,
            0,
            y + 50,
            ["#92EFFD", "#4E65FF"],
        )
    ):
        pdf.rect(x=x, y=y, w=pdf.epw, h=50, style="FD")
    y += 55

    with pdf.use_pattern(
        LinearGradient(
            0,
            y,
            0,
            y + 50,
            ["#FFECD2", "#FCB69F", "#DD2476"],
        )
    ):
        pdf.rect(x=x, y=y, w=pdf.epw, h=50, style="FD")

    assert_pdf_equal(pdf, HERE / "linear_gradient_vertical.pdf", tmp_path)


def test_linear_gradient_diagonal(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    x = pdf.l_margin
    y = pdf.get_y()
    with pdf.use_pattern(
        LinearGradient(
            pdf.l_margin,
            y,
            pdf.epw + pdf.l_margin,
            y + 100,
            ["#92EFFD", "#4E65FF"],
        )
    ):
        pdf.rect(x=x, y=y, w=pdf.epw, h=100, style="FD")
    y += 105

    with pdf.use_pattern(
        LinearGradient(
            pdf.l_margin,
            y + 100,
            pdf.epw + pdf.l_margin,
            y,
            ["#FFECD2", "#DD2476", "#FCB69F"],
        )
    ):
        pdf.rect(x=x, y=y, w=pdf.epw, h=100, style="FD")

    assert_pdf_equal(
        pdf,
        HERE / "linear_gradient_diagonal.pdf",
        tmp_path,
    )


@pytest.mark.parametrize(
    "bounds",
    [[1.5, 0.8], [-0.2, 0.5], [0.7, 0.3], [float("nan"), 0.5]],
    ids=["above-one", "below-zero", "decreasing", "nan"],
)
def test_linear_gradient_invalid_bounds(bounds):
    with pytest.raises(ValueError, match="Bounds must be increasing numbers"):
        LinearGradient(0, 0, 100, 0, ["#f00", "#0f0", "#00f", "#000"], bounds=bounds)


def test_linear_gradient_with_black_background():
    gradient = LinearGradient(0, 0, 1, 0, colors=["#f00", "#00f"], background=0)
    assert gradient.background == DeviceRGB(0, 0, 0)


@pytest.mark.parametrize(
    "colors, background, expected",
    [
        ([0, 255], 0, "[0]"),
        ([0, 255], "#ffffff", "[1]"),
        (["#f00", "#00f"], 0, "[0 0 0]"),
        ([(0, 0, 0, 1), (0, 0, 0, 0)], (0, 0, 0, 1), "[0 0 0 1]"),
        ([(0, 0, 0, 1), (0, 0, 0, 0)], 0, "[0 0 0 1]"),
    ],
)
def test_linear_gradient_background_components(colors, background, expected):
    if isinstance(colors[0], tuple):
        colors = [DeviceCMYK(*color) for color in colors]
        if isinstance(background, tuple):
            background = DeviceCMYK(*background)
    gradient = LinearGradient(0, 0, 1, 0, colors=colors, background=background)
    assert gradient.get_shading_object().background == expected


def test_linear_gradient_rgb_background_with_cmyk_colors():
    colors = [DeviceCMYK(0, 0, 0, 1), DeviceCMYK(0, 0, 0, 0)]
    with pytest.raises(ValueError, match="Can't mix RGB background with CMYK"):
        LinearGradient(0, 0, 1, 0, colors=colors, background="#ff0000")


def test_fill_color_after_use_pattern():
    pdf = FPDF(unit="pt")
    pdf.add_page()
    pdf.set_draw_color(255, 0, 0)
    pdf.set_fill_color(0, 0, 255)
    with pdf.use_pattern(LinearGradient(0, 0, 100, 0, colors=["#fff", "#000"])):
        pdf.rect(0, 0, 100, 100, style="F")
    pdf.rect(0, 200, 100, 100, style="F")
    content = pdf.pages[1].contents.decode("latin-1")
    # the 2nd rectangle is filled with the fill color, not with the draw color
    assert content.partition(" scn\n")[2].splitlines()[1] == "0 0 1 rg"
