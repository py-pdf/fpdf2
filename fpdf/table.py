"""
Usage documentation at: <https://py-pdf.github.io/fpdf2/Tables.html>
"""

import math
from dataclasses import dataclass, replace
from typing import (
    TYPE_CHECKING,
    Any,
    Iterator,
    Literal,
    NamedTuple,
    Optional,
    Sequence,
)

from .drawing_primitives import DeviceCMYK, DeviceGray, DeviceRGB
from .enums import (
    Align,
    CellBordersLayout,
    CharVPos,
    MethodReturnValue,
    TableBordersLayout,
    TableCellFillMode,
    TableHeadingsDisplay,
    TableSpan,
    VAlign,
    WrapMode,
)
from .errors import FPDFException
from .fonts import CORE_FONTS, FontFace
from .util import FloatTolerance, ImageType, Number, NumberClass, Padding

if TYPE_CHECKING:
    from .fpdf import FPDF

DEFAULT_HEADINGS_STYLE = FontFace(emphasis="BOLD")
MAX_TABLE_COLUMNS = 1000


def check_column_count(count: int) -> None:
    """Check the effective row width before allocating per-column storage."""
    if count > MAX_TABLE_COLUMNS:
        raise FPDFException(f"Tables support at most {MAX_TABLE_COLUMNS} columns")


