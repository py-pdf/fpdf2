import re
from io import BytesIO
from pathlib import Path
from test.conftest import LOREM_IPSUM, assert_pdf_equal
from typing import cast

import pytest
from pypdf import PageObject, PdfReader

from fpdf import FPDF, TextStyle, TitleStyle, errors
from fpdf.enums import Align, MethodReturnValue
from fpdf.outline import OutlineSection, TableOfContents

HERE = Path(__file__).resolve().parent


def test_simple_outline(tmp_path):
    pdf = FPDF()
    pdf.set_font("Helvetica")
    pdf.add_page()
    pdf.set_y(50)
    pdf.set_font(size=40)
    p(pdf, "Doc Title", align="C")
    pdf.set_font(size=12)
    pdf.insert_toc_placeholder(render_toc)
    insert_test_content(pdf)
    assert_pdf_equal(pdf, HERE / "simple_outline.pdf", tmp_path)


def render_toc(pdf, outline):
    pdf.y += 50
    pdf.set_font("Helvetica", size=16)
    pdf.underline = True
    p(pdf, "Table of contents:")
    pdf.underline = False
    pdf.y += 20
    pdf.set_font("Courier", size=12)
    for section in outline:
        link = pdf.add_link(page=section.page_number)
        p(
            pdf,
            f"{' ' * section.level * 2} {section.name} {'.' * (60 - section.level * 2 - len(section.name))} {section.page_number}",
            align="C",
            link=link,
        )


def test_insert_toc_placeholder_with_invalid_arg_type():
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(TypeError):
        pdf.insert_toc_placeholder("render_toc")


def test_insert_toc_placeholder_twice():
    pdf = FPDF()
    pdf.add_page()
    pdf.insert_toc_placeholder(render_toc)
    with pytest.raises(errors.FPDFException):
        pdf.insert_toc_placeholder(render_toc)


def test_incoherent_start_section_hierarchy():
    pdf = FPDF()
    pdf.add_page()
    with pytest.raises(ValueError):
        pdf.start_section("Title", level=-1)
    pdf.start_section("Title", level=0)
    with pytest.raises(ValueError):
        pdf.start_section("Subtitle", level=2)


def test_start_section_level_without_section_title_style():
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    pdf.set_section_title_styles(TextStyle(font_size_pt=20))
    pdf.start_section("Title")
    y = pdf.get_y()
    pdf.start_section("Subtitle", level=1)  # only level 0 has a style
    assert pdf.get_y() == y  # no title is written for it
    pdf.output()


def test_toc_use_section_title_styles_without_style_for_level():
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    toc = TableOfContents(use_section_title_styles=True)
    pdf.insert_toc_placeholder(toc.render_toc)
    pdf.start_section("Title")
    pdf.output()  # no section title style was set: the ToC uses its own text style
    section_title_style = TextStyle(font_size_pt=20)
    pdf.set_section_title_styles(section_title_style)
    title = OutlineSection("Title", 0, 1, None)
    subtitle = OutlineSection("Subtitle", 1, 1, None)
    assert toc.get_text_style(pdf, title) is section_title_style
    assert toc.get_text_style(pdf, subtitle) is toc.text_style


def test_start_section_horizontal_alignment(tmp_path):  # issue-1282
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=20)

    # left align
    level0 = TextStyle(font_size_pt=20, l_margin=Align.L)
    pdf.set_section_title_styles(level0)
    pdf.start_section("left aligned section")

    # center align
    level0 = TextStyle(font_size_pt=20, l_margin=Align.C)
    pdf.set_section_title_styles(level0)
    pdf.start_section("center aligned section")

    # right align
    level0 = TextStyle(font_size_pt=20, l_margin=Align.R)
    pdf.set_section_title_styles(level0)
    pdf.start_section("right aligned section")

    assert_pdf_equal(
        pdf, HERE / "test_start_section_horizontal_alignment.pdf", tmp_path
    )


def test_set_section_title_styles_with_invalid_arg_type():
    pdf = FPDF()
    with pytest.raises(TypeError):
        pdf.set_section_title_styles("Times")


def test_2_pages_outline(tmp_path):
    pdf = FPDF()
    pdf.set_font("Helvetica")
    pdf.set_section_title_styles(
        # Level 0 titles:
        TextStyle(
            font_family="Times",
            font_style="B",
            font_size_pt=24,
            color=128,
            underline=True,
            t_margin=10,
            l_margin=10,
            b_margin=0,
        ),
    )

    pdf.add_page()
    pdf.set_y(50)
    pdf.set_font(size=40)
    p(pdf, "Doc Title", align="C")
    pdf.set_font(size=12)
    pdf.insert_toc_placeholder(render_toc, pages=2)
    for i in range(40):
        pdf.start_section(f"Title {i}")
        p(
            pdf,
            (
                "Lorem ipsum dolor sit amet, consectetur adipiscing elit,"
                " sed do eiusmod tempor incididunt ut labore et dolore magna aliqua."
            ),
        )
    assert_pdf_equal(pdf, HERE / "2_pages_outline.pdf", tmp_path)


def test_2_pages_outline_with_deprecated_TitleStyle(tmp_path):
    pdf = FPDF()
    pdf.set_font("Helvetica")
    with pytest.warns(DeprecationWarning):
        pdf.set_section_title_styles(
            # Level 0 titles:
            TitleStyle(
                font_family="Times",
                font_style="B",
                font_size_pt=24,
                color=128,
                underline=True,
                t_margin=10,
                l_margin=10,
                b_margin=0,
            ),
        )

    pdf.add_page()
    pdf.set_y(50)
    pdf.set_font(size=40)
    p(pdf, "Doc Title", align="C")
    pdf.set_font(size=12)
    pdf.insert_toc_placeholder(render_toc, pages=2)
    for i in range(40):
        pdf.start_section(f"Title {i}")
        p(
            pdf,
            (
                "Lorem ipsum dolor sit amet, consectetur adipiscing elit,"
                " sed do eiusmod tempor incididunt ut labore et dolore magna aliqua."
            ),
        )
    assert_pdf_equal(pdf, HERE / "2_pages_outline.pdf", tmp_path)


