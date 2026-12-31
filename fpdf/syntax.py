"""
Classes & functions that represent core elements of the PDF syntax

Most of what happens in a PDF happens in objects, which are formatted like so:
```
3 0 obj
<</Type /Page
/Parent 1 0 R
/Resources 2 0 R
/Contents 4 0 R>>
endobj
```

The first line says that this is the third object in the structure of the document.

There are 8 kinds of objects (Adobe Reference, 51):

* Boolean values
* Integer and real numbers
* Strings
* Names
* Arrays
* Dictionaries
* Streams
* The null object

The `<<` in the second line and the `>>` in the line preceding `endobj` denote
that it is a dictionary object. Dictionaries map Names to other objects.

Names are the strings preceded by `/`, valid Names do not have to start with a
capital letter, they can be any ascii characters, # and two characters can
escape non-printable ascii characters, described on page 57.

`3 0 obj` means what follows here is the third object, but the name Type
(represented here by `/Type`) is mapped to an indirect object reference:
`0 obj` vs `0 R`.

The structure of this data, in python/dict form, is thus:
```
third_obj = {
  '/Type': '/Page'),
  '/Parent': iobj_ref(1),
  '/Resources': iobj_ref(2),
  '/Contents': iobj_ref(4),
}
```

Content streams are of the form:
```
4 0 obj
<</Filter /ASCIIHexDecode /Length 22>>
stream
68656c6c6f20776f726c64
endstream
endobj
```

The contents of this module are internal to fpdf2, and not part of the public API.
They may change at any time without prior warning or any deprecation period,
in non-backward-compatible ways.
"""

# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false, reportAttributeAccessIssue=false

import math
import re
import zlib
from abc import ABC
from codecs import BOM_UTF16_BE
from datetime import datetime, timezone
from decimal import Decimal
from typing import (
    TYPE_CHECKING,
    Any,
    Mapping,
    Optional,
    Protocol,
    Sequence,
    TypeAlias,
    Union,
    runtime_checkable,
)

from .util import Number, NumberClass, escape_parens, number_to_str, trim_trailing_zeros

if TYPE_CHECKING:
    from .drawing import InheritType
    from .encryption import StandardSecurityHandler


def clear_empty_fields(d: Mapping[str, object]) -> Mapping[str, object]:
    return {k: v for k, v in d.items() if v or v is False or v == 0}


def _format_pdf_number(number: object) -> str:
    value = str(number)
    if isinstance(number, float) and "e" in value.lower():
        value = format(Decimal(value), "f")
    return trim_trailing_zeros(value)


def create_dictionary_string(
    dict_: Mapping[str, object],
    open_dict: str = "<<",
    close_dict: str = ">>",
    field_join: str = "\n",
    key_value_join: str = " ",
    has_empty_fields: bool = False,
) -> str:
    """format dictionary as PDF dictionary

    @param dict_: dictionary of values to render
    @param open_dict: string to open PDF dictionary
    @param close_dict: string to close PDF dictionary
    @param field_join: string to join fields with
    @param key_value_join: string to join key to value with
    @param has_empty_fields: whether or not to clear_empty_fields first.
    """
    if has_empty_fields:
        dict_ = clear_empty_fields(dict_)

    return "".join(
        [
            open_dict,
            field_join.join(
                key_value_join.join(
                    (
                        k,
                        (
                            "null"
                            if v is None
                            else (
                                str(v).lower()
                                if isinstance(v, bool)
                                else (
                                    _format_pdf_number(v)
                                    if isinstance(v, float)
                                    else str(v)
                                )
                            )
                        ),
                    )
                )
                for k, v in dict_.items()
            ),
            close_dict,
        ]
    )


def create_list_string(list_: list[str]) -> str:
    """format list of strings as PDF array"""
    return f"[{' '.join(list_)}]"


def iobj_ref(n: int) -> str:
    """format an indirect PDF Object reference from its id number"""
    return f"{n} 0 R"


