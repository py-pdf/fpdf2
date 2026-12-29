from io import BytesIO
from pathlib import Path
from test.conftest import assert_pdf_equal
from typing import cast

import pytest
from pypdf import PageObject, PdfReader

import fpdf

HERE = Path(__file__).resolve().parent


def test_alias_nb_pages(tmp_path):
    pdf = fpdf.FPDF()
    pdf.set_font("Times")
    pdf.add_page()
    pdf.cell(0, 10, f"Page {pdf.page_no()}/{{nb}}", align="C")
    pdf.add_page()
    pdf.cell(0, 10, f"Page {pdf.page_no()}/{{nb}}", align="C")
    assert_pdf_equal(pdf, HERE / "alias_nb_pages.pdf", tmp_path)


def test_custom_alias_nb_pages(tmp_path):
    pdf = fpdf.FPDF()
    pdf.set_font("Times")
    alias = "n{}b"
    pdf.alias_nb_pages(alias)
    pdf.add_page()
    pdf.cell(0, 10, f"Page {pdf.page_no()}/{alias}", align="C")
    pdf.add_page()
    pdf.cell(0, 10, f"Page {pdf.page_no()}/{alias}", align="C")
    assert_pdf_equal(pdf, HERE / "custom_alias_nb_pages.pdf", tmp_path)


def test_page_label(tmp_path):
    pdf = fpdf.FPDF()

    # title page - no numbering
    pdf.add_page(label_style="D")
    pdf.set_font("helvetica", "", 20)
    pdf.start_section("Title")
    pdf.cell(w=pdf.epw, text="TITLE", align="C")

    # pre-textual elements - lowercase roman numbering starting from 1
    pdf.add_page(label_style="r", label_start=1)
    pdf.set_font("helvetica", "", 14)
    pdf.start_section("Abstract")
    pdf.cell(text="Abstract")

    pdf.add_page()
    pdf.start_section("Table of contents")
    pdf.cell(text="Table of contents")

    pdf.add_page()
    pdf.start_section("List of figures and tables")
    pdf.cell(text="List of figures and tables")

    pdf.add_page()
    pdf.start_section("List of abbreviations")
    pdf.cell(text="List of abbreviations")

    pdf.add_page()
    pdf.start_section("Glossary")
    pdf.cell(text="Glossary")

    # textual elements - arabic numbers starting from 1
    pdf.add_page(label_style="D", label_start=1)
    pdf.set_font("helvetica", "", 14)
    pdf.start_section("Introduction")
    pdf.cell(text="Introduction")

    pdf.add_page()
    pdf.start_section("Literature review")
    pdf.cell(text="Literature review")

    pdf.add_page()
    pdf.start_section("Methodology")
    pdf.cell(text="Methodology")

    pdf.add_page()
    pdf.start_section("Results")
    pdf.cell(text="Results")

    pdf.add_page()
    pdf.start_section("Discussion")
    pdf.cell(text="Discussion")

    pdf.add_page()
    pdf.start_section("Conclusion")
    pdf.cell(text="Conclusion")

    pdf.add_page()
    pdf.start_section("Reference list")
    pdf.cell(text="Reference list")

    # appendices - prefix "A-" starting from 1
    pdf.add_page(label_style="D", label_prefix="A-", label_start=1)
    pdf.start_section("Appendices")
    pdf.cell(text="Appendix 1")

    pdf.add_page()
    pdf.cell(text="Appendix 2")

    pdf.add_page()
    pdf.cell(text="Appendix 3")

    pdf.add_page()
    pdf.cell(text="Appendix 4")

    pdf.add_page()
    pdf.cell(text="Appendix 5")

    assert_pdf_equal(pdf, HERE / "page_label.pdf", tmp_path)


@pytest.mark.parametrize("label_start", [0, -2, float("nan"), float("inf")])
def test_page_label_start_below_one(label_start):
    pdf = fpdf.FPDF()
    with pytest.raises(
        ValueError, match="'label_start' parameter must be equal or greater than 1"
    ):
        pdf.add_page(label_style="D", label_start=label_start)
    pdf.add_page()
    with pytest.raises(
        ValueError, match="'label_start' parameter must be equal or greater than 1"
    ):
        pdf.set_page_label(label_style="D", label_start=label_start)


