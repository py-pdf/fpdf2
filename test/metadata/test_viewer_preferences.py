from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from fpdf import FPDF, ViewerPreferences
from fpdf.syntax import Name
from test.conftest import assert_pdf_equal

HERE = Path(__file__).resolve().parent


def test_default_viewer_preferences(tmp_path):
    pdf = FPDF()
    pdf.viewer_preferences = ViewerPreferences()
    pdf.set_font("helvetica", size=30)
    pdf.add_page()
    pdf.cell(text="page 1")
    pdf.add_page()
    pdf.cell(text="page 2")
    assert_pdf_equal(pdf, HERE / "default_viewer_preferences.pdf", tmp_path)


def test_custom_viewer_preferences(tmp_path):
    pdf = FPDF()
    pdf.viewer_preferences = ViewerPreferences(
        hide_toolbar=True,
        hide_menubar=True,
        hide_window_u_i=True,
        fit_window=True,
        center_window=True,
        display_doc_title=True,
        non_full_screen_page_mode="USE_OUTLINES",
        print_scaling=Name("None"),
    )
    pdf.set_font("helvetica", size=30)
    pdf.add_page()
    pdf.cell(text="page 1")
    pdf.add_page()
    pdf.cell(text="page 2")
    assert_pdf_equal(pdf, HERE / "custom_viewer_preferences.pdf", tmp_path)


@pytest.mark.parametrize(
    "non_full_screen_page_mode", ("FULL_SCREEN", "USE_ATTACHMENTS")
)
def test_invalid_viewer_preferences(non_full_screen_page_mode):
    with pytest.raises(ValueError):
        ViewerPreferences(non_full_screen_page_mode=non_full_screen_page_mode)


def test_viewer_preferences_print_page_range():
    # A PDF array separates its numbers with spaces. This one reached the output through
    # str(), which puts a comma after every number but the last, and a comma does not
    # end a PDF number: pypdf read "1," as 0, so a request to print pages 1-3 and 7-9
    # arrived as pages 0-0 and 0-9, and 0 is not a page the file has.
    pdf = FPDF()
    pdf.viewer_preferences = ViewerPreferences(print_page_range=[1, 3, 7, 9])
    pdf.add_page()
    output = bytes(pdf.output())

    assert b"/PrintPageRange [1 3 7 9]" in output
    root = PdfReader(BytesIO(output)).trailer["/Root"]
    assert root["/ViewerPreferences"]["/PrintPageRange"] == [1, 3, 7, 9]
    # the attribute is still the list of page numbers given
    assert pdf.viewer_preferences.print_page_range == [1, 3, 7, 9]


def test_viewer_preferences_print_page_range_follows_the_caller_list():
    # the array is built when the document is serialized, so an edit to the list the
    # caller passed in still reaches the output
    pages = [1, 2]
    pdf = FPDF()
    pdf.viewer_preferences = ViewerPreferences(print_page_range=pages)
    pdf.add_page()
    pages[1] = 1

    assert pdf.viewer_preferences.print_page_range is pages
    assert b"/PrintPageRange [1 1]" in bytes(pdf.output())
