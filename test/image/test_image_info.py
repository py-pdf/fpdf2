import json
import struct
import zlib
from io import BytesIO
from pathlib import Path

import pytest
from PIL import EpsImagePlugin, Image, ImageCms, UnidentifiedImageError, features
from pypdf import PdfReader

import fpdf

HERE = Path(__file__).resolve().parent


def break_down_filename(image):
    """
    filename:                               g04i2c08.png
                                            || ||||
    test feature (in this case gamma) ------+| ||||
    parameter of test (here gamma-value) ----+ ||||
    interlaced or non-interlaced --------------+|||
    color-type (numerical) ---------------------+||
    color-type (descriptive) --------------------+|
    bit-depth ------------------------------------|
    """
    return {
        "test_feature": image[0].lower(),
        "parameter_ot": image[1:3].lower(),
        "noninterlace": image[3].lower() != "i",
        "colortype_nm": int(image[4], 10),
        "colortype_ds": image[5].lower(),
        "n_bits_depth": int(image[6:8], 10),
    }


@pytest.mark.parametrize("source", ["path", "bytes", "stream", "pillow"])
def test_reject_eps_images(source, tmp_path, monkeypatch):
    image_path = tmp_path / "image.png"
    Image.new("RGB", (1, 1), "white").save(image_path, format="EPS")

    def unexpected_load(*_args, **_kwargs):
        pytest.fail("Pillow attempted to load EPS")

    monkeypatch.setattr(EpsImagePlugin.EpsImageFile, "load", unexpected_load)
    pdf = fpdf.FPDF()
    pdf.add_page()
    if source == "pillow":
        with Image.open(image_path) as image:
            with pytest.raises(UnidentifiedImageError):
                pdf.image(image)
        return

    image = {
        "path": image_path,
        "bytes": image_path.read_bytes(),
        "stream": BytesIO(image_path.read_bytes()),
    }[source]
    with pytest.raises(UnidentifiedImageError):
        pdf.image(image)


def test_pillow_cache_distinguishes_dimensions():
    pdf = fpdf.FPDF()
    pdf.add_page()
    wide = Image.new("RGB", (8, 4))
    tall = Image.new("RGB", (4, 8))
    assert wide.tobytes() == tall.tobytes()

    assert pdf.image(wide, w=20).rendered_height == 10
    assert pdf.image(tall, w=20).rendered_height == 40
    pdf.image(wide.copy(), w=20)
    assert len(pdf.image_cache.images) == 2


def test_pillow_cache_distinguishes_modes():
    pdf = fpdf.FPDF()
    pdf.add_page()
    assert pdf.image(Image.new("CMYK", (4, 4)))["cs"] == "DeviceCMYK"
    assert pdf.image(Image.new("RGBA", (4, 4)))["cs"] == "DeviceRGB"


def test_pillow_cache_distinguishes_palettes_and_transparency():
    pdf = fpdf.FPDF()
    pdf.add_page()
    image = Image.new("P", (4, 4))
    image.putpalette(bytes([255, 0, 0]))
    red = pdf.image(image)
    image.putpalette(bytes([0, 0, 255]))
    blue = pdf.image(image)
    assert red["pal"] != blue["pal"]

    image.info["transparency"] = 0
    assert "smask" in pdf.image(image)
    assert "smask" not in blue


def test_get_img_info():
    short_keys = {"f", "h", "bpc", "w", "cs", "trns", "dp", "pal"}
    expected = json.loads((HERE / "image_info.json").read_text(encoding="utf8"))

    # Before Pillow 13.1 the 4-bit transparency key stayed at 15 while
    # the corresponding white pixels were scaled to 255, so no mask was emitted.
    with Image.open(HERE / "png_test_suite" / "tbbn0g04.png") as img:
        if img.info["transparency"] == 15:
            del expected["tbbn0g04.png"]["smask"]

    for path in sorted((HERE / "png_test_suite").glob("*.png")):
        if not path.stem.startswith("x"):
            blob = BytesIO(path.read_bytes())
            info = fpdf.image_parsing.get_img_info(blob)
            short_info = {}
            for k, v in info.items():
                if k == "smask":
                    short_info["smask"] = zlib.decompress(v)
                elif k in short_keys:
                    short_info[k] = v.decode("latin-1") if isinstance(v, bytes) else v

            if "smask" in expected[path.name]:
                expected[path.name]["smask"] = zlib.decompress(
                    expected[path.name]["smask"].encode("latin-1")
                )
            assert short_info == expected[path.name]


