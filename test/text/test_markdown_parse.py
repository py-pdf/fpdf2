# pylint: disable=protected-access
import pytest

from fpdf import FPDF
from fpdf.line_break import Fragment

PDF = FPDF()
GSTATE = PDF._get_current_graphics_state()
GSTATE_B = GSTATE.copy()
GSTATE_B.font_style = "B"
GSTATE_I = GSTATE.copy()
GSTATE_I.font_style = "I"
GSTATE_S = GSTATE.copy()
GSTATE_S.strikethrough = True
GSTATE_U = GSTATE.copy()
GSTATE_U.underline = True
GSTATE_BI = GSTATE.copy()
GSTATE_BI.font_style = "BI"


def merge_fragments(fragments):
    """
    Helper function for testing the escaping characters
    Will merge fragments that have different characters but same fragment.graphics_state
    and same fragment.k and same fragment.link.
    Example Input:
    (
    Fragment(characters=['a'], graphics_state={000}, k=1, link=None),
    Fragment(characters=['b'], graphics_state={000}, k=1, link=None)
    )
    Example Output:
    (Fragment(characters=['a', 'b'], graphics_state={000}, k=1, link=None))
    """
    if not fragments:
        return []

    merged_fragments = []
    current_fragment = fragments[0]

    for fragment in fragments[1:]:
        if (
            fragment.graphics_state == current_fragment.graphics_state
            and fragment.k == current_fragment.k
            and fragment.link == current_fragment.link
        ):
            current_fragment.characters.extend(fragment.characters)
        else:
            merged_fragments.append(current_fragment)
            current_fragment = fragment

    merged_fragments.append(current_fragment)

    return tuple(merged_fragments)


def test_markdown_parse_simple_ok():
    frags = tuple(
        FPDF()._parse_chars(
            "**bold**, __italics__, ~~strikethrough~~ and --underlined--", True
        )
    )
    expected = (
        Fragment("bold", GSTATE_B, k=PDF.k),
        Fragment(", ", GSTATE, k=PDF.k),
        Fragment("italics", GSTATE_I, k=PDF.k),
        Fragment(", ", GSTATE, k=PDF.k),
        Fragment("strikethrough", GSTATE_S, k=PDF.k),
        Fragment(" and ", GSTATE, k=PDF.k),
        Fragment("underlined", GSTATE_U, k=PDF.k),
    )
    assert frags == expected


def test_markdown_parse_simple_ok_escaped():
    frags = merge_fragments(
        tuple(
            FPDF()._parse_chars(
                "\\**bold\\**, \\__italics\\__ and \\--underlined\\-- escaped", True
            )
        )
    )
    expected = (
        Fragment("**bold**, __italics__ and --underlined-- escaped", GSTATE, k=PDF.k),
    )
    assert frags == expected
    frags = merge_fragments(
        tuple(
            FPDF()._parse_chars(
                r"raw \**bold\**, \__italics\__ and \--underlined\-- escaped", True
            )
        )
    )
    expected = (
        Fragment(
            "raw **bold**, __italics__ and --underlined-- escaped", GSTATE, k=PDF.k
        ),
    )
    assert frags == expected
    frags = tuple(FPDF()._parse_chars("escape *\\*between marker*\\*", True))
    expected = (Fragment("escape *\\*between marker*\\*", GSTATE, k=PDF.k),)
    assert frags == expected
    frags = tuple(FPDF()._parse_chars("escape **\\after marker**\\", True))
    expected = (
        Fragment("escape ", GSTATE, k=PDF.k),
        Fragment("\\after marker", GSTATE_B, k=PDF.k),
        Fragment("\\", GSTATE, k=PDF.k),
    )
    assert frags == expected


def test_markdown_parse_strikethrough_escaped():
    frags = merge_fragments(tuple(FPDF()._parse_chars("\\~~strike\\~~", True)))
    expected = (Fragment("~~strike~~", GSTATE, k=PDF.k),)
    assert frags == expected


