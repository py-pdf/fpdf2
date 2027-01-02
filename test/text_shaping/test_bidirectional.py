import lzma
import re
from pathlib import Path
from test.conftest import assert_pdf_equal

import pytest

from fpdf import FPDF
from fpdf.bidi import BidiParagraph, auto_detect_base_direction
from fpdf.enums import MethodReturnValue, TextDirection

HERE = Path(__file__).resolve().parent
FONTS_DIR = HERE / ".." / "fonts"

# The BidiTest.txt file lists the input string as a list of character classes.
# CHAR_MAPPING is mapping one character of each class so we can test the algorithm with a string.
# i.e. translate L ET CS ON to "a$,!"
CHAR_MAPPING = {
    "AL": "\u0608",  # Arabic Letter
    "AN": "\u0600",  # Arabic Number
    "B": "\u2029",  # Paragraph Separator
    "BN": "\U000e007a",  # Boundary Neutral
    "CS": ",",  # Common Separator
    "EN": "0",  # European Number
    "ES": "+",  # European Separator
    "ET": "$",  # European Terminator
    "FSI": "\u2068",  # First Strong Isolate
    "L": "a",  # Left-to-right
    "NSM": "\u0303",  # Nonspacing Mark
    "R": "\u05be",  # Right-to-left
    "LRE": "\u202a",  # Left-to-Right Embedding
    "LRI": "\u2066",  # Left-to-Right Isolate
    "LRO": "\u202d",  # Left-to-Right Override
    "ON": "!",  # Other Neutrals
    "PDF": "\u202c",  # Pop Directional Format
    "PDI": "\u2069",  # Pop Directional Isolate
    "RLE": "\u202b",  # Right-to-Left Embedding
    "RLI": "\u2067",  # Right-to-Left Isolate
    "RLO": "\u202e",  # Right-to-Left Override
    "S": "\t",  # Segment Separator
    "WS": " ",  # White Space
}


def test_bidi_conformance():
    """
    The file BidiTest.txt comprises exhaustive test sequences of bidirectional types
    https://www.unicode.org/reports/tr41/tr41-32.html#Tests9
    This file contains 770,241 tests

    The file BidiTest.txt is available from:
    https://www.unicode.org/Public/17.0.0/ucd/BidiTest.txt

    The local copy is compressed with xz to save space (the original file is 7.7 MB)
    """

    def check_result(string, base_direction, levels, reorder):
        characters, reordered_characters = BidiParagraph(
            text=string, base_direction=base_direction
        ).get_all()
        levels = [i for i in levels if i != "x"]
        if not levels:
            len_levels = 0
        else:
            len_levels = len(levels)
        if len(characters) != len_levels:
            return False
        for index, char in enumerate(characters):
            if levels[index] != "x" and levels[index] != str(char.embedding_level):
                return False
        return not any(
            reorder[index] != str(char.character_index)
            for (index, char) in enumerate(reordered_characters)
        )

    with lzma.open(HERE / "BidiTest.txt.xz", "rb") as compressed_file:
        data = compressed_file.read().decode("utf-8").split("\n")

    levels = []
    reorder = []
    test_count = 0
    for line in data:
        if len(line) == 0:  # ignore blank line
            continue
        if line[0] == "#":  # ignore comment line
            continue
        if line.startswith("@Levels:"):
            levels = line[9:].split(" ")
            continue
        if line.startswith("@Reorder:"):
            reorder = line[10:].split(" ")
            continue
        test_data = line.split(";")
        assert len(test_data) == 2

        string = ""
        for char_type in test_data[0].split(" "):
            string += CHAR_MAPPING[char_type]

        bitset = test_data[1]
        if int(bitset) & 1 > 0:  # auto-detect
            assert check_result(string, None, levels, reorder)
            test_count += 1
        if int(bitset) & 2 > 0:  # force LTR
            assert check_result(string, TextDirection.LTR, levels, reorder)
            test_count += 1
        if int(bitset) & 4 > 0:  # force RTL
            assert check_result(string, TextDirection.RTL, levels, reorder)
            test_count += 1
    assert test_count == 770241


