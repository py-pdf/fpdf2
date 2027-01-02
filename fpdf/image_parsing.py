# pyright: reportOptionalMemberAccess=false
# mypy: disable-error-code=no-untyped-call
import base64
import hashlib
import http.client
import io
import ipaddress
import logging
import re
import socket
import zlib
from dataclasses import dataclass
from io import BytesIO
from math import ceil
from os import name as os_name
from pathlib import Path
from typing import (
    TYPE_CHECKING,
    Any,
    BinaryIO,
    Iterable,
    Optional,
    TypeAlias,
    TypeGuard,
    no_type_check,
)
from urllib.parse import unquote_to_bytes, urlsplit
from urllib.request import (
    HTTPHandler,
    HTTPRedirectHandler,
    HTTPSHandler,
    ProxyHandler,
    Request,
    build_opener,
)

from .enums import ResourceAccessPolicy
from .errors import FPDFException, FPDFResourceAccessError
from .image_datastructures import (
    ImageCache,
    ImageFilter,
    RasterImageInfo,
    VectorImageInfo,
)
from .svg import Percent, SVGLimits, SVGObject
from .util import ImageType

try:
    import PIL
    from PIL import (
        Image,
        ImageChops,
        ImageCms,
        TiffImagePlugin,
        features as PIL_features,
    )
except ImportError:
    PIL = None  # type: ignore[assignment]
    Image = None  # type: ignore[assignment]
    ImageChops = None  # type: ignore[assignment]
    ImageCms = None  # type: ignore[assignment]
    TiffImagePlugin = None  # type: ignore[assignment]
    PIL_features = None  # type: ignore[assignment]

try:
    from PIL.Image import Resampling

    RESAMPLE = Resampling.LANCZOS
except (ImportError, AttributeError):
    RESAMPLE = None  # type: ignore[assignment]

if TYPE_CHECKING:
    from PIL.Image import Image as PILImage
    from PIL.ImageCms import ImageCmsProfile
else:
    PILImage: TypeAlias = Any

try:
    import numpy
except (ImportError, RuntimeError):
    numpy = None  # type: ignore[assignment]


@dataclass
class ImageSettings:
    # Passed to zlib.compress() - In range 0-9 - Default is currently equivalent to 6:
    compression_level: int = -1
    # Applied to remote HTTP(S) image fetches. Set to None to use the Python default.
    network_timeout: float | None = 10.0
    # Maximum bytes per HTTP(S) response. None disables the size limit.
    max_download_bytes: int | None = 32 * 1024 * 1024


LOGGER = logging.getLogger(__name__)
SUPPORTED_IMAGE_FILTERS = ("AUTO", "FlateDecode", "DCTDecode", "JPXDecode", "LZWDecode")
SETTINGS = ImageSettings()


_IPV4_COMPATIBLE = ipaddress.IPv6Network("::/96")
_NAT64_WELL_KNOWN = ipaddress.IPv6Network("64:ff9b::/96")
_NAT64_LOCAL = ipaddress.IPv6Network("64:ff9b:1::/48")