def create_stream(
    stream: bytearray | bytes | str,
    encryption_handler: Optional["StandardSecurityHandler"] = None,
    obj_id: Optional[int] = None,
) -> str:
    if isinstance(stream, (bytearray, bytes)):
        stream = str(stream, "latin-1")
    if encryption_handler:
        assert obj_id is not None
        encryption_handler.encrypt(stream, obj_id)
    return "\n".join(["stream", stream, "endstream"])


def wrap_in_local_context(draw_commands: list[str]) -> list[str]:
    """
    Wrap a series of draw commands (list of strings) in a local context marker, so that changes to
    draw style only apply to these commands.
    """
    return ["q"] + draw_commands + ["Q"]


class Raw(str):
    """str subclass signifying raw data to be directly emitted to PDF without transformation."""


class Name(str):
    """str subclass signifying a PDF name, which are emitted differently than normal strings."""

    NAME_ESC = re.compile(
        b"[^" + bytes(v for v in range(33, 127) if v not in b"()<>[]{}/%#\\") + b"]"
    )

    def serialize(
        self,
        _security_handler: Optional["StandardSecurityHandler"] = None,
        _obj_id: Optional[int] = None,
    ) -> str:
        escaped = self.NAME_ESC.sub(
            lambda m: b"#%02X" % m[0][0], self.encode()
        ).decode()
        return f"/{escaped}"


class PDFObject:
    # Main features of this class:
    # * delay ID assignment
    # * implement serializing
    # Note: several child classes use __slots__ to save up some memory

    def __init__(self) -> None:
        self._id: Optional[int] = None

    @property
    def id(self) -> int:
        if self._id is None:
            raise AttributeError(
                f"{self.__class__.__name__} has not been assigned an ID yet"
            )
        return self._id

    @id.setter
    def id(self, n: int) -> None:
        self._id = n

    @property
    def ref(self) -> str:
        return iobj_ref(self.id)

    def serialize(
        self,
        obj_dict: Optional[dict[str, object]] = None,
        _security_handler: Optional["StandardSecurityHandler"] = None,
    ) -> str:
        "Serialize the PDF object as an obj<</>>endobj text block"
        output: list[str] = []
        output.append(f"{self.id} 0 obj")
        output.append("<<")
        if not obj_dict:
            obj_dict = self._build_obj_dict(_security_handler)
        output.append(create_dictionary_string(obj_dict, open_dict="", close_dict=""))
        output.append(">>")
        # Subclasses return bytes for stream objects.
        content_stream = self.content_stream()  # pylint: disable=assignment-from-none
        if content_stream is not None:
            output.append(create_stream(content_stream))
        output.append("endobj")
        return "\n".join(output)

    # pylint: disable=no-self-use
    def content_stream(self) -> Optional[bytes]:
        "Return None for no stream; subclasses may return bytes, including an empty stream."
        return None

    def _build_obj_dict(
        self, security_handler: Optional["StandardSecurityHandler"] = None
    ) -> dict[str, object]:
        """
        Build the PDF Object associative map to serialize,
        based on this class instance properties.
        The property names are converted from snake_case to CamelCase,
        and prefixed with a slash character "/".
        """
        return build_obj_dict(
            {key: getattr(self, key) for key in dir(self)},
            _security_handler=security_handler,
            _obj_id=self.id,
        )


class PDFContentStream(PDFObject):
    # Passed to zlib.compress() - In range 0-9 - Default is currently equivalent to 6:
    _COMPRESSION_LEVEL = -1

    def __init__(self, contents: bytes | bytearray, compress: bool = False):
        super().__init__()
        self._contents = (
            zlib.compress(contents, level=self._COMPRESSION_LEVEL)
            if compress
            else bytes(contents)
        )
        self.filter = Name("FlateDecode") if compress else None
        self.length = len(self._contents)

    # method override
    def content_stream(self) -> bytes:
        return self._contents

    # method override
    def serialize(
        self,
        obj_dict: Optional[dict[str, object]] = None,
        _security_handler: Optional["StandardSecurityHandler"] = None,
    ) -> str:
        if _security_handler:
            assert not obj_dict
            if not isinstance(self._contents, (bytearray, bytes)):
                self._contents = self._contents.encode("latin-1")
            self._contents = _security_handler.encrypt_stream(self._contents, self.id)
            self.length = len(self._contents)
        return super().serialize(obj_dict, _security_handler)


