import base64
import binascii
import http.client
import socket
import ssl
import urllib.error
from glob import glob
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import quote_from_bytes
from urllib.request import HTTPRedirectHandler, Request

import pytest

import fpdf
from fpdf.image_datastructures import ImageCache

from test.conftest import assert_pdf_equal, ensure_rss_memory_below, time_execution

HERE = Path(__file__).resolve().parent
PNG_BYTES = (HERE / "png_images/c636287a4d7cb1a36362f7f236564cef.png").read_bytes()
SIMPLE_SVG_WITH_REMOTE_IMAGE = b"""
<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">
  <image href="https://public.example/image.png" x="0" y="0" width="10" height="10"/>
</svg>
"""


class MockResponse(BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class MockOpener:
    def __init__(
        self,
        data: bytes,
        redirect_handler=None,
        redirect_to: str | None = None,
    ) -> None:
        self.data = data
        self.redirect_handler = redirect_handler
        self.redirect_to = redirect_to
        self.last_timeout = None

    def open(self, url: str, timeout=None):
        self.last_timeout = timeout
        if self.redirect_to:
            assert self.redirect_handler is not None
            self.redirect_handler.redirect_request(
                Request(url), None, 302, "Found", {}, self.redirect_to
            )
        return MockResponse(self.data)


def _mock_addrinfo_for(*addresses: str):
    addrinfo = []
    for address in addresses:
        family = socket.AF_INET6 if ":" in address else socket.AF_INET
        sockaddr = (address, 0, 0, 0) if family == socket.AF_INET6 else (address, 0)
        addrinfo.append((family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", sockaddr))
    return addrinfo


def _redirect_handler_from(handlers):
    return next(
        handler for handler in handlers if isinstance(handler, HTTPRedirectHandler)
    )


def test_load_text_file():
    file = HERE / "__init__.py"
    contents = '"""This package contains image tests"""\n'
    bc = contents.encode()

    resource = fpdf.image_parsing.load_image(str(file)).getvalue()
    # loaded a text file in binary mode, may contain DOS style line endings.
    resource = resource.replace(b"\r\n", b"\n")
    assert bytes(resource) == bc


def test_load_base64_data(tmp_path):
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.image(
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABAAAAAQBAMAAADt3eJSAAAAMFBMVEU0OkArMjhobHEoPUPFEBIuO0L+AAC2FBZ2JyuNICOfGx7xAwT"
        "jCAlCNTvVDA1aLzQ3COjMAAAAVUlEQVQI12NgwAaCDSA0888GCItjn0szWGBJTVoGSCjWs8TleQCQYV95evdxkFT8Kpe0PLDi5WfKd4LUsN5zS1sKFolt8bwAZrCa"
        "GqNYJAgFDEpQAAAzmxafI4vZWwAAAABJRU5ErkJggg=="
    )
    assert_pdf_equal(pdf, HERE / "load_base64_data.pdf", tmp_path)


@pytest.mark.parametrize(
    "data_uri",
    [
        # the placeholder that WordPress puts in the src of lazy-loaded images
        (
            "data:image/svg+xml,%3Csvg%20xmlns='http://www.w3.org/2000/svg'"
            "%20viewBox='0%200%20640%20480'%3E%3C/svg%3E"
        ),
        (
            "data:image/svg+xml;base64,"
            "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA2NDAgNDgwIi8+"
        ),
        # base 64 data with percent escapes, as %2B for "+" and %3D for "="
        (
            "data:image/svg+xml;base64,"
            "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA2NDAgNDgwIi8%2B"
        ),
        (
            "data:image/svg+xml;base64,"
            "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA2NDAgNDgwIiAvPg%3D%3D"
        ),
        (
            "data:image/svg+xml;charset=utf-8,"
            "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 640 480'/>"
        ),
    ],
)
def test_load_svg_data_uri(data_uri):
    pdf = fpdf.FPDF()
    pdf.add_page()
    info = pdf.image(data_uri, w=64)
    assert (info.rendered_width, info.rendered_height) == pytest.approx((64, 48))


def test_load_percent_encoded_data():
    # a data: URI without ;base64 is percent-encoded (RFC 2397)
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQBAMAAADt3eJSAAAAMFBMVEU0OkArMjhobHEoPUPFEBIuO0L+AAC2FBZ2JyuNICOfGx7xAwT"
        "jCAlCNTvVDA1aLzQ3COjMAAAAVUlEQVQI12NgwAaCDSA0888GCItjn0szWGBJTVoGSCjWs8TleQCQYV95evdxkFT8Kpe0PLDi5WfKd4LUsN5zS1sKFolt8bwAZrCa"
        "GqNYJAgFDEpQAAAzmxafI4vZWwAAAABJRU5ErkJggg=="
    )
    pdf = fpdf.FPDF()
    pdf.add_page()
    info = pdf.image("data:image/png," + quote_from_bytes(png), w=20)
    assert (info.rendered_width, info.rendered_height) == pytest.approx((20, 20))


def test_load_invalid_base64_data():
    pdf = fpdf.FPDF()
    pdf.add_page()
    with pytest.raises(binascii.Error):
        pdf.image("data:image/png;base64,GARBAGE")


# ensure memory usage does not get too high - this value depends on Python version:
@ensure_rss_memory_below(mib=6)
def test_share_images_cache(tmp_path):
    image_cache = None

    def build_pdf_with_big_images():
        nonlocal image_cache
        pdf = fpdf.FPDF()
        if image_cache is None:
            image_cache = pdf.image_cache
        else:
            pdf.image_cache = image_cache
        pdf.add_page()
        for img_path in glob(f"{HERE}/png_images/*.png"):
            pdf.image(img_path, h=pdf.eph)
        with (tmp_path / "out.pdf").open("wb") as pdf_file:
            pdf.output(pdf_file)
        # Reset the "usages" count:
        image_cache.reset_usages()

    with time_execution() as duration:
        build_pdf_with_big_images()
    first_time_duration = duration.seconds

    with time_execution() as duration:
        build_pdf_with_big_images()
    assert duration.seconds < first_time_duration / 2


def test_load_image_blocks_local_files_by_policy():
    file = HERE / "__init__.py"
    with pytest.raises(fpdf.FPDFResourceAccessError):
        fpdf.image_parsing.load_image(
            str(file), resource_access_policy=fpdf.ResourceAccessPolicy.NONE
        )


@pytest.fixture
def windows_file_access(monkeypatch):
    monkeypatch.setattr(fpdf.image_parsing, "os_name", "nt")

    def unexpected_open(*_args, **_kwargs):
        pytest.fail("The resource policy must reject the path before opening it")

    monkeypatch.setattr(fpdf.image_parsing, "open", unexpected_open, raising=False)


@pytest.mark.parametrize(
    "path",
    [
        r"\\example.invalid\share\image.png",
        "//example.invalid/share/image.png",
        r"\\?\UNC\example.invalid\share\image.png",
        Path("//example.invalid/share/image.png"),
    ],
)
@pytest.mark.parametrize(
    "policy", [fpdf.ResourceAccessPolicy.DEFAULT, fpdf.ResourceAccessPolicy.ALL]
)
@pytest.mark.usefixtures("windows_file_access")
def test_reject_windows_network_image_paths(path, policy):
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.resource_access_policy = policy
    with pytest.raises(
        fpdf.FPDFResourceAccessError, match="Windows UNC and device paths"
    ):
        pdf.image(path)
    with pytest.raises(
        fpdf.FPDFResourceAccessError, match="Windows UNC and device paths"
    ):
        fpdf.image_parsing.load_image(path, resource_access_policy=policy)


@pytest.mark.usefixtures("windows_file_access")
def test_reject_windows_network_html_image():
    pdf = fpdf.FPDF()
    pdf.add_page()
    with pytest.raises(
        fpdf.FPDFResourceAccessError, match="Windows UNC and device paths"
    ):
        pdf.write_html('<img src="//example.invalid/share/image.png">')


@pytest.mark.usefixtures("windows_file_access")
def test_reject_windows_network_svg_image():
    pdf = fpdf.FPDF()
    pdf.add_page()
    svg = b"""
    <svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" viewBox="0 0 10 10">
      <image href="//example.invalid/share/image.png" width="10" height="10"/>
    </svg>
    """
    with pytest.raises(
        fpdf.FPDFResourceAccessError, match="Windows UNC and device paths"
    ):
        pdf.image(svg)


@pytest.mark.parametrize(
    "address",
    [
        "93.184.216.34",
        "2606:4700:4700::1111",
        "::ffff:93.184.216.34",
        "64:ff9b::93.184.216.34",
    ],
)
def test_load_image_allows_public_remote_by_default(address):
    opener = MockOpener(PNG_BYTES)
    with (
        patch(
            "fpdf.image_parsing.socket.getaddrinfo",
            return_value=_mock_addrinfo_for(address),
        ),
        patch(
            "fpdf.image_parsing.build_opener",
            side_effect=lambda *handlers: setattr(
                opener, "redirect_handler", _redirect_handler_from(handlers)
            )
            or opener,
        ),
    ):
        resource = fpdf.image_parsing.load_image("https://public.example/image.png")
    assert resource.getvalue() == PNG_BYTES
    assert opener.last_timeout == fpdf.image_parsing.SETTINGS.network_timeout


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "::1",
        "::ffff:100.64.0.1",
        "::ffff:192.168.1.1",
        "::127.0.0.1",
        "64:ff9b::169.254.1.1",
        "64:ff9b:1::93.184.216.34",
    ],
)
@pytest.mark.parametrize("other_addresses", [(), ("93.184.216.34",)])
def test_load_image_blocks_private_remote_by_default(address, other_addresses):
    with (
        patch(
            "fpdf.image_parsing.socket.getaddrinfo",
            return_value=_mock_addrinfo_for(*other_addresses, address),
        ),
        patch("fpdf.image_parsing.socket.create_connection") as connect,
        pytest.raises(fpdf.FPDFResourceAccessError, match="private address"),
    ):
        fpdf.image_parsing.load_image("http://private.example/image.png")
    connect.assert_not_called()


