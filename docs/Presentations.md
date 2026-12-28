# Presentations

**Presentation mode** can usually be enabled with the `CTRL + L` shortcut.

As of june 2021, the features described below are honored by Adobe Acrobat reader,
but ignored by Sumatra PDF reader.

## Page display duration

Pages can be associated with a "display duration"
until when the viewer application automatically advances to the next page:

```python
from fpdf import FPDF

pdf = FPDF()
pdf.set_font("Helvetica", size=120)
pdf.add_page(duration=3)
pdf.cell(text="Page 1")
pdf.page_duration = .5
pdf.add_page()
pdf.cell(text="Page 2")
pdf.add_page()
pdf.cell(text="Page 3")
pdf.output("presentation.pdf")
```

It can also be configured globally through the `page_duration` FPDF property.

## Transitions

Pages can be associated with visual transitions to use when moving
from another page to the given page during a presentation:

```python
from fpdf import FPDF
from fpdf.transitions import *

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
pdf.output("transitions.pdf")
```

It can also be configured globally through the `page_transition` FPDF property.

## Revealing content one step at a time

Use `FPDF.presentation_step()` to reveal part of a page on each forward
navigation in a presentation. Content outside the blocks stays visible.
A single step can contain several drawing operations.

```python
from fpdf import FPDF

pdf = FPDF(orientation="landscape")
pdf.add_page()
pdf.set_font("Helvetica", size=24)
pdf.text(25, 35, "Where did the time go?")

with pdf.presentation_step("Measurements"):
    pdf.set_font_size(18)
    pdf.text(25, 65, "Database queries: 320 ms")
    pdf.text(25, 80, "Rendering: 80 ms")

with pdf.presentation_step("Conclusion"):
    pdf.text(25, 115, "Queries took 80% of the total time.")

pdf.output("steps.pdf")
```

In a viewer that supports PDF sub-page navigation, enter presentation mode.
Moving forward reveals the measurements and then the conclusion.
Moving back hides them in reverse order. Returning from the following page
shows the complete slide. The optional label names the layer in the viewer.

Viewer support varies. The PDF shows all steps by default, including in print
and in readers that ignore sub-page navigation. Use separate pages if the
audience must see the steps in order on every device.

Each step must fit on one page. Steps cannot be nested. Links and annotations
added to the current page inside a step share that step's optional content
group so they stay hidden until the step is revealed. This feature uses PDF 1.5
and is unavailable when enforcing PDF/A compliance.
