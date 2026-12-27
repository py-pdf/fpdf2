from os import devnull
import sys
from pathlib import Path

import pytest

from fpdf import FPDF
from fpdf.enums import FontDescriptorFlags
from fontTools.ttLib import TTCollection, TTFont, woff2
from fontTools.ttLib.tables.DefaultTable import DefaultTable
from test.conftest import LOREM_IPSUM, assert_pdf_equal, assert_same_file

HERE = Path(__file__).resolve().parent


def test_add_font_non_existing_file():
    pdf = FPDF()
    with pytest.raises(FileNotFoundError) as error:
        pdf.add_font(fname="non-existing-file.ttf")
    assert str(error.value) == "TTF Font file not found: non-existing-file.ttf"


def test_add_font_pkl():
    pdf = FPDF()
    with pytest.raises(ValueError) as error:
        pdf.add_font(fname="non-existing-file.pkl")
    assert str(error.value) == (
        "Unsupported font file extension: .pkl. add_font() used to accept .pkl file as input, "
        "but for security reasons this feature is deprecated since v2.5.1 and has been removed in v2.5.3."
    )


def test_deprecation_warning_for_FPDF_CACHE_DIR_and_FPDF_CACHE_MODE():
    # pylint: disable=import-outside-toplevel,pointless-statement,reimported
    from fpdf import fpdf

    with pytest.warns(DeprecationWarning) as record:
        fpdf.FPDF_CACHE_DIR
    assert len(record) == 1
    assert_same_file(record[0].filename, __file__)

    with pytest.warns(DeprecationWarning) as record:
        fpdf.FPDF_CACHE_DIR = "/tmp"
    assert len(record) == 1
    assert_same_file(record[0].filename, __file__)

    with pytest.warns(DeprecationWarning) as record:
        fpdf.FPDF_CACHE_MODE
    assert len(record) == 1
    assert_same_file(record[0].filename, __file__)

    with pytest.warns(DeprecationWarning) as record:
        fpdf.FPDF_CACHE_MODE = 1
    assert len(record) == 1
    assert_same_file(record[0].filename, __file__)

    fpdf.SOME = 1
    assert fpdf.SOME == 1

    import fpdf

    with pytest.warns(DeprecationWarning) as record:
        fpdf.FPDF_CACHE_DIR
    assert len(record) == 1
    assert_same_file(record[0].filename, __file__)

    with pytest.warns(DeprecationWarning) as record:
        fpdf.FPDF_CACHE_DIR = "/tmp"
    assert len(record) == 1
    assert_same_file(record[0].filename, __file__)

    with pytest.warns(DeprecationWarning) as record:
        fpdf.FPDF_CACHE_MODE
    assert len(record) == 1
    assert_same_file(record[0].filename, __file__)

    with pytest.warns(DeprecationWarning) as record:
        fpdf.FPDF_CACHE_MODE = 1
    assert len(record) == 1
    assert_same_file(record[0].filename, __file__)

    fpdf.SOME = 1
    assert fpdf.SOME == 1


def test_add_font_with_str_fname_ok(tmp_path):
    font_file_path = str(HERE / "Roboto-Regular.ttf")
    for font_cache_dir in (True, str(tmp_path), None):
        with pytest.warns(DeprecationWarning) as record:
            pdf = FPDF(font_cache_dir=font_cache_dir)
            pdf.add_font(fname=font_file_path)
            pdf.set_font("Roboto-Regular", size=64)
            pdf.add_page()
            pdf.cell(text="Hello World!")
            assert_pdf_equal(pdf, HERE / "add_font_unicode.pdf", tmp_path)

        for r in record:
            if r.category == DeprecationWarning:
                assert_same_file(r.filename, __file__)


def test_add_core_fonts():
    font_file_path = HERE / "Roboto-Regular.ttf"
    pdf = FPDF()
    pdf.add_page()

    with pytest.warns(UserWarning) as record:  # "already added".
        pdf.add_font("Helvetica", fname=font_file_path)
        pdf.add_font("Helvetica", style="B", fname=font_file_path)
        pdf.add_font("helvetica", style="IB", fname=font_file_path)
        pdf.add_font("times", style="", fname=font_file_path)
        pdf.add_font("courier", fname=font_file_path)
        assert not pdf.fonts  # No fonts added, as all of them are core fonts

    for r in record:
        assert_same_file(r.filename, __file__)


def test_render_en_dash(tmp_path):  # issue-166
    pdf = FPDF()
    pdf.add_font(fname=HERE / "Roboto-Regular.ttf")
    pdf.set_font("Roboto-Regular", size=120)
    pdf.add_page()
    pdf.cell(w=pdf.epw, text="–")  # U+2013
    assert_pdf_equal(pdf, HERE / "render_en_dash.pdf", tmp_path)