def test_load_image_blocks_private_redirect_by_default():
    def fake_getaddrinfo(host, *_args, **_kwargs):
        if host == "public.example":
            return _mock_addrinfo_for("93.184.216.34")
        if host == "private.example":
            return _mock_addrinfo_for("127.0.0.1")
        raise AssertionError(f"Unexpected hostname: {host}")

    with patch("fpdf.image_parsing.socket.getaddrinfo", side_effect=fake_getaddrinfo):
        with patch(
            "fpdf.image_parsing.build_opener",
            side_effect=lambda *handlers: MockOpener(
                PNG_BYTES,
                redirect_handler=_redirect_handler_from(handlers),
                redirect_to="http://private.example/image.png",
            ),
        ):
            with pytest.raises(fpdf.FPDFResourceAccessError):
                fpdf.image_parsing.load_image("https://public.example/image.png")


def test_load_image_ignores_dns_rebinding_after_validation():
    resolution_count = {"count": 0}
    create_connection_calls = []

    def fake_getaddrinfo(host, *_args, **_kwargs):
        assert host == "attacker.example"
        resolution_count["count"] += 1
        if resolution_count["count"] == 1:
            return _mock_addrinfo_for("93.184.216.34")
        return _mock_addrinfo_for("127.0.0.1")

    def fake_create_connection(address, *_args, **_kwargs):
        create_connection_calls.append(address)
        raise OSError("stop before network")

    with (
        patch("fpdf.image_parsing.socket.getaddrinfo", side_effect=fake_getaddrinfo),
        patch(
            "fpdf.image_parsing.socket.create_connection",
            side_effect=fake_create_connection,
        ),
    ):
        with pytest.raises(urllib.error.URLError):
            fpdf.image_parsing.load_image(
                "http://attacker.example/image.png",
                resource_access_policy=fpdf.ResourceAccessPolicy.REMOTE_PUBLIC,
            )

    assert resolution_count["count"] == 1
    assert create_connection_calls == [("93.184.216.34", 80)]


