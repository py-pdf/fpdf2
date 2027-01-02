import re
from io import BytesIO
from pathlib import Path
from unicodedata import normalize

import pytest
from pypdf import PdfReader

from fpdf import FPDF
from fpdf.enums import MethodReturnValue
from fpdf.line_break import CurrentLine
from fpdf.unicode_script import get_unicode_script, UnicodeScript
from test.conftest import assert_pdf_equal

HERE = Path(__file__).resolve().parent
FONTS_DIR = HERE.parent / "fonts"


def test_indi_text(tmp_path):  # issue #365
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="Mangal", fname=HERE / "Mangal 400.ttf")
    pdf.set_font("Mangal", size=40)
    pdf.set_text_shaping(False)
    pdf.cell(text="इण्टरनेट पर हिन्दी के साधन", new_x="LEFT", new_y="NEXT")
    pdf.ln()
    pdf.set_text_shaping(True)
    pdf.cell(text="इण्टरनेट पर हिन्दी के साधन", new_x="LEFT", new_y="NEXT")

    assert_pdf_equal(pdf, HERE / "shaping_hindi.pdf", tmp_path)


def test_mixed_text_shaping(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.r_margin = 100
    pdf.add_font(
        family="KFGQPC", fname=HERE / "KFGQPC Uthmanic Script HAFS Regular.otf"
    )
    pdf.set_font("KFGQPC", size=36)
    pdf.set_text_shaping(True)
    pdf.write(text="مثال على اللغة العربية. محاذاة لليمين.")
    pdf.add_font(family="Mangal", fname=HERE / "Mangal 400.ttf")
    pdf.set_font("Mangal", size=40)
    # With preceding whitespace
    pdf.write(text=" इण्टरनेट पर हिन्दी के साधन")

    assert_pdf_equal(pdf, HERE / "text_mixed_text_shaping.pdf", tmp_path)


def test_text_replacement(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="FiraCode", fname=HERE / "FiraCode-Regular.ttf")
    pdf.set_font("FiraCode", size=40)
    pdf.set_text_shaping(False)
    pdf.cell(text="http://www 3 >= 2 != 1", new_x="LEFT", new_y="NEXT")
    pdf.ln()
    pdf.set_text_shaping(True)
    pdf.cell(text="http://www 3 >= 2 != 1", new_x="LEFT", new_y="NEXT")

    assert_pdf_equal(pdf, HERE / "text_replacement.pdf", tmp_path)


def test_kerning(tmp_path):  # issue #812
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="Dumbledor3Thin", fname=HERE / "Dumbledor3Thin.ttf")
    pdf.set_font("Dumbledor3Thin", size=40)
    pdf.set_text_shaping(False)
    pdf.cell(text="Ты То Тф Та Тт Ти", new_x="LEFT", new_y="NEXT")
    pdf.ln()
    pdf.set_text_shaping(True)
    pdf.cell(text="Ты То Тф Та Тт Ти", new_x="LEFT", new_y="NEXT")

    assert_pdf_equal(pdf, HERE / "kerning.pdf", tmp_path)


def test_hebrew_diacritics(tmp_path):  # issue #549
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="SBL_Hbrw", fname=HERE / "SBL_Hbrw.ttf")
    pdf.set_font("SBL_Hbrw", size=40)
    pdf.set_text_shaping(False)
    pdf.cell(text="בּ", new_x="LEFT", new_y="NEXT")
    pdf.ln()
    pdf.set_text_shaping(True)
    pdf.cell(text="בּ", new_x="LEFT", new_y="NEXT")

    assert_pdf_equal(pdf, HERE / "hebrew_diacritics.pdf", tmp_path)