def test_get_img_info_data_rgba():
    blob = BytesIO((HERE / "png_test_suite" / "basi6a08.png").read_bytes())
    info = fpdf.image_parsing.get_img_info(blob)
    assert zlib.decompress(info["data"]) == zlib.decompress(
        b"x\x9c\xb5\xd5[\x15@P\x18D\xe198\x97\x164\xa1\tMhB\x13\x9a\xd0d"
        b"\xfc%\xf6Z\xdf<\xef\xc7\x91\xd5P\xf2\xd8P\xf2\xdcP\xf2\xdaP\xf2^Q\xf2YQ"
        b"\xf2]Q\xf2[Q\xb2\x0bJ\x9f\x0bJ\x8f\x0bJ\x973J\x873J\x9b3J\x8b3J\x93\x07"
        b"\x94\x06\xb3b#J\xbdgT\x04VT\x04vT\x04N\x94:\xdf\xa8\x08\xbc\xa8\x08\x18"
        b"\xa5\xf4\x19\xa5\xf4\x18\xa5t\x19\xa5t\x18\xa58\x04V\x1c\x02+\x0e\x01\xf5\x03\xbe\xde\n\xdb"
    )


def test_get_img_info_data_palette():
    blob = BytesIO((HERE / "png_test_suite" / "basi3p02.png").read_bytes())
    info = fpdf.image_parsing.get_img_info(blob)
    assert zlib.decompress(info["data"]) == zlib.decompress(
        b"x\x9cc`\x06\x02F `\x02\x02\x06 @\xe7c\x08\xd0@\x01\x9d\xac\xc1\xab\x00\x97."
        b"\x18\x9f\x1e\n\xf0\xb9\x1e\xc4\xa7\x87\x82\x81\x8e\x87\xd1\xf40\xa8\xd2\x03\x00d\xd4\x06\x01"
    )