def test_load_image_pins_validated_address_for_connection():
    create_connection_calls = []

    def fake_create_connection(address, *_args, **_kwargs):
        create_connection_calls.append(address)
        raise OSError("stop before network")

    with (
        patch(
            "fpdf.image_parsing.socket.getaddrinfo",
            return_value=_mock_addrinfo_for("93.184.216.34"),
        ),
        patch(
            "fpdf.image_parsing.socket.create_connection",
            side_effect=fake_create_connection,
        ),
    ):
        with pytest.raises(urllib.error.URLError):
            fpdf.image_parsing.load_image(
                "http://public.example/image.png",
                resource_access_policy=fpdf.ResourceAccessPolicy.REMOTE_PUBLIC,
            )

    assert create_connection_calls == [("93.184.216.34", 80)]


def test_load_image_https_pinning_preserves_sni_hostname():
    create_connection_calls = []
    server_hostnames = []

    class FakeSocket:
        @staticmethod
        def setsockopt(*_args, **_kwargs):
            return None

        @staticmethod
        def close():
            return None

    def fake_create_connection(address, *_args, **_kwargs):
        create_connection_calls.append(address)
        return FakeSocket()

    def fake_wrap_socket(_self, _sock, *_args, server_hostname=None, **_kwargs):
        server_hostnames.append(server_hostname)
        raise OSError("stop before network")

    with (
        patch(
            "fpdf.image_parsing.socket.getaddrinfo",
            return_value=_mock_addrinfo_for("93.184.216.34"),
        ),
        patch(
            "fpdf.image_parsing.socket.create_connection",
            side_effect=fake_create_connection,
        ),
        patch.object(ssl.SSLContext, "wrap_socket", fake_wrap_socket),
    ):
        with pytest.raises(urllib.error.URLError):
            fpdf.image_parsing.load_image(
                "https://public.example/image.png",
                resource_access_policy=fpdf.ResourceAccessPolicy.REMOTE_PUBLIC,
            )

    assert create_connection_calls == [("93.184.216.34", 443)]
    assert server_hostnames == ["public.example"]