def test_markdown_unrelated_escape():
    frags = merge_fragments(
        tuple(FPDF()._parse_chars("unrelated \\ escape \\**bold\\**", True))
    )
    expected = (Fragment("unrelated \\ escape **bold**", GSTATE, k=PDF.k),)
    assert frags == expected

    frags = merge_fragments(
        tuple(FPDF()._parse_chars("unrelated \\\\ double escape \\**bold\\**", True))
    )
    expected = (Fragment("unrelated \\ double escape **bold**", GSTATE, k=PDF.k),)
    assert frags == expected

    frags = merge_fragments(
        tuple(FPDF()._parse_chars("unrelated \\\\\\ triple escape \\**bold\\**", True))
    )
    expected = (Fragment("unrelated \\\\ triple escape **bold**", GSTATE, k=PDF.k),)
    assert frags == expected

    frags = merge_fragments(
        tuple(
            FPDF()._parse_chars(
                "unrelated \\\\\\\\ quadruple escape \\**bold\\**", True
            )
        )
    )
    expected = (Fragment("unrelated \\\\ quadruple escape **bold**", GSTATE, k=PDF.k),)
    assert frags == expected

    frags = merge_fragments(
        tuple(
            FPDF()._parse_chars(
                "unrelated \\\\\\\\\\ quintuple escape \\**bold\\**", True
            )
        )
    )
    expected = (
        Fragment("unrelated \\\\\\ quintuple escape **bold**", GSTATE, k=PDF.k),
    )
    assert frags == expected


def test_markdown_parse_multiple_escape():
    frags = merge_fragments(
        tuple(FPDF()._parse_chars("\\\\**bold\\\\** double escaped", True))
    )
    expected = (
        Fragment("\\", GSTATE, k=PDF.k),
        Fragment("bold\\", GSTATE_B, k=PDF.k),
        Fragment(" double escaped", GSTATE, k=PDF.k),
    )
    assert frags == expected

    frags = merge_fragments(
        tuple(FPDF()._parse_chars("\\\\\\**triple bold\\\\\\** escaped", True))
    )
    expected = (Fragment("\\**triple bold\\** escaped", GSTATE, k=PDF.k),)
    assert frags == expected

    frags = merge_fragments(
        tuple(FPDF()._parse_chars("\\\\\\\\**quadruple bold\\\\\\\\** escaped", True))
    )
    expected = (
        Fragment("\\\\", GSTATE, k=PDF.k),
        Fragment("quadruple bold\\\\", GSTATE_B, k=PDF.k),
        Fragment(" escaped", GSTATE, k=PDF.k),
    )
    assert frags == expected

    frags = merge_fragments(
        tuple(
            FPDF()._parse_chars("\\\\\\\\\\**quintuple bold\\\\\\\\\\** escaped", True)
        )
    )
    expected = (Fragment("\\\\**quintuple bold\\\\** escaped", GSTATE, k=PDF.k),)
    assert frags == expected

    frags = merge_fragments(
        tuple(
            FPDF()._parse_chars(
                "\\\\\\\\\\\\**sextuple bold\\\\\\\\\\\\** escaped", True
            )
        )
    )
    expected = (
        Fragment("\\\\\\", GSTATE, k=PDF.k),
        Fragment("sextuple bold\\\\\\", GSTATE_B, k=PDF.k),
        Fragment(" escaped", GSTATE, k=PDF.k),
    )
    assert frags == expected


def test_markdown_parse_overlapping():
    frags = tuple(FPDF()._parse_chars("**bold __italics__**", True))
    expected = (
        Fragment("bold ", GSTATE_B, k=PDF.k),
        Fragment("italics", GSTATE_BI, k=PDF.k),
    )
    assert frags == expected


def test_markdown_parse_overlapping_escaped():
    frags = merge_fragments(
        tuple(FPDF()._parse_chars("**bold \\__italics\\__**", True))
    )
    expected = (Fragment("bold __italics__", GSTATE_B, k=PDF.k),)
    assert frags == expected


def test_markdown_parse_crossing_markers():
    frags = merge_fragments(
        tuple(FPDF()._parse_chars("**bold __and** italics__", True))
    )
    expected = (
        Fragment("bold ", GSTATE_B, k=PDF.k),
        Fragment("and", GSTATE_BI, k=PDF.k),
        Fragment(" italics", GSTATE_I, k=PDF.k),
    )
    assert frags == expected