def test_get_img_info_data_gray():
    blob = BytesIO((HERE / "png_test_suite" / "basi0g08.png").read_bytes())
    info = fpdf.image_parsing.get_img_info(blob)
    assert zlib.decompress(info["data"]) == zlib.decompress(
        b"x\x9cc``dbfaec\xe7\xe0\xe4\xe2\xe6\xe1\xe5\xe3\x17\x10\x14\x12\x16\x11\x15"
        b"\x13\x97\x90\x94\x92\x96\x91\x95\x93gPPTRVQUS\xd7\xd0\xd4\xd2\xd6\xd1\xd5"
        b"\xd370426153\xb7\xb0\xb4\xb2\xb6\xb1\xb5\xb3gpptrvqus\xf7\xf0\xf4\xf2\xf6"
        b"\xf1\xf5\xf3\x0f\x08\x0c\n\x0e\t\r\x0b\x8f\x88\x8c\x8a\x8e\x89\x8d\x8b"
        b"gHHLJNIMK\xcf\xc8\xcc\xca\xce\xc9\xcd\xcb/(,*.)-+\xaf\xa8\xac\xaa\xae\xa9"
        b"\xad\xabghhljnimk\xef\xe8\xec\xea\xee\xe9\xed\xeb\x9f0q\xd2\xe4)S\xa7M"
        b"\x9f1s\xd6\xec9s\xe7\xcdgX\xb0p\xd1\xe2%K\x97-_\xb1r\xd5\xea5k\xd7\xad\xdf"
        b"\xb0q\xd3\xe6-[\xb7m\xdf\xb1s\xd7\xee={\xf7\xedg8p\xf0\xd0\xe1#G\x8f\x1d?q"
        b"\xf2\xd4\xe93g\xcf\x9d\xbfp\xf1\xd2\xe5+W\xaf]\xbfq\xf3\xd6\xed;w\xef"
        b"\xddgx\xf0\xf0\xd1\xe3'O\x9f=\x7f\xf1\xf2\xd5\xeb7o\xdf\xbd\xff\xf0\xf1"
        b"\xd3\xe7/_\xbf}\xff\xf1\xf3\xd7\xef?\x7f\xff\xfdg\xf8\xf7\xf7\xcf\xef_?"
        b"\x7f|\xff\xf6\xf5\xcb\xe7O\x1f?\xbc\x7f\xf7\xf6\xcd\xebW/_<\x7f\xf6\xf4"
        b"\xc9\xe3G\x0f\x1f\xdcg\xb8w\xf7\xce\xed[7o\\\xbfv\xf5\xca\xe5K\x17/\x9c?w"
        b"\xf6\xcc\xe9S'O\x1c?v\xf4\xc8\xe1C\x07\x0f\xecg\xd8\xb7w\xcf\xee];wl\xdf"
        b"\xb6u\xcb\xe6M\x1b7\xac_\xb7v\xcd\xeaU+W,_\xb6t\xc9\xe2E\x0b\x17\xccg"
        b"\x987w\xce\xecY3gL\x9f6u\xca\xe4I\x13'\xf4\xf7\xf5\xf6twuv\xb4\xb7\xb5"
        b"\xb64756\xd43\xd4\xd5\xd6TWUV\x94\x97\x95\x96\x14\x17\x15\x16\xe4\xe7\xe5"
        b"\xe6dgef\xa4\xa7\xa5\xa6$'%&\xc43\xc4\xc5\xc6DGEF\x84\x87\x85\x86\x04\x07"
        b"\x05\x06\xf8\xfb\xf9\xfax{yz\xb8\xbb\xb9\xba8;9:\xd83\xd8\xd9\xdaX[YZ\x98"
        b"\x9b\x99\x9a\x18\x1b\x19\x1a\xe8\xeb\xe9\xeahkij\xa8\xab\xa9\xaa(+)*\xc83"
        b"\xc8\xc9\xcaHKIJ\x88\x8b\x89\x8a\x08\x0b\t\n\xf0\xf3\xf1\xf2psqr\xb0\xb3"
        b"\xb1\xb2031202\xe0O\r\n\x8a\x0c\xf8S\x83\x83#\x03\xfe\xd4\x90\x90\xc8"
        b"\x80?5442\xe0O\r\x0b\x162\xe0O\r\x07\x0e2\xe0O\r\x0f\x1e2\xe0O\r\xff\xfe2"
        b"\xe0O\r\xf7\xee2\xe0O\r\xfb\xf62\xe0O\r\xf3\xe62\xe0O\ru\xb5\x0c\xf8SC\\,"
        b"\x03\xfe\xd4`g\xcb\x80?5\xc8\xc92\xe0O\rL\xcc\x00\x17\xb3\xfc\x18"
    )


def test_get_img_info_16_bit_grayscale():
    # Converted to RGBA, every value above 255 used to be clipped to white
    path = HERE / "png_test_suite" / "basn0g16.png"
    info = fpdf.image_parsing.get_img_info(BytesIO(path.read_bytes()))
    assert info["cs"] == "DeviceGray"
    with Image.open(path) as img:
        high_bytes = img.tobytes("raw", "I;16B")[::2]
    data = zlib.decompress(info["data"])
    # Each row starts with its PNG filter type
    pixels = b"".join(data[i + 1 : i + 33] for i in range(0, len(data), 33))
    assert sum(a != b for a, b in zip(pixels, high_bytes)) == 0


def test_get_img_info_16_bit_grayscale_with_trns():
    # Only the pixels with the tRNS value are transparent
    path = HERE / "png_test_suite" / "tbwn0g16.png"
    info = fpdf.image_parsing.get_img_info(BytesIO(path.read_bytes()))
    with Image.open(path) as img:
        key = img.info["transparency"]
        values = img.tobytes("raw", "I;16B")
    transparent = [
        int.from_bytes(values[i : i + 2], "big") == key
        for i in range(0, len(values), 2)
    ]
    smask = zlib.decompress(info["smask"])
    alpha = b"".join(smask[i + 1 : i + 33] for i in range(0, len(smask), 33))
    assert sum((a == 0) != t for a, t in zip(alpha, transparent)) == 0
    assert 0 < sum(transparent) < len(transparent)