def test_alias_with_shaping(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_font("Quicksand", style="", fname=HERE / "fonts" / "Quicksand-Regular.otf")
    pdf.add_page()
    pdf.set_font("Quicksand", size=24)
    pdf.set_text_shaping(True)
    pdf.write(text="Pages {nb}")
    pdf.ln()
    pdf.cell(text="{nb}", new_x="left", new_y="next")
    pdf.write_html("<h1>{nb}</h1>")
    pdf.multi_cell(w=pdf.epw, text="Number of pages: {nb}\nAgain:{nb}")
    pdf.add_page()
    pdf.set_text_shaping(False)
    pdf.write(text="Pages {nb}")
    pdf.ln()
    pdf.cell(text="{nb}", new_x="left", new_y="next")
    pdf.write_html("<h1>{nb}</h1>")
    pdf.multi_cell(w=pdf.epw, text="Number of pages: {nb}\nAgain:{nb}")
    assert_pdf_equal(pdf, HERE / "alias_with_text_shaping.pdf", tmp_path)


def test_alias_in_middle_with_shaping(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_font("Quicksand", style="", fname=HERE / "fonts" / "Quicksand-Regular.otf")
    pdf.add_page()
    pdf.set_font("Quicksand", size=24)
    pdf.set_text_shaping(True)
    pdf.write(text="Pages {nb} with shaping")
    pdf.ln()
    pdf.write(text="Pages {nb} with {nb} shaping")
    assert_pdf_equal(pdf, HERE / "alias_in_middle_with_shaping.pdf", tmp_path)


def test_adjacent_aliases_with_shaping():
    """Both page counts are printed, whether they fit on the same line or not."""
    pdf = fpdf.FPDF()
    pdf.add_font("Quicksand", style="", fname=HERE / "fonts" / "Quicksand-Regular.otf")
    pdf.add_page()
    pdf.set_font("Quicksand", size=24)
    pdf.set_text_shaping(True)
    for width in (pdf.epw, pdf.get_string_width("{nb}") + 2 * pdf.c_margin):
        pdf.multi_cell(w=width, text="{nb}{nb}", new_x="LMARGIN", new_y="NEXT")
    assert pdf.pages[1].contents.count(b"::placeholder:") == 4


def test_alias_in_middle_with_shaping_many_pages(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_font("Quicksand", style="", fname=HERE / "fonts" / "Quicksand-Regular.otf")
    pdf.set_font("Quicksand", size=24)
    pdf.set_text_shaping(True)
    for _ in range(14):
        pdf.add_page()
        pdf.write(text="Pages {nb} with shaping")
        pdf.ln()
        pdf.write(text="Pages {nb} with {nb} shaping")
    assert_pdf_equal(
        pdf, HERE / "alias_in_middle_with_shaping_many_pages.pdf", tmp_path
    )


def test_alias_in_middle_with_shaping_markdown(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_font("Quicksand", style="", fname=HERE / "fonts" / "Quicksand-Regular.otf")
    pdf.add_font("Quicksand", style="B", fname=HERE / "fonts" / "Quicksand-Bold.otf")
    pdf.add_page()
    pdf.set_font("Quicksand", size=24)
    pdf.set_text_shaping(True)
    pdf.multi_cell(w=pdf.epw, text="**Pages {nb}** with shaping", markdown=True)
    assert_pdf_equal(pdf, HERE / "alias_in_middle_with_shaping_markdown.pdf", tmp_path)


def test_alias_overflow_warning():
    pdf = fpdf.FPDF()
    pdf.add_font("Quicksand", style="", fname=HERE / "fonts" / "Quicksand-Regular.otf")
    pdf.set_font("Quicksand", size=24)
    pdf.set_text_shaping(True)
    pdf.alias_nb_pages("a")
    for _ in range(12):
        pdf.add_page()
        pdf.write(text="Page a")
    with pytest.warns(UserWarning, match="is wider than the reserved"):
        pdf.output()


def test_alias_in_rtl_text(tmp_path):  # issue #1925
    """Alias must be substituted correctly when surrounded by RTL text."""
    pdf = fpdf.FPDF()
    pdf.add_font("SBL_Hbrw", fname=HERE / "text_shaping" / "SBL_Hbrw.ttf")
    pdf.set_font("SBL_Hbrw", size=18)
    pdf.set_text_shaping(True, direction="rtl")
    for _ in range(12):
        pdf.add_page()
        pdf.cell(text="אבג {nb} דהו")

    assert_pdf_equal(pdf, HERE / "alias_in_rtl_text.pdf", tmp_path)


def test_page_number_placeholders_in_rtl_text_shaping():
    pdf = fpdf.FPDF()
    pdf.add_font("SBL_Hbrw", fname=HERE / "text_shaping" / "SBL_Hbrw.ttf")
    pdf.set_font("SBL_Hbrw", size=18)
    pdf.set_text_shaping(True, direction="rtl")
    for _ in range(12):
        pdf.add_page()
        pdf.cell(
            text=(
                f"עמוד {pdf.page_no_placeholder(dummy_width_string='00')} / "
                f"{pdf.page_label_placeholder(dummy_width_string='00')} סוף"
            )
        )

    reader = PdfReader(BytesIO(pdf.output()))
    assert len(reader.pages) == 12
    for page_number, page in enumerate(reader.pages, start=1):
        page_text = page.extract_text()
        assert str(page_number) in page_text
        assert "::page-number-placeholder:" not in page_text


def test_page_number_placeholder_after_ltr_text_shaping():
    pdf = fpdf.FPDF()
    pdf.add_font("Quicksand", fname=HERE / "fonts" / "Quicksand-Regular.otf")
    pdf.set_font("Quicksand", size=18)
    pdf.set_text_shaping(True)
    pdf.add_page()
    pdf.cell(text=f"Page {pdf.page_no_placeholder()}")

    page = cast(PageObject, PdfReader(BytesIO(pdf.output())).pages[0])
    page_text = page.extract_text()  # pylint: disable=no-member
    assert "Page1" in page_text.replace("\x00", "").replace(" ", "")


@pytest.mark.parametrize(
    ("label_style", "label_prefix", "dummy_width_string", "texts"),
    [
        ("D", None, "#", ("See עמוד {} now", "صفحة {}/70")),
        ("D", None, "000", ("See עמוד {} now", "صفحة {}/70")),
        ("R", None, "000", ("See עמוד {} now", "صفحة {}/70")),
        ("A", "10", "10G", ("עמודים 7-{}", "صفحات 7/{}")),
    ],
)
def test_page_number_placeholder_order_in_bidi_text(
    label_style, label_prefix, dummy_width_string, texts
):
    """A page number is ordered like the same text without a placeholder."""

    def get_drawn_text(use_placeholder):
        pdf = fpdf.FPDF()
        pdf.add_font("DejaVu", fname=HERE / "fonts" / "DejaVuSans.ttf")
        pdf.set_font("DejaVu", size=18)
        pdf.set_text_shaping(True)
        pdf.add_page(label_style=label_style, label_prefix=label_prefix, label_start=7)
        label = (
            pdf.page_label_placeholder(dummy_width_string=dummy_width_string)
            if use_placeholder
            else pdf.get_page_label()
        )
        for text in texts:
            pdf.cell(text=text.format(label), new_x="LEFT", new_y="NEXT")
        page = cast(PageObject, PdfReader(BytesIO(pdf.output())).pages[0])
        return page.extract_text().replace(" ", "")  # pylint: disable=no-member

    assert get_drawn_text(use_placeholder=True) == get_drawn_text(use_placeholder=False)


@pytest.mark.parametrize(
    ("label", "text", "drawn_first"),
    [
        ("1-A-10", "{} - מבוא", "1-A-10"),
        ("Ü-10", "{} - מבוא", "Ü-10"),
        ("פרק 10", "{} - Intro", "Intro"),
        ("10A", "See עמודים 7-{} now", "See7-10A"),
        ("10A", "See עמוד {} now", "See10A"),
        ("[10A]", "See מבוא{} for details.", "Seeמבוא[10A]"),
    ],
)
def test_page_label_placeholder_position(label, text, drawn_first):
    """A page label can set the direction of its line, and is placed as one piece."""
    pdf = fpdf.FPDF()
    pdf.add_font("DejaVu", fname=HERE / "fonts" / "DejaVuSans.ttf")
    pdf.set_font("DejaVu", size=18)
    pdf.set_text_shaping(True)
    pdf.add_page(label_prefix=label)
    pdf.cell(text=text.format(pdf.page_label_placeholder(dummy_width_string=label)))
    page = cast(PageObject, PdfReader(BytesIO(pdf.output())).pages[0])
    drawn_text = page.extract_text().replace(" ", "")  # pylint: disable=no-member
    assert drawn_text.startswith(drawn_first)
    assert "10" in drawn_text


def test_alias_in_rtl_text_custom_alias(tmp_path):  # issue #1925
    """Custom alias must also be substituted correctly with RTL text shaping."""
    pdf = fpdf.FPDF()
    pdf.add_font("SBL_Hbrw", fname=HERE / "text_shaping" / "SBL_Hbrw.ttf")
    pdf.set_font("SBL_Hbrw", size=18)
    pdf.set_text_shaping(True, direction="rtl")
    pdf.alias_nb_pages("TOTAL")
    for _ in range(12):
        pdf.add_page()
        pdf.cell(text="אבג TOTAL דהו")

    assert_pdf_equal(pdf, HERE / "alias_in_rtl_text_custom_alias.pdf", tmp_path)


def test_alias_in_rtl_text_rtl_alias(tmp_path):  # issue #1925
    """Custom alias in RTL script."""
    pdf = fpdf.FPDF()
    pdf.add_font("SBL_Hbrw", fname=HERE / "text_shaping" / "SBL_Hbrw.ttf")
    pdf.set_font("SBL_Hbrw", size=18)
    pdf.set_text_shaping(True, direction="rtl")
    pdf.alias_nb_pages("מספר")
    for _ in range(12):
        pdf.add_page()
        pdf.cell(text="אבג מספר דהו")

    assert_pdf_equal(pdf, HERE / "alias_in_rtl_text_rtl_alias.pdf", tmp_path)


def test_alias_in_rtl_text_markdown(tmp_path):
    """Markdown markers in RTL text with page alias."""
    pdf = fpdf.FPDF()
    pdf.add_font("SBL_Hbrw", fname=HERE / "text_shaping" / "SBL_Hbrw.ttf")
    pdf.set_font("SBL_Hbrw", size=18)
    pdf.set_text_shaping(True, direction="rtl")
    for _ in range(12):
        pdf.add_page()
        pdf.cell(text="--אבג {nb} דהו--", markdown=True)
        pdf.ln()
        pdf.cell(text="--אבג {nb} דהו--ABC", markdown=True)
        pdf.ln()
        pdf.cell(text="--אבג {nb} דהו--אבג", markdown=True)
        pdf.ln()
        pdf.cell(text="--אבג {nb}-- ABC --דהו--", markdown=True)

    assert_pdf_equal(pdf, HERE / "alias_in_rtl_text_markdown.pdf", tmp_path)


@pytest.mark.parametrize(
    "alias_pattern,literal_pattern,expected_pdf_file",
    [
        ("אבג {nb} דהו", "אבג 12 דהו", "alias_in_rtl_text_side_by_side_simple.pdf"),
        (
            "אבג 10/{nb} דהו",
            "אבג 10/12 דהו",
            "alias_in_rtl_text_side_by_side_slash.pdf",
        ),
        (
            "אבג {nb}-10 דהו",
            "אבג 12-10 דהו",
            "alias_in_rtl_text_side_by_side_hyphen.pdf",
        ),
        (
            "אבג ({nb}%) דהו",
            "אבג (12%) דהו",
            "alias_in_rtl_text_side_by_side_parens_percent.pdf",
        ),
    ],
)
def test_alias_and_literal_side_by_side_in_rtl(
    tmp_path, alias_pattern, literal_pattern, expected_pdf_file
):  # issue #1925
    """Render alias and literal number side-by-side in the same PDF."""
    pdf = fpdf.FPDF()
    pdf.add_font("SBL_Hbrw", fname=HERE / "text_shaping" / "SBL_Hbrw.ttf")
    pdf.set_font("SBL_Hbrw", size=16)
    pdf.set_text_shaping(True, direction="rtl")
    for _ in range(12):
        pdf.add_page()
        pdf.cell(w=90, text=alias_pattern, border=1)
        pdf.cell(w=90, text=literal_pattern, border=1)

    assert_pdf_equal(pdf, HERE / expected_pdf_file, tmp_path)


def test_alias_alignment_warnings():
    # Test Align.J warning:
    pdf = fpdf.FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.alias_nb_pages(alias="{total_pages}", align=fpdf.enums.Align.J)
    pdf.add_page()
    pdf.cell(text="Total pages: {total_pages}")
    with pytest.warns(UserWarning, match="Align.J.*fall back to Align.L"):
        pdf.output()

    # Test Align.X warning:
    pdf = fpdf.FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.alias_nb_pages(alias="{total_pages}", align=fpdf.enums.Align.X)
    pdf.add_page()
    pdf.cell(text="Total pages: {total_pages}")
    with pytest.warns(UserWarning, match="Align.X is treated as Align.C"):
        pdf.output()


def test_alias_alignment(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_font("Quicksand", style="", fname=HERE / "fonts" / "Quicksand-Regular.otf")
    pdf.set_font("Quicksand", size=12)
    align_modes = (None, "L", "C", "R")
    for _ in range(12):
        pdf.add_page()
        # Non-shaped rendering:
        pdf.set_text_shaping(False)
        for align_mode in align_modes:
            pdf.alias_nb_pages(alias="{nb}", align=align_mode)
            label = "Default" if align_mode is None else align_mode
            pdf.cell(
                w=pdf.epw,
                text=f"Non-shaped Align {label}: {pdf.page_no()}/{{nb}} pages",
                border=1,
                new_x="LMARGIN",
                new_y="NEXT",
            )
        pdf.cell(
            w=pdf.epw,
            text=f"Non-shaped Literal: {pdf.page_no()}/12 pages",
            border=1,
            new_x="LMARGIN",
            new_y="NEXT",
        )

        pdf.ln(4)

        # Text-shaped rendering:
        pdf.set_text_shaping(True)
        for align_mode in align_modes:
            pdf.alias_nb_pages(alias="{nb}", align=align_mode)
            label = "Default" if align_mode is None else align_mode
            pdf.cell(
                w=pdf.epw,
                text=f"Shaped Align {label}: {pdf.page_no()}/{{nb}} pages",
                border=1,
                new_x="LMARGIN",
                new_y="NEXT",
            )
        pdf.cell(
            w=pdf.epw,
            text=f"Shaped Literal: {pdf.page_no()}/12 pages",
            border=1,
            new_x="LMARGIN",
            new_y="NEXT",
        )
    assert_pdf_equal(pdf, HERE / "alias_alignment.pdf", tmp_path)


@pytest.mark.parametrize("align", ["L", "C", "R"])
def test_core_font_alias_alignment_with_shaping(tmp_path, align):
    pdfs = []
    for shaping in (False, True):
        pdf = fpdf.FPDF()
        pdf.set_font("Helvetica", size=12)
        pdf.set_text_shaping(shaping)
        pdf.alias_nb_pages(align=align)
        pdf.add_page()
        pdf.cell(text="Page {nb} of total")
        pdfs.append(pdf)
    assert_pdf_equal(pdfs[0], pdfs[1], tmp_path)
