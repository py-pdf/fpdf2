from fpdf.drawing import DeviceGray
from fpdf.fonts import FontFace, TextStyle


def test_combine_fontface():
    font1 = FontFace(family="helvetica", size_pt=12)
    # providing None override should return the default style
    assert FontFace.combine(font1, override_style=None) == font1
    # overriding a None style should return the override
    assert FontFace.combine(None, font1) == font1
    font2 = FontFace(size_pt=14)
    combined = FontFace.combine(font1, font2)
    assert isinstance(combined, FontFace)
    assert combined.family == "helvetica"  # wasn't overridden
    assert combined.emphasis is None  # wasn't specified by either
    assert combined.size_pt == 14  # was overridden


def test_text_style_replace_with_black():
    style = TextStyle(color=(255, 0, 0), fill_color=(0, 255, 0))
    black = style.replace(color=0, fill_color=0)
    assert black.color == DeviceGray(0)
    assert black.fill_color == DeviceGray(0)
    assert style.replace().color == style.color
    assert style.replace().fill_color == style.fill_color