class Table:
    """
    Object that `fpdf.fpdf.FPDF.table()` yields, used to build a table in the document.
    Detailed usage documentation: https://py-pdf.github.io/fpdf2/Tables.html
    """

    def __init__(
        self,
        fpdf: "FPDF",
        rows: Sequence[str] = (),
        *,
        align: str | Align = "CENTER",
        v_align: str | VAlign = "MIDDLE",
        borders_layout: str | TableBordersLayout = TableBordersLayout.ALL,
        cell_fill_color: Optional[
            float | Sequence[float] | str | DeviceRGB | DeviceGray | DeviceCMYK
        ] = None,
        cell_fill_mode: str | TableCellFillMode = TableCellFillMode.NONE,
        col_widths: Optional[float | Sequence[float]] = None,
        first_row_as_headings: bool = True,
        gutter_height: float = 0,
        gutter_width: float = 0,
        headings_style: FontFace = DEFAULT_HEADINGS_STYLE,
        line_height: Optional[Number] = None,
        markdown: bool = False,
        text_align: str | Align = "JUSTIFY",
        width: Optional[Number] = None,
        wrapmode: WrapMode = WrapMode.WORD,
        padding: Optional[Number | Sequence[Number] | Padding] = None,
        outer_border_width: Optional[Number] = None,
        num_heading_rows: Number = 1,
        repeat_headings: TableHeadingsDisplay | str | int = 1,
        min_row_height: Optional[Number] = None,
    ):
        """
        Args:
            fpdf (fpdf.FPDF): FPDF current instance
            rows: optional. Sequence of rows (iterable) of str to initiate the table cells with text content
            align (str, fpdf.enums.Align): optional, default to CENTER. Sets the table horizontal position relative to the page,
                when it's not using the full page width
            borders_layout (str, fpdf.enums.TableBordersLayout): optional, default to ALL. Control what cell borders are drawn
            cell_fill_color (float, tuple, fpdf.drawing.DeviceGray, fpdf.drawing.DeviceRGB): optional.
                Defines the cells background color
            cell_fill_mode (str, fpdf.enums.TableCellFillMode): optional. Defines which cells are filled with color in the background
            col_widths (float, tuple): optional. Sets column width. Can be a single number or a sequence of numbers.
                 When `col_widths` is a single number, it is interpreted as a fixed column width in document units.
                 When `col_widths` is provided as an array, the values are considered to be fractions of the full effective page width,
                 meaning that `col_widths=(1, 1, 2)` is strictly equivalent to `col_widths=(25, 25, 50)`.
            first_row_as_headings (bool): optional, default to True. If False, the first row of the table
                is not styled differently from the others
            gutter_height (float): optional vertical space between rows
            gutter_width (float): optional horizontal space between columns
            headings_style (fpdf.fonts.FontFace): optional, default to bold.
                Defines the visual style of the top headings row: size, color, emphasis...
            line_height (number): optional. Defines how much vertical space a line of text will occupy
            markdown (bool): optional, default to False. Enable markdown interpretation of cells textual content
            text_align (str, fpdf.enums.Align, tuple): optional, default to JUSTIFY. Control text alignment inside cells.
            v_align (str, fpdf.enums.VAlign): optional, default to CENTER. Control vertical alignment of cells content
            width (number): optional. Sets the table width
            wrapmode (fpdf.enums.WrapMode): "WORD" for word based line wrapping (default),
                "CHAR" for character based line wrapping.
            padding (number, tuple, Padding): optional. Sets the cell padding. Can be a single number or a sequence of numbers, default:0
                If padding for left and right ends up being non-zero then c_margin is ignored.
            outer_border_width (number): optional. Sets the width of the outer borders of the table.
                Only relevant when borders_layout is ALL or NO_HORIZONTAL_LINES. Otherwise, the border widths are controlled by FPDF.set_line_width()
            num_heading_rows (number): optional. Sets the number of heading rows, default value is 1. If this value is not 1,
                first_row_as_headings needs to be True if num_heading_rows>1 and False if num_heading_rows=0. For backwards compatibility,
                first_row_as_headings is used in case num_heading_rows is 1.
            repeat_headings (fpdf.enums.TableHeadingsDisplay): optional, indicates whether to print table headings on every page, default to 1.
        """
        self._fpdf = fpdf
        self._table_align = Align.coerce(align)
        self._v_align = VAlign.coerce(v_align)
        self._borders_layout = TableBordersLayout.coerce(borders_layout)
        self._outer_border_width = outer_border_width
        self._cell_fill_color = cell_fill_color
        self._cell_fill_mode = TableCellFillMode.coerce(cell_fill_mode)
        self._col_widths: Optional[float | Sequence[float]] = col_widths
        self._first_row_as_headings: bool = first_row_as_headings
        self._gutter_height = gutter_height
        self._gutter_width = gutter_width
        self._headings_style = headings_style
        self._line_height: float = (
            2 * fpdf.font_size if line_height is None else float(line_height)
        )
        self._markdown = markdown
        self._text_align = text_align
        self._width = width
        self._wrapmode = wrapmode
        self._num_heading_rows = int(num_heading_rows)
        self._repeat_headings = TableHeadingsDisplay.coerce(repeat_headings)
        self._min_row_height = min_row_height
        self._initial_style: Optional[FontFace] = None
        self.rows: list[Row] = []
        # (page, y) where each row was rendered, set by render()
        self.row_positions: list[tuple[int, float]] = []

        if not math.isfinite(gutter_height) or gutter_height < 0:
            raise ValueError(
                f"gutter_height must be zero or a positive number: {gutter_height}"
            )
        if not math.isfinite(gutter_width) or gutter_width < 0:
            raise ValueError(
                f"gutter_width must be zero or a positive number: {gutter_width}"
            )

        if padding is None:
            self._padding = Padding.new(0)
        else:
            self._padding = Padding.new(padding)

        # check table_border_layout and outer_border_width
        if self._borders_layout not in (
            TableBordersLayout.ALL,
            TableBordersLayout.NO_HORIZONTAL_LINES,
        ):
            if outer_border_width is not None:
                raise ValueError(
                    "outer_border_width is only allowed when borders_layout is ALL or NO_HORIZONTAL_LINES"
                )
            self._outer_border_width = None
        # _outer_border_margin : vertical spacing around table
        if self._outer_border_width:
            assert outer_border_width is not None
            self._outer_border_margin = (
                (gutter_width + float(outer_border_width) / 2),
                (gutter_height + float(outer_border_width) / 2),
            )
        else:
            self._outer_border_margin = (0, 0)

        # check first_row_as_headings for non-default case num_heading_rows != 1
        if self._num_heading_rows != 1:
            if self._num_heading_rows == 0 and self._first_row_as_headings:
                raise ValueError(
                    "first_row_as_headings needs to be False if num_heading_rows == 0"
                )
            if self._num_heading_rows > 1 and not self._first_row_as_headings:
                raise ValueError(
                    "first_row_as_headings needs to be True if num_heading_rows > 0"
                )
        # for backwards compatibility, we respect the value of first_row_as_headings when num_heading_rows==1
        else:
            if not self._first_row_as_headings:
                self._num_heading_rows = 0

        for row in rows:
            self.row(row)

    def row(
        self,
        cells: Sequence[str] = (),
        style: Optional[FontFace] = None,
        v_align: Optional[str | VAlign] = None,
        min_height: Optional[float] = None,
    ) -> "Row":
        "Adds a row to the table. Returns a `Row` object."
        if self._initial_style is None:
            self._initial_style = self._fpdf.font_face()
        row = Row(self, style=style, v_align=v_align, min_height=min_height)
        self.rows.append(row)
        for cell in cells:
            if isinstance(cell, dict):
                row.cell(**cell)  # pyright: ignore[reportArgumentType]
            else:
                row.cell(cell)
        return row

    def render(self) -> None:
        "This is an internal method called by `fpdf.FPDF.table()` once the table is finished"
        # Starting with some sanity checks:
        self._cols_count = max(row.cols_count for row in self.rows) if self.rows else 0
        check_column_count(self._cols_count)
        if self._width is not None and (
            not math.isfinite(self._width) or self._width <= 0
        ):
            raise ValueError(
                f"Invalid value provided width={self._width}: it must be a positive number"
            )
        if isinstance(self._col_widths, NumberClass):
            if not math.isfinite(self._col_widths) or self._col_widths <= 0:
                raise ValueError(
                    f"Invalid value provided col_widths={self._col_widths}: it must be a positive number"
                )
        elif self._col_widths and any(
            not math.isfinite(width) or width < 0 for width in self._col_widths
        ):
            raise ValueError(
                f"Invalid value provided col_widths={self._col_widths}: column widths can not be negative"
            )
        if self._col_widths and not isinstance(self._col_widths, NumberClass):
            self._total_col_widths = sum(self._col_widths)
            if self._total_col_widths <= 0:
                self._col_widths = None
        if self._width is None:
            if self._col_widths and isinstance(self._col_widths, NumberClass):
                self._width = self._cols_count * self._col_widths
            else:
                self._width = self._fpdf.epw
        elif self._col_widths and isinstance(self._col_widths, NumberClass):
            if not math.isclose(self._cols_count * self._col_widths, self._width):
                raise ValueError(
                    f"Invalid value provided width={self._width} should be a multiple of col_widths={self._col_widths}"
                )
        if self._width > self._fpdf.epw and not math.isclose(
            self._width, self._fpdf.epw
        ):
            raise ValueError(
                f"Invalid value provided width={self._width}: effective page width is {self._fpdf.epw}"
            )
        if self._table_align == Align.J:
            raise ValueError(
                "JUSTIFY is an invalid value for FPDF.table() 'align' parameter"
            )
        if self._num_heading_rows > 0:
            if not self._headings_style:
                raise ValueError(
                    "headings_style must be provided to FPDF.table() if num_heading_rows>1 or first_row_as_headings=True"
                )
            emphasis = self._headings_style.emphasis
            if emphasis is not None:
                family = self._headings_style.family or self._fpdf.font_family
                font_key = family.lower() + emphasis.style.replace("U", "")
                if font_key not in CORE_FONTS and font_key not in self._fpdf.fonts:
                    # Raising a more explicit error than the one from set_font():
                    raise FPDFException(
                        f"Using font '{family}' with emphasis '{emphasis.style}'"
                        " in table headings require the corresponding font style"
                        " to be added using add_font()"
                    )

        # Defining table global horizontal position:
        prev_x, prev_y, prev_l_margin = self._fpdf.x, self._fpdf.y, self._fpdf.l_margin
        if self._table_align == Align.C:
            self._fpdf.l_margin = (self._fpdf.w - float(self._width)) / 2
            self._fpdf.x = self._fpdf.l_margin
        elif self._table_align == Align.R:
            self._fpdf.l_margin = (
                self._fpdf.w - self._fpdf.r_margin - float(self._width)
            )
            self._fpdf.x = self._fpdf.l_margin
        elif self._fpdf.x != self._fpdf.l_margin:
            self._fpdf.l_margin = self._fpdf.x

        # Pre-Compute the relative x-positions of the individual columns:
        xx = self._fpdf.l_margin + self._outer_border_margin[0]
        cell_x_positions = [xx]
        if self.rows:
            for i in range(self._cols_count):
                xx += self._get_col_width(0, i)
                xx += self._gutter_width
                cell_x_positions.append(xx)

        # Process any rowspans
        try:
            rows_info = list(self._compute_rows_info())
        except FPDFException:
            # Restoring original position on page:
            self._fpdf.x, self._fpdf.y = prev_x, prev_y
            self._fpdf.l_margin = prev_l_margin
            raise

        # actually render the cells
        repeat_headings = (
            self._repeat_headings is TableHeadingsDisplay.ON_TOP_OF_EVERY_PAGE
        )
        # space taken by the heading rows repeated on top of a new page:
        repeated_headings_height = (
            self._outer_border_margin[1]
            + sum(info.height for info in rows_info[: self._num_heading_rows])
            + self._gutter_height * max(self._num_heading_rows - 1, 0)
        )
        self._fpdf.y += self._outer_border_margin[1]
        if len(self.rows) > self._num_heading_rows > 0:
            # We avoid having the heading rows alone on a page - issue #1391
            # pylint: disable=protected-access
            self._fpdf._perform_page_break_if_need_be(  # pyright: ignore[reportPrivateUsage]
                sum(info.height for info in rows_info[: self._num_heading_rows])
                + rows_info[self._num_heading_rows].pagebreak_height
                + self._gutter_height * self._num_heading_rows
            )
        for i in range(len(self.rows)):
            pagebreak_height = rows_info[i].pagebreak_height
            # the vertical gutter added above every row but the 1st must fit too,
            # else the row overflows the page and each of its cells breaks the page
            gutter_above = self._gutter_height if i > 0 else 0
            # pylint: disable=protected-access
            page_break = self._fpdf._perform_page_break_if_need_be(  # pyright: ignore[reportPrivateUsage]
                gutter_above + pagebreak_height
            )
            if (
                page_break
                and self._fpdf.y + pagebreak_height > self._fpdf.page_break_trigger
            ):
                # Restoring original position on page:
                self._fpdf.x = prev_x
                self._fpdf.y = prev_y
                self._fpdf.l_margin = prev_l_margin
                raise ValueError(
                    f"The row with index {i} is too high and cannot be rendered on a single page"
                )
            if (
                page_break
                and repeat_headings
                and i >= self._num_heading_rows
                # a row too high to fit below the headings is rendered alone,
                # rather than being split across pages:
                and not self._fpdf.will_page_break(
                    repeated_headings_height + gutter_above + pagebreak_height
                )
            ):
                # repeat headings on top:
                self._fpdf.y += self._outer_border_margin[1]
                for row_idx in range(self._num_heading_rows):
                    # same spacing between heading rows as on the 1st page:
                    if row_idx > 0:
                        self._fpdf.y += self._gutter_height
                    self._render_table_row(
                        row_idx,
                        rows_info[row_idx],
                        cell_x_positions=cell_x_positions,
                    )
            if i > 0:
                self._fpdf.y += self._gutter_height
            self.row_positions.append((self._fpdf.page, self._fpdf.y))
            self._render_table_row(i, rows_info[i], cell_x_positions)

        # Restoring altered FPDF settings:
        self._fpdf.l_margin = prev_l_margin
        self._fpdf.x = self._fpdf.l_margin

    def _get_span_origin(self, row_idx, col_idx):
        """
        Helper to find the origin cell of a rowspan when encountering a None placeholder.
        Returns (cell, row_index_of_origin)
        """
        # On remonte les lignes vers le haut pour trouver la cellule non-None
        for k in range(row_idx - 1, -1, -1):
            cell = self.rows[k].cells[col_idx]
            if cell is not None:
                # On a trouvé la cellule mère.
                # On vérifie si son rowspan est assez grand pour arriver jusqu'à nous
                if cell.rowspan > (row_idx - k):
                    return cell, k
                return None, None
        return None, None

    def _render_table_row(
        self,
        i: int,
        row_layout_info: "RowLayoutInfo",
        cell_x_positions: Optional[Sequence[float]],
        **kwargs: Any,
    ) -> None:
        row = self.rows[i]
        y = self._fpdf.y  # remember current y position, reset after each cell

        for j, cell in enumerate(row.cells):
            if cell is None:
                # If the cell is None, it might be the continuation of a rowspan.
                origin_cell, origin_idx = self._get_span_origin(i, j)

                if origin_cell and origin_cell.border:
                    # Calculate position and width as if it were a real cell
                    col_width = self._get_col_width(origin_idx, j, origin_cell.colspan)
                    x1 = cell_x_positions[j]
                    y1 = self._fpdf.y
                    x2 = x1 + col_width
                    y2 = y1 + row_layout_info.height

                    # Draw vertical borders (Left and Right)
                    # Note: We assume a full border (1) or 'LTRB'.
                    # Ideally we should parse origin_cell.border to check if L or R are required.
                    self._fpdf.line(x1, y1, x1, y2)  # Left
                    self._fpdf.line(x2, y1, x2, y2)  # Right
                    current_span_progress = i - origin_idx + 1
                    total_span_rows = origin_cell.rowspan
                    is_end_of_span = current_span_progress == total_span_rows
                    is_last_table_row = i == len(self.rows) - 1
                    if is_end_of_span or is_last_table_row:
                        self._fpdf.line(x1, y2, x2, y2)  # Bottom
            if not isinstance(cell, Cell):
                continue
            self._render_table_cell(
                i,
                j,
                cell,
                row_height=self._line_height,
                cell_height_info=row_layout_info,
                cell_x_positions=cell_x_positions,
                **kwargs,
            )
            self._fpdf.set_y(y)  # restore y position after each cell

        self._fpdf.ln(row_layout_info.height)

    def _render_table_cell(
        self,
        i: int,
        j: int,
        cell: "Cell",
        row_height: float,  # height of a row of text including line spacing
        cell_height_info: Optional[
            "RowLayoutInfo"
        ] = None,  # full height of a cell, including padding, used to render borders and images
        cell_x_positions: Optional[
            Sequence[float]
        ] = None,  # x-positions of the individual columns, pre-calculated for speed. Only relevant when rendering
        **kwargs: Any,
    ) -> tuple[bool, float, float]:
        # If cell_height_info is provided then we are rendering a cell
        # If cell_height_info is not provided then we are only here to figure out the height of the cell
        #
        # So this function is first called without cell_height_info to figure out the heights of all cells in a row
        # and then called again with cell_height to actually render the cells
        cell_height: Optional[float]
        if cell_height_info is None:
            cell_height = None
            height_query_only = True
        elif cell.rowspan > 1:
            cell_height = cell_height_info.merged_heights[cell.rowspan]
            height_query_only = False
        else:
            cell_height = cell_height_info.height
            height_query_only = False

        page_break_text = False
        page_break_image = False

        # Get style and cell content:

        row = self.rows[i]
        col_width = self._get_col_width(i, j, cell.colspan)
        img_height: float = 0

        text_align = cell.align or self._text_align
        if not isinstance(text_align, (Align, str)):
            if j >= len(text_align):
                raise ValueError(
                    f"Invalid .text_align specified: missing alignment for table() column {j + 1} on row {i + 1}"
                )
            text_align = text_align[j]

        style = self._initial_style
        assert style is not None
        is_filled_by_fill_mode = self._cell_fill_mode.should_fill_cell(i, j)
        if is_filled_by_fill_mode and self._cell_fill_color is not None:
            style = style.replace(fill_color=self._cell_fill_color)
        is_heading_row = i < self._num_heading_rows
        if is_heading_row:
            style = FontFace.combine(style, self._headings_style)
        style = FontFace.combine(style, row.style)
        style = FontFace.combine(style, cell.style)

        padding = self._padding if cell.padding is None else Padding.new(cell.padding)

        v_align = cell.v_align
        if not v_align:
            v_align = row.v_align
        if not v_align:
            v_align = self._v_align

        # We can not rely on the actual x position of the cell. Notably in case of
        # empty cells or cells with an image only the actual x position is incorrect.
        # Instead, we calculate the x position based on the column widths of the previous columns

        # place cursor (required for images after images)

        # not rendering, cell_x_positions is not relevant (and probably not provided):
        cell_x: float
        if height_query_only:
            cell_x = 0
        else:
            assert cell_x_positions is not None
            cell_x = cell_x_positions[j]
        self._fpdf.set_x(cell_x)

        # render cell border and background
        # if cell_height is defined, that means that we already know the size at which the cell will be rendered
        # so we can draw the borders now
        #
        # If cell_height is None then we're still in the phase of calculating the height of the cell meaning that
        # we do not need to set fonts & draw borders yet.
        if not height_query_only:
            assert cell_height is not None
            x1 = self._fpdf.x
            y1 = self._fpdf.y
            x2 = (
                x1 + col_width
            )  # already includes gutter for cells spanning multiple columns
            y2 = y1 + cell_height

            cell_idx = next(
                i for i, row_cell in enumerate(row.cells) if row_cell is cell
            )
            (
                self._borders_layout.cell_style_getter(
                    row_idx=i,
                    col_idx=sum(1 for cell in row.cells[:cell_idx] if cell is not None),
                    col_pos=j,
                    num_heading_rows=self._num_heading_rows,
                    num_rows=len(self.rows),
                    num_col_idx=sum(1 for cell in row.cells if cell is not None),
                    num_col_pos=row.cols_count,
                )
                .override_cell_border(cell.border)
                .draw_cell_border(
                    self._fpdf,
                    x1,
                    y1,
                    x2,
                    y2,
                    fill_color=style.fill_color if style else None,
                )
            )

            # draw outer box if needed:
            if self._outer_border_width is not None:
                assert self._width is not None
                _remember_linewidth = self._fpdf.line_width
                self._fpdf.set_line_width(float(self._outer_border_width))

                # draw the outer box separated by the gutter dimensions
                # the top and bottom borders are one continuous line
                # whereas the left and right borders are segments because of possible pagebreaks
                x1 = self._fpdf.l_margin
                x2 = x1 + float(self._width)
                y1 = y1 - self._outer_border_margin[1]
                # If the cell height exceeds the page break threshold, we clip the border
                # so that it does not visually extend beyond the page limit.
                if y1 + cell_height > self._fpdf.page_break_trigger:
                    y2 = self._fpdf.page_break_trigger
                else:
                    y2 = y1 + cell_height

                if j == 0:
                    # lhs border
                    self._fpdf.line(x1, y1, x1, y2)
                if j + cell.colspan == self._cols_count:
                    # rhs border
                    self._fpdf.line(x2, y1, x2, y2)
                    # continuous top line border
                    if i == 0:
                        self._fpdf.line(x1, y1, x2, y1)
                    # continuous bottom line border
                    if i + cell.rowspan == len(self.rows):
                        self._fpdf.line(x1, y2, x2, y2)

                self._fpdf.set_line_width(_remember_linewidth)

        if cell.img:
            x, y = self._fpdf.x, self._fpdf.y

            # if cell_height is None or width is given then call image with h=0
            # calling with h=0 means that the image will be rendered with an auto determined height
            cell_border_line_width = self._fpdf.line_width
            if cell.img_fill_width or cell_height is None:
                img_height = 0
            else:
                img_height = (
                    cell_height - padding.top - padding.bottom - cell_border_line_width
                )

            # apply padding
            self._fpdf.x += padding.left + cell_border_line_width / 2
            self._fpdf.y += padding.top + cell_border_line_width / 2

            image = self._fpdf.image(
                cell.img,
                w=col_width - padding.left - padding.right - cell_border_line_width,
                h=img_height,
                keep_aspect_ratio=True,
                link=cell.link,
                # the structure tree is also written to when only measuring the cell:
                # passing the text then would describe the image twice
                alt_text=None if height_query_only else cell.alt_text,
            )

            img_height = (
                image.rendered_height
                + padding.top
                + padding.bottom
                + cell_border_line_width
            )

            if img_height + y > self._fpdf.page_break_trigger:
                page_break_image = True

            self._fpdf.set_xy(x, y)

        # render text

        if cell.text and cell.rotate:
            assert style is not None
            cell_height = self._render_rotated_text(
                cell,
                style=style,
                align=Align.coerce(text_align),
                v_align=VAlign.coerce(v_align),
                padding=padding,
                line_height=row_height,
                col_width=col_width,
                cell_height=cell_height,
            )
        elif cell.text:
            dy: float = 0

            if cell_height is not None:
                assert cell_height_info is not None
                actual_text_height = cell_height_info.rendered_heights[j]

                if v_align == VAlign.M:
                    dy = (cell_height - actual_text_height) / 2
                elif v_align == VAlign.B:
                    dy = cell_height - actual_text_height

            self._fpdf.y += dy
            assert style is not None
            with self._fpdf.use_font_face(style):
                page_break_text, cell_height = self._fpdf.multi_cell(  # type: ignore[assignment,misc]
                    w=col_width,
                    h=row_height,
                    text=cell.text,
                    max_line_height=self._line_height,
                    border=0,
                    align=text_align,
                    new_x="RIGHT",
                    new_y="TOP",
                    fill=False,  # fill is already done above
                    markdown=self._markdown,
                    output=MethodReturnValue.PAGE_BREAK | MethodReturnValue.HEIGHT,
                    wrapmode=self._wrapmode,
                    padding=padding,
                    link=cell.link,
                    _text_runs=cell.text_runs,
                    **kwargs,
                )
                assert isinstance(page_break_text, bool)
                assert isinstance(cell_height, float)

            self._fpdf.y -= dy
        else:
            cell_height = 0

        do_pagebreak: bool = page_break_text or page_break_image
        assert cell_height is not None
        return do_pagebreak, img_height, cell_height

    def _render_rotated_text(
        self,
        cell: "Cell",
        *,
        style: FontFace,
        align: Align,
        v_align: VAlign,
        padding: Padding,
        line_height: float,
        col_width: float,
        cell_height: Optional[float],
    ) -> float:
        """
        Render the text of a cell rotated by 90 or -90 degrees, from the current position,
        that must be the top-left corner of the cell.
        If `cell_height` is `None`, nothing is rendered.

        Returns: the height required by the cell, including its padding.
        """
        pdf = self._fpdf
        x, y = pdf.x, pdf.y
        # pylint: disable=protected-access
        with pdf.use_font_face(style):
            # The lines of text follow the height of the cell, and are only broken on "\n":
            # it is the length of the longest one that defines the height required.
            prev_font, prev_font_style = pdf.current_font, pdf.font_style
            prev_underline = pdf.underline
            text_lines, offsets, bullets = (
                pdf._break_text_into_lines(  # pyright: ignore[reportPrivateUsage]
                    pdf.normalize_text(cell.text).replace("\r", ""),
                    width=math.inf,
                    clearance_margins=[],
                    align=Align.L,
                    markdown=self._markdown,
                    print_sh=False,
                    wrapmode=self._wrapmode,
                )
            )
            if self._markdown:
                pdf._set_font_style(  # pyright: ignore[reportPrivateUsage]
                    prev_font_style
                )
                pdf.current_font = prev_font
                pdf.underline = prev_underline
            line_lengths = [
                line.text_width + (offsets[k] if offsets else 0)
                for k, line in enumerate(text_lines)
            ]
            # It can be negative, with a negative .char_spacing:
            text_length = max(line_lengths + [0])
            # Same rule as in FPDF.multi_cell(), but on the 4 sides:
            # .c_margin only applies without padding
            top = padding.top or pdf.c_margin
            right = padding.right or pdf.c_margin
            bottom = padding.bottom or pdf.c_margin
            left = padding.left or pdf.c_margin
            required_height = top + text_length + bottom

            # Horizontal position of the block of text, whose lines are stacked
            # from left to right, or from right to left:
            text_width = (len(text_lines) - 1) * line_height + pdf.font_size
            free_width = col_width - left - right - text_width
            if FloatTolerance.less_than(free_width, 0):
                raise FPDFException(
                    "Not enough horizontal space to render the lines of a rotated text"
                )
            if cell_height is None:
                return required_height
            text_x = x + left
            if align in (Align.C, Align.X):
                text_x += free_width / 2
            elif align == Align.R:
                text_x += free_width
            # A line can be higher than its text, which is centered in it:
            block_x = text_x - (line_height - pdf.font_size) / 2
            block_width = len(text_lines) * line_height

            # Vertical position of the block of text:
            free_height = cell_height - required_height
            block_y = y + top
            if v_align == VAlign.M:
                block_y += free_height / 2
            elif v_align == VAlign.B:
                block_y += free_height

            if cell.link:
                # Clickable areas are not affected by FPDF.rotation()
                pdf.link(
                    text_x,
                    block_y,
                    text_width,
                    text_length,
                    cell.link,
                )

            # In the rotated frame, the text starts at the bottom of the block for 90 degrees,
            # and at its top for -90 degrees, so .v_align defines the alignment of the lines:
            if cell.rotate > 0:
                origin_x, origin_y = block_x, block_y + text_length
                aligned_at_start, aligned_at_end = VAlign.B, VAlign.T
            else:
                origin_x, origin_y = block_x + block_width, block_y
                aligned_at_start, aligned_at_end = VAlign.T, VAlign.B
            # The row is already known to fit on the page, but not the text before its rotation:
            prev_page_break_trigger = pdf.page_break_trigger
            pdf.page_break_trigger = math.inf
            # Local contexts are safe here in an unbreakable() block,
            # as it only replays Table.render():
            prev_in_unbreakable = (
                pdf._in_unbreakable  # pyright: ignore[reportPrivateUsage]
            )
            pdf._in_unbreakable = False  # pyright: ignore[reportPrivateUsage]
            record_quad_points = (
                pdf._record_text_quad_points  # pyright: ignore[reportPrivateUsage]
            )
            pdf._record_text_quad_points = False  # pyright: ignore[reportPrivateUsage]
            try:
                with pdf.rotation(cell.rotate, x=origin_x, y=origin_y):
                    for k, text_line in enumerate(text_lines):
                        line_x = origin_x
                        # Markdown lists are not aligned, to keep the bullets next to their items:
                        if v_align == aligned_at_end and not offsets:
                            line_x += text_length - line_lengths[k]
                        elif v_align != aligned_at_start and not offsets:
                            line_x += (text_length - line_lengths[k]) / 2
                        if record_quad_points:
                            # The areas highlighted are not affected by FPDF.rotation() either:
                            line_y = origin_y + line_x - origin_x
                            line_center = origin_x + (k + 0.5) * line_height
                            if cell.rotate > 0:
                                line_y = origin_y - (line_x - origin_x)
                                line_y -= line_lengths[k]
                            else:
                                line_center = origin_x - (k + 0.5) * line_height
                            pdf._add_quad_points(  # pyright: ignore[reportPrivateUsage]
                                line_center - pdf.font_size / 2,
                                line_y,
                                pdf.font_size,
                                line_lengths[k],
                                rotate=cell.rotate,
                            )
                        # .c_margin is added when rendering the marker & the line of text.
                        # Not using .set_xy(), as negative values would have another meaning:
                        line_x -= pdf.c_margin
                        pdf.x, pdf.y = line_x, origin_y + k * line_height
                        if offsets:
                            if bullets[k]:
                                pdf.cell(
                                    w=offsets[k],
                                    h=line_height,
                                    text=" • " if pdf.is_ttf_font else " - ",
                                )
                            pdf.x = line_x + offsets[k]
                        pdf._render_styled_text_line(  # pyright: ignore[reportPrivateUsage]
                            text_line._replace(max_width=text_line.text_width),
                            h=line_height,
                            prevent_font_change=self._markdown,
                        )
            finally:
                pdf.page_break_trigger = prev_page_break_trigger
                pdf._record_text_quad_points = (  # pyright: ignore[reportPrivateUsage]
                    record_quad_points
                )
                pdf._in_unbreakable = (  # pyright: ignore[reportPrivateUsage]
                    prev_in_unbreakable
                )
        pdf.set_xy(x, y)
        return required_height

    def _get_col_width(self, i: int, j: int, colspan: int = 1) -> float:
        """Gets width of a column in a table, this excludes the outer gutter (outside the table) but includes the inner gutter
        between columns if the cell spans multiple columns."""

        cols_count = self._cols_count
        assert self._width is not None
        width: float = (
            float(self._width)
            - (cols_count - 1) * self._gutter_width
            - 2 * float(self._outer_border_margin[0])
        )
        gutter_within_cell = max((colspan - 1) * self._gutter_width, 0)

        if not self._col_widths:
            return float(colspan * (width / cols_count) + gutter_within_cell)
        if isinstance(self._col_widths, NumberClass):
            return colspan * self._col_widths + gutter_within_cell
        if j >= len(self._col_widths):
            raise ValueError(
                f"Invalid .col_widths specified: missing width for table() column {j + 1} on row {i + 1}"
            )
        col_width: float = 0
        for k in range(j, j + colspan):
            col_ratio = self._col_widths[k] / self._total_col_widths
            col_width += col_ratio * width
            if k != j:
                col_width += self._gutter_width
        return col_width

    def _compute_rows_info(self) -> Iterator["RowLayoutInfo"]:
        # First pass: Regularise the table by processing the rowspan and colspan entries
        active_rowspans: dict[int, int] = {}
        prev_row_in_col: dict[int, tuple[Row, int, int]] = {}
        for i, row in enumerate(self.rows):
            # Link up rowspans
            active_rowspans, prior_rowspans = row.convert_spans(active_rowspans)
            prior_rowspan_set = set(prior_rowspans)
            extended_cells: set[tuple[int, int]] = set()
            for col_idx in prior_rowspans:
                # This cell is TableSpan.ROW, so accumulate to the previous row
                prev_info = prev_row_in_col.get(col_idx)
                if prev_info is None:
                    raise FPDFException(
                        "Invalid location for TableSpan.ROW placeholder entry"
                    )
                prev_row, prev_row_idx, start_col = prev_info
                cell = prev_row.cells[start_col]
                assert isinstance(cell, Cell)
                cell_key = (prev_row_idx, start_col)
                if cell_key in extended_cells:
                    continue
                if prev_row_idx + cell.rowspan != i or any(
                    k not in prior_rowspan_set
                    for k in range(start_col, start_col + cell.colspan)
                ):
                    raise FPDFException(
                        "Invalid location for TableSpan.ROW placeholder entry"
                    )
                # Since Cell objects are frozen, we need to recreate them to update the rowspan
                prev_row.cells[start_col] = replace(cell, rowspan=cell.rowspan + 1)
                extended_cells.add(cell_key)
            for j, cell in enumerate(row.cells):
                if isinstance(cell, Cell):
                    # Keep track of the non-span cells across all columns they cover
                    for k in range(j, j + cell.colspan):
                        prev_row_in_col[k] = (row, i, j)
        if len(active_rowspans) != 0:
            raise FPDFException("Rowspan extends beyond end of table")

        # Second pass: Estimate the cell sizes
        rowspan_list: list[RowSpanLayoutInfo] = []
        row_min_heights: list[Number] = []
        row_span_max: list[int] = []
        rendered_heights: list[dict[int, float]] = []
        # pylint: disable=protected-access
        with self._fpdf._disable_writing():  # pyright: ignore[reportPrivateUsage]
            for i, row in enumerate(self.rows):
                dictated_heights: list[float] = []
                img_heights: list[float] = []
                rendered_heights.append({})

                for j, cell in enumerate(row.cells):
                    if not isinstance(cell, Cell):  # placeholder cell
                        continue

                    # NB: ignore page_break since we might need to assign rowspan padding
                    _, img_height, text_height = self._render_table_cell(
                        i,
                        j,
                        cell,
                        row_height=self._line_height,
                    )
                    if cell.img_fill_width:
                        dictated_height = img_height
                    else:
                        dictated_height = text_height

                    # Store the dictated heights in a dict (not list) because of span elements
                    rendered_heights[i][j] = dictated_height

                    if cell.rowspan > 1:
                        # For spanned rows, use img_height if dictated_height is zero
                        rowspan_list.append(
                            RowSpanLayoutInfo(
                                j, i, cell.rowspan, dictated_height or img_height
                            )
                        )
                        # Often we want rowspans in headings, but issues arise if the span crosses outside the heading
                        is_heading = i < self._num_heading_rows
                        span_outside_heading = i + cell.rowspan > self._num_heading_rows
                        if is_heading and span_outside_heading:
                            raise FPDFException(
                                "Heading includes rowspan beyond the number of heading rows"
                            )
                    else:
                        dictated_heights.append(dictated_height)
                        img_heights.append(img_height)

                # The height of the rows is chosen as follows:
                # The "dictated height" is the space required for text/image, so pick the largest in the row
                # If this is zero, we will fill the space with images, so pick the largest image height
                # If this is still zero (e.g. empty/fully spanned row), use a sensible default
                min_height: float = 0
                if dictated_heights:
                    min_height = max(dictated_heights)
                    if min_height == 0:
                        min_height = max(img_heights)
                if min_height == 0:
                    min_height = self._line_height
                if row.min_height:
                    if min_height < row.min_height:
                        min_height = row.min_height
                elif self._min_row_height:
                    if min_height < self._min_row_height:
                        min_height = float(self._min_row_height)

                row_min_heights.append(min_height)
                row_span_max.append(row.max_rowspan)

        # Sort the spans so we allocate padding to the smallest spans first
        rowspan_list = sorted(rowspan_list, key=lambda span: span.length)

        # Third pass: allocate space required for the rowspans
        row_span_padding: list[float] = [0 for _ in self.rows]
        for span in rowspan_list:
            # accumulate already assigned properties
            max_padding: float = 0
            assigned_height = self._gutter_height * (span.length - 1)
            assigned_padding: float = 0
            for i in span.row_range():
                max_padding = max(max_padding, row_span_padding[i])
                assigned_height += float(row_min_heights[i])
                assigned_padding += row_span_padding[i]

            # does additional padding need to be distributed?
            if assigned_height + assigned_padding < span.contents_height:
                # when there are overlapping rowspans, can we stretch the cells to be evenly padded?
                if span.contents_height > assigned_height + span.length * max_padding:
                    # stretch all cells to have the same padding, for aesthetic reasons
                    padding = (span.contents_height - assigned_height) / span.length
                    for i in span.row_range():
                        row_span_padding[i] = padding
                else:
                    # add proportional padding to the rows
                    extra = span.contents_height - assigned_height - assigned_padding
                    for i in span.row_range():
                        row_span_padding[i] += extra / span.length

        # Fourth pass: compute the final element sizes
        for i, row in enumerate(self.rows):
            row_height: float = float(row_min_heights[i]) + row_span_padding[i]
            # Compute the size of merged cells
            merged_sizes: list[float] = [0, row_height]
            for j in range(i + 1, i + row_span_max[i]):
                merged_sizes.append(
                    merged_sizes[-1]
                    + self._gutter_height
                    + float(row_min_heights[j])
                    + row_span_padding[j]
                )
            # Pagebreak should not occur within ANY rowspan, so validate ACCUMULATED rowspans
            # This gets complicated because of overlapping rowspans (see `test_table_with_rowspan_and_pgbreak()`)
            # Eventually, this should be refactored to rearrange cells to permit breaks within spans
            pagebreak_height = row_height
            pagebreak_row = i + row_span_max[i]
            j = i + 1
            while j < pagebreak_row:
                # NB: this can't be a for loop because the upper limit might keep changing
                pagebreak_row = max(pagebreak_row, j + row_span_max[j])
                pagebreak_height += (
                    self._gutter_height
                    + float(row_min_heights[j])
                    + row_span_padding[j]
                )
                j += 1

            yield RowLayoutInfo(
                merged_sizes[1], pagebreak_height, rendered_heights[i], merged_sizes
            )


