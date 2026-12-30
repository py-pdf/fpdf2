"""
Usage documentation at: <https://py-pdf.github.io/fpdf2/Annotations.html>
"""

import hashlib
import math
from datetime import datetime
from typing import TYPE_CHECKING, Any, Optional, Sequence

from .actions import Action
from .drawing_primitives import (
    DeviceCMYK,
    DeviceGray,
    DeviceRGB,
    convert_to_device_color,
)
from .enums import (
    AnnotationFlag,
    AnnotationName,
    AssociatedFileRelationship,
    FileAttachmentAnnotationName,
)
from .syntax import (
    Destination,
    Name,
    PDFArray,
    PDFContentStream,
    PDFDate,
    PDFObject,
    PDFString,
    build_obj_dict,
    create_dictionary_string as pdf_dict,
    create_list_string as pdf_list,
    iobj_ref as pdf_ref,
)
from .util import trim_trailing_zeros

if TYPE_CHECKING:
    from .encryption import StandardSecurityHandler
    from .output import PDFOptionalContentGroup

# cf. https://docs.verapdf.org/validation/pdfa-part1/#rule-653-2
DEFAULT_ANNOT_FLAGS = (AnnotationFlag.PRINT,)


class AnnotationMixin:
    def __init__(
        self,
        subtype: str,
        x: float,
        y: float,
        width: float,
        height: float,
        flags: tuple[AnnotationFlag | str, ...] = DEFAULT_ANNOT_FLAGS,
        contents: Optional[str] = None,
        dest: Optional[Destination | PDFString] = None,
        action: Optional[Action] = None,
        color: Optional[
            tuple[float, float, float] | str | DeviceRGB | DeviceGray | DeviceCMYK
        ] = None,
        modification_time: Optional[datetime] = None,
        title: Optional[str] = None,
        quad_points: Optional[Sequence[float]] = None,
        border_width: float = 0,  # PDF readers support: displayed by Acrobat but not Sumatra
        name: AnnotationName | FileAttachmentAnnotationName | None = None,
        ink_list: Optional[tuple[float, ...]] = None,  # for ink annotations
        file_spec: Optional["FileSpec | str"] = None,
        field_type: Optional[str] = None,
        value: Optional[str] = None,
        default_appearance: Optional[str] = None,  # for free text annotations
        appearance_stream: Optional[bytes] = None,
    ) -> None:
        if not all(math.isfinite(value) for value in (x, y, width, height)):
            raise ValueError(
                "Annotation position and size must be finite numbers:"
                f" x={x}, y={y}, width={width}, height={height}"
            )
        if not math.isfinite(border_width) or border_width < 0:
            raise ValueError(
                f"Annotation border width must be zero or a positive number: {border_width}"
            )
        self.type = Name("Annot")
        self.subtype = Name(subtype)
        self.rect = pdf_list(
            [
                trim_trailing_zeros(f"{coord:.2f}")
                for coord in (x, y - height, x + width, y)
            ]
        )
        self.border = PDFArray([0, 0, border_width]).serialize()
        self.f_t = Name(field_type) if field_type else None
        self.v = value
        self.f = 0
        for flag in flags:
            self.f |= AnnotationFlag.coerce(flag)
        self.contents = PDFString(contents, encrypt=True) if contents else None
        self.a = action
        self.dest = dest
        self.c: Optional[str]
        if isinstance(color, (str, DeviceRGB, DeviceGray, DeviceCMYK)):
            # a hex string would otherwise be written one character at a time
            self.c = PDFArray(convert_to_device_color(color).colors).serialize()
        else:
            self.c = PDFArray(color).serialize() if color else None
        self.t = PDFString(title, encrypt=True) if title else None
        self.m = PDFDate(modification_time, encrypt=True) if modification_time else None
        self.quad_points = (
            pdf_list(
                [trim_trailing_zeros(f"{quad_point:.2f}") for quad_point in quad_points]
            )
            if quad_points
            else None
        )
        self.p = None  # must always be set before calling .serialize()
        self.name = name
        self.ink_list = (
            (
                "["
                + pdf_list([trim_trailing_zeros(f"{coord:.2f}") for coord in ink_list])
                + "]"
            )
            if ink_list
            else None
        )
        self.f_s = file_spec
        self.d_a = (
            PDFString(default_appearance, encrypt=True) if default_appearance else None
        )
        # Normal appearance stream (/AP << /N ... >>): set to the raw content stream
        # bytes of the Form XObject. An empty bytestring produces a blank appearance,
        # which is a portable way to hide the default icon of an annotation.
        # The actual /AP dictionary is filled in at output time, once the appearance
        # Form XObject has been assigned an object ID - cf. issue #561.
        self.a_p = None
        self._appearance_stream = appearance_stream
        self._appearance_bbox = (width, height)
        # Optional Content Group (/OC <ref>): filled in at output time when the
        # annotation was created inside a presentation_step() context.
        self.o_c: Optional["PDFOptionalContentGroup"] = None
        self._ocg_name: Optional[str] = None

    def optional_content_group(self) -> Optional[str]:
        return self._ocg_name

    def set_optional_content_group(self, name: Optional[str]) -> None:
        self._ocg_name = name


