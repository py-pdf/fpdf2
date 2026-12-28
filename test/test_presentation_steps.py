from io import BytesIO

import pytest
from pypdf import PdfReader
from pypdf.generic import IndirectObject

from fpdf import FPDF
from fpdf.actions import NamedAction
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


def test_presentation_step_in_footer_not_duplicated_by_dry_run():
    class FooterStepPDF(FPDF):
        def footer(self):
            self.set_y(-15)
            self.set_font("Helvetica", size=10)
            with self.presentation_step("Footer"):
                self.cell(0, 10, "Footer")

    pdf = FooterStepPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.set_y(-30)
    triggered = pdf.multi_cell(
        0, 10, "Line 1\nLine 2\nLine 3", dry_run=True, output="PAGE_BREAK"
    )
    assert triggered is True

    reader = PdfReader(BytesIO(pdf.output()), strict=True)
    assert len(reader.pages) == 1
    page = reader.get_page(0)
    groups = reader.trailer["/Root"]["/OCProperties"]
    assert [ref.get_object()["/Name"] for ref in groups["/OCGs"]] == ["Footer"]
    (footer_ocg,) = groups["/OCGs"]
    properties = page["/Resources"]["/Properties"]
    assert set(properties.values()) == {footer_ocg}
    assert [
        properties.raw_get(operands[1])
        for operands, operator in page.get_contents().operations
        if operator == b"BDC" and operands[0] == "/OC"
    ] == [footer_ocg]
    entry = page["/PresSteps"]
    assert entry["/NA"]["/State"] == ["/OFF", footer_ocg]
    assert entry["/Next"]["/Next"] is entry["/Prev"]


def test_presentation_step_in_header_skipped_during_dry_run_page_break():
    class PageTwoHeaderStepPDF(FPDF):
        def header(self):
            if self.page_no() > 1:
                self.set_font("Helvetica", size=10)
                with self.presentation_step("Page 2 header"):
                    self.cell(0, 10, "Header")

    pdf_later = PageTwoHeaderStepPDF()
    pdf_later.add_page()
    pdf_later.set_font("Helvetica", size=12)
    pdf_later.set_y(-30)
    assert (
        pdf_later.multi_cell(
            0, 10, "Line 1\nLine 2\nLine 3", dry_run=True, output="PAGE_BREAK"
        )
        is True
    )
    reader_later = PdfReader(BytesIO(pdf_later.output()), strict=True)
    assert len(reader_later.pages) == 1
    assert reader_later.pdf_header == "%PDF-1.3"
    assert "/OCProperties" not in reader_later.trailer["/Root"]
    assert "/PresSteps" not in reader_later.get_page(0)

    class EveryPageHeaderStepPDF(FPDF):
        def header(self):
            self.set_font("Helvetica", size=10)
            with self.presentation_step("Header"):
                self.cell(0, 10, "Header")

    pdf_all = EveryPageHeaderStepPDF()
    pdf_all.add_page()
    pdf_all.set_font("Helvetica", size=12)
    pdf_all.set_y(-30)
    assert (
        pdf_all.multi_cell(
            0, 10, "Line 1\nLine 2\nLine 3", dry_run=True, output="PAGE_BREAK"
        )
        is True
    )
    reader_all = PdfReader(BytesIO(pdf_all.output()), strict=True)
    assert len(reader_all.pages) == 1
    page = reader_all.get_page(0)
    groups = reader_all.trailer["/Root"]["/OCProperties"]
    assert [ref.get_object()["/Name"] for ref in groups["/OCGs"]] == ["Header"]
    (header_ocg,) = groups["/OCGs"]
    properties = page["/Resources"]["/Properties"]
    assert [
        properties.raw_get(operands[1])
        for operands, operator in page.get_contents().operations
        if operator == b"BDC" and operands[0] == "/OC"
    ] == [header_ocg]
    assert page["/PresSteps"]["/Next"]["/Next"] is page["/PresSteps"]["/Prev"]


