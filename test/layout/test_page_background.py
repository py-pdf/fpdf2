import io
from pathlib import Path

import pytest
from PIL import Image

from fpdf import FPDF, drawing
from fpdf.drawing import DeviceCMYK, DeviceGray, DeviceRGB
from test.conftest import assert_pdf_equal

HERE = Path(__file__).resolve().parent
imgpath = str(HERE / "../image/image_types/insert_images_insert_jpg.jpg")


def add_pages_with_rgb_tuple_background(pdf, fill_set=None):
    """
    sets the background using a tuple representing an RGB color and adds a page with text and a small rectangle,
    then writes multiline-text to trigger a page break to test if the background color is retained
    """
    pdf.set_page_background((170, 200, 100))
    pdf.add_page()
    pdf.rect(20, 20, 60, 60, style="F")
    pdf.cell(0, 30, "RGB tuple", align="R", border=1)
    pdf.ln()
    if fill_set:
        pdf.cell(0, 30, "fill color set", align="R", fill=True)
    else:
        pdf.cell(0, 30, "default fill color", align="R")
    pdf.ln()
    pdf.multi_cell(0, pdf.h / 2, "PAGE 1\nPAGE 2")


def add_page_with_DeviceRGB_background(pdf):
    """sets the background using an instance of DeviceRGB and adds a page with text and a small rectangle"""
    pdf.set_page_background(drawing.DeviceRGB(0.2, 0.4, 0.1))
    pdf.add_page()
    pdf.rect(20, 20, 60, 60, style="F")
    pdf.cell(0, 10, "DeviceRGB", align="R", border=1)


def _add_pages_with_image_background(pdf):
    """
    sets the background to an image specified with a path and adds a page with text and a small rectangle,
    then writes multi-line text to trigger a page break to test if the background image is retained
    """
    pdf.set_page_background(imgpath)
    pdf.add_page()
    pdf.rect(20, 20, 60, 60, style="F")
    pdf.cell(0, 10, "Image file path", align="R", border=1)
    pdf.ln()
    pdf.multi_cell(0, pdf.h / 2, "PAGE 1\nPAGE 2")


def add_page_with_image_url_background(pdf):
    """sets the background to an image specified with a link and adds a page with text and a small rectangle"""
    pdf.set_page_background(
        "https://raw.githubusercontent.com/py-pdf/fpdf2/master/test/image/image_types/insert_images_insert_jpg.jpg"
    )
    pdf.add_page()
    pdf.rect(20, 20, 60, 60, style="F")
    pdf.cell(0, 10, "Image file link", align="R", border=1)


def add_page_with_Pillow_image_background(pdf):
    """sets the background using an instance of PIL.Image.Image and adds a page with text and a small rectangle"""
    img = Image.open(imgpath)
    pdf.set_page_background(img)
    pdf.add_page()
    pdf.rect(20, 20, 60, 60, style="F")
    pdf.cell(0, 10, "PIL.Image.Image", align="R", border=1)


def add_page_with_BytesIO_background(pdf):
    """sets the background using an instance of io.BytesIO of an image and adds a page with text and a small rectangle"""
    with open(imgpath, "rb") as f:
        buffer = io.BytesIO(f.read())
    pdf.set_page_background(buffer)
    pdf.add_page()
    pdf.rect(20, 20, 60, 60, style="F")
    pdf.cell(0, 10, "io.BytesIO", align="R", border=1)


def add_page_without_background(pdf):
    """sets the background to None (=removes the background) and adds a page with text and a small rectangle"""
    pdf.set_page_background(None)
    pdf.add_page()
    pdf.rect(20, 20, 60, 60, style="F")
    pdf.cell(0, 10, "No background", align="R", border=1)


def test_page_background(tmp_path):
    """
    Test creating a PDF with multiple pages using all pfsible inputs to set a page background,
    drawing a rectangle and writing text on every page, testing if any other color is overwritten,
    writing a multi-line text to test if the background is retained on an automatic page break,
    then setting a fill color, testing if the background color gets overridden and vice versa
    by printing another two pages with a background color and image
    """
    pdf = FPDF()
    pdf.set_font("Helvetica", style="B", size=30)
    add_pages_with_rgb_tuple_background(pdf)
    _add_pages_with_image_background(pdf)
    add_page_with_DeviceRGB_background(pdf)
    add_page_with_image_url_background(pdf)
    add_page_with_Pillow_image_background(pdf)
    add_page_with_BytesIO_background(pdf)
    add_page_without_background(pdf)

    pdf.set_fill_color(255, 200, 210)
    add_pages_with_rgb_tuple_background(pdf, fill_set=True)
    _add_pages_with_image_background(pdf)
    add_page_without_background(pdf)

    assert_pdf_equal(pdf, HERE / "page_background.pdf", tmp_path)


@pytest.mark.parametrize("kind", ["Path", "bytes", "file"])
def test_page_background_as_path_bytes_or_file(tmp_path, kind):
    def render(background):
        pdf = FPDF()
        pdf.set_page_background(background)
        pdf.add_page()
        pdf.add_page()
        with pdf.unbreakable():  # copies the state of the document
            pass
        return pdf

    with open(imgpath, "rb") as image_file:
        background = {
            "Path": Path(imgpath),
            "bytes": Path(imgpath).read_bytes(),
            "file": image_file,
        }[kind]
        pdf = render(background)
    expected = render(io.BytesIO(Path(imgpath).read_bytes()))
    assert_pdf_equal(pdf, expected, tmp_path)


def test_page_background_as_non_seekable_stream(tmp_path):
    def render(background):
        pdf = FPDF()
        pdf.set_page_background(background)
        pdf.add_page()
        return pdf

    data = Path(imgpath).read_bytes()

    class NonSeekable(io.BytesIO):
        def seekable(self):
            return False

        def seek(self, *_):
            raise io.UnsupportedOperation("seek")

    # a subclass of BytesIO would not be read by set_page_background()
    stream = io.BufferedReader(NonSeekable(data))
    assert_pdf_equal(render(stream), render(io.BytesIO(data)), tmp_path)


@pytest.mark.parametrize(
    "fill_color",
    [DeviceCMYK(0.1, 0.2, 0.3, 0.4), DeviceRGB(0.123, 0.5, 1), DeviceGray(0.123)],
)
def test_page_background_keeps_fill_color(fill_color):
    pdf = FPDF()
    pdf.set_page_background((252, 212, 255))
    pdf.set_fill_color(fill_color)
    pdf.add_page()
    assert pdf.fill_color == fill_color
    content = pdf.pages[1].contents.decode("latin-1")
    # The color is set again after the rectangle of the background:
    assert fill_color.serialize().lower() in content.split(" re f", 1)[1]
