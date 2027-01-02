"""
PDF template helpers for fpdf2.

Usage documentation at: <https://py-pdf.github.io/fpdf2/Templates.html>
"""

__author__ = "Mariano Reingart <reingart@gmail.com>"
__copyright__ = "Copyright (C) 2010 Mariano Reingart"
__license__ = "LGPL 3.0"

import codecs
import csv
import json
import locale
import os
import warnings
from copy import deepcopy
from numbers import Number
from typing import Any, Optional, Sequence, List

from .deprecation import get_stack_level
from .enums import WrapMode, XPos, YPos
from .errors import FPDFException
from .fonts import TTFFont
from .fpdf import FPDF
from .util import get_scale_factor


def _skip_bom(encoding: str) -> str:
    """A byte order mark, which Excel writes in UTF-8 files, is not part of the text."""
    if encoding == "locale":  # accepted by open(), but not known to codecs
        encoding = locale.getencoding()
    return "utf-8-sig" if codecs.lookup(encoding).name == "utf-8" else encoding


def _rgb(col: int) -> tuple[float, float, float]:
    return (col // 65536), (col // 256 % 256), (col % 256)


def _rgb_as_str(col: int) -> str:
    r, g, b = _rgb(col)
    if (r == 0 and g == 0 and b == 0) or g == -1:
        return f"{r / 255:.3f} g"
    return f"{r / 255:.3f} {g / 255:.3f} {b / 255:.3f} rg"


def _parse_hex_color(value: str) -> int:
    """The number of a "#rrggbb" color, or of its "#rgb" shorthand, as in CSS."""
    digits = value[1:]
    if len(digits) == 3:
        digits = "".join(digit * 2 for digit in digits)
    return int(digits, 16)


class FlexTemplate:
    """
    A flexible templating class.

    Allows to apply one or several template definitions to any page of
    a document in any combination.

    Usage documentation at: <https://py-pdf.github.io/fpdf2/Templates.html>
    """

    def __init__(
        self, pdf: FPDF, elements: Optional[Sequence[dict[str, Any]]] = None
    ) -> None:
        """
        Args:
            pdf (fpdf.fpdf.FPDF): All content will be added to this `FPDF` instance.
            elements (list[dict]): A template definition in a list of dicts.
                If you omit this, then you need to call either load_elements()
                or parse_csv() before doing anything else.
        """
        if not isinstance(pdf, FPDF):
            raise TypeError("'pdf' must be an instance of fpdf.FPDF()")
        self.pdf = pdf
        self.splitting_pdf: Optional[FPDF] = None  # for split_multicell()
        if elements is not None:
            self.load_elements(elements)
        self.handlers = {
            "T": self._text,
            "L": self._line,
            "I": self._image,
            "B": self._rect,
            "E": self._ellipse,
            "BC": self._barcode,
            "C39": self._code39,
            "W": self._write,
        }
        self.texts: dict[str, Any] = {}

    def load_elements(self, elements: Sequence[dict[str, Any]]) -> None:
        """
        Load a template definition.

        Args:
            elements (list of dicts): A template definition in a list of dicts
        """
        key_config = {
            # key: type
            "name": (str, type(None)),
            "type": (str, type(None)),
            "x1": (int, float),
            "y1": (int, float),
            "w": (int, float),
            "h": (int, float),
            "new_x": (str, type(None)),
            "new_y": (str, type(None)),
            "x2": (int, float),
            "y2": (int, float),
            "font": (str, type(None)),
            "size": (int, float),
            "bold": object,  # "bool or equivalent"
            "italic": object,
            "underline": object,
            "foreground": int,
            "background": int,
            "align": (str, type(None)),
            "text": (str, type(None)),
            "priority": int,
            "multiline": (bool, type(None)),
            "rotate": (int, float),
            "wrapmode": (str, type(None)),
            "dash_pattern": (dict, type(None)),
            "keep_aspect_ratio": (int, type(None)),
        }

        self.elements: Sequence[dict[str, Any]] = elements
        self.keys: list[str] = []
        for e in elements:
            # priority is optional, but we need a default for sorting.
            if not "priority" in e:
                e["priority"] = 0
            for k in ("name", "type"):
                if k not in e:
                    raise KeyError(f"Mandatory key '{k}' missing in input data")
            # Text elements may use cursor-relative positioning and cell dimensions
            # (w/h) instead of the legacy bounding box (x1/y1/x2/y2).
            cursor_text = e["type"].upper() == "T" and (
                "new_x" in e
                or "new_y" in e
                or "x1" not in e
                or "y1" not in e
                or "w" in e
                or "h" in e
            )
            # Text elements may specify dimensions using w/h instead of x2/y2.
            if e["type"].upper() == "T":
                if "x2" not in e and "w" in e:
                    e["x2"] = e.get("x1", 0) + e["w"]

                if "y2" not in e and "h" in e and "y1" in e:
                    e["y2"] = e["y1"] + e["h"]

            if e["type"].upper() == "C39":
                # Preserve legacy aliases, including support for rotation/scaling.
                if "x1" not in e and "x" in e:
                    e["x1"] = e["x"]
                if "y1" not in e and "y" in e:
                    e["y1"] = e["y"]
                if "y2" not in e and "h" in e and "y1" in e:
                    e["y2"] = e["y1"] + e["h"]
            # x2 is optional for barcode types and cursor-positioned text.
            if "x2" not in e:
                if e["type"].upper() in ["BC", "C39"]:
                    e["x2"] = 0
            for k in ("x1", "y1", "x2", "y2"):
                if k not in e and not cursor_text:
                    raise KeyError(f"Mandatory key '{k}' missing in input data")
            # Cursor-positioned text without h/y2 (resp. w/x2) is deliberately
            # left without y2 (resp. x2): its size then defaults to the font's
            # line height (resp. to the text width or up to the right margin).
            if not "size" in e and e["type"].upper() == "C39":
                if "w" in e:
                    e["size"] = e["w"]
            if "dash_pattern" in e:
                for k in e["dash_pattern"].keys():
                    if k not in ("dash", "gap", "phase"):
                        raise KeyError(f"Invalid key '{k}' in dash_pattern")
                if "dash" not in e["dash_pattern"]:
                    e["dash_pattern"]["dash"] = 0
                if "gap" not in e["dash_pattern"]:
                    e["dash_pattern"]["gap"] = e["dash_pattern"]["dash"]
                if "phase" not in e["dash_pattern"]:
                    e["dash_pattern"]["phase"] = 0

            for k, t in key_config.items():
                if k in e and not isinstance(e[k], t):  # type: ignore[arg-type]
                    ttype = (
                        t.__name__
                        if isinstance(t, type)
                        else " or ".join([f"'{x.__name__}'" for x in t])  # type: ignore[attr-defined]
                    )
                    raise TypeError(
                        f"Value of element item '{k}' must be {ttype}, not '{type(e[k]).__name__}'."
                    )
            self.keys.append(e["name"].lower())

    @staticmethod
    def _parse_colorcode(s: str) -> int:
        """Allow hex and oct values for colors"""
        if s[:2] in ["0x", "0X"]:
            return int(s, 16)
        if s[0] == "0":
            return int(s, 8)
        return int(s)

    @staticmethod
    def _parse_multiline(s: str) -> Optional[bool]:
        i = int(s)
        if i > 0:
            return True
        if i < 0:
            return False
        return None

    def parse_json(self, infile: os.PathLike[str], encoding: str = "utf-8") -> None:
        """
        Load the template definition from a JSON file.
        The data must be structured as an array of objects, with names and values exactly
        equivalent to what would get supplied to load_elements(),

        Args:
            infile (str, path-like object): The filepath of the JSON file.
            encoding (str): The character encoding of the file. Default is UTF-8.
        """
        with open(infile, encoding=_skip_bom(encoding)) as f:
            data = json.load(f)
            for d in data:
                fgval = d.get("foreground")
                if fgval and isinstance(fgval, str):
                    if fgval.lower().startswith("#"):
                        d["foreground"] = _parse_hex_color(fgval)
                    else:
                        raise ValueError(
                            "If foreground is a string, it must have the form '#rrggbb' or '#rgb'."
                        )
                bgval = d.get("background")
                if bgval and isinstance(bgval, str):
                    if bgval.lower().startswith("#"):
                        d["background"] = _parse_hex_color(bgval)
                    else:
                        raise ValueError(
                            "If background is a string, it must have the form '#rrggbb' or '#rgb'."
                        )
            self.load_elements(data)

    def parse_csv(
        self,
        infile: os.PathLike[str],
        delimiter: str = ",",
        decimal_sep: str = ".",
        encoding: Optional[str] = None,
    ) -> None:
        """
        Load the template definition from a CSV file.

        Args:
            infile (str, path-like object): The filepath of the CSV file.
            delimiter (str): The character that separates the fields in the CSV file:
                Usually a comma, semicolon, or tab.
            decimal_sep (str): The decimal separator used in the file.
                Usually either a point or a comma.
            encoding (str): The character encoding of the file.
                Default is the system default encoding.
        """

        def _varsep_float(s: str, default: str = "0") -> float:
            """Convert to float with given decimal separator"""
            # glad to have nonlocal scoping...
            return float((s.strip() or default).replace(decimal_sep, "."))

        key_config = (
            # key, converter, mandatory
            ("name", str, True),
            ("type", str, True),
            ("x1", _varsep_float, False),
            ("y1", _varsep_float, False),
            ("x2", _varsep_float, False),
            ("y2", _varsep_float, False),
            ("font", str, False),
            ("size", _varsep_float, False),
            ("bold", int, False),
            ("italic", int, False),
            ("underline", int, False),
            ("foreground", self._parse_colorcode, False),
            ("background", self._parse_colorcode, False),
            ("align", str, False),
            ("text", str, False),
            ("priority", int, False),
            ("multiline", self._parse_multiline, False),
            ("rotate", _varsep_float, False),
            ("wrapmode", str, False),
            ("keep_aspect_ratio", int, False),
            ("w", _varsep_float, False),
            ("h", _varsep_float, False),
            ("new_x", str, False),
            ("new_y", str, False),
        )

        elements: List[dict[str, Any]] = []
        if encoding is None:
            encoding = locale.getpreferredencoding()
        with open(infile, encoding=_skip_bom(encoding)) as f:
            for row in csv.reader(f, delimiter=delimiter):
                if not any(val.strip() for val in row):
                    continue  # a blank line, or the empty rows of a spreadsheet
                # fill in blanks for any missing items
                row.extend([""] * (len(key_config) - len(row)))
                kargs: dict[str, Any] = {}
                for val, cfg in zip(row, key_config):
                    vs = val.strip()
                    if not vs:
                        if cfg[2]:  # mandatory
                            if cfg[0] == "x2" and row[1].strip().upper() in [
                                "BC",
                                "C39",
                            ]:
                                # two types don't need x2, but offset rendering does
                                pass
                            else:
                                raise FPDFException(
                                    f"Mandatory value '{cfg[0]}' missing in csv data"
                                )
                        elif cfg[0] == "priority":
                            # formally optional, but we need some value for sorting
                            kargs["priority"] = 0
                        # otherwise, let the type handlers use their own defaults
                    else:
                        kargs[cfg[0]] = cfg[1](vs)  # type: ignore[operator]
                elements.append(kargs)
        self.load_elements(elements)

    def __setitem__(self, name: str, value: Any) -> None:
        assert isinstance(
            name, str
        ), f"name must be of type 'str', not '{type(name).__name__}'."
        # value has too many valid types to reasonably check here
        if name.lower() not in self.keys:
            raise FPDFException(f"Element not loaded, cannot set item: {name}")
        self.texts[name.lower()] = value

    # setitem shortcut (may be further extended)
    set = __setitem__

    def __contains__(self, name: str) -> bool:
        assert isinstance(
            name, str
        ), f"name must be of type 'str', not '{type(name).__name__}'."
        return name.lower() in self.keys

    def __getitem__(self, name: str) -> Any:
        assert isinstance(
            name, str
        ), f"name must be of type 'str', not '{type(name).__name__}'."
        key = name.lower()
        if key not in self.keys:
            raise KeyError(name)
        if key in self.texts:
            # text for this page:
            return self.texts[key]
        # find first element for default text:
        return next(
            (x.get("text") for x in self.elements if x["name"].lower() == key), None
        )

    def split_multicell(self, text: str, element_name: str) -> list[str]:
        """
        Split a string between words, for the parts to fit into a given element
        width. Additional splits will be made replacing any '\\n' characters.

        Args:
            text (str): The input text string.
            element_name (str): The name of the template element to fit the text inside.

        Returns:
            A list of substrings, each of which will fit into the element width
            when rendered in the element font style and size.
        """
        element = next(
            element
            for element in self.elements
            if element["name"].lower() == element_name.lower()
        )
        if not self.splitting_pdf:
            # Use the same unit as the target document,
            # so that the element width is measured like when rendering it:
            self.splitting_pdf = FPDF(unit=self.pdf.k)
            self.splitting_pdf.add_page()
        assert self.splitting_pdf is not None
        style = ""
        if element.get("bold"):
            style += "B"
        if element.get("italic"):
            style += "I"
        # an element without a font or a size is rendered with those of _text()
        family = element.get("font")
        family = ("helvetica" if family is None else family).strip().lower()
        fontkey = family + style
        if fontkey not in self.splitting_pdf.fonts:
            font = self.pdf.fonts.get(fontkey)
            if isinstance(font, TTFFont):
                # Even a dry run can add glyphs to the font subset.
                self.splitting_pdf.fonts[fontkey] = deepcopy(font)
        if element.get("underline"):
            style += "U"
        self.splitting_pdf.set_font(family, style, element.get("size", 10))
        # Without w (resp. h), a cursor-relative element's size depends on the
        # cursor position at render time, so it cannot be determined here.
        if "w" in element:
            w_cell = element["w"]
        elif "x1" in element and "x2" in element:
            w_cell = element["x2"] - element["x1"]
        else:
            raise ValueError(
                f"Cannot split text for element '{element['name']}': its width"
                " depends on the cursor position. Please specify 'w' or both"
                " 'x1' and 'x2'."
            )
        h_cell: Optional[float]
        if "h" in element:
            h_cell = element["h"]
        elif "y1" in element and "y2" in element:
            h_cell = element["y2"] - element["y1"]
        elif "y2" not in element:
            h_cell = None  # default line height, like when rendering
        else:
            raise ValueError(
                f"Cannot split text for element '{element['name']}': its height"
                " depends on the cursor position. Please specify 'h' or both"
                " 'y1' and 'y2'."
            )
        wrapmode = element.get("wrapmode")
        return self.splitting_pdf.multi_cell(  # type: ignore[return-value]
            w=w_cell,
            h=h_cell,
            text=str(text),
            align=element.get("align") or "",
            dry_run=True,
            output="LINES",
            wrapmode=WrapMode.WORD if wrapmode is None else wrapmode,
        )

    def _text(
        self,
        *_: Any,
        x1: Optional[float] = None,
        y1: Optional[float] = None,
        x2: Optional[float] = None,
        y2: Optional[float] = None,
        w: Optional[float] = None,
        h: Optional[float] = None,
        text: str = "",
        font: str = "helvetica",
        size: float = 10,
        scale: float = 1.0,
        bold: bool = False,
        italic: bool = False,
        underline: bool = False,
        align: str = "",
        foreground: int = 0,
        background: Optional[int] = None,
        multiline: Optional[bool] = None,
        wrapmode: str = "WORD",
        new_x: Optional[str] = None,
        new_y: Optional[str] = None,
        **__: Any,
    ) -> None:
        if not text and new_x is None and new_y is None:
            return
        pdf = self.pdf
        if pdf.text_color != _rgb_as_str(foreground):  # type: ignore[comparison-overlap]
            pdf.set_text_color(*_rgb(foreground))
        if background is None:
            fill = False
        else:
            fill = True
            if pdf.fill_color != _rgb_as_str(background):  # type: ignore[comparison-overlap]
                pdf.set_fill_color(*_rgb(background))

        font = font.strip().lower()
        style = ""
        for tag in "B", "I", "U":
            if text.startswith(f"<{tag}>") and text.endswith(f"</{tag}>"):
                text = text[3:-4]
                style += tag
        if bold:
            style += "B"
        if italic:
            style += "I"
        if underline:
            style += "U"
        pdf.set_font(font, style, size * scale)
        # Omitted coordinates deliberately mean "leave the current cursor
        # coordinate unchanged", not coordinate zero.
        if x1 is not None or y1 is not None:
            pdf.set_xy(
                pdf.get_x() if x1 is None else x1,
                pdf.get_y() if y1 is None else y1,
            )
        # Without any width (w/x2) or height (h/y2) information, fall back to
        # the defaults of cell()/multi_cell(): text width (single line) or up
        # to the right margin (multi_cell), and the font's line height.
        width: Optional[float] = None
        if w is not None:
            width = w
        elif x2 is not None:
            width = x2 - (x1 if x1 is not None else pdf.get_x())
        height: Optional[float] = None
        if h is not None:
            height = h
        elif y2 is not None:
            height = y2 - (y1 if y1 is not None else pdf.get_y())
        mc_width = 0 if width is None else width  # multi_cell() needs a number

        # set default values, because cell() does not know how to
        # treat None as value for new_x, new_y
        new_xx = XPos.RIGHT if new_x is None else new_x
        if multiline:
            new_yy = YPos.NEXT if new_y is None else new_y
        else:
            new_yy = YPos.TOP if new_y is None else new_y

        if multiline is None:  # write without wrapping/trimming (default)
            pdf.cell(
                w=width,
                h=height,
                text=text,
                border=0,
                align=align,
                fill=fill,
                new_x=new_xx,
                new_y=new_yy,
            )
        elif multiline:  # automatic word - warp
            pdf.multi_cell(
                w=mc_width,
                h=height,
                text=text,
                border=0,
                align=align,
                fill=fill,
                wrapmode=WrapMode.coerce(wrapmode),
                new_x=new_xx,
                new_y=new_yy,
            )
        else:  # trim to fit exactly the space defined
            text = pdf.multi_cell(  # type: ignore[index,assignment]
                w=mc_width,
                h=height,
                text=text,
                align=align,
                wrapmode=WrapMode.coerce(wrapmode),
                dry_run=True,
                output="LINES",
            )[0]
            pdf.cell(
                w=mc_width,
                h=height,
                text=text,
                border=0,
                align=align,
                fill=fill,
                new_x=new_xx,
                new_y=new_yy,
            )

    def _line(
        self,
        *_: Any,
        x1: float = 0,
        y1: float = 0,
        x2: float = 0,
        y2: float = 0,
        size: float = 0,
        scale: float = 1.0,
        foreground: int = 0,
        dash_pattern: Optional[tuple[float, float, float]] = None,
        **__: Any,
    ) -> None:
        assert self.pdf.draw_color is not None
        if self.pdf.draw_color.serialize().lower() != _rgb_as_str(foreground):
            self.pdf.set_draw_color(*_rgb(foreground))
        self.pdf.set_line_width(size * scale)
        if dash_pattern is not None:
            # Save dash_pattern to restore after this line
            restore_dash_pattern = self.pdf.dash_pattern
            if isinstance(dash_pattern, dict):
                self.pdf.set_dash_pattern(
                    dash_pattern.get(  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
                        "dash", 0
                    ),
                    dash_pattern.get(  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
                        "gap", 0
                    ),
                    dash_pattern.get(  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
                        "phase", 0
                    ),
                )
            else:
                self.pdf.set_dash_pattern(
                    dash_pattern[0], dash_pattern[1], dash_pattern[2]
                )
        self.pdf.line(x1, y1, x2, y2)
        if dash_pattern is not None:
            self.pdf.set_dash_pattern(
                **restore_dash_pattern  # pyright: ignore[reportPossiblyUnboundVariable]
            )

    def _rect(
        self,
        *_: Any,
        x1: float = 0,
        y1: float = 0,
        x2: float = 0,
        y2: float = 0,
        size: float = 0,
        scale: float = 1.0,
        foreground: int = 0,
        background: Optional[int] = None,
        dash_pattern: Optional[tuple[float, float, float]] = None,
        **__: Any,
    ) -> None:
        pdf = self.pdf
        assert pdf.draw_color is not None
        if pdf.draw_color.serialize().lower() != _rgb_as_str(foreground):
            pdf.set_draw_color(*_rgb(foreground))
        if background is None:
            style = "D"
        else:
            style = "FD"
            if pdf.fill_color != _rgb_as_str(background):  # type: ignore[comparison-overlap]
                pdf.set_fill_color(*_rgb(background))
        pdf.set_line_width(size * scale)
        if dash_pattern is not None:
            # Save dash_pattern to restore after this rect
            restore_dash_pattern = self.pdf.dash_pattern
            if isinstance(dash_pattern, dict):
                pdf.set_dash_pattern(
                    dash_pattern.get(  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
                        "dash", 0
                    ),
                    dash_pattern.get(  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
                        "gap", 0
                    ),
                    dash_pattern.get(  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
                        "phase", 0
                    ),
                )
            else:
                pdf.set_dash_pattern(dash_pattern[0], dash_pattern[1], dash_pattern[2])
        pdf.rect(x1, y1, x2 - x1, y2 - y1, style=style)
        if dash_pattern is not None:
            self.pdf.set_dash_pattern(
                **restore_dash_pattern  # pyright: ignore[reportPossiblyUnboundVariable]
            )

    def _ellipse(
        self,
        *_: Any,
        x1: float = 0,
        y1: float = 0,
        x2: float = 0,
        y2: float = 0,
        size: float = 0,
        scale: float = 1.0,
        foreground: int = 0,
        background: Optional[int] = None,
        dash_pattern: Optional[tuple[float, float, float]] = None,
        **__: Any,
    ) -> None:
        pdf = self.pdf
        assert pdf.draw_color is not None
        if pdf.draw_color.serialize().lower() != _rgb_as_str(foreground):
            pdf.set_draw_color(*_rgb(foreground))
        if background is None:
            style = "D"
        else:
            style = "FD"
            if pdf.fill_color != _rgb_as_str(background):  # type: ignore[comparison-overlap]
                pdf.set_fill_color(*_rgb(background))
        pdf.set_line_width(size * scale)
        if dash_pattern is not None:
            # Save dash_pattern to restore after this ellipse
            restore_dash_pattern = self.pdf.dash_pattern
            if isinstance(dash_pattern, dict):
                pdf.set_dash_pattern(
                    dash_pattern.get(  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
                        "dash", 0
                    ),
                    dash_pattern.get(  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
                        "gap", 0
                    ),
                    dash_pattern.get(  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
                        "phase", 0
                    ),
                )
            else:
                pdf.set_dash_pattern(dash_pattern[0], dash_pattern[1], dash_pattern[2])
        pdf.ellipse(x1, y1, x2 - x1, y2 - y1, style=style)
        if dash_pattern is not None:
            self.pdf.set_dash_pattern(
                **restore_dash_pattern  # pyright: ignore[reportPossiblyUnboundVariable]
            )

    def _image(
        self,
        *_: Any,
        x1: float = 0,
        y1: float = 0,
        x2: float = 0,
        y2: float = 0,
        text: str = "",
        keep_aspect_ratio: bool = False,
        **__: Any,
    ) -> None:
        if text:
            self.pdf.image(
                text,
                x1,
                y1,
                w=x2 - x1,
                h=y2 - y1,
                link="",
                keep_aspect_ratio=keep_aspect_ratio,
            )

    def _barcode(
        self,
        *_: Any,
        x1: float = 0,
        y1: float = 0,
        x2: float = 0,
        y2: float = 0,
        text: str = "",
        font: str = "interleaved 2of5 nt",
        size: float = 1,
        scale: float = 1.0,
        foreground: int = 0,
        **__: Any,
    ) -> None:
        # pylint: disable=unused-argument
        pdf = self.pdf
        assert pdf.fill_color is not None
        if pdf.fill_color.serialize().lower() != _rgb_as_str(foreground):
            pdf.set_fill_color(*_rgb(foreground))
        font = font.lower().strip()
        if font == "interleaved 2of5 nt":
            pdf.interleaved2of5(text, x1, y1, w=size * scale, h=y2 - y1)

    def _code39(
        self,
        *_: Any,
        x1: float = 0,
        y1: float = 0,
        y2: float = 0,
        text: str = "",
        size: float = 1.5,
        scale: float = 1.0,
        foreground: int = 0,
        x: Optional[float] = None,
        y: Optional[float] = None,
        w: Optional[float] = None,
        h: Optional[float] = None,
        **__: Any,
    ) -> None:
        if x is not None or y is not None or w is not None or h is not None:
            warnings.warn(
                (
                    "code39 arguments x/y/w/h are deprecated since v2.4.4,"
                    " please use x1/y1/y2/size instead"
                ),
                DeprecationWarning,
                stacklevel=get_stack_level(),
            )
        pdf = self.pdf
        assert pdf.fill_color is not None
        if pdf.fill_color.serialize().lower() != _rgb_as_str(foreground):
            pdf.set_fill_color(*_rgb(foreground))
        h = y2 - y1
        if h <= 0:
            h = 5
        pdf.code39(text, x1, y1, size * scale, h)

    # Added by Derek Schwalenberg Schwalenberg1013@gmail.com to allow (url) links in
    # templates (using write method) 2014-02-22
    def _write(
        self,
        *_: Any,
        x1: float = 0,
        y1: float = 0,
        x2: float = 0,
        y2: float = 0,
        text: str = "",
        font: str = "helvetica",
        size: float = 10,
        scale: float = 1.0,
        bold: bool = False,
        italic: bool = False,
        underline: bool = False,
        link: Optional[int | str] = "",
        foreground: int = 0,
        **__: Any,
    ) -> None:
        # pylint: disable=unused-argument
        if not text:
            return
        pdf = self.pdf
        if pdf.text_color != _rgb_as_str(foreground):  # type: ignore[comparison-overlap]
            pdf.set_text_color(*_rgb(foreground))
        font = font.strip().lower()
        style = ""
        for tag in "B", "I", "U":
            if text.startswith(f"<{tag}>") and text.endswith(f"</{tag}>"):
                text = text[3:-4]
                style += tag
        if bold:
            style += "B"
        if italic:
            style += "I"
        if underline:
            style += "U"
        pdf.set_font(font, style, size * scale)
        pdf.set_xy(x1, y1)
        # 5 mm in any unit, scaled like the font
        line_height = 5 * get_scale_factor("mm") / pdf.k * scale
        pdf.write(line_height, text, link)

    def render(
        self,
        offsetx: float = 0.0,
        offsety: float = 0.0,
        rotate: float = 0.0,
        scale: float = 1.0,
    ) -> None:
        """
        Add the contents of the template to the PDF document.

        Args:
            offsetx, offsety (float): Place the template to move its origin to the given coordinates.
            rotate (float): Rotate the inserted template around its (offset) origin.
            scale (float): Scale the inserted template by this factor.
        """
        sorted_elements = sorted(self.elements, key=lambda x: x["priority"])

        # make sure scaling is considered if the first element in the template
        # has no x1 and/or y1 coordinate
        scaled_cursor_x = self.pdf.get_x() * scale
        scaled_cursor_y = self.pdf.get_y() * scale
        if offsetx:
            scaled_cursor_x += offsetx
        if offsety:
            scaled_cursor_y += offsety
        first_text = True
        with self.pdf.local_context():
            for element in sorted_elements:
                ele = element.copy()  # don't want to modify the callers original
                for key in ("font", "align", "wrapmode"):
                    if ele.get(key) is None:  # e.g. null in a JSON file
                        ele.pop(key, None)
                ele["text"] = self.texts.get(ele["name"].lower(), ele.get("text", ""))
                if ele["text"] is None:  # as an empty text
                    ele["text"] = ""
                if isinstance(ele["text"], Number) and ele["type"].upper() != "I":
                    ele["text"] = str(ele["text"])
                # Apply scale/offset to the starting cursor once, for the first
                # text element that is actually rendered. Skipped (empty) text
                # elements must leave the cursor untouched, and elements with
                # absolute x1/y1 position themselves.
                if (
                    first_text
                    and ele["type"].upper() == "T"
                    and (
                        ele["text"]
                        or ele.get("new_x") is not None
                        or ele.get("new_y") is not None
                    )
                ):
                    if "x1" not in ele or "y1" not in ele:
                        self.pdf.set_xy(scaled_cursor_x, scaled_cursor_y)
                    first_text = False
                if scale != 1.0:
                    if "w" in ele:
                        ele["w"] *= scale
                    if "h" in ele:
                        ele["h"] *= scale
                    if "x1" in ele:
                        ele["x1"] *= scale
                    if "y1" in ele:
                        ele["y1"] *= scale
                    if "x2" in ele:
                        ele["x2"] *= scale
                    if "y2" in ele:
                        ele["y2"] *= scale
                    if ele.get("dash_pattern"):
                        ele["dash_pattern"] = {
                            key: value * scale
                            for key, value in ele["dash_pattern"].items()
                        }
                if offsetx and "x1" in ele:
                    ele["x1"] += offsetx
                if offsetx and "x2" in ele:
                    ele["x2"] += offsetx
                if offsety and "y1" in ele:
                    ele["y1"] += offsety
                if offsety and "y2" in ele:
                    ele["y2"] += offsety
                ele["scale"] = scale
                handler_name = ele["type"].upper()
                if rotate:  # don't rotate by 0.0 degrees
                    with self.pdf.rotation(rotate, offsetx, offsety):
                        rot_pos_x = ele["x1"] if "x1" in ele else self.pdf.get_x()
                        rot_pos_y = ele["y1"] if "y1" in ele else self.pdf.get_y()
                        if "rotate" in ele and ele["rotate"]:
                            with self.pdf.rotation(ele["rotate"], rot_pos_x, rot_pos_y):
                                self.handlers[handler_name](**ele)
                        else:
                            self.handlers[handler_name](**ele)
                else:
                    if "rotate" in ele and ele["rotate"]:
                        rot_pos_x = ele["x1"] if "x1" in ele else self.pdf.get_x()
                        rot_pos_y = ele["y1"] if "y1" in ele else self.pdf.get_y()
                        with self.pdf.rotation(ele["rotate"], rot_pos_x, rot_pos_y):
                            self.handlers[handler_name](**ele)
                    else:
                        self.handlers[handler_name](**ele)
                # need to move cursor if absolute new positions are requested
                # and offsets are applied
                # (coerce, as FPDF.cell() accepts these values case-insensitively)
                if ele.get("new_x") is not None and XPos.coerce(ele["new_x"]) in (
                    XPos.LMARGIN,
                    XPos.RMARGIN,
                ):
                    self.pdf.set_x(self.pdf.get_x() + offsetx)

                if ele.get("new_y") is not None and YPos.coerce(ele["new_y"]) in (
                    YPos.TMARGIN,
                    YPos.BMARGIN,
                ):
                    current_x = self.pdf.get_x()
                    self.pdf.set_y(self.pdf.get_y() + offsety)
                    self.pdf.set_x(current_x)  # set_y is overwriting x!

        self.texts = {}  # reset modified entries for the next page


class Template(FlexTemplate):
    """
    A simple templating class.

    Allows to apply a single template definition to all pages of a document.

    Usage documentation at: <https://py-pdf.github.io/fpdf2/Templates.html>
    """

    # Disabling this check due to the "format" parameter below:
    # pylint: disable=redefined-builtin
    def __init__(
        self,
        infile: Optional[os.PathLike[str]] = None,
        elements: Optional[Sequence[dict[str, Any]]] = None,
        format: str = "A4",
        orientation: str = "portrait",
        unit: str = "mm",
        title: str = "",
        author: str = "",
        subject: str = "",
        creator: str = "",
        keywords: str = "",
    ) -> None:
        """
        Args:
            infile (str): [**DEPRECATED since 2.2.0**] unused, will be removed in a later version
            elements (list[dict]): A template definition in a list of dicts.
                If you omit this, then you need to call either load_elements()
                or parse_csv() before doing anything else.
            format (str): The page format of the document (eg. "A4" or "letter").
            orientation (str): The orientation of the document.
                Possible values are "portrait"/"P" or "landscape"/"L"
            unit (str): The units used in the template definition.
                One of "mm", "cm", "in", "pt", or a number for points per unit.
            title (str): The title of the document.
            author (str): The author of the document.
            subject (str): The subject matter of the document.
            creator (str): The creator of the document.
        """
        if infile:
            warnings.warn(
                '"infile" is deprecated since v2.2.0, unused and will soon be removed',
                DeprecationWarning,
                stacklevel=get_stack_level(),
            )
        for arg in (
            "format",
            "orientation",
            "unit",
            "title",
            "author",
            "subject",
            "creator",
            "keywords",
        ):
            # nosemgrep: python.lang.security.dangerous-globals-use.dangerous-globals-use
            if not isinstance(locals()[arg], str):
                raise TypeError(f'Argument "{arg}" must be of type str.')
        pdf = FPDF(format=format, orientation=orientation, unit=unit)
        pdf.set_title(title)
        pdf.set_author(author)
        pdf.set_creator(creator)
        pdf.set_subject(subject)
        pdf.set_keywords(keywords)
        super().__init__(pdf=pdf, elements=elements)

    def add_page(self) -> None:
        """Finish the current page, and proceed to the next one."""
        if self.pdf.page:
            self.render()
        self.pdf.add_page()

    # pylint: disable=arguments-differ
    def render(self, outfile: Optional[str] = None, dest: Optional[str] = None) -> None:  # type: ignore[override]
        """
        Finish the document and process all pending data.

        Args:
            outfile (str): If given, the PDF file will be written to this file name.
                Alternatively, the `.pdf.output()` method can be manually called.
            dest (str): [**DEPRECATED since 2.2.0**] unused, will be removed in a later version.
        """
        if dest:
            warnings.warn(
                '"dest" is deprecated since v2.2.0, unused and will soon be removed',
                DeprecationWarning,
                stacklevel=get_stack_level(),
            )
        self.pdf.set_font("helvetica", style="B", size=16)
        self.pdf.set_auto_page_break(False, margin=0)
        super().render()
        if outfile:
            self.pdf.output(outfile)