def test_presentation_step_dry_run_preserves_validation_and_outer_step():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pdf.presentation_step("Measured"):
        lines = pdf.multi_cell(
            80,
            10,
            "Short text",
            link="https://example.com",
            dry_run=True,
            output="LINES",
        )
        assert lines == ["Short text"]
        pdf.cell(40, 10, "Live", link="https://example.com")

    reader = PdfReader(BytesIO(pdf.output()), strict=True)
    page = reader.get_page(0)
    groups = reader.trailer["/Root"]["/OCProperties"]
    (step_ocg,) = groups["/OCGs"]
    assert page["/PresSteps"]["/Next"]["/Next"] is page["/PresSteps"]["/Prev"]
    annots = page["/Annots"]
    assert len(annots) == 1
    assert annots[0].get_object().raw_get("/OC") == step_ocg

    class NestedFooterStepPDF(FPDF):
        def footer(self):
            with self.presentation_step("Outer"):
                with self.presentation_step("Inner"):
                    pass

    nested_pdf = NestedFooterStepPDF()
    nested_pdf.add_page()
    nested_pdf.set_font("Helvetica", size=12)
    nested_pdf.set_y(-30)
    with pytest.raises(FPDFException, match="nested"):
        nested_pdf.multi_cell(
            0, 10, "Line 1\nLine 2\nLine 3", dry_run=True, output="PAGE_BREAK"
        )
    assert nested_pdf._in_presentation_step is False  # pylint: disable=protected-access


def test_presentation_step_annotations_associated_with_step_ocg(tmp_path):
    attachment = tmp_path / "note.txt"
    attachment.write_text("attachment")

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    target = pdf.add_link()
    pdf.set_link(target, page=1, y=10)

    # Baseline annotations before any step.
    pdf.text_annotation(10, 10, "Before text")
    pdf.cell(40, 10, "Before link", link="https://before.example")

    with pdf.presentation_step("Annotated"):
        pdf.text_annotation(10, 30, "Step text")
        pdf.cell(40, 10, "Step link", link="https://step.example")
        pdf.link(10, 45, 30, 10, target)
        pdf.free_text_annotation("Free text", x=10, y=60, w=40, h=10)
        pdf.ink_annotation([(10, 75), (30, 80)], text="Ink")
        pdf.add_action(NamedAction("NextPage"), 10, 85, 20, 10)
        with pdf.highlight("Marked"):
            pdf.set_xy(10, 100)
            pdf.cell(40, 10, "Highlighted")
        pdf.file_attachment_annotation(attachment, 10, 115)

    with pdf.presentation_step("Second"):
        pdf.text_annotation(10, 130, "Second text")
        pdf.set_xy(10, 140)
        pdf.cell(40, 10, "Second link", link="https://second.example")

    # Baseline annotation after exiting both steps.
    pdf.text_annotation(10, 160, "After text")

    reader = PdfReader(BytesIO(pdf.output()), strict=True)
    first_ocg, second_ocg = reader.trailer["/Root"]["/OCProperties"]["/OCGs"]
    annots = [ref.get_object() for ref in reader.get_page(0)["/Annots"]]
    assert len(annots) == 13

    for annot in annots[:2] + annots[12:]:
        assert "/OC" not in annot

    first_group = annots[2:10]
    assert {annot["/Subtype"] for annot in first_group} == {
        "/Text",
        "/Link",
        "/FreeText",
        "/Ink",
        "/Action",
        "/Highlight",
        "/FileAttachment",
    }
    for annot in first_group:
        actual = annot.raw_get("/OC")
        assert isinstance(actual, IndirectObject)
        assert isinstance(first_ocg, IndirectObject)
        assert actual.idnum == first_ocg.idnum
        assert actual.generation == first_ocg.generation
        assert actual.get_object()["/Type"] == "/OCG"

    for annot in annots[10:12]:
        actual = annot.raw_get("/OC")
        assert isinstance(actual, IndirectObject)
        assert isinstance(second_ocg, IndirectObject)
        assert actual.idnum == second_ocg.idnum
        assert actual.generation == second_ocg.generation
        assert actual.get_object()["/Type"] == "/OCG"