def test_add_font_otf(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("Quicksand", style="", fname=HERE / "Quicksand-Regular.otf")
    pdf.add_font("Quicksand", style="B", fname=HERE / "Quicksand-Bold.otf")
    pdf.add_font("Quicksand", style="I", fname=HERE / "Quicksand-Italic.otf")
    pdf.set_font("Quicksand", size=32)
    text = (
        "Lorem ipsum dolor, **consectetur adipiscing** elit,"
        " eiusmod __tempor incididunt__ ut labore et dolore --magna aliqua--."
    )
    pdf.multi_cell(w=pdf.epw, text=text, markdown=True)
    pdf.ln()
    pdf.multi_cell(w=pdf.epw, text=text, markdown=True, align="L")
    assert_pdf_equal(pdf, HERE / "fonts_otf.pdf", tmp_path)


def test_add_font_uppercase():
    pdf = FPDF()
    pdf.add_font(fname=HERE / "Roboto-BoldItalic.TTF")
    assert pdf.fonts is not None and len(pdf.fonts) != 0  # fonts add successful


def test_add_font_repeated_style_letters():
    "A style letter given twice is the same style, as in set_font()."
    pdf = FPDF()
    pdf.add_font("DejaVu", style="BB", fname=HERE / "DejaVuSans-Bold.ttf")
    pdf.add_page()
    pdf.set_font("DejaVu", style="B")
    assert pdf.font_family == "dejavu"
    assert pdf.font_style == "B"


def test_add_font_missing_notdef_glyph(caplog):
    pdf = FPDF()
    pdf.add_font(family="Roboto", fname=HERE / "Roboto-Regular-without-notdef.ttf")
    assert pdf.fonts is not None and len(pdf.fonts) != 0  # fonts add successful
    assert (
        "TrueType Font 'roboto' is missing the '.notdef' glyph. "
        "Fallback glyph will be provided."
    ) in caplog.text


def test_add_font_with_apple_bitmap_tables(tmp_path):
    # Like the Geneva.ttf of macOS, whose 'bloc' table fontTools cannot read:
    # bitmap glyphs are not used in a PDF, so they are dropped like EBLC and EBDT
    font = TTFont(HERE / "DejaVuSans.ttf")
    for tag in ("bloc", "bdat"):
        font[tag] = DefaultTable(tag)
        font[tag].data = b"\x00\x02\x00\x00\x00\x00\x00\x01" + b"\xff" * 8
    font.save(tmp_path / "DejaVuSans-bitmaps.ttf")
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="DejaVu", fname=tmp_path / "DejaVuSans-bitmaps.ttf")
    pdf.set_font("DejaVu", size=12)
    pdf.cell(text="Hello world")
    pdf.output()


@pytest.mark.parametrize(
    "fname, mac_style, bold",
    [("DejaVuSans.ttf", 0, False), ("DejaVuSans-Bold.ttf", 1, True)],
)
def test_add_font_without_os2_table(tmp_path, fname, mac_style, bold):
    # The OS/2 table is optional in Apple fonts, such as the Courier.ttc of macOS
    font = TTFont(HERE / fname)
    del font["OS/2"]
    font["head"].macStyle = mac_style
    font.save(tmp_path / fname)
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="DejaVu", fname=tmp_path / fname)
    pdf.set_font("DejaVu", "S", 12)
    pdf.cell(text="struck out")
    pdf.output()
    font = pdf.fonts["dejavu"]
    assert (font.sp, font.ss) == (250, 50)  # as for the core fonts
    assert bool(font.desc.flags & FontDescriptorFlags.FORCE_BOLD) == bold


@pytest.mark.parametrize("bitmap_only", [True, False])
def test_add_font_without_head_table(tmp_path, bitmap_only):
    # Like the NISC18030.ttf of macOS, which has a 'bhed' table instead, and only
    # bitmap glyphs
    font = TTFont(HERE / "DejaVuSans.ttf")
    if bitmap_only:
        font["bhed"] = DefaultTable("bhed")
        font["bhed"].data = font.reader["head"]
    del font["head"]
    font.save(tmp_path / "DejaVuSans-no-head.ttf")
    pdf = FPDF()
    kind = " bitmap-only font" if bitmap_only else ""
    with pytest.raises(NotImplementedError) as error:
        pdf.add_font(family="DejaVu", fname=tmp_path / "DejaVuSans-no-head.ttf")
    assert str(error.value) == (
        f"Font not supported. The{kind} {tmp_path / 'DejaVuSans-no-head.ttf'} "
        "has no 'head' table."
    )


