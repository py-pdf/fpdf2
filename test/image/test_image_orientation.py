from io import BytesIO

import pytest
from PIL import Image
from pypdf import PdfReader

from fpdf import FPDF


def jpeg(orientation):
    image = Image.new("RGB", (120, 80))
    exif = image.getexif()
    exif[0x0112] = orientation
    stream = BytesIO()
    image.save(stream, "JPEG", exif=exif.tobytes())
    return stream.getvalue()


@pytest.mark.parametrize(
    "orientation, expected",
    (
        (1, [120, 0, 0, 80, 10, 100]),
        (2, [-120, 0, 0, 80, 130, 100]),
        (3, [-120, 0, 0, -80, 130, 180]),
        (4, [120, 0, 0, -80, 10, 180]),
        (5, [0, -120, -80, 0, 90, 180]),
        (6, [0, -120, 80, 0, 10, 180]),
        (7, [0, 120, 80, 0, 10, 60]),
        (8, [0, 120, -80, 0, 90, 60]),
    ),
)
def test_jpeg_orientation(orientation, expected):
    pdf = FPDF(unit="pt", format=(200, 200))
    pdf.add_page()
    data = jpeg(orientation)
    pdf.image(data, x=10, y=20, respect_exif_orientation=True)

    # Read the effective transformation at the image draw operation.
    matrices = []

    def capture(operator, _args, matrix, _text_matrix):
        if operator == b"Do":
            matrices.append(matrix)

    page = next(iter(PdfReader(BytesIO(pdf.output())).pages))
    page.extract_text(visitor_operand_before=capture)
    assert matrices == [expected]
    assert page["/Resources"]["/XObject"]["/I1"].get_data() == data


def test_orientation_is_per_placement():
    pdf = FPDF(unit="pt", format=(200, 200))
    pdf.add_page()
    data = jpeg(6)
    pdf.image(data, w=60)
    assert pdf.page_no() == 1
    info = pdf.image(data, w=60, respect_exif_orientation=True)
    assert info.rendered_height == 90
    # A second landscape placement would fit here. The portrait one does not.
    assert pdf.page_no() == 2
    assert pdf.y == pytest.approx(pdf.t_margin + 90)
    assert pdf.image(data, x=0, y=0, w=60).rendered_height == 40
    assert info.rendered_height == 90
    assert len(pdf.image_cache.images) == 1


def test_orientation_with_downscaling_and_alignment():
    pdf = FPDF(unit="pt", format=(200, 200))
    pdf.add_page()
    pdf.oversized_images = "DOWNSCALE"
    pdf.oversized_images_ratio = 2
    info = pdf.image(
        BytesIO(jpeg(6)),
        x="C",
        y=30,
        w=90,
        h=30,
        keep_aspect_ratio=True,
        respect_exif_orientation=True,
        link="https://example.org",
    )
    assert (info.rendered_width, info.rendered_height) == (20, 30)
    page = next(iter(PdfReader(BytesIO(pdf.output())).pages))
    assert page["/Annots"][0].get_object()["/Rect"] == [90, 140, 110, 170]
    image = next(iter(page["/Resources"]["/XObject"].values())).get_object()
    assert (image["/Width"], image["/Height"]) == (60, 40)


def test_pillow_image_uses_its_current_pixels():
    pdf = FPDF(unit="pt")
    pdf.add_page()
    with Image.open(BytesIO(jpeg(6))) as image:
        assert (
            pdf.image(image, w=60, respect_exif_orientation=True).rendered_height == 40
        )


def test_unreadable_exif_does_not_prevent_jpeg_placement():
    stream = BytesIO()
    Image.new("RGB", (120, 80)).save(stream, "JPEG", exif=b"Exif\0\0invalid")
    pdf = FPDF(unit="pt")
    pdf.add_page()
    assert pdf.image(stream, w=60, respect_exif_orientation=True).rendered_height == 40