def test_markdown_parse_crossing_markers_escaped():
    frags = merge_fragments(
        tuple(FPDF()._parse_chars("**bold __and\\** italics__", True))
    )
    expected = (
        Fragment("bold ", GSTATE_B, k=PDF.k),
        Fragment("and** italics", GSTATE_BI, k=PDF.k),
    )
    assert frags == expected


def test_markdown_parse_unterminated():
    frags = merge_fragments(tuple(FPDF()._parse_chars("**bold __italics__", True)))
    expected = (
        Fragment("bold ", GSTATE_B, k=PDF.k),
        Fragment("italics", GSTATE_BI, k=PDF.k),
    )
    assert frags == expected


def test_markdown_parse_unterminated_escaped():
    frags = merge_fragments(tuple(FPDF()._parse_chars("**bold\\** __italics__", True)))
    expected = (
        Fragment("bold** ", GSTATE_B, k=PDF.k),
        Fragment("italics", GSTATE_BI, k=PDF.k),
    )
    assert frags == expected


def test_markdown_parse_line_of_markers():
    frags = merge_fragments(tuple(FPDF()._parse_chars("*** woops", True)))
    expected = (Fragment("*** woops", GSTATE, k=PDF.k),)
    assert frags == expected
    frags = merge_fragments(tuple(FPDF()._parse_chars("----------", True)))
    expected = (Fragment("----------", GSTATE, k=PDF.k),)
    assert frags == expected
    frags = tuple(FPDF()._parse_chars("****BOLD**", True))
    expected = (Fragment("****BOLD", GSTATE, k=PDF.k),)
    assert frags == expected
    frags = merge_fragments(tuple(FPDF()._parse_chars("\\****BOLD**\\**", True)))
    expected = (
        Fragment("**", GSTATE, k=PDF.k),
        Fragment("BOLD", GSTATE_B, k=PDF.k),
        Fragment("**", GSTATE, k=PDF.k),
    )
    assert frags == expected
    frags = merge_fragments(tuple(FPDF()._parse_chars("* **BOLD**", True)))
    expected = (
        Fragment("* ", GSTATE, k=PDF.k),
        Fragment("BOLD", GSTATE_B, k=PDF.k),
    )
    assert frags == expected


def test_markdown_parse_line_of_markers_escaped():
    frags = merge_fragments(tuple(FPDF()._parse_chars("\\****BOLD**", True)))
    expected = (
        Fragment("**", GSTATE, k=PDF.k),
        Fragment("BOLD", GSTATE_B, k=PDF.k),
    )
    assert frags == expected
    frags = merge_fragments(tuple(FPDF()._parse_chars("*\\***BOLD**", True)))
    expected = (Fragment("****BOLD", GSTATE, k=PDF.k),)
    assert frags == expected


def test_markdown_parse_newline_after_markdown_link():  # issue 916
    text = "[fpdf2](https://py-pdf.github.io/fpdf2/)\nGo visit it!"
    frags = merge_fragments(tuple(FPDF()._parse_chars(text, True)))
    gstate_link = GSTATE.copy()
    gstate_link.underline = True
    expected = (
        Fragment(
            "fpdf2",
            gstate_link,
            k=PDF.k,
            link="https://py-pdf.github.io/fpdf2/",
        ),
        Fragment("\nGo visit it!", GSTATE, k=PDF.k),
    )
    assert frags == expected


@pytest.mark.parametrize(
    "destination",
    [
        'https://py-pdf.github.io/fpdf2/ "fpdf2 docs"',
        "https://py-pdf.github.io/fpdf2/ 'fpdf2 docs'",
        " https://py-pdf.github.io/fpdf2/ ",
        "<https://py-pdf.github.io/fpdf2/>",
        '<https://py-pdf.github.io/fpdf2/> "Docs (latest)"',
        'https://py-pdf.github.io/fpdf2/ "See ) here"',
        'https://py-pdf.github.io/fpdf2/ "See ( here"',
        "https://py-pdf.github.io/fpdf2/ ':-)'",
        "https://py-pdf.github.io/fpdf2/ (Guide)",
    ],
)
def test_markdown_parse_link_destination_without_title(destination):
    frags = tuple(FPDF()._parse_chars(f"[fpdf2]({destination})", True))
    assert [frag.link for frag in frags] == ["https://py-pdf.github.io/fpdf2/"]


