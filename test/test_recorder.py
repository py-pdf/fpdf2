import contextlib
from copy import deepcopy
from pathlib import Path
from test.conftest import assert_pdf_equal, EPOCH, LOREM_IPSUM

import pytest

from fpdf import FPDF
from fpdf.output import PDFPage
from fpdf.recorder import FPDFRecorder

HERE = Path(__file__).resolve().parent


def init_pdf():
    pdf = FPDF()
    pdf.set_creation_date(EPOCH)
    pdf.set_font("helvetica", size=24)
    pdf.add_page()
    pdf.cell(w=pdf.epw, h=10, text="Hello fpdf2!", align="C")
    return pdf


def test_recorder_rewind_ok(tmp_path):
    pdf = init_pdf()
    recorder = FPDFRecorder(pdf)
    expected = recorder.output()  # close the document as a side-effect
    recorder.rewind()  # in order to un-close the document
    recorder.add_page()
    recorder.cell(w=recorder.epw, h=10, text="Hello again!", align="C")
    recorder.rewind()
    assert_pdf_equal(recorder, expected, tmp_path)


def test_recorder_rewind_twice_ok(tmp_path):
    pdf = init_pdf()
    recorder = FPDFRecorder(pdf)
    expected = recorder.output()  # close the document as a side-effect
    recorder.rewind()  # in order to un-close the document
    recorder.add_page()
    recorder.cell(w=recorder.epw, h=10, text="Hello again!", align="C")
    recorder.rewind()
    assert_pdf_equal(recorder, expected, tmp_path)


def test_recorder_replay_ok(tmp_path):
    recorder = FPDFRecorder(init_pdf())
    recorder.add_page()
    recorder.cell(w=recorder.epw, h=10, text="Hello again!", align="C")
    expected = recorder.output()
    recorder.rewind()
    recorder.replay()
    assert_pdf_equal(recorder, expected, tmp_path)


def test_recorder_override_accept_page_break_ok():
    recorder = FPDFRecorder(init_pdf(), accept_page_break=False)
    assert recorder.accept_page_break is False


def test_recorder_preserve_pages_count():
    pdf = init_pdf()
    pdf.set_y(250)
    assert pdf.pages_count == 1
    with pdf.offset_rendering() as recorder:
        pdf.multi_cell(text=LOREM_IPSUM, w=pdf.epw)
        assert pdf.pages_count == 2
    assert recorder.page_break_triggered
    assert pdf.pages_count == 1


def test_recorder_rewind_changes_on_previous_page(tmp_path):
    def init_two_pages():
        pdf = init_pdf()
        pdf.alias_nb_pages()
        pdf.cell(text="Page 1/{nb}", link="https://py-pdf.github.io/fpdf2/")
        pdf.add_page()
        pdf.cell(text="Second page")
        return pdf

    pdf = init_two_pages()
    with pdf.offset_rendering() as recorder:
        recorder.pdf.page = 1
        recorder.set_font("times", size=12)
        recorder.cell(text="Added to page 1/{nb}", link="https://example.com")
        recorder.image(HERE / "image/png_images/ba2b2b6e72ca0e4683bb640e2d5572f8.png")
    assert_pdf_equal(pdf, init_two_pages(), tmp_path)


def test_page_deepcopy_is_independent():
    pdf = init_pdf()
    pdf.cell(text="Hello", link="https://py-pdf.github.io/fpdf2/")
    page = pdf.pages[1]
    page_copy = deepcopy(page)
    for name in PDFPage.__slots__:
        assert type(getattr(page_copy, name)) is type(getattr(page, name)), name
    assert page_copy.contents == page.contents
    assert page_copy.dimensions() == page.dimensions()
    page_copy.contents += b"more"
    page_copy.annots[0].contents = "changed"
    page_copy.annots.append("more")
    assert not page.contents.endswith(b"more")
    assert page.annots[0].contents != "changed"
    assert len(page.annots) == 1


def test_unbreakable_replays_table_after_page_break(tmp_path):
    def render_table(pdf):
        with pdf.table(text_align="CENTER") as table:
            table.row(("Heading 1", "Heading 2"))
            table.row(("Cell 1", "Cell 2"))

    pdf = init_pdf()
    pdf.set_y(pdf.page_break_trigger - 5)
    with pdf.unbreakable() as recorder:
        render_table(recorder)

    assert recorder.page_break_triggered
    assert pdf.pages_count == 2

    expected = init_pdf()
    expected.set_y(expected.page_break_trigger - 5)
    expected.add_page()
    render_table(expected)
    assert_pdf_equal(pdf, expected, tmp_path)


def test_unbreakable_replays_write_html_after_page_break(tmp_path):
    html = "<h1>Title</h1><p>Some <b>bold</b> text</p><ul><li>item</li></ul>"

    pdf = init_pdf()
    pdf.set_y(pdf.page_break_trigger - 5)
    with pdf.unbreakable() as recorder:
        recorder.write_html(html)

    assert recorder.page_break_triggered
    assert pdf.pages_count == 2

    expected = init_pdf()
    expected.set_y(expected.page_break_trigger - 5)
    expected.add_page()
    expected.write_html(html)
    assert_pdf_equal(pdf, expected, tmp_path)


def test_recorder_with_ttf_font(tmp_path):
    pdf = init_pdf()
    pdf.add_font(fname=str(HERE / "fonts" / "Roboto-Regular.ttf"))
    pdf.set_font("Roboto-Regular", size=64)
    pdf.add_page()
    pdf.cell(text="Hello!", align="C")
    recorder = FPDFRecorder(pdf)
    expected = recorder.output()  # close the document as a side-effect
    recorder.rewind()  # in order to un-close the document
    recorder.add_page()
    recorder.cell(w=recorder.epw, h=10, text="Hello again!", align="C")
    recorder.rewind()
    assert_pdf_equal(recorder, expected, tmp_path)


class _CustomContextManager:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return None


def _make_generator():
    return (x for x in ())


@contextlib.contextmanager
def _sample_context_manager():
    yield


@pytest.mark.parametrize(
    "cm_callable",
    [
        _make_generator,
        _sample_context_manager,
        _CustomContextManager,
    ],
    ids=["generator", "generator_context_manager", "custom_context_manager"],
)
def test_recorder_replay_warns_on_context_manager(cm_callable):
    pdf = init_pdf()
    recorder = FPDFRecorder(pdf)
    setattr(pdf, "trigger_cm", cm_callable)
    recorder.trigger_cm()
    with pytest.warns(
        UserWarning,
        match=r"Detected usage of a context manager inside an unbreakable\(\) section",
    ):
        recorder.replay()


def test_unbreakable_in_the_bottom_margin_of_footer(tmp_path):
    class UnbreakableFooter(FPDF):
        def footer(self):
            self.set_y(-15)
            with self.unbreakable() as recorder:
                recorder.cell(text="Footer")

    class PlainFooter(FPDF):
        def footer(self):
            self.set_y(-15)
            self.cell(text="Footer")

    documents = []
    for pdf in (UnbreakableFooter(), PlainFooter()):
        pdf.creation_date = EPOCH
        pdf.set_font("helvetica", size=12)
        pdf.add_page()
        documents.append(pdf)
    assert_pdf_equal(documents[0], documents[1], tmp_path)