def test_get_img_info_16_bit_grayscale_with_trns_and_dims():
    # The tRNS color key is applied before resizing, so resampled values don't hide it
    path = HERE / "png_test_suite" / "tbwn0g16.png"

    def alpha(info, width):
        smask = zlib.decompress(info["smask"])
        return b"".join(
            smask[i + 1 : i + 1 + width] for i in range(0, len(smask), width + 1)
        )

    full = fpdf.image_parsing.get_img_info(BytesIO(path.read_bytes()))
    resized = fpdf.image_parsing.get_img_info(BytesIO(path.read_bytes()), dims=(16, 16))
    expected = (
        Image.frombytes("L", (32, 32), alpha(full, 32))
        .resize((16, 16), resample=fpdf.image_parsing.RESAMPLE)
        .tobytes()
    )
    assert alpha(resized, 16) == expected


@pytest.mark.parametrize(
    "mode, pixels, key, alpha",
    [
        ("RGB", [(255, 0, 0), (0, 255, 0), (0, 255, 1)], (0, 255, 0), [255, 0, 255]),
        ("L", [0, 5, 255], 5, [255, 0, 255]),
        ("1", [0, 255, 0], 0, [0, 255, 0]),
    ],
)
def test_get_img_info_png_with_color_key(mode, pixels, key, alpha):
    img = Image.new(mode, (3, 1))
    img.putdata(pixels)
    png = BytesIO()
    img.save(png, format="PNG", transparency=key)
    info = fpdf.image_parsing.get_img_info(BytesIO(png.getvalue()))
    # Each row starts with its PNG filter type
    assert list(zlib.decompress(info["smask"])[1:]) == alpha
    # JPEG has no transparency:
    info = fpdf.image_parsing.get_img_info(BytesIO(png.getvalue()), None, "DCTDecode")
    assert "smask" not in info


def test_get_img_info_16_bit_rgb_with_color_key():
    # Pillow only keeps the high byte of the pixels: they cannot be compared with the key
    path = HERE / "png_test_suite" / "tbgn2c16.png"
    info = fpdf.image_parsing.get_img_info(BytesIO(path.read_bytes()))
    assert "smask" not in info


def _png_16_bit_rgb(pixels, key):
    def chunk(name, data):
        crc = zlib.crc32(name + data)
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", crc)

    row = b"\0" + b"".join(struct.pack(">3H", *pixel) for pixel in pixels)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", len(pixels), 1, 16, 2, 0, 0, 0))
        + chunk(b"tRNS", struct.pack(">3H", *key))
        + chunk(b"IDAT", zlib.compress(row))
        + chunk(b"IEND", b"")
    )


def test_get_img_info_16_bit_rgb_with_dark_color_key():
    # Pillow reads both pixels as black, but only the first one is transparent
    png = _png_16_bit_rgb([(0, 0, 0), (1, 1, 1)], key=(0, 0, 0))
    info = fpdf.image_parsing.get_img_info(BytesIO(png))
    assert "smask" not in info
    # Pillow forgets the bit depth when the image is loaded, here by the first insertion:
    img = Image.open(BytesIO(png))
    pdf = fpdf.FPDF()
    pdf.add_page()
    assert "smask" not in pdf.image(img)
    assert "smask" not in pdf.image(img)
    assert len(pdf.image_cache.images) == 1
    # An 8-bit image with the same pixels in Pillow is another image:
    png_8_bit = BytesIO()
    Image.new("RGB", (2, 1)).save(png_8_bit, format="PNG", transparency=(0, 0, 0))
    assert "smask" in pdf.image(Image.open(png_8_bit))


@pytest.mark.parametrize("png_first", (True, False))
def test_image_cache_png_with_color_key_and_flattened_copy(png_first):
    png = BytesIO()
    img = Image.new("RGB", (2, 1), "lime")
    img.putpixel((0, 0), (255, 0, 0))
    img.save(png, format="PNG", transparency=(0, 255, 0))
    img = Image.open(png)
    flattened = img.convert("RGB")
    assert flattened.info["transparency"] == img.info["transparency"]
    pdf = fpdf.FPDF()
    pdf.add_page()
    for image in (img, flattened) if png_first else (flattened, img):
        assert ("smask" in pdf.image(image)) is (image is img)