def test_svg_preload_preserves_resource_access_error_for_blocked_redirect():
    def fake_getaddrinfo(host, *_args, **_kwargs):
        if host == "public.example":
            return _mock_addrinfo_for("93.184.216.34")
        if host == "private.example":
            return _mock_addrinfo_for("127.0.0.1")
        raise AssertionError(f"Unexpected hostname: {host}")

    with (
        patch("fpdf.image_parsing.socket.getaddrinfo", side_effect=fake_getaddrinfo),
        patch(
            "fpdf.image_parsing.build_opener",
            side_effect=lambda *handlers: MockOpener(
                b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>',
                redirect_handler=_redirect_handler_from(handlers),
                redirect_to="http://private.example/image.svg",
            ),
        ),
    ):
        with pytest.raises(fpdf.FPDFResourceAccessError):
            fpdf.image_parsing.preload_image(
                ImageCache(), "https://public.example/image.svg"
            )


@pytest.mark.parametrize(
    "address, policy",
    [
        ("127.0.0.1", fpdf.ResourceAccessPolicy.ALL),
        ("64:ff9b::192.168.1.1", fpdf.ResourceAccessPolicy.REMOTE_PRIVATE),
    ],
)
def test_image_per_call_policy_override_allows_private_remote(address, policy):
    pdf = fpdf.FPDF()
    pdf.resource_access_policy = fpdf.ResourceAccessPolicy.NONE
    pdf.add_page()
    with (
        patch(
            "fpdf.image_parsing.socket.getaddrinfo",
            return_value=_mock_addrinfo_for(address),
        ),
        patch(
            "fpdf.image_parsing.build_opener",
            side_effect=lambda *handlers: MockOpener(
                PNG_BYTES, redirect_handler=_redirect_handler_from(handlers)
            ),
        ),
    ):
        pdf.image(
            "http://private.example/image.png",
            x=10,
            y=10,
            w=10,
            resource_access_policy=policy,
        )