def test_ligatures(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="ViaodaLibre", fname=HERE / "ViaodaLibre-Regular.ttf")
    pdf.set_font("ViaodaLibre", size=40)
    pdf.set_text_shaping(False)
    pdf.cell(text="final soft stuff", new_x="LEFT", new_y="NEXT")
    pdf.ln()
    pdf.set_text_shaping(True)
    pdf.cell(text="final soft stuff", new_x="LEFT", new_y="NEXT")

    assert_pdf_equal(pdf, HERE / "ligatures.pdf", tmp_path)


def test_arabic_right_to_left(tmp_path):  # issue #549
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(
        family="KFGQPC", fname=HERE / "KFGQPC Uthmanic Script HAFS Regular.otf"
    )
    pdf.set_font("KFGQPC", size=36)
    pdf.set_text_shaping(False)
    pdf.cell(text="مثال على اللغة العربية. محاذاة لليمين.", new_x="LEFT", new_y="NEXT")
    pdf.ln(36)
    pdf.set_text_shaping(True)
    pdf.cell(text="مثال على اللغة العربية. محاذاة لليمين.", new_x="LEFT", new_y="NEXT")

    assert_pdf_equal(pdf, HERE / "arabic.pdf", tmp_path)


def test_combining_marks_are_shaped_with_their_base_letter(tmp_path):
    # Arabic harakat and Latin combining accents belong to the Unicode script
    # "Inherited": they must stay in the shaping run of the letter they follow,
    # so that Arabic letters keep joining and the marks are positioned on them.
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="NotoNaskhArabic", fname=HERE / "NotoNaskhArabic-Regular.ttf")
    pdf.add_font(family="NotoSans", fname=FONTS_DIR / "NotoSans-Regular.ttf")
    pdf.set_text_shaping(True)
    pdf.set_font("NotoNaskhArabic", size=24)
    pdf.cell(text="بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("NotoSans", size=24)
    pdf.cell(text="Café mañana å", new_x="LMARGIN", new_y="NEXT")
    assert_pdf_equal(pdf, HERE / "combining_marks.pdf", tmp_path)


def test_multi_cell_markdown_with_shaping(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("Roboto", "", FONTS_DIR / "Roboto-Regular.ttf")
    pdf.add_font("Roboto", "B", FONTS_DIR / "Roboto-Bold.ttf")
    pdf.add_font("Roboto", "I", FONTS_DIR / "Roboto-Italic.ttf")
    pdf.set_font("Roboto", size=32)
    pdf.set_text_shaping(True)
    text = (  # Some text where styling occur over line breaks:
        "Lorem ipsum dolor, **consectetur adipiscing** elit,"
        " eiusmod __tempor incididunt__ ut labore et dolore --magna aliqua--."
    )
    pdf.multi_cell(
        w=pdf.epw, text=text, markdown=True
    )  # This is tricky to get working well
    pdf.ln()
    pdf.multi_cell(w=pdf.epw, text=text, markdown=True, align="L")
    assert_pdf_equal(pdf, HERE / "multi_cell_markdown_with_styling.pdf", tmp_path)


def test_features(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="ViaodaLibre", fname=HERE / "ViaodaLibre-Regular.ttf")
    pdf.set_font("ViaodaLibre", size=40)
    pdf.set_text_shaping(use_shaping_engine=True)
    pdf.cell(text="final soft stuff", new_x="LEFT", new_y="NEXT")
    pdf.ln()
    pdf.set_text_shaping(use_shaping_engine=True, features={"liga": False})
    pdf.cell(text="final soft stuff", new_x="LEFT", new_y="NEXT")
    pdf.ln()
    pdf.set_text_shaping(use_shaping_engine=True, features={"kern": False})
    pdf.cell(text="final soft stuff", new_x="LEFT", new_y="NEXT")
    pdf.ln()
    pdf.set_text_shaping(
        use_shaping_engine=True, direction="rtl", script="Latn", language="en-us"
    )
    pdf.cell(text="final soft stuff", new_x="LEFT", new_y="NEXT")
    pdf.ln()

    assert_pdf_equal(pdf, HERE / "features.pdf", tmp_path)


def test_text_with_parentheses(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="SBL_Hbrw", fname=HERE / "SBL_Hbrw.ttf")
    pdf.set_font("SBL_Hbrw", size=30)
    pdf.set_text_shaping(True)
    pdf.cell(text="אנגלית (באנגלית: English) ה", new_x="LEFT", new_y="NEXT")
    pdf.ln()
    pdf.cell(text="אנגלית (באנגלית: English) ", new_y="NEXT")
    assert_pdf_equal(pdf, HERE / "text_with_parentheses.pdf", tmp_path)


def test_text_shaping_and_offset_rendering(tmp_path):  # issue #1075
    pdf = FPDF()
    pdf.add_font("Garuda", fname=FONTS_DIR / "Garuda.ttf")
    pdf.set_font("Garuda", size=16)
    pdf.set_text_shaping(True)
    pdf.add_page()
    line_height, col_width = pdf.font_size * 2, pdf.epw / 4
    for i in range(2):
        with pdf.offset_rendering():
            pdf.cell(col_width, line_height, f"Cell ({i})")
        pdf.cell(col_width, line_height, f"Cell ({i})")
    assert_pdf_equal(pdf, HERE / "text_shaping_and_offset_rendering.pdf", tmp_path)


def test_multi_cell_uses_soft_hyphen_with_text_shaping():
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("Roboto", "", FONTS_DIR / "Roboto-Regular.ttf")
    pdf.set_font("Roboto", size=12)
    pdf.set_text_shaping(
        use_shaping_engine=True,
        direction="ltr",
        script="latn",
        language="eng",
    )

    lines = pdf.multi_cell(
        w=50,
        text="This is an in\u00adter\u00adna\u00adtion\u00adal\u00adiza\u00adtion example.",
        dry_run=True,
        output=MethodReturnValue.LINES,
    )

    assert lines == [
        "This is an international-",
        "ization example.",
    ]


def test_multi_cell_keeps_shaped_words_that_fit():
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("DejaVuSans", fname=FONTS_DIR / "DejaVuSans.ttf")
    pdf.set_font("DejaVuSans", size=16)
    pdf.set_text_shaping(True)

    def lines(text, width):
        return pdf.multi_cell(
            w=width + 2 * pdf.c_margin,
            text=text,
            dry_run=True,
            output=MethodReturnValue.LINES,
        )

    width_of = pdf.get_string_width
    # Arabic letters are narrower joined than alone
    assert lines("مستشفى", width_of("مستشفى")) == ["مستشفى"]
    # Here even the first two letters without the third are wider than the whole word
    assert lines("لنا", width_of("لنا")) == ["لنا"]
    # A word that does not fit is still split, after the last letter that fits
    assert lines("مستشفى", width_of("مستش")) == ["مستش", "فى"]
    # The last letter is wider joined than alone, and does not fit with its mark
    assert lines("هُمْ", width_of("هُمْ") - 0.1) == ["هُ", "مْ"]
    # With character spacing, marks take room: this letter would fit without its mark
    pdf.set_char_spacing(1)
    assert lines("قلمٌ", width_of("قلمٌ") - 0.5) == ["قل", "مٌ"]


@pytest.mark.parametrize("wrapmode", ("WORD", "CHAR"))
def test_multi_cell_splits_shaped_words_where_they_fit(wrapmode):  # issue #2526
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("DejaVuSans", fname=FONTS_DIR / "DejaVuSans.ttf")
    pdf.set_font("DejaVuSans", size=16)
    pdf.set_text_shaping(True)

    def lines(text, width):
        return pdf.multi_cell(
            w=width + 2 * pdf.c_margin,
            text=text,
            dry_run=True,
            output=MethodReturnValue.LINES,
            wrapmode=wrapmode,
        )

    width_of = pdf.get_string_width
    fatha = "\u064e"
    # The first 20 characters after the lam fit, but not with the last letter. Without
    # the first alef, the line would be too wide: noon is wider at the end of a word.
    first_line = "لن" + fatha * 18 + "ا"
    assert width_of("لن") > width_of(first_line)
    assert lines(first_line + "ا", width_of(first_line)) == [first_line, "ا"]
    # The same when the first letter of the line only fits with the next ones
    first_line = "ن" + fatha * 18 + "ا"
    assert width_of("ن") > width_of(first_line)
    assert lines(first_line + "ا", width_of(first_line)) == [first_line, "ا"]
    # The 20th character would fit without its mark, but is not separated from it
    pdf.set_char_spacing(1)
    first_line = "لن" + fatha * 17 + "ا"
    last_line = "ب" + fatha
    width = width_of(first_line + last_line) - 0.5
    assert lines(first_line + last_line, width) == [first_line, last_line]
    # The same for a letter with more than 20 characters, of which the first 20 fit
    first_line, last_line = "ااا", "ب" + fatha * 20
    width = width_of(first_line + last_line) - 0.5
    assert lines(first_line + last_line, width) == [first_line, last_line]


@pytest.mark.parametrize("wrapmode", ("WORD", "CHAR"))
def test_multi_cell_splits_marks_wider_than_a_line(wrapmode, monkeypatch):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("DejaVuSans", fname=FONTS_DIR / "DejaVuSans.ttf")
    pdf.set_font("DejaVuSans", size=16)
    pdf.set_text_shaping(True)
    pdf.set_char_spacing(1)

    def lines(text, width):
        return pdf.multi_cell(
            w=width + 2 * pdf.c_margin,
            text=text,
            dry_run=True,
            output=MethodReturnValue.LINES,
            wrapmode=wrapmode,
        )

    width_of = pdf.get_string_width
    fatha = "\u064e"
    start, letter = "ااا", "ب" + fatha * 200
    # A letter stays with its marks if they fit on a new line
    assert lines(start + letter, width_of(letter)) == [start, letter]
    # If not, the lines are filled with as many of them as they have room for
    width = width_of(letter[:100])
    result = lines(start + letter, width)
    assert result[:2] == [start, letter[:100]]
    assert "".join(result) == start + letter
    assert len(result) == 3
    # A last line with a single mark has no width, but the mark is not lost
    assert lines(letter, width_of(letter[:-1])) == [letter[:-1], fatha]
    # The marks that remain are not measured again for every line
    measured = []
    width_with = CurrentLine.width_with

    def count_characters(self, fragment, characters):
        measured.append(len(characters))
        return width_with(self, fragment, characters)

    monkeypatch.setattr(CurrentLine, "width_with", count_characters)
    text = "ب" + fatha * 5000
    assert "".join(lines(text, width_of(letter[:24]))) == text
    assert sum(measured) < 20 * len(text)


def test_multilingual_string(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="KhmerOS", fname=HERE / "KhmerOS.ttf")
    pdf.set_font("KhmerOS", size=30)
    pdf.set_text_shaping(True)
    pdf.cell(text="Khmer: សួស្តី ពិភពលោក")
    assert_pdf_equal(pdf, HERE / "multilingual_string.pdf", tmp_path)


@pytest.mark.parametrize(
    "font_name, text, expected",
    [
        # A vowel sign drawn before or after its consonant:
        ("Mangal 400.ttf", "हिन्दी", ["हि", "दी"]),
        ("KhmerOS.ttf", "ខ្មែរ", ["ខ្មែ"]),
        # A mark between the letters of a ligature, that holds the text:
        ("../fonts/DejaVuSans.ttf", "لَا", [""]),
        # Each mark is in the glyph of its letter, or is a glyph of its own:
        ("SBL_Hbrw.ttf", "שָׁלוֹם", []),
        # One glyph per character:
        ("NotoNaskhArabic-Regular.ttf", "مَرْحَبًا", []),
    ],
)
def test_characters_drawn_with_several_glyphs(font_name, text, expected):  # issue #2270
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="font", fname=HERE / font_name)
    pdf.set_font("font", size=30)
    pdf.set_text_shaping(True)
    pdf.cell(text=text)

    contents = pdf.pages[1].contents.decode("latin-1")
    actual_texts = re.findall(r"/Span <</ActualText <FEFF(\w*)>>> BDC", contents)
    assert [bytes.fromhex(t).decode("utf-16-be") for t in actual_texts] == expected
    assert contents.count("BDC") == contents.count("EMC") == len(expected)
    assert pdf.pdf_version == ("1.5" if expected else "1.3")


@pytest.mark.parametrize(
    "font_path, text, expected",
    [
        # The letter is combined with its dagesh or shin dot, but not with its vowel:
        (HERE / "SBL_Hbrw.ttf", "בְּ", ["ְ", "בּ"]),
        (HERE / "SBL_Hbrw.ttf", "שַּׁ", ["ַ", "שּׁ"]),
        # The marks are reordered, and none is combined with the letter:
        (FONTS_DIR / "DejaVuSans.ttf", "בְּ", ["ְ", "ּ", "ב"]),
        (FONTS_DIR / "Roboto-Regular.ttf", "n\u0300\u0323", ["n", "\u0323", "\u0300"]),
        # The font has no glyph for the last mark, and .notdef is not rendered:
        (FONTS_DIR / "Roboto-Regular.ttf", "đ\u0300\u0325", ["đ", "\u0300\u0325"]),
        # Keeping the mark would move it after the last letter of the ligature:
        (FONTS_DIR / "DejaVuSans.ttf", "لَا", ["", "لَا"]),
    ],
)
def test_marks_drawn_with_their_own_glyph_keep_their_character(
    font_path, text, expected
):
    pdf = FPDF()
    pdf.add_font(family="font", fname=font_path)
    pdf.set_font("font", size=30)

    glyphs = pdf.current_font.shape_text(text, 30, None)
    assert [glyph["text"] for glyph in glyphs] == expected


@pytest.mark.parametrize(
    "font_path", [HERE / "SBL_Hbrw.ttf", FONTS_DIR / "DejaVuSans.ttf"]
)
def test_extract_hebrew_text_with_vowel_points(font_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="font", fname=font_path)
    pdf.set_font("font", size=30)
    pdf.set_text_shaping(True)
    pdf.cell(text="בְּרֵאשִׁית")

    # pypdf does not read /ActualText, only the /ToUnicode table of the font
    page = PdfReader(BytesIO(pdf.output())).get_page(0)
    extracted_text = page.extract_text().strip()
    assert normalize("NFC", extracted_text) == normalize("NFC", "בְּרֵאשִׁית")


@pytest.mark.parametrize("shaping", [False, True])
def test_text_that_names_the_actual_text_key(shaping):
    pdf = FPDF()
    pdf.add_page()
    if shaping:
        pdf.add_font(family="font", fname=HERE / "ViaodaLibre-Regular.ttf")
        pdf.set_font("font", size=12)
        pdf.set_text_shaping(True)
    else:
        pdf.set_font("Helvetica", size=12)
    pdf.cell(text="The /ActualText key")

    assert pdf.pdf_version == "1.3"


def test_unicode_script_codes():
    char_list = (
        "\x03",
        "E",
        "Ͳ",
        "Ѧ",
        "Ւ",
        "ֲ",
        "\u0601",
        "܋",
        "ޔ",
        "ं",
        "ঀ",
        "ਁ",
        "ઁ",
        "ଁ",
        "ஂ",
        "ఀ",
        "ಀ",
        "ഁ",
        "ඁ",
        "พ",
        "ຂ",
        "ༀ",
        "ဦ",
        "Ⴔ",
        "ᆙ",
        "ለ",
        "Ꭴ",
        "᐀",
        "\u1680",
        "ᚲ",
        "ឨ",
        "᠀",
        "を",
        "ケ",
        "˫",
        "⺁",
        "ꀑ",
        "𐌒",
        "𐌿",
        "𐐱",
        "̬",
        "ᜃ",
        "ᜬ",
        "ᝈ",
        "ᝡ",
        "ᤌ",
        "ᥢ",
        "𐀁",
        "𐎝",
        "𐑷",
        "𐒒",
        "𐠂",
        "⣫",
        "ᨏ",
        "ϯ",
        "ᦐ",
        "Ⰺ",
        "ⵎ",
        "ꠀ",
        "𐎧",
        "𐨀",
        "ᬀ",
        "𒉑",
        "𐤀",
        "ꡪ",
        "߂",
        "ᮁ",
        "ᰙ",
        "᱘",
        "ꗵ",
        "ꢁ",
        "꤈",
        "ꤲ",
        "𐊌",
        "𐊧",
        "𐤯",
        "ꨤ",
        "ᩂ",
        "ꪑ",
        "𐬏",
        "𓆊",
        "ࠍ",
        "ꓧ",
        "ꛆ",
        "ꦁ",
        "ꫪ",
        "𐡄",
        "𐩶",
        "𐭂",
        "𐭦",
        "𐰞",
        "𑂁",
        "ᯣ",
        "𑀀",
        "ࡍ",
        "𑄂",
        "𐦪",
        "𐦈",
        "𖼴",
        "𑆁",
        "𑃝",
        "𑚛",
        "𐕘",
        "𖫝",
        "𛱨",
        "𐔑",
        "𑌁",
        "𖬫",
        "𑈇",
        "𐙤",
        "𑅙",
        "𐫀",
        "𞠒",
        "𑘑",
        "𖩍",
        "𐪁",
        "𐢜",
        "𐡰",
        "𑫘",
        "𐍒",
        "𐮅",
        "𑖤",
        "𑋒",
        "𑒆",
        "𑣅",
        "𑜄",
        "𔕘",
        "𐣥",
        "𑊅",
        "𐲑",
        "𝣣",
        "𞥂",
        "𑰈",
        "𑱰",
        "𑐩",
        "𐒵",
        "𖿠",
        "𑴄",
        "𖿡",
        "𑩐",
        "𑨀",
        "𑠇",
        "𑵢",
        "𑻧",
        "𖹻",
        "𐴞",
        "𐼾",
        "𐼅",
        "𐿴",
        "𑦤",
        "𞄥",
        "𞋄",
        "𐾷",
        "𑤁",
        "𖿤",
        "𐺟",
        "𒿬",
        "𐽷",
        "𖪼",
        "𞊞",
        "𐕸",
        "\U00011f00",
        "\U0001e4d5",
    )
    for index, char in enumerate(char_list):
        assert get_unicode_script(char) == UnicodeScript(index)
    get_unicode_script.cache_clear()


def test_disabling_text_shaping(tmp_path):  # issue #1287
    pdf = FPDF()
    pdf.add_font(family="ViaodaLibre", fname=HERE / "ViaodaLibre-Regular.ttf")
    pdf.set_font("ViaodaLibre", size=24)
    pdf.add_page()
    assert not pdf.text_shaping
    pdf.cell(text="final soft stuff", new_x="LEFT", new_y="NEXT")
    pdf.ln()
    pdf.set_text_shaping(True)
    assert pdf.text_shaping
    pdf.cell(text="final soft stuff", new_x="LEFT", new_y="NEXT")
    pdf.ln()
    pdf.set_text_shaping(False)
    assert not pdf.text_shaping
    pdf.cell(text="final soft stuff", new_x="LEFT", new_y="NEXT")
    pdf.ln()
    pdf.set_text_shaping(True)
    assert pdf.text_shaping
    pdf.cell(text="final soft stuff", new_x="LEFT", new_y="NEXT")
    pdf.ln()
    assert_pdf_equal(pdf, HERE / "disabling_text_shaping.pdf", tmp_path)