def test_toc_with_nb_and_footer(tmp_path):  # issue-548
    class TestPDF(FPDF):
        def render_toc(self, outline):
            self.x = self.l_margin
            self.set_font(size=12)
            for section in outline:
                self.ln()
                self.cell(text=section.name)

        def footer(self):
            self.set_y(-15)
            self.set_font("helvetica", style="I", size=8)
            self.cell(0, 10, f"Page {self.page_no()}/{{nb}}", align="C")

    pdf = TestPDF()
    pdf.set_font(family="helvetica", size=12)
    pdf.add_page()
    pdf.insert_toc_placeholder(TestPDF.render_toc, pages=2)
    for i in range(1, 80):
        pdf.set_font(style="B")
        pdf.start_section(f"Section {i}")
        pdf.cell(text=f"Section {i}")
        pdf.ln()

    assert_pdf_equal(pdf, HERE / "toc_with_nb_and_footer.pdf", tmp_path)


def test_toc_with_russian_heading(tmp_path):  # issue-320
    pdf = FPDF()
    pdf.add_font(fname="test/fonts/Roboto-Regular.ttf")
    pdf.set_font("Roboto-Regular")
    pdf.add_page()
    pdf.start_section("Русский, English, 1 2 3...")
    pdf.write(8, "Русский текст в параграфе.")
    assert_pdf_equal(pdf, HERE / "toc_with_russian_heading.pdf", tmp_path)


def test_toc_with_thai_headings(tmp_path):  # issue-458
    pdf = FPDF()
    for txt in [
        "ลักษณะเฉพาะของคุณ",
        "ระดับฮอร์โมนเพศชาย",
        "ระดับฮอร์โมนเพศหญิง",
        "hello",
    ]:
        pdf.add_page()
        pdf.start_section(txt)
    assert_pdf_equal(pdf, HERE / "toc_with_thai_headings.pdf", tmp_path)


def test_toc_with_dots_without_width():
    pdf = FPDF()
    pdf.add_font(fname="test/fonts/TwitterEmoji.ttf")
    pdf.set_font("TwitterEmoji")
    assert pdf.get_string_width(".") == 0
    pdf.add_page()
    pdf.insert_toc_placeholder(TableOfContents().render_toc)
    pdf.start_section("\N{SMILING FACE WITH SMILING EYES}")
    pdf.output()  # this must not add dots forever
    assert pdf.pages_count == 2


def test_toc_without_font_style(tmp_path):  # issue-676
    pdf = FPDF()
    pdf.set_font("helvetica")
    pdf.set_section_title_styles(
        level0=TextStyle(font_size_pt=28, l_margin=10), level1=TextStyle()
    )
    pdf.add_page()
    pdf.start_section("Title")
    pdf.start_section("Subtitle", level=1)
    assert_pdf_equal(pdf, HERE / "toc_without_font_style.pdf", tmp_path)


def test_toc_with_font_style_override_bold(tmp_path):  # issue-1072
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", style="B")
    pdf.set_section_title_styles(TextStyle("Helvetica", font_size_pt=20))
    pdf.start_section("foo")
    assert_pdf_equal(pdf, HERE / "toc_with_font_style_override_bold1.pdf", tmp_path)

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", style="B")
    pdf.set_section_title_styles(TextStyle("Helvetica", font_size_pt=20, font_style=""))
    pdf.start_section("foo")
    assert_pdf_equal(pdf, HERE / "toc_with_font_style_override_bold2.pdf", tmp_path)


def test_toc_without_font_style_with_deprecated_TitleStyle(tmp_path):
    pdf = FPDF()
    pdf.set_font("helvetica")
    with pytest.warns(DeprecationWarning):
        pdf.set_section_title_styles(
            level0=TitleStyle(font_size_pt=28, l_margin=10), level1=TitleStyle()
        )
    pdf.add_page()
    pdf.start_section("Title")
    pdf.start_section("Subtitle", level=1)
    assert_pdf_equal(pdf, HERE / "toc_without_font_style.pdf", tmp_path)