def test_bidi_character():
    """
    The other test file, BidiCharacterTest.txt, contains test sequences of explicit code points, including, for example, bracket pairs.
    There are 91,707 tests on this file

    The file BidiCharacterTest.txt is available from:
    https://www.unicode.org/Public/17.0.0/ucd/BidiCharacterTest.txt

    The local copy is compressed with xz to save space (the original file is 6.7 MB)
    """

    with lzma.open(HERE / "BidiCharacterTest.txt.xz", "rb") as compressed_file:
        data = compressed_file.read().decode("utf-8").split("\n")

    test_count = 0
    for line in data:
        if len(line) == 0:  # ignore blank line
            continue
        if line[0] == "#":  # ignore comment line
            continue
        test_data = line.split(";")
        assert len(test_data) == 5
        test_count += 1

        string = ""
        for char in test_data[0].split(" "):
            string += chr(int(char, 16))
        if test_data[1] == "0":
            base_direction = TextDirection.LTR
        elif test_data[1] == "1":
            base_direction = TextDirection.RTL
        elif test_data[1] == "2":
            base_direction = None  # auto
        else:
            raise ValueError(f"Invalid base direction {test_data[1]}")

        if not base_direction:
            # test the auto detect direction algorithm
            assert (
                auto_detect_base_direction(string) == TextDirection.LTR
                and test_data[2] == "0"
            ) or (
                auto_detect_base_direction(string) == TextDirection.RTL
                and test_data[2] == "1"
            )

        characters = BidiParagraph(
            text=string, base_direction=base_direction
        ).get_characters_with_embedding_level()

        result_index = 0
        for level in test_data[3].split(" "):
            if level == "x":
                continue
            assert int(level) == characters[result_index].embedding_level
            result_index += 1

    assert test_count == 91707


def test_bidi_lorem_ipsum(tmp_path):
    # taken from https://ar.lipsum.com/ - contains Arabic (RTL) with portions in english (LTR) within the text
    ARABIC_LOREM_IPSUM = """
ما فائدته ؟
هناك حقيقة مثبتة منذ زمن طويل وهي أن المحتوى المقروء لصفحة ما سيلهي القارئ عن التركيز على الشكل الخارجي للنص أو شكل توضع الفقرات في الصفحة التي يقرأها. ولذلك يتم استخدام طريقة لوريم إيبسوم لأنها تعطي توزيعاَ طبيعياَ -إلى حد ما- للأحرف عوضاً عن استخدام "هنا يوجد محتوى نصي، هنا يوجد محتوى نصي" فتجعلها تبدو (أي الأحرف) وكأنها نص مقروء. العديد من برامح النشر المكتبي وبرامح تحرير صفحات الويب تستخدم لوريم إيبسوم بشكل إفتراضي كنموذج عن النص، وإذا قمت بإدخال "lorem ipsum" في أي محرك بحث ستظهر العديد من المواقع الحديثة العهد في نتائج البحث. على مدى السنين ظهرت نسخ جديدة ومختلفة من نص لوريم إيبسوم، أحياناً عن طريق الصدفة، وأحياناً عن عمد كإدخال بعض العبارات الفكاهية إليها.

ما أصله ؟
خلافاَ للإعتقاد السائد فإن لوريم إيبسوم ليس نصاَ عشوائياً، بل إن له جذور في الأدب اللاتيني الكلاسيكي منذ العام 45 قبل الميلاد، مما يجعله أكثر من 2000 عام في القدم. قام البروفيسور "ريتشارد ماك لينتوك" (Richard McClintock) وهو بروفيسور اللغة اللاتينية في جامعة هامبدن-سيدني في فيرجينيا بالبحث عن أصول كلمة لاتينية غامضة في نص لوريم إيبسوم وهي "consectetur"، وخلال تتبعه لهذه الكلمة في الأدب اللاتيني اكتشف المصدر الغير قابل للشك. فلقد اتضح أن كلمات نص لوريم إيبسوم تأتي من الأقسام 1.10.32 و 1.10.33 من كتاب "حول أقاصي الخير والشر" (de Finibus Bonorum et Malorum) للمفكر شيشيرون (Cicero) والذي كتبه في عام 45 قبل الميلاد. هذا الكتاب هو بمثابة مقالة علمية مطولة في نظرية الأخلاق، وكان له شعبية كبيرة في عصر النهضة. السطر الأول من لوريم إيبسوم "Lorem ipsum dolor sit amet.." يأتي من سطر في القسم 1.20.32 من هذا الكتاب.

للمهتمين قمنا بوضع نص لوريم إبسوم القياسي والمُستخدم منذ القرن الخامس عشر في الأسفل. وتم أيضاً توفير الأقسام 1.10.32 و 1.10.33 من "حول أقاصي الخير والشر" (de Finibus Bonorum et Malorum) لمؤلفه شيشيرون (Cicero) بصيغها الأصلية، مرفقة بالنسخ الإنكليزية لها والتي قام بترجمتها هـ.راكهام (H. Rackham) في عام 1914.

"""
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="NotoArabic", fname=HERE / "NotoNaskhArabic-Regular.ttf")
    pdf.add_font(family="NotoSans", fname=FONTS_DIR / "NotoSans-Regular.ttf")
    pdf.set_fallback_fonts(["NotoSans"])
    pdf.set_font("NotoArabic", size=20)
    pdf.set_text_shaping(True)
    pdf.multi_cell(
        text=ARABIC_LOREM_IPSUM, w=pdf.epw, h=10, new_x="LEFT", new_y="NEXT", align="R"
    )

    assert_pdf_equal(
        pdf,
        HERE / "bidi_arabic_lorem_ipsum.pdf",
        tmp_path,
    )


