"""
Quoting section 8.2.2 "Document Outline" of the 2006 PDF spec 1.7:
> The document outline consists of a tree-structured hierarchy of outline items (sometimes called bookmarks),
> which serve as a visual table of contents to display the document’s structure to the user.

The contents of this module are internal to fpdf2, and not part of the public API.
They may change at any time without prior warning or any deprecation period,
in non-backward-compatible ways.

Usage documentation at: <https://py-pdf.github.io/fpdf2/DocumentOutlineAndTableOfContents.html>
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Iterator, Optional, Sequence

from .enums import Align, PageLabelStyle, XPos, YPos
from .fonts import TextStyle
from .structure_tree import StructElem
from .syntax import DestinationXYZ, PDFObject, PDFString
from .util import FloatTolerance, get_scale_factor

if TYPE_CHECKING:
    from .fpdf import FPDF


@dataclass
class OutlineSection:
    # RAM usage optimization
    __slots__ = ("name", "level", "page_number", "dest", "struct_elem")
    name: str
    level: int
    page_number: int
    dest: DestinationXYZ
    struct_elem: Optional[StructElem]

    def __init__(
        self,
        name: str,
        level: int,
        page_number: int,
        dest: DestinationXYZ,
        struct_elem: Optional[StructElem] = None,
    ) -> None:
        self.name = name
        self.level = level
        self.page_number = page_number
        self.dest = dest
        self.struct_elem = struct_elem


class OutlineItemDictionary(PDFObject):
    __slots__ = (  # RAM usage optimization
        "_id",
        "title",
        "parent",
        "prev",
        "next",
        "first",
        "last",
        "count",
        "dest",
        "struct_elem",
    )

    def __init__(
        self,
        title: str,
        dest: Optional[DestinationXYZ] = None,
        struct_elem: Optional[StructElem] = None,
    ) -> None:
        super().__init__()
        self.title = PDFString(title, encrypt=True)
        self.parent: Optional[OutlineDictionary | OutlineItemDictionary] = None
        self.prev: Optional[OutlineItemDictionary] = None
        self.next: Optional[OutlineItemDictionary] = None
        self.first: Optional[OutlineItemDictionary] = None
        self.last: Optional[OutlineItemDictionary] = None
        self.count: int = 0
        self.dest: Optional[DestinationXYZ] = dest
        self.struct_elem: Optional[StructElem] = struct_elem

    def __str__(self) -> str:
        return f"OutlineItemDictionary(title={self.title}, dest={self.dest})"


class OutlineDictionary(PDFObject):
    __slots__ = ("_id", "type", "first", "last", "count")  # RAM usage optimization

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.type = "/Outlines"
        self.first = None
        self.last = None
        self.count = 0

    def __str__(self) -> str:
        return f"OutlineDictionary(count={self.count})"


def build_outline_objs(
    sections: Sequence[OutlineSection],
) -> Iterator[OutlineDictionary | OutlineItemDictionary]:
    """
    Build PDF objects constitutive of the documents outline,
    and yield them one by one, starting with the outline dictionary
    """
    outline = OutlineDictionary()
    yield outline

    outline_items: list[OutlineItemDictionary] = []
    last_outline_item_per_level: dict[int, OutlineItemDictionary] = {}
    last_outline_item_per_parent: dict[
        OutlineDictionary | OutlineItemDictionary, OutlineItemDictionary
    ] = {}
    parent_outline_item: OutlineDictionary | OutlineItemDictionary

    for section in sections:
        outline_item = OutlineItemDictionary(
            title=section.name,
            dest=section.dest,
            struct_elem=section.struct_elem,
        )
        yield outline_item

        if section.level - 1 in last_outline_item_per_level:
            parent_outline_item = last_outline_item_per_level[section.level - 1]
        else:
            parent_outline_item = outline

        last_sibling = last_outline_item_per_parent.get(parent_outline_item)
        if last_sibling is not None:
            last_sibling.next = outline_item
            outline_item.prev = last_sibling
        last_outline_item_per_parent[parent_outline_item] = outline_item

        outline_item.parent = parent_outline_item
        if parent_outline_item.first is None:
            parent_outline_item.first = (  # pyright: ignore[reportAttributeAccessIssue]
                outline_item
            )
        parent_outline_item.last = (  # pyright: ignore[reportAttributeAccessIssue]
            outline_item
        )
        parent_outline_item.count += 1

        outline_items.append(outline_item)
        last_outline_item_per_level[section.level] = outline_item
        last_outline_item_per_level = {
            level: oitem
            for level, oitem in last_outline_item_per_level.items()
            if level <= section.level
        }

    # All items are open: accumulate visible descendant counts from the leaves.
    for outline_item in reversed(outline_items):
        assert outline_item.parent is not None
        outline_item.parent.count += outline_item.count


class TableOfContents:
    """
    A reference implementation of a Table of Contents (ToC) for use with `fpdf2`.

    This class provides a customizable Table of Contents that can be used directly or subclassed
    for additional functionality. To use this class, create an instance of `TableOfContents`,
    configure it as needed, and pass its `render_toc` method as the `render_toc_function` argument
    to `FPDF.insert_toc_placeholder()`.
    """

    def __init__(
        self,
        text_style: Optional[TextStyle] = None,
        use_section_title_styles: bool = False,
        level_indent: Optional[float] = None,
        line_spacing: float = 1.5,
        ignore_pages_before_toc: bool = True,
    ) -> None:
        self.text_style = text_style or TextStyle()
        self.use_section_title_styles = use_section_title_styles
        self.level_indent = level_indent
        self.line_spacing = line_spacing
        self.ignore_pages_before_toc = ignore_pages_before_toc
        self._page_label_placeholder_width_cache: dict[tuple[Any, ...], str] = {}
        self._max_page_number_placeholder: Optional[int] = None

    def get_text_style(self, pdf: "FPDF", item: OutlineSection) -> TextStyle:
        if self.use_section_title_styles:
            section_title_style = pdf.section_title_styles.get(item.level)
            if section_title_style:
                return section_title_style
        if isinstance(self.text_style.l_margin, (str, Align)):
            raise ValueError(
                f"Unsupported l_margin value provided as TextStyle: {self.text_style.l_margin}"
            )
        return self.text_style

    @staticmethod
    def _fit_dots(pdf: "FPDF", max_width: float) -> str:
        "Return as many dots as fit in the given width"

        def fits(count: int) -> bool:
            return FloatTolerance.less_than(
                pdf.get_string_width("." * count), max_width
            )

        dot_width = pdf.get_string_width(".")
        # The width that each other dot adds, including the character spacing:
        step = pdf.get_string_width("..") - dot_width
        if FloatTolerance.less_equal(step, 0) or not fits(1):
            return ""
        # Adding dots one by one and measuring them every time is slow, hence this estimate.
        # It can be a bit off, as text shaping can change the space between the dots.
        count = 1 + int((max_width - dot_width) / step)
        while not fits(count):
            count -= 1
        while fits(count + 1):
            count += 1
        return "." * count

    def render_toc_item(self, pdf: "FPDF", item: OutlineSection) -> None:
        link = pdf.add_link(page=item.page_number)

        # render the text on the left
        with pdf.use_text_style(self.get_text_style(pdf, item)):
            max_page_number = self._max_page_number_placeholder or pdf.pages_count + 1
            if pdf.toc_placeholder and pdf.toc_placeholder.allow_extra_pages:
                page_label = pdf.page_label_placeholder(
                    item.page_number,
                    dummy_width_string=self._get_page_label_dummy_width(
                        pdf, item.page_number, max_page_number
                    ),
                    align=Align.R,
                )
            else:
                page_label = pdf.pages[item.page_number].get_label()
            level_indent = self.level_indent
            if level_indent is None:
                level_indent = 7.5 * get_scale_factor("mm") / pdf.k
            indent = item.level * level_indent
            pdf.set_x(pdf.l_margin + indent)
            pdf.multi_cell(
                w=pdf.epw - indent,
                text=item.name,
                new_x=XPos.END,
                new_y=YPos.LAST,
                link=link,
                align=Align.J,
                h=pdf.font_size * self.line_spacing,
            )

            # fill in-between with dots
            clearance_margin = pdf.c_margin * 2
            current_x = pdf.get_x()
            page_label_length = pdf.get_string_width(page_label)
            in_between_space = (
                pdf.w - current_x - page_label_length - clearance_margin - pdf.r_margin
            )
            if in_between_space < 0:
                # no space to render the page number - go to next line
                pdf.ln()
                pdf.set_x(pdf.l_margin + indent)
                current_x = pdf.get_x()
                in_between_space = pdf.w - current_x - page_label_length - pdf.r_margin
            dots = self._fit_dots(pdf, in_between_space - clearance_margin)
            if dots:
                pdf.multi_cell(
                    w=pdf.w - current_x - pdf.r_margin,
                    text=dots,
                    new_x=XPos.END,
                    new_y=YPos.LAST,
                    link=link,
                    align=Align.L,
                    h=pdf.font_size * self.line_spacing,
                )

            # render the page number on the right
            pdf.set_x(current_x)
            pdf.multi_cell(
                w=pdf.w - current_x - pdf.r_margin,
                text=page_label,
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
                link=link,
                align=Align.R,
                h=pdf.font_size * self.line_spacing,
            )

    def _get_page_label_dummy_width(
        self, pdf: "FPDF", page_number: int, max_page_number: int
    ) -> str:
        page_label = pdf.pages[page_number].get_page_label()
        if page_label is None:
            return "8" * max(3, len(str(max_page_number)))
        style = page_label.get_style()
        prefix = page_label.get_prefix()
        if style is None:
            return str(page_label) or "8" * max(3, len(str(max_page_number)))
        last_page = max(1, page_label.get_start(), max_page_number)
        if style == PageLabelStyle.NUMBER:
            return prefix + "8" * max(3, len(str(last_page)))

        font = pdf.current_font
        cache_key = (
            style,
            prefix,
            last_page,
            id(font),
            getattr(font, "fontkey", None),
            getattr(font, "i", None),
            pdf.font_size_pt,
            pdf.font_stretching,
            pdf.char_spacing,
            repr(pdf.text_shaping),
        )
        if cache_key in self._page_label_placeholder_width_cache:
            return self._page_label_placeholder_width_cache[cache_key]

        if last_page <= 10_000:
            labels = (
                str(type(page_label)(style, prefix, start))
                for start in range(1, last_page + 1)
            )
            dummy_width_string = max(labels, key=pdf.get_string_width)
        elif style in (PageLabelStyle.UPPER_ROMAN, PageLabelStyle.LOWER_ROMAN):
            letter = "M" if style == PageLabelStyle.UPPER_ROMAN else "m"
            max_roman_length = last_page // 1000 + 4 * len(str(last_page))
            dummy_width_string = prefix + letter * max_roman_length
        else:
            letter = "W" if style == PageLabelStyle.UPPER_LETTER else "w"
            max_letter_length = (last_page - 1) // 26 + 1
            dummy_width_string = prefix + letter * max_letter_length
        self._page_label_placeholder_width_cache[cache_key] = dummy_width_string
        return dummy_width_string

    def render_toc(self, pdf: "FPDF", outline: list[OutlineSection]) -> None:
        "This method can be overridden by subclasses to customize the Table of Contents style."
        assert pdf.toc_placeholder is not None
        self._page_label_placeholder_width_cache.clear()
        self._max_page_number_placeholder = (
            pdf.pages_count + len(outline) + 1
            if pdf.toc_placeholder.allow_extra_pages
            else None
        )
        for section in outline:
            if (
                self.ignore_pages_before_toc
                and section.page_number <= pdf.toc_placeholder.start_page
            ):
                continue
            self.render_toc_item(pdf, section)