def test_svg_image_per_call_policy_override_applies_to_nested_resources(tmp_path):
    svg_path = tmp_path / "nested.svg"
    svg_path.write_text(
        """
        <svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">
        <image href="http://private.example/image.png" x="0" y="0" width="10" height="10"/>
        </svg>""",
        encoding="utf-8",
    )

    pdf = fpdf.FPDF()
    pdf.resource_access_policy = fpdf.ResourceAccessPolicy.NONE
    pdf.add_page()
    with (
        patch(
            "fpdf.image_parsing.socket.getaddrinfo",
            return_value=_mock_addrinfo_for("127.0.0.1"),
        ),
        patch(
            "fpdf.image_parsing.build_opener",
            side_effect=lambda *handlers: MockOpener(
                PNG_BYTES, redirect_handler=_redirect_handler_from(handlers)
            ),
        ),
    ):
        pdf.image(
            svg_path,
            w=10,
            resource_access_policy=fpdf.ResourceAccessPolicy.ALL,
        )


def test_svg_object_draw_to_page_uses_document_resource_access_policy():
    svg = fpdf.svg.SVGObject(SIMPLE_SVG_WITH_REMOTE_IMAGE)
    pdf = fpdf.FPDF()
    pdf.resource_access_policy = fpdf.ResourceAccessPolicy.NONE
    pdf.add_page()

    with (
        patch(
            "fpdf.image_parsing.socket.getaddrinfo",
            return_value=_mock_addrinfo_for("93.184.216.34"),
        ),
        patch(
            "fpdf.image_parsing.build_opener",
            side_effect=lambda *handlers: MockOpener(
                PNG_BYTES, redirect_handler=_redirect_handler_from(handlers)
            ),
        ),
    ):
        with pytest.raises(fpdf.FPDFResourceAccessError):
            svg.draw_to_page(pdf)

    assert svg.resource_access_policy == fpdf.ResourceAccessPolicy.DEFAULT


def test_write_html_uses_document_resource_access_policy():
    img_path = HERE / "png_images/c636287a4d7cb1a36362f7f236564cef.png"
    pdf = fpdf.FPDF()
    pdf.resource_access_policy = fpdf.ResourceAccessPolicy.NONE
    pdf.add_page()
    with pytest.raises(fpdf.FPDFResourceAccessError):
        pdf.write_html(f'<img src="{img_path}" width="10" height="10">')


def test_template_image_uses_document_resource_access_policy():
    img_path = HERE / "png_images/c636287a4d7cb1a36362f7f236564cef.png"
    pdf = fpdf.FPDF()
    pdf.resource_access_policy = fpdf.ResourceAccessPolicy.NONE
    pdf.add_page()
    template = fpdf.FlexTemplate(
        pdf,
        elements=[
            {
                "name": "img",
                "type": "I",
                "x1": 10,
                "y1": 10,
                "x2": 20,
                "y2": 20,
                "text": str(img_path),
            }
        ],
    )
    with pytest.raises(fpdf.FPDFResourceAccessError):
        template.render()


def test_text_columns_downscale_reload_uses_document_resource_access_policy():
    def fake_getaddrinfo(host, *_args, **_kwargs):
        if host == "public.example":
            return _mock_addrinfo_for("93.184.216.34")
        if host == "private.example":
            return _mock_addrinfo_for("127.0.0.1")
        raise AssertionError(f"Unexpected hostname: {host}")

    open_count = {"count": 0}

    class RedirectOnSecondOpen:
        def __init__(self, *handlers) -> None:
            self.redirect_handler = _redirect_handler_from(handlers)

        def open(self, url: str, timeout=None):  # pylint: disable=unused-argument
            open_count["count"] += 1
            if open_count["count"] == 2:
                self.redirect_handler.redirect_request(
                    Request(url),
                    None,
                    302,
                    "Found",
                    {},
                    "http://private.example/image.png",
                )
            return MockResponse(PNG_BYTES)

    pdf = fpdf.FPDF()
    pdf.resource_access_policy = fpdf.ResourceAccessPolicy.REMOTE_PUBLIC
    pdf.oversized_images = "downscale"
    pdf.add_page()

    with (
        patch("fpdf.image_parsing.socket.getaddrinfo", side_effect=fake_getaddrinfo),
        patch(
            "fpdf.image_parsing.build_opener",
            side_effect=RedirectOnSecondOpen,
        ),
    ):
        with pytest.raises(fpdf.FPDFResourceAccessError):
            with pdf.text_columns() as cols:
                cols.image("https://public.example/image.png", width=1, height=1)