def build_obj_dict(
    key_values: dict[str, object],
    _security_handler: Optional["StandardSecurityHandler"] = None,
    _obj_id: Optional[int] = None,
) -> dict[str, object]:
    """
    Build the PDF Object associative map to serialize, based on a key-values dict.
    The property names are converted from snake_case to CamelCase,
    and prefixed with a slash character "/".
    """

    obj_dict = {}
    for key, value in key_values.items():
        if (
            callable(value)
            or key.startswith("_")
            or key in ("id", "ref")
            or value is None
        ):
            continue
        # pylint: disable=redefined-loop-name
        if hasattr(value, "value"):  # e.g. Enum subclass
            value = value.value
        if isinstance(value, PDFObject):  # indirect object reference
            value = value.ref
        elif hasattr(value, "serialize"):  # pyright: ignore[reportUnknownArgumentType]
            # e.g. PDFArray, PDFString, Name, Destination, Action...
            value = value.serialize(
                _security_handler=_security_handler, _obj_id=_obj_id
            )
        elif isinstance(value, bool):
            value = str(value).lower()
        obj_dict[f"/{camel_case(key)}"] = value
    return obj_dict


def camel_case(snake_case: str) -> str:
    return "".join(x for x in snake_case.title() if x != "_")


def encode_text_string(text: str) -> bytes:
    """
    Encode a "text string", as defined in the PDF spec: ASCII if possible,
    or else UTF-16BE with a BOM. Latin-1 must not be used, as readers decode
    the strings without a BOM as PDFDocEncoding, which differs from it.
    """
    if text.isascii():
        return text.encode("ascii")
    return BOM_UTF16_BE + text.encode("utf-16-be")


class PDFString(str):
    USE_HEX_ENCODING = True
    encrypt: bool = False
    """
    Setting this to False can reduce the encoded strings size,
    but then there can be a risk of badly encoding some unicode strings - cf. issue #458
    """

    def __new__(cls, content: str, encrypt: bool = False) -> "PDFString":
        """
        Args:
            content (str): text
            encrypt (bool): if document encryption is enabled, should this string be encrypted?
        """
        self = super().__new__(cls, content)
        self.encrypt = encrypt
        return self

    def serialize(
        self,
        _security_handler: Optional["StandardSecurityHandler"] = None,
        _obj_id: Optional[int] = None,
    ) -> str:
        if _security_handler and self.encrypt:
            assert _obj_id is not None
            return _security_handler.encrypt_string(self, _obj_id)
        if self.isascii():
            return f"({escape_parens(self)})"
        data = encode_text_string(self)
        if self.USE_HEX_ENCODING:
            # Using the "Hexadecimal String" format defined in the PDF spec:
            return f"<{data.hex()}>"
        return f"({escape_parens(data).decode('latin-1')})"


class PDFDate:
    def __init__(
        self, date: datetime, with_tz: bool = False, encrypt: bool = False
    ) -> None:
        """
        Args:
            date (datetime): self-explanatory
            with_tz (bool): should the timezone be encoded in included in the date?
            encrypt (bool): if document encryption is enabled, should this string be encrypted?
        """
        # like set_creation_date(), a date without a timezone is in local time
        self.date = date.astimezone() if with_tz and not date.tzinfo else date
        self.with_tz = with_tz
        self.encrypt = encrypt

    def __repr__(self) -> str:
        return f"PDFDate({self.date}, with_tz={self.with_tz}, encrypt={self.encrypt})"

    def serialize(
        self,
        _security_handler: Optional["StandardSecurityHandler"] = None,
        _obj_id: Optional[int] = None,
    ) -> str:
        out_str = f"D:{self.date.year:04d}{self.date:%m%d%H%M%S}"
        if self.with_tz:
            assert self.date.tzinfo
            if self.date.tzinfo == timezone.utc:
                out_str += "Z"
            else:
                out_str += f"{self.date:%z}"
                out_str = out_str[:-2] + "'" + out_str[-2:] + "'"
        if _security_handler and self.encrypt:
            assert _obj_id
            return _security_handler.encrypt_string(out_str, _obj_id)
        return f"({out_str})"