class Row:
    "Object that `Table.row()` yields, used to build a row in a table"

    def __init__(
        self,
        table: Table,
        style: Optional[FontFace] = None,
        v_align: Optional[str | VAlign] = None,
        min_height: Optional[float] = None,
    ) -> None:
        self._table = table
        self.cells: list[Optional[TableSpan | Cell]] = []
        self.style: Optional[FontFace] = style
        self.v_align = VAlign.coerce(v_align) if v_align else v_align
        self.min_height = min_height

    @property
    def cols_count(self) -> int:
        return sum(getattr(cell, "colspan", cell is not None) for cell in self.cells)

    @property
    def max_rowspan(self) -> int:
        spans = {cell.rowspan for cell in self.cells if isinstance(cell, Cell)}
        return max(spans) if len(spans) else 1

    def convert_spans(
        self, active_rowspans: dict[int, int]
    ) -> tuple[dict[int, int], Sequence[int]]:
        check_column_count(self.cols_count + len(active_rowspans))
        cells: list[Optional[Cell | TableSpan]] = []
        remaining_rowspans: dict[int, int] = {}
        reverse_rowspans: list[int] = []
        prev_col: Optional[int] = None
        col = 0

        def consume_active_rowspans() -> None:
            nonlocal col
            while col in active_rowspans:
                cells.append(None)
                if active_rowspans[col] > 1:
                    remaining_rowspans[col] = active_rowspans[col] - 1
                col += 1

        for cell in self.cells:
            if cell is None:
                continue
            consume_active_rowspans()
            if cell == TableSpan.COL:
                if prev_col is None:
                    raise FPDFException(
                        "Invalid location for TableSpan.COL placeholder entry"
                    )
                prev_cell = cells[prev_col]
                if (
                    not isinstance(prev_cell, Cell)
                    or prev_col + prev_cell.colspan != col
                ):
                    raise FPDFException(
                        "Invalid location for TableSpan.COL placeholder entry"
                    )
                cells[prev_col] = replace(prev_cell, colspan=prev_cell.colspan + 1)
                cells.append(None)  # processed
                col += 1
            elif cell == TableSpan.ROW:
                reverse_rowspans.append(col)
                cells.append(None)  # processed
                prev_col = None
                col += 1
            else:
                assert isinstance(cell, Cell)
                for k in range(col, col + cell.colspan):
                    if k in active_rowspans:
                        raise FPDFException(
                            f"Cell colspan overlaps with an active rowspan in column {k + 1}"
                        )
                prev_col = col
                cells.append(cell)
                if cell.colspan > 1:
                    cells.extend([None] * (cell.colspan - 1))
                col += cell.colspan

        # Drain any remaining active rowspans in columns beyond the row's cells,
        # padding with None so each placeholder lands at its true column index.
        for k, v in sorted(active_rowspans.items()):
            if k < col:
                continue
            if k > col:
                cells.extend([None] * (k - col))
                col = k
            cells.append(None)
            if v > 1:
                remaining_rowspans[k] = v - 1
            col += 1

        check_column_count(len(cells))

        # Record newly started rowspans after TableSpan.COL widening is complete.
        for i, placed_cell in enumerate(cells):
            if isinstance(placed_cell, Cell) and placed_cell.rowspan > 1:
                for k in range(i, i + placed_cell.colspan):
                    remaining_rowspans[k] = placed_cell.rowspan - 1

        self.cells = cells
        return remaining_rowspans, reverse_rowspans

    def cell(
        self,
        text: str = "",
        align: Optional[str | Align] = None,
        v_align: Optional[str | VAlign] = None,
        style: Optional[FontFace] = None,
        img: Optional[ImageType] = None,
        img_fill_width: bool = False,
        colspan: int = 1,
        rowspan: int = 1,
        padding: Optional[float | tuple[float, ...]] = None,
        link: Optional[str | int] = None,
        border: CellBordersLayout = CellBordersLayout.INHERIT,
        rotate: int = 0,
        alt_text: Optional[str] = None,
    ) -> "Cell | TableSpan":
        """
        Adds a cell to the row.

        Args:
            text (str): string content, can contain several lines.
                In that case, the row height will grow proportionally.
            align (str, fpdf.enums.Align): optional text alignment.
            v_align (str, fpdf.enums.VAlign): optional vertical text alignment.
            style (fpdf.fonts.FontFace): optional text style.
            img: optional. Either a string representing a file path to an image,
                an URL to an image, an io.BytesIO, or a instance of `PIL.Image.Image`.
            img_fill_width (bool): optional, defaults to False. Indicates to render the image
                using the full width of the current table column.
            colspan (int): optional number of columns this cell should span.
            rowspan (int): optional number of rows this cell should span.
            padding (float, tuple): cell padding, in the same format as the table padding.
                If omitted, the cell inherits the table padding.
            link (str, int): optional link, either an URL or an integer returned by `FPDF.add_link`, defining an internal link to a page
            border (fpdf.enums.CellBordersLayout): optional cell borders, defaults to `CellBordersLayout.INHERIT`
            rotate (int): optional rotation of the text, in degrees: `90` to read it from bottom to top,
                `-90` from top to bottom. The row height grows with the length of the text,
                that is only broken into several lines on explicit newlines. Defaults to 0.
            alt_text (str): optional alternative text describing the image of the cell,
                for accessibility purposes.

        """
        if rotate not in (0, 90, -90):
            raise ValueError(
                f"Invalid value provided rotate={rotate}: only 0, 90 & -90 are supported"
            )
        if rotate and img:
            raise NotImplementedError(
                "fpdf2 currently does not support rotating the image of a table cell"
            )
        if isinstance(text, NumberClass):
            text = str(text)

        if text and img:
            raise NotImplementedError(
                "fpdf2 currently does not support inserting text with an image in the same table cell."
                " Pull Requests are welcome to implement this 😊"
            )

        if isinstance(text, TableSpan):
            # Special placeholder object, converted to colspan/rowspan during processing
            self.cells.append(text)
            return text

        if not style:
            # pylint: disable=protected-access
            # We capture the current font settings:
            font_face = (
                self._table._fpdf.font_face()  # pyright: ignore[reportPrivateUsage]
            )
            if font_face not in (
                self.style,
                self._table._initial_style,  # pyright: ignore[reportPrivateUsage]
            ):
                style = font_face

        cell = Cell(
            text,
            align,
            VAlign.coerce(v_align) if v_align else v_align,
            style,
            img,
            img_fill_width,
            # a colspan below 1 spans one column, like a rowspan below 1 spans one row
            max(colspan, 1),
            rowspan,
            padding,
            link,
            CellBordersLayout.coerce(border),
            rotate,
            alt_text,
            None,
        )
        self.cells.append(cell)
        return cell