def test_toc_with_font_style_override_bold_with_deprecated_TitleStyle(tmp_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", style="B")
    with pytest.warns(DeprecationWarning):
        pdf.set_section_title_styles(
            TitleStyle("Helvetica", font_size_pt=20, color=(0, 0, 0))
        )
    pdf.start_section("foo")
    assert_pdf_equal(pdf, HERE / "toc_with_font_style_override_bold1.pdf", tmp_path)

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", style="B")
    with pytest.warns(DeprecationWarning):
        pdf.set_section_title_styles(
            TitleStyle("Helvetica", font_style="", font_size_pt=20, color=(0, 0, 0))
        )
    pdf.start_section("foo")
    assert_pdf_equal(pdf, HERE / "toc_with_font_style_override_bold2.pdf", tmp_path)


def test_toc_with_table(tmp_path):  # issue-1079
    def render_toc_with_table(pdf: FPDF, outline: list):
        pdf.set_font(size=20)
        with pdf.table([[x.name, str(x.page_number)] for x in outline]):
            pass

    pdf = FPDF()
    pdf.set_font(family="helvetica", size=30)
    pdf.add_page()
    pdf.insert_toc_placeholder(render_toc_function=render_toc_with_table, pages=4)
    for i in range(60):
        pdf.start_section(name=str(i), level=0)
        pdf.cell(text=str(i))
        pdf.ln()
    assert_pdf_equal(pdf, HERE / "toc_with_table.pdf", tmp_path)


def test_toc_with_right_aligned_page_numbers(tmp_path):
    def render_toc_with_right_aligned_page_numbers(pdf, outline):
        pdf.set_font("Helvetica", size=16)
        for section in outline:
            link = pdf.add_link(page=section.page_number)
            pdf.cell(
                text=f"{' ' * section.level * 2} {section.name}",
                link=link,
                new_x="LEFT",
            )
            pdf.cell(text=f"{section.page_number}", link=link, w=pdf.epw, align="R")
            pdf.ln()

    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    pdf.insert_toc_placeholder(render_toc_with_right_aligned_page_numbers)
    insert_test_content(pdf)
    assert_pdf_equal(pdf, HERE / "toc_with_right_aligned_page_numbers.pdf", tmp_path)


def p(pdf, text, **kwargs):
    "Inserts a paragraph"
    return pdf.multi_cell(
        w=pdf.epw,
        h=pdf.font_size,
        text=text,
        new_x="LMARGIN",
        new_y="NEXT",
        **kwargs,
    )


def insert_test_content(pdf):
    pdf.set_section_title_styles(
        # Level 0 titles:
        TextStyle(
            font_family="Times",
            font_style="B",
            font_size_pt=24,
            color=128,
            underline=True,
            t_margin=10,
            l_margin=10,
            b_margin=0,
        ),
        # Level 1 subtitles:
        TextStyle(
            font_family="Times",
            font_style="B",
            font_size_pt=20,
            color=128,
            underline=True,
            t_margin=10,
            l_margin=20,
            b_margin=5,
        ),
    )

    pdf.start_section("Title 1")
    pdf.start_section("Subtitle 1.1", level=1)
    p(
        pdf,
        (
            "Lorem ipsum dolor sit amet, consectetur adipiscing elit,"
            " sed do eiusmod tempor incididunt ut labore et dolore magna aliqua."
        ),
    )
    pdf.add_page()
    pdf.start_section("Subtitle 1.2", level=1)
    p(
        pdf,
        "Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat.",
    )
    pdf.add_page()
    pdf.start_section("Title 2")
    pdf.start_section("Subtitle 2.1", level=1)
    p(
        pdf,
        "Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla pariatur.",
    )
    pdf.add_page()
    pdf.start_section("Subtitle 2.2", level=1)
    p(
        pdf,
        "Excepteur sint occaecat cupidatat non proident, sunt in culpa qui officia deserunt mollit anim id est laborum.",
    )


def test_insert_toc_placeholder_with_last_page_in_landscape(tmp_path):
    pdf = FPDF()
    pdf.set_font("Helvetica")
    pdf.add_page()
    pdf.set_y(50)
    pdf.set_font(size=40)
    p(pdf, "Doc Title", align="C")
    pdf.set_font(size=12)
    pdf.insert_toc_placeholder(render_toc)
    insert_test_content(pdf)
    pdf.add_page(orientation="L")
    pdf.start_section("Title 3")
    p(pdf, text="Nullam tempus magna quam, ac dictum neque blandit quis.")
    assert_pdf_equal(
        pdf, HERE / "insert_toc_placeholder_with_last_page_in_landscape.pdf", tmp_path
    )


@pytest.mark.parametrize(
    "test_number",
    tuple(range(3)),
)
def test_toc_extra_pages_with_labels(tmp_path, test_number):
    file_content = [
        {
            "name": "Chapter 1: The Origins of Procrastination",
            "level": 0,
            "paragraphs": 1,
        },
        {
            "name": "1.1 A Brief History of Putting Things Off",
            "level": 1,
            "paragraphs": 3,
        },
        {
            "name": "1.1.1 Ancient Procrastinators: Pharaohs and Philosophers",
            "level": 2,
            "paragraphs": 3,
        },
        {
            "name": "1.1.2 Renaissance Slacking: Michelangelo's 4-Year Ceiling Break",
            "level": 2,
            "paragraphs": 2,
        },
        {
            "name": "1.2 Famous Procrastinators Through Time",
            "level": 1,
            "paragraphs": 2,
        },
        {"name": "1.2.1 The Tale of Last-Minute Da Vinci", "level": 2, "paragraphs": 3},
        {
            "name": "1.2.2 Procrastination in the Age of the Internet",
            "level": 2,
            "paragraphs": 4,
        },
        {
            "name": "Chapter 2: The Science Behind Delaying Everything",
            "level": 0,
            "paragraphs": 1,
        },
        {"name": "2.1 Why We Procrastinate", "level": 1, "paragraphs": 2},
        {
            "name": "2.1.1 The Pleasure Principle vs. Deadline Panic",
            "level": 2,
            "paragraphs": 2,
        },
        {
            "name": "2.1.2 Brain Chemistry: Dopamine's Role in Putting Off Tasks",
            "level": 2,
            "paragraphs": 3,
        },
        {"name": "2.2 The Types of Procrastinators", "level": 1, "paragraphs": 2},
        {"name": "2.2.1 The Creative Avoider", "level": 2, "paragraphs": 4},
        {"name": "2.2.2 The Perfectionist Delayer", "level": 2, "paragraphs": 2},
        {"name": "2.2.3 The Professional Postponer", "level": 2, "paragraphs": 3},
        {
            "name": "Chapter 3: Procrastination Techniques and Mastery",
            "level": 0,
            "paragraphs": 1,
        },
        {
            "name": "3.1 Strategies for Effective Procrastination",
            "level": 1,
            "paragraphs": 2,
        },
        {
            "name": '3.1.1 The 10-Minute "Break" That Lasts an Hour',
            "level": 2,
            "paragraphs": 1,
        },
        {
            "name": "3.1.2 Productive Procrastination: Cleaning When You Should be Working",
            "level": 2,
            "paragraphs": 2,
        },
        {"name": "3.2 Advanced Delaying Techniques", "level": 1, "paragraphs": 1},
        {
            "name": '3.2.1 The "I\'ll Start After Lunch" Maneuver',
            "level": 2,
            "paragraphs": 2,
        },
        {"name": "3.2.2 The Art of Endless List-Making", "level": 2, "paragraphs": 3},
        {"name": "3.2.3 The Social Media Rabbit Hole", "level": 2, "paragraphs": 5},
        {
            "name": "Chapter 4: Consequences of Procrastination (That We'll Worry About Later)",
            "level": 0,
            "paragraphs": 1,
        },
        {
            "name": "4.1 What Happens When You Put Things Off",
            "level": 1,
            "paragraphs": 2,
        },
        {"name": "4.1.1 Stress Levels and Sudden Panics", "level": 2, "paragraphs": 3},
        {
            "name": "4.1.2 Creative Excuses for Deadline Extensions",
            "level": 2,
            "paragraphs": 4,
        },
        {
            "name": "4.2 Real-World Examples of Procrastination Fails",
            "level": 1,
            "paragraphs": 3,
        },
        {"name": "4.2.1 The Last-Minute Report Disaster", "level": 2, "paragraphs": 4},
        {"name": "4.2.2 The All-Nighter Presentation", "level": 2, "paragraphs": 3},
        {
            "name": "Chapter 5: Embracing Procrastination as a Lifestyle",
            "level": 0,
            "paragraphs": 1,
        },
        {"name": "5.1 Procrastination as a Philosophy", "level": 1, "paragraphs": 2},
        {"name": "5.1.1 The Zen of Doing It Tomorrow", "level": 2, "paragraphs": 2},
        {"name": "5.1.2 Practicing Mindful Delay", "level": 2, "paragraphs": 3},
        {
            "name": (
                "5.1.3 An Incredibly Long and Detailed Guide to Procrastination Tools and Techniques "
                "that Every Expert Procrastinator Should Know, Including but Not Limited to Avoidance Strategies, "
                "Deadline Extensions, and Perfecting the Art of Doing Absolutely Nothing While Looking Busy"
            ),
            "level": 2,
            "paragraphs": 5,
        },
        {"name": "5.2 The Future of Procrastination", "level": 1, "paragraphs": 2},
        {"name": "5.2.1 Delaying with AI Assistance", "level": 2, "paragraphs": 3},
        {
            "name": "5.2.2 The Rise of Procrastination Apps and Tools",
            "level": 2,
            "paragraphs": 2,
        },
    ]

    def footer():
        if pdf.page == 1:
            return
        pdf.set_y(pdf.h - 10)
        pdf.set_font("helvetica", "", 12)
        pdf.cell(text=pdf.page_label_placeholder(dummy_width_string="000"), center=True)

    pdf = FPDF()
    pdf.footer = footer

    pdf.add_page()
    pdf.set_font("helvetica", "", 60)
    pdf.cell(w=pdf.epw, text="TITLE", align="C")

    pdf.set_font("helvetica", "", 12)

    pdf.set_section_title_styles(
        level0=TextStyle(
            font_family="helvetica",
            font_style="B",
            font_size_pt=16,
            color="#00316e",
            b_margin=10,
        ),
        level1=TextStyle(
            font_family="helvetica",
            font_style="B",
            font_size_pt=14,
            t_margin=2.5,
            b_margin=5,
        ),
        level2=TextStyle(
            font_family="helvetica",
            font_style="I",
            font_size_pt=14,
            t_margin=2.5,
            b_margin=5,
        ),
    )

    if test_number == 0:
        # Test with a standard table of contents
        pdf.add_page(label_style="r")
        pdf.start_section("Table of Contents 1", level=0)
        toc = TableOfContents()
        pdf.insert_toc_placeholder(toc.render_toc, allow_extra_pages=True)

    if test_number == 1:
        # Test with a ToC that has a different style using a ttf font
        pdf.add_page(label_style="R")
        pdf.start_section("Table of Contents 2", level=0)
        pdf.multi_cell(
            w=pdf.epw,
            text="This is a second table of contents where a custom font is used for the ToC only.",
            new_x="lmargin",
            new_y="next",
        )
        pdf.ln()
        pdf.multi_cell(
            w=pdf.epw,
            text="Also adding extra lines to test the ToC starting renderening from the position the function is invoked.",
            new_x="lmargin",
            new_y="next",
        )
        pdf.ln()
        pdf.ln()
        pdf.add_font(
            family="Quicksand",
            fname=HERE.parent / "fonts" / "Quicksand-Regular.otf",
        )
        toc = TableOfContents()
        toc.text_style = TextStyle(font_family="Quicksand", font_size_pt=14)
        pdf.insert_toc_placeholder(toc.render_toc, allow_extra_pages=True)

    if test_number == 2:
        # Test using the section styles on the ToC
        pdf.add_page(label_style="a")
        pdf.start_section("Table of Contents 3", level=0)
        pdf.multi_cell(
            w=pdf.epw,
            text="This is a third table of contents using the same style as the sections.",
            new_x="lmargin",
            new_y="next",
        )
        pdf.ln()
        pdf.ln()
        toc = TableOfContents(use_section_title_styles=True)
        pdf.insert_toc_placeholder(toc.render_toc, allow_extra_pages=True)

    pdf.set_page_label(label_style="D")
    for index, content in enumerate(file_content):
        if content["level"] == 0 and index > 0:
            pdf.add_page()
        pdf.start_section(content["name"], level=content["level"])
        for _ in range(content["paragraphs"]):
            pdf.multi_cell(w=pdf.epw, text=LOREM_IPSUM, new_x="lmargin", new_y="next")
            pdf.ln()

    assert_pdf_equal(pdf, HERE / f"toc_with_extra_page_{test_number}.pdf", tmp_path)


def test_page_label():
    pdf = FPDF()

    # Test with no label style, prefix, or starting number (default behavior)
    pdf.add_page(label_style=None, label_prefix=None, label_start=None)
    assert pdf.get_page_label() == "1"
    pdf.add_page()
    assert pdf.get_page_label() == "2"

    # Test decimal numerals with no prefix and starting from 1
    pdf.add_page(label_style="D", label_prefix=None, label_start=1)
    assert pdf.get_page_label() == "1"
    pdf.add_page()
    assert pdf.get_page_label() == "2"

    # Test decimal numerals with a prefix and starting from 67
    pdf.add_page(label_style="D", label_prefix="A-", label_start=67)
    assert pdf.get_page_label() == "A-67"
    pdf.add_page()
    assert pdf.get_page_label() == "A-68"

    # Test lowercase Roman numerals starting from 1
    pdf.add_page(label_style="r", label_prefix=None, label_start=1)
    assert pdf.get_page_label() == "i"
    pdf.add_page()
    assert pdf.get_page_label() == "ii"

    # Test uppercase Roman numerals starting from 10 with prefix
    pdf.add_page(label_style="R", label_prefix="Preface-", label_start=10)
    assert pdf.get_page_label() == "Preface-X"
    pdf.add_page()
    assert pdf.get_page_label() == "Preface-XI"

    # Test uppercase letters starting from 1
    pdf.add_page(label_style="A", label_prefix=None, label_start=1)
    assert pdf.get_page_label() == "A"
    pdf.add_page()
    assert pdf.get_page_label() == "B"
    pdf.add_page()
    assert pdf.get_page_label() == "C"

    # Test uppercase letters with a prefix and starting beyond Z
    pdf.add_page(label_style="A", label_prefix="Appendix-", label_start=26)
    assert pdf.get_page_label() == "Appendix-Z"
    pdf.add_page()
    assert pdf.get_page_label() == "Appendix-AA"
    pdf.add_page()
    assert pdf.get_page_label() == "Appendix-BB"

    # Test uppercase letters after ZZ
    pdf.add_page(label_style="A", label_prefix=None, label_start=52)
    assert pdf.get_page_label() == "ZZ"
    pdf.add_page()
    assert pdf.get_page_label() == "AAA"

    # Test lowercase letters starting from 1
    pdf.add_page(label_style="a", label_prefix=None, label_start=1)
    assert pdf.get_page_label() == "a"
    pdf.add_page()
    assert pdf.get_page_label() == "b"
    pdf.add_page()
    assert pdf.get_page_label() == "c"

    # Test lowercase letters with prefix and starting beyond z
    pdf.add_page(label_style="a", label_prefix="Sec-", label_start=26)
    assert pdf.get_page_label() == "Sec-z"
    pdf.add_page()
    assert pdf.get_page_label() == "Sec-aa"
    pdf.add_page()
    assert pdf.get_page_label() == "Sec-bb"


def test_toc_no_reset_page_indices(tmp_path):  # cf. issue 1343
    class CustomFPDF(FPDF):
        def footer(self):
            self.set_y(-15)
            p(
                pdf,
                "Page %s of {nb}"
                % self.page_label_placeholder(dummy_width_string="000"),
                align="C",
            )

    pdf = CustomFPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.set_section_title_styles(TextStyle())  # Use default style
    pdf.add_page()
    pdf.set_page_label(label_style="R")
    p(pdf, "**Document title**", align="C", markdown=True)
    pdf.add_page()
    pdf.start_section("Table of Content")
    pdf.insert_toc_placeholder(
        TableOfContents().render_toc, allow_extra_pages=True, reset_page_indices=False
    )
    pdf.set_page_label(label_style="D")
    assert pdf.pages_count == 3
    page_label = pdf.pages[pdf.page].get_page_label()
    assert page_label.get_start() == 3

    for i in range(1, 100):
        if i > 1:
            pdf.add_page()
        pdf.start_section(f"Section {i}")

    assert_pdf_equal(pdf, HERE / "toc_no_reset_page_indices.pdf", tmp_path)


@pytest.mark.parametrize("label_sections", (False, True))
def test_toc_no_reset_page_indices_without_page_labels(label_sections):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    pdf.insert_toc_placeholder(
        TableOfContents().render_toc, allow_extra_pages=True, reset_page_indices=False
    )
    if label_sections:
        pdf.set_page_label(label_prefix="S-", label_style="D")
    for i in range(1, 61):
        if i > 1:
            pdf.add_page()
        pdf.start_section(f"Section {i}")
    reader = PdfReader(BytesIO(pdf.output()))
    assert len(reader.pages) == 62
    prefix = "S-" if label_sections else ""
    assert reader.page_labels[2:] == [f"{prefix}{i}" for i in range(3, 63)]
    # The page of the last section, in the ToC:
    assert f"{prefix}62" in "".join(page.extract_text() for page in reader.pages)


@pytest.mark.parametrize(
    "reset_page_indices,section_label_style",
    [(True, None), (True, "D"), (False, "D"), (True, "R"), (False, "R")],
)
def test_toc_extra_pages_defer_page_numbers_until_after_reordering(
    reset_page_indices, section_label_style
):
    class NumberedPDF(FPDF):
        def __init__(self):
            super().__init__()
            self.footer_call_count = 0

        def footer(self):
            self.footer_call_count += 1
            self.set_y(-15)
            self.set_font("Helvetica", size=8)
            label_dummy_width = "M" * 8 if section_label_style == "R" else "000"
            page_number_alias = self.page_no_placeholder(dummy_width_string="000")
            page_label_alias = self.page_label_placeholder(
                dummy_width_string=label_dummy_width
            )
            self.cell(
                w=0,
                h=10,
                text=f"Page {page_number_alias} (label {page_label_alias}) of {{nb}}",
                align="C",
            )
            self.set_font("Helvetica", size=12)

    pdf = NumberedPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    if section_label_style is not None:
        pdf.set_page_label(label_style="R")
    pdf.start_section("Test", level=0)
    pdf.insert_toc_placeholder(
        TableOfContents().render_toc,
        allow_extra_pages=True,
        reset_page_indices=reset_page_indices,
    )
    if section_label_style == "D":
        pdf.set_page_label(label_style="D")

    text = (
        "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod "
        "tempor incididunt ut labore et dolore magna aliqua."
    )
    for section_number in range(1, 56):
        if section_number > 1:
            pdf.add_page()
        pdf.start_section(f"Section {section_number}", level=1)
        p(pdf, f"Section {section_number}")
        p(pdf, text)

    page_count_before_toc_insertion = pdf.pages_count
    reader = PdfReader(BytesIO(pdf.output()))
    page_count = len(reader.pages)

    assert page_count == page_count_before_toc_insertion + 1
    assert pdf.footer_call_count == page_count
    actual_footer_page_numbers = []
    page_labels = reader.page_labels
    for page_number, page in enumerate(reader.pages, start=1):
        match = re.search(r"Page (\d+) \(label (.*?)\) of (\d+)", page.extract_text())
        assert match is not None
        actual_footer_page_numbers.append(
            (int(match.group(1)), match.group(2), int(match.group(3)))
        )

    expected_footer_page_numbers = [
        (page_number, page_labels[page_number - 1], page_count)
        for page_number in range(1, page_count + 1)
    ]

    toc_text = "\n".join(page.extract_text() for page in reader.pages[:2])
    toc_page_numbers = {
        int(section_number): page_number
        for section_number, page_number in re.findall(
            r"Section (\d+)\s+\.+\s+(\S+)", toc_text
        )
    }
    expected_toc_page_numbers = {
        section_number: page_labels[section_number + 1]
        for section_number in range(1, 56)
    }
    expected_section_pages = [section_number + 2 for section_number in range(1, 56)]
    assert pdf.footer_call_count == page_count
    assert (actual_footer_page_numbers, toc_page_numbers) == (
        expected_footer_page_numbers,
        expected_toc_page_numbers,
    )
    assert [destination.page_number for destination in pdf.links.values()] == (
        expected_section_pages
    )


def test_table_of_contents_without_extra_pages_uses_current_page_labels():
    pdf = FPDF()
    pdf.set_font("Helvetica")
    pdf.add_page()
    pdf.insert_toc_placeholder(TableOfContents().render_toc)
    pdf.start_section("Section 1")

    reader = PdfReader(BytesIO(pdf.output()))
    page = cast(PageObject, reader.pages[0])
    assert len(reader.pages) == 2
    assert re.search(
        r"Section 1\s+\.+\s+2", page.extract_text()  # pylint: disable=no-member
    )


def test_page_number_placeholders_work_without_toc():
    pdf = FPDF()
    pdf.set_font("Helvetica")
    pdf.add_page(label_style="R")
    pdf.alias_nb_pages(None)
    p(
        pdf,
        f"Page {pdf.page_no_placeholder()} " f"(label {pdf.page_label_placeholder()})",
    )

    assert isinstance(pdf.page_no(), int)
    assert isinstance(pdf.get_page_label(), str)
    page = cast(PageObject, PdfReader(BytesIO(pdf.output())).pages[0])
    page_text = page.extract_text()  # pylint: disable=no-member
    assert "Page 1 (label I)" in page_text


def test_page_number_placeholder_takes_precedence_over_overlapping_total_alias():
    pdf = FPDF()
    pdf.set_font("Helvetica")
    pdf.add_page()
    pdf.alias_nb_pages("::page-number-placeholder:")
    p(pdf, f"Page {pdf.page_no_placeholder()}")

    page = cast(PageObject, PdfReader(BytesIO(pdf.output())).pages[0])
    page_text = page.extract_text()  # pylint: disable=no-member
    assert "Page 1" in page_text
    assert "page-number-placeholder" not in page_text


def test_toc_page_number_placeholder_is_indivisible_during_line_breaking():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.insert_toc_placeholder(
        TableOfContents().render_toc,
        allow_extra_pages=True,
    )
    pdf.start_section("X" * 63)
    pdf.cell(30, 10, "Body")

    reader = PdfReader(BytesIO(pdf.output()))

    assert len(reader.pages) == 2
    toc_page = cast(PageObject, reader.pages[0])
    toc_text = toc_page.extract_text()  # pylint: disable=no-member
    assert toc_text.count("2") == 1


@pytest.mark.parametrize(
    "page_numbers,expected",
    [((1, 2), "12"), ((1, 1), "11")],
)
def test_adjacent_page_number_placeholders_keep_their_page_references(
    page_numbers, expected
):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.multi_cell(
        100,
        10,
        "".join(pdf.page_no_placeholder(page_number) for page_number in page_numbers),
    )

    reader = PdfReader(BytesIO(pdf.output()))
    page = cast(PageObject, reader.pages[1])
    page_text = page.extract_text()  # pylint: disable=no-member

    assert expected in page_text


@pytest.mark.parametrize("use_total_pages", [False, True])
def test_markdown_substitution_placeholders_are_indivisible(use_total_pages):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    if use_total_pages:
        pdf.alias_nb_pages("{nb}")
        text = "{nb}"
    else:
        text = pdf.page_no_placeholder()
    pdf.multi_cell(10, 10, text, markdown=True)

    reader = PdfReader(BytesIO(pdf.output()))

    assert len(reader.pages) == 1
    page = cast(PageObject, reader.pages[0])
    page_text = page.extract_text()  # pylint: disable=no-member
    assert page_text.count("1") == 1


@pytest.mark.parametrize(
    "page_label,warning_message",
    [(False, "The page number '10' is wider"), (True, "The page label '10' is wider")],
)
def test_page_number_placeholders_warn_when_value_exceeds_reserved_width(
    page_label, warning_message
):
    pdf = FPDF()
    pdf.set_font("Helvetica")
    for _ in range(10):
        pdf.add_page()
    if page_label:
        pdf.set_page_label(label_style="D", label_start=10)
    placeholder = (
        pdf.page_label_placeholder if page_label else pdf.page_no_placeholder
    )(page_number=10, dummy_width_string="0")
    p(pdf, placeholder)

    with pytest.warns(UserWarning, match=warning_message):
        pdf.output()


def test_page_number_placeholder_rejects_invalid_target_and_empty_width():
    pdf = FPDF()
    pdf.add_page()

    with pytest.raises(ValueError, match="existing page"):
        pdf.page_no_placeholder(page_number=2)
    with pytest.raises(ValueError, match="must not be empty"):
        pdf.page_label_placeholder(dummy_width_string="")


def test_output_without_text_substitutions():
    pdf = FPDF()
    pdf.alias_nb_pages(None)
    pdf.set_font("Helvetica")
    pdf.add_page()
    p(pdf, "No page number placeholders here")

    reader = PdfReader(BytesIO(pdf.output()))
    page = cast(PageObject, reader.pages[0])
    page_text = page.extract_text()  # pylint: disable=no-member
    assert "No page number placeholders here" in page_text


@pytest.mark.parametrize(
    "label_style,expected_character",
    [("D", "8"), ("R", "M"), ("r", "m"), ("A", "W"), ("a", "w")],
)
def test_toc_page_label_dummy_width_for_large_page_counts(
    label_style, expected_character
):
    pdf = FPDF()
    pdf.set_font("Helvetica")
    pdf.add_page(label_style=label_style, label_prefix="Section-")

    dummy_width = TableOfContents()._get_page_label_dummy_width(  # pylint: disable=protected-access
        pdf, 1, 10_002
    )

    assert dummy_width.startswith("Section-")
    assert dummy_width.endswith(
        expected_character * (len(dummy_width) - len("Section-"))
    )


def test_toc_page_label_dummy_width_without_counter():
    pdf = FPDF()
    pdf.set_font("Helvetica")
    pdf.add_page(label_prefix="Appendix-")

    assert (
        TableOfContents()._get_page_label_dummy_width(  # pylint: disable=protected-access
            pdf, 1, 10_002
        )
        == "Appendix-"
    )


def test_footer_leaking_style_on_toc(tmp_path):
    class CustomFPDF(FPDF):
        def footer(self):
            self.set_y(-15)
            self.set_font("Helvetica", size=8)
            self.cell(
                w=0,
                text=f"PAGE {self.page_label_placeholder(dummy_width_string='000')}",
                align="C",
            )

    pdf = CustomFPDF()
    pdf.set_font("Helvetica", size=16)
    pdf.set_section_title_styles(TextStyle())  # Use default style
    pdf.add_page()
    pdf.set_page_label(label_style="R")
    pdf.insert_toc_placeholder(TableOfContents().render_toc, allow_extra_pages=True)
    pdf.set_page_label(label_style="D")
    for i in range(1, 100):
        if i > 1:
            pdf.add_page()
        pdf.start_section(f"Section {i}")
    assert_pdf_equal(pdf, HERE / "footer_leaking_style_on_toc.pdf", tmp_path)


def test_multi_cell_dry_run_not_increasing_toc_inserted_pages(tmp_path):
    def render_toc_dry_run(pdf, outline):
        pdf.y += 50
        pdf.set_font("Helvetica", size=16)
        pdf.underline = True
        p(pdf, "Table of contents:")
        pdf.underline = False
        pdf.y = pdf.page_break_trigger - (16 + 12) / pdf.k  # Provoke a page break
        pdf.set_font("Courier", size=12)
        for section in outline:
            link = pdf.add_link(page=section.page_number)
            # Dry run to calculate height (to put e.g. a multiline heading to same page)
            h = p(
                pdf,
                f"{' ' * section.level * 2} {section.name} {'.' * (60 - section.level * 2 - len(section.name))} {section.page_number}",
                align="C",
                dry_run=True,
                link=link,
                output=MethodReturnValue.HEIGHT,
            )
            if pdf.y + h > pdf.page_break_trigger:
                pdf.add_page()
            # Normal run
            p(
                pdf,
                f"{' ' * section.level * 2} {section.name} {'.' * (60 - section.level * 2 - len(section.name))} {section.page_number}",
                align="C",
                link=link,
            )

    pdf = FPDF()
    pdf.set_font("Helvetica")

    pdf.add_page()
    pdf.set_y(50)
    pdf.set_font(size=40)
    p(pdf, "Doc Title", align="C")

    pdf.set_font(size=12)
    pdf.add_page()
    pdf.insert_toc_placeholder(render_toc_dry_run, allow_extra_pages=True)

    insert_test_content(pdf)
    assert_pdf_equal(
        pdf, HERE / "multi_cell_dry_run_not_increasing_toc_inserted_pages.pdf", tmp_path
    )


def test_last_gstate_leaking_into_toc(tmp_path):
    def render_toc_simple(pdf, outline):
        for section in outline:
            link = pdf.add_link(page=section.page_number)
            pdf.multi_cell(
                w=pdf.epw,
                text=f"{' ' * section.level * 2} {section.name} {'.' * (60 - section.level * 2 - len(section.name))} {section.page_number}",
                link=link,
                new_x="LMARGIN",
                new_y="NEXT",
            )

    pdf = FPDF()
    pdf.set_font("Helvetica")

    pdf.add_page()
    p(pdf, "Doc Title", align="C")

    pdf.add_page()
    pdf.insert_toc_placeholder(render_toc_simple, allow_extra_pages=True)

    insert_test_content(pdf)
    assert_pdf_equal(pdf, HERE / "last_gstate_leaking_into_toc.pdf", tmp_path)


@pytest.mark.parametrize("unit", ("mm", "pt", "cm", "in"))
def test_toc_default_level_indent_does_not_depend_on_the_unit(unit):
    pdf = FPDF(unit=unit)
    pdf.set_font("helvetica")
    pdf.add_page()
    pdf.insert_toc_placeholder(TableOfContents().render_toc)
    pdf.start_section("Chapter")
    pdf.start_section("Section", level=1)
    lefts = {}

    def visitor(text, _cm, tm, _font, _size):
        if text.strip() in ("Chapter", "Section"):
            lefts.setdefault(text.strip(), tm[4])

    page = PdfReader(BytesIO(pdf.output())).pages[0]
    page.extract_text(visitor_text=visitor)  # pylint: disable=no-member
    assert lefts["Section"] - lefts["Chapter"] == pytest.approx(
        7.5 * 72 / 25.4, abs=0.01
    )


def test_start_section_destination_after_page_break():
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.set_section_title_styles(TextStyle("Helvetica", "B", 24))
    pdf.add_page(orientation="landscape")
    pdf.set_y(-pdf.b_margin - 5)  # not enough space left for the title
    pdf.start_section("Title")
    assert pdf.page == 2
    assert pdf.w > pdf.h, "the new page must keep the orientation"
    reader = PdfReader(BytesIO(pdf.output()))
    assert "Title" in reader.pages[1].extract_text()  # pylint: disable=no-member
    destination = reader.outline[0]
    assert reader.get_destination_page_number(destination) == 1
    assert destination.top == pytest.approx(pdf.h_pt - pdf.t_margin * pdf.k, abs=0.01)


@pytest.mark.parametrize("char_spacing", (-2.78, -4))
def test_toc_with_negative_char_spacing(char_spacing):
    "The dots do not move forward: they can not fill the line"
    pdf = FPDF(unit="pt")
    pdf.set_font("Helvetica", size=10)
    pdf.add_page()
    pdf.set_char_spacing(char_spacing)
    pdf.insert_toc_placeholder(TableOfContents().render_toc)
    pdf.start_section("Title")
    pdf.set_compression(False)
    assert b"..." not in pdf.output()


@pytest.mark.parametrize("orientation", ("portrait", "landscape"))
@pytest.mark.parametrize("allow_extra_pages", (False, True))
def test_toc_uses_the_format_of_its_page(orientation, allow_extra_pages):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.set_auto_page_break(True, margin=10)
    pdf.add_page(orientation=orientation, format=(100, 120))
    width, height = pdf.pages[1].dimensions()
    pdf.insert_toc_placeholder(
        TableOfContents().render_toc,
        pages=1 if allow_extra_pages else 2,
        allow_extra_pages=allow_extra_pages,
    )
    for i in range(20):  # the ToC needs 2 pages
        pdf.start_section(f"Section {i}")
    positions = []

    def visitor(text, _cm, tm, _font, _size):
        if text.strip():
            positions.append((tm[4], tm[5]))

    pages = PdfReader(BytesIO(pdf.output())).pages
    assert len(pages) == 3
    for page in pages:
        assert page.mediabox[2:] == pytest.approx((width, height), abs=0.01)
        page.extract_text(visitor_text=visitor)
    assert len(positions) >= 20
    assert all(0 < x < width and 0 < y < height for x, y in positions)


def test_toc_extra_pages_update_page_of_alt_text():
    pdf = FPDF()
    pdf.set_font("Helvetica", size=20)
    pdf.set_section_title_styles(TextStyle("Helvetica", "B", 20))
    pdf.add_page()
    pdf.insert_toc_placeholder(TableOfContents().render_toc, allow_extra_pages=True)
    for i in range(60):
        pdf.start_section(f"Section {i}")
    pdf.image(HERE / "../image/image_types/circle.bmp", w=20, alt_text="A circle")
    reader = PdfReader(BytesIO(pdf.output()))
    document = reader.root_object["/StructTreeRoot"]["/K"][0].get_object()
    title, image = [elem.get_object() for elem in document["/K"][-2:]]
    assert title["/T"] == "Section 59"
    assert image["/Alt"] == "A circle"
    assert reader.get_page_number(title["/Pg"]) == len(reader.pages) - 1
    assert reader.get_page_number(image["/Pg"]) == len(reader.pages) - 1


def test_start_section_page_break_uses_title_font():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.set_section_title_styles(TextStyle("Courier", "B", 24))
    pdf.set_y(-pdf.b_margin - 10)  # enough space left for one line of the title
    # This title fits on one line in the current font, but not in its own:
    pdf.start_section("Results of the second experiment in 2025")
    assert pdf.page == 2
    reader = PdfReader(BytesIO(pdf.output()))
    first_page, second_page = [page.extract_text() for page in reader.pages]
    assert first_page == ""
    assert "Results of the second" in second_page
    assert reader.get_destination_page_number(reader.outline[0]) == 1