@pytest.mark.parametrize("title", ['"See ) here"', "':-('", "(Guide)"])
def test_markdown_parse_text_after_link_with_title(title):
    frags = tuple(FPDF()._parse_chars(f"[a](https://x.org/a_(b) {title}) (c)", True))
    assert [(frag.string, frag.link) for frag in frags] == [
        ("a", "https://x.org/a_(b)"),
        (" (c)", None),
    ]


def test_markdown_parse_trailing_escape():
    frags = merge_fragments(tuple(FPDF()._parse_chars("trailing \\\\", True)))
    expected = (Fragment("trailing \\\\", GSTATE, k=PDF.k),)
    assert frags == expected


def test_markdown_parse_escape_non_marker():
    frags = merge_fragments(tuple(FPDF()._parse_chars(r"\a", True)))
    expected = (Fragment(r"\a", GSTATE, k=PDF.k),)
    assert frags == expected


def test_markdown_parse_escape_before_marker_odd_even():
    frags = tuple(FPDF()._parse_chars("\\\\**bold**", True))
    expected = (
        Fragment("\\", GSTATE, k=PDF.k),
        Fragment("bold", GSTATE_B, k=PDF.k),
    )
    assert frags == expected

    frags = tuple(FPDF()._parse_chars("\\**bold**", True))
    expected = (
        Fragment("**", GSTATE, k=PDF.k),
        Fragment("bold", GSTATE, k=PDF.k),
    )
    assert frags == expected


def test_markdown_parse_marker_adjacency():
    frags = merge_fragments(tuple(FPDF()._parse_chars("a***b", True)))
    expected = (Fragment("a***b", GSTATE, k=PDF.k),)
    assert frags == expected

    frags = tuple(FPDF()._parse_chars("**bold***", True))
    expected = (Fragment("bold***", GSTATE_B, k=PDF.k),)
    assert frags == expected


def test_markdown_parse_across_newline():
    frags = tuple(FPDF()._parse_chars("**bold\nstill**", True))
    expected = (Fragment("bold\nstill", GSTATE_B, k=PDF.k),)
    assert frags == expected


def test_markdown_parse_nested_combinations():
    frags = tuple(FPDF()._parse_chars("**bold --under--**", True))
    gstate_bu = GSTATE.copy()
    gstate_bu.font_style = "B"
    gstate_bu.underline = True
    expected = (
        Fragment("bold ", GSTATE_B, k=PDF.k),
        Fragment("under", gstate_bu, k=PDF.k),
    )
    assert frags == expected

    frags = tuple(FPDF()._parse_chars("~~strike __ital__~~", True))
    gstate_si = GSTATE_S.copy()
    gstate_si.font_style = "I"
    expected = (
        Fragment("strike ", GSTATE_S, k=PDF.k),
        Fragment("ital", gstate_si, k=PDF.k),
    )
    assert frags == expected


def test_markdown_parse_link_variations():
    frags = tuple(FPDF()._parse_chars("[go](2)", True))
    assert len(frags) == 1
    assert "".join(frags[0].characters) == "go"
    assert isinstance(frags[0].link, int)
    assert frags[0].graphics_state.underline is True

    frags = tuple(FPDF()._parse_chars("[**bold**](https://example.com)", True))
    assert len(frags) == 1
    assert "".join(frags[0].characters) == "bold"
    assert frags[0].graphics_state.underline is True
    assert frags[0].graphics_state.font_style == "B"
    assert frags[0].link == "https://example.com"

    frags = tuple(FPDF()._parse_chars("[**bold** normal](url)", True))
    assert ["".join(frag.characters) for frag in frags] == ["bold", " normal"]
    assert [frag.graphics_state.font_style for frag in frags] == ["B", ""]
    assert all(frag.link == "url" for frag in frags)

    frags = merge_fragments(tuple(FPDF()._parse_chars("[**bold](url)", True)))
    assert len(frags) == 1
    assert "".join(frags[0].characters) == "**bold"
    assert frags[0].graphics_state.font_style == ""
    assert frags[0].link == "url"

    for text in ("[***a**b](url)", "[**a***b](url)"):
        frags = merge_fragments(tuple(FPDF()._parse_chars(text, True)))
        assert len(frags) == 1
        assert "".join(frags[0].characters) == text[1:-6]
        assert frags[0].graphics_state.font_style == ""
        assert frags[0].link == "url"

    frags = tuple(FPDF()._parse_chars("[x](url)**y**", True))
    assert len(frags) == 2
    assert "".join(frags[0].characters) == "x"
    assert frags[0].graphics_state.underline is True
    assert frags[0].link == "url"
    assert "".join(frags[1].characters) == "y"
    assert frags[1].graphics_state.font_style == "B"

    frags = tuple(FPDF()._parse_chars("\\[x](url)", True))
    expected = (
        Fragment("\\", GSTATE, k=PDF.k),
        Fragment("x", GSTATE_U, k=PDF.k, link="url"),
    )
    assert frags == expected
    assert frags[1].link == "url"


