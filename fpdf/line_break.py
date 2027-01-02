"""
Routines for organizing lines and larger blocks of text, with manual and
automatic line wrapping.

The contents of this module are internal to fpdf2, and not part of the public API.
They may change at any time without prior warning or any deprecation period,
in non-backward-compatible ways.

Usage documentation at: <https://py-pdf.github.io/fpdf2/LineBreaks.html>
"""

import warnings
from collections import defaultdict
from itertools import groupby, takewhile
from operator import itemgetter
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    NamedTuple,
    Optional,
    Protocol,
    Sequence,
    cast,
)
from unicodedata import bidirectional, category
from uuid import uuid4

from fpdf.drawing_primitives import DeviceCMYK, DeviceGray, DeviceRGB

from .bidi import LINE_END_CLASSES, reorder_by_level
from .enums import Align, CharVPos, TextMode, WrapMode
from .errors import FPDFException
from .fonts import CoreFont, TTFFont
from .graphics_state import GraphicsState
from .util import FloatTolerance, escape_parens

StateStackType = GraphicsState


class PageNumberTarget(Protocol):
    def index(self) -> int: ...  # pragma: no cover  # pragma: no branch

    def get_label(self) -> str: ...  # pragma: no cover  # pragma: no branch


SOFT_HYPHEN = "\u00ad"
HYPHEN = "\u002d"
SPACE = " "
BREAKING_SPACE_SYMBOLS = [
    " ",
    "\u200b",  # | ZERO WIDTH SPACE
    "\u2000",  # | EN QUAD
    "\u2001",  # | EM QUAD
    "\u2002",  # | EN SPACE
    "\u2003",  # | EM SPACE
    "\u2004",  # | THREE-PER-EM SPACE
    "\u2005",  # | FOUR-PER-EM SPACE
    "\u2006",  # | SIX-PER-EM SPACE
    "\u2008",  # | PUNCTUATION SPACE
    "\u2009",  # | THIN SPACE
    "\u200a",  # | HAIR SPACE
    "\u205f",  # | MEDIUM MATHEMATICAL SPACE
    "\u3000",  # | IDEOGRAPHIC SPACE
    "\u0009",  # | TAB
]
BREAKING_SPACE_SYMBOLS_STR = "".join(BREAKING_SPACE_SYMBOLS)
NBSP = "\u00a0"
NEWLINE = "\n"
FORM_FEED = "\u000c"
WORD_END_SYMBOLS_STR = BREAKING_SPACE_SYMBOLS_STR + SOFT_HYPHEN + NEWLINE + FORM_FEED
# A running sum of character widths differs from the measured width of the
# whole text only by float rounding, far below this.
SUMMED_WIDTH_MARGIN = 1e-6
# How many characters are shaped together to find whether the next one fits.
LOOK_AHEAD = 20