class PDFArray(list[Any]):
    def serialize(
        self,
        _security_handler: Optional["StandardSecurityHandler"] = None,
        _obj_id: Optional[int] = None,
    ) -> str:
        if all(
            isinstance(elem, str) and not hasattr(elem, "serialize") for elem in self
        ):
            serialized_elems = " ".join(self)
        elif all(isinstance(elem, bool) for elem in self):
            serialized_elems = " ".join(str(elem).lower() for elem in self)
        elif all(elem is None for elem in self):
            serialized_elems = " ".join("null" for _ in self)
        elif all(
            isinstance(elem, (int, float)) and not isinstance(elem, bool)
            for elem in self
        ):
            serialized_elems = " ".join(_format_pdf_number(elem) for elem in self)
        else:
            serialized_chunks: list[str] = []
            for elem in self:
                if isinstance(elem, PDFObject):
                    serialized_chunks.append(elem.ref)
                elif hasattr(elem, "serialize"):
                    serialized_chunks.append(
                        elem.serialize(
                            _security_handler=_security_handler, _obj_id=_obj_id
                        )
                    )
                elif isinstance(elem, bool):
                    serialized_chunks.append(str(elem).lower())
                elif isinstance(elem, (int, float)):
                    serialized_chunks.append(_format_pdf_number(elem))
                elif elem is None:
                    serialized_chunks.append("null")
                else:
                    serialized_chunks.append(str(elem))
            serialized_elems = "\n".join(serialized_chunks)
        return f"[{serialized_elems}]"


# cf. section 8.2.1 "Destinations" of the 2006 PDF spec 1.7:
class Destination(ABC):
    def serialize(
        self,
        _security_handler: Optional["StandardSecurityHandler"] = None,
        _obj_id: Optional[int] = None,
    ) -> str:
        raise NotImplementedError


class DestinationXYZ(Destination):
    def __init__(
        self,
        page: int,
        top: Optional[float],
        left: float = 0,
        zoom: str | float = "null",
    ) -> None:
        self.page_number = page
        self.top = top
        self.left = left
        self.zoom = zoom
        self.page_ref: Optional[str] = None

    @property
    def top(self) -> Optional[float]:
        return self._top

    @top.setter
    def top(self, value: Optional[float]) -> None:
        self._top = self._validate_coordinate("top", value, allow_none=True)

    @property
    def left(self) -> float:
        return self._left

    @left.setter
    def left(self, value: float) -> None:
        validated = self._validate_coordinate("left", value, allow_none=False)
        assert validated is not None  # allow_none=False never returns None
        self._left = validated

    @staticmethod
    def _validate_coordinate(
        name: str, value: Optional[float], *, allow_none: bool
    ) -> Optional[float]:
        # Store only built-in values so serialization cannot use a custom __str__.
        if value is None and allow_none:
            return None
        if isinstance(value, int) and not isinstance(value, bool):
            return int.__int__(value)
        if isinstance(value, float) and math.isfinite(value):
            return float.__float__(value)
        if allow_none:
            raise ValueError(f"{name} must be a finite number or None")
        raise ValueError(f"{name} must be a finite number")

    @property
    def zoom(self) -> str | float:
        return self._zoom

    @zoom.setter
    def zoom(self, value: str | float) -> None:
        # Store only built-in values so serialization cannot use a custom __str__.
        if isinstance(value, str) and str.__eq__(value, "null"):
            self._zoom: str | float = "null"
        elif isinstance(value, int) and not isinstance(value, bool):
            self._zoom = int.__int__(value)
        elif isinstance(value, float) and math.isfinite(value):
            self._zoom = float.__float__(value)
        else:
            raise ValueError('zoom must be a finite number or "null"')

    def __eq__(self, dest: object) -> bool:
        if not isinstance(dest, DestinationXYZ):
            return False
        return (
            self.page_number == dest.page_number
            and self.top == dest.top
            and self.left == dest.left
            and self.zoom == dest.zoom
        )

    def __hash__(self) -> int:
        return hash((self.page_number, self.top, self.left, self.zoom))

    def __repr__(self) -> str:
        return f'DestinationXYZ(page_number={self.page_number}, top={self.top}, left={self.left}, zoom="{self.zoom}", page_ref={self.page_ref})'

    def serialize(
        self,
        _security_handler: Optional["StandardSecurityHandler"] = None,
        _obj_id: Optional[int] = None,
    ) -> str:
        left = round(self.left, 2) if isinstance(self.left, float) else self.left
        top = round(self.top, 2) if isinstance(self.top, float) else self.top
        assert self.page_ref
        return (
            f"[{self.page_ref} /XYZ {_format_pdf_number(left)} "
            f"{'null' if top is None else _format_pdf_number(top)} "
            f"{_format_pdf_number(self.zoom)}]"
        )

    def replace(
        self,
        page: Optional[int] = None,
        top: Optional[float] = None,
        left: Optional[float] = None,
        zoom: Optional[str | float] = None,
    ) -> "DestinationXYZ":
        assert (
            not self.page_ref
        ), "DestinationXYZ should not be copied after serialization"
        return DestinationXYZ(
            page=self.page_number if page is None else page,
            top=self.top if top is None else top,
            left=self.left if left is None else left,
            zoom=self.zoom if zoom is None else zoom,
        )


