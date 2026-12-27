from io import BytesIO

import pytest
from pypdf import PdfReader

from fpdf import FPDF
from fpdf.enums import DocumentCompliance
from fpdf.errors import FPDFException, PDFAComplianceError


def test_default_xref_table():
    data = FPDF().output()
    assert data.startswith(b"%PDF-1.3")
    assert data[int(data.splitlines()[-2]) :].startswith(b"xref\n")
    assert b"\ntrailer\n" in data


@pytest.mark.parametrize("compress", [False, True])
def test_xref_stream_offsets(compress):
    pdf = FPDF()
    pdf.set_compression(compress)
    pdf.set_title("Cross-reference test")
    pdf.set_font("Helvetica", size=12)
    for i in range(2):
        pdf.add_page()
        pdf.text(10, 10, f"Page {i + 1}")
    data = pdf.output(xref_stream=True)
    assert data.startswith(b"%PDF-1.5")
    assert b"\nxref\n" not in data
    assert b"\ntrailer\n" not in data
    start = int(data.splitlines()[-2])
    xref_id = int(data[start:].split(maxsplit=1)[0])

    reader = PdfReader(BytesIO(data), strict=True)
    assert reader.metadata.title == "Cross-reference test"
    assert reader.get_page(1).extract_text().strip() == "Page 2"
    stream = reader.get_object(xref_id)
    assert stream["/Type"] == "/XRef"
    assert stream["/Size"] == xref_id + 1
    assert stream.get("/Filter") == ("/FlateDecode" if compress else None)
    # Check every entry, including object zero and the stream's own entry.
    entries = stream.get_data()
    widths = stream["/W"]
    stride = sum(widths)
    assert len(entries) == stream["/Size"] * stride
    assert widths[0] == 1
    assert widths[2] == 2
    assert entries[:stride] == bytes(stride - 2) + b"\xff\xff"
    for obj_id in range(1, xref_id + 1):
        entry = entries[obj_id * stride : (obj_id + 1) * stride]
        assert entry[0] == 1
        assert entry[-2:] == b"\x00\x00"
        offset = int.from_bytes(entry[1:-2], "big")
        assert data.startswith(f"{obj_id} 0 obj\n".encode(), offset)
        if obj_id == xref_id:
            assert offset == start


def test_encrypted_document_with_xref_stream():
    pdf = FPDF()
    pdf.set_encryption(owner_password="owner", user_password="reader")
    pdf.set_title("Encrypted document")
    data = pdf.output(xref_stream=True)
    reader = PdfReader(BytesIO(data), strict=True, password="reader")
    assert reader.is_encrypted
    assert reader.metadata.title == "Encrypted document"


def test_xref_stream_large_offset():
    pdf = FPDF()
    pdf.set_compression(False)
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.text(10, 10, "A" * 65536)
    data = pdf.output(xref_stream=True)
    start = int(data.splitlines()[-2])
    assert start > 65535
    assert data.startswith(b"%PDF-1.5")
    reader = PdfReader(BytesIO(data), strict=True)
    assert reader.get_page(0).extract_text().strip() == "A" * 65536


def test_xref_stream_preserves_page_objects():
    def document(xref_stream):
        pdf = FPDF()
        for _ in range(10):
            pdf.add_page()
        return pdf.output(xref_stream=xref_stream)

    table = document(False)
    stream = document(True)
    # Raising the header version alone should not add page transparency groups.
    assert b"/Group" not in stream
    assert len(stream) < len(table)


def test_xref_stream_pdfa():
    with pytest.raises(PDFAComplianceError, match="PDF/A-1"):
        FPDF(enforce_compliance=DocumentCompliance.PDFA_1B).output(xref_stream=True)
    pdf = FPDF(enforce_compliance=DocumentCompliance.PDFA_2B)
    data = pdf.output(xref_stream=True)
    assert data.startswith(b"%PDF-1.7")
    assert len(PdfReader(BytesIO(data), strict=True).pages) == 1


def test_linearized_xref_stream():
    with pytest.raises(FPDFException, match="linearize"):
        FPDF().output(linearize=True, xref_stream=True)