class TextRun(NamedTuple):
    "A part of a text, with its own style & link"

    text: str
    font_face: FontFace  # its emphasis is added to the one of the text
    char_vpos: CharVPos = CharVPos.LINE
    link: Optional[str | int] = None


@dataclass(frozen=True)
class Cell:
    "Internal representation of a table cell"

    __slots__ = (  # RAM usage optimization
        "text",
        "align",
        "v_align",
        "style",
        "img",
        "img_fill_width",
        "colspan",
        "rowspan",
        "padding",
        "link",
        "border",
        "rotate",
        "alt_text",
        "text_runs",
    )
    text: str
    align: Optional[str | Align]
    v_align: Optional[str | VAlign]
    style: Optional[FontFace]
    img: Optional[ImageType]
    img_fill_width: bool
    colspan: int
    rowspan: int
    padding: Optional[float | Sequence[float] | Padding]
    link: Optional[str | int]
    border: CellBordersLayout
    rotate: int
    alt_text: Optional[str]
    # when the parts of the text have different styles or links, those parts:
    text_runs: Optional[Sequence[TextRun]]

    def write(self, text: str, align: Optional[Align | str] = None) -> None:
        raise NotImplementedError("Not implemented yet")


@dataclass(frozen=True)
class RowLayoutInfo:
    height: float
    # accumulated rowspans to take in account when considering page breaks:
    pagebreak_height: float
    # heights of every cell in the row:
    rendered_heights: dict[int, float]
    merged_heights: list[float]