def test_get_img_info_image_flattened_to_rgb():
    # Pillow keeps the transparent color in the info of the RGB image
    img = Image.new("P", (2, 1))
    img.putpalette(bytes([255, 0, 0, 0, 255, 0]))
    img.info["transparency"] = 0
    img = img.convert("RGB")
    assert img.info["transparency"] == (255, 0, 0)
    assert "smask" not in fpdf.image_parsing.get_img_info("in-memory", img)


def test_get_img_info_32_bit_integer_image():
    # Only 16-bit grayscale images are scaled down: other "I" images keep their values
    img = Image.new("I", (3, 1))
    img.putdata([0, 128, 255])
    info = fpdf.image_parsing.get_img_info("in-memory", img)
    assert zlib.decompress(info["data"]) == bytes(
        [0, 0, 0, 0, 128, 128, 128, 255, 255, 255]
    )


def test_get_img_info_palette_rgba():
    # Image.quantize() gives an RGBA palette to the P image of an RGBA image,
    # whose 4 bytes per color were read as RGB triplets, shifting the colors:
    rgba = Image.new("RGBA", (2, 1), (255, 0, 0, 255))
    rgba.putpixel((1, 0), (0, 0, 255, 128))
    img = rgba.quantize(colors=2)
    assert img.mode == "P" and img.palette.mode == "RGBA"
    info = fpdf.image_parsing.get_img_info("rgba_palette", img)
    assert info["cs"] == "Indexed"
    assert len(info["pal"]) % 3 == 0
    indexes = list(img.tobytes())
    colors = [tuple(info["pal"][3 * i : 3 * i + 3]) for i in indexes]
    assert colors == [(255, 0, 0), (0, 0, 255)]
    # the alpha of the palette is kept as a soft mask:
    assert zlib.decompress(info["smask"]) == b"\x00\xff\x80"


def test_get_img_info_palette_rgba_opaque():
    img = Image.new("RGBA", (2, 1), (0, 255, 0, 255)).quantize(colors=2)
    assert img.palette.mode == "RGBA"
    info = fpdf.image_parsing.get_img_info("rgba_palette_opaque", img)
    assert tuple(info["pal"][:3]) == (0, 255, 0)
    assert "smask" not in info


def test_get_img_info_tiff_pa():
    # The palette of a TIFF file is only read when its image is loaded:
    img = Image.new("PA", (2, 1))
    img.putpalette([255, 0, 0, 0, 0, 255])
    img.putpixel((1, 0), (1, 255))
    blob = BytesIO()
    img.save(blob, format="TIFF")
    info = fpdf.image_parsing.get_img_info(BytesIO(blob.getvalue()))
    assert isinstance(info["pal"], bytes)
    assert info["pal"][:6] == bytes([255, 0, 0, 0, 0, 255])
    pdf = fpdf.FPDF()
    pdf.add_page()
    pdf.image(blob.getvalue())
    pdf.output()


def test_get_img_info_pa_with_putpalette():
    img = Image.new("PA", (2, 1))
    img.putpalette([255, 0, 0, 0, 0, 255])
    info = fpdf.image_parsing.get_img_info("pa_putpalette", img)
    assert info["pal"][:6] == bytes([255, 0, 0, 0, 0, 255])


def read_back_1_bit_image(image_filter):
    """
    Embed a 1-bit image in a PDF, check that a reader finds the same pixels in it,
    and return the image info
    """
    # A width that is not a multiple of 8, so that the rows are padded:
    img = Image.new("1", (21, 16), 1)
    img.paste(0, (3, 2, 12, 9))
    pdf = fpdf.FPDF()
    pdf.set_image_filter(image_filter)
    pdf.add_page()
    info = pdf.image(img)
    actual = PdfReader(BytesIO(pdf.output())).get_page(0).images[0].image
    assert actual.size == img.size
    # JPEG is lossy, so its gray levels are compared with a threshold:
    assert actual.convert("1", dither=Image.Dither.NONE).tobytes() == img.tobytes()
    return info


@pytest.mark.parametrize("image_filter", ["AUTO", "FlateDecode", "LZWDecode"])
def test_1_bit_image_lossless_filters(image_filter):
    # The decode parameters of CCITTFaxDecode used to be written for all the filters
    info = read_back_1_bit_image(image_filter)
    assert info["bpc"] == 1


