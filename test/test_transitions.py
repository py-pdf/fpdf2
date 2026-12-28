import re
import runpy
from pathlib import Path

from fpdf import FPDF
from fpdf.transitions import (
    SplitTransition,
    BlindsTransition,
    BoxTransition,
    WipeTransition,
    DissolveTransition,
    GlitterTransition,
    FlyTransition,
    PushTransition,
    CoverTransition,
    UncoverTransition,
    FadeTransition,
    Transition,
)
from test.conftest import assert_pdf_equal
import pytest

HERE = Path(__file__).resolve().parent
PRESENTATIONS_DOC = HERE.parent / "docs" / "Presentations.md"


def test_presentation_documentation_examples(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    examples = re.findall(
        r"```python\n(.*?)```", PRESENTATIONS_DOC.read_text(), flags=re.DOTALL
    )
    assert len(examples) == 2
    for index, example in enumerate(examples):
        example_path = tmp_path / f"presentation_example_{index}.py"
        example_path.write_text(example)
        runpy.run_path(example_path, run_name="__main__")


def test_transitions(tmp_path):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=120)
    pdf.add_page()
    pdf.text(x=40, y=150, text="Page 0")
    pdf.add_page(transition=SplitTransition("V", "O"))
    pdf.text(x=40, y=150, text="Page 1")
    pdf.add_page(transition=BlindsTransition("H"))
    pdf.text(x=40, y=150, text="Page 2")
    pdf.add_page(transition=BoxTransition("I"))
    pdf.text(x=40, y=150, text="Page 3")
    pdf.add_page(transition=WipeTransition(90))
    pdf.text(x=40, y=150, text="Page 4")
    pdf.add_page(transition=DissolveTransition())
    pdf.text(x=40, y=150, text="Page 5")
    pdf.add_page(transition=GlitterTransition(315))
    pdf.text(x=40, y=150, text="Page 6")
    pdf.add_page(transition=FlyTransition("H"))
    pdf.text(x=40, y=150, text="Page 7")
    pdf.add_page(transition=PushTransition(270))
    pdf.text(x=40, y=150, text="Page 8")
    pdf.add_page(transition=CoverTransition(270))
    pdf.text(x=40, y=150, text="Page 9")
    pdf.add_page(transition=UncoverTransition(270))
    pdf.text(x=40, y=150, text="Page 10")
    pdf.add_page(transition=FadeTransition())
    pdf.text(x=40, y=150, text="Page 11")
    assert_pdf_equal(pdf, HERE / "transitions.pdf", tmp_path)


@pytest.mark.parametrize(
    "transition, expected",
    [
        (SplitTransition("V", "O"), "<</Type /Trans /S /Split /Dm /V /M /O>>"),
        (BlindsTransition("H"), "<</Type /Trans /S /Blinds /Dm /H>>"),
        (BoxTransition("I"), "<</Type /Trans /S /Box /M /I>>"),
        (WipeTransition(90), "<</Type /Trans /S /Wipe /Di 90>>"),
        (DissolveTransition(), "<</Type /Trans /S /Dissolve>>"),
        (GlitterTransition(315), "<</Type /Trans /S /Glitter /Di 315>>"),
        (FlyTransition("H"), "<</Type /Trans /S /Fly /Di 0>>"),
        (FlyTransition("V"), "<</Type /Trans /S /Fly /Di 270>>"),
        (FlyTransition("H", 270), "<</Type /Trans /S /Fly /Di 270>>"),
        (FlyTransition("V", 0), "<</Type /Trans /S /Fly /Di 0>>"),
        (PushTransition(270), "<</Type /Trans /S /Push /Di 270>>"),
        (CoverTransition(0), "<</Type /Trans /S /Cover /Di 0>>"),
        (UncoverTransition(270), "<</Type /Trans /S /Uncover /Di 270>>"),
        (FadeTransition(), "<</Type /Trans /S /Fade>>"),
    ],
)
def test_transition_serialize(transition, expected):
    "The entries are those of table 162 of ISO 32000-1:2008 (Transition dictionary)"
    assert transition.serialize() == expected


def test_transition_angle_normalization():
    # pylint: disable=unidiomatic-typecheck
    for transition in (WipeTransition(False), WipeTransition(0.0)):
        assert type(transition.direction) is int
        assert transition.direction == 0
        assert transition.serialize() == "<</Type /Trans /S /Wipe /Di 0>>"

    fly_default = FlyTransition("H")
    assert fly_default.direction is None
    assert fly_default.serialize() == "<</Type /Trans /S /Fly /Di 0>>"

    fly_explicit = FlyTransition("V", False)
    assert type(fly_explicit.direction) is int
    assert fly_explicit.direction == 0
    assert fly_explicit.serialize() == "<</Type /Trans /S /Fly /Di 0>>"


def test_transition_errors():
    pdf = FPDF()
    pdf.set_font("Helvetica", size=120)
    with pytest.raises(NotImplementedError):
        Transition().serialize()

    with pytest.raises(ValueError):
        pdf.add_page(transition=SplitTransition("A", "B"))

    with pytest.raises(ValueError):
        pdf.add_page(transition=SplitTransition("H", "B"))

    with pytest.raises(ValueError):
        pdf.add_page(transition=BlindsTransition("A"))

    with pytest.raises(ValueError):
        pdf.add_page(transition=BoxTransition("A"))

    with pytest.raises(ValueError):
        pdf.add_page(transition=WipeTransition(-1))

    with pytest.raises(ValueError):
        pdf.add_page(transition=GlitterTransition(-1))

    with pytest.raises(ValueError):
        pdf.add_page(transition=FlyTransition("A", -1))

    with pytest.raises(ValueError):
        pdf.add_page(transition=FlyTransition("V", -1))

    with pytest.raises(ValueError):
        pdf.add_page(transition=PushTransition(-1))

    with pytest.raises(ValueError):
        pdf.add_page(transition=CoverTransition(-1))

    with pytest.raises(ValueError):
        pdf.add_page(transition=UncoverTransition(-1))


@pytest.mark.parametrize(
    "build_transition, expected_message",
    [
        (
            lambda: SplitTransition("A", "I"),
            "Unsupported dimension 'A', must be H(horizontal) or V(ertical)",
        ),
        (
            lambda: SplitTransition("H", "B"),
            "Unsupported direction 'B', must be I(nward) or O(utward)",
        ),
        (
            lambda: BlindsTransition("A"),
            "Unsupported dimension 'A', must be H(horizontal) or V(ertical)",
        ),
        (
            lambda: BoxTransition("A"),
            "Unsupported direction 'A', must be I(nward) or O(utward)",
        ),
        (
            lambda: WipeTransition(-1),
            "Unsupported direction '-1', must 0, 90, 180 or 270",
        ),
        (
            lambda: GlitterTransition(-1),
            "Unsupported direction '-1', must 0, 270 or 315",
        ),
        (
            lambda: FlyTransition("A"),
            "Unsupported dimension 'A', must be H(horizontal) or V(ertical)",
        ),
        (
            lambda: FlyTransition("V", -1),
            "Unsupported direction '-1', must 0, 270 or None",
        ),
        (lambda: PushTransition(-1), "Unsupported direction '-1', must 0 or 270"),
        (lambda: CoverTransition(-1), "Unsupported direction '-1', must 0 or 270"),
        (lambda: UncoverTransition(-1), "Unsupported direction '-1', must 0 or 270"),
    ],
)
def test_transition_error_messages(build_transition, expected_message):
    with pytest.raises(ValueError) as error:
        build_transition()
    assert str(error.value) == expected_message