def test_presentation_step_footer_annotation_with_dry_run():
    class FooterLinkStepPDF(FPDF):
        def footer(self):
            self.set_y(-15)
            self.set_font("Helvetica", size=10)
            with self.presentation_step("Footer"):
                self.cell(0, 10, "Docs", link="https://example.com")

    pdf = FooterLinkStepPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.set_y(-30)
    assert (
        pdf.multi_cell(
            0, 10, "Line 1\nLine 2\nLine 3", dry_run=True, output="PAGE_BREAK"
        )
        is True
    )

    reader = PdfReader(BytesIO(pdf.output()), strict=True)
    page = reader.get_page(0)
    (footer_ocg,) = reader.trailer["/Root"]["/OCProperties"]["/OCGs"]
    assert page["/PresSteps"]["/Next"]["/Next"] is page["/PresSteps"]["/Prev"]
    annots = page["/Annots"]
    assert len(annots) == 1
    assert annots[0].get_object().raw_get("/OC") == footer_ocg


def test_presentation_step_other_page_markup_annotation_not_tagged():
    pdf = FPDF()
    pdf.add_page()
    pdf.add_page()
    with pdf.presentation_step("Page 2"):
        pdf.add_text_markup_annotation(
            "Highlight",
            "On page 1",
            quad_points=(10, 20, 50, 20, 10, 10, 50, 10),
            page=1,
        )
        pdf.add_text_markup_annotation(
            "Highlight",
            "On page 2",
            quad_points=(10, 20, 50, 20, 10, 10, 50, 10),
        )

    reader = PdfReader(BytesIO(pdf.output()), strict=True)
    (page2_ocg,) = reader.trailer["/Root"]["/OCProperties"]["/OCGs"]
    page1_annots = reader.get_page(0)["/Annots"]
    assert len(page1_annots) == 1
    assert "/OC" not in page1_annots[0].get_object()
    page2_annots = reader.get_page(1)["/Annots"]
    assert len(page2_annots) == 1
    actual = page2_annots[0].get_object().raw_get("/OC")
    assert isinstance(actual, IndirectObject)
    assert isinstance(page2_ocg, IndirectObject)
    assert actual.idnum == page2_ocg.idnum
    assert actual.generation == page2_ocg.generation
    assert actual.get_object()["/Type"] == "/OCG"


def test_presentation_step_highlight_wrapping_steps():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pdf.highlight("Note"):
        pdf.cell(40, 10, "Outside")
        with pdf.presentation_step("First"):
            pdf.set_xy(10, 30)
            pdf.cell(40, 10, "Step 1")
        with pdf.presentation_step("Second"):
            pdf.set_xy(10, 50)
            pdf.cell(40, 10, "Step 2")

    with pdf.highlight("Dry"):
        pdf.multi_cell(80, 10, "Measured only", dry_run=True, output="LINES")

    reader = PdfReader(BytesIO(pdf.output()), strict=True)
    first_ocg, second_ocg = reader.trailer["/Root"]["/OCProperties"]["/OCGs"]
    annots = [ref.get_object() for ref in reader.get_page(0)["/Annots"]]
    assert len(annots) == 3
    assert [annot["/Subtype"] for annot in annots] == ["/Highlight"] * 3
    assert "/OC" not in annots[0]
    for annot, expected in zip(annots[1:], (first_ocg, second_ocg)):
        actual = annot.raw_get("/OC")
        assert isinstance(actual, IndirectObject)
        assert actual.idnum == expected.idnum
        assert actual.generation == expected.generation
        assert actual.get_object()["/Type"] == "/OCG"


def test_presentation_step_dry_run_page_break_inside_live_step():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    with pytest.raises(FPDFException, match="before changing pages"):
        with pdf.presentation_step("Live"):
            pdf.set_y(-30)
            pdf.multi_cell(0, 10, "Line 1\nLine 2\nLine 3", dry_run=True)

    # pylint: disable=protected-access
    assert pdf._in_presentation_step is False
    assert pdf._active_presentation_step is None
    assert pdf._writing_disabled is False
    # pylint: enable=protected-access

    with pdf.presentation_step("Recovered"):
        pdf.text(20, 40, "OK")

    page = PdfReader(BytesIO(pdf.output()), strict=True).get_page(0)
    content = page.get_contents().get_data()
    assert content.count(b"BDC") == content.count(b"EMC") == 2