def test_bidi_paragraph_direction(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font(family="SBL_Hbrw", fname=HERE / "SBL_Hbrw.ttf")
    pdf.set_font("SBL_Hbrw", size=18)
    pdf.set_text_shaping(True)

    text1 = "אנגלית (באנגלית: English)"  # first char is RTL
    text2 = "The test is: אנגלית (באנגלית: English)"  # first char is LTR

    pdf.cell(text="No text shaping (not bidirectional)", new_x="left", new_y="next")
    pdf.cell(text=text1, new_x="left", new_y="next")
    pdf.cell(text=text2, new_x="left", new_y="next")
    pdf.ln()

    pdf.set_text_shaping(use_shaping_engine=True)
    pdf.cell(
        text="Text shaping-Automatic paragraph direction", new_x="left", new_y="next"
    )
    pdf.cell(text=text1, new_x="left", new_y="next")
    pdf.cell(text=text2, new_x="left", new_y="next")
    pdf.ln()

    pdf.set_text_shaping(use_shaping_engine=True, direction="rtl")
    pdf.cell(
        text="Text shaping-Force paragraph direction RTL", new_x="left", new_y="next"
    )
    pdf.cell(text=text1, new_x="left", new_y="next")
    pdf.cell(text=text2, new_x="left", new_y="next")
    pdf.ln()

    pdf.set_text_shaping(use_shaping_engine=True, direction="ltr")
    pdf.cell(
        text="Text shaping-Force paragraph direction LTR", new_x="left", new_y="next"
    )
    pdf.cell(text=text1, new_x="left", new_y="next")
    pdf.cell(text=text2, new_x="left", new_y="next")
    pdf.ln()

    assert_pdf_equal(
        pdf,
        HERE / "bidi_paragraph_direction.pdf",
        tmp_path,
    )


def test_bidi_numbers_in_rtl_text(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("DejaVu", fname=HERE.parent / "fonts" / "DejaVuSans.ttf")
    pdf.add_font(
        "DejaVu", style="B", fname=HERE.parent / "fonts" / "DejaVuSans-Bold.ttf"
    )
    pdf.set_font("DejaVu", size=18)
    pdf.set_text_shaping(True)
    hebrew = "Room חדר 12 קומה 3 is ready"
    arabic = "Total: من 5 إلى 10 today"
    for text in (
        hebrew,
        arabic,
        "Price (מחיר 15) only",
        "חדר 12 קומה 3",
    ):
        pdf.cell(text=text, new_x="left", new_y="next")
    pdf.ln()
    # The numbers are still ordered inside the right-to-left text of each line:
    pdf.multi_cell(w=50, text=f"{hebrew} {arabic}", new_x="left", new_y="next")
    # Also when the line ends inside a price, at a zero-width space:
    pdf.multi_cell(w=46, text="See מחיר $12.\u200b50", new_x="left", new_y="next")
    pdf.ln()
    # A line does not depend on the end of the previous one:
    for line_end in ("\n", "\f"):
        text = f"Open مفتوح{line_end}10:30-11:45"
        pdf.multi_cell(w=0, text=text, new_x="left", new_y="next")
    pdf.ln()
    # In a right-to-left text, the lines below a Latin word stay left-to-right:
    text = "חשבונית 1024\n2 יחידות Dell XPS\n4 x USB-C\n17% VAT\n+1 212 555 1234\nתודה"
    pdf.multi_cell(w=0, text=text, new_x="left", new_y="next")
    pdf.ln()
    # Markdown syntax does not change the order, and links are kept:
    pdf.multi_cell(
        w=0,
        text="Room חדר 10:**30** and דוח [2024 report](https://example.com/a)",
        markdown=True,
        new_x="left",
        new_y="next",
    )
    for text in (
        "Room חדר [12](https://example.com/a) קומה 3 **חדר**",
        "Room [חדר](https://example.com/a)",
        "[12](https://example.com/a) חדר 3",
    ):
        pdf.cell(text=text, markdown=True, new_x="left", new_y="next")
        # Text that is not split by direction is still drawn as before:
        pdf.write_html("hello world")
        pdf.ln()
    assert_pdf_equal(pdf, HERE / "bidi_numbers_in_rtl_text.pdf", tmp_path)


@pytest.mark.parametrize("initial_level, text", [(None, " "), (1, "abc"), (0, "مرحبا")])
def test_get_string_width_preserves_shaping_state(initial_level, text):
    pdf = FPDF()
    pdf.add_font("dejavu", fname=FONTS_DIR / "DejaVuSans.ttf")
    pdf.set_font("dejavu", size=12)
    pdf.set_text_shaping(True)
    pdf.text_shaping["fragment_level"] = initial_level
    shaping = pdf.text_shaping

    assert pdf.get_string_width(text) > 0

    assert pdf.text_shaping is shaping
    assert shaping["fragment_level"] == initial_level


def test_bidi_get_string_width(tmp_path):
    # issue 1231
    teststrings = [
        "الملوك",
        "الملوك",
        "test",
        "الملوك",
        "الملوك",
        "الملوك",
        "test",
        "الملوك",
        "test",
    ]
    pdf = FPDF()
    pdf.add_page()
    pdf.c_margin = 0
    pdf.add_font("noto", style="", fname=HERE / "NotoNaskhArabic-Regular.ttf")
    pdf.set_text_shaping(use_shaping_engine=True)

    pdf.set_font("noto", size=24)
    pdf.set_draw_color(160)
    pdf.set_line_width(0.3)
    for string in teststrings:
        pdf.set_x(110 - pdf.get_string_width(string))
        pdf.rect(
            pdf.get_x(), pdf.get_y() + 2, pdf.get_string_width(string), 13, style="D"
        )
        pdf.cell(h=17, text=string)
        pdf.ln()
    pdf.ln()
    assert_pdf_equal(pdf, HERE / "bidi_get_string_width.pdf", tmp_path)


def test_bidi_preserves_bn_chars():
    paragraph = BidiParagraph(
        text="This is an in\u00adter\U000e007ana\u00adtion\u00adal",
        base_direction=TextDirection.LTR,
        preserve_bn_chars=True,
    )

    assert paragraph.get_bidi_fragments() == (
        ("This is an in\u00adter\U000e007ana\u00adtion\u00adal", TextDirection.LTR),
    )
    characters = [char.character for char in paragraph.get_characters()]
    assert characters.count("\u00ad") == 3
    assert characters.count("\U000e007a") == 1


@pytest.mark.parametrize(
    "fragments",
    [
        pytest.param(
            (
                ("See ", TextDirection.LTR),
                ("می\u200cخواهم", TextDirection.RTL),
                (" here", TextDirection.LTR),
            ),
            id="non-joiner in a Persian word",
        ),
        pytest.param(
            (
                ("انظر ", TextDirection.RTL),
                ("www.\u200bexample.com", TextDirection.LTR),
                (" هنا", TextDirection.RTL),
            ),
            id="zero-width space in a web address",
        ),
        pytest.param(
            (("ريال ", TextDirection.RTL), ("١٢.\u200b٥٠", TextDirection.LTR)),
            id="zero-width space in a decimal number",
        ),
        pytest.param(
            (
                ("See ", TextDirection.LTR),
                ("سلام", TextDirection.RTL),
                ("! \u202b\u202c now", TextDirection.LTR),
            ),
            id="empty embedding",
        ),
        pytest.param(
            (
                ("رقم ", TextDirection.RTL),
                ("1", TextDirection.LTR),
                ("\u200dه", TextDirection.RTL),
            ),
            id="joiner before an Arabic letter",
        ),
        pytest.param(
            (("क्\u200d", TextDirection.LTR), ("א", TextDirection.RTL)),
            id="joiner after a Hindi letter",
        ),
    ],
)
def test_bidi_preserved_chars_do_not_split_fragments(fragments):
    text = "".join(fragment for fragment, _ in fragments)
    paragraph = BidiParagraph(text, preserve_bn_chars=True)
    assert paragraph.get_bidi_fragments() == fragments


def test_bidi_space_before_preserved_control():
    # The space at the end of the line gets the level of the paragraph (rule L1):
    characters = BidiParagraph(
        "א\u202a \u202e", base_direction=TextDirection.LTR, preserve_bn_chars=True
    ).get_characters_with_embedding_level()
    assert [char.embedding_level for char in characters] == [1, 0, 0, 0]


def test_bidi_spaces_at_line_end(tmp_path):
    # The spaces left at the end of a line must not move the number before them (issue #2527)
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("DejaVu", fname=HERE.parent / "fonts" / "DejaVuSans.ttf")
    pdf.add_font(
        "DejaVu", style="B", fname=HERE.parent / "fonts" / "DejaVuSans-Bold.ttf"
    )
    pdf.set_font("DejaVu", size=18)
    pdf.set_text_shaping(True)
    for align in ("J", "L", "C", "R"):
        for spaces in (" ", "  ", "   "):
            pdf.multi_cell(
                w=40,
                text=f"Room חדר 12{spaces}קומהארוכה 3 is ready",
                align=align,
                border=1,
                new_x="RIGHT",
                new_y="TOP",
            )
        pdf.ln(40)
    for text in (
        # In right-to-left text, the spaces after "12" are on its left, and justified:
        "חדר Room 12 Floorthree קומה",
        "חדר Room 12  Floorthree קומה",
        # The spaces at the end of the line have different styles:
        "Room חדר 12 ** ** קומהארוכה",
        # One of them is a no-break space:
        "Room חדר 12\u00a0 קומהארוכה",
        # The zero-width joiner still shapes the letter before it:
        "Room سنة ه\u200d  العربية",
    ):
        pdf.multi_cell(
            w=40,
            text=text,
            align="J",
            border=1,
            markdown=True,
            new_x="RIGHT",
            new_y="TOP",
        )
    assert_pdf_equal(pdf, HERE / "bidi_spaces_at_line_end.pdf", tmp_path)


@pytest.mark.parametrize("separator", [" ", "\u200b"])
def test_bidi_multi_cell_shapes_scripts_separately(separator):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("DejaVu", fname=HERE.parent / "fonts" / "DejaVuSans.ttf")
    pdf.set_font("DejaVu", size=18)
    pdf.set_text_shaping(True)
    text = f"עברית{separator}العربية"
    # The text only fits in this width if the Arabic letters are joined:
    lines = pdf.multi_cell(
        w=pdf.get_string_width(text) + 2 * pdf.c_margin + 0.1,
        text=text,
        dry_run=True,
        output=MethodReturnValue.LINES,
    )
    assert lines == [text]


@pytest.mark.parametrize(
    ("before", "arabic", "after"),
    [
        ("אות סופית\n", "\u0640ب", ""),
        ("ב = ", "\u0640\u0640\u064e\u200dب", ""),
        ("אות סופית\n", "\u0640\u0654ب", ""),
        ("ב = ", "\u0640\u0654ب", ""),
        ("", "ب\u0640", "ב"),
    ],
)
def test_bidi_tatweel_joins_arabic_letter_next_to_hebrew(before, arabic, after):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("DejaVu", fname=HERE.parent / "fonts" / "DejaVuSans.ttf")
    pdf.set_font("DejaVu", size=18)
    pdf.set_text_shaping(True)
    for text in (arabic, before + arabic + after):
        pdf.multi_cell(w=0, text=text, new_x="LEFT", new_y="NEXT")
    lines = [
        b" ".join(re.findall(rb"\((.+?)\) Tj", line, re.DOTALL))
        for line in pdf.pages[1].contents.split(b" ET\n")
    ]
    glyphs = [line for line in lines if line]
    assert len(glyphs) == 2 + before.count("\n")
    # The same glyphs are drawn as without the Hebrew text:
    assert glyphs[0] in glyphs[-1]


@pytest.mark.parametrize("alias", ["{nb}", "TOTAL", "מספר"])
def test_bidi_alias_sentinel_exhaustion(alias, caplog):
    text = "".join(BidiParagraph.SENTINEL_CANDIDATES) + f" אבג 10/{alias} דהו"
    paragraph = BidiParagraph(text=text, alias=alias)
    assert paragraph.sentinel is None
    assert paragraph.text == text
    assert caplog.record_tuples == [
        (
            "fpdf.bidi",
            30,
            (
                "No unused sentinel is available to protect the page-count alias "
                "during bidirectional text processing; continuing without alias protection."
            ),
        )
    ]
    assert (
        paragraph.get_bidi_fragments() == BidiParagraph(text=text).get_bidi_fragments()
    )
    assert (
        paragraph.get_reordered_string()
        == BidiParagraph(text=text).get_reordered_string()
    )


@pytest.mark.parametrize("alias", [None, "", "{nb}"])
def test_bidi_sentinel_exhaustion_without_alias_in_text(alias):
    text = "".join(BidiParagraph.SENTINEL_CANDIDATES)
    paragraph = BidiParagraph(text=text, alias=alias)
    assert paragraph.get_bidi_fragments() == ((text, TextDirection.LTR),)
    assert paragraph.get_reordered_string() == text


@pytest.mark.parametrize(
    "number", ["$" * 3000 + "1", "1" + "$" * 3000], ids=["before", "after"]
)
def test_bidi_long_terminators_adjacent_to_number(number):
    # In an RTL paragraph, only terminators resolved as EN join the LTR number.
    paragraph = BidiParagraph(text="א" + number)
    assert paragraph.get_bidi_fragments() == (
        ("א", TextDirection.RTL),
        (number, TextDirection.LTR),
    )


def test_bidi_long_terminators_without_number():
    text = "א" + "$" * 3000 + "א"
    assert BidiParagraph(text=text).get_bidi_fragments() == ((text, TextDirection.RTL),)


def test_bidi_long_neutral_run():
    # A long run of neutral characters used to overflow the stack in
    # resolve_neutral_types() (issue #2322).
    text = "a" + " " * 3000 + "b"
    paragraph = BidiParagraph(text=text)
    assert paragraph.get_bidi_fragments() == ((text, TextDirection.LTR),)
    assert paragraph.get_reordered_string() == text


def test_bidi_alias_with_one_unused_sentinel():
    existing = "".join(BidiParagraph.SENTINEL_CANDIDATES[:-1])
    paragraph = BidiParagraph(text=f"אבג 10/{{nb}} {existing} דהו", alias="{nb}")
    fragments = paragraph.get_bidi_fragments()
    assert ("10/{nb}", TextDirection.LTR) in fragments
    assert (existing, TextDirection.LTR) in fragments
    assert "10/{nb}" in paragraph.get_reordered_string()
    assert existing in paragraph.get_reordered_string()


def test_bidi_preserves_multiple_substitution_aliases():
    aliases = ("::page-number::", "::page-label::")
    paragraph = BidiParagraph(
        text=f"עמוד {aliases[0]} תווית {aliases[1]}",
        base_direction=TextDirection.RTL,
        aliases=aliases,
    )

    reordered_text = paragraph.get_reordered_string()
    assert all(reordered_text.count(alias) == 1 for alias in aliases)
    assert not any(sentinel in reordered_text for sentinel in paragraph.sentinels)


def test_bidi_protects_longer_alias_before_overlapping_alias():
    alias_prefix = "::page-number-placeholder:"
    page_number_alias = f"{alias_prefix}12345678-1234-1234-1234-123456789012::"
    paragraph = BidiParagraph(
        text=f"עמוד {page_number_alias}",
        base_direction=TextDirection.RTL,
        aliases=(alias_prefix, page_number_alias),
    )

    assert page_number_alias in paragraph.get_reordered_string()