@dataclass(frozen=True)
class RowSpanLayoutInfo:
    column: int
    start: int
    length: int
    contents_height: float

    def row_range(self) -> range:
        return range(self.start, self.start + self.length)


def draw_box_borders(
    pdf: "FPDF",
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    border: str | Literal[0, 1],
    fill_color: Optional[DeviceCMYK | DeviceGray | DeviceRGB] = None,
) -> None:
    """Draws a box using the provided style - private helper used by table for drawing the cell and table borders.
    Difference between this and rect() is that border can be defined as "L,R,T,B" to draw only some of the four borders;
    compatible with get_border(i,k)

    See Also: rect()"""
    if fill_color:
        prev_fill_color = pdf.fill_color
        pdf.set_fill_color(fill_color)

    sl: list[str] = []

    k = pdf.k

    # y top to bottom instead of bottom to top
    y1 = pdf.h - y1
    y2 = pdf.h - y2

    # scale
    x1 *= k
    x2 *= k
    y2 *= k
    y1 *= k

    if isinstance(border, str) and set(border).issuperset("LTRB"):
        border = 1

    if fill_color:
        op = "B" if border == 1 else "f"
        sl.append(f"{x1:.2f} {y2:.2f} " f"{x2 - x1:.2f} {y1 - y2:.2f} re {op}")
    elif border == 1:
        sl.append(f"{x1:.2f} {y2:.2f} " f"{x2 - x1:.2f} {y1 - y2:.2f} re S")

    if isinstance(border, str):
        if "L" in border:
            sl.append(f"{x1:.2f} {y2:.2f} m " f"{x1:.2f} {y1:.2f} l S")
        if "B" in border:
            sl.append(f"{x1:.2f} {y2:.2f} m " f"{x2:.2f} {y2:.2f} l S")
        if "R" in border:
            sl.append(f"{x2:.2f} {y2:.2f} m " f"{x2:.2f} {y1:.2f} l S")
        if "T" in border:
            sl.append(f"{x1:.2f} {y1:.2f} m " f"{x2:.2f} {y1:.2f} l S")

    s = " ".join(sl)
    pdf._out(  # pyright: ignore[reportPrivateUsage] # pylint: disable=protected-access
        s
    )

    if fill_color:
        pdf.set_fill_color(prev_fill_color)  # type: ignore[arg-type]