def _resource_scope_for_ip(
    address: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> tuple[ResourceAccessPolicy, str]:
    if isinstance(address, ipaddress.IPv6Address):
        # Classify mapped addresses consistently across Python versions.
        mapped = address.ipv4_mapped
        if mapped is not None:
            address = mapped
        elif address in _NAT64_LOCAL:
            # RFC 8215 reserves the whole prefix for local translation.
            return ResourceAccessPolicy.REMOTE_PRIVATE, "private"
        elif address in _IPV4_COMPATIBLE or address in _NAT64_WELL_KNOWN:
            # Both /96 formats carry the IPv4 destination in the last 32 bits.
            if not ipaddress.IPv4Address(address.packed[-4:]).is_global:
                return ResourceAccessPolicy.REMOTE_PRIVATE, "private"
    if address.is_global:
        return ResourceAccessPolicy.REMOTE_PUBLIC, "public"
    return ResourceAccessPolicy.REMOTE_PRIVATE, "private"


def _resolve_hostname(
    hostname: str,
) -> tuple[ipaddress.IPv4Address | ipaddress.IPv6Address, ...]:
    try:
        addr_info = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise FPDFResourceAccessError(
            f"Could not resolve remote resource hostname: {hostname!r}"
        ) from error
    addresses: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    seen: set[str] = set()
    for addr in addr_info:
        sockaddr = addr[4]
        address_value = sockaddr[0]
        if not isinstance(address_value, str):
            continue
        address = address_value.split("%", 1)[0]
        if address in seen:
            continue
        seen.add(address)
        addresses.append(ipaddress.ip_address(address))
    if not addresses:
        raise FPDFResourceAccessError(
            f"Could not resolve any IP address for remote resource hostname: {hostname!r}"
        )
    return tuple(addresses)


def _validate_remote_url_access(
    url: str,
    resource_access_policy: ResourceAccessPolicy,
) -> tuple[ipaddress.IPv4Address | ipaddress.IPv6Address, ...]:
    parsed_url = urlsplit(url)
    if parsed_url.scheme not in ("http", "https") or not parsed_url.hostname:
        raise FPDFResourceAccessError(f"Unsupported remote resource URL: {url!r}")
    if (
        ResourceAccessPolicy.REMOTE_PUBLIC not in resource_access_policy
        and ResourceAccessPolicy.REMOTE_PRIVATE not in resource_access_policy
    ):
        raise FPDFResourceAccessError(
            f"Remote resource access is disabled by resource_access_policy: {url!r}"
        )

    addresses = _resolve_hostname(parsed_url.hostname)
    for address in addresses:
        required_policy, scope = _resource_scope_for_ip(address)
        if required_policy in resource_access_policy:
            continue
        raise FPDFResourceAccessError(
            "Remote resource access is blocked by resource_access_policy: "
            f"{url!r} resolves to {scope} address {address}"
        )
    return addresses


def _validate_resource_access(
    filename: Any,
    resource_access_policy: ResourceAccessPolicy,
) -> None:
    if not isinstance(filename, (str, Path)):
        return
    if os_name == "nt" and str(filename).replace("/", "\\").startswith("\\\\"):
        # Windows can resolve UNC and device paths through the OS file APIs.
        raise FPDFResourceAccessError(
            f"Windows UNC and device paths are unsupported: {filename!r}"
        )
    if isinstance(filename, str):
        if filename.startswith("data:"):
            return
        if filename.startswith(("http://", "https://")):
            _validate_remote_url_access(filename, resource_access_policy)
            return
    if ResourceAccessPolicy.LOCAL_FILES not in resource_access_policy:
        raise FPDFResourceAccessError(
            f"Local file access is disabled by resource_access_policy: {filename!r}"
        )


class _ResourceAccessPolicyRedirectHandler(HTTPRedirectHandler):
    def __init__(
        self,
        resource_access_policy: ResourceAccessPolicy,
        pinned_addresses_by_url: dict[
            str, tuple[ipaddress.IPv4Address | ipaddress.IPv6Address, ...]
        ],
    ) -> None:
        super().__init__()
        self.resource_access_policy = resource_access_policy
        self.pinned_addresses_by_url = pinned_addresses_by_url

    def redirect_request(
        self,
        req: Any,
        fp: Any,
        code: Any,
        msg: Any,
        headers: Any,
        newurl: str,
    ) -> Optional[Request]:
        try:
            self.pinned_addresses_by_url[newurl] = _validate_remote_url_access(
                newurl, self.resource_access_policy
            )
            return super().redirect_request(req, fp, code, msg, headers, newurl)
        finally:
            # urllib otherwise reads the entire redirect body before following it.
            # A closed HTTPResponse returns empty bytes on subsequent reads.
            if fp is not None:
                fp.close()


class _PinnedRemoteHTTPConnection(http.client.HTTPConnection):
    def __init__(
        self,
        *args: Any,
        pinned_addresses: tuple[ipaddress.IPv4Address | ipaddress.IPv6Address, ...],
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._pinned_addresses = pinned_addresses
        self._create_connection = self._create_pinned_connection

    def _create_pinned_connection(
        self,
        address: tuple[str, int],
        timeout: Any = None,
        source_address: tuple[str, int] | None = None,
    ) -> socket.socket:
        _hostname, port = address
        last_error: OSError | None = None
        for pinned_address in self._pinned_addresses:
            try:
                return socket.create_connection(
                    (str(pinned_address), port), timeout, source_address
                )
            except OSError as error:
                last_error = error
        if last_error is not None:
            raise last_error
        raise OSError("No pinned address available for remote resource")


class _PinnedRemoteHTTPSConnection(
    _PinnedRemoteHTTPConnection, http.client.HTTPSConnection
):
    pass


class _ResourceAccessPolicyHTTPHandler(HTTPHandler):
    def __init__(
        self,
        resource_access_policy: ResourceAccessPolicy,
        pinned_addresses_by_url: dict[
            str, tuple[ipaddress.IPv4Address | ipaddress.IPv6Address, ...]
        ],
    ) -> None:
        super().__init__()
        self.resource_access_policy = resource_access_policy
        self.pinned_addresses_by_url = pinned_addresses_by_url

    def http_open(self, req: Request) -> Any:
        pinned_addresses = self.pinned_addresses_by_url.pop(
            req.get_full_url(), None
        ) or _validate_remote_url_access(
            req.get_full_url(), self.resource_access_policy
        )

        def pinned_connection(*args: Any, **kwargs: Any) -> _PinnedRemoteHTTPConnection:
            return _PinnedRemoteHTTPConnection(
                *args, pinned_addresses=pinned_addresses, **kwargs
            )

        return self.do_open(pinned_connection, req)


class _ResourceAccessPolicyHTTPSHandler(HTTPSHandler):
    def __init__(
        self,
        resource_access_policy: ResourceAccessPolicy,
        pinned_addresses_by_url: dict[
            str, tuple[ipaddress.IPv4Address | ipaddress.IPv6Address, ...]
        ],
    ) -> None:
        super().__init__()
        self.resource_access_policy = resource_access_policy
        self.pinned_addresses_by_url = pinned_addresses_by_url

    def https_open(self, req: Request) -> Any:
        pinned_addresses = self.pinned_addresses_by_url.pop(
            req.get_full_url(), None
        ) or _validate_remote_url_access(
            req.get_full_url(), self.resource_access_policy
        )

        def pinned_connection(
            *args: Any, **kwargs: Any
        ) -> _PinnedRemoteHTTPSConnection:
            return _PinnedRemoteHTTPSConnection(
                *args, pinned_addresses=pinned_addresses, **kwargs
            )

        return self.do_open(pinned_connection, req)


def _build_remote_resource_opener(
    resource_access_policy: ResourceAccessPolicy,
    pinned_addresses_by_url: dict[
        str, tuple[ipaddress.IPv4Address | ipaddress.IPv6Address, ...]
    ],
) -> Any:
    return build_opener(
        # Proxying would make the validated origin address ambiguous.
        ProxyHandler({}),
        _ResourceAccessPolicyRedirectHandler(
            resource_access_policy, pinned_addresses_by_url
        ),
        _ResourceAccessPolicyHTTPHandler(
            resource_access_policy, pinned_addresses_by_url
        ),
        _ResourceAccessPolicyHTTPSHandler(
            resource_access_policy, pinned_addresses_by_url
        ),
    )


# fmt: off
TIFFBitRevTable = [
    0x00, 0x80, 0x40, 0xC0, 0x20, 0xA0, 0x60, 0xE0, 0x10, 0x90,
    0x50, 0xD0, 0x30, 0xB0, 0x70, 0xF0, 0x08, 0x88, 0x48, 0xC8,
    0x28, 0xA8, 0x68, 0xE8, 0x18, 0x98, 0x58, 0xD8, 0x38, 0xB8,
    0x78, 0xF8, 0x04, 0x84, 0x44, 0xC4, 0x24, 0xA4, 0x64, 0xE4,
    0x14, 0x94, 0x54, 0xD4, 0x34, 0xB4, 0x74, 0xF4, 0x0C, 0x8C,
    0x4C, 0xCC, 0x2C, 0xAC, 0x6C, 0xEC, 0x1C, 0x9C, 0x5C, 0xDC,
    0x3C, 0xBC, 0x7C, 0xFC, 0x02, 0x82, 0x42, 0xC2, 0x22, 0xA2,
    0x62, 0xE2, 0x12, 0x92, 0x52, 0xD2, 0x32, 0xB2, 0x72, 0xF2,
    0x0A, 0x8A, 0x4A, 0xCA, 0x2A, 0xAA, 0x6A, 0xEA, 0x1A, 0x9A,
    0x5A, 0xDA, 0x3A, 0xBA, 0x7A, 0xFA, 0x06, 0x86, 0x46, 0xC6,
    0x26, 0xA6, 0x66, 0xE6, 0x16, 0x96, 0x56, 0xD6, 0x36, 0xB6,
    0x76, 0xF6, 0x0E, 0x8E, 0x4E, 0xCE, 0x2E, 0xAE, 0x6E, 0xEE,
    0x1E, 0x9E, 0x5E, 0xDE, 0x3E, 0xBE, 0x7E, 0xFE, 0x01, 0x81,
    0x41, 0xC1, 0x21, 0xA1, 0x61, 0xE1, 0x11, 0x91, 0x51, 0xD1,
    0x31, 0xB1, 0x71, 0xF1, 0x09, 0x89, 0x49, 0xC9, 0x29, 0xA9,
    0x69, 0xE9, 0x19, 0x99, 0x59, 0xD9, 0x39, 0xB9, 0x79, 0xF9,
    0x05, 0x85, 0x45, 0xC5, 0x25, 0xA5, 0x65, 0xE5, 0x15, 0x95,
    0x55, 0xD5, 0x35, 0xB5, 0x75, 0xF5, 0x0D, 0x8D, 0x4D, 0xCD,
    0x2D, 0xAD, 0x6D, 0xED, 0x1D, 0x9D, 0x5D, 0xDD, 0x3D, 0xBD,
    0x7D, 0xFD, 0x03, 0x83, 0x43, 0xC3, 0x23, 0xA3, 0x63, 0xE3,
    0x13, 0x93, 0x53, 0xD3, 0x33, 0xB3, 0x73, 0xF3, 0x0B, 0x8B,
    0x4B, 0xCB, 0x2B, 0xAB, 0x6B, 0xEB, 0x1B, 0x9B, 0x5B, 0xDB,
    0x3B, 0xBB, 0x7B, 0xFB, 0x07, 0x87, 0x47, 0xC7, 0x27, 0xA7,
    0x67, 0xE7, 0x17, 0x97, 0x57, 0xD7, 0x37, 0xB7, 0x77, 0xF7,
    0x0F, 0x8F, 0x4F, 0xCF, 0x2F, 0xAF, 0x6F, 0xEF, 0x1F, 0x9F,
    0x5F, 0xDF, 0x3F, 0xBF, 0x7F, 0xFF,
]
# fmt: on

LZW_CLEAR_TABLE_MARKER = 256  # Special code to indicate table reset
LZW_EOD_MARKER = 257  # End-of-data marker
LZW_INITIAL_BITS_PER_CODE = 9  # Initial code bit width
LZW_MAX_BITS_PER_CODE = 12  # Maximum code bit width


def preload_image(
    image_cache: ImageCache,
    name: ImageType,
    dims: Optional[tuple[float, float]] = None,
    resource_access_policy: ResourceAccessPolicy = ResourceAccessPolicy.DEFAULT,
    svg_limits: Optional[SVGLimits] = None,
) -> "tuple[str, SVGObject | PILImage | bytes | BinaryIO | Path | None, RasterImageInfo | VectorImageInfo]":
    """
    Read an image and load it into memory.

    For raster images: following this call, the image is inserted in `image_cache.images`,
    and following calls to `fpdf.fpdf.FPDF.image()` will re-use the same cached values, without re-reading the image.

    For vector images: the data is loaded and the metadata extracted.

    Args:
        image_cache: an `ImageCache` instance, usually the `.image_cache` attribute of a `FPDF` instance.
        name: either a string representing a file path to an image, an URL to an image,
            an io.BytesIO, or a instance of `PIL.Image.Image`.
        dims (tuple[int, int]): optional dimensions as a tuple (width, height) to resize the image
            (raster only) before storing it in the PDF.

    Returns: A tuple, consisting of 3 values: the name, the image data,
        and an instance of a subclass of `ImageInfo`.
    """
    _validate_resource_access(name, resource_access_policy)
    if isinstance(name, Path):
        name = str(name)
        if not str(name).lower().endswith(".svg"):
            info = image_cache.images.get(name)
            if info is not None:
                info["usages"] = info["usages"] + 1  # type: ignore[operator]
                return name, None, info

    svg_named = False
    downloaded: Optional[BinaryIO] = None
    if isinstance(name, str):
        svg_named = name.lower().endswith(".svg")
        if name.startswith(("http://", "https://")):
            # With a query string or a fragment, the extension does not tell the format,
            # as "badge.svg?format=png" may be a PNG: the content then decides.
            url = urlsplit(name)
            if (url.query or url.fragment) and (
                svg_named or url.path.lower().endswith(".svg")
            ):
                svg_named = False
                # only raster images are cached, so they are not downloaded again
                if name not in image_cache.images:
                    downloaded = load_image(
                        name, resource_access_policy=resource_access_policy
                    )
                    svg_named = _is_svg(downloaded.read().strip())
                    downloaded.seek(0)

    # Identify and load SVG data:
    if isinstance(name, str) and (svg_named or _is_svg_data_uri(name)):
        try:
            return get_svg_info(
                name,
                downloaded
                or load_image(name, resource_access_policy=resource_access_policy),
                image_cache=image_cache,
                resource_access_policy=resource_access_policy,
                svg_limits=svg_limits,
            )
        except FPDFResourceAccessError:
            raise
        except FPDFException:
            raise
        except Exception as error:
            raise ValueError(f"Could not parse file: {name}") from error
    if (
        _is_binary_stream(name)
        and not isinstance(name, io.BytesIO)
        # a raster image already in the cache: its stream may be closed by now
        and str(name) not in image_cache.images
    ):
        svg_data = _read_svg_stream(name)
        if svg_data is not None:
            name = svg_data
    if isinstance(name, bytes) and _is_svg(name.strip()):
        return get_svg_info(
            "vector_image",
            io.BytesIO(name),
            image_cache=image_cache,
            resource_access_policy=resource_access_policy,
            svg_limits=svg_limits,
        )
    if isinstance(name, io.BytesIO) and _is_svg(name.getvalue().strip()):
        return get_svg_info(
            "vector_image",
            name,
            image_cache=image_cache,
            resource_access_policy=resource_access_policy,
            svg_limits=svg_limits,
        )

    # Load raster data.
    img: "PILImage | bytes | BinaryIO | Path | None"
    raster_name: str
    if isinstance(name, str):
        raster_name, img = name, downloaded
    elif _is_pil_image(name):
        _reject_eps_image(name)
        # Before tobytes(), that loads the image
        has_color_key = _has_color_key(name)
        bytes_ = name.tobytes()
        img_hash = hashlib.new("md5", usedforsecurity=False)  # nosec B324
        # Pillow's raw samples do not describe the shape or how to interpret them.
        img_hash.update(
            repr(
                (name.mode, name.size, name.info.get("transparency"), has_color_key)
            ).encode()
        )
        if name.palette is not None:
            img_hash.update(name.palette.mode.encode())
            img_hash.update(bytes(name.palette.palette))
        img_hash.update(bytes_)
        raster_name, img = img_hash.hexdigest(), name
    elif isinstance(name, (bytes, io.BytesIO)):
        bytes_ = name.getvalue() if isinstance(name, io.BytesIO) else name
        bytes_ = bytes_.strip()
        img_hash = hashlib.new("md5", usedforsecurity=False)  # nosec B324
        img_hash.update(bytes_)
        raster_name, img = img_hash.hexdigest(), name
    elif _is_binary_stream(name):
        raster_name, img = str(name), name
    else:
        raster_name, img = str(name), None
    info = image_cache.images.get(raster_name)
    if info is not None:
        info["usages"] = info["usages"] + 1  # type: ignore[operator]
    else:
        info = get_img_info(
            raster_name,
            img,
            image_cache.image_filter,
            dims,
            resource_access_policy=resource_access_policy,
        )
        info["i"] = len(image_cache.images) + 1
        info["usages"] = 1
        info["iccp_i"] = None
        iccp = info.get("iccp")
        if iccp is not None:
            LOGGER.debug(
                "ICC profile found for image %s - It will be inserted in the PDF document",
                raster_name,
            )
            if iccp in image_cache.icc_profiles:
                info["iccp_i"] = image_cache.icc_profiles[
                    iccp
                ]  # pyright: ignore[reportArgumentType]
            else:
                iccp_i = len(image_cache.icc_profiles)
                image_cache.icc_profiles[iccp] = iccp_i  # type: ignore[index]
                info["iccp_i"] = iccp_i
            info["iccp"] = None
        image_cache.images[raster_name] = info
    return raster_name, img, info


def _is_svg(bytes_: bytes) -> bool:
    bytes_ = bytes_.removeprefix(b"\xef\xbb\xbf").lstrip(b" \t\r\n")
    if re.match(rb"<\?xml[ \t\r\n]", bytes_):
        return True
    # comments may come before the DOCTYPE and the <svg> element
    start = 0
    while bytes_.startswith(b"<!--", start):
        end = bytes_.find(b"-->", start + 4)
        if end < 0:
            return False
        start = end + 3
        while bytes_[start : start + 1] in (b" ", b"\t", b"\r", b"\n"):
            start += 1
    root = rb"<svg[ \t\r\n/>]|<!DOCTYPE[ \t\r\n]+svg[ \t\r\n>\[]"
    return bool(re.compile(root).match(bytes_, start))


def _read_svg_stream(stream: BinaryIO) -> Optional[bytes]:
    "Content of a seekable binary stream holding SVG data, keeping its position"
    try:
        position = stream.tell()
        stream.seek(0)
        data = stream.read(1024)
        if isinstance(data, bytes):
            start = data.lstrip().removeprefix(b"\xef\xbb\xbf").lstrip()
            # the rest is only needed for what can be SVG: no raster image starts
            # with "<" or with 1 KiB of whitespace
            if not start or start.startswith(b"<"):
                data += stream.read()
        stream.seek(position)
    except (AttributeError, OSError):
        return None
    if isinstance(data, bytes) and _is_svg(data.strip()):
        return data
    return None


def _is_pil_image(obj: Any) -> TypeGuard[PILImage]:
    return Image is not None and isinstance(obj, Image.Image)


def _is_binary_stream(obj: Any) -> TypeGuard[BinaryIO]:
    return hasattr(obj, "read") and not isinstance(obj, (str, Path))


def _read_remote_image(response: http.client.HTTPResponse) -> BytesIO:
    """Bound the response before decoding, even without a Content-Length."""
    limit = SETTINGS.max_download_bytes
    if limit is None:
        return BytesIO(response.read())
    if limit < 0:
        raise ValueError("max_download_bytes must be non-negative or None")
    error = f"Remote image exceeds max_download_bytes limit ({limit} bytes)"
    # HTTPResponse parses Content-Length and ignores it for chunked responses.
    length = getattr(response, "length", None)
    if length is not None and length > limit:
        raise FPDFResourceAccessError(error)
    data = BytesIO()
    remaining = limit
    while chunk := response.read(min(64 * 1024, remaining + 1)):
        remaining -= len(chunk)
        if remaining < 0:
            raise FPDFResourceAccessError(error)
        data.write(chunk)
    if length is not None and data.tell() < length:
        raise http.client.IncompleteRead(data.getvalue(), length - data.tell())
    data.seek(0)
    return data


def load_image(
    filename: str | Path | BinaryIO,
    resource_access_policy: ResourceAccessPolicy = ResourceAccessPolicy.DEFAULT,
) -> BinaryIO:
    """
    This method is used to load external resources, such as images.
    It is automatically called when resource added to document by `fpdf.fpdf.FPDF.image()`.
    It always return a BytesIO buffer.
    """
    # if a file-like object is passed in, use it directly or copy it into a BytesIO buffer
    if isinstance(filename, (BytesIO, io.BufferedIOBase, BinaryIO)):
        return filename
    if _is_binary_stream(filename):
        # Copy other file-like objects into a BytesIO so downstream code can seek/read freely
        return BytesIO(filename.read())
    if isinstance(filename, Path):
        filename = str(filename)
    # Resource access is governed by the active resource_access_policy.
    if filename.startswith(("http://", "https://")):
        pinned_addresses_by_url = {
            filename: _validate_remote_url_access(filename, resource_access_policy)
        }
        opener = _build_remote_resource_opener(
            resource_access_policy, pinned_addresses_by_url
        )
        # disabling bandit & semgrep rules as permitted schemes are whitelisted:
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with opener.open(
            filename, timeout=SETTINGS.network_timeout
        ) as url_file:  # nosec B310
            return _read_remote_image(url_file)
    elif filename.startswith("data:"):
        return _decode_data_uri(filename)
    _validate_resource_access(filename, resource_access_policy)
    with open(filename, "rb") as local_file:
        return BytesIO(local_file.read())


def _decode_data_uri(data_uri: str) -> BytesIO:
    "Decode the data of a data: URI, in base 64 or percent-encoded (RFC 2397), into an io byte stream."
    media_type, comma, data = data_uri[len("data:") :].partition(",")
    if not comma:
        raise NotImplementedError("Unsupported data URI without a comma")
    if media_type.lower().endswith(";base64"):
        # the base 64 data can be percent-encoded too, as %3D for "=" or %2B for "+"
        return BytesIO(base64.b64decode(unquote_to_bytes(data)))
    return BytesIO(unquote_to_bytes(data))


def _is_svg_data_uri(name: str) -> bool:
    "Whether a data: URI holds an SVG image, such as data:image/svg+xml;base64,..."
    media_type = name[len("data:") :].partition(",")[0].partition(";")[0]
    return name.startswith("data:") and media_type.strip().lower() == "image/svg+xml"


@no_type_check
def is_iccp_valid(iccp: bytes, filename: str | Path, image_mode: str) -> bool:
    "Checks the validity of an ICC profile for an image in the given Pillow mode"
    try:
        profile: "ImageCmsProfile" = ImageCms.getOpenProfile(BytesIO(iccp))
    except ImageCms.PyCMSError:
        LOGGER.info("Invalid ICC Profile in file %s", filename)
        return False
    color_space = str(profile.profile.xcolor_space).strip()
    if color_space not in ("GRAY", "RGB"):
        LOGGER.info(
            "Unsupported color space %s in ICC Profile of file %s - cf. issue #711",
            color_space,
            filename,
        )
        return False
    # Pillow keeps the profile of an image that it converts to another mode:
    if image_mode == "CMYK":
        image_color_space = "CMYK"
    elif image_mode in ("1", "L", "LA"):
        image_color_space = "GRAY"
    else:
        image_color_space = "RGB"
    if color_space != image_color_space:
        LOGGER.info(
            "Ignoring the %s ICC Profile of file %s, as its image is in mode %s",
            color_space,
            filename,
            image_mode,
        )
        return False
    return True


def get_svg_info(
    filename: str,
    img: BinaryIO,
    image_cache: ImageCache,
    resource_access_policy: ResourceAccessPolicy = ResourceAccessPolicy.DEFAULT,
    svg_limits: Optional[SVGLimits] = None,
) -> tuple[str, SVGObject, VectorImageInfo]:
    img.seek(0)
    svg_data = img.read()
    svg = SVGObject(
        svg_data,
        image_cache=image_cache,
        resource_access_policy=resource_access_policy,
        svg_limits=svg_limits,
    )
    if svg.viewbox:
        _, _, w, h = svg.viewbox
    else:
        w = h = 0.0
    if svg.width:
        w = svg.width
    if svg.height:
        h = svg.height
    if svg.viewbox and (svg.width or svg.height):
        # The viewBox gives the proportions, unless width & height are both absolute
        _, _, vb_w, vb_h = svg.viewbox
        has_abs_width = svg.width and not isinstance(svg.width, Percent)
        has_abs_height = svg.height and not isinstance(svg.height, Percent)
        if vb_w and vb_h and not (has_abs_width and has_abs_height):
            if has_abs_height or not svg.width:
                w = h * (vb_w / vb_h)
            else:
                h = w * (vb_h / vb_w)
    info = VectorImageInfo(data=svg, w=w, h=h)
    return filename, svg, info


def _from_16_bit_grayscale(img: "PILImage") -> "PILImage":
    """
    Scale a 16-bit grayscale image, such as a 16-bit grayscale PNG, down to 8 bits.
    Converting it with `convert("RGBA")` instead clips every value above 255 to white.
    A tRNS color key becomes an alpha channel.
    """
    if img.mode != "I":
        img = img.convert("I")
    gray = img.point(lambda value: value * (1 / 256)).convert("L")
    key = img.info.get("transparency")
    if key is None:
        return gray
    # 0 for the key, and at least 255 (clipped to 255) for any other value
    above = img.point(lambda value: value * 255 + (-key * 255)).convert("L")
    below = img.point(lambda value: value * -255 + key * 255).convert("L")
    return Image.merge("LA", (gray, ImageChops.lighter(above, below)))


def _is_16_bit_rgb_png(img: "PILImage") -> bool:
    """
    Pillow opens 16-bit RGB PNG files in mode "RGB". The raw mode of the tile tells them
    apart, but only until the pixels are loaded: this is remembered on the image,
    so that inserting it again gives the same result.
    """
    tile = getattr(img, "tile", None)
    if tile and "16" in str(tile[0][3]):
        setattr(img, "_fpdf2_is_16_bit", True)
    return getattr(img, "_fpdf2_is_16_bit", False)


def _has_color_key(img: "PILImage") -> bool:
    """
    Whether this is a PNG image without alpha channel, but with a color key:
    a tRNS chunk that makes all the pixels of one color transparent.
    """
    # Pillow also sets "transparency" on the result of convert("RGB"), that has no format
    if img.format != "PNG" or img.mode not in ("1", "L", "RGB"):
        return False
    key: int | tuple[int, ...] | None = img.info.get("transparency")
    if key is None:
        return False
    # The key of a 16-bit RGB image cannot be compared with the 8-bit pixels of Pillow.
    # A key above 255 reveals such an image if it was already loaded.
    return (
        not _is_16_bit_rgb_png(img)
        and (key if isinstance(key, int) else max(key)) <= 255
    )


def _reject_eps_image(img: "PILImage") -> None:
    if img.format == "EPS":
        assert PIL is not None
        raise PIL.UnidentifiedImageError("EPS images are not supported")


def get_img_info(
    filename: str | BinaryIO | Path,
    img: "PILImage | bytes | BinaryIO | Path | str | None" = None,
    image_filter: ImageFilter = "AUTO",
    dims: Optional[tuple[float, float]] = None,
    resource_access_policy: ResourceAccessPolicy = ResourceAccessPolicy.DEFAULT,
) -> RasterImageInfo:
    """
    Args:
        filename: in a format that can be passed to load_image
        img: optional `bytes`, `BytesIO` or `PIL.Image.Image` instance
        image_filter (str): one of the SUPPORTED_IMAGE_FILTERS
    """
    if Image is None:
        raise EnvironmentError("Pillow not available - fpdf2 cannot insert images")

    is_pil_img = True
    keep_bytes_io_open = False
    # Flag to check whether a cmyk image is jpeg or not, if set to True the decode array
    # is inverted in output.py
    jpeg_inverted = False
    img_raw_data: Optional[BinaryIO] = None
    if not img or isinstance(img, (Path, str)):
        img_raw_data = load_image(
            filename, resource_access_policy=resource_access_policy
        )
        is_pil_img = False
    elif not _is_pil_image(img):
        keep_bytes_io_open = isinstance(img, BytesIO)
        if isinstance(img, bytes):
            img_raw_data = BytesIO(img)
        else:
            img_raw_data = img  # type: ignore[assignment]
        is_pil_img = False
    if not is_pil_img:
        assert img_raw_data is not None
        # Pillow's EPS decoder can launch Ghostscript. Preserve other registered
        # decoders and leave Pillow's global registry intact.
        Image.init()
        formats = [format_id for format_id in Image.ID if format_id != "EPS"]
        img = Image.open(img_raw_data, formats=formats)
    assert _is_pil_image(img)
    _reject_eps_image(img)
    # Pillow opens 16-bit grayscale PNG files in mode "I;16", or "I" before 10.3.0
    is_16_bit_grayscale = img.mode in ("I;16", "I;16B", "I;16L") or (
        img.mode == "I" and img.format == "PNG"
    )

    img_altered = False
    # Before resizing, so that the tRNS color key is compared with the original values
    if is_16_bit_grayscale:
        img = _from_16_bit_grayscale(img)
        img_altered = True
    elif image_filter in ("AUTO", "FlateDecode") and _has_color_key(img):
        img = img.convert("RGBA" if img.mode == "RGB" else "LA")
        img_altered = True
    if dims:
        img = img.resize(dims, resample=RESAMPLE)  # type: ignore[arg-type]
        img_altered = True

    if image_filter == "AUTO":
        # Very simple logic for now:
        if img.format == "JPEG":
            image_filter = "DCTDecode"
        elif img.mode == "1" and PIL_features.check("libtiff"):
            # The 2nd condition prevents from running in a bug sometimes,
            # cf. test_transcode_monochrome_and_libtiff_support_custom_tags()
            image_filter = "CCITTFaxDecode"
        else:
            image_filter = "FlateDecode"

    if img.mode in ("P", "PA") and image_filter != "FlateDecode":
        img = img.convert("RGBA")
    elif img.mode == "1" and image_filter in ("DCTDecode", "JPXDecode"):
        # JPEG samples have 8 bits, and Pillow cannot save a 1-bit image as JPEG 2000
        img = img.convert("L")

    if img.mode not in ("1", "L", "LA", "RGB", "RGBA", "P", "PA", "CMYK"):
        img = img.convert("RGBA")
        img_altered = True

    w, h = img.size
    info = RasterImageInfo()

    iccp = None
    if "icc_profile" in img.info:
        if is_iccp_valid(img.info["icc_profile"], filename, img.mode):
            iccp = img.info["icc_profile"]

    if img_raw_data is not None and not img_altered:
        # if we can use the original image bytes directly we do (JPEG and group4 TIFF only):
        if img.format == "JPEG" and image_filter == "DCTDecode":
            if img.mode in ("RGB", "RGBA"):
                dpn, bpc, colspace = 3, 8, "DeviceRGB"
            elif img.mode == "CMYK":
                dpn, bpc, colspace = 4, 8, "DeviceCMYK"
                jpeg_inverted = True
            elif img.mode == "L":
                dpn, bpc, colspace = 1, 8, "DeviceGray"
            else:
                raise ValueError(f"Unsupported image mode: {img.mode}")
            img_raw_data.seek(0)
            info.update(
                {
                    "data": img_raw_data.read(),
                    "w": w,
                    "h": h,
                    "cs": colspace,
                    "iccp": iccp,
                    "dpn": dpn,
                    "bpc": bpc,
                    "f": image_filter,
                    "inverted": jpeg_inverted,
                    "dp": f"/Predictor 15 /Colors {dpn} /Columns {w}",
                }
            )
            return info
        # We can directly copy the data out of a CCITT Group 4 encoded TIFF, if it
        # only contains a single strip
        if (
            img.format == "TIFF"
            and image_filter == "CCITTFaxDecode"
            and img.info["compression"] == "group4"
            and len(img.tag_v2[TiffImagePlugin.STRIPOFFSETS]) == 1  # type: ignore[attr-defined]
            and len(img.tag_v2[TiffImagePlugin.STRIPBYTECOUNTS]) == 1  # type: ignore[attr-defined]
        ):
            photo = img.tag_v2[TiffImagePlugin.PHOTOMETRIC_INTERPRETATION]  # type: ignore[attr-defined]
            inverted = False
            if photo == 0:
                inverted = True
            elif photo != 1:
                raise ValueError(
                    f"unsupported photometric interpretation for g4 tiff: {photo}"
                )
            offset, length = ccitt_payload_location_from_pil(img)
            img_raw_data.seek(offset)
            ccittrawdata: bytes | bytearray = img_raw_data.read(length)
            fillorder = img.tag_v2.get(TiffImagePlugin.FILLORDER)  # type: ignore[attr-defined]
            if fillorder is None or fillorder == 1:
                # no FillOrder or msb-to-lsb: nothing to do
                pass
            elif fillorder == 2:
                # lsb-to-msb: reverse bits of each byte
                ccittrawdata = bytearray(ccittrawdata)
                for i, n in enumerate(ccittrawdata):
                    ccittrawdata[i] = TIFFBitRevTable[n]
                ccittrawdata = bytes(ccittrawdata)
            else:
                raise ValueError(f"unsupported FillOrder: {fillorder}")
            dpn, bpc, colspace = 1, 1, "DeviceGray"
            info.update(
                {
                    "data": ccittrawdata,
                    "w": w,
                    "h": h,
                    "iccp": None,
                    "dpn": dpn,
                    "cs": colspace,
                    "bpc": bpc,
                    "f": image_filter,
                    "inverted": jpeg_inverted,
                    "dp": f"/BlackIs1 {str(not inverted).lower()} /Columns {w} /K -1 /Rows {h}",
                }
            )
            return info

    # garbage collection
    img_raw_data = None

    if img.mode == "1":
        dpn, bpc, colspace = 1, 1, "DeviceGray"
        info["data"] = _to_data(img, image_filter)
    elif img.mode == "L":
        dpn, bpc, colspace = 1, 8, "DeviceGray"
        info["data"] = _to_data(img, image_filter)
    elif img.mode == "LA":
        dpn, bpc, colspace = 1, 8, "DeviceGray"
        alpha_channel = slice(1, None, 2)
        info["data"] = _to_data(img, image_filter, remove_slice=alpha_channel)
        if _has_alpha(img) and image_filter not in (
            "DCTDecode",
            "JPXDecode",
        ):
            info["smask"] = _to_data(img, image_filter, select_slice=alpha_channel)
    elif img.mode == "P":
        dpn, bpc, colspace = 1, 8, "Indexed"
        info["data"] = _to_data(img, image_filter)
        info["pal"] = _rgb_palette(img)

        # check if the P image has transparency, from a tRNS chunk or from the
        # alpha of an RGBA palette, as Image.quantize() gives to an RGBA image
        has_transparency = img.info.get("transparency") is not None
        has_rgba_palette = img.palette is not None and img.palette.mode == "RGBA"
        if (has_transparency or has_rgba_palette) and image_filter not in (
            "DCTDecode",
            "JPXDecode",
        ):
            rgba = img.convert("RGBA")
            if has_transparency or _has_alpha(rgba):
                info["smask"] = _to_data(
                    rgba, image_filter, select_slice=slice(3, None, 4)
                )
    elif img.mode == "PA":
        dpn, bpc, colspace = 1, 8, "Indexed"
        info["pal"] = _rgb_palette(img)
        alpha_channel = slice(1, None, 2)
        info["data"] = _to_data(img, image_filter, remove_slice=alpha_channel)
        if _has_alpha(img) and image_filter not in (
            "DCTDecode",
            "JPXDecode",
        ):
            info["smask"] = _to_data(img, image_filter, select_slice=alpha_channel)
    elif img.mode == "CMYK":
        dpn, bpc, colspace = 4, 8, "DeviceCMYK"
        info["data"] = _to_data(img, image_filter)
        # Pillow inverts the values of a CMYK image when saving it as a JPEG:
        jpeg_inverted = image_filter == "DCTDecode"
    elif img.mode == "RGB":
        dpn, bpc, colspace = 3, 8, "DeviceRGB"
        info["data"] = _to_data(img, image_filter)
    else:  # RGBA image
        dpn, bpc, colspace = 3, 8, "DeviceRGB"
        alpha_channel = slice(3, None, 4)
        info["data"] = _to_data(img, image_filter, remove_slice=alpha_channel)
        if _has_alpha(img) and image_filter not in (
            "DCTDecode",
            "JPXDecode",
        ):
            info["smask"] = _to_data(img, image_filter, select_slice=alpha_channel)

    dp = f"/Predictor 15 /Colors {dpn} /Columns {w}"

    if image_filter == "CCITTFaxDecode":
        dp = f"/BlackIs1 true /Columns {w} /K -1 /Rows {h}"

    if not is_pil_img:
        if keep_bytes_io_open:
            setattr(img, "fp", None)
        else:
            img.close()

    info.update(
        {
            "w": w,
            "h": h,
            "cs": colspace,
            "iccp": iccp,
            "bpc": bpc,
            "dpn": dpn,
            "f": image_filter,
            "inverted": jpeg_inverted,
            "dp": dp,
        }
    )
    return info


class temp_attr:
    """
    temporary change the attribute of an object using a context manager
    """

    def __init__(self, obj: Any, field: str, value: Any):
        self.obj = obj
        self.field = field
        self.value = value
        self.exists = False
        self.old_value: Any = None

    def __enter__(self) -> None:
        if hasattr(self.obj, self.field):
            self.exists = True
            self.old_value = getattr(self.obj, self.field)
        setattr(self.obj, self.field, self.value)

    def __exit__(self, exctype: Any, excinst: Any, exctb: Any) -> None:
        if self.exists:
            setattr(self.obj, self.field, self.old_value)
        else:
            delattr(self.obj, self.field)


def ccitt_payload_location_from_pil(img: "PILImage") -> tuple[int, int]:
    """
    returns the byte offset and length of the CCITT payload in the original TIFF data
    """
    # assert(img.info["compression"] == "group4")

    # Read the TIFF tags to find the offset(s) of the compressed data strips.
    strip_offsets = img.tag_v2[TiffImagePlugin.STRIPOFFSETS]  # type: ignore[attr-defined]
    strip_bytes = img.tag_v2[TiffImagePlugin.STRIPBYTECOUNTS]  # type: ignore[attr-defined]

    # PIL always seems to create a single strip even for very large TIFFs when
    # it saves images, so assume we only have to read a single strip.
    # A test ~10 GPixel image was still encoded as a single strip. Just to be
    # safe check throw an error if there is more than one offset.
    if (
        len(strip_offsets) != 1  # pyright: ignore[reportUnknownArgumentType]
        or len(strip_bytes) != 1  # pyright: ignore[reportUnknownArgumentType]
    ):  # pyright: ignore[reportUnknownArgumentType]
        raise NotImplementedError(
            "Transcoding multiple strips not supported by the PDF format"
        )

    (offset,), (length,) = (  # pyright: ignore[reportUnknownVariableType]
        strip_offsets,
        strip_bytes,
    )  # pyright: ignore[reportUnknownVariableType]

    return offset, length  # pyright: ignore[reportUnknownVariableType]


def transcode_monochrome(img: "PILImage") -> bytes:
    """
    Convert the open PIL.Image imgdata to compressed CCITT Group4 data.

    """
    # Convert the image to Group 4 in memory. If libtiff is not installed and
    # Pillow is not compiled against it, .save() will raise an exception.
    newimgio = BytesIO()

    # we create a whole new PIL image or otherwise it might happen with some
    # input images, that libtiff fails an assert and the whole process is
    # killed by a SIGABRT:
    img2 = Image.frombytes(img.mode, img.size, img.tobytes())

    # Since version 8.3.0 Pillow limits strips to 64 KB. Since PDF only
    # supports single strip CCITT Group4 payloads, we have to coerce it back
    # into putting everything into a single strip. Thanks to Andrew Murray for
    # the hack.
    #
    # Since version 8.4.0 Pillow allows us to modify the strip size explicitly
    tmp_strip_size = (img.size[0] + 7) // 8 * img.size[1]
    if hasattr(TiffImagePlugin, "STRIP_SIZE"):
        # we are using Pillow 8.4.0 or later
        with temp_attr(TiffImagePlugin, "STRIP_SIZE", tmp_strip_size):
            img2.save(newimgio, format="TIFF", compression="group4")
    else:
        # only needed for Pillow 8.3.x but works for versions before that as
        # well
        pillow__getitem__ = TiffImagePlugin.ImageFileDirectory_v2.__getitem__

        def __getitem__(self: Any, tag: int) -> object:
            overrides = {
                TiffImagePlugin.ROWSPERSTRIP: img.size[1],
                TiffImagePlugin.STRIPBYTECOUNTS: [tmp_strip_size],
                TiffImagePlugin.STRIPOFFSETS: [0],
            }
            return overrides.get(tag, pillow__getitem__(self, tag))

        with temp_attr(
            TiffImagePlugin.ImageFileDirectory_v2, "__getitem__", __getitem__
        ):
            img2.save(newimgio, format="TIFF", compression="group4")

    # Open new image in memory
    newimgio.seek(0)
    newimg = Image.open(newimgio)

    offset, length = ccitt_payload_location_from_pil(newimg)

    newimgio.seek(offset)
    return newimgio.read(length)


def _to_lzwdata(
    img: "PILImage",
    remove_slice: slice | None = None,
    select_slice: slice | None = None,
) -> bytes:
    data = bytearray(img.tobytes())

    if remove_slice:
        del data[remove_slice]
    if select_slice:
        data = data[select_slice]

    if img.mode == "1":
        row_size = ceil(img.size[0] / 8)
    else:
        channels_count = len(data) // (img.size[0] * img.size[1])
        row_size = img.size[0] * channels_count

    data_with_padding = bytearray()
    for i in range(0, len(data), row_size):
        data_with_padding.extend(b"\0")
        data_with_padding.extend(data[i : i + row_size])
    data = data_with_padding
    # Start compression

    # The encoder shall begin by issuing a clear-table code:
    result_codes = [LZW_CLEAR_TABLE_MARKER]
    table, next_code, bits_per_code, max_code_value = clear_table()

    current_sequence = b""
    for byte in data:
        next_sequence = current_sequence + bytes([byte])

        if next_sequence in table:
            # Extend current sequence if already in the table
            current_sequence = next_sequence
        else:
            # Output code for the current sequence
            result_codes.append(table[current_sequence])

            # Add the new sequence to the table if there's room
            if next_code <= (1 << LZW_MAX_BITS_PER_CODE) - 1:
                table[next_sequence] = next_code
                next_code += 1
                if next_code > max_code_value and bits_per_code < LZW_MAX_BITS_PER_CODE:
                    bits_per_code += 1
                    max_code_value = (1 << bits_per_code) - 1
            else:
                # If the table is full, emit a clear-table command
                result_codes.append(LZW_CLEAR_TABLE_MARKER)
                table, next_code, bits_per_code, max_code_value = clear_table()

            # Start new sequence
            current_sequence = bytes([byte])

    # Ensure everything actually is encoded
    if current_sequence:
        result_codes.append(table[current_sequence])

    result_codes.append(LZW_EOD_MARKER)

    return pack_codes_into_bytes(result_codes)


def pack_codes_into_bytes(codes: Iterable[int]) -> bytes:
    """
    Convert the list of result codes into a continuous byte stream, with codes packed as per the code bit-width.
    The bit-width starts at 9 bits and expands as needed.

    """

    (
        _,
        next_code,
        bits_per_code,
        max_code_value,
    ) = clear_table()
    buffer = 0
    bits_in_buffer = 0
    output = bytearray()

    if numpy is not None:
        # Using numpy improves the performance significantly there
        # _cf._ https://github.com/py-pdf/fpdf2/issues/1380
        codes = numpy.array(codes, dtype=numpy.uint32)
    for code in codes:
        buffer = (buffer << bits_per_code) | code
        bits_in_buffer += bits_per_code

        while bits_in_buffer >= 8:
            bits_in_buffer -= 8
            output.append((buffer >> bits_in_buffer) & 0xFF)

        if code == LZW_CLEAR_TABLE_MARKER:
            _, next_code, bits_per_code, max_code_value = clear_table()
        elif code != LZW_EOD_MARKER:
            next_code += 1
            if next_code > max_code_value and bits_per_code < LZW_MAX_BITS_PER_CODE:
                bits_per_code += 1
                max_code_value = (1 << bits_per_code) - 1

    if bits_in_buffer > 0:
        output.append((buffer << (8 - bits_in_buffer)) & 0xFF)

    return bytes(output)


def clear_table() -> tuple[dict[bytes, int], int, int, int]:
    """
    Reset the encoding table and coding state to initial conditions.

    """

    table = {bytes([i]): i for i in range(256)}
    next_code = LZW_EOD_MARKER + 1
    bits_per_code = LZW_INITIAL_BITS_PER_CODE
    max_code_value = (1 << bits_per_code) - 1
    return table, next_code, bits_per_code, max_code_value


def _to_data(img: "PILImage", image_filter: ImageFilter, **kwargs: Any) -> bytes:
    if image_filter == "FlateDecode":
        return _to_zdata(img, **kwargs)

    if image_filter == "CCITTFaxDecode":
        return transcode_monochrome(img)

    if image_filter == "LZWDecode":
        return _to_lzwdata(img, **kwargs)

    if img.mode == "LA":
        img = img.convert("L")

    if img.mode == "RGBA":
        img = img.convert("RGB")

    if image_filter == "DCTDecode":
        compressed_bytes = BytesIO()
        img.save(compressed_bytes, format="JPEG")
        return compressed_bytes.getvalue()

    if image_filter == "JPXDecode":
        compressed_bytes = BytesIO()
        img.save(compressed_bytes, format="JPEG2000")
        return compressed_bytes.getvalue()

    raise FPDFException(f'Unsupported image filter: "{image_filter}"')


def _to_zdata(
    img: "PILImage",
    remove_slice: slice | None = None,
    select_slice: slice | None = None,
) -> bytes:
    data = bytearray(img.tobytes())
    if remove_slice:
        del data[remove_slice]
    if select_slice:
        data = data[select_slice]
    # Left-padding every row with a single zero:
    if img.mode == "1":
        row_size = ceil(img.size[0] / 8)
    else:
        channels_count = len(data) // (img.size[0] * img.size[1])
        row_size = img.size[0] * channels_count

    data_with_padding = bytearray()
    for i in range(0, len(data), row_size):
        data_with_padding.extend(b"\0")
        data_with_padding.extend(data[i : i + row_size])

    return zlib.compress(data_with_padding, level=SETTINGS.compression_level)


def _rgb_palette(img: "PILImage") -> Optional[bytes]:
    """
    Return the palette of a P or PA image as RGB triplets, as the /Indexed /DeviceRGB
    color space expects them: the palette of an image can be in another mode, such as
    the RGBA palette that `Image.quantize()` gives to an RGBA image, and it is only
    read from some files, such as TIFF files, when the image is loaded.
    """
    palette = img.getpalette()
    return bytes(palette) if palette is not None else None


def _has_alpha(img: "PILImage") -> bool:
    """
    Return True if the image has any non-opaque alpha channel values.

    For the alpha band, `getextrema()` yields the min & max values across all pixels:
    - (255, 255): every pixel is fully opaque, so we can fast-return False.
    - (x, x) where x != 255: the channel is a flat non-opaque mask, so True.
    Otherwise we need to scan for any value different from 255 (using NumPy if available).
    """
    alpha_channel = img.getchannel("A")
    lo, hi = alpha_channel.getextrema()
    if lo == 255 and hi == 255:
        return False
    if lo == hi:
        return True
    if numpy is not None:
        return (numpy.asarray(alpha_channel) != 255).any()  # type: ignore[no-any-return]
    return any(c != 255 for c in alpha_channel.tobytes())