class Fragment:
    """
    A fragment of text with font/size/style and other associated information.
    """

    def __init__(
        self,
        characters: list[str] | str,
        graphics_state: StateStackType,
        k: float,
        link: Optional[int | str] = None,
    ) -> None:
        if isinstance(characters, str):
            self.characters = list(characters)
        else:
            self.characters = characters
        self.graphics_state = graphics_state
        self.k = k
        self.link = link
        # named destinations to set where the first character of this fragment is rendered
        self.anchors: Sequence[str] = ()
        # set by render_pdf_text(), as /ActualText requires PDF 1.5
        self.has_actual_text = False

    def __repr__(self) -> str:
        return (
            f"Fragment(characters={self.characters},"
            f" graphics_state={self.graphics_state},"
            f" k={self.k}, link={self.link})"
        )

    def clone(
        self, characters: list[str] | str = "", link: Optional[int | str] = None
    ) -> "Fragment":
        return self.__class__(
            characters=characters,
            graphics_state=self.graphics_state,
            k=self.k,
            link=link,
        )

    @property
    def font(self) -> CoreFont | TTFFont:
        if TYPE_CHECKING:
            assert self.graphics_state.current_font is not None
        return self.graphics_state.current_font

    @font.setter
    def font(self, v: CoreFont | TTFFont) -> None:
        self.graphics_state.current_font = v

    @property
    def is_ttf_font(self) -> bool:
        return self.font is not None and self.font.type == "TTF"

    @property
    def font_style(self) -> str:
        return self.graphics_state.font_style

    @property
    def font_family(self) -> str:
        return self.graphics_state.font_family

    @property
    def font_size_pt(self) -> float:
        size = self.graphics_state.font_size_pt
        vpos = self.graphics_state.char_vpos
        if vpos == CharVPos.SUB:
            size *= self.graphics_state.sub_scale
        elif vpos == CharVPos.SUP:
            size *= self.graphics_state.sup_scale
        elif vpos == CharVPos.NOM:
            size *= self.graphics_state.nom_scale
        elif vpos == CharVPos.DENOM:
            size *= self.graphics_state.denom_scale
        return size

    @property
    def font_size(self) -> float:
        return self.graphics_state.font_size_pt / self.k

    @property
    def font_stretching(self) -> float:
        return self.graphics_state.font_stretching

    @property
    def char_spacing(self) -> float:
        return self.graphics_state.char_spacing

    @property
    def text_mode(self) -> TextMode:
        return self.graphics_state.text_mode

    @property
    def underline(self) -> bool:
        return self.graphics_state.underline

    @property
    def strikethrough(self) -> bool:
        return self.graphics_state.strikethrough

    @property
    def draw_color(self) -> Optional[DeviceRGB | DeviceGray | DeviceCMYK]:
        return self.graphics_state.draw_color

    @property
    def fill_color(self) -> Optional[DeviceRGB | DeviceGray | DeviceCMYK]:
        return self.graphics_state.fill_color

    @property
    def text_color(self) -> Optional[DeviceRGB | DeviceGray | DeviceCMYK]:
        return self.graphics_state.text_color

    @property
    def line_width(self) -> float:
        return self.graphics_state.line_width

    @property
    def char_vpos(self) -> CharVPos:
        return self.graphics_state.char_vpos

    @property
    def lift(self) -> float:
        vpos = self.graphics_state.char_vpos
        if vpos == CharVPos.SUB:
            lift: float = self.graphics_state.sub_lift
        elif vpos == CharVPos.SUP:
            lift = self.graphics_state.sup_lift
        elif vpos == CharVPos.NOM:
            lift = self.graphics_state.nom_lift
        elif vpos == CharVPos.DENOM:
            lift = self.graphics_state.denom_lift
        else:
            lift = 0.0
        return lift * self.graphics_state.font_size_pt

    @property
    def string(self) -> str:
        return "".join(self.characters)

    @property
    def width(self) -> float:
        return self.get_width()

    @property
    def text_shaping_parameters(self) -> Optional[dict[str, Any]]:
        return self.graphics_state.text_shaping

    @property
    def fragment_level(self) -> int:
        "Bidi embedding level: even for left-to-right text, odd for right-to-left"
        return (self.text_shaping_parameters or {}).get("fragment_level") or 0

    @property
    def paragraph_level(self) -> Optional[int]:
        "Bidi embedding level of the whole text, None if it was not split by level"
        return (self.text_shaping_parameters or {}).get("paragraph_level")

    def trim(self, index: int) -> None:
        self.characters = self.characters[:index]

    def split_trailing_spaces(self) -> tuple[list[str], list[str]]:
        "Return the characters of this fragment in two parts: its text, and the spaces after it"
        end = len(self.characters)
        start = end
        while start and bidirectional(self.characters[start - 1]) in LINE_END_CLASSES:
            start -= 1
        if start:
            # Keep a joiner with the letter before it, as it may shape it.
            while start < end and bidirectional(self.characters[start]) != "WS":
                start += 1
        return self.characters[:start], self.characters[start:]

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, Fragment):
            return False
        return (
            self.characters == other.characters
            and self.graphics_state == other.graphics_state
            and self.k == other.k
        )

    def __hash__(self) -> int:
        return hash((self.characters, self.graphics_state, self.k))

    def get_width(
        self,
        start: int = 0,
        end: Optional[int] = None,
        chars: Optional[str] = None,
        initial_cs: bool = True,
    ) -> float:
        """
        Return the width of the string with the given font/size/style/etc.

        Args:
            start (int): Index of the start character. Default start of fragment.
            end (int): Index of the end character. Default end of fragment.
            chars (str): Specific text to get the width for (not necessarily the
                same as the contents of the fragment). If given, this takes
                precedence over the start/end arguments.
        """

        if chars is None:
            if end is not None:
                chars = "".join(self.characters[start:end])
            else:
                chars = "".join(self.characters[start:])
        char_len, w = self.font.get_text_width(
            chars, self.font_size_pt, self.text_shaping_parameters
        )
        char_spacing = self.char_spacing
        if self.font_stretching != 100:
            w *= self.font_stretching * 0.01
            char_spacing *= self.font_stretching * 0.01
        # char_len is 0 if all the characters are missing from the font
        if self.char_spacing != 0 and char_len > 0:
            # initial_cs must be False if the fragment is located at the
            # beginning of a text object, because the first char won't get spaced.
            if initial_cs:
                w += char_spacing * char_len
            else:
                w += char_spacing * (char_len - 1)
        return w / self.k

    def has_same_style(self, other: "Fragment") -> bool:
        """Returns if 2 fragments are equivalent other than the characters/string"""
        return (
            self.graphics_state == other.graphics_state
            and self.k == other.k
            and self.__class__ == other.__class__
        )

    def get_character_width(
        self, character: str, print_sh: bool = False, initial_cs: bool = True
    ) -> float:
        """
        Return the width of a single character out of the stored text.
        """
        if character == SOFT_HYPHEN and not print_sh:
            # HYPHEN is inserted instead of SOFT_HYPHEN
            character = HYPHEN
        return self.get_width(chars=character, initial_cs=initial_cs)

    def render_pdf_text(
        self,
        frag_ws: float,
        current_ws: float,
        word_spacing: float,
        adjust_x: float,
        adjust_y: float,
        h: float,
    ) -> str:
        if self.is_ttf_font:
            if self.text_shaping_parameters:
                return self.render_with_text_shaping(
                    adjust_x, adjust_y, h, word_spacing
                )
            return self.render_pdf_text_ttf(frag_ws, word_spacing)
        return self.render_pdf_text_core(frag_ws, current_ws)

    def render_pdf_text_ttf(self, frag_ws: float, word_spacing: float) -> str:
        assert isinstance(self.font, TTFFont)
        ret = ""
        mapped_text = ""
        for char in self.string:
            mapped_char = self.font.subset.pick(ord(char))
            if mapped_char:
                mapped_text += chr(mapped_char)
        if word_spacing:
            # do this once in advance
            u_space = self.font.escape_text(" ")

            # According to the PDF reference, word spacing shall be applied to every
            # occurrence of the single-byte character code 32 in a string when using
            # a simple font or a composite font that defines code 32 as a single-byte code.
            # It shall not apply to occurrences of the byte value 32 in multiple-byte codes.
            # FPDF uses 2 bytes per character (UTF-16-BE encoding) so the "Tw" operator doesn't work
            # As a workaround, we do word spacing using an adjustment before each space.
            # Determine the index of the space character (" ") in the current
            # subset and split words whenever this mapping code is found
            #
            space_char_id = self.font.subset.pick(ord(" "))
            assert space_char_id is not None
            words = mapped_text.split(chr(space_char_id))
            words_strl: list[str] = []
            for word_i, word in enumerate(words):
                # pylint: disable=redefined-loop-name
                word = self.font.escape_text(word)
                if word_i == 0:
                    words_strl.append(f"({word})")
                else:
                    adj = -(frag_ws * self.k) * 1000 / self.font_size_pt
                    words_strl.append(f"{adj:.3f}({u_space}{word})")
            escaped_text = " ".join(words_strl)
            ret += f"[{escaped_text}] TJ"
        else:
            escaped_text = self.font.escape_text(mapped_text)
            ret += f"({escaped_text}) Tj"
        return ret

    def render_with_text_shaping(
        self, pos_x: float, pos_y: float, h: float, word_spacing: float
    ) -> str:
        assert isinstance(self.font, TTFFont)
        ret = ""
        text = ""
        space_mapped_code = self.font.subset.pick(ord(" "))

        def adjust_pos(pos: float) -> float:
            if TYPE_CHECKING:
                assert isinstance(self.font, TTFFont)
            return (
                pos
                * self.font.scale
                * self.font_size_pt
                * (self.font_stretching / 100)
                / 1000
                / self.k
            )

        char_spacing = self.char_spacing * (self.font_stretching / 100) / self.k
        glyphs = self.font.shape_text(
            self.string, self.font_size_pt, self.text_shaping_parameters
        )
        actual_texts = self._get_actual_texts(glyphs)
        self.has_actual_text = bool(actual_texts)
        for i, ti in enumerate(glyphs):
            if i in actual_texts:
                if text:
                    ret += f"({text}) Tj "
                    text = ""
                ret += actual_texts[i]
            if ti["mapped_char"] is None:  # Missing glyph
                continue
            char = self.font.escape_text(chr(ti["mapped_char"]))
            is_first_char = i == 0
            if (
                ti["x_offset"] != 0
                or ti["y_offset"] != 0
                or (isinstance(self, TotalPagesSubstitutionFragment) and is_first_char)
            ):
                if text:
                    ret += f"({text}) Tj "
                    text = ""
                offsetx = pos_x + adjust_pos(ti["x_offset"])
                offsety = pos_y - adjust_pos(ti["y_offset"])
                ret += (
                    f"1 0 0 1 {(offsetx) * self.k:.2f} {(h - offsety) * self.k:.2f} Tm "
                )
            text += char
            pos_x += adjust_pos(ti["x_advance"]) + char_spacing
            pos_y += adjust_pos(ti["y_advance"])
            if word_spacing and ti["mapped_char"] == space_mapped_code:
                pos_x += word_spacing

            # if only moving "x" we don't need to move the text matrix
            if ti["force_positioning"] or (
                word_spacing and ti["mapped_char"] == space_mapped_code
            ):
                if text:
                    ret += f"({text}) Tj "
                    text = ""
                ret += f"1 0 0 1 {(pos_x) * self.k:.2f} {(h - pos_y) * self.k:.2f} Tm "

        if text:
            ret += f"({text}) Tj"
        if len(glyphs) in actual_texts:
            ret += f" {actual_texts[len(glyphs)]}"
        return ret

    @staticmethod
    def _get_actual_texts(glyphs: Sequence[dict[str, Any]]) -> dict[int, str]:
        """
        Find the characters drawn with several glyphs, that cannot be read back from them.
        Return the operators to insert before the glyphs at the given indexes, to provide
        an /ActualText that is used to copy, search or read the text aloud.
        """
        operators: dict[int, str] = defaultdict(str)

        def add_span(start: int, end: int, text: str) -> None:
            encoded_text = text.encode("utf-16-be", "surrogatepass").hex().upper()
            operators[start] += f"/Span <</ActualText <FEFF{encoded_text}>>> BDC "
            operators[end] += "EMC "

        start = 0
        for _, group in groupby(glyphs, key=itemgetter("cluster")):
            cluster = list(group)
            end = start + len(cluster)
            if sum(ti["x_advance"] != 0 for ti in cluster) > 1:
                add_span(start, end, "".join(ti["text"] for ti in cluster))
            else:
                # Marks above or below a single letter
                for i, ti in enumerate(cluster, start):
                    if not ti["text"]:
                        add_span(i, i + 1, "")
            start = end
        return operators

    def render_pdf_text_core(self, frag_ws: float, current_ws: float) -> str:
        ret = ""
        if frag_ws != current_ws:
            ret += f"{frag_ws * self.k:.3f} Tw "
        escaped_text = escape_parens(self.string)
        ret += f"({escaped_text}) Tj"
        return ret