class PDFAnnotation(AnnotationMixin, PDFObject):
    "A PDF annotation that get serialized as an obj<</>>endobj block"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)


class AnnotationDict(AnnotationMixin):
    "A PDF annotation that get serialized as an inline <<dictionary>>"

    __slots__ = (  # RAM usage optimization
        "type",
        "subtype",
        "rect",
        "border",
        "f_t",
        "v",
        "f",
        "contents",
        "a",
        "dest",
        "c",
        "t",
        "quad_points",
        "p",
        "name",
        "ink_list",
        "f_s",
        "d_a",
        "a_p",
        "_appearance_stream",
        "_appearance_bbox",
        "o_c",
        "_ocg_name",
    )

    def serialize(
        self,
        _security_handler: Optional["StandardSecurityHandler"] = None,
        _obj_id: Optional[int] = None,
    ) -> str:
        obj_dict = build_obj_dict(
            {key: getattr(self, key) for key in dir(self)},
            _security_handler=_security_handler,
            _obj_id=_obj_id,
        )
        return pdf_dict(obj_dict)

    def __repr__(self) -> str:
        keys = [key for key in dir(self) if not key.startswith("__")]
        d = {key: getattr(self, key) for key in keys}
        d = {key: value for key, value in d.items() if not callable(value)}
        return f"AnnotationDict(**{d})"


class EmbeddedFileParams:
    "The /Params dictionary of an embedded file"

    def __init__(
        self,
        size: int,
        creation_date: Optional[datetime] = None,
        modification_date: Optional[datetime] = None,
        checksum: Optional[bytes] = None,
    ) -> None:
        self.size = size
        self.creation_date = creation_date
        self.modification_date = modification_date
        self.checksum = checksum

    def serialize(
        self,
        _security_handler: Optional["StandardSecurityHandler"] = None,
        _obj_id: Optional[int] = None,
    ) -> str:
        params: dict[str, object] = {"/Size": self.size}
        for key, date in (
            ("/CreationDate", self.creation_date),
            ("/ModDate", self.modification_date),
        ):
            if date:
                params[key] = PDFDate(date, with_tz=True, encrypt=True).serialize(
                    _security_handler=_security_handler, _obj_id=_obj_id
                )
        if self.checksum:
            checksum = self.checksum
            if _security_handler:
                assert _obj_id is not None
                checksum = _security_handler.encrypt_stream(checksum, _obj_id)
            params["/CheckSum"] = f"<{checksum.hex()}>"
        return pdf_dict(params)


class PDFEmbeddedFile(PDFContentStream):
    def __init__(
        self,
        basename: str,
        contents: bytes,
        desc: str = "",
        creation_date: Optional[datetime] = None,
        modification_date: Optional[datetime] = None,
        mime_type: Optional[str] = None,
        af_relationship: Optional[AssociatedFileRelationship] = None,
        compress: bool = False,
        checksum: bool = False,
    ):
        super().__init__(contents=contents, compress=compress)
        self.type = Name("EmbeddedFile")
        file_hash: Optional[bytes] = None
        if checksum:
            file_hash = hashlib.new("md5", contents, usedforsecurity=False).digest()
        if mime_type:
            self.subtype = Name(mime_type)
        self.params = EmbeddedFileParams(
            size=len(contents),
            creation_date=creation_date,
            modification_date=modification_date,
            checksum=file_hash,
        )
        self._basename: str = basename  # private so that it does not get serialized
        self._desc: str = desc  # private so that it does not get serialized
        self._globally_enclosed: bool = True
        self._af_relationship: Optional[AssociatedFileRelationship] = af_relationship
        self._file_spec: Optional[FileSpec] = None

    def globally_enclosed(self) -> bool:
        return self._globally_enclosed

    def set_globally_enclosed(self, value: bool) -> None:
        self._globally_enclosed = value

    def basename(self) -> str:
        return self._basename

    def file_spec(self) -> "FileSpec":
        if not self._file_spec:
            self._file_spec = FileSpec(
                self, self._basename, self._desc, self._af_relationship
            )
        return self._file_spec


class FileSpec(PDFObject):

    def __init__(
        self,
        embedded_file: PDFEmbeddedFile,
        basename: str,
        desc: Optional[str] = None,
        af_relationship: Optional[AssociatedFileRelationship] = None,
    ):
        super().__init__()
        self.type = Name("Filespec")
        self.f = PDFString(basename, encrypt=True)
        self.u_f = PDFString(basename, encrypt=True)
        if desc:
            self.desc = PDFString(desc, encrypt=True)
        if af_relationship:
            self.a_f_relationship = Name(af_relationship.value)
        self._embedded_file = embedded_file

    @property
    def e_f(self) -> str:
        return pdf_dict({"/F": pdf_ref(self._embedded_file.id)})