def test_font_missing_glyphs(caplog):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="Roboto", fname=HERE / "Roboto-Regular.ttf")
    pdf.set_font("Roboto")
    pdf.cell(text="Test 𝕥𝕖𝕤𝕥 🆃🅴🆂🆃 😲")
    pdf.output(devnull)
    assert (
        "Roboto is missing the following glyphs: "
        "'𝕥' (\\U0001d565), '𝕖' (\\U0001d556), '𝕤' (\\U0001d564), "
        "'🆃' (\\U0001f183), '🅴' (\\U0001f174), '🆂' (\\U0001f182), '😲' (\\U0001f632)"
        in caplog.text
    )


@pytest.mark.parametrize("char_spacing", (0, 3))
@pytest.mark.parametrize("text_shaping", (False, True))
@pytest.mark.parametrize("missing", ("\t", "\u4e2d"))
def test_missing_glyphs_have_no_width(missing, text_shaping, char_spacing):
    # Roboto has none of those characters: they are not rendered,
    # so they must not shift the text that is
    def render(text):
        pdf = FPDF()
        pdf.add_font(fname=HERE / "Roboto-Regular.ttf")
        pdf.set_font("Roboto-Regular", size=20)
        pdf.set_text_shaping(text_shaping)
        pdf.set_char_spacing(char_spacing)
        pdf.add_page()
        pdf.cell(w=100, text=text, align="R")
        return pdf.get_string_width(text), pdf.pages[1].contents

    assert render(f"12{missing}50") == render("1250")


@pytest.mark.parametrize("text_shaping", (False, True))
@pytest.mark.parametrize("text", ("\u4e2d", "\t\u4e2d"))
def test_cell_with_only_missing_glyphs_and_char_spacing(text, text_shaping):
    pdf = FPDF()
    pdf.add_font(fname=HERE / "Roboto-Regular.ttf")
    pdf.set_font("Roboto-Regular", size=20)
    pdf.set_text_shaping(text_shaping)
    pdf.set_char_spacing(3)
    pdf.add_page()
    pdf.cell(text=text)
    # The cell is as wide as its margins, not narrower
    assert pdf.x == pytest.approx(pdf.l_margin + 2 * pdf.c_margin)


def test_missing_narrow_no_break_space_right_aligned():
    # In French, this space separates the thousands: "1 250,00"
    def render(text):
        pdf = FPDF()
        pdf.add_font(fname=HERE / "Roboto-Regular.ttf")
        pdf.set_font("Roboto-Regular", size=20)
        pdf.add_page()
        pdf.cell(w=100, text=text, align="R")
        return pdf.pages[1].contents

    assert render("1\u202f250,00") == render("1250,00")


def test_font_with_more_than_10_missing_glyphs(caplog):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="Roboto", fname=HERE / "Roboto-Regular.ttf")
    pdf.set_font("Roboto")
    pdf.cell(
        text="Ogham space mark: '\U00001680' - Ideographic space: '\U00003000' - 𝒯ℰ𝒮𝒯 ⓉⒺⓈⓉ 𝕥𝕖𝕤𝕥 🆃🅴🆂🆃 🇹🇪🇸🇹"
    )
    pdf.output(devnull)
    assert (
        "Roboto is missing the following glyphs: "
        "' ' (\\u1680), '　' (\\u3000), "
        "'𝒯' (\\U0001d4af), 'ℰ' (\\u2130), '𝒮' (\\U0001d4ae), "
        "'Ⓣ' (\\u24c9), 'Ⓔ' (\\u24ba), 'Ⓢ' (\\u24c8), "
        "'𝕥' (\\U0001d565), '𝕖' (\\U0001d556), ... (and 7 others)" in caplog.text
    )