def test_markdown_parse_escaped_markers_inside_link():  # issue 1847
    # Escaping markdown markers inside a link must consume the escape
    # backslashes, exactly as it does outside of a link, instead of leaving
    # them as literal backslashes in the rendered text.
    frags = merge_fragments(
        tuple(
            FPDF()._parse_chars("[\\**Issue\\** 1844](https://example.com/1844)", True)
        )
    )
    assert len(frags) == 1
    assert "".join(frags[0].characters) == "**Issue** 1844"
    assert frags[0].link == "https://example.com/1844"
    assert frags[0].graphics_state.font_style == ""
    assert frags[0].graphics_state.underline is True

    # A doubled backslash inside a link collapses to a single literal
    # backslash, just like outside of a link.
    frags = tuple(FPDF()._parse_chars("[a\\\\b](url)", True))
    assert len(frags) == 1
    assert "".join(frags[0].characters) == "a\\b"


@pytest.mark.parametrize("marker", ["**", "__", "--", "~~"])
@pytest.mark.parametrize("escape_count", [1, 2, 3, 4])
@pytest.mark.parametrize("balanced", [False, True])
def test_markdown_link_escaped_marker_adjacency(marker, escape_count, balanced):
    pdf = FPDF()
    pdf.MARKDOWN_LINK_UNDERLINE = False
    label = "\\" * escape_count + marker * 2 + "Z"
    if balanced:
        label += marker
    frags = tuple(pdf._parse_chars(f"[{label}](url) tail", True))
    linked = [frag for frag in frags if frag.link == "url"]
    active = balanced and escape_count % 2 == 1
    expected = "\\" * (escape_count // 2) + marker * (1 if active else 2) + "Z"
    if balanced and not active:
        expected += marker
    assert "".join(frag.string for frag in linked) == expected
    for frag in linked:
        styled = active and "Z" in frag.string
        assert frag.font_style == (
            "B"
            if styled and marker == "**"
            else "I" if styled and marker == "__" else ""
        )
        assert frag.underline == (styled and marker == "--")
        assert frag.strikethrough == (styled and marker == "~~")
    assert frags[-1].string == " tail"
    assert frags[-1].font_style == ""
    assert not frags[-1].underline
    assert not frags[-1].strikethrough


@pytest.mark.parametrize(
    "url",
    [
        "https://en.wikipedia.org/wiki/Python_(programming_language)",
        "https://example.com/a_(b)/c_(d)",
    ],
)
def test_markdown_link_with_parentheses_in_url(url):
    frags = tuple(FPDF()._parse_chars(f"[Python]({url}) (tail)", True))
    assert "".join(frag.string for frag in frags if frag.link == url) == "Python"
    assert "".join(frag.string for frag in frags if not frag.link) == " (tail)"


@pytest.mark.parametrize(
    "markdown,link_text",
    (
        ("[see [1]](https://py-pdf.github.io/fpdf2/)", "see [1]"),
        ("[[1]](https://py-pdf.github.io/fpdf2/)", "[1]"),
        ("[a [b] c [d]](https://py-pdf.github.io/fpdf2/)", "a [b] c [d]"),
    ),
)
def test_markdown_parse_link_text_with_brackets(markdown, link_text):
    pdf = FPDF()
    pdf.set_font("helvetica")
    frags = merge_fragments(tuple(pdf._parse_chars(markdown, True)))
    assert [("".join(frag.characters), frag.link) for frag in frags] == [
        (link_text, "https://py-pdf.github.io/fpdf2/")
    ]