@pytest.mark.parametrize("limit", [None, 5, 4, 3, 0])
def test_remote_download_limit(monkeypatch, limit):
    monkeypatch.setattr(fpdf.image_parsing.SETTINGS, "max_download_bytes", limit)
    response = MockResponse(b"abcd")
    with (
        patch("socket.getaddrinfo", return_value=_mock_addrinfo_for("93.184.216.34")),
        patch("fpdf.image_parsing.build_opener") as opener,
    ):
        opener.return_value.open.return_value = response
        url = "https://public.example/image.png"
        if limit is None or limit >= 4:
            assert fpdf.image_parsing.load_image(url).read() == b"abcd"
        else:
            with pytest.raises(
                fpdf.FPDFResourceAccessError, match="max_download_bytes"
            ):
                fpdf.image_parsing.load_image(url)
            assert response.tell() == limit + 1
    assert fpdf.image_parsing.load_image(BytesIO(b"abcd")).read() == b"abcd"


@pytest.mark.parametrize("length, expected_read", [(None, 5), (2, 5), (10, 0)])
def test_remote_download_short_reads(monkeypatch, length, expected_read):
    class ShortReads(MockResponse):
        def read(self, size=-1):
            assert 0 < size <= 5
            return super().read(min(size, 2))

    monkeypatch.setattr(fpdf.image_parsing.SETTINGS, "max_download_bytes", 4)
    response = ShortReads(b"abcdefghij")
    response.length = length
    with (
        patch("socket.getaddrinfo", return_value=_mock_addrinfo_for("93.184.216.34")),
        patch("fpdf.image_parsing.build_opener") as opener,
        pytest.raises(fpdf.FPDFResourceAccessError, match="max_download_bytes"),
    ):
        opener.return_value.open.return_value = response
        fpdf.image_parsing.load_image("https://public.example/image.png")
    assert response.tell() == expected_read


@pytest.mark.parametrize("size", [3, 4])
def test_download_limit_after_redirect(monkeypatch, size):
    monkeypatch.setattr(fpdf.image_parsing.SETTINGS, "max_download_bytes", size)
    redirect = Mock()
    body = BytesIO(
        b"HTTP/1.1 302 Found\r\nLocation: /final.png\r\nContent-Length: 6\r\n\r\nunused"
    )
    redirect.makefile.return_value = body
    final = Mock()
    final.makefile.return_value = BytesIO(
        b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n4\r\nabcd\r\n0\r\n\r\n"
    )
    with (
        patch("socket.getaddrinfo", return_value=_mock_addrinfo_for("93.184.216.34")),
        patch("socket.create_connection", side_effect=[redirect, final]),
        patch.object(body, "read", side_effect=AssertionError("read redirect body")),
    ):
        url = "http://public.example/image.png"
        if size == 4:
            assert fpdf.image_parsing.load_image(url).read() == b"abcd"
        else:
            with pytest.raises(
                fpdf.FPDFResourceAccessError, match="max_download_bytes"
            ):
                fpdf.image_parsing.load_image(url)
    assert body.closed


def test_download_preserves_incomplete_read():
    response = Mock()
    response.makefile.return_value = BytesIO(
        b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nabc"
    )
    with (
        patch("socket.getaddrinfo", return_value=_mock_addrinfo_for("93.184.216.34")),
        patch("socket.create_connection", return_value=response),
        pytest.raises(http.client.IncompleteRead),
    ):
        fpdf.image_parsing.load_image("http://public.example/image.png")