class TotalPagesSubstitutionFragment(Fragment):
    """
    A special type of text fragment that represents a placeholder for the total number of pages
    in a PDF document.

    A placeholder will be generated during the initial content rendering phase of a PDF document.
    This placeholder is later replaced by the total number of pages in the document when the final
    output is being produced.
    """

    def __init__(
        self,
        *args: Any,
        dummy_width_string: str = "1",
        align: Optional[Align | str] = Align.L,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._placeholder_string = self.string
        self.uuid = uuid4()
        self.occurrence_id = object()
        self.dummy_width_string = dummy_width_string
        self.align = Align.coerce(align) if align is not None else Align.L
        self._substitution_description = "total page count"
        self._overflow_guidance = (
            "Use a longer alias with alias_nb_pages() to reserve more space."
        )
        # Use dummy_width_string for layout phase width calculation if characters are not empty (non-cloned)
        # and text shaping is active.
        if self.characters and self.graphics_state.text_shaping:
            self.characters = [dummy_width_string]

    def clone(
        self, characters: list[str] | str = "", link: Optional[int | str] = None
    ) -> "TotalPagesSubstitutionFragment":
        clone_obj = cast(
            TotalPagesSubstitutionFragment,
            super().clone(characters=characters, link=link),
        )
        clone_obj.occurrence_id = self.occurrence_id
        clone_obj.dummy_width_string = self.dummy_width_string
        clone_obj.align = self.align
        return clone_obj

    def has_same_style(self, other: Fragment) -> bool:
        # With text shaping, the alias is a single character. Two of them must not be
        # joined: each one needs its own width and its own placeholder.
        return (
            not self.graphics_state.text_shaping
            and super().has_same_style(other)
            and isinstance(other, TotalPagesSubstitutionFragment)
            and self.occurrence_id is other.occurrence_id
        )

    def get_width(
        self,
        start: int = 0,
        end: Optional[int] = None,
        chars: Optional[str] = None,
        initial_cs: bool = True,
    ) -> float:
        if chars is None or chars == self._placeholder_string:
            chars = self.dummy_width_string
        return super().get_width(start, end, chars, initial_cs)

    def get_placeholder_string(self) -> str:
        """
        This method returns a placeholder string containing a universally unique identifier (UUID4),
        ensuring that the placeholder is distinct and does not conflict with other placeholders
        within the document.
        """
        return f"::placeholder:{self.uuid}::"

    def render_pdf_text(self, *args: Any, **kwargs: Any) -> str:
        """
        This method is invoked during the page content rendering phase, which is common to all
        `Fragment` instances. It stores the provided arguments and keyword arguments to preserve
        the necessary information and graphic state for the final substitution rendering.

        The method then returns the unique placeholder string.
        """
        self._render_args = args
        self._render_kwargs = kwargs
        return self.get_placeholder_string()

    def _get_alias_shift(self, gap: float) -> float:
        align = self.align or Align.L
        if align == Align.J:
            warnings.warn(
                "Align.J (justify) is not supported for alias substitution and will fall back to Align.L (left).",
                UserWarning,
            )
            align = Align.L
        elif align == Align.X:
            warnings.warn(
                "Align.X is treated as Align.C (center) for alias substitution.",
                UserWarning,
            )
            align = Align.C
        if align == Align.R:
            return gap
        if align == Align.C:
            return gap / 2
        return 0.0

    def render_text_substitution(self, replacement_text: str) -> str:
        """
        This method is invoked at the output phase. It calls `render_pdf_text()` from the superclass
        to render the fragment with the preserved rendering state (stored in `_render_args` and `_render_kwargs`)
        and insert the final text in place of the placeholder.
        """
        alias_name = self.string
        self.characters = list(replacement_text)

        dummy_width = self.get_width(chars=self.dummy_width_string)
        replacement_width = self.get_width(chars=replacement_text)

        if replacement_width > dummy_width:
            warnings.warn(
                self._get_overflow_warning(replacement_text, alias_name), UserWarning
            )

        shift = self._get_alias_shift(dummy_width - replacement_width)

        if (
            hasattr(self, "_render_args")
            and self._render_args
            and len(self._render_args) > 5
        ):
            pos_x, pos_y, h = self._render_args[3:6]
            reset_tm = (
                f" 1 0 0 1 {(pos_x + dummy_width) * self.k:.2f} "
                f"{(h - pos_y) * self.k:.2f} Tm"
            )

            if self.is_ttf_font and self.text_shaping_parameters:
                args = list(self._render_args)
                args[3] += shift
                self._render_args = tuple(args)
                return (
                    super().render_pdf_text(*self._render_args, **self._render_kwargs)
                    + reset_tm
                )

            if shift != 0.0:
                set_tm = (
                    f"1 0 0 1 {(pos_x + shift) * self.k:.2f} "
                    f"{(h - pos_y) * self.k:.2f} Tm "
                )
                return (
                    set_tm
                    + super().render_pdf_text(*self._render_args, **self._render_kwargs)
                    + reset_tm
                )

        return super().render_pdf_text(*self._render_args, **self._render_kwargs)

    def _get_overflow_warning(self, replacement_text: str, alias_name: str) -> str:
        return (
            f"The {self._substitution_description} '{replacement_text}' is wider "
            f"than the reserved alias width for '{alias_name}'. "
            f"{self._overflow_guidance}"
        )


class PageNumberSubstitutionFragment(TotalPagesSubstitutionFragment):
    """A text fragment resolved against a page after ToC insertion is complete."""

    def __init__(
        self,
        *args: Any,
        target_page: PageNumberTarget,
        page_label: bool = False,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.target_page = target_page
        self.page_label = page_label
        self._substitution_description = "page label" if page_label else "page number"
        self._overflow_guidance = (
            "Pass a longer dummy_width_string to the page number placeholder "
            "to reserve more space."
        )

    def clone(
        self, characters: list[str] | str = "", link: Optional[int | str] = None
    ) -> "PageNumberSubstitutionFragment":
        clone_obj = PageNumberSubstitutionFragment(
            characters=characters,
            graphics_state=self.graphics_state,
            k=self.k,
            link=link,
            dummy_width_string=self.dummy_width_string,
            align=self.align,
            target_page=self.target_page,
            page_label=self.page_label,
        )
        clone_obj.occurrence_id = self.occurrence_id
        return clone_obj

    def get_replacement_text(self) -> str:
        if self.page_label:
            return self.target_page.get_label()
        return str(self.target_page.index())


class TextLine(NamedTuple):
    fragments: Sequence[Fragment]
    text_width: float
    number_of_spaces: int
    align: Align
    height: float
    max_width: Optional[float]
    trailing_nl: bool = False
    trailing_form_feed: bool = False
    indent: float = 0
    # named destinations whose text starts on this line
    anchors: Sequence[str] = ()

    def get_ordered_fragments(self) -> list[Fragment]:
        "Return the fragments in the order they are drawn, from left to right"
        return reorder_by_level(
            self._reset_trailing_spaces(), lambda frag: frag.fragment_level
        )

    def _reset_trailing_spaces(self) -> list[Fragment]:
        """
        Rule L1. The spaces at the end of a line get the level of the paragraph. The other
        levels are known before the text is split into lines, but not where the lines end.
        This includes no-break spaces, which are stored as spaces.
        """
        fragments = list(self.fragments)
        for i in range(len(fragments) - 1, -1, -1):
            fragment = fragments[i]
            level = fragment.paragraph_level
            if level is None or isinstance(fragment, TotalPagesSubstitutionFragment):
                break
            text, spaces = fragment.split_trailing_spaces()
            if spaces and fragment.fragment_level != level:
                end = fragment.clone(spaces, link=fragment.link)
                end.graphics_state = fragment.graphics_state.copy()
                end.graphics_state.text_shaping = {
                    **(fragment.text_shaping_parameters or {}),
                    "fragment_level": level,
                }
                start = [fragment.clone(text, link=fragment.link)] if text else []
                fragments[i : i + 1] = [*start, end]
            if text:
                break
        return fragments


class SpaceHint(NamedTuple):
    original_fragment_index: int
    original_character_index: int
    current_line_fragment_index: int
    current_line_character_index: int
    number_of_spaces: int


class HyphenHint(NamedTuple):
    original_fragment_index: int
    original_character_index: int
    current_line_fragment_index: int
    current_line_character_index: int
    number_of_spaces: int
    curchar: str
    curchar_width: float
    graphics_state: StateStackType
    k: float


class CurrentLine:
    def __init__(
        self, max_width: float, print_sh: bool = False, indent: float = 0
    ) -> None:
        """
        Per-line text fragment management for use by MultiLineBreak.
            Args:
                print_sh (bool): If true, a soft-hyphen will be rendered
                    normally, instead of triggering a line break. Default: False
        """
        self.max_width = max_width
        self.print_sh = print_sh
        self.indent = indent
        self.fragments: list[Fragment] = []
        self.height: float = 0
        self.number_of_spaces: int = 0

        # automatic break hints
        # CurrentLine class remembers 3 positions
        # 1 - position of last inserted character.
        #     class attributes (`width`, `fragments`)
        #     is used for this purpose
        # 2 - position of last inserted space
        #     SpaceHint is used for this purpose.
        # 3 - position of last inserted soft-hyphen
        #     HyphenHint is used for this purpose.
        # The purpose of multiple positions tracking - to have an ability
        # to break in multiple places, depending on condition.
        self.space_break_hint: Optional[SpaceHint] = None
        self.hyphen_break_hint: Optional[HyphenHint] = None
        # Running sum of the widths of the added characters, so that the line
        # does not have to be measured again for every character. None once
        # the line holds text whose width is not that sum (text shaping, the
        # page-count alias, a NBSP stored as a space).
        self.summed_width: Optional[float] = 0
        # The fragment of the last added character: the next character from it has
        # the same style and link, so they do not have to be compared again.
        self.last_original_fragment: Optional[Fragment | HyphenHint] = None

    @property
    def width(self) -> float:
        width: float = 0
        for i, fragment in enumerate(self.fragments):
            width += fragment.get_width(initial_cs=i > 0)
        return width

    def _width_at(self, break_hint: SpaceHint | HyphenHint) -> float:
        "Width that the line had when this hint was set: text was only added since then"
        *fragments, last = self.fragments[: break_hint.current_line_fragment_index]
        width: float = 0
        for i, fragment in enumerate(fragments):
            width += fragment.get_width(initial_cs=i > 0)
        return width + last.get_width(
            end=break_hint.current_line_character_index, initial_cs=bool(fragments)
        )

    def width_with(self, fragment: Fragment, characters: list[str]) -> float:
        """
        Width of the line with these characters from this fragment added to it, all
        shaped together, because adjacent characters can change each other's width.
        """
        fragments = self.fragments[:]
        if (
            fragments
            and fragment.has_same_style(fragments[-1])
            and fragment.link == fragments[-1].link
        ):
            characters = fragments.pop().characters + characters
        fragments.append(fragment.clone(characters))
        return sum(f.get_width(initial_cs=i > 0) for i, f in enumerate(fragments))

    def add_character(
        self,
        character: str,
        character_width: float,
        original_fragment: Fragment | HyphenHint,
        original_fragment_index: int,
        original_character_index: int,
        height: float,
        url: Optional[str | int] = None,
    ) -> None:
        assert character != NEWLINE
        self.height = height
        if not self.fragments:
            assert isinstance(original_fragment, Fragment)
            self.fragments.append(
                original_fragment.clone(
                    characters="",
                    link=url,
                )
            )

        # characters are expected to be grouped into fragments by font and
        # character attributes. If the last existing fragment doesn't match
        # the properties of the pending character -> add a new fragment.
        elif (
            isinstance(original_fragment, Fragment)
            and original_fragment is not self.last_original_fragment
        ):
            if isinstance(self.fragments[-1], Fragment) and not (
                original_fragment.has_same_style(self.fragments[-1])
                and url == self.fragments[-1].link
            ):
                self.fragments.append(
                    original_fragment.clone(
                        characters="",
                        link=url,
                    )
                )
        self.last_original_fragment = original_fragment
        active_fragment = self.fragments[-1]

        if character in BREAKING_SPACE_SYMBOLS_STR:
            self.space_break_hint = SpaceHint(
                original_fragment_index,
                original_character_index,
                len(self.fragments),
                len(active_fragment.characters),
                self.number_of_spaces,
            )
            if character == SPACE:
                # The other ones, like a zero-width space, are not widened in justified text.
                self.number_of_spaces += 1
        elif character == NBSP:
            # PDF viewers ignore NBSP for word spacing with "Tw".
            character = SPACE
            self.number_of_spaces += 1
            self.summed_width = None
        elif character == SOFT_HYPHEN and not self.print_sh:
            self.hyphen_break_hint = HyphenHint(
                original_fragment_index,
                original_character_index,
                len(self.fragments),
                len(active_fragment.characters),
                self.number_of_spaces,
                HYPHEN,
                character_width,
                original_fragment.graphics_state,
                original_fragment.k,
            )

        if character != SOFT_HYPHEN or self.print_sh:
            active_fragment.characters.append(character)
            if self.summed_width is not None:
                if not (
                    active_fragment.text_shaping_parameters
                    or isinstance(active_fragment, TotalPagesSubstitutionFragment)
                ):
                    self.summed_width += character_width
                else:
                    self.summed_width = None
        elif not active_fragment.characters:
            # A dropped soft hyphen at the start of the line: the next character
            # was measured with char spacing that the line width does not give it.
            self.summed_width = None

    def trim_trailing_spaces(self) -> None:
        if not self.fragments:
            return
        last_frag = self.fragments[-1]
        last_char = last_frag.characters[-1:]
        # A fragment has no characters yet if it started with a soft hyphen.
        while last_char in ([], [" "]):
            last_frag.trim(-1)
            if not last_frag.characters:
                del self.fragments[-1]
            if not self.fragments:
                return
            last_frag = self.fragments[-1]
            last_char = last_frag.characters[-1:]

    def _apply_automatic_hint(self, break_hint: SpaceHint | HyphenHint) -> None:
        """
        This function mutates the current_line, applying one of the states
        observed in the past and stored in
        `hyphen_break_hint` or `space_break_hint` attributes.
        """
        self.fragments = self.fragments[: break_hint.current_line_fragment_index]
        if self.fragments:
            self.fragments[-1].trim(break_hint.current_line_character_index)
        self.number_of_spaces = break_hint.number_of_spaces

    def manual_break(
        self, align: Align, trailing_nl: bool = False, trailing_form_feed: bool = False
    ) -> TextLine:
        return TextLine(
            fragments=self.fragments,
            text_width=self.width,
            number_of_spaces=self.number_of_spaces,
            align=align,
            height=self.height,
            max_width=self.max_width - self.indent,
            trailing_nl=trailing_nl,
            trailing_form_feed=trailing_form_feed,
            indent=self.indent,
        )

    def automatic_break_possible(self) -> bool:
        return self.hyphen_break_hint is not None or self.space_break_hint is not None

    def automatic_break(self, align: Align) -> tuple[int, int, TextLine]:
        assert self.automatic_break_possible()
        if self.hyphen_break_hint is not None and (
            self.space_break_hint is None
            or self._width_at(self.hyphen_break_hint)
            > self._width_at(self.space_break_hint)
        ):
            self._apply_automatic_hint(self.hyphen_break_hint)
            self.add_character(
                self.hyphen_break_hint.curchar,
                self.hyphen_break_hint.curchar_width,
                self.hyphen_break_hint,
                self.hyphen_break_hint.original_fragment_index,
                self.hyphen_break_hint.original_character_index,
                self.height,
            )
            return (
                self.hyphen_break_hint.original_fragment_index,
                self.hyphen_break_hint.original_character_index,
                self.manual_break(align),
            )
        assert self.space_break_hint is not None
        self._apply_automatic_hint(self.space_break_hint)
        return (
            self.space_break_hint.original_fragment_index,
            self.space_break_hint.original_character_index,
            self.manual_break(align),
        )


def _is_mark(character: str) -> bool:
    "Whether this character is combined with the letter before it, like an accent"
    # With an alias for the number of pages, a "character" can have several ones.
    return len(character) == 1 and category(character)[0] == "M"


def _count_marks(
    characters: Sequence[str], start: int, limit: Optional[int] = None
) -> int:
    "How many of the characters from this index on are marks, up to this limit"
    end = len(characters) if limit is None else min(start + limit, len(characters))
    index = start
    while index < end and _is_mark(characters[index]):
        index += 1
    return index - start


class MultiLineBreak:
    def __init__(
        self,
        fragments: Sequence[Fragment],
        max_width: float | Callable[[float], float],
        margins: Sequence[float],
        align: Align = Align.L,
        print_sh: bool = False,
        wrapmode: WrapMode = WrapMode.WORD,
        line_height: float = 1.0,
        skip_leading_spaces: bool = False,
        first_line_indent: float = 0,
        indent: float = 0,
    ):
        """Accept text as Fragments, to be split into individual lines depending
        on line width and text height.
        Args:
            fragments: A sequence of Fragment()s containing text.
            max_width: Either a fixed width as float or a callback function
                get_width(height). If a function, it gets called with the largest
                height encountered on the current line, and must return the
                applicable width for the line with the given height at the current
                vertical position. The height is relevant in those cases where the
                lateral boundaries of the enclosing TextRegion() are not vertical.
            margins (sequence of floats): The extra clearance that may apply at the beginning
                and/or end of a line (usually either FPDF.c_margin or 0.0 for each side).
            align (Align): The horizontal alignment of the current text block.
            print_sh (bool): If True, a soft-hyphen will be rendered
                normally, instead of triggering a line break. Default: False
            wrapmode (WrapMode): Selects word or character based wrapping.
            line_height (float, optional): A multiplier relative to the font
                size changing the vertical space occupied by a line of text. Default 1.0.
            skip_leading_spaces (bool, optional): On each line, any space characters
                at the beginning will be skipped. Default value: False.
            first_line_indent (float, optional): left spacing before first line of text in paragraph.
            indent (float, optional): reduces the available width on every line.
        """
        self.get_width: Callable[[float], float]
        self.fragments = fragments
        if callable(max_width):
            self.get_width = max_width
        else:
            self.get_width = lambda height: max_width
        self.margins = margins
        self.align = align
        self.print_sh = print_sh
        self.wrapmode = wrapmode
        self.line_height = line_height
        self.skip_leading_spaces = skip_leading_spaces
        self.fragment_index: int = 0
        self.character_index: int = 0
        # (fragment_index, character_index) of the last forced break. Both
        # indices are needed: with heavily fragmented text (e.g. a fallback
        # font alternating with the main font), consecutive lines can break at
        # the same character index within *different* fragments (issue #1250).
        self.idx_last_forced_break: Optional[tuple[int, int]] = None
        self.first_line_indent = first_line_indent
        self.indent = indent
        self._is_first_line = True
        # Whether the last line ends between the marks of a letter.
        self._splits_marks = False
        # Widths of the characters already measured in _measured_fragment: the
        # fragments must not be modified while they are being split into lines.
        self._measured_fragment: Optional[Fragment] = None
        self._character_widths: dict[str, float] = {}

    def get_line(self) -> Optional[TextLine]:
        start = (self.fragment_index, self.character_index)
        line = self._get_line()
        if line is None:
            return None
        # the anchors of the fragments whose first character is on this line
        end = (self.fragment_index, self.character_index)
        anchors = [
            anchor
            for index in range(start[0], min(end[0] + 1, len(self.fragments)))
            if start <= (index, 0) < end
            for anchor in self.fragments[index].anchors
        ]
        return line._replace(anchors=tuple(anchors)) if anchors else line

    def _count_fitting_once_shaped(self, line: CurrentLine, max_width: float) -> int:
        """
        How many of the next characters fit when they are shaped together with the line:
        most Arabic letters, for example, are narrower next to other letters than alone.
        They only fit together: the line can be wider if it ends before the last of them.
        Return 0 if the next character does not fit.
        """
        fragment = self.fragments[self.fragment_index]
        characters = fragment.characters
        start = self.character_index

        def fits(count: int) -> bool:
            return not FloatTolerance.greater_than(
                line.width_with(fragment, characters[start : start + count]), max_width
            )

        fitting = 0
        is_mark = _is_mark(characters[start])
        if is_mark:
            # The letter of these marks is already on the line, or on the one before.
            # There can be many more marks than the line has room for, so they are not
            # all measured for every line, but twice as many each time.
            limit = LOOK_AHEAD
            count = _count_marks(characters, start, limit)
            while count == limit and fits(count):
                fitting = count
                limit *= 2
                count = _count_marks(characters, start, limit)
        else:
            # The letter must fit with its marks: with character spacing, they take room.
            count = 1 + _count_marks(characters, start + 1)
        if fits(count):
            return count
        if count < LOOK_AHEAD:
            # Also try the rest of the word: a letter is often wider at the end of a word
            # than inside it, so the first letters alone can be wider than the whole word.
            # A few more letters settle that, so looking 20 characters ahead is enough,
            # with all the marks of the last letter.
            end = start + LOOK_AHEAD
            end += _count_marks(characters, end)
            following = characters[start:end]
            word = list(takewhile(lambda c: c not in WORD_END_SYMBOLS_STR, following))
            if fits(len(word)):
                return len(word)
        if not is_mark:
            return 0
        # These marks do not fit on a line with their letter: fill this line.
        self._splits_marks = True
        while count - fitting > 1:
            middle = (fitting + count) // 2
            if fits(middle):
                fitting = middle
            else:
                count = middle
        return fitting

    # pylint: disable=too-many-return-statements
    def _get_line(self) -> Optional[TextLine]:
        first_char = True  # "Tw" ignores the first character in a text object.
        idx_last_forced_break = self.idx_last_forced_break
        self.idx_last_forced_break = None
        starts_with_split_marks = self._splits_marks
        self._splits_marks = False

        if self.fragment_index == len(self.fragments):
            return None

        current_font_height: float = 0
        # Index in the current fragment up to which the characters are known to fit.
        fitting_end = 0

        max_width = self.get_width(current_font_height) - self.indent
        # The full max width will be passed on via TextLine to FPDF._render_styled_text_line().
        current_line = CurrentLine(
            max_width=max_width,
            print_sh=self.print_sh,
            indent=self.first_line_indent if self._is_first_line else 0,
        )
        # For line wrapping we need to use the reduced width.
        for margin in self.margins:
            max_width -= float(margin)
        if self._is_first_line:
            max_width -= self.first_line_indent

        if self.skip_leading_spaces:
            # write_html() with TextColumns uses this, since it can't know in
            # advance where the lines will be broken.
            while self.fragment_index < len(self.fragments):
                if self.character_index >= len(
                    self.fragments[self.fragment_index].characters
                ):
                    self.character_index = 0
                    self.fragment_index += 1
                    continue
                character = self.fragments[self.fragment_index].characters[
                    self.character_index
                ]
                if character == SPACE:
                    self.character_index += 1
                else:
                    break

        while self.fragment_index < len(self.fragments):
            current_fragment = self.fragments[self.fragment_index]

            if self.character_index >= len(current_fragment.characters):
                self.character_index = 0
                self.fragment_index += 1
                fitting_end = 0
                continue

            if FloatTolerance.greater_than(
                current_fragment.font_size, current_font_height
            ):
                current_font_height = current_fragment.font_size  # document units
                max_width = self.get_width(current_font_height) - self.indent
                current_line.max_width = max_width
                for margin in self.margins:
                    max_width -= float(margin)
                if self._is_first_line:
                    max_width -= self.first_line_indent

            character = current_fragment.characters[self.character_index]
            shaped = (
                bool(current_fragment.text_shaping_parameters)
                and character not in WORD_END_SYMBOLS_STR
            )
            # Shaped letters change each other's width, so they are measured in place.
            in_place = shaped and bool(current_line.fragments)
            character_width: float = 0
            if first_char:
                # Measured without char spacing, so not kept in _character_widths.
                character_width = current_fragment.get_character_width(
                    character, self.print_sh, initial_cs=False
                )
                first_char = False
            elif not in_place:
                if current_fragment is not self._measured_fragment:
                    self._measured_fragment = current_fragment
                    self._character_widths = {}
                if character not in self._character_widths:
                    self._character_widths[character] = (
                        current_fragment.get_character_width(
                            character, self.print_sh, initial_cs=True
                        )
                    )
                character_width = self._character_widths[character]

            if character in (NEWLINE, FORM_FEED):
                self.character_index += 1
                # The fragment carrying the line break may request a larger
                # height than the text it terminates (this is how
                # Paragraph.ln(h) passes on a custom height), and that height
                # belongs to this line rather than to the following one.
                current_line.height = max(
                    current_line.height, current_font_height * self.line_height
                )
                self._is_first_line = False
                return current_line.manual_break(
                    Align.L if self.align == Align.J else self.align,
                    trailing_nl=character == NEWLINE,
                    trailing_form_feed=character == FORM_FEED,
                )
            if self.character_index < fitting_end:
                fits = True
            elif in_place:
                fitting_end = self.character_index + self._count_fitting_once_shaped(
                    current_line, max_width
                )
                fits = self.character_index < fitting_end
            else:
                line_width = current_line.summed_width
                if (
                    line_width is None
                    or line_width + character_width > max_width - SUMMED_WIDTH_MARGIN
                ):
                    # Near the limit, the exact width decides.
                    line_width = current_line.width
                fits = not FloatTolerance.greater_than(
                    line_width + character_width, max_width
                )
                if shaped and not fits:
                    fitting_end = (
                        self.character_index
                        + self._count_fitting_once_shaped(current_line, max_width)
                    )
                    fits = self.character_index < fitting_end
            if not fits:
                self._is_first_line = False
                if (
                    character in BREAKING_SPACE_SYMBOLS_STR
                ):  # must come first, always drop a current space.
                    self.character_index += 1
                    return current_line.manual_break(self.align)
                if self.wrapmode == WrapMode.CHAR:
                    if not current_line.fragments:
                        # Same safeguard as below: an empty line is allowed once
                        # (write() starts with the room left on the current line),
                        # a second one at the same character would loop forever.
                        if idx_last_forced_break == (
                            self.fragment_index,
                            self.character_index,
                        ):
                            raise FPDFException(
                                "Not enough horizontal space to render a single character"
                            )
                        self.idx_last_forced_break = (
                            self.fragment_index,
                            self.character_index,
                        )
                        return current_line.manual_break(self.align)
                    # If the line ends with one or more spaces, then we want to get
                    # rid of them so it can be justified correctly.
                    current_line.trim_trailing_spaces()
                    return current_line.manual_break(self.align)
                if current_line.automatic_break_possible():
                    (
                        self.fragment_index,
                        self.character_index,
                        line,
                    ) = current_line.automatic_break(self.align)
                    self.character_index += 1
                    return line
                if idx_last_forced_break == (
                    self.fragment_index,
                    self.character_index,
                ):
                    raise FPDFException(
                        "Not enough horizontal space to render a single character"
                    )
                self.idx_last_forced_break = (
                    self.fragment_index,
                    self.character_index,
                )
                return current_line.manual_break(
                    Align.L if self.align == Align.J else self.align,
                )

            current_line.add_character(
                character,
                character_width,
                current_fragment,
                self.fragment_index,
                self.character_index,
                current_font_height * self.line_height,
                current_fragment.link,
            )

            self.character_index += 1

        # Marks alone can have no width, but must not be lost.
        if current_line.width or starts_with_split_marks:
            self._is_first_line = False
            return current_line.manual_break(
                Align.L if self.align == Align.J else self.align,
            )
        return None