def test_add_font_woff(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("Noto", style="", fname=HERE / "noto-sans-v42-latin-regular.woff")
    pdf.set_font("Noto", size=32)
    pdf.multi_cell(w=pdf.epw, text=LOREM_IPSUM)
    assert_pdf_equal(pdf, HERE / "font_woff.pdf", tmp_path)


def test_add_font_woff_shaping(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("Noto", style="", fname=HERE / "noto-sans-v42-latin-regular.woff")
    pdf.set_font("Noto", size=32)
    pdf.set_text_shaping(True)
    pdf.multi_cell(w=pdf.epw, text=LOREM_IPSUM)
    assert_pdf_equal(pdf, HERE / "font_woff_hb.pdf", tmp_path)


def test_add_font_woff2(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("Noto", style="", fname=HERE / "noto-sans-v42-latin-regular.woff2")
    pdf.set_font("Noto", size=32)
    pdf.multi_cell(w=pdf.epw, text=LOREM_IPSUM)
    assert_pdf_equal(pdf, HERE / "font_woff2.pdf", tmp_path)


def test_add_font_woff2_shaping(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("Noto", style="", fname=HERE / "noto-sans-v42-latin-regular.woff2")
    pdf.set_font("Noto", size=32)
    pdf.set_text_shaping(True)
    pdf.multi_cell(w=pdf.epw, text=LOREM_IPSUM)
    assert_pdf_equal(pdf, HERE / "font_woff2_hb.pdf", tmp_path)


def test_add_font_woff2_without_brotli(monkeypatch):
    monkeypatch.setattr(woff2, "haveBrotli", False, raising=True)

    pdf = FPDF()
    with pytest.raises(
        RuntimeError,
        match=r"^Could not open WOFF2 font\. WOFF2 support requires an external Brotli",
    ):
        pdf.add_font("Noto", style="", fname=HERE / "noto-sans-v42-latin-regular.woff2")


def test_add_font_collection_all_faces(tmp_path):
    """
    This test will render all faces in the NotoSansCJK font collection.
    This font has multiple faces for the same glyphs, with regional variations
    for Chinese, Japanese, and Korean.
    The output PDF will show the glyphs with those slight regional variations.
    """
    COLLECTION_FONT = HERE / "noto-cjk-subset.ttc"
    COLLECTION_TEXT_ALL_FACES = "\u7e9b\u88ef\u8b56\u8c41\u904d\u98ef"
    pdf = FPDF()
    pdf.add_page()
    collection = TTCollection(str(COLLECTION_FONT))
    face_count = len(collection.fonts)
    for face_number in range(face_count):
        family = f"NotoCJKFace{face_number}"
        pdf.add_font(
            family=family,
            style="",
            fname=COLLECTION_FONT,
            collection_font_number=face_number,
        )
        pdf.set_font("helvetica", size=12)
        pdf.cell(text=f"Face {face_number}: ")
        pdf.set_font(family, size=12)
        pdf.cell(text=COLLECTION_TEXT_ALL_FACES)
        pdf.ln()
    assert_pdf_equal(pdf, HERE / "collection_all_faces.pdf", tmp_path)


def test_add_font_collection_shaping(tmp_path):
    COLLECTION_FONT = HERE / "noto-cjk-subset.ttc"
    COLLECTION_TEXT_ALL_FACES = "\u7e9b\u88ef\u8b56\u8c41\u904d\u98ef"
    pdf = FPDF()
    pdf.add_page()
    pdf.set_text_shaping(True)
    collection = TTCollection(str(COLLECTION_FONT))
    face_count = len(collection.fonts)
    for face_number in range(face_count):
        family = f"NotoCJKFace{face_number}"
        pdf.add_font(
            family=family,
            style="",
            fname=COLLECTION_FONT,
            collection_font_number=face_number,
        )
        pdf.set_font("helvetica", size=12)
        pdf.cell(text=f"Face {face_number}: ")
        pdf.set_font(family, size=12)
        pdf.cell(text=COLLECTION_TEXT_ALL_FACES)
        pdf.ln()
    assert_pdf_equal(pdf, HERE / "collection_all_faces_shaping.pdf", tmp_path)


SYMBOL_FONT_PATH = Path(r"c:\Windows\Fonts\symbol.ttf")


@pytest.mark.skipif(
    sys.platform not in ("cygwin", "win32"), reason="Windows-only symbol font test"
)
@pytest.mark.skipif(not SYMBOL_FONT_PATH.exists(), reason="symbol.ttf not available")
def test_add_font_symbol(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("MSSymbol", style="", fname=SYMBOL_FONT_PATH)
    pdf.set_font("MSSymbol", size=32)
    pdf.set_text_shaping(True)
    pdf.multi_cell(
        w=pdf.epw,
        text="ABCDEFGHIJKLMNOPQRSTUVWXYZ\nabcdefghijklmnopqrstuvwxyz\n0123456789 !\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~",
    )
    assert_pdf_equal(pdf, HERE / "symbol.pdf", tmp_path)


@pytest.mark.skipif(
    sys.platform not in ("cygwin", "win32"), reason="Windows-only symbol font test"
)
@pytest.mark.skipif(not SYMBOL_FONT_PATH.exists(), reason="symbol.ttf not available")
def test_add_font_symbol_shaping(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("MSSymbol", style="", fname=SYMBOL_FONT_PATH)
    pdf.set_font("MSSymbol", size=32)
    pdf.set_text_shaping(True)
    pdf.multi_cell(
        w=pdf.epw,
        text="ABCDEFGHIJKLMNOPQRSTUVWXYZ\nabcdefghijklmnopqrstuvwxyz\n0123456789 !\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~",
    )
    assert_pdf_equal(pdf, HERE / "symbol_shaping.pdf", tmp_path)