@runtime_checkable
class PrimitiveSerializable(Protocol):
    def serialize(self) -> str: ...


PDFScalar: TypeAlias = Union[Raw, Name, str, bytes, bool, None, Number, "InheritType"]

PDFPrimitive: TypeAlias = (
    PDFScalar
    | Sequence["PDFPrimitive"]
    | Mapping["Name", "PDFPrimitive"]
    | PrimitiveSerializable
)


def render_pdf_primitive(primitive: PDFPrimitive) -> Raw:
    """
    Render a Python value as a PDF primitive type.

    Container types (tuples/lists and dicts) are rendered recursively. This supports
    values of the type Name, str, bytes, numbers, booleans, list/tuple, and dict.

    Any custom type can be passed in as long as it provides a `serialize` method that
    takes no arguments and returns a string. The primitive object is returned directly
    if it is an instance of the `Raw` class. Otherwise, The existence of the `serialize`
    method is checked before any other type checking is performed, so, for example, a
    `dict` subclass with a `serialize` method would be converted using its `pdf_repr`
    method rather than the built-in `dict` conversion process.

    Args:
        primitive: the primitive value to convert to its PDF representation.

    Returns:
        Raw-wrapped str of the PDF representation.

    Raises:
        ValueError: if a dictionary key is not a Name.
        TypeError: if `primitive` does not have a known conversion to a PDF
            representation.
    """

    if isinstance(primitive, Raw):
        return primitive

    if isinstance(primitive, PrimitiveSerializable):
        output = primitive.serialize()
    elif primitive is None:
        output = "null"
    elif isinstance(primitive, str):
        output = f"({escape_parens(primitive)})"
    elif isinstance(primitive, bytes):
        output = f"<{primitive.hex()}>"
    elif isinstance(primitive, bool):  # has to come before number check
        output = ["false", "true"][primitive]
    elif isinstance(primitive, NumberClass):
        output = number_to_str(primitive)
    elif isinstance(primitive, (list, tuple)):
        output = "[" + " ".join(render_pdf_primitive(val) for val in primitive) + "]"
    elif isinstance(primitive, dict):
        item_list: list[str] = []
        for key, val in primitive.items():
            if not isinstance(key, Name):
                raise ValueError("dict keys must be Names")

            item_list.append(
                render_pdf_primitive(key) + " " + render_pdf_primitive(val)
            )

        output = "<< " + "\n".join(item_list) + " >>"
    else:
        raise TypeError(f"cannot produce PDF representation for value {primitive!r}")

    return Raw(output)
