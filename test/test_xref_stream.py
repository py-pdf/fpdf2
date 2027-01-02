from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from fpdf import FPDF
from fpdf.enums import EncryptionMethod
from fpdf.errors import FPDFException, PDFAComplianceError
from fpdf.output import OutputProducer
from test.conftest import EPOCH, check_signature

SIGNING_DIR = Path(__file__).resolve().parent / "signing"


def document_with_text(compress=True):
    pdf = FPDF()
    pdf.set_creation_date(EPOCH)
    pdf.set_producer("fpdf2")
    pdf.set_compression(compress)
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.cell(text="Hello, world!")
    return pdf


def read_xref_stream(data):
    reader = PdfReader(BytesIO(data), strict=True)
    startxref = int(data.rsplit(b"\nstartxref\n", 1)[1].splitlines()[0])
    obj_id, generation, marker = data[startxref:].split(b"\n", 1)[0].split()
    assert (generation, marker) == (b"0", b"obj")
    stream = reader.get_object(int(obj_id))
    assert stream["/Type"] == "/XRef"
    assert stream["/Size"] == int(obj_id) + 1
    return reader, stream, startxref


@pytest.mark.parametrize("compress", [True, False])
def test_xref_stream_offsets(compress):
    pdf = document_with_text(compress)
    data = pdf.output(xref_stream=True)
    reader, stream, startxref = read_xref_stream(data)

    assert data.startswith(b"%PDF-1.5\n")
    assert pdf.pdf_version == "1.3"
    assert len(reader.pages) == 1
    assert reader.get_page(0).extract_text() == "Hello, world!"
    assert "/Group" not in reader.pages[0]
    assert stream.get("/Filter") == ("/FlateDecode" if compress else None)
    assert {"/Root", "/Info", "/ID"}.issubset(stream.keys())

    offset_width = (startxref.bit_length() + 7) // 8
    assert stream["/W"] == [1, offset_width, 2]
    entry_size = 1 + offset_width + 2
    entries = stream.get_data()
    assert len(entries) == stream["/Size"] * entry_size
    assert entries[:entry_size] == bytes(1 + offset_width) + b"\xff\xff"
    for obj_id in range(1, stream["/Size"]):
        entry = entries[obj_id * entry_size : (obj_id + 1) * entry_size]
        assert entry[0] == 1
        assert entry[-2:] == b"\x00\x00"
        offset = int.from_bytes(entry[1:-2], "big")
        assert data.startswith(f"{obj_id} 0 obj\n".encode("ascii"), offset)
    assert offset == startxref


def test_classic_xref_is_default():
    data = document_with_text(compress=False).output()
    assert b"\nxref\n" in data
    assert b"/Type /XRef" not in data
    assert data == document_with_text(compress=False).output(xref_stream=False)


def test_xref_stream_wide_offsets():
    pdf = document_with_text()
    for _ in range(300):
        pdf.add_page()
        pdf.cell(text="Hello, world!")
    reader, stream, startxref = read_xref_stream(pdf.output(xref_stream=True))
    assert 65535 < startxref < 16777216
    assert stream["/W"] == [1, 3, 2]
    assert len(reader.pages) == 301
    assert reader.get_page(300).extract_text() == "Hello, world!"


@pytest.mark.parametrize("method", list(EncryptionMethod))
def test_xref_stream_encryption(method):
    pdf = document_with_text()
    pdf.set_title("Encrypted PDF")
    pdf.set_encryption("owner", "reader", encryption_method=method)
    reader = PdfReader(BytesIO(pdf.output(xref_stream=True)), strict=True)
    assert reader.is_encrypted
    assert reader.decrypt("reader")
    assert reader.metadata.title == "Encrypted PDF"
    assert reader.get_page(0).extract_text() == "Hello, world!"


def test_xref_stream_signature():
    pdf = document_with_text()
    pdf.sign_pkcs12(SIGNING_DIR / "signing-certificate.p12", password=b"fpdf2")
    reader, _, _ = read_xref_stream(pdf.output(xref_stream=True))
    assert reader.get_page(0).extract_text() == "Hello, world!"
    check_signature(pdf, (SIGNING_DIR / "signing-certificate.crt",))


def test_xref_stream_rejects_pdfa1():
    pdf = FPDF(enforce_compliance="PDF/A-1B")
    with pytest.raises(PDFAComplianceError, match="PDF/A-1"):
        pdf.output(xref_stream=True)
    assert pdf.pages_count == 0
    assert b"\nxref\n" in pdf.output()


@pytest.mark.parametrize(
    ("compliance", "header"),
    [("PDF/A-2B", b"%PDF-1.7"), ("PDF/A-3B", b"%PDF-1.7"), ("PDF/A-4", b"%PDF-2.0")],
)
def test_xref_stream_pdfa(compliance, header):
    pdf = FPDF(enforce_compliance=compliance)
    data = pdf.output(xref_stream=True)
    reader, stream, _ = read_xref_stream(data)
    assert data.startswith(header + b"\n")
    assert "/Info" not in stream
    assert len(reader.pages) == 1


def test_xref_stream_rejects_linearization():
    pdf = FPDF()
    with pytest.raises(FPDFException, match="linearize=True"):
        pdf.output(xref_stream=True, linearize=True)
    assert pdf.pages_count == 0


def test_xref_stream_rejects_custom_producer():
    class CustomProducer(OutputProducer):
        pass

    pdf = FPDF()
    with pytest.raises(FPDFException, match="custom output_producer_class"):
        pdf.output(xref_stream=True, output_producer_class=CustomProducer)
    assert pdf.pages_count == 0