def test_1_bit_image_without_libtiff(monkeypatch):
    # CCITTFaxDecode needs libtiff: without it, AUTO is FlateDecode
    monkeypatch.setattr(features, "check", lambda feature: feature != "libtiff")
    info = read_back_1_bit_image("AUTO")
    assert info["f"] == "FlateDecode"
    assert info["bpc"] == 1


@pytest.mark.parametrize(
    "image_filter",
    [
        "DCTDecode",
        pytest.param(
            "JPXDecode",
            marks=pytest.mark.skipif(
                not features.check("jpg_2000"), reason="Pillow has no JPEG 2000 support"
            ),
        ),
    ],
)
def test_1_bit_image_jpeg_filters(image_filter):
    # JPEG samples have 8 bits, and Pillow cannot save a 1-bit image as JPEG 2000
    info = read_back_1_bit_image(image_filter)
    assert info["bpc"] == 8


@pytest.mark.parametrize(
    "mode, color_space",
    [("1", "/DeviceGray"), ("L", "/DeviceGray"), ("LA", "/DeviceGray")]
    + [("CMYK", "/DeviceCMYK"), ("RGB", "/ICCBased"), ("RGBA", "/ICCBased")],
)
def test_rgb_icc_profile_only_used_for_rgb_images(mode, color_space):
    # Pillow keeps the ICC profile of an image that it converts to another mode
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
    img = Image.new("RGB", (8, 8), (200, 60, 30))
    img.info["icc_profile"] = srgb.tobytes()
    converted = img.convert(mode)
    assert "icc_profile" in converted.info
    pdf = fpdf.FPDF()
    pdf.add_page()
    # Both images have the same profile, that is written once in the document:
    pdf.image(converted)
    pdf.image(img)
    page = PdfReader(BytesIO(pdf.output())).get_page(0)
    actual = [
        obj.get_object()["/ColorSpace"]
        for obj in page["/Resources"]["/XObject"].values()
    ]
    assert (actual[0][0] if color_space == "/ICCBased" else actual[0]) == color_space
    assert actual[-1][0] == "/ICCBased"
    assert actual[-1][1].get_object()["/N"] == 3


@pytest.mark.parametrize("image_filter", ["AUTO", "FlateDecode", "DCTDecode"])
@pytest.mark.parametrize(
    "source, dims",
    [("pillow", None), ("TIFF", None), ("JPEG", None), ("JPEG", (16, 16))],
)
def test_cmyk_image_keeps_its_colors(source, dims, image_filter):
    # Pillow inverts the values of a CMYK image when saving it as a JPEG
    img = Image.new("CMYK", (32, 32), (0, 255, 255, 0))
    if source == "pillow":
        image = img
    else:
        image = BytesIO()
        img.save(image, format=source)
    pdf = fpdf.FPDF()
    pdf.set_image_filter(image_filter)
    pdf.add_page()
    pdf.image(image, w=32, h=32, dims=dims)
    page = PdfReader(BytesIO(pdf.output())).get_page(0)
    pixel = page.images[0].image.convert("CMYK").getpixel((8, 8))
    # JPEG is lossy, so allow for a small difference:
    assert pixel == pytest.approx((0, 255, 255, 0), abs=5)


@pytest.mark.parametrize("image_filter", ["FlateDecode", "LZWDecode"])
@pytest.mark.parametrize("mode", ["RGBA", "LA", "PA", "P"])
def test_lossless_filters_keep_transparency(mode, image_filter):
    # LZWDecode used to drop the alpha channel, so these images were drawn opaque
    img = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
    img.paste((255, 0, 0, 0), (0, 0, 2, 4))
    if mode == "P":
        img = img.quantize()
    elif mode == "PA":
        alpha = img.getchannel("A")
        img = img.convert("RGB").convert("P").convert("PA")
        img.putalpha(alpha)
    else:
        img = img.convert(mode)
    assert img.mode == mode
    pdf = fpdf.FPDF()
    pdf.set_image_filter(image_filter)
    pdf.add_page()
    pdf.image(img, w=4, h=4)
    page = PdfReader(BytesIO(pdf.output())).get_page(0)
    actual = page["/Resources"]["/XObject"]["/I1"]
    assert actual["/Filter"] == f"/{image_filter}"
    assert actual["/SMask"]["/Filter"] == f"/{image_filter}"
    assert actual["/SMask"].get_data() == bytes([0, 0, 255, 255] * 4)
