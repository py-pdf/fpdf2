from io import BytesIO

import pytest
from pypdf import PdfReader

from fpdf import FPDF
from fpdf.enums import DocumentCompliance
from fpdf.errors import FPDFException, PDFAComplianceError


def test_presentation_steps():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=16)
    pdf.text(20, 20, "Agenda")
    with pdf.presentation_step("Morning"):
        pdf.text(20, 40, "Breakfast")
        pdf.text(20, 50, "Workshop")
    with pdf.presentation_step("Afternoon"):
        pdf.text(20, 70, "Lunch")

    reader = PdfReader(BytesIO(pdf.output()), strict=True)
    assert reader.pdf_header == "%PDF-1.5"
    page = reader.get_page(0)
    groups = reader.trailer["/Root"]["/OCProperties"]
    morning, afternoon = groups["/OCGs"]
    assert [ref.get_object()["/Name"] for ref in groups["/OCGs"]] == [
        "Morning",
        "Afternoon",
    ]
    assert groups["/D"]["/ON"] == [morning, afternoon]
    properties = page["/Resources"]["/Properties"]
    assert [
        properties.raw_get(operands[1])
        for operands, operator in page.get_contents().operations
        if operator == b"BDC" and operands[0] == "/OC"
    ] == [morning, afternoon]

    entry = page["/PresSteps"]
    assert entry["/Type"] == "/NavNode"
    assert entry["/NA"]["/S"] == entry["/PA"]["/S"] == "/SetOCGState"
    assert entry["/NA"]["/State"] == ["/OFF", morning, afternoon]
    assert entry["/PA"]["/State"] == ["/ON", morning, afternoon]
    start = entry["/Next"]
    middle = start["/Next"]
    end = middle["/Next"]
    assert start["/NA"]["/State"] == ["/ON", morning]
    assert middle["/NA"]["/State"] == ["/ON", afternoon]
    assert end["/PA"]["/State"] == ["/OFF", afternoon]
    assert middle["/PA"]["/State"] == ["/OFF", morning]
    assert entry["/Prev"] is end
    assert end["/Prev"] is middle
    assert middle["/Prev"] is start
    assert "/Prev" not in start and "/Next" not in end


@pytest.mark.parametrize("shared_resources", [False, True])
def test_presentation_steps_are_page_local(shared_resources):
    pdf = FPDF()
    pdf.single_resources_object = shared_resources
    pdf.add_page()
    with pdf.optional_content():
        pdf.rect(10, 10, 5, 5)
    for _ in range(2):
        pdf.add_page()
        with pdf.presentation_step():
            pdf.rect(20, 20, 5, 5)
    with pdf.optional_content():
        pdf.rect(30, 30, 5, 5)
    reader = PdfReader(BytesIO(pdf.output()), strict=True)
    ordinary, first, second = reader.trailer["/Root"]["/OCProperties"]["/OCGs"]
    assert "/PresSteps" not in reader.get_page(0)
    for index, step in enumerate((first, second), 1):
        page = reader.get_page(index)
        assert page["/PresSteps"]["/NA"]["/State"] == ["/OFF", step]
    expected = [{ordinary}, {first}, {ordinary, second}]
    for page, local_groups in zip(reader.pages, expected):
        groups = {ordinary, first, second} if shared_resources else local_groups
        assert set(page["/Resources"]["/Properties"].values()) == groups


def test_presentation_steps_follow_the_page_when_the_toc_grows():
    def render_toc(pdf, _outline):
        pdf.add_page()
        pdf.text(20, 20, "Contents (continued)")

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.insert_toc_placeholder(render_toc, pages=1, allow_extra_pages=True)
    with pdf.presentation_step():
        pdf.text(20, 20, "First point")
    reader = PdfReader(BytesIO(pdf.output()), strict=True)
    assert len(reader.pages) == 3
    assert "/PresSteps" not in reader.get_page(0)
    assert "/PresSteps" not in reader.get_page(1)
    slide = reader.get_page(2)
    (step,) = slide["/Resources"]["/Properties"].values()
    assert slide["/PresSteps"]["/Next"]["/NA"]["/State"] == ["/ON", step]
    assert slide.extract_text() == "First point"


def test_presentation_step_boundaries():
    pdf = FPDF()
    with pytest.raises(FPDFException, match="No page open"):
        with pdf.presentation_step():
            pass
    pdf.add_page()
    pdf.set_font("Helvetica", size=16)
    with pdf.presentation_step():
        with pytest.raises(FPDFException, match="nested"):
            with pdf.presentation_step():
                pass
        with pytest.raises(FPDFException, match="before changing pages"):
            pdf.add_page()
        pdf.set_y(-10)
        with pytest.raises(FPDFException, match="before changing pages"):
            pdf.cell(h=20, text="Does not fit")
        with pytest.raises(FPDFException, match="before calling output"):
            pdf.output()
    pdf.add_page()
    assert pdf.page_no() == 2


def test_presentation_step_closes_marked_content_on_error():
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(ValueError, match="interrupted"):
        with pdf.presentation_step():
            pdf.rect(10, 10, 5, 5)
            raise ValueError("interrupted")
    pdf.rect(20, 20, 10, 10)
    page = PdfReader(BytesIO(pdf.output()), strict=True).get_page(0)
    content = page.get_contents().get_data()
    assert content.count(b"BDC") == content.count(b"EMC") == 1
    assert content.index(b" re ") < content.index(b"EMC") < content.rindex(b" re ")


@pytest.mark.parametrize("profile", list(DocumentCompliance))
def test_pdfa_no_presentation_steps(profile):
    pdf = FPDF(enforce_compliance=profile)
    pdf.add_page()
    with pytest.raises(PDFAComplianceError, match="Presentation steps"):
        with pdf.presentation_step():
            pass
