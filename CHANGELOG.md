Changelog
---------

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](http://keepachangelog.com/)
and this project adheres to [Semantic Versioning](http://semver.org/),
and [PEP 440](https://www.python.org/dev/peps/pep-0440/).

## Displaying deprecation warnings
`DeprecationWarning` messages are not displayed by Python by default.

Hence, every time you use a newer version of `fpdf2`, we strongly encourage you to execute your scripts
with the `-Wd` option (_cf._ [documentation](https://docs.python.org/3/using/cmdline.html#cmdoption-W))
in order to get warned about deprecated features used in your code.

This can also be enabled programmatically with `warnings.simplefilter('default', DeprecationWarning)`.

## [2.9.2] - Not yet released
### Added
* [`FPDF.output(xref_stream=True)`](https://py-pdf.github.io/fpdf2/CrossReferenceStream.html) writes the cross-reference table and the trailer as a stream, compressed by default, which can make documents with many objects smaller - _cf._ [issue #804](https://github.com/py-pdf/fpdf2/issues/804)
* `FPDF.write_html()` supports several styles and links in the text of a `<table>` cell, as in `<td><b>Total</b> (see <a href="...">details</a>)</td>`, where it raised `NotImplementedError: Unsupported nested HTML tags inside <td> element`. The text after a `<br>` in a cell can also have another style than the text before it - _cf._ [issue #845](https://github.com/py-pdf/fpdf2/issues/845)
* Hindi translations of the multi-column and table examples in the [tutorial](https://py-pdf.github.io/fpdf2/Tutorial-hi.html) - _cf._ [issue #267](https://github.com/py-pdf/fpdf2/issues/267)
* SVG: raster `<image>` elements support `preserveAspectRatio="xMidYMid slice"` and the other `slice` alignments to fill the viewport and crop the excess - _cf._ [issue #537](https://github.com/py-pdf/fpdf2/issues/537)
* `FPDF.add_font()` accepts CSS wildcard `unicode_range` values such as `"U+4??"` (U+400 to U+4FF), as used in `@font-face` rules, instead of raising `ValueError`
### Fixed
* `FPDF.write_html()` now limits oversized `rowspan` values to the remaining rows in the same HTML row group, preventing header cells from extending into the table body and raising `FPDFException` ([#2529](https://github.com/py-pdf/fpdf2/issues/2529)). - @thanks to @hedigrrr1
* SVG and HTML lengths that overflow during parsing or unit conversion are now treated as invalid instead of writing infinite coordinates to the PDF ([#2528](https://github.com/py-pdf/fpdf2/issues/2528)).
* `FPDF.image()` now converts the size of an SVG inserted without `w`/`h` from points to document units: e.g. an SVG with `width="50mm"` in a `unit="mm"` document is now 50 mm wide instead of 142 mm - _cf._ [issue #2463](https://github.com/py-pdf/fpdf2/issues/2463)
* the default `gutter` of `FPDF.text_columns()` is now 10 mm in every document unit: it was 10 user units, so several columns failed with `FPDFException: Not enough horizontal space to render a single character` in a document in inches or centimeters. In a document in points, the default gap between columns grows from 10 pt to 28.35 pt: pass `gutter=10` to keep it
* `FPDF.set_char_spacing()` and `FPDF.set_stretching()` called in `header()` no longer apply to the content of the page, like the font and colors set there
* The [FastAPI example](https://py-pdf.github.io/fpdf2/UsageInWebAPI.html#fastapi) now uses the posted data in the PDF instead of always printing `hello world`.
* `FPDF.write_html()`: the whole text of a `<table>` cell now has the style it has outside tables: `<strong>`, `<em>`, `<u>`, `<s>`, `<sup>`, `<sub>`, `<font color="...">` and the style of links were ignored there - _cf._ [issue #1013](https://github.com/py-pdf/fpdf2/issues/1013)
* `FPDF.write_html()` now ignores a stray `</ul>`, `</ol>`, `</table>`, `</td>` or `</th>` end tag, like browsers, instead of failing with `IndexError`, `KeyError` or `AssertionError`
* SVG: a negative length in `stroke-dasharray`, such as `stroke-dasharray="-1"`, now raises a `ValueError`, like a negative `stroke-width`: it was written to the PDF, which viewers reject
* a text with `FPDF.char_vpos` set to `SUP`, `SUB`, `NOM` or `DENOM` that comes first on a page no longer reduces the font size of all the text that follows: with a footnote mark at the top of every page, the text got smaller on each page
* `FPDF.start_section()` no longer fails with `FPDFException: A page jump occurred inside a marked sequence` near the bottom of a page, for a title that takes more lines in its own font than in the current one: the title is measured with its own font and margins, and moves to the next page
* SVG: a shape with the same `stroke-dasharray` as its group, such as `<g stroke-dasharray="4 2"><path stroke-dasharray="4 2" .../></g>`, no longer fails with `TypeError: cannot produce PDF representation for value Ellipsis`; the same goes for a `FPDF.new_path()` with the dash pattern of the document
* `FPDF.multi_cell()` with `new_y="TOP"` now goes back to the top of its text on the new page after a page break, instead of its last line: the next cell of a row was too low
* `v_align="top"`, `"middle"` and `"bottom"` are now accepted in any case, like other alignments: only `"TOP"`, `"MIDDLE"` and `"BOTTOM"` were, and the lowercase words raised `ValueError`
* `Template` and `FlexTemplate` now render a barcode element (`BC` or `C39`) whose text is `None`, such as `"text": null` in a JSON template, like one with an empty text, instead of failing with `TypeError` or `AttributeError`
* `FPDF.add_action()` now makes a clickable area with every action: a `NamedAction`, a `LaunchAction`, an `URIAction` and a `GoToRemoteAction` were written as annotations of an unknown type, that PDF viewers ignore. The page of a `GoToRemoteAction` is now a page of the other document, instead of one of the current document
* `FPDF.text_columns()`: `.ln()` no longer applies the `line_height` twice: with `line_height=1.5`, `.ln(30)` moved the text down by 45 instead of 30, and `.ln()` left more space than a newline in the text
* `FPDF.table()` with a cell spanning several heading rows no longer starts on a new page when it fits on the current one: the height of the merged rows was counted twice
* `FPDF.write_html()` now reads a percentage `line-height`, such as `line-height: 150%`, on paragraphs and lists: it was ignored
* `FPDF.cell()` and `FPDF.multi_cell()` now draw the borders given as lowercase letters, such as `border="lrtb"`: they were silently ignored
* SVG: a negative `width` or `height` of an `<svg>`, a `<symbol>` or the `<use>` of a `<symbol>` is now ignored, like a missing one, as the SVG specification says: the drawing was mirrored, and the image could have a negative size - _cf._ [issue #2536](https://github.com/py-pdf/fpdf2/issues/2536)
* `FPDF.set_dash_pattern()` in `header()` now works on every page: a dashed line was solid from the second page on, unless the header also reset the pattern. A pattern set in `header()` no longer applies to the content of the page, as it already was for colors and the line width
* `FPDF.table()` and `FPDF.write_html()` now resolve `rowspan` and `colspan` placeholders in a single column-cursor pass: overlapping `colspan`/`rowspan` cells and misaligned `TableSpan.COL`/`TableSpan.ROW` placeholders now raise `FPDFException` instead of silently overlapping cells, clobbering longer rowspans, misplacing placeholders, or raising `IndexError`/`KeyError`
* `FPDF.bezier()`, `FPDF.new_path()` and `FPDF.draw_path()` now draw dashes after `FPDF.set_dash_pattern()` with only a dash length, such as `set_dash_pattern(3)`, like lines and rectangles: they were drawn solid
* `FPDF.bezier()` with three points now draws the quadratic Bézier curve they define, like `PaintedPath.quadratic_curve_to()` and SVG: it was drawn as a cubic curve with the control point used twice, which came too close to this point
* `FPDF.table()` no longer fails with `ValueError` for a `width` that is a multiple of `col_widths`, such as `width=120.6, col_widths=40.2`, or for `col_widths=pdf.epw / 3`, because of a rounding error
* text shaping: a vowel point or another mark next to a letter that the font combines with a different mark, as in the Hebrew `בְּ`, now keeps its character when the text is extracted: readers that ignore `/ActualText`, such as `pypdf` and `pdf.js`, returned a control character or another wrong character instead
* the `fill_opacity`, `stroke_opacity`, `blend_mode` and other graphics settings of `FPDF.local_context()` are now set again after an automatic page break, like its font and colors: transparent text became opaque on the next page
* `FPDF.use_pattern()` with a gradient now restores the fill color when it ends, instead of using the draw color as fill color: shapes and cells filled after a gradient had the color of the lines
* `FPDF.write_html()` now centers the paragraphs, headings, text and images nested in a `<center>`, like browsers: only text directly in it was centered
* `FPDF.get_string_width()` with `FPDF.set_char_spacing()` no longer counts the spacing once too often, which made the underline of `FPDF.text()` longer than its text
* `FPDF.image()` now recognizes SVG data given as `bytes` or `BytesIO` that starts with a comment or a `<!DOCTYPE svg>`: it failed with `PIL.UnidentifiedImageError`
* with text shaping, extra spaces at an automatic line break no longer misplace numbers and words in lines mixing left-to-right and right-to-left text: in justified text, a number could jump to the opposite edge - _cf._ [issue #2527](https://github.com/py-pdf/fpdf2/issues/2527)
* `FlexTemplate` and `Template`: an element whose `font`, `align` or `wrapmode` is `None`, such as `null` in a JSON file, is now rendered with the default, as when the key is absent: `render()` failed with `AttributeError` or `TypeError`
* `FPDF.multi_cell()`: the border and the background now go around all the lines: in a footer, or with `set_auto_page_break(False)`, they stopped at the bottom margin, and before a page break they could leave out the last line of the page, for example on a `letter` page with margins of 1 inch and lines of 0.2 inch
* `FPDF.multi_cell()`: the border and the background are now also drawn in the next column when an overridden `accept_page_break` moves to another column instead of adding a page: only the lines of the first column had them - _cf._ [issue #2539](https://github.com/py-pdf/fpdf2/issues/2539)
* `FPDF.write_html()` now keeps the non-breaking spaces at the start and end of the text of a table cell, such as the indentation of `<td>&nbsp;&nbsp;item</td>`: they were removed, unlike in browsers and in paragraphs
* `FPDF.unbreakable()` used in `FPDF.footer()` no longer raises `RecursionError` when its content is in the bottom margin, such as after `set_y(-15)`
* `FPDF.write_html()` and `FPDF.text_columns()` called in `FPDF.footer()` now render text placed in the bottom margin, such as after `set_y(-15)`, like `FPDF.cell()`: nothing was written
* `FPDF.write_html()` can be used inside `FPDF.unbreakable()`: it always failed with `FPDFException: cannot create a local context inside an unbreakable() code block`
* `FPDF.rect_clip()`, `FPDF.elliptic_clip()` and `FPDF.round_clip()`: an automatic page break inside them no longer leaves unbalanced `q` / `Q` operators in the two pages; as with `FPDF.local_context()`, settings changed inside are now restored on exit
* `FPDF.set_page_background()` now accepts an image given as a `Path`, as `bytes` or as an open binary file, like `FPDF.image()`: it raised `TypeError`
* `FPDF.write_html()` now starts a new line for a `<div>`, like browsers: `<div>one</div><div>two</div>` was written as `onetwo`
* `FPDF.image()` now renders SVG data given as a binary file object other than `BytesIO`, such as `open("logo.svg", "rb")`: it failed with `PIL.UnidentifiedImageError`
* `FPDF.image()` now recognizes a SVG file whose extension is not in lowercase, such as `LOGO.SVG`, and a SVG URL with a query string, such as `badge.svg?branch=main`: they failed with `PIL.UnidentifiedImageError`
* images with transparency keep it with `FPDF.set_image_filter("LZWDecode")`, as with the default `FlateDecode`: they were drawn opaque
* `FPDF.write_html()` now applies the declarations of a `style` attribute marked `!important`, such as `style="line-height: 2 !important"`: they were ignored
* `FPDF.write_html()` and `FPDF.text_columns()` with text shaping now order text mixing left-to-right and right-to-left scripts, like `FPDF.cell()` and `FPDF.multi_cell()`: in Hebrew or Arabic text, numbers and English words were drawn backwards, and bold text or links could be misplaced. After a `cell()` in the other direction, the whole text was drawn backwards. The `direction` given to `FPDF.set_text_shaping()` now applies to them too
* with text shaping, brackets in the core fonts are now mirrored in right-to-left text, for example in the `<code>` of a table cell: `(1)` was drawn as `)1(`
* `FPDF.write_html()` now renders the text that comes before an `<img>` in the same paragraph above the image, as in `<p>Figure 1:<br><img src="..."></p>`, like browsers: it was written below it, together with the text that comes after the image
### Changed
* `FPDF.multi_cell()`, `FPDF.table()`, `FPDF.write()`, `FPDF.write_html()` and text regions lay out text faster again (plain paragraphs in about half the time): line breaking now measures each different character of a text fragment once, and no longer measures the current line again at every space - thanks to @itsdanielyc
* `FPDF.unbreakable()` and `FPDF.offset_rendering()` are faster in documents with many pages: copying the pages and their resources takes a fraction of the time

## [2.9.1] - 2026-12-31
### Added
* SVG: the CSS rules of a `<style>` with an attribute selector, such as `rect[data-status="active"]`, now apply instead of being ignored - _cf._ [issue #537](https://github.com/py-pdf/fpdf2/issues/537)
* SVG: the CSS rules of a `<style>` with a sibling combinator between supported selectors, such as `.start + rect` or `.start ~ rect`, now apply instead of being ignored - _cf._ [issue #537](https://github.com/py-pdf/fpdf2/issues/537)
* `FPDF.page_no_placeholder()` and `FPDF.page_label_placeholder()` return deferred text placeholders for page references that are resolved after a multi-page table of contents is inserted
* Chinese translation of the [Tuto 7 - Creating PDF/A Documents](https://py-pdf.github.io/fpdf2/Tutorial-zh.html#-pdfa) tutorial section - _cf._ [issue #267](https://github.com/py-pdf/fpdf2/issues/267) - _cf._ [PR #2138](https://github.com/py-pdf/fpdf2/pull/2138) - thanks to @zheng-guannan577*
* Russian tutorial synced with the English version: new translations of [Tuto 4 - Multi Columns](https://py-pdf.github.io/fpdf2/Tutorial-ru.html), Tuto 5 - Creating Tables and Tuto 7 - Creating PDF/A Documents, plus the sentences missing from Tuto 1, 2 and 3 - _cf._ [issue #267](https://github.com/py-pdf/fpdf2/issues/267) - thanks to @habib095
* Arabic translation of the tutorial: [العربية](https://py-pdf.github.io/fpdf2/Tutorial-ar.html) - _cf._ [issue #267](https://github.com/py-pdf/fpdf2/issues/267) - thanks to @uncleforce
* Thai translation of the tutorial: [ไทย](https://py-pdf.github.io/fpdf2/Tutorial-th.html) - _cf._ [issue #267](https://github.com/py-pdf/fpdf2/issues/267) - thanks to @Thakonkert
* `FPDF.write_html()` makes the `id` of an element, and the `name` of an `<a>`, a named destination, so that `<a href="#...">` links within the document work, like in browsers, instead of raising `FPDFException: Named destination ... was referenced but never set` - thanks to @RavSinghChandan
* `FPDF.write_html()` supports `<br>` in a `<table>` cell, like browsers: it starts a new line of the cell, where it raised `NotImplementedError: Unsupported nested HTML tags inside <td> element`. The text after the `<br>` must have the same style as the text before it, as a cell still has a single style
* Support cursor-relative positioning of text elements in FlexTemplate. Text elements can now use the current PDF cursor position instead of fixed coordinates. Added `w` and `h` properties to define template element dimensions, and `new_x` and `new_y` properties to control the cursor position after rendering. This simplifies layouts with dynamically sized and multi-line text.
* [`FPDF.presentation_step()`](https://py-pdf.github.io/fpdf2/Presentations.html#revealing-content-one-step-at-a-time) reveals content one step at a time in PDF presentations ([#193](https://github.com/py-pdf/fpdf2/issues/193))
* the text of a [table cell can be rotated](https://py-pdf.github.io/fpdf2/Tables.html#rotating-text-in-cells) by 90 or -90 degrees, for example to have long headings on top of narrow columns, with a new `rotate` parameter of `Row.cell()` - _cf._ [issue #1140](https://github.com/py-pdf/fpdf2/issues/1140)
### Fixed
* `FPDF.write_html()` preserves links on text in table cells - _cf._ [PR #2259](https://github.com/py-pdf/fpdf2/pull/2259) - thanks to @agustin18
* The original font is restored after rendering a line with a fallback font - _cf._ [PR #2186](https://github.com/py-pdf/fpdf2/pull/2186) - thanks to @agustin18
* `FPDF.get_string_width()` no longer changes the text direction used by subsequent calls to `TTFFont.shape_text()` when text shaping is enabled.
* SVG: avoid repeated scans when matching CSS blocks in embedded stylesheets - _cf._ [PR #2489](https://github.com/py-pdf/fpdf2/pull/2489)
* SVG: remove CSS comments in a single pass while preserving incomplete comments - _cf._ [PR #2491](https://github.com/py-pdf/fpdf2/pull/2491) - thanks to @gistrec
* SVG: reject excessive XML nesting with `FPDFSvgLimitExceeded` before conversion. The new `SVGLimits.max_element_depth` defaults to 128.
* Limit HTTP(S) image downloads to 32 MiB per response by default, configurable with `fpdf.image_parsing.SETTINGS.max_download_bytes`.
* SVG: limit cumulative path reuse in references, clipping and pattern tiles with `SVGLimits.max_reused_path_segments`.
* Apply the remote image access policy consistently to IPv4-mapped and IPv4-compatible IPv6 addresses and standard NAT64 prefixes.
* the alternative text of an image is now linked to the page of the image when the table of contents takes more pages than reserved, with `FPDF.insert_toc_placeholder(allow_extra_pages=True)`: it was linked to an earlier page - thanks to @FayazNoor
* `FPDF.set_encryption()`: the names, descriptions, dates and checksums of embedded files, page label prefixes, the document language, the text appearance of `FPDF.free_text_annotation()`, the `title` and `alt_text` of images, the labels of `FPDF.optional_content()` and the texts of output intents are now encrypted like the other strings: they were written as is, so PDF readers, which decrypt every string, displayed them garbled or not at all
* `FPDF.set_encryption()`: non-ASCII strings are now encoded as UTF-16BE before encryption, like in documents without encryption: they were written as Latin-1 when possible, which readers decode as PDFDocEncoding, so for example a no-break space was read as `€`
* `FPDF.write_html()` now ignores a relative `<font size="+2">`, like `size="-2"`, instead of setting a size of 2 points, which made the text unreadable
* justified text: a line with a zero-width space `U+200B`, a thin space `U+2009` or another Unicode space that lines can break at, now reaches the right margin: these spaces were counted among those to widen, but only regular spaces are widened, so the line was too short
* the outline width of text drawn with a `text_mode` other than `FILL`, such as `STROKE`, is now converted from the document unit to points, as `FPDF.set_line_width()` already did: with `unit="mm"` a width of 2 was written as 2 pt instead of 5.67 pt, and with `unit="in"` the outline was almost invisible - _cf._ [issue #2405](https://github.com/py-pdf/fpdf2/issues/2405)
* SVG: a length or an angle with trailing junk, such as `width="10px10"` or `rotate(45deg junk)`, is now rejected with `ValueError` instead of being silently read as its valid prefix (`10px`, `45deg`)
* `FPDF.add_link()` and `FPDF.set_link()` now reject non-finite `x`/`y` coordinates with `ValueError`, as they already did for an invalid `zoom`: a `NaN` or infinite coordinate was written into the destination as `/XYZ 0 nan null`, which is not a valid PDF number. A destination with no `top` is now written as `null` instead of the Python literal `None`
* `FPDF.write_html()` now resolves percent-encoded links such as `<a href="#r%C3%A9sum%C3%A9">` to `id="résumé"` when there is no literal match. Previously, `output()` failed with a missing named destination.
* `FPDF.multi_cell()` with a text that ends with a newline now follows `new_x`, instead of always going back to the left margin; only with the default `new_x="RIGHT"` it still does. The height returned with `output="HEIGHT"` now includes the empty line that the newline adds
* SVG: the coordinates of a `<linearGradient>` or `<radialGradient>` with `gradientUnits="userSpaceOnUse"` that are percentages, such as `x1="20%"`, and the default ones, are now a percentage of the viewport, as in browsers, instead of that percentage of 1 user unit, which painted the gradient in a tiny corner of the image
* `TextStyle.replace()` now applies a `color` or `fill_color` given as the grey level `0`: black was ignored, and the previous color was kept - thanks to @RavSinghChandan
* SVG: two `<stop>` of a gradient with the same `offset`, as in the stripes of a flag (`offset="0.5"` red, then `offset="0.5"` blue), now make a hard edge, instead of the last one making the whole gradient one color, and a stop with an offset below that of the previous stop now takes the offset of the previous stop, as in browsers, instead of being sorted before it - thanks to @RavSinghChandan
* `FPDF.image()` no longer fails with `ZeroDivisionError` for an SVG whose `viewBox` has a zero width or height, such as `viewBox="0 0 0 0"`, when only `w` or `h` is given: nothing is rendered
* SVG: the `transform` of the `<svg>` element is now applied to its content and its `clip-path`, instead of being ignored - thanks to @RavSinghChandan
* a markdown link whose text contains brackets, such as `[see [1]](https://py-pdf.github.io/fpdf2/)`, is now rendered as a link instead of being written as literal text - thanks to @RavSinghChandan
* a markdown link with a title, such as `[docs](https://py-pdf.github.io/fpdf2/ "Documentation")`, or with its URL in angle brackets or surrounded by spaces, now points to the URL alone: the title and these characters were part of the link target, which broke it
* characters missing from a TrueType / OpenType font, which are not rendered, no longer take up the width of the `.notdef` glyph when text is measured: right-aligned, centered and justified text containing one, such as the narrow no-break space `U+202F` of French numbers, was shifted
* `FPDF.rect()` with `round_corners` no longer fails with `ZeroDivisionError: float division by zero` for a rectangle without width or height, such as the bar of a chart for the value 0: it is drawn like a rectangle without rounded corners
* `FPDF.embed_file()` and `FPDF.file_attachment_annotation()` no longer make `output()` fail with an `AssertionError` when `modification_date` or `creation_date` has no timezone, such as `datetime.now()`: like in `set_creation_date()`, it is taken as local time - thanks to @RavSinghChandan
* SVG: a `radialGradient` with `r="0"` and a `linearGradient` whose start and end points are the same, such as `x1="0.5" x2="0.5"`, are now painted with the color of their last stop, as in browsers, instead of the radial one painting nothing and the linear one drawing a gradient from the first stop to the last - thanks to @RavSinghChandan
* SVG: a `stop-color` of `currentColor` in a gradient, as in `<stop stop-color="currentColor"/>`, is now the `color` of the stop, inherited from the gradient or the SVG, instead of the stop being ignored with a warning, which left the gradient with the other stops only - thanks to @RavSinghChandan
* SVG: a shape, text, image or `<use>` with `visibility="hidden"` or `"collapse"`, in an attribute or a style, or inside a group that has it, is no longer drawn, as in browsers; a child with `visibility="visible"` of a hidden group is still drawn
* the default indentation of `TableOfContents` is now 7.5 mm in every document unit: it was 7.5 user units, so a table of contents with sub-sections failed with `FPDFException: Not enough horizontal space to render a single character` in a document in inches - thanks to @RavSinghChandan
* SVG: a gradient `<stop>` whose `offset` is not a number or a percentage, such as `offset="abc"`, `"0.5px"` or `"0,5"`, no longer fails with `ValueError: could not convert string to float`; like in browsers, it has the initial offset 0. A `nan` or `inf` offset, and `"50 %"`, which were accepted, are now invalid as well.
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/HTML.html) no longer drops the bold, italic, underline and strikethrough of the current font: the text written after it had none of them - thanks to @RavSinghChandan
* `FPDF.write_html()` now keeps the link of an image in a table cell, as in `<td><a href="..."><img src="..."></a></td>`: the image was not clickable - thanks to @RavSinghChandan
* `FPDF.write_html()` now keeps the `alt` text of an `<img>`, also in a table cell, as the description of the image for screen readers: it was ignored. `Row.cell()` has a new `alt_text` parameter for its image - _cf._ [issue #2440](https://github.com/py-pdf/fpdf2/issues/2440)
* `FPDF.write_html()` now applies a percentage `width` of an `<img>` outside tables, such as `<img width="50%">`, as for `<hr>` and `<table>`: it was ignored, and the image was inserted at its natural size
* `FPDF.add_font()` now rejects negative code points and values above U+10FFFF in all `unicode_range` input formats, before expanding ranges.
* `FPDF.write_html()` no longer fails with `ValueError` for an invalid `color` or `bgcolor` attribute, such as `<font color="#12">` or `<td bgcolor="n/a">`: it is ignored with a warning, as an invalid CSS color is
* `FPDF.write_html()` no longer fails with `ValueError` for a `<table>` with an invalid `align` attribute, such as `align="middle"`, or with `align="justify"`: the table is centered, as by default
* `FPDF.highlight()`, `FPDF.ink_annotation()`, `FPDF.free_text_annotation()` and the other annotations now accept a color as a hex string, such as `color="#ff0000"`: each character of the string was written into the PDF, as in `/C [# f f 0 0 0 0]`, which is not a valid color - thanks to @RavSinghChandan
* `FPDF.set_encryption()` now accepts the name of an encryption method, such as `encryption_method="AES_256"`, as documented: a string was silently ignored, and the document was encrypted with RC4
* `FlexTemplate` and `Template` created with an empty list of elements no longer fail on `render()` and on `in` with `AttributeError: 'FlexTemplate' object has no attribute 'elements'`
* `FlexTemplate.render(scale=...)` now also scales the line height of `W` (write) elements: the lines of a text that wraps overlapped each other when the template was enlarged
* text with several font sizes on one line, in `FPDF.write_html()` and text regions: underlines, strikethroughs and the clickable areas of links are now placed from the baseline of the line, and drawn with the thickness of their own font size; an underline could cross the text or be as thick as the one of the title above it
* `FPDF.table()` now fills the cells with black for `cell_fill_color=0`, instead of not filling them - thanks to @RavSinghChandan
* a markdown link whose URL contains parentheses, such as `[Python](https://en.wikipedia.org/wiki/Python_(programming_language))`, is now rendered as a link instead of being written as literal text
* `FPDF.write_html()`: the space below headings and `<title>` no longer depends on the unit of the document: with `unit="pt"` it was 2.8 times, and with `unit="in"` 25 times smaller than, what it is with `unit="mm"`
* `FPDF.write_html()`: a link to `#top`, as in `<a href="#top">Back to top</a>`, now goes to the top of the document, as in browsers, when no element has this `id`, instead of making `output()` fail with `FPDFException`
* `FPDF.write_html()` now reads CSS property names in a `style` attribute without regard to case, as in CSS and in browsers: `style="COLOR: #ff0000"`, `style="Font-Size: 14pt"` or `style="LINE-HEIGHT: 2"` was ignored. SVG `style` attributes, which use the same parser, are read the same way. Custom properties such as `--Main` keep their case - thanks to @zuraiz-anjum
* `FPDF.write_html()` no longer fails with `FileNotFoundError` for an `<img>` with an empty `src` attribute, as in `<img src="">`: it is ignored, as an `<img>` without `src`
* `PDFString` with `USE_HEX_ENCODING = False` now writes non-ASCII text as UTF-16BE with a BOM (as the hex encoding already did) and escapes parentheses and backslashes, instead of writing UTF-16LE bytes unescaped, which could corrupt the literal string
* a `LinearGradient` or `RadialGradient` with `background=0` now has a black background, instead of none - thanks to @RavSinghChandan
* the background of a grayscale or CMYK gradient is now written with one or four components, as its color space requires, instead of three - thanks to @RavSinghChandan
* text shaping: long runs of European terminators such as currency symbols no longer raise `RecursionError` during bidirectional text processing - _cf._ [PR #2328](https://github.com/py-pdf/fpdf2/pull/2328) - thanks to @scar164
* text shaping: a long run of neutral characters (for example 3000 spaces between two letters, as in padded plain-text emails) no longer raises `RecursionError` in the bidirectional algorithm; `resolve_neutral_types()` now resolves each neutral run in linear time - _cf._ [issue #2322](https://github.com/py-pdf/fpdf2/issues/2322)
* `FPDF.start_section()` no longer fails with `KeyError` for a level that has no style, once `FPDF.set_section_title_styles()` was called for other levels: the section is added to the outline, and no title is written for it - thanks to @RavSinghChandan
* `FPDF.write_html()` now makes a single entry of the document outline and of the table of contents for a heading with inline tags, such as `<h1>Chapter <i>One</i></h1>`, instead of one entry per part, and a heading that is a link is no longer missing from it - thanks to @RavSinghChandan
* `TableOfContents(use_section_title_styles=True)` no longer fails with `KeyError` when no section title style is set for the level of a section: the table of contents then uses its own `text_style` for that section - thanks to @RavSinghChandan
* SVG: the `transform` of a `<clipPath>` element is now applied: it was ignored, so the clip was drawn at the wrong place - thanks to @RavSinghChandan
* `FlexTemplate` and `Template` now read the value of an element with any case of its name, such as `tmpl["Title"]` for an element named `Title`, as setting a value and `in` already did, instead of raising `KeyError` - thanks to @chammiose
* SVG: a color such as `rgb(300, 0, 0)` or `rgba(0, 0, -4, 0.5)`, with an R, G or B that is out of range, no longer fails with `ValueError: 1.17 not in range [0.0, 1.0]`; the channel is clamped, as in CSS and in browsers
* `FPDF.write_html()` uses decimal numbers for Roman list markers outside the range 1 to 3999.
* `FPDF.write_html()` now stops striking text through at the `</del>` end tag, as it does at `</s>`: the text that follows, up to the end of the document in some cases, was also struck through
* `FPDF.text_columns()`: images are no longer drawn again when more content is added to a region that was already rendered - thanks to @ItsLimitlezz
* `FPDF.text_columns()`: the `link` passed to the `write()` method of the region is now applied to the text, as it is with the `write()` method of a paragraph, instead of being silently ignored
* page transitions are now written as the PDF specification defines them: `BoxTransition`, `FlyTransition` and `FadeTransition` were written as other styles, the dimension of `SplitTransition` and `BlindsTransition` was in an unknown `/DM` entry instead of `/Dm`, and directions were names instead of numbers, so PDF viewers showed another effect or ignored these entries
* SVG: a shape that sets a `stroke` but no `stroke-width` now keeps the `stroke-width` of its group, of its `<use>` or of the `<svg>`, instead of being drawn with a width of 1.
* `FlexTemplate.split_multicell()` and `Template.split_multicell()` now measure text with fonts registered on the target document via `FPDF.add_font()` instead of raising `FPDFException: Undefined font`
* SVG: the units of a length or an angle are now read without regard to case, as in CSS: `width="10PX"`, `height="2EM"` or `rotate(45DEG)` failed with `ValueError: 10PX contains unrecognized unit PX`, and the `Q` unit only worked in upper case. An angle that is not a number, such as `rotate(a)`, now fails with `ValueError: Unable to parse 'a' as an angle` instead of `UnboundLocalError` - thanks to @RavSinghChandan
* The Plotly PNG tutorial now works with Plotly 7 and documents the Chrome or Chromium requirement for Kaleido static export.
* SVG: a `stroke-width` in `em` or `ex` no longer fails with `ValueError: 1.5em uses unsupported relative length em`; it is relative to the font size of the element, as in CSS.
* The presentation documentation examples now use the imported `FPDF` class instead of failing with `NameError: name 'fpdf' is not defined`
* `FPDF.multi_cell()`, `FPDF.write()` and tables with `wrapmode="CHAR"` no longer loop forever, while growing in memory, when a single character is wider than the whole line: they now raise `FPDFException: Not enough horizontal space to render a single character`, as `wrapmode="WORD"` already did
* `FPDF.multi_cell()`, `FPDF.write()` and tables with `wrapmode="CHAR"` no longer fail with an `IndexError` when a line has to end right after a soft hyphen that starts a new style, as in `one **\u00adsix**` with `markdown=True`
* `FPDF.text_columns()` no longer adds pages forever when an image or a line of text is higher than a page, or never fits below the page header: it now raises `FPDFException: Not enough vertical space on a page to render an image` (or `a line of text`) - thanks to @ItsLimitlezz
* `FPDF.image()` no longer reuses a cached Pillow image with the same raw pixel bytes but different dimensions, mode, palette or transparency.
* SVG: `<image>` now accepts percentages for `x`, `y`, `width` and `height`, such as `width="100%"`: they raised a `ValueError`. A `width` or `height` of zero now disables rendering, instead of drawing the image at its own size - thanks to @RavSinghChandan
* `FPDF.image()` with `oversized_images = "DOWNSCALE"` no longer fails with `ValueError: height and width must be > 0` for a very thin image, such as a separator line of 3000x10 pixels
* `FPDF.highlight()` and `FPDF.add_text_markup_annotation()` no longer write a wrong `/Rect` for the annotation: its left edge was set to the lowest `y` of the quad points instead of the lowest `x`, so the rectangle was shifted, and could end up outside the page
* text shaping: `FPDF.multi_cell()`, `FPDF.write()` and tables could split a word that fits in the available width, or move it to the next line too early, mainly in Arabic, Persian, Hindi and Bengali text: they measured the next character on its own, but most Arabic letters are narrower when they are joined to others
* text shaping: two page-count aliases next to each other, as in `{nb}{nb}`, are no longer printed as a single number
* `FlexTemplate.split_multicell()` and `Template.split_multicell()` no longer fail with `KeyError` for an element without `font` or `size`, which are optional: the text is measured as it is rendered, in Helvetica 10
* text shaping: combining marks, such as Arabic harakat or a combining accent after a Latin letter, are now shaped together with the letter they follow, instead of in a run of their own, which broke the joining of Arabic letters and could draw a mark beside its letter instead of on it - _cf._ [issue #2270](https://github.com/py-pdf/fpdf2/issues/2270)
* text shaping: numbers in an Arabic or Hebrew phrase within a left-to-right line are now drawn next to the words they belong to, as in `Room חדר 12 קומה 3`. This follows the Unicode bidirectional algorithm, which can also split `16GB`, or reverse the parts of a phone number or of a date like `2026-12-24`, right after such a word: a left-to-right mark (U+200E) before the number keeps it as typed
* text shaping: in lines mixing left-to-right and right-to-left text, a zero-width non-joiner, a zero-width space or a soft hyphen could swap the two parts of a word or web address
* text shaping: a Markdown link with Hebrew or Arabic text, or in a right-to-left line, is no longer printed as raw Markdown
* text shaping: in `FPDF.multi_cell()`, `FPDF.write()` and tables, Hebrew and Arabic next to each other are now shaped separately: shaping them together could leave Arabic letters unjoined and wrap a line too early
* `FlexTemplate.parse_csv()` and `Template.parse_csv()` no longer fail with `FPDFException: Mandatory value 'x2' missing in csv data` for a `BC` or `C39` row whose type field is padded, such as `bc; BC;21.0;14.0;;25.0`: those two types need no `x2`, but the check that exempts them read the field before it was stripped, so a space after the delimiter made `x2` mandatory - thanks to @Krushil-Dhankecha
* The built-in `TableOfContents` now resolves its page labels after extra pages are inserted and reordered
* `Template` and `FlexTemplate` now read a `BC` or `C39` element type in lower or mixed case where they already read it in upper case, so an element typed `bc` no longer fails with `Mandatory key 'x2' missing in input data` and one typed `c39` still takes its legacy `x`/`y`/`w`/`h` keys: `render()` looks the element handler up by the upper-cased type, but the barcode special cases compared the type as written - thanks to @Krushil-Dhankecha
* `FPDF.rect()` and `FPDF.arc()` now raise a clear `ValueError` for a NaN or infinite position or dimension, instead of writing `nan` or `inf` into the page, which is not a valid PDF number
* `ViewerPreferences(print_page_range=...)` now writes the page numbers as a PDF array, such as `/PrintPageRange [1 3 7 9]`: the list reached the output through `str()`, which separates its numbers with commas, and a comma does not end a PDF number, so a reader took `[1, 3, 7, 9]` for pages 0-0 and 0-9 - thanks to @Krushil-Dhankecha
* `FlexTemplate` and `Template` now place the text of a `W` element at the same place whatever the unit of the document: its line height was 5 units, so with `unit="in"` it was written 5 inches high, about 2.5 inches below `y1`
* `FPDF.write_html()` now uses the rows of an explicit `<thead>` as the heading rows of a table, like browsers, whatever their first cell is, so a table whose `<thead>` has two rows with a `<th rowspan="2">` no longer fails with `FPDFException: Heading includes rowspan beyond the number of heading rows`, and all its heading rows are repeated on each page; tables without a `<thead>` keep the first-cell rule - _cf._ [issue #2251](https://github.com/py-pdf/fpdf2/issues/2251)
* `FPDF.table()`: the `gutter_height` (the `cellspacing` of `write_html()`) is now kept between heading rows repeated on a new page, and counted when breaking pages, so a row is no longer split over several pages, one cell per page; a row too high to fit below the repeated heading rows is rendered without them on its new page, instead of being split
* `Row.cell(padding=0)` now overrides the table padding, just like `padding=(0,)`.
* SVG: `<use>` now accepts percentages, `em` and `ex` for `x` and `y`: they raised a `ValueError` - thanks to @RavSinghChandan
* `FPDF.cell()`, `FPDF.multi_cell()` and `FPDF.write()` now raise a `ValueError` for a non-finite `w` or `h`, instead of writing `nan` into the content stream and corrupting the current position
* SVG: an `opacity` of `inherit`, in an attribute or a style, no longer fails with `ValueError: could not convert string to float: 'inherit'`; it keeps the opacity of the parent.
* SVG: the CSS-wide keywords `unset` and `initial`, in an attribute or a style, no longer make the SVG fail with `ValueError: unsupported color specification unset` for `fill` and `stroke`, nor with a `ValueError` for `fill-opacity`, `stroke-opacity`, `opacity`, `fill-rule`, `stroke-width`, `stroke-dasharray`, `stroke-dashoffset`, `stroke-linecap`, `stroke-linejoin` and `stroke-miterlimit`: `unset` is `inherit`, as these properties are inherited, `initial` is the initial value of the property, and for `opacity`, which is not inherited, both are the same as leaving it unset
* `FPDF.get_page_label()` and tables of contents now write page labels of the `A` and `a` styles after `Z` as `AA`, `BB`, `CC`..., as the PDF specification defines them and PDF viewers display them, instead of `AA`, `AB`, `AC`... - thanks to @Kernel-Hunter
* SVG: a `<use>` of a `<symbol>` with a `viewBox` now fits the viewBox in the `width` and `height` of the `<use>` with the `preserveAspectRatio` of the symbol, `xMidYMid meet` by default, as in browsers, instead of stretching it: an icon from a sprite sheet drawn in a `<use>` that is not square is no longer distorted. The symbol is also clipped to that viewport, unless its `overflow` is `visible` or `auto`
* `FPDF.add_font()` now fails with `NotImplementedError: Font not supported. The bitmap-only font ... has no 'head' table.` for a font without a `head` table, such as the bitmap-only `NISC18030.ttf` of macOS, whose glyphs have no outlines to draw, instead of `KeyError: 'head'` - thanks to @RavSinghChandan
* SVG: the shapes of a `<clipPath>` now clip with their `clip-rule`, as in browsers, instead of the `fill-rule` of the shape or of the element that is clipped. A `<polygon clip-rule="evenodd">` clips a star with a hole, as in the clipping samples of svglib
* SVG: a `font-family` of `inherit`, `unset` or `initial`, in an attribute or a style, no longer fails with `KeyError: "No suitable font for family='inherit'"`, and a `font-size` of `unset` or `initial` no longer fails with `ValueError: Unable to parse 'unset' as a length`: `inherit` and `unset` are the font of the parent, as it is inherited, and `initial` is the default font family and the medium font size
* SVG: `SVGObject.draw_to_page()` and `transform_to_page_viewport()` on a document whose unit is not `pt` now size an SVG whose `width` or `height` is a percentage, such as `width="50%"`, as a percentage of the page: it was drawn 2.8 times too small on a document in mm, as the percentage of the page was converted to the unit of the document twice - thanks to @RavSinghChandan
* SVG: an element whose `clip-path` references a `<clipPath>` without any shape to clip with, such as one without children or with only a `<g>`, is now clipped away, as the SVG specification says, and one whose `clip-path` references no `<clipPath>` is drawn without clipping, with a warning, as in browsers, instead of failing with `KeyError` - thanks to @RavSinghChandan
* SVG: a `stroke-dasharray` whose values are all `0`, such as the `stroke-dasharray: 0` that Mermaid gives the solid edges of its flowcharts, state, class and ER diagrams, now draws a solid line, as the SVG specification says, instead of a PDF dash array of zeros, which is invalid and made PDF viewers draw nothing - thanks to @RavSinghChandan
* SVG: a `stroke-dasharray` without a `stroke-dashoffset`, or a `stroke-dashoffset` without a `stroke-dasharray`, in the content of a `<pattern>` no longer fails with `TypeError: cannot produce PDF representation for value Ellipsis`.
* SVG: a `<line>` in a `<clipPath>` no longer fails with `TypeError: ShapeBuilder.line() takes 2 positional arguments but 3 were given`; it has no area, so it clips everything away, as in browsers - thanks to @RavSinghChandan
* SVG: the `clip-path` of a `<g>`, `<switch>`, `<a>` or `<use>`, or of the root `<svg>`, is now applied, as it already was for shapes, paths and texts, so a clipped group such as the one of the logo of tox is no longer drawn whole. The `transform` of a shape of a `<clipPath>`, as in the flipped clipping paths that PyMuPDF writes, no longer moves what is drawn after the clipping path
* `FPDF.image()` and `write_html()` now read a `data:` URI that holds an SVG, such as `data:image/svg+xml;base64,...`, as an SVG instead of failing with `UnidentifiedImageError`, and a `data:` URI without `;base64`, which is percent-encoded, instead of failing with `NotImplementedError: Unsupported non-base64 image data`, so the placeholder `data:image/svg+xml,%3Csvg...` that WordPress puts in the `src` of lazy-loaded images no longer stops `write_html()` - thanks to @RavSinghChandan
* SVG: a `fill` or `stroke` of `currentColor` now takes the `color` property when the SVG sets one, on the element or an ancestor, as an attribute or in CSS, as icon sets are written; without a `color` property it still takes the color set on the `FPDF` - thanks to @RavSinghChandan
* SVG: `<image>` now honours the alignment of `preserveAspectRatio`, such as `xMinYMin meet`: the image was always centred - thanks to @RavSinghChandan
* SVG: the CSS rules of a `<style>` with an id selector, a compound selector or a descendant or child combinator, such as the `#mermaid-svg .node rect { fill: #ECECFF }` of Mermaid flowcharts, now apply, by specificity and then in order, instead of being ignored, also in the contents of a `<pattern>`: the nodes of Mermaid flowcharts were drawn black - thanks to @RavSinghChandan
* SVG: a `<linearGradient>` or `<radialGradient>` that is not a child of a `<defs>`, such as the one Mermaid writes in the group of each link of a Sankey diagram, is now applied to the shapes that reference it, as in browsers: those shapes were drawn without any fill or stroke, so the links of Sankey diagrams were missing - thanks to @RavSinghChandan
* SVG: a `<polyline>` in a `<clipPath>` no longer fails with `TypeError: ShapeBuilder.polyline() takes 2 positional arguments but 3 were given`; like a `<polygon>`, it clips with the area that it encloses
* SVG: an `rgb()` or `rgba()` color with commas whose red, green or blue is a number that is not an integer, such as the `rgb(45,179.9999999999,184.5)` of the stylesheets of Mermaid diagrams, is now read as in CSS Color 4, instead of failing with `ValueError: invalid literal for int() with base 10`; an integer alpha is still read from 0 to 255 - thanks to @RavSinghChandan
* SVG: the `letter-spacing` of a `<text>` or `<tspan>`, such as the `letter-spacing: 2px` of the labels of spaCy's dependency diagrams, is now applied, with the PDF character spacing, also to the width used by `text-anchor`, instead of being ignored - thanks to @RavSinghChandan
* SVG: a shape, path or text whose `paint-order` paints the stroke before the fill, such as the `paint-order="markers stroke fill"` that Inkscape writes, now has its stroke drawn under its fill, as in browsers, instead of over it, which made the stroke look twice as wide. A text that needs its stroke under its fill is written twice in the PDF, so text extraction finds it twice - thanks to @RavSinghChandan
* SVG: a `var()` in a style or a presentation attribute, such as the `fill="var(--fill-0, #171D25)"` of Figma or the `fill="var(--vscode-foreground, #808080)"` of the walkthrough images of VS Code extensions, now takes the value of the CSS custom property, declared on the element or an ancestor, or else its fallback, instead of failing with `ValueError: unsupported color specification var(...)`; without either, the property is inherited, as in CSS; a custom property can be `initial`, `inherit` or `unset`, and an invalid `var()` in `opacity` or `transform` takes the initial value of the property, not the one of its attribute - thanks to @RavSinghChandan
* SVG: an `@import`, `@charset` or other at-rule without a block at the start of a `<style>`, such as the `@import` of a Google Font, no longer hides the CSS rule that follows it; a `;` inside its URL, as in `wght@600;700`, is part of the URL - thanks to @RavSinghChandan
* `FPDF.write_html()`: a link with `href="#"`, as in the "Back to top" links of many web pages, now goes to the top of the document, like in browsers, instead of making `output()` fail with `FPDFException: Named destination '' was referenced but never set` - thanks to @RavSinghChandan
* SVG: the `dominant-baseline` of a `<text>` or `<tspan>`, also inherited from a group, now places the text as browsers do, with the metrics of its font, instead of being ignored: the labels that Mermaid centers with `dominant-baseline="middle"` or `"central"`, in its pie charts, Gantt charts and timelines, were drawn above their place - thanks to @RavSinghChandan
* SVG: a gradient in `userSpaceOnUse` units on a shape inside nested transformed groups, such as `<g transform="scale(2)"><g transform="translate(10 0)">`, now gets the transforms of the groups from the innermost to the outermost, as a shape does: it got them the other way round, so the gradient was misplaced and, for example, the translation was 10 instead of 20 - thanks to @RavSinghChandan
* `FPDF.output()` no longer fails with `struct.error: unpack requires a buffer of 2 bytes` for a font with Apple bitmap tables, such as the `Geneva.ttf` and `Cochin.ttc` of macOS: their `bdat` and `bloc` tables are now dropped when subsetting, like the `EBDT` and `EBLC` tables they correspond to - thanks to @RavSinghChandan
* SVG: a gradient set as the `fill` or `stroke` of a `<use>`, as in the icon sprites that write `<use href="#icon" fill="url(#gradient)"/>`, is now the paint of what it draws, like the gradient of a `<g>`: it was ignored, so the shape was not drawn at all unless it had a paint of its own - thanks to @RavSinghChandan
* SVG: `SVGObject.draw_to_page()` and `transform_to_page_viewport()` on a document whose unit is not `pt` now place the `viewBox` of an SVG as they do on a document in `pt`: its origin, as in the `viewBox="-117 -19 325 173"` of Mermaid's git graphs, and its alignment when the aspect ratio of the `viewBox` is not that of the SVG, were converted to the unit of the document twice, so the drawing was shifted and could fall outside the page - thanks to @RavSinghChandan
* SVG: a gradient in `objectBoundingBox` units, the default, on a shape inside a transformed group, or in an SVG whose `viewBox` does not start at 0, now follows the transforms of the group and of the `viewBox`, as a `userSpaceOnUse` gradient already did: it was placed as if they were not there, so the radial gradients of the nodes of Graphviz graphs, which are drawn in a translated group, appeared as a single color - thanks to @RavSinghChandan
* `FPDF.add_font()` now accepts a TrueType or OpenType font without an `OS/2` table, which is optional in Apple fonts such as the `Courier.ttc` and `LastResort.otf` of macOS, instead of failing with `KeyError: 'OS/2'`; its weight then comes from the bold bit of `head.macStyle`, and strikethrough is drawn as for the core fonts - thanks to @RavSinghChandan
* SVG: the CSS `font` shorthand, such as `style="font: bold 12px sans-serif"` as Matplotlib writes it, is now read: the text was drawn with the default size and weight - thanks to @RavSinghChandan
* SVG: a `<use>` that references an `id` the SVG does not define, as in the matplotlib charts of the RapidFuzz documentation, now draws nothing with a warning, like in browsers, instead of failing with `ValueError: use ... references nonexistent ref id` - thanks to @RavSinghChandan
* SVG: a `<path>` whose data has an error after a correct start, such as numbers after a closepath (`M0 0L10 0Z 20 20`) a command without its numbers, or an arc without all its numbers (`M0 0L10 0 A5 5 0 0`), is now drawn up to the last complete set of numbers, as in browsers and as the points of a `<polyline>` already were, instead of failing with `ValueError: Unallowed implicit command` or `IndexError: pop from empty list` - thanks to @RavSinghChandan
* SVG: an `<image>` with `width="auto"` or `height="auto"`, the initial value in SVG 2, now takes the size of the image itself, or the size that keeps its ratio, as when the attribute is missing, instead of failing with `ValueError: Unable to parse 'auto' as a length` - thanks to @RavSinghChandan
* SVG: the numbers of a transform written without a separator before a sign or a second decimal point, as in `translate(10-5)` or `scale(.5.5)`, are now read as two numbers: `translate(10-5)` moved by 10 and 0, and `scale(.5.5)` failed with `ValueError: could not convert string to float` - thanks to @RavSinghChandan
* SVG: a transform function whose arguments have a unit, such as `rotate(45deg)`, `translate(5px, 5px)` or `scale(50%)`, is now applied instead of being silently ignored, and a `transform` given as a CSS property, in a `style` attribute or a CSS rule, as in the logo of APIAuto (`style="transform: matrix(4,0,0,4,93,749)"`), now applies and wins over the `transform` attribute - thanks to @RavSinghChandan
* SVG: CSS rules with a universal selector (`*`) or an element name (`rect`, `text`...) in a `<style>` are now applied, after presentation attributes and before class rules and inline styles, as in browsers; every SVG that matplotlib writes starts with `*{stroke-linejoin: round; stroke-linecap: butt}`, which was ignored - thanks to @RavSinghChandan
* SVG: the rules of a `<style>` inside `@media (prefers-color-scheme: dark)` no longer apply, and those for a light color scheme do, as in browsers by default, with the media queries combined with `and`, `or` and `not`, and for the `screen` media type, where browsers display an SVG; the dark-mode rules overrode the others, so the logo of overpass-turbo was drawn white on the white page - thanks to @RavSinghChandan
* SVG: the fallback paint after a `url()` reference, as in `fill="url(#missing) blue"`, is now used when the referenced gradient or pattern does not exist, instead of painting nothing - thanks to @RavSinghChandan
* SVG: the paints `context-fill` and `context-stroke` and the opacities `context-fill-opacity` and `context-stroke-opacity` are now those of the `<use>` that draws the element, or else are inherited, as from the colors set on the FPDF, instead of failing with `ValueError: unsupported color specification context-fill`; the icons of Firefox set `fill="context-fill"` on the root `<svg>` - thanks to @RavSinghChandan
* SVG: `rgb()` with an alpha from 0 to 1 or a percentage after three commas, such as the `stroke="rgb(0,0,0, 0.5)"` that Mermaid writes around the `rect` blocks of sequence diagrams, is now read like `rgba()`, instead of failing with `ValueError: invalid literal for int() with base 10: '0.5'`; an integer alpha is still read from 0 to 255 - thanks to @RavSinghChandan
* SVG: a `<use>` that references another `<use>`, as Inkscape writes a clone of a clone (e.g. in the flags of the Vatican and the British Indian Ocean Territory of mledoze/countries), or an element defined after it outside `<defs>`, is now drawn, instead of failing with `ValueError: use ... references nonexistent ref id` - thanks to @RavSinghChandan
* SVG: `oklch()` and `oklab()` colors of CSS Color 4, as in the social preview images of react-window and the favicon of styled-components, are now read and converted to sRGB, instead of failing with `ValueError: unsupported color specification` - thanks to @RavSinghChandan
* SVG: the line joins `stroke-linejoin="miter-clip"` and `"arcs"` of SVG 2, which PDF does not have, are now drawn as `miter` instead of failing with `ValueError: miter-clip is not a valid StrokeJoinStyle`; JPEXS Free Flash Decompiler writes `miter-clip` in the SVG shapes it exports - thanks to @RavSinghChandan
* SVG: a color followed by an ICC color, such as `fill="#094491 icc-color(sRGB, 0.18, 0.28, 0.42)"`, as Inkscape writes them (e.g. in the icons of Deluge and Open TV, and the logo of stlite), now uses its sRGB color, as browsers do, instead of failing with `ValueError: ... could not be interpreted as a RGB(A) hex string` - thanks to @RavSinghChandan
* SVG: the CSS font-size keywords, such as `large`, `x-small`, `larger` and `smaller`, are now read, the absolute ones on the CSS Fonts scale around `medium` (16px) and the relative ones as 1.2 times or 1/1.2 of the inherited size, instead of failing with `ValueError: Unable to parse 'large' as a length` - thanks to @RavSinghChandan
* SVG: `transform-origin` is now supported: it was ignored, so rotated or scaled shapes were drawn at the wrong place - thanks to @RavSinghChandan
* the generic font families of CSS Fonts 4, `system-ui`, `ui-sans-serif`, `ui-rounded`, `ui-serif` and `ui-monospace`, are now rendered with the matching core font in SVG text and `FPDF.write_html()`, as in the `og.svg` images of react-window, instead of failing with `KeyError: No suitable font for family='system-ui'` - thanks to @RavSinghChandan
* SVG: a root `<svg>` with `width="auto"` or `height="auto"`, as Figma writes it, for instance in the country flags of the ProtonVPN apps, is now sized as if it had no `width` or `height`, from its `viewBox`, instead of failing with `ValueError: Unable to parse 'auto' as a length` - thanks to @RavSinghChandan
* SVG: `hsl()` and `hsla()` colors are now read, with commas or space-separated, with a hue that may have an angle unit (`deg`, `grad`, `rad`, `turn`) and an alpha, as Mermaid diagrams and many stylesheets write them, instead of failing with `ValueError: unsupported color specification` - thanks to @RavSinghChandan
* SVG: `rgba(R, G, B, A)` colors, and the space-separated `rgb(R G B)` and `rgb(R G B / A)` of CSS Color 4, as in the label backgrounds of Mermaid diagrams, are now read, with the alpha as a number from 0 to 1 or a percentage, instead of failing with `ValueError` - thanks to @RavSinghChandan
* SVG: a gradient now inherits the stops and the attributes it does not set from the gradient its `href` or `xlink:href` references, as Inkscape writes every gradient, so such gradients are no longer skipped with the warning "has no valid stops" and the shapes they fill are no longer left unpainted - thanks to @RavSinghChandan
* SVG: a `stroke-dasharray` or `stroke-dashoffset` whose lengths have a unit, such as `stroke-dasharray: 3px,3px`, which Plotly writes for every dotted or dashed line, no longer fails with `ValueError: could not convert string to float` - thanks to @RavSinghChandan
* SVG: a `<circle>` without `r`, or a `<polyline>` or `<polygon>` without `points`, no longer fails with a `KeyError`; like an `<ellipse>` without radii or a `points=""`, it draws nothing, and so does a `<circle r="0">`, as the SVG specification says - thanks to @RavSinghChandan
* SVG: `em` and `ex` lengths in a `<rect>`, `<circle>`, `<ellipse>` or `<line>`, such as `width="2em"`, are now relative to the font size of the shape, as in CSS, also in a `<clipPath>` or `<defs>`, with `font-size="inherit"`, or drawn by a `<use>` that sets a font size, instead of failing with `ValueError: ... uses unsupported relative length em` - thanks to @RavSinghChandan
* SVG: the `x` and `y` of a `<use>`, also in a `<clipPath>`, are now read as lengths, so that `x="10px"` or `y="1mm"` no longer fails with `ValueError: could not convert string to float` - thanks to @RavSinghChandan
* SVG: a `<line>` without `x1`, `y1`, `x2` or `y2` no longer fails with a `KeyError`; a missing coordinate is 0, as in the SVG specification, so the ticks of D3 axes, written as `<line y2="6">`, are drawn - thanks to @RavSinghChandan
* SVG paths and `PaintedPath.arc_to()` no longer fail with `ValueError: math domain error` for an arc whose radii are just too small to reach its end point - thanks to @RavSinghChandan
* SVG: a style declaration with `!important`, as Mermaid writes the `style` of each node, is now read instead of failing with `ValueError: unsupported color specification`, and an `!important` declaration of a `<style>` rule wins over a normal `style` attribute, as in CSS - thanks to @RavSinghChandan
* SVG: a gradient `<stop>` without an `offset`, as in the Hugging Face logo and pipeline diagram on spaCy's website, is now read with offset 0, the initial value in the SVG specification, instead of being skipped with a warning, which left the gradient with a stop missing - thanks to @RavSinghChandan
* SVG: `currentColor` and `inherit` are now read regardless of case, like the color keywords, so `fill="currentcolor"`, as in the Font Awesome icons of many web pages, no longer fails with `ValueError: unsupported color specification currentcolor` - thanks to @RavSinghChandan
* SVG: an `<image>` whose `x`, `y`, `width` or `height` has a unit no longer fails - thanks to @RavSinghChandan
* SVG: black or gray text no longer fails with an `AssertionError` when it is in a `<tspan>` that has its own style, as in every text written by Inkscape: the check on the text color left out `DeviceGray`, the color fpdf2 uses for black and gray - thanks to @RavSinghChandan
* SVG: `stroke-width` and `stroke-dasharray` now accept percentages of the diagonal of the viewport: they raised a `ValueError` - thanks to @RavSinghChandan
* SVG: a relative `font-size` in `em`, `ex` or `%` is now resolved against the inherited font size - thanks to @RavSinghChandan
* SVG: an element or group with `display="none"`, set as an attribute, in its `style` or by a CSS class, such as a hidden Inkscape layer, is no longer drawn, and neither is a hidden root `<svg>`, `<tspan>` or element referenced by a `<use>`; an element inside a hidden group can still be drawn by a `<use>` - thanks to @RavSinghChandan
* `SVGObject.from_file()` reads a file in the encoding it declares, such as `<?xml version="1.0" encoding="iso-8859-1"?>`, like `FPDF.image()` does, instead of always decoding it as UTF-8, which failed with a `UnicodeDecodeError`; an `encoding` given explicitly is still used - thanks to @RavSinghChandan
* SVG: a `width` or `height` in `em` or `ex` on the root `<svg>`, such as the `width="1em" height="1em"` of icon sets, is now relative to its font size, 16px by default as in browsers, instead of failing with `ValueError: 1em uses unsupported relative length em` - thanks to @RavSinghChandan
* SVG: a `light-dark()` color, as in the icons of the Zensical documentation theme, is now read as its first, light color, which is the one CSS uses when no `color-scheme` is set, instead of failing with `ValueError: unsupported color specification` - thanks to @RavSinghChandan
* SVG: text with a character that a core font such as Helvetica does not have, for example `–`, `€` or `→`, now raises the same `FPDFUnicodeEncodingException` as `FPDF.cell()`, which suggests a Unicode font, instead of a `KeyError` - thanks to @RavSinghChandan
* SVG: an image without an `xmlns` declaration no longer fails with `ValueError: substring not found` when it contains a tag that is not supported, such as `<title>` or `<script>`; the tag is skipped with a warning, as in an image that declares the namespace - thanks to @RavSinghChandan
* `FPDF.text()` raises a clear `ValueError` for a NaN or infinite `x` or `y`, like `FPDF.set_xy()`, instead of writing `nan` or `inf` into the page, which is not a valid PDF number - thanks to @RavSinghChandan
* SVG: `clip-path="none"`, as written by Inkscape, no longer fails with an `AssertionError`, and a `url(#id)` reference to a clip path whose id contains a `-` or a `.`, or that is quoted, now finds that clip path, instead of failing with a `KeyError` or clipping with another one whose id is the part before the `-` or `.` - thanks to @RavSinghChandan
* SVG: a `<path>` with empty path data, `d=""`, as written by PyMuPDF or ezdxf, is now handled like a `<path>` without `d`, instead of failing with `ValueError: Path does not start with move item`; SVG says such a path is not rendered - thanks to @RavSinghChandan
* SVG: definitions in a `<defs>` nested in another `<defs>`, as in some Inkscape files, are now read, instead of being ignored with a warning, which made the elements that reference them fail with a `KeyError` - thanks to @RavSinghChandan
* embed name-keyed CFF-based OpenType fonts as bare CFF programs (`CIDFontType0` with `FontFile3` of subtype `CIDFontType0C`), like CID-keyed ones, instead of declaring their OpenType font program as TrueType font program (`CIDFontType2` with `FontFile2`), which does not conform to the PDF specification; the encoding CMap of CFF fonts now has `/CMapType 1` and declares the same character collection (`CIDSystemInfo`) as its CIDFont, also in encrypted documents, as required by PDF/A - _cf._ [issue #2147](https://github.com/py-pdf/fpdf2/issues/2147)
* SVG: a `<clipPath>` made of a `<use>` that references a shape or a path, and a `<clipPath>` placed outside `<defs>`, as Adobe Illustrator writes them, are now used by the elements that reference them, instead of being ignored with a warning, which made those elements fail with a `KeyError`. A `<path>` in a `<clipPath>` now clips too, instead of being drawn as an invisible path - thanks to @RavSinghChandan
* documentation: ten code examples that failed when run as written now work with fpdf2 2.9.0: `fpdf.drawing.gray8` (moved to `fpdf.drawing_primitives`), `PDFICCProfileObject` (now `PDFICCProfile`) and an undefined `icc_file`, `TableBorderStyle`/`TableCellStyle` imported from `fpdf.table` and a custom `TableBordersLayout` built with a lambda instead of a subclass, `LinearGradient`/`RadialGradient` given a `pdf` argument they no longer take, `ink_annotation(contents=...)` instead of `text=...`, two examples without `add_page()` and an unclosed `<p>` in the ToC example; the `FlexTemplate` example also lost a stray `:` that made it invalid Python
* `FPDF()` and `convert_unit()` raise `ValueError: Unit must be a positive number` for a numeric `unit` of zero or below, NaN or infinity, instead of a `ZeroDivisionError` or an unrelated error about the bottom margin - thanks to @RavSinghChandan
* Make SVG unit test collection deterministic, enabling parallel test runs with `pytest-xdist` - _cf._ [PR #2097](https://github.com/py-pdf/fpdf2/pull/2097) - thanks to @gringus
* SVG: a `<use>` of a `<symbol>` that sets no `width` or `height` now takes 100% of the viewport, as in browsers, instead of the size of the `viewBox`; percentages are also read - thanks to @RavSinghChandan
* `FPDF.add_page()` raises a clear `ValueError` for a negative `duration`, like it does for `label_start` below 1, instead of writing an invalid `/Dur` value into the PDF - thanks to @RavSinghChandan
* `FPDF.rect()` rounds the corners named in `round_corners`: `TOP_LEFT` rounded the top right corner, `BOTTOM_LEFT` the bottom right one, and so on; the example of the documentation also passed `("BOTTOM_RIGHT")` instead of a tuple - thanks to @RavSinghChandan
* `FPDF.rect()` now clamps a rounded rectangle's `corner_radius` to half its shorter side; previously, an oversized radius was divided by that side and became too small
* `FPDF.write_html()` handles an invalid percentage width, such as `width="x%"`, on `<table>`, `<td>`, `<th>` and `<hr>` like any other invalid width, instead of raising `ValueError: could not convert string to float` - thanks to @RavSinghChandan
* `FPDF.table()` raises a clear `ValueError` for a negative `gutter_height` or `gutter_width`, instead of silently drawing rows or columns on top of each other; `FPDF.write_html()` ignores a negative `<table cellspacing>`, like browsers do - thanks to @RavSinghChandan
* `FPDF.add_link()` and `FPDF.set_link()` raise a clear `ValueError` for a negative `page` other than -1 (the current page), instead of silently pointing the link to a page counted from the end of the document - thanks to @RavSinghChandan
* `FPDF.set_font()` and `FPDF.set_font_size()` raise `ValueError: Font size must be zero or a positive number` for a negative size, like `set_line_width()` does for a negative width, instead of writing a negative font size: text was mirrored and each line of `multi_cell()` moved up the page, above the top margin; `FPDF.write_html()` ignores a negative `<font size>` or CSS `font-size`, like browsers - thanks to @RavSinghChandan
* `FPDF.set_margins()`, `FPDF.set_left_margin()`, `FPDF.set_top_margin()` and `FPDF.set_right_margin()` raise a clear `ValueError` for a negative margin, like `FPDF.set_auto_page_break()` does for the bottom one, instead of writing text off the page - thanks to @RavSinghChandan
* `FPDF.text_columns()` raises a clear `ValueError` for a negative `gutter`, like it does for `ncols` below 1, instead of silently laying out overlapping columns whose text is printed on top of each other - thanks to @RavSinghChandan
* `FPDF.table()` raises a clear `ValueError` for a `width` or a single `col_widths` that is zero or negative, or a negative value in `col_widths`, instead of failing with an unrelated "Not enough horizontal space to render a single character" error - thanks to @RavSinghChandan
* `FPDF.set_font()`, `FPDF.set_font_size()` and `FPDF.set_stretching()` also raise their `ValueError` for NaN or infinity, instead of writing `nan Tz` or an infinite font size into the page, which is not a valid PDF number; `FPDF.write_html()` ignores an infinite `<font size>`, like a negative one - thanks to @RavSinghChandan
* `FPDF.set_line_width()` and `FPDF.set_dash_pattern()` also raise their `ValueError` for NaN or infinity, instead of writing `nan w` or an infinite dash length into the page, which is not a valid PDF number - thanks to @RavSinghChandan
* `FPDF.set_page_background()` raises a clear `ValueError` for a color tuple with a component outside [0, 255] or with neither 1 nor 3 values, like `FPDF.set_fill_color()` does, instead of failing only on the next `add_page()` (with a misleading `color component -1` message for 2 values, or a `TypeError` for 4) - thanks to @RavSinghChandan
* `FPDF.set_char_spacing()` raises a clear `ValueError` for NaN or infinity, instead of writing `nan Tc` into the page, which is not a valid PDF number; negative spacing is still allowed - thanks to @RavSinghChandan
* `FPDF.set_margins()`, `FPDF.set_left_margin()`, `FPDF.set_top_margin()`, `FPDF.set_right_margin()` and `FPDF.set_auto_page_break()` also raise their `ValueError` for a NaN or infinite margin, instead of writing `nan` coordinates for every cell into the page - thanks to @RavSinghChandan
* SVG: the rules of a `:root` selector are now applied, so that the CSS custom properties declared there can be used with `var()` - thanks to @RavSinghChandan
* `FPDF.write_html()` also handles a NaN or infinite percentage width, such as `<th width="nan%">`, like any other invalid width, instead of writing `nan` coordinates into the page - thanks to @RavSinghChandan
* SVG images read a NaN or infinite gradient coordinate, such as `<linearGradient x1="nan">`, as 0 with a warning, like any other invalid coordinate, instead of writing `/Coords [nan 0 1 0]` into the PDF, which is not a valid PDF number - thanks to @RavSinghChandan
* `GraphicsStyle.stroke_dash_pattern` and `GraphicsStyle.stroke_dash_phase` raise a clear `ValueError` for NaN or infinity, so an SVG `stroke-dasharray="nan 2"` or `stroke-dashoffset="inf"` no longer writes `[nan 2] 0 d` into the page, which is not a valid PDF number - thanks to @RavSinghChandan
* SVG images raise a clear `ValueError` for a NaN or infinite `stroke-miterlimit`, like they do for one below 1, instead of writing `/ML nan` into the PDF, which is not a valid PDF number - thanks to @RavSinghChandan
* SVG images raise `ValueError: invalid viewBox` for a `viewBox` with a NaN or infinite value, like they do for a negative width or height, instead of writing `nan` coordinates into the page - thanks to @RavSinghChandan
* `FPDF.table()` also raises its `ValueError` for a NaN or infinite `width`, `col_widths`, `gutter_height` or `gutter_width`, instead of writing `nan` coordinates into the page - thanks to @RavSinghChandan
* `FPDF.text_columns()` also raises its `ValueError` for a NaN or infinite `gutter`, instead of silently dropping all the text after the first line - thanks to @RavSinghChandan
* `FPDF.add_page()` also raises its `ValueError` for a NaN or infinite `duration`, instead of writing `/Dur nan` or `/Dur inf` into the page, which is not a valid PDF number - thanks to @RavSinghChandan
* `FPDF.add_page()` and `FPDF.set_page_label()` also raise their `ValueError` for a NaN or infinite `label_start`, instead of writing `/St nan` or `/St inf` into the page labels, which is not a valid PDF number - thanks to @RavSinghChandan
* `FPDF.rect()` raises a clear `ValueError` for a NaN or infinite `corner_radius` with `round_corners`, instead of `cannot convert float NaN to integer` - thanks to @RavSinghChandan
* `FPDF.arc()` and `FPDF.solid_arc()` raise a clear `ValueError` for a zero, NaN or infinite axis, or a NaN or infinite angle, instead of a `ZeroDivisionError` or `cannot convert float NaN to integer` - thanks to @RavSinghChandan
* `FPDF.link()`, `FPDF.text_annotation()` and the other annotation methods raise a clear `ValueError` for a NaN or infinite position or size, instead of writing `/Rect [nan ...]` into the page, which is not a valid PDF number - thanks to @RavSinghChandan
* `FPDF.write_html()` ignores a NaN or infinite `line-height` on `<p>`, `<ul>` and `<ol>`, like an invalid one, instead of hanging forever for `inf` or dropping the list items for `nan` - thanks to @RavSinghChandan
* `FPDF.set_x()`, `FPDF.set_y()` and `FPDF.set_xy()` raise a clear `ValueError` for a NaN or infinite coordinate, instead of writing `nan` or `inf` into the page, which is not a valid PDF number - thanks to @agustin18
* `FPDF.rect_clip()` and `FPDF.elliptic_clip()` restore the font state when the context exits, so text rendered after the clip is no longer dropped - _cf._ [issue #2123](https://github.com/py-pdf/fpdf2/issues/2123) - thanks to @agustin18
* `Template.split_multicell()` and `FlexTemplate.split_multicell()` measure the element width in the unit of the template document, instead of always in millimeters: with `unit="pt"` the returned lines were almost three times wider than the element, and with `unit="in"` it failed with "Not enough horizontal space to render a single character"
* `FPDF.dashed_line()` now restores the dash pattern set with `FPDF.set_dash_pattern()`, instead of leaving the lines solid - thanks to @RavSinghChandan
* [`FPDF.image()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.image): with `keep_aspect_ratio=True` and `x` set to `"C"`, `"R"` or `"L"`, an image narrower than the given box is now aligned on the page like any other image, instead of being shifted right by half of the unused width (it could even go past the right page edge) - _cf._ [issue #2131](https://github.com/py-pdf/fpdf2/issues/2131)
* SVG paths and `PaintedPath.arc_to()` omit an elliptical arc whose end point is its start point, as the SVG specification requires, instead of raising `ZeroDivisionError` - thanks to @RavSinghChandan
* `FPDF.ink_annotation()` raises a clear `ValueError` for a NaN or infinite point in `coords`, instead of writing it into `/InkList`, which is not a valid PDF number - thanks to @RavSinghChandan
* `FPDF.bezier()` raises a clear `ValueError` for a NaN or infinite coordinate, instead of writing `nan` or `inf` into the page, which is not a valid PDF number - thanks to @agustin18
* `FPDF.line()`, `FPDF.polyline()`, `FPDF.polygon()`, `FPDF.ellipse()` and `FPDF.circle()` raise a clear `ValueError` for NaN or infinite coordinates or sizes, instead of writing `nan` or `inf` into the page, which is not a valid PDF number - thanks to @agustin18
* `FPDF.rect_clip()` and `FPDF.elliptic_clip()` also close the graphics state and restore the font state when the context block raises an exception - thanks to @agustin18
* `RadialGradient` raises a clear `ValueError` for a negative, NaN or infinite circle radius, instead of writing it into the shading `/Coords`, where the PDF specification requires radii of zero or more - thanks to @RavSinghChandan
* `LinearGradient` and `RadialGradient` raise a clear `ValueError` for `bounds` outside [0, 1], decreasing or NaN, instead of writing them into the shading function, where the PDF specification requires increasing values within its domain - thanks to @RavSinghChandan
* `FPDF.link()`, `FPDF.ink_annotation()` and the other annotation methods raise a clear `ValueError` for a negative, NaN or infinite `border_width`, instead of writing `/Border [0 0 nan]` into the page - thanks to @RavSinghChandan
* SVG: a percentage in the `x`, `y`, `width`, `height`, `rx` or `ry` of a `<rect>`, the `cx`, `cy` or `r` of a `<circle>`, the `cx`, `cy`, `rx` or `ry` of an `<ellipse>`, or the `x1`, `y1`, `x2` or `y2` of a `<line>` is now a percentage of the viewport, as in the SVG specification: the `<rect width="100%" height="100%">` background that `python-barcode` and draw.io write was drawn 100 units wide and high, so it covered more than the barcode of the [Code 128 example](https://py-pdf.github.io/fpdf2/Barcodes.html#code128), and a percentage in the other shapes failed with `ValueError` - thanks to @RavSinghChandan
* `FPDF.rect_clip()`, `FPDF.elliptic_clip()` and `FPDF.round_clip()` raise a clear `ValueError` for NaN or infinite coordinates or dimensions, instead of writing them into the page, which is not a valid PDF number - thanks to @agustin18
* `FPDF.image()` raises a clear `ValueError` for a NaN or infinite `x`, `y`, `w` or `h`, instead of writing `nan` or `inf` into the page, which is not a valid PDF number - thanks to @agustin18
* Add image validation to properly reject EPS images.
* Count newly rendered SVG pattern tiles toward the SVG complexity limit.
* `FPDF.add_link()` and `FPDF.set_link()` now require a finite numeric `zoom` or the default `"null"` value, preventing invalid zoom strings from altering the generated PDF structure.
* Reject Windows UNC and device paths when loading images, including images referenced from HTML and SVG, to prevent a resource access policy bypass.
* `FlexTemplate.parse_json()` now reads a short color such as `#f00` as red: it was silently drawn blue-green - thanks to @RavSinghChandan
* `FPDF.write_html()`: a comment in the text of a table cell, such as `<td>a<!-- note -->b</td>`, no longer raises `NotImplementedError: Unsupported nested HTML tags inside <td> element`; like in browsers, the comment is not shown and the text of the cell goes on
* `Template.parse_csv()` and `Template.parse_json()` now skip the byte order mark of a UTF-8 file, as Excel writes it: the name of the first CSV element started with it, so that element could not be set, and a JSON file failed with `JSONDecodeError` - thanks to @RavSinghChandan
* [text columns](https://py-pdf.github.io/fpdf2/TextColumns.html): `.image()` called with only a `width` no longer fails with `UnboundLocalError: cannot access local variable 'native_w'`, and an image inserted with only a `height` is no longer distorted: the other dimension is now calculated from the image ratio, as `FPDF.image()` does
* files embedded with `FPDF.embed_file()` or attached with `FPDF.file_attachment_annotation()` are now listed in the `/EmbeddedFiles` name tree sorted by name, as the PDF specification requires, instead of in the order they were added - thanks to @RavSinghChandan
* `FPDF.table()`: a `TableSpan.COL` placeholder after a cell with a `colspan` in the same row now widens the cell before it: it widened another cell, or failed with `FPDFException: Invalid location for TableSpan.COL placeholder entry`
* `Template.parse_csv()` and `FlexTemplate.parse_csv()` now skip blank lines and rows of empty fields, as spreadsheets export, instead of failing with `FPDFException: Mandatory value 'name' missing in csv data` - thanks to @RavSinghChandan
* `FPDF.write_html()` now ends a `<td>` or `<th>` without its end tag, which is optional in HTML, at the start of the next cell or row, or at the end of its row or table, as browsers do: such an empty cell was dropped, shifting the next cells of its row, and text after the table failed with `IndexError: list index out of range`, or with `NotImplementedError: Unsupported nested HTML tags inside <td> element`
* `FPDF.image()` now draws a palette image whose palette is in RGBA, such as the one that `Image.quantize()` gives to an RGBA image, in its colors, keeping the alpha of its palette as transparency, instead of shifting its colors as if the palette were in RGB, and no longer fails with `TypeError: a bytes-like object is required, not 'tuple'` for a TIFF image in mode `PA`
* the names of destinations set with `FPDF.set_link(name=...)` are now always sorted in the PDF, as the PDF specification requires: one that is the start of another (`part` and `part #1`), and any of them in an encrypted document, could be misplaced, so that a PDF reader relying on this order could miss them
* `FPDF.multi_cell(markdown=True)`: the indentation of unordered lists, `FPDF.MARKDOWN_BULLET_INDENT`, is now in mm in any document unit. It was 10 cm with `unit="cm"`, and `unit="in"` failed with `FPDFException: Not enough horizontal space to render a single character`
* `FPDF.image()` now draws a 1-bit image, such as a black and white scan or a QR code made with `qrcode`, correctly when `FPDF.set_image_filter()` was called with `FlateDecode` (a regression of v2.7.0) or `LZWDecode`, or when `AUTO` falls back to `FlateDecode` because Pillow has no `libtiff`: it was drawn as noise, as it was written with the decode parameters of `CCITTFaxDecode`. With `DCTDecode`, the samples of such an image are now declared with the 8 bits they have in a JPEG, instead of 1, and `JPXDecode` no longer fails with `OSError: broken data stream when writing image file` - thanks to @mislam09
* `FPDF.image()` now ignores an ICC profile that does not match the colors of its image, such as the RGB profile that Pillow keeps when converting an image with `.convert("L")`. A grayscale and an RGB image sharing such a profile were written with the same number of color components, so that one of them was drawn as noise
* `FPDF.image()` now draws a CMYK image in its colors when it is stored as a JPEG with `FPDF.set_image_filter("DCTDecode")`, instead of drawing its negative: Pillow inverts the values of a CMYK image when saving it as a JPEG. This affected Pillow images, TIFF files, and JPEG files resized with `dims`
* named destinations, such as those of `FPDF.set_link(name=...)` and of the `id` of an element in `FPDF.write_html()`, now open the right page when `insert_toc_placeholder(..., allow_extra_pages=True)` adds pages to the table of contents: only the links made with `FPDF.add_link()` were updated
* text is now filled again after setting [`FPDF.text_mode`](https://py-pdf.github.io/fpdf2/TextStyling.html#text_mode) back to `FILL`, instead of being drawn with the previous text mode
* [`FPDF.local_context()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.local_context) now applies the `char_spacing` and `font_stretching` settings, that it accepted but ignored. Both are also kept in a local context after an automatic page break
* [`FPDF.table()`](https://py-pdf.github.io/fpdf2/Tables.html) now renders numeric cell values: a cell set to `0` is no longer left empty and other numbers no longer raise `AttributeError`
* `FPDF.multi_cell()` and tables with a `link`, and `TableOfContents`: the clickable area of a justified line, the default alignment, now covers the whole line, instead of ignoring the space added between the words and stopping before the end of the text
* `FPDF.insert_toc_placeholder()`: the table of contents is now laid out for the format of its page, when it was given to `FPDF.add_page(format=...)`, instead of the default format of the document: on a smaller page, it was drawn outside of the page - thanks to @FayazNoor
* [`FlexTemplate`](https://py-pdf.github.io/fpdf2/fpdf/template.html#fpdf.template.FlexTemplate) now renders numeric values of text elements: `0` is no longer left blank and other numbers no longer raise `AttributeError`
* [`FPDF.text_columns()`](https://py-pdf.github.io/fpdf2/TextColumns.html) now accepts `gutter=0`: it was silently replaced by the default of 10
* `FPDF.write_html()` no longer drops the text at the end of the HTML when it has an `&` in its last word, as in `write_html("I love R&D")`, which wrote nothing at all
* `FPDF.start_section()`: the bookmark of a section whose title does not fit on the page now opens the next page, where the title is, instead of the bottom of the previous one, and this new page keeps the orientation and format of the previous one
* `FPDF.image()` now keeps the transparency of a RGB, grayscale or black & white PNG without alpha channel that makes one color transparent (`tRNS` chunk), as PNG optimizers write them: the transparent pixels were drawn with that color
* [`FPDF.use_font_face()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.use_font_face), and so tables and styled section titles, no longer drop the underline and strikethrough of the current font: they stayed off for all the text written afterwards
* reading `template[name]` for an element without a default text, such as one with an empty `text` column in a CSV file, now returns `None` instead of raising `KeyError: 'text'`
* `FPDF.write_html()` no longer loses the bullet or number, and the indentation, of a list item that starts with a paragraph, `<li><p>...</p></li>`, as Markdown libraries generate for lists with blank lines between the items
* text shaping: text can now be copied, searched and read aloud when the font draws a letter with several glyphs, such as Arabic and Urdu letters with separate dots, or Hindi and Khmer vowels: it came out with spaces and control characters inside of words. Those glyphs now have an `/ActualText` - _cf._ [issue #2270](https://github.com/py-pdf/fpdf2/issues/2270) - thanks to @Rachi40
### Changed
* Tables now raise `FPDFException` when a row exceeds 1,000 columns, counting columns spanned by merged cells. This limit also applies to HTML tables - _cf._ [PR #2488](https://github.com/py-pdf/fpdf2/pull/2488) - thanks to @andersonhc
* `TableOfContents` renders about three times faster: the dots between a title and its page number are no longer added and measured one by one. It also no longer hangs with a font whose dot has no width - thanks to @ItsLimitlezz
* `FPDF.multi_cell()`, `FPDF.write()`, `FPDF.write_html()` and text regions lay out text faster (about twice as fast for plain paragraphs): line breaking no longer measures the whole current line again for every character it adds, unless text shaping is enabled - thanks to @felipe1fan
* `FPDF.write_html()` is a lot faster for long documents, 2 s instead of 30 s for 4000 paragraphs: it no longer goes through all the previous paragraphs again for every new one - thanks to @ItsLimitlezz
* Moved page label resolution into `PDFPageLabel` and shared the logic for creating labels between `FPDF.add_page()` and `FPDF.set_page_label()` - _cf._ [PR #2234](https://github.com/py-pdf/fpdf2/pull/2234) - thanks to @heharsabrina
* Built-in `TableCellFillMode` values now use the same `CellFillProtocol` as custom fill modes - _cf._ [PR #2236](https://github.com/py-pdf/fpdf2/pull/2236) - thanks to @heharsabrina

## [2.9.0] - 2026-10-29
### Added
* support for `transform`, `style`, `opacity`, and `preserveAspectRatio="none"` on SVG `<image>` tags - _cf._ [issue #537](https://github.com/py-pdf/fpdf2/issues/537) - thanks to @agustin18
* support for colored and uncolored tiling patterns with `FPDF.create_pattern()` and `FPDF.use_pattern()`, including SVG `<pattern>` elements and pattern fills and strokes on referenced `<use>` shapes - _cf._ [issue #790](https://github.com/py-pdf/fpdf2/issues/790) - thanks to @andersonhc
* support for unordered lists in `multi_cell(markdown=True)`, using `*`, `-` or `+` as bullet markers - _cf._ [issue #654](https://github.com/py-pdf/fpdf2/issues/654) - thanks to @chaosreload
* documentation on [generating rMQR Codes](https://py-pdf.github.io/fpdf2/Barcodes.html#rmqr-code) - thanks to @Lucas-C
* Python 3.15 is now officially supported - thanks to @andersonhc
* Unicode font detection and enhanced error handling: when text cannot be encoded with the current font, the `FPDFUnicodeEncodingException` message now identifies the Unicode script (Cyrillic, Arabic, Chinese, etc.) and suggests a suitable font available on the system, via the new internal `UnicodeFontManager` - _cf._ [PR #1563](https://github.com/py-pdf/fpdf2/pull/1563) - thanks to @otreci4sgelt0nas
### Fixed
* `None` values in PDF dictionaries are serialized as `null` instead of an invalid Python literal - _cf._ [PR #1980](https://github.com/py-pdf/fpdf2/pull/1980) - thanks to @agustin18
* Homogeneous arrays of PDF string and name objects use their PDF serialization, including encryption when applicable - _cf._ [PR #2004](https://github.com/py-pdf/fpdf2/pull/2004) - thanks to @xiehuanyi and @andersonhc
* PDF dates pad years below 1000 to four digits - _cf._ [PR #2005](https://github.com/py-pdf/fpdf2/pull/2005) - thanks to @xiehuanyi
* Corrected the `text_columns` API documentation link in the English tutorial and 10 translations - _cf._ [PR #2039](https://github.com/py-pdf/fpdf2/pull/2039) - thanks to @ryanlcruz
* `FPDF.set_display_mode()` rejects infinite numeric zoom values instead of writing invalid PDF numbers.
* Page-count aliases honor center and right alignment with core fonts when text shaping is enabled.
* 16-bit grayscale images, like 16-bit grayscale PNG files, are scaled down to 8 bits instead of being converted to RGBA, which made every value above 255 white, and keep the transparency of their tRNS color key - thanks to @wleeaf
* Docstrings of `PaintedPath.line_relative()`, `horizontal_line_relative()`, `vertical_line_relative()` and `Action` name their arguments as the signatures do (`dx`, `dy`, `next_action`) - thanks to @mmporong
* Tables inside `FPDF.unbreakable()` are replayed with their rows and cells intact when the block is moved to a new page - _cf._ [issue #1230](https://github.com/py-pdf/fpdf2/issues/1230) - thanks to @alphaZytx
* `FPDF.table()` raises a clear `ValueError` naming the column when `text_align` is a tuple with fewer values than the table has columns, like it does for `col_widths`, instead of an `IndexError` - thanks to @RavSinghChandan
* `FPDF.table()`: a cell with a `colspan` below 1 spans one column, like a `rowspan` below 1 already spans one row, instead of raising `ZeroDivisionError` or `FPDFException` or breaking the column layout - thanks to @RavSinghChandan
* Synchronize `font_style` and `emphasis` setters with font selection and state tracking - _cf._ [issue #1223](https://github.com/py-pdf/fpdf2/issues/1223) - thanks to @agustin18
* `FPDF.table()` raises `ValueError: ... is not a valid TableBordersLayout` for an unknown `borders_layout` name, like it does for `cell_fill_mode` and `v_align`, instead of a bare `AttributeError` - thanks to @RavSinghChandan
* `FPDF.set_font()` and `FPDF.add_font()` treat a repeated style letter as the same style: `style="BB"` is bold, instead of raising `FPDFException: Undefined font: helveticaBB` - thanks to @RavSinghChandan
* Document outlines count all visible descendants and link siblings by parent, retaining bookmarks when the hierarchy starts below the top level. - thanks to @xiehuanyi
* Annotation colors and border widths are serialized as PDF numbers without exponent notation. - thanks to @xiehuanyi
* Checksums for compressed embedded files are calculated from the original file bytes, as required by the PDF specification. - thanks to @xiehuanyi
* Repeated annotation flags no longer change unrelated flag bits; annotation flags are combined with bitwise OR. - thanks to @xiehuanyi
* `FPDF.ink_annotation()` raises a clear `ValueError` for an empty `coords` sequence, instead of `ValueError: min() iterable argument is empty` - _cf._ [issue #2072](https://github.com/py-pdf/fpdf2/issues/2072) - thanks to @agustin18
* SVG images with a zero width or height disable rendering instead of using viewport dimensions. - thanks to @xiehuanyi
* `FPDF.write_html()` uses the first available font of a `<font face>` list, like browsers, as in `face="Arial, Helvetica, sans-serif"`, with the generic `serif`, `sans-serif` and `monospace` families rendered by the core fonts, instead of raising `FPDFException: Undefined font` - thanks to @RavSinghChandan
* SVG gradient `stop-opacity` accepts percentages, clamps out-of-range values to 0-1, and combines with the color's alpha channel instead of replacing it. - thanks to @xiehuanyi
* SVG basic-shape coordinates and corner radii now accept absolute length units. - thanks to @xiehuanyi
* SVG transforms accept numbers written in scientific notation, such as `scale(1e-3)`, instead of silently ignoring the transform. - thanks to @xiehuanyi
* SVG gradient stops honor inline `style` declarations of `stop-opacity` over the corresponding presentation attribute. - thanks to @xiehuanyi
* SVG length and angle attributes accept scientific notation, such as `width="1e2pt"`, instead of raising `ValueError`. - thanks to @xiehuanyi
* Floating-point numbers in PDF arrays, dictionaries and destinations are written without exponent notation, preserving their values and allowing very small numeric zoom factors to be read correctly. - thanks to @xiehuanyi
* SVG byte strings and `BytesIO` inputs accept a UTF-8 BOM and XML whitespace after `<svg` or `<?xml`, instead of being sent to the raster image loader. - thanks to @xiehuanyi
* SVG import: a `<polygon>` or `<polyline>` whose `points` has an error (an invalid coordinate or an odd number of them) is drawn up to the last complete point before it, and one with empty `points` draws nothing, as the SVG specification says, instead of raising `IndexError` - thanks to @RavSinghChandan
* `FPDF.write_html()` ignores an unsupported `align` value on `<td>`, `<th>` and `<tr>`, such as `middle`, like it already does for `<p>`, instead of raising `ValueError` - thanks to @RavSinghChandan
* `FPDF.regular_polygon()` raises `ValueError: 'numSides' parameter must be equal or greater than 1` for `numSides` below 1, instead of silently writing a path with no points (a bare `h S`, which closes a path that was never started) - thanks to @RavSinghChandan
* Bulleted text-column paragraphs now honor their top margins, indented paragraphs retain the column's right boundary, and HTML list items honor their `TextStyle.t_margin` - based on [PR #1218](https://github.com/py-pdf/fpdf2/pull/1218) - thanks to @andersonhc and @gmischler
* `FPDF.text_columns()` raises a clear `ValueError` for `ncols` below 1, like `insert_toc_placeholder()` does for `pages`, instead of a `ZeroDivisionError` or an unrelated `Not enough horizontal space` error when rendering - thanks to @RavSinghChandan
* `FPDF()` and `FPDF.add_page()` raise `FPDFPageFormatException: Width and height must be positive numbers` for a page `format` whose width or height is zero or negative, such as `(0, 0)`, instead of writing a page with an empty or inverted `/MediaBox` - thanks to @RavSinghChandan
* `FPDF.write_html()` now supports CSS length units (`px`, `pt`) and surrounding whitespace in dimension attributes for `<table>`, `<td>`, `<th>`, `<hr>`, and `<img>` elements without raising `ValueError` - thanks to @agustin18
* `FPDF.write_html()` reads a CSS `font-size` on `<font>` with its unit, like browsers, as in `style="font-size: 14pt"` or `"12px"`, instead of silently ignoring it; a number without a unit is still in points - thanks to @RavSinghChandan
* `FPDF.write_html()` supports `<ul type="square">`, the third standard HTML bullet type, instead of raising `NotImplementedError`: Unicode fonts use ▪ and core fonts fall back to the bullet - thanks to @RavSinghChandan
* `FPDF.write_html()` accepts the `<ul type>` keywords in any case, like browsers: `<ul type="CIRCLE">` and `<ul type="Square">` no longer raise `NotImplementedError` - thanks to @RavSinghChandan
* `FPDF.write_html()` supports `<ul type="none">`, rendering the list items without a marker like browsers do, instead of raising `NotImplementedError` - thanks to @RavSinghChandan
* `FPDF.write_html()` keeps the default bullet for an empty or unknown `<ul type>`, such as `type=""` or a misspelled `type="disk"`, like browsers and like `<ol>` already does, instead of raising `NotImplementedError` - thanks to @RavSinghChandan
* SVG import: color keywords are case-insensitive (`fill="RED"`), and `fill` / `stroke` accept `transparent`, painting nothing like `none`, instead of raising `ValueError` - thanks to @RavSinghChandan
* `FPDF.write_html()` accepts css `rgb(R, G, B)` colors, and colors with surrounding spaces, in `color` and `bgcolor` attributes instead of raising `ValueError` - thanks to @RavSinghChandan
* `FPDF.write_html()` accepts a legacy HTML color of six hex digits without the leading `#`, like browsers do, as in `bgcolor="eeeeee"` or `<font color="ff0000">`, instead of raising `ValueError` - thanks to @RavSinghChandan
* `FPDF.write_html()` ignores `color="transparent"` and `bgcolor="transparent"` like browsers, keeping the inherited text or background color, instead of raising `ValueError` - thanks to @RavSinghChandan
* `FPDF.write_html()` ignores an invalid CSS `color` on a heading, like browsers, as in `<h1 style="color: nope">`, keeping the `color` attribute or the heading's default color, instead of raising `ValueError` - thanks to @RavSinghChandan
* `FPDF.write_html()` no longer raises `IndexError` on an `<ol type="a">` or `<ol type="A">` list with more than 26 items: like browsers, letters continue with `aa`, `ab`... and a `start` below 1 shows as a number - thanks to @RavSinghChandan
* `FPDF.write_html()` numbers an `<ol>` with an unknown `type`, such as `type="disc"`, as 1, 2, 3, like browsers, instead of raising `NotImplementedError` - thanks to @RavSinghChandan
* `FPDF.write_html()` supports `<li value="N">` in ordered lists: like browsers, the item is numbered N and the following ones continue from it - thanks to @RavSinghChandan
* `FPDF.write_html()` no longer raises `KeyError: 'href'` on an `<a>` element without an `href` attribute, such as a named anchor (`<a name="intro">`); its text is rendered as plain text - thanks to @RavSinghChandan
* `FPDF.set_display_mode()` raises `FPDFException: Incorrect zoom display mode` for a negative or non-numeric `zoom`, such as `-50` or `None`, like it does for an unknown zoom name, instead of writing an invalid `/OpenAction` zoom or failing later in `output()` - thanks to @RavSinghChandan
* `FPDF.write_html()` no longer warns about a missing end tag for the HTML void elements `<meta>`, `<link>`, `<col>`, `<wbr>`, `<input>`, `<base>`, `<area>`, `<embed>`, `<source>` and `<track>`, which never have one, as in the `<head>` of an HTML email - thanks to @RavSinghChandan
* `FPDF.write_html()` treats an invalid `colspan` or `rowspan` on `<td>` / `<th>`, or one below 1, as 1 like browsers do, instead of raising `ValueError` or `ZeroDivisionError` - thanks to @RavSinghChandan
* `FPDF.write_html()` stops a `rowspan` that goes past the last row of a `<table>` at the last row, like browsers, instead of raising `FPDFException: Rowspan extends beyond end of table` - thanks to @RavSinghChandan
* `FPDF.write_html()` renders a `<table>` whose `width` is wider than the page, such as `width="150%"`, at the page width with a warning, and ignores a negative `width` like browsers, instead of raising `ValueError` - thanks to @RavSinghChandan
* `FPDF.write_html()` no longer raises `ValueError: Invalid .col_widths specified` on a table whose first row gives a `width` to only some of its cells, such as `<td width="50%">a</td><td>b</td>`: like browsers, the other cells share the remaining space, after the gaps of `cellspacing`; a cell with a `colspan` gives each column it spans an equal part of its width - thanks to @RavSinghChandan
* warning detection during `FPDFRecorder.replay()` now correctly identifies context managers (`contextlib.AbstractContextManager`, `@contextmanager`, custom context managers) within `unbreakable()` sections - thanks to @agustin18
* SVG import: `opacity`, `fill-opacity` and `stroke-opacity` accept percentages (`50%`), and an out-of-range `opacity` is clamped to 0-1 like the other two instead of raising `ValueError` - thanks to @RavSinghChandan
* css `rgb()` colors accept percentages, as in `rgb(100%, 0%, 50%)` (clamped to 0%-100%), in SVG import and `FPDF.write_html()` instead of raising `ValueError` - thanks to @RavSinghChandan
* hex color strings, such as in `set_fill_color("#...")`, must contain only hexadecimal digits: `"#1 2345"` and `"#+12345"` were silently read as `#012345`, and `"#xyz"` raised an unclear `invalid literal for int()` error; all now raise `ValueError: ... could not be interpreted as a RGB(A) hex string` - thanks to @RavSinghChandan
* `FPDF.ink_annotation()` computes the horizontal position of the annotation rectangle (`/Rect`) from the x coordinates of the path instead of the y coordinates, so the rectangle encloses the drawn path; it could previously lie outside the page - thanks to @RavSinghChandan
* `FPDF.set_auto_page_break()` and `FPDF.set_margin()` raise `ValueError: Bottom margin must be zero or a positive number` for a negative margin, instead of placing the page break below the bottom edge of the page, so that the last lines before each break were written off the page and lost - thanks to @RavSinghChandan
* `FPDF.embed_file()` accepts empty byte content and rejects simultaneous path and byte sources even when the bytes are empty. - thanks to @xiehuanyi
* `FPDF.set_line_width()` raises `ValueError: Line width must be zero or a positive number` for a negative width, like `set_dash_pattern()` does for a negative dash length, instead of writing a negative line width that the PDF specification does not allow - thanks to @RavSinghChandan
* `FPDF.star()` raises `ValueError: 'corners' parameter must be equal or greater than 1` for `corners` below 1, instead of a bare `ZeroDivisionError` for `corners=0` and silently drawing nothing for a negative value - thanks to @RavSinghChandan
* `set_text_color()`, `set_fill_color()` and `set_draw_color()` report a component outside 0-255 as given: `set_text_color(300)` now raises `ValueError: color component 300 not in range [0, 255]` instead of `1.1764705882352942 not in range [0.0, 1.0]` - thanks to @RavSinghChandan
* An internal link with an index that `FPDF.add_link()` did not return now raises a clear `ValueError`, like a link without a page number, instead of a bare `AssertionError` (or a `KeyError` with `python -O`) - thanks to @RavSinghChandan
* `FPDF.write_html()` no longer writes the content of `<style>` and `<script>` elements into the document as text, like browsers, so an HTML page or email with a `<style>` block no longer shows its CSS - thanks to @RavSinghChandan
* `FPDF.add_page()` and `FPDF.set_page_label()` raise `ValueError: 'label_start' parameter must be equal or greater than 1` for a `label_start` below 1, instead of writing an invalid `/St` value that the PDF specification requires to be 1 or greater - thanks to @RavSinghChandan
* `FPDF.set_stretching()` raises `ValueError: Stretching must be a positive number` for a stretching of zero or below, instead of laying out text with no width: justified text was all put on a single line, and other text raised an unrelated `Not enough horizontal space to render a single character` error - thanks to @RavSinghChandan
* `FPDF.write_html()` raises `NotImplementedError: Unsupported nested HTML tags inside <td> element: <table>` for a `<table>` nested in a table cell, like for the other unsupported nested tags, instead of a bare `AssertionError` with no message - thanks to @RavSinghChandan
### Changed
* Updated the Portuguese tutorial, including tutorials 4 and 5 and the new PDF/A tutorial 7 - _cf._ [PR #2038](https://github.com/py-pdf/fpdf2/pull/2038) - thanks to @ryanlcruz
* Modernized type annotations for Python 3.11+, using union syntax, standard collection types, and `typing.Self` - thanks to @andersonhc
* Removed redundant trailing zeros from numbers in PDF dictionaries and arrays outside content streams, preserving existing numeric precision - thanks to @andersonhc
### Removed
* Removed the `defusedxml` dependency: SVG parsing now relies on the standard-library ElementTree parser and Expat amplification limits; bounded internal entities are accepted - thanks to @agustin18, _cf._ [issue #1793](https://github.com/py-pdf/fpdf2/issues/1793)
* support for Python 3.10, that reached [end-of-life](https://devguide.python.org/versions/#supported-versions) - thanks to @andersonhc


## [2.8.9] - 2026-09-29
### Added
* `align` parameter for [`FPDF.alias_nb_pages()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.alias_nb_pages) to control horizontal alignment (`Align.L`, `Align.C`, `Align.R`) of substitution text inside reserved alias space - _cf._ [issue #1926](https://github.com/py-pdf/fpdf2/issues/1926) - thanks to @prateek-dagar
* support for page number alias substitution with bidirectional / RTL text shaping - _cf._ [issue #1925](https://github.com/py-pdf/fpdf2/issues/1925) - thanks to @prateek-dagar
* `appearance` parameter for [`FPDF.file_attachment_annotation()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.file_attachment_annotation), accepting `FileAttachmentAppearance.HIDDEN` to give the annotation an empty appearance stream so its default icon is not displayed while the file stays embedded and reachable - _cf._ [issue #561](https://github.com/py-pdf/fpdf2/issues/561) - thanks to @ChrisJr404
* Turkish translation of the [Tuto 7 - Creating PDF/A Documents](https://py-pdf.github.io/fpdf2/Tutorial-tr.html#ogretici-7-pdfa-belgeleri-olusturma) tutorial section, along with fixes for duplicated clauses and mistranslations in the Tuto 2, 4 & 6 descriptions - _cf._ [PR #1951](https://github.com/py-pdf/fpdf2/pull/1951) - thanks to @ihsandeniz
### Fixed
* escaped Markdown markers adjacent to emphasis markers in link labels no longer lose literal characters or apply unintended styling
* PDF serialization of boolean and null values: booleans in arrays and dictionaries now use lowercase `true` and `false`, including in mixed numeric/boolean arrays; `None` in arrays is serialized as `null`; and filtering empty dictionary fields preserves `False` and numeric zero values - thanks to @agustin18
* SVG percentage `width` and `height` values with surrounding whitespace (e.g. `width="100% "`) no longer raise `ValueError` - thanks to @Anai-Guo
* PDF/A-1 documents using TrueType or CFF-based CID fonts now include a `/CIDSet` stream in each font descriptor, as required by ISO 19005-1 (veraPDF rule 6.3.5-3) - _cf._ [issue #88](https://github.com/py-pdf/fpdf2/issues/88)
* split font `/ToUnicode` and `/Encoding` CMap mappings into blocks of at most 100 entries, as required by the PDF specification - _cf._ [issue #1952](https://github.com/py-pdf/fpdf2/issues/1952)
* visual gap in rendering subsequent text after `{nb}` page alias when text shaping is enabled - _cf._ [issue #1090](https://github.com/py-pdf/fpdf2/issues/1090) - thanks to @prateek-dagar
* `FPDF.write_html()` no longer raises `IndexError: pop from empty list` when a `<ul>` or `<ol>` element carries a `line-height` that is not a bare number (_e.g._ `line-height: normal` or `line-height: 1.5em`); such values are now ignored, and the default line height is used, consistently with `<p line-height="x">` - thanks to @Anai-Guo
* `FPDF.write_html()` now renders list bullets with correct font styling instead of inheriting preceding heading (e.g. `<h1>`) styles - _cf._ [issue #1921](https://github.com/py-pdf/fpdf2/issues/1921) - thanks to @prateek-dagar
* table cells landing in the wrong column when a row was covered by several rowspans that did not start in column order - _cf._ [issue #1948](https://github.com/py-pdf/fpdf2/issues/1948)
* `Padding.new()` now accepts 1-element sequences per CSS shorthand rules and preserves existing `Padding` instances without redundant allocations
### Changed
* Refactored `_tt_font_widths` to reuse `_cid_font_widths` glyph interval compression logic - thanks to @agustin18


## [2.8.8] - 2026-08-09
### Added
* Punjabi (pa) tutorial translation - thanks to @Pawansingh3889
* `FPDF.svg_limits` and `SVGLimits` to configure SVG complexity limits while rendering SVG images
* `resource_access_policy` and [Security considerations](https://py-pdf.github.io/fpdf2/Security.html) documentation
* [`FPDF.optional_content()`](https://py-pdf.github.io/fpdf2/OptionalContent.html) context manager to mark content as visible on screen only or in print only, using PDF Optional Content Groups - _cf._ [issue #441](https://github.com/py-pdf/fpdf2/issues/441), based on a recipe by @digidigital - thanks to @eugen-goebel
* basic support for SVG `<symbol>` elements in the SVG parser - thanks to @Theo1335
* basic support for SVG `<switch>` elements in the SVG parser - _cf._ [issue #537](https://github.com/py-pdf/fpdf2/issues/537) - thanks to @dannymaaz
* support for keeping aspect ratio for images in templates - _cf._ [issue #1118](https://github.com/py-pdf/fpdf2/issues/1118) - thanks to @prateek-dagar
### Fixed
* custom height passed to `Paragraph.ln()` in a text region is now applied to the line it terminates instead of the first line of the following paragraph - _cf._ [issue #1786](https://github.com/py-pdf/fpdf2/issues/1786) - thanks to @Sanjays2402
* the optional `numpy` import in `image_parsing.py` no longer crashes on CPUs unsupported by numpy's `manylinux` wheel baseline; `RuntimeError` is now treated the same as `ImportError`, so `numpy` degrades to unavailable instead of taking down `import fpdf` - _cf._ [issue #1908](https://github.com/py-pdf/fpdf2/issues/1908) - thanks to @stumpylog
* font state (family, style, size, current font, and the page-level "font is set" flag) no longer leaks back onto the `FPDF` instance after a `text_columns()` / `text_region()` context exits, so a subsequent `pdf.cell()` / `pdf.write()` renders at the caller's font instead of the last paragraph's - _cf._ [issue #1804](https://github.com/py-pdf/fpdf2/issues/1804) - thanks to @Pawansingh3889
* text rendering when the first text on a page starts with a fallback glyph - _cf._ [issue #1772](https://github.com/py-pdf/fpdf2/issues/1772)
* preserve boundary-neutral formatting during bidirectional text preprocessing - _cf._ [issue #1779](https://github.com/py-pdf/fpdf2/issues/1779)
* transform application on user space gradients - _cf._ [issue #1784](https://github.com/py-pdf/fpdf2/issues/1784)
* dependency extras for camelot-py and endesive on pyproject.toml - _cf._ [issue #1792](https://github.com/py-pdf/fpdf2/issues/1792)
* preserve link annotations during dry-run of `FPDF.multi_cell` - _cf._ [issue #1807](https://github.com/py-pdf/fpdf2/issues/1807) - thanks to @CoLa5
* preserve two consecutive markdown links (without space inbetween) - _cf._ [issue #1814](https://github.com/py-pdf/fpdf2/issues/1814) - thanks to @CoLa5
* support markdown style around markdown links - _cf._ [issue #1826](https://github.com/py-pdf/fpdf2/issues/1826) - thanks to @CoLa5
* Reset gstate for ToC-rendering - _cf._ [issue #1837](https://github.com/py-pdf/fpdf2/issues/1837) - thanks to @CoLa5
* preserve markdown format in `FPDF.multi_cell` in dry-run - _cf._ [issue #1840](https://github.com/py-pdf/fpdf2/issues/1840) - thanks to @CoLa5
* fix page order after dry-run of `FPDF.multi_cell` in ToC - _cf._ [issue #1836](https://github.com/py-pdf/fpdf2/issues/1836) - thanks to @CoLa5
* rendering SVG arcs with very small sweeps that previously rounded to zero - _cf._ [issue #1831](https://github.com/py-pdf/fpdf2/issues/1831)
* spurious "Not enough horizontal space to render a single character" error when text without break opportunities is split into many small fragments, e.g. by a fallback font alternating with the main font - _cf._ [issue #1250](https://github.com/py-pdf/fpdf2/issues/1250) - thanks to @uttam12331
* number of surviving escape characters - __cf.__ [issue #1215](https://github.com/py-pdf/fpdf2/issues/1215) - thanks to @amidou-naba
* leading spaces on new lines inside `<pre>` and `<pre><code>` blocks are no longer dropped - _cf._ [issue #1063](https://github.com/py-pdf/fpdf2/issues/1063) - thanks to @eugen-goebel
* `FPDF.set_font()` can restore `current_font` when the selected font state diverged - _cf._ [PR #1872](https://github.com/py-pdf/fpdf2/pull/1872) - thanks to @gaoflow
* embed CID-keyed CFF fonts as raw CFF programs so browser PDF viewers render them correctly - _cf._ [issue #1874](https://github.com/py-pdf/fpdf2/issues/1874)
* fixed broken links on documentation not directly leading to the API reference - _cf._ [issue #1876](https://github.com/py-pdf/fpdf2/issues/1876) - thanks to @iamfazakb
* reject SVG `<use>` cycles and excessive nested expansion to prevent resource exhaustion in `FPDF.image()`
* count SVG `<switch>` elements in SVG complexity limits
* declare the default base state and display order for Optional Content Groups so PDF viewers can list layers correctly - _cf._ [issue #1895](https://github.com/py-pdf/fpdf2/issues/1895)
* parse balanced markdown styles inside link labels while keeping unbalanced markers literal, and consume escapes without destabilizing `LINES` re-serialization - _cf._ [issue #1847](https://github.com/py-pdf/fpdf2/issues/1847)
### Changed
* skip byte-for-byte compressed data comparison when zlib-ng is detected, regardless of OS

## [2.8.7] - 2026-02-28
### Fixed
* types on `FPDF.title`, `FPDF.add_font()` and `FPDF.output()`
* added missing files to navigation tree in mkdocs.yml - thanks to @paulsuh
### Changed
* reverted changes to `ImageInfo` that impacted user-facing API
* prefer outline glyphs over bitmap if the font has both

## [2.8.6] - 2026-02-18
### Added
* support for `FPDF.transform()` context manager to apply geometric transformations (translation, rotation, scaling, skewing) to the current graphics state - thanks to @RaphaelFLT
* support for SVG `<linearGradient>` and `<radialGradient>` elements - _cf._ [issue #1580](https://github.com/py-pdf/fpdf2/issues/1580) - thanks to @Ani07-05
* mypy and pyright checks in the CI pipeline to enforce strict typing
* support WOFF and WOFF2 fonts - thanks to @BharathPESU
* TTC/OTC face selection via `collection_font_number` in `add_font()`
* CID-keyed CFF font embedding support
* Microsoft Symbol font remapping for non-Unicode cmaps
* support for EBDT/EBLC bitmap fonts
### Fixed
* the `A5` value that could be specified as page `format` to the `FPDF` constructor was slightly incorrect, and the corresponding page dimensions have been fixed. This could lead to a minor change in your documents dimensions if you used this `A5` page format. - _cf._ [issue #1699](https://github.com/py-pdf/fpdf2/issues/1699)
* a bug when rendering empty tables with `INTERNAL` layout, that caused an extra border to be rendered due to an erroneous use of `list.index()` - _cf._ [issue #1669](https://github.com/py-pdf/fpdf2/issues/1669)
* edge cases where tiny floating-point drift could trigger incorrect behaviour like [issue #1393](https://github.com/py-pdf/fpdf2/issues/1393)
* parentheses are now escaped in more places. This fixes embedding a file with a single parenthesis in the filename, but might also have impacts on e.g. section names.
* parsing markdown sequences with escape character - _cf._ [issue #1236](https://github.com/py-pdf/fpdf2/issues/1236) - thanks @amidou-naba
### Changed
* improved performance when rendering paths, SVGs, and opaque raster images with an alpha channel - _cf._ [PR #1675](https://github.com/py-pdf/fpdf2/pull/1675)
* typing annotations added across the codebase as part of the strict typing rollout
* graphics state snapshots now use a [`GraphicsState` dataclass](https://py-pdf.github.io/fpdf2/fpdf/graphics_state.html) dataclass for clearer usage and stronger typing
* `rotation()`, `skew()`, and `mirror()` now delegate to `transform()` for standardized transform application
* [ImageInfo](https://py-pdf.github.io/fpdf2/fpdf/image_datastructures.html#fpdf.image_datastructures.ImageInfo) now uses typed dictionaries for clearer usage and stronger typing

## [2.8.5] - 2025-10-29
### Added
* documentation on how to combine `fpdf2` with **Bottle**, **CherryPy** & **Plone**: [link to documentation](https://py-pdf.github.io/fpdf2/UsageInWebAPI.html) - thanks to @tanmayc07 and @Vidushi2709
* basic support for SVG `currentColor` color value - _cf._ [PR #1531](https://github.com/py-pdf/fpdf2/pull/1531) - thanks to @dlespiau
* Porter–Duff compositing operations and bounding box support to the drawing API - _cf._ [PR #1532](https://github.com/py-pdf/fpdf2/pull/1532)
* support gradients as fill or stroke colors in the drawing API - _cf._ [PR #1539](https://github.com/py-pdf/fpdf2/pull/1539): [link to documentation](https://py-pdf.github.io/fpdf2/Drawing.html#compositing-operations)
* support for gradient spread methods (PAD, reflect and repeat)
* support for sweep (mesh) gradients
* support for dashed lines in FlexTemplate elements - _cf._ [issue #1503](https://github.com/py-pdf/fpdf2/issues/1503) - thanks to @dabell-cc
* support for rendering color font glyphs in different formats (SBIX, CBDT/CBLC, SVG, COLRv0 and COLRv1) - _cf._ [PR #1305](https://github.com/py-pdf/fpdf2/pull/1305)
* support for linking to named destinations - _cf._ [issue #1545](https://github.com/py-pdf/fpdf2/issues/1545) - thanks to @RamBelitkar: [link to documentation](https://py-pdf.github.io/fpdf2/NamedDestinations.html)
* native support for PDF/A compliance verification - including PDF/A-1B, 2B, 2U, 3B, 3U, 4, 4E and 4F: [link to documentation](https://py-pdf.github.io/fpdf2/pdfa.html). Accessible PDF/A documents (PDF/A 1A, 2A and 3A) are not yet supported.
* `unicode_range` parameter for `add_font()` to restrict which unicode characters a font covers - _cf._ [issue #1586](https://github.com/py-pdf/fpdf2/issues/1586) - thanks to @Malay-dev
* `variations` parameter added in `add_font()` to allow the use of variable fonts - _cf._ [issue #1544](https://github.com/py-pdf/fpdf2/issues/1544): [link to documentation](https://py-pdf.github.io/fpdf2/Unicode.html#variable-fonts) - thanks to @Rapteon
* support for color font palette selection via a new `palette` parameter in `add_font()`, allowing users to choose alternate color palettes from color fonts (COLR/CPAL) and enabling different color schemes without embedding the font multiple times - _cf._ [issue #1578](https://github.com/py-pdf/fpdf2/issues/1578), [PR #1621](https://github.com/py-pdf/fpdf2/pull/1621) : [link to documentation](https://py-pdf.github.io/fpdf2/Unicode.html#color-font-palette-selection)
* added Ukrainian translation of the tutorial: [українська](https://py-pdf.github.io/fpdf2/Tutorial-ua.html) - thanks to @ystepanoff
* Python 3.14 is now officially supported
### Fixed
* preserving font table `fvar` to keep compatibility with variable fonts - _cf._ [issue #1528](https://github.com/py-pdf/fpdf2/issues/1528)
* issue with Markdown when fallback fonts containing non-alphanumeric characters are used - _cf._ [issue #1535](https://github.com/py-pdf/fpdf2/issues/1535)
* a bug with merging fragments of different types - _cf._ PR [#1567](https://github.com/py-pdf/fpdf2/pull/1567) - thanks to @woopzz
* updated destination page numbers of internal links when the ToC renderer spans multiple pages - _cf._ PR [#1566](https://github.com/py-pdf/fpdf2/pull/1566) - thanks to @woopzz
* GoTo action and add test for GoTo named destinations - _cf._ [issue #1545](https://github.com/py-pdf/fpdf2/issues/1545)
* TableOfContents class missing cell clearance on spacing calculation - _cf._ [issue #1582](https://github.com/py-pdf/fpdf2/issues/1582)
* rendering of round rectangles that caused visual distortions and incorrect filling - thanks to @Ai-Chetan - [PR #1634](https://github.com/py-pdf/fpdf2/pull/1634)
### Changed
* `libtiff` detection logic to maintain compatibility with pillow v12.
### Removed
* support for Python 3.9, that reached [end-of-life](https://devguide.python.org/versions/#supported-versions) in October 2025
* the deprecated `uni` parameter from `fpdf.add_font()`
* the deprecated `dest` parameter from `fpdf.output()`

## [2.8.4] - 2025-08-11
### Added
* documentation on [internal linking with variable page numbers](https://py-pdf.github.io/fpdf2/Links.html#internal-links)
* documentation on [using the Ibis library](https://py-pdf.github.io/fpdf2/Maths.html#using-ibis)
* clarified docstring for `arc()` method to document `x` and `y` arguments ([#1473](https://github.com/py-pdf/fpdf2/issues/1473))
* made `numpy` an optional dependency to improve the performance of `pack_codes_into_bytes()` - _cf._ [issue #1380](https://github.com/py-pdf/fpdf2/issues/1380)
* macOS is now included in the GitHub Actions CI pipeline to ensure cross-platform test coverage
### Fixed
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): Fixed custom styling of `<p>` & tables - [issue #1453](https://github.com/py-pdf/fpdf2/issues/1453)
* an `IndexError` was raised in some cases when rendering HTML with nested lists - _cf._ [issue #1358](https://github.com/py-pdf/fpdf2/issues/1358)
* an `IndexError` was raised in some cases when using [text_columns()](https://py-pdf.github.io/fpdf2/TextColumns.html) with [text shaping enabled](https://py-pdf.github.io/fpdf2/TextShaping.html) - _cf._ [issue #1439](https://github.com/py-pdf/fpdf2/issues/1439)
* handled case of a smaller last column when using [text_columns()](https://py-pdf.github.io/fpdf2/TextColumns.html) - _cf._ [issue #1442](https://github.com/py-pdf/fpdf2/issues/1442)
* minor regular-expression optimization in the SVG parsing module, nullifying any risk of ReDOS attack
* a performance issue when using `FPDF.offset_rendering()` or `FPDF.unbreakable()` with large fonts - _cf._ [issue #1444](https://github.com/py-pdf/fpdf2/issues/1444)
* slightly invalid PDF files were produced since v2.8.3, due to path construction commands being inserted inside `BT/ET` contexts when using underline or strikethrough text - _cf._ [issue #1456](https://github.com/py-pdf/fpdf2/issues/1456)
* `multi_cell()` text clipping bug - [issue #1471](https://github.com/py-pdf/fpdf2/issues/1471)
* HTML lists bullets are now properly displayed when using unicode fonts - _cf._ [issue #1496](https://github.com/py-pdf/fpdf2/issues/1496)
* clarified documentation in [Maths.md](https://py-pdf.github.io/fpdf2/Maths.html) regarding DataFrame string conversion for PDF rendering
* children of `<a>` tags in SVGs are now correctly rendered - _cf._ [PR #1522](https://github.com/py-pdf/fpdf2/pull/1522)
### Changed
* [`accept_page_break`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.accept_page_break) is now only called once per page break - _cf._ [issue #1489](https://github.com/py-pdf/fpdf2/issues/1489)
### Removed
* support for Python 3.8, that reached [end-of-life](https://devguide.python.org/versions/#supported-versions) in 2024

## [2.8.3] - 2025-04-22
### Added
* added tutorial "tuto7" (in [English](https://py-pdf.github.io/fpdf2/Tutorial.html#tuto-7-creating-pdfa-documents) and [German](https://py-pdf.github.io/fpdf2/Tutorial-de.html#tuto-7-ein-pdfa-dokument-erstellen)) with documentation to create PDF/A files with fpdf2 - thanks to @lka
* support for [Output Intents](https://py-pdf.github.io/fpdf2/Images.html#output-intents) on document level - thanks to @lka
* support for [shading patterns (gradients)](https://py-pdf.github.io/fpdf2/Patterns.html) - thanks to @andersonhc - [PR #1334](https://github.com/py-pdf/fpdf2/pull/1334)
* support for [setting a minimal row height in tables](https://py-pdf.github.io/fpdf2/Tables.html#setting-row-height)
* support for [`v_align` at the row level in tables](https://py-pdf.github.io/fpdf2/Tables.html#setting-vertical-alignment-of-text-in-cells)
* new optional `reset_page_indices` parameter for [`insert_toc_placeholder()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.insert_toc_placeholder)
* support for <s>strikethrough text</s>
* support for `first_line_indent` in [`text_region.Paragraph`](https://py-pdf.github.io/fpdf2/fpdf/text_region.html#fpdf.text_region.Paragraph)
* new [ViewerPreferences.print_scaling](https://py-pdf.github.io/fpdf2/fpdf/prefs.html#fpdf.prefs.ViewerPreferences.print_scaling)
* documentation on [`fpdf2` internals](https://py-pdf.github.io/fpdf2/Internals.html)
* documentation on [generating Aztec Codes](https://py-pdf.github.io/fpdf2/Barcodes.html#aztec-code)
* added Slovenian translation of the tutorial: [Vodič](https://py-pdf.github.io/fpdf2/Tutorial-sl.html) - thanks to @DeepBlackHole
* support for adding TrueType fonts that are missing the `.notdef` glyph - [issue #1161](https://github.com/py-pdf/fpdf2/issues/1161) - thanks to @spacegaori
* improved SVG image parsing speed by 50% to 70% - thanks to @petri-lipponen-movesense - [PR #1350](https://github.com/py-pdf/fpdf2/pull/1350)
* [`TableBordersLayout`](https://py-pdf.github.io/fpdf2/fpdf/table.html#fpdf.table.TableBordersLayout) is now a non-enum class that supports customizable layouts. The members of the old enum class are now static members of the class and thus can be used as standard options using the same syntax as previously - _cf._ [PR #957](https://github.com/py-pdf/fpdf2/issues/957)
### Fixed
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): Fixed rendering of content following `<a>` tags; now correctly resets emphasis style post `</a>` tag: hyperlink styling contained within the tag authority. - [issue #1311](https://github.com/py-pdf/fpdf2/issues/1311)
* [FPDF.footer()](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.footer) does not "leak" its text style to the [table of contents](https://py-pdf.github.io/fpdf2/DocumentOutlineAndTableOfContents.html#table-of-contents) anymore
* [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): Fixed heading styles containing underline failing to render.
* [`FPDF.ln()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.ln): the method now allows a value of `0` to be provided for `h`.
* font optimization: only include fonts effectively used in the final PDF document. Fonts added via `set_font()` or `add_page()` but not actually used in the document are no longer included in the final output. This reduces file size and improves performance, especially for documents with many fallback fonts. - [issue #1382](https://github.com/py-pdf/fpdf2/issues/1382)
* a `KeyError` was raised in some specific cases when [auto-downscaling images](https://py-pdf.github.io/fpdf2/Images.html#oversized-images-detection-downscaling) - [issue #1409](https://github.com/py-pdf/fpdf2/issues/1409)
### Changed
* heading rows of [tables](https://py-pdf.github.io/fpdf2/Tables.html) are never rendered "alone" on a page anymore

## [2.8.2] - 2024-12-16
### Added
* new optional parameter `border` for table cells: users can define specific borders (left, right, top, bottom) for individual cells - thanks to @Kaustbh - [issue #1192](https://github.com/py-pdf/fpdf2/issues/1192)
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): now parses `<title>` tags to set the [document title](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_title). By default, it is added as PDF metadata, but not rendered in the document body. However, this can be enabled by passing `render_title_tag=True` to `FPDF.write_html()`.
* support for LZWDecode compression - thanks to @opposss - [issue #1271](https://github.com/py-pdf/fpdf2/issues/1271)
* Python 3.13 is now officially supported
* support for [page labels](https://py-pdf.github.io/fpdf2/PageLabels.html) and created a [reference table of contents](https://py-pdf.github.io/fpdf2/DocumentOutlineAndTableOfContents.html) implementation - thanks to @andersonhc - [PR #1188](https://github.com/py-pdf/fpdf2/pull/1188)
* documentation on how to: [render spreadsheets as PDF tables](https://py-pdf.github.io/fpdf2/RenderingSpreadsheetsAsPDFTables.html)
* support for passing `Align` values (along with string values like `'C'`, `'L'`, `'R'`) in `l_margin` of `TextStyle` to horizontally align text - [issue #1282](https://github.com/py-pdf/fpdf2/issues/1282)
### Fixed
* support for `align=` in [`FPDF.table()`](https://py-pdf.github.io/fpdf2/Tables.html#setting-table-column-widths). Due to this correction, tables are now properly horizontally aligned on the page by default. This was always specified in the documentation, but was not in effect until now. You can revert to have left-aligned tables by passing `align="LEFT"` to `FPDF.table()`. - [issue #1306](https://github.com/py-pdf/fpdf2/issues/1306)
* `FPDF.set_text_shaping(False)` was broken since version 2.7.8 and is now working properly - [issue #1287](https://github.com/py-pdf/fpdf2/issues/1287)
* fixed bug where cells with `rowspan`, `colspan` > 1 and null text were not displayed properly - [issue #1293](https://github.com/py-pdf/fpdf2/issues/1293)
* `CreationDate` metadata used a wrong timezone offset for UTC - [issue #1261](https://github.com/py-pdf/fpdf2/issues/1261)
* [`insert_toc_placeholder()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.insert_toc_placeholder) did not properly set the page orientation, which caused a bug when the last page of the document was in a different orientation - [issue #1312](https://github.com/py-pdf/fpdf2/issues/1312)
### Changed
* improved logic for handling text substitution of the total number of pages, ensuring compatibility with text shaping - [issue #1090](https://github.com/py-pdf/fpdf2/issues/1090)
* all [`AnnotationDict`](https://py-pdf.github.io/fpdf2/fpdf/annotations.html) properties can now be passed to `FPDF.text_annotation()`, `FPDF.free_text_annotation()`,  `FPDF.add_action()`, `FPDF.add_text_markup_annotation()` & `FPDF.ink_annotation()`. This includes `title`, `color`, `border_width`...
### Removed
* reminder : since release `2.8.1`, `fpdf2` does not support Python 3.7, that reached [end-of-life](https://devguide.python.org/versions/#supported-versions) in 2023

## [2.8.1] - 2024-10-04
### Added
* support for quadratic and cubic Bézier curves with [`FPDF.bezier()`](https://py-pdf.github.io/fpdf2/fpdf/Shapes.html#fpdf.fpdf.FPDF.bezier) - thanks to @awmc000
* support for escape character for markers in markdown text [issue #1215](https://github.com/py-pdf/fpdf2/issues/1215)
* Wrapping words on spaces now considers all common space symbols in addition to regular spaces (' '), addressing issues with word-wrapping for languages like Thai, as per [#1190](https://github.com/py-pdf/fpdf2/issues/1190) and [#1191](https://github.com/py-pdf/fpdf2/pull/1191).
* [`Templates`](https://py-pdf.github.io/fpdf2/fpdf/Templates.html) can now be also defined in JSON files.
* support to optionally set `wrapmode` in templates (default `"WORD"` can optionally be set to `"CHAR"` to support wrapping on characters for scripts like Chinese or Japanese) - _cf._ [#1159](https://github.com/py-pdf/fpdf2/issues/1159) - thanks to @carlhiggs
* documentation on how to use `fpdf2` with [Rough.js](https://roughjs.com/): [link to docs](https://py-pdf.github.io/fpdf2/CombineWithRoughJS.html)
* documentation on how to use `fpdf2` with [gunicorn](https://gunicorn.org/): [link to docs](https://py-pdf.github.io/fpdf2/UsageInWebAPI.html#gunicorn)
* new translation of the tutorial in Türkçe, thanks to @natgho: [Türkçe](https://py-pdf.github.io/fpdf2/Tutorial-tr.html)
* feature to identify the Unicode script of the input text and break it into fragments when different scripts are used, improving [text shaping](https://py-pdf.github.io/fpdf2/TextShaping.html) results
* [`FPDF.image()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.image): now handles `keep_aspect_ratio` in combination with an enum value provided to `x`
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): now supports CSS page breaks properties : [documentation](https://py-pdf.github.io/fpdf2/HTML.html#page-breaks)
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): new optional `font_family` parameter to set the default font family
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): spacing before lists can now be adjusted via the `tag_styles` attribute - thanks to @lcgeneralprojects
* file names are mentioned in errors when `fpdf2` fails to parse a SVG image
### Fixed
* [`FPDF.local_context()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.local_context) used to leak styling during page breaks, when rendering `footer()` & `header()` - MR: [#1207](https://github.com/py-pdf/fpdf2/pulls/1207)
* [`fpdf.drawing.DeviceCMYK`](https://py-pdf.github.io/fpdf2/fpdf/drawing.html#fpdf.drawing.DeviceCMYK) objects can now be passed to [`FPDF.set_draw_color()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_draw_color), [`FPDF.set_fill_color()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_fill_color) and [`FPDF.set_text_color()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_text_color) without raising a `ValueError`: [documentation](https://py-pdf.github.io/fpdf2/Text.html#text-formatting).
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): fixing rendering of `<hr>` tags, that do not trigger a page break anymore
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): fixed automatic page break when an image does not have enough vertical space to be rendered on a page
* individual `/Resources` directories are now properly created for each document page. This change ensures better compliance with the PDF specification but results in a slight increase in the size of PDF documents. You can still use the old behavior by setting `FPDF().single_resources_object = True`
* line size calculation for fragments when [text shaping](https://py-pdf.github.io/fpdf2/TextShaping.html) is used
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): fixed incoherent indentation of long `<ul>` list entries - _cf._ [issue #1073](https://github.com/py-pdf/fpdf2/issues/1073) - thanks to @lcgeneralprojects
* default values for `top_margin` and `bottom_margin` in `HTML2FPDF._new_paragraph()` calls are now correctly converted into chosen document units.
* In [text_columns()](https://py-pdf.github.io/fpdf2/TextColumns.html), paragraph top/bottom margins didn't correctly trigger column breaks; [issue #1214](https://github.com/py-pdf/fpdf2/issues/1214)
* [`fpdf.drawing.color_from_hex_string`](https://py-pdf.github.io/fpdf2/fpdf/drawing.html#fpdf.drawing.color_from_hex_string) did not test or mention accepting lowercase hex values.
* handling of bidirectional text on `FPDF.get_string_width()` [issue #1231]
* new translation of the tutorial in [Indonesian](https://py-pdf.github.io/fpdf2/Tutorial-id.html) - thanks to @odhyp
* `RecursionError` in some cases when calling [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) inside [`FPDF.footer()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.footer) - [issue #1222](https://github.com/py-pdf/fpdf2/issues/1222)
### Removed
* support for Python 3.7, that reached [end-of-life](https://devguide.python.org/versions/#supported-versions) in 2023
* an obscure and undocumented [feature](https://github.com/py-pdf/fpdf2/issues/1198) of [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html), which used to magically pass instance attributes as arguments.
### Deprecated
* `fpdf.TitleStyle` has been renamed into [`fpdf.TextStyle`](https://py-pdf.github.io/fpdf2/fpdf/fonts.html#fpdf.fonts.TextStyle)
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): `tag_indents` introduced in the last version - Now the indentation can be provided through the `tag_styles` parameter, using the `.l_margin` of `TextStyle` instances
### Changed
* [`FPDF.local_context()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.local_context) used to treat `font_size` as a value in points. Now this is the role of `font_size_pt`, whereas `font_size` allows to set the font size into chosen document units (specified with `FPDF(unit=)`) - MR: [#1207](https://github.com/py-pdf/fpdf2/pulls/1207)
* [`FPDF.circle()`](https://py-pdf.github.io/fpdf2/fpdf.html#fpdf.fpdf.FPDF.circle) : the previous `r` parameter, that in fact defined the diameter, has been replaced by a new `radius` parameter. The `x` & `y` parameters now define the circle **center**, instead of its top-left corner as it used to be - [issue #1245](https://github.com/py-pdf/fpdf2/issues/1245)
* [`FPDF.table()`](https://py-pdf.github.io/fpdf2/Tables.html) now raises an error when a single row is too high to be rendered on a single page
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): indentation of HTML elements can now be non-integer (float), and is now independent of font size and bullet strings.
* improved performance of font glyph selection by using functools cache
* Clarified usage of the `style` attribute in [`FPDF.add_font()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.add_font)

## [2.8.0] - 2024-10-04
This version was only uploaded a few minutes on [Pypi](https://pypi.org/),
and then deleted manually by a maintainer, erroneously fearing a regression.

Version 2.8.1 is exactly similar.

## [2.7.9] - 2024-05-17
### Added
* new optional parameter `repeat_headings` for [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table) that indicates whether to print table headings on every page
* support for overriding paragraph direction on bidirectional text
* new optional `li_prefix_color` parameter for [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html)
* support for `start` & `type` attributes of `<ol>` tags, and `type` attribute of `<ul>` tags, when using [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html)
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) now accepts a `tag_styles` parameter to control the font, color & size of HTML elements: `<a>`, `<blockquote>`, `<li>`...
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) now accepts a `tag_indents` parameter to control, for example, the indent of `<blockquote>` elements
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) now honors `line-height` attributes on `<ol>` & `<li>` elements, or the same CSS property in `style` attributes on those tags
* allow to define custom `cell_fill_mode` logic for tables: [_Set cells background_ - documentation section](https://py-pdf.github.io/fpdf2/Tables.html#set-cells-background). Also added 2 new values: `TableCellFillMode.EVEN_ROWS` & `TableCellFillMode.EVEN_COLUMNS`: [documentation](https://py-pdf.github.io/fpdf2/fpdf/enums.html#fpdf.enums.TableCellFillMode)
### Fixed
* a bug when rendering vector images with dashed lines that caused a warning message in Adobe Acrobat Reader
* ordering RTL fragments on bidirectional texts
* fixed type hint of member `level` in class [`OutlineSection`](https://py-pdf.github.io/fpdf2/fpdf/outline.html#fpdf.outline.OutlineSection) from `str` to `int`.
* SVG clipping paths being incorrectly painted - _cf._ [issue #1147](https://github.com/py-pdf/fpdf2/issues/1147)
* new translation of the tutorial in [Polski](https://py-pdf.github.io/fpdf2/Tutorial-pl.html) - thanks to @DarekRepos
### Changed
* improved the performance of `FPDF.start_section()` - thanks to @dmail00 - _cf._ [issue #1092](https://github.com/py-pdf/fpdf2/issues/1092)
### Deprecated
* The `dd_tag_indent` & `li_tag_indent` parameters of `FPDF.write_html()` are replaced by the new `tag_indents` generic parameter.
* The `heading_sizes` & `pre_code_font` parameters of `FPDF.write_html()` are replaced by the new `tag_styles` generic parameter.

## [2.7.8] - 2024-02-09
### Added
* support for `<path>` elements in SVG `<clipPath>` elements
* support for `bidirectional` [text shaping](https://py-pdf.github.io/fpdf2/TextShaping.html) - thanks to @andersonhc
* documentation on how to combine `fpdf2` with [mistletoe](https://pypi.org/project/mistletoe/) in order to [generate PDF documents from Markdown (link)](https://py-pdf.github.io/fpdf2/CombineWithMistletoeoToUseMarkdown.html)
* support for `Table` cells that span multiple rows via the `rowspan` attribute, which can be combined with `colspan` - thanks to @mjasperse
* `TableSpan.COL` and `TableSpan.ROW` enums that can be used as placeholder table entries to identify span extents - thanks to @mjasperse
* support for SVG `<text>` elements
### Fixed
* when adding a link on a table cell, an extra link was added erroneously on the left. Moreover, now `FPDF._disable_writing()` properly disable link writing.
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) now handles linking directly to other pages - thanks to @mjasperse
* non-bold `TitleStyle` is now rendered as non-bold even when the current font is bold
* calling `.table()` inside the `render_toc_function`
* using `.set_text_shaping(True)` & `.offset_rendering()`
* fixed gutter handing when a pagebreak occurs within a table with header rows - thanks to @mjasperse
* fixed handling of `border=0` in HTML table - thanks to @mjasperse
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) now properly honors `align=` attributes in `<th>` tags
* fixed problem using bold italic standard fonts in markdown - thanks to @Alan-Collins
### Changed
* refactored [`FPDF.multi_cell()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell) to generate fewer PDF component objects - thanks to @mjasperse
* outer table borders are now drawn continuously for nonzero `gutter_width`/`gutter_height`, with spacing applied inside the border similar to HTML tables - thanks to @mjasperse - cf. [#1071](https://github.com/py-pdf/fpdf2/issues/1071)
* removed the requirement that all rows in a `Table` have the same number of columns - thanks to @mjasperse
### Deprecated
- font aliases (`Arial` → `Helvetica`, `CourierNew` → `Courier`, `TimesNewRoman` → `Times`). They will be removed in a later release.

## [2.7.7] - 2023-12-10
### Added
* Basic support for `<image>` elements in SVG vector graphics inserted
* SVG importing now supports clipping paths, and `<defs>` tags anywhere in the SVG file - thanks to @afriedman412 - cf. [#968](https://github.com/py-pdf/fpdf2/pull/968)
* [`FPDF.fonts.FontFace`](https://py-pdf.github.io/fpdf2/fpdf/fonts.html#fpdf.fonts.FontFace): Now has a static `combine` method that allows overriding a default FontFace (e.g. for specific cells in a table). Unspecified properties of the override FontFace retain the values of the default - thanks to @TedBrookings - cf. [#979](https://github.com/py-pdf/fpdf2/pull/979)
* [`TextColumns()`](https://py-pdf.github.io/fpdf2/TextColumns.html) can now have images inserted (both raster and vector) - thanks to @gmischler
* [`TextColumns()`](https://py-pdf.github.io/fpdf2/TextColumns.html) can now advance to the next column with the new `new_column()` method or a FORM_FEED character (`\u000c`) in the text - thanks to @gmischler
* Added support for Free Text annotations: [documentation](https://py-pdf.github.io/fpdf2/Annotations.html#free-text-annotations) - thanks to @MarekT0v - cf. [#1039](https://github.com/py-pdf/fpdf2/pull/1039)
* Tutorial in Dutch: [Handleiding](https://py-pdf.github.io/fpdf2/Tutorial-nl.md) - thanks to @Polderrider
* Python 3.12 is now officially supported
### Fixed
* Links over text in tables were broken in release 2.7.6, this is now fixed
* `FPDF.set_font_color()` raised a `TypeError` when used in tables
* `FPDF.image(x=Align.C)` used to fail for SVG images - fixed thanks to @gmischler - cf. [#1003](https://github.com/py-pdf/fpdf2/pull/1003)
* Previously set dash patterns were not transferred correctly to new pages - fixed thanks to @gmischler - cf. [#993](https://github.com/py-pdf/fpdf2/pull/993)
* Inserted Vector images used to ignore the `keep_aspect_ratio` argument.
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) now properly honor the current text font color when styling table cells
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) delays unescaping data so as not to confuse entity names as nested tags
* [`FPDF.multi_cell()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell) has improved handling of `new_x` and `new_y` when `padding` is non-zero.
* [`FPDF.multi_cell(fill=True)`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell) now avoids overlapping multiline strings when `padding` is non-zero.
### Changed
* the public `.images`, `.icc_profiles` & `.image_filter` attributes of `FPDF` instances have been moved inside a nested `FPDF.image_cache` attribute. Similarly, the `FPDF.preload_image()` is now a function in the `fpdf.image_parsing` module: [documentation](https://py-pdf.github.io/fpdf2/fpdf/image_parsing.html#fpdf.image_parsing.preload_image)
* the `fpdf.svg` module now produces `WARNING` log messages for unsupported SVG tags & attributes.
  If those logs annoy you, you can suppress them: `logging.getLogger("fpdf.svg").propagate = False`
* [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): If cell styles are provided for cells in heading rows, combine the cell style as an override with the overall heading style.

## [2.7.6] - 2023-10-11
This release is the first performed from the [@py-pdf GitHub org](https://github.com/py-pdf), where `fpdf2` migrated.
This release also marks the arrival of two new maintainers: Georg Mischler ([@gmischler](https://github.com/gmischler)) and Anderson Herzogenrath da Costa ([@andersonhc](https://github.com/andersonhc)).
### Added
* The new experimental method `text_columns()` allows to render text within a single or multiple columns, including height balancing: [documentation](https://py-pdf.github.io/fpdf2/TextColumns.html) - thanks to @gmischler
* [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): Now supports padding in cells : [documentation](https://py-pdf.github.io/fpdf2/Tables.html#table-with-multiple-heading-rows) - thanks to @RubendeBruin
* [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): Now supports vertical alignment in cells : [documentation](https://py-pdf.github.io/fpdf2/Tables.html#setting-vertical-alignment-of-text-in-cells) - thanks to @RubendeBruin
* [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): Now supports outer border width for rendering the outer border of the table with a different line-width - thanks to @RubendeBruin
* [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): Now supports multiple heading rows : [documentation](https://py-pdf.github.io/fpdf2/Tables.html#table-with-multiple-heading-rows) - thanks to @SandraFer
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) now supports heading colors defined as attributes (_e.g._ `<h2 color="#00ff00">...`) - thanks to @Lucas-C
* documentation on how to use `livereload` to enable a "watch" mode while performing PDF generation: [Combine with livereload](https://py-pdf.github.io/fpdf2/CombineWithLivereload.html) - thanks to @Lucas-C
### Changed
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): the formatting output has changed in some aspects. Vertical spacing around headings and paragraphs may be slightly different, and elements at the top of the page don't have any extra spacing above anymore.
* [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): If the height of a row is governed by an image, then the default vertical alignment of the other cells is "center". This was "top".
* variable-width non-breaking space (NBSP) support [issue #834](https://github.com/PyFPDF/fpdf2/issues/834)
This change was made for consistency between row-height governed by text or images. The old behaviour can be enforced using the new vertical alignment parameter.
### Fixed
* [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table) & [`FPDF.multi_cell()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell): when some horizontal padding was set, the text was not given quite enough space - thanks to @gmischler
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) can now handle formatting tags within paragraphs without adding extra line breaks (except in table cells for now) - thanks to @gmischler
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): the font size in HTML `<pre>` and `<code>` tags is not fixed to 11 pica anymore, but adapts to the preceding text - thanks to @gmischler
* [`FPDF.ln()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.ln), when called before any text has been written, will now use the current font height instead of doing nothing - thanks to @gmischler -  _cf._ issue [#937](https://github.com/py-pdf/fpdf2/issues/937)
* [`FPDF.image()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.image), when provided a `BytesIO` instance, does not close it anymore - _cf._ issue [#881](https://github.com/py-pdf/fpdf2/issues/881) - thanks to @Lucas-C
* Invalid characters were being generated when a string contains parentheses - thanks to @andersonhc - _cf._ issue [#884](https://github.com/py-pdf/fpdf2/issues/884)
* Frozen Glyph dataclass was causing problems for FPDFRecorder with TTF fonts - thanks to @andersonhc - _cf._ issue [#890](https://github.com/py-pdf/fpdf2/issues/890)
* Edge case when parsing a Markdown link followed by a newline - _cf._ issue [#916](https://github.com/py-pdf/fpdf2/issues/916), and when bold/italics/underline markers are repeated
* Zoom not set correctly when a numeric value was set in [`set_display_mode()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_display_mode) - _cf._ issue [#926](https://github.com/py-pdf/fpdf2/issues/926)
* [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): images no longer overlap with cell borders - thanks to @RubendeBruin - _cf._ issue [#892](https://github.com/py-pdf/fpdf2/issues/892)
* Encryption of strings containing non-latin characters - thanks to @andersonhc - _cf._ issue [#933](https://github.com/py-pdf/fpdf2/issues/933)
* Handling of fragments with zero-length - thanks to @SaiHarshaK - _cf._ issue [#902](https://github.com/py-pdf/fpdf2/issues/902)
### Deprecated
* to improve naming consistency, the `txt` parameters of `FPDF.cell()`, `FPDF.multi_cell()`, `FPDF.text()` & `FPDF.write()` have been renamed to `text`

## [2.7.5] - 2023-08-04
### Added
- [`FPDF.set_text_shaping()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_text_shaping): new method to perform text shaping using **Harfbuzz** - [documentation](https://py-pdf.github.io/fpdf2/TextShaping.html) - thanks to @andersonhc in [PR #820](https://github.com/py-pdf/fpdf2/pull/820)
- [`FPDF.mirror()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.mirror) - New method: [documentation page](https://py-pdf.github.io/fpdf2/Transformations.html) - Contributed by @sebastiantia
- [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): new optional parameters `gutter_height`, `gutter_width` and `wrapmode`. Links can also be added to cells by passing a `link` parameter to [`Row.cell()`](https://py-pdf.github.io/fpdf2/fpdf/table.html#fpdf.table.Row.cell)
- [`FPDF.multi_cell()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell): has a new optional `center` parameter to position the cell horizontally at the center of the page
- New AES-256 encryption: [documentation](https://py-pdf.github.io/fpdf2/Encryption.html#encryption-method) - thanks to @andersonhc in [PR #872](https://github.com/py-pdf/fpdf2/pull/872)
- Added tutorial in Khmer language: [ភាសខ្មែរ](https://py-pdf.github.io/fpdf2/Tutorial-km.html) - thanks to @kuth-chi
- Added tutorial in [日本語](https://py-pdf.github.io/fpdf2/Tutorial-ja.html) - thanks to @alcnaka
- Better documentation & errors when facing HTML rendering limitations for `<table>` tags: <https://py-pdf.github.io/fpdf2/HTML.html>
### Fixed
- [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): the `colspan` setting has been fixed - [documentation](https://py-pdf.github.io/fpdf2/Tables.html#column-span)
- [`FPDF.image()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.image): allowing images path starting with `data` to be passed as input
- text overflow is better handled by `FPDF.write()` & `FPDF.write_html()` - _cf._ [issue #847](https://github.com/py-pdf/fpdf2/issues/847)
- the initial text color is preserved when using `FPDF.write_html()` - _cf._ [issue #846](https://github.com/py-pdf/fpdf2/issues/846)
- PDF metadata not encrypted - _cf._ [issue #865](https://github.com/py-pdf/fpdf2/issues/865)
- handle superscript and subscript correctly when rendering `TextLine`- thanks to @Tolker-KU - _cf._ [Pull Request #862](https://github.com/py-pdf/fpdf2/pull/862)
- make sure warnings always point to the users code - _cf._ [Pull request #869](https://github.com/py-pdf/fpdf2/pull/869)
### Deprecated
- the `center` optional parameter of [`FPDF.cell()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.cell) is **no more** deprecated, as it allows for horizontal positioning, which is different from text alignment control with `align="C"`

## [2.7.4] - 2023-04-28
### Added
- [`FPDF.image()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.image): CMYK images can now be inserted directly by passing them into the image method. Contributed by @devdev29
- documentation on how to embed `graphs` and `charts` generated using `Pygal` lib: [documentation section](https://py-pdf.github.io/fpdf2/Maths.html#using-pygal) - thanks to @ssavi-ict
- documentation on how to use `fpdf2` with [FastAPI](https://fastapi.tiangolo.com/): <https://py-pdf.github.io/fpdf2/UsageInWebAPI.html#FastAPI> - thanks to @KamarulAdha
- [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): `<table>` elements can now be aligned left or right on the page using `align=`
- [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): a custom font can now be specified for `<code>` & `<pre>` elements, using the new optional parameter `pre_code_font`
### Fixed
- [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): images no more overflow cells
- [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): text overflow in the last cell of the header row is now properly handled
- [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): when `align="RIGHT"` is provided, the page right margin is now properly taken in consideration
### Changed
- [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) does not render the top row as a header, in bold with a line below, when no `<th>` are used, in order to be more backward-compatible with earlier versions of `fpdf2` - _cf._ [#740](https://github.com/py-pdf/fpdf2/issues/740)
### Deprecated
- the `split_only` optional parameter of [`FPDF.multi_cell()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell), which is replaced by two new distincts optional parameters: `dry_run` & `output`

## [2.7.3] - 2023-04-03
### Fixed
- removed a debug `print()` statement left in `output.py:OutputProducer._add_fonts()` 🤦‍♂️ - A rule was also added to `.pre-commit-config.yaml` to avoid this to happen again.

## [2.7.2] - 2023-04-03
### Fixed
- custom fonts can be used with `FPDF.table()` without triggering a `TypeError: cannot pickle 'dict_keys' object` - thanks @aeris07 for the bug report
- the SVG parser now accepts `<rect>` with `width` / `height` defined as percents
### Added
- documentation on how to generate Code128 barcodes using the `python-barcode` lib: [documentation section](https://py-pdf.github.io/fpdf2/Barcodes.html#Code128)

## [2.7.1] - 2023-03-27
### Changed
- renamed `fonts.FontStyle` to [`fonts.FontFace`](https://py-pdf.github.io/fpdf2/fpdf/fonts.html#fpdf.fonts.FontFace), and `FPDF.use_font_style` to [`FPDF.use_font_face`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.FPDF.FPDF.use_font_face), to avoid confusions with `FPDF.font_style`
- new translation of the tutorial in [বাংলা](https://py-pdf.github.io/fpdf2/Tutorial-bn.html) - thanks to @ssavi-ict

## [2.7.0] - 2023-03-27
### Added
- new method [`FPDF.table()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.table): [documentation](https://py-pdf.github.io/fpdf2/Tables.html)
- [`FPDF.image()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.image) has a new `keep_aspect_ratio` optional boolean parameter, to fit it inside a given rectangle: [documentation](https://py-pdf.github.io/fpdf2/Images.html#fitting-an-image-inside-a-rectangle)
- [`FPDF.multi_cell()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell) and [`FPDF.write()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write) now accept a `wrapmode` argument for word or character based line wrapping ("WORD"/"CHAR"), thanks to @gmischler
- new method [`FPDF.set_fallback_fonts()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_fallback_fonts) allow alternative fonts to be provided if a character on the text is not available on the currently set font - thanks to @andersonhc
- for inserted images that have an ICC Profile, this profile is now extracted and embedded; they should now be honored by PDF viewers - thanks to @eroux
- new methods: [`FPDF.preload_image()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.preload_image) & [`FPDF.use_font_style()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.use_font_style)
- new translation of the tutorial in [简体中文](https://py-pdf.github.io/fpdf2/Tutorial-zh.html) - thanks to @Bubbu0129
- documentation on how to embed static [Plotly](https://plotly.com/python/) charts: [link to docs](https://py-pdf.github.io/fpdf2/Maths.html)
- additional linter / static code analyser in GitHub Actions CI pipeline: [semgrep](https://github.com/returntocorp/semgrep)
### Fixed
- outlines & hyperlinks were not working on encrypted files - thanks to @andersonhc
- a bug was introduced in the previous release (2.6.1): `FPDF.set_link()` could not update links generated with `add_link()`
- unicode (non limited to ASCII) text can now be provided as metadata [#685](https://github.com/py-pdf/fpdf2/issues/685)
- all `TitleStyle` constructor parameters are now effectively optional
- memory usage was reduced by 10 MiB in some cases, thanks to a small optimization in using `fonttools`
### Changed
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) now uses the new [`FPDF.table()`](https://py-pdf.github.io/fpdf2/Tables.html) method to render `<table>` tags. As a consequence, vertical space before `<table>` tags has sometimes been reduced.
- vector images parsing is now more robust: `fpdf2` can now embed SVG files without `viewPort` or no `height` / `width`
- bitonal images are now encoded using `CCITTFaxDecode`, reducing their size in the PDF document - thanks to @eroux
- when possible, JPG and group4 encoded TIFFs are now embedded directly without recompression - thanks to @eroux
### Removed
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) now uses the new [`FPDF.table()`](https://py-pdf.github.io/fpdf2/Tables.html) method to render `<table>` tags. As a consequence, it does not support the `height` attribute defined on `<td>` / `<th>` tags anymore, nor `height` / `width` attributes defined on `<img>` tags inside cells, nor `width` attributes defined on `<thead>` / `<tfoot>` tags.

## [2.6.1] - 2023-01-13
### Added
* support for PDF **encryption** (RC4 and AES-128): [documentation page](https://py-pdf.github.io/fpdf2/Encryption.html) - thanks to @andersonhc
* [`FPDF.skew()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.skew) - New method: [documentation page](https://py-pdf.github.io/fpdf2/Transformations.html) - thanks to @erap129
* ensured support for Python 3.11
* [`FPDF.image()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.image): the `x` parameter now accepts a value of `"C"` / `Align.C` / `"R"` / `Align.R` to horizontally position the image centered or aligned right
* [`FPDF.image()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.image): dimensions can now be provided to set the intrinsic image width & height before storing it in the PDF
* [`FPDF.cell()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.cell) & [`FPDF.multi_cell()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell): support for `[]()` hyperlinks when `markdown=True`
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): support for `line-height` attribute of paragraph (`<p>`) - thanks to @Bubbu0129
* documentation on [useful tools to manipulate PDFs](https://py-pdf.github.io/fpdf2/Development.html#useful-tools-to-manipulate-pdfs)
* show a warning if the font being used doesn't have all the necessary glyphs for the text - thanks to @andersonhc
### Changed
* [`FPDF.add_link()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.add_link) creates a link to the current page by default, and now accepts optional parameters: `x`, `y`, `page` & `zoom`.
  Hence calling [`set_link()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_link) is not needed anymore after creating a link with `add_link()`.
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html) now generates warnings for unclosed HTML tags, unless `warn_on_tags_not_matching=False` is set
### Fixed
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): a `ValueError: Incoherent hierarchy` could be raised with some headings hierarchy
* [`FPDF.write_html()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write_html): `<img>` without `height` attribute overlaps with the following content [#632](https://github.com/py-pdf/fpdf2/issues/632) - thanks to @Bubbu0129
* [`FPDF.image()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.image): performance issue with adding large images with `FlateDecode` image filter [#644](https://github.com/py-pdf/fpdf2/pull/644) - thanks to @Markovvn1
* [`FPDF.add_font()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.add_font): fix support for upper case font file name [#638](https://github.com/py-pdf/fpdf2/issues/638) - thanks to @CY-Qiu

## [2.6.0] - 2022-11-20
### Added
- demonstration Jupyter notebook: [tutorial/notebook.ipynb](https://github.com/py-pdf/fpdf2/blob/master/tutorial/notebook.ipynb)
- new [`.default_page_dimensions`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.default_page_dimensions) property on `FPDF` instances
- support for description list (`<dl>`), description titles (`<dt>`), description details (`<dd>`) and code blocks (`<code>`) in `write_html()` - thanks to @yk-jp & @seanpmulholland
- support for monochromatic images (PIL `image.mode == '1'`) thanks to @GerardoAllende
- the 1000+ unit tests suite is now executed under Linux **<ins>and</ins>** Windows, with extra timing & memory usage checks ensuring we control `fpdf2` resource usage
- new translation of the tutorial in [עברית](https://py-pdf.github.io/fpdf2/Tutorial-he.html), thanks to @TzviGreenfeld
- new documentation for using [PyPDF2](https://github.com/py-pdf/PyPDF2) with `fpdf2`, added by @devdev29: https://py-pdf.github.io/fpdf2/CombineWithPyPDF2.html
- new documentation for using [Jinja](https://jinja.palletsprojects.com/) with `fpdf2`: https://py-pdf.github.io/fpdf2/TemplatingWithJinja.html
### Deprecated
- `HTMLMixin` is deprecated, and not needed anymore: **the `write_html()` method is now natively available in the `FPDF` class** - thanks to @yk-jp
### Removed
- `open()` & `close()` methods, that were only used internally and should never have been called by end-user code
- `FPDF.state`, which was an instance of the `DocumentState` enum, and has been replaced by moving the final rendering logic into a new `fpdf.output` module
### Fixed
- after an "empty" `cell()`, `ln()` applied a line height of zero [#601](https://github.com/py-pdf/fpdf2/issues/601)
- when using `multi_cell()` with `max_line_height` to render multiline text, the last line is now rendered like all the others
- templates don't leak graphics state changes to their surroundings anymore; [#570](https://github.com/py-pdf/fpdf2/issues/570)
- automatic page break is never performed on an empty page (when the Y position is at the top margin)
- fixed [`insert_toc_placeholder()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.insert_toc_placeholder) usage with [`footer()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.footer) and `{{nb}}`; [#548](https://github.com/py-pdf/fpdf2/issues/548)
- the SVG parser now accepts `stroke-width` attribute values with an explicit unit, thanks to @gmischler; [#526](https://github.com/py-pdf/fpdf2/issues/526)
- the SVG parser now accepts absolute units for `width` and `height` attributes, thanks to @darioackermann; [#555](https://github.com/py-pdf/fpdf2/issues/555)
- `write_html()` method now correctly handles whitespace when parsing HTML. `<pre></pre>` blocks still maintain spaces, tabs and line breaks.
### Changed
- the first parameter of `FPDF.add_font()` is now **optional**: if it is not provided, the base name of the `fname` font path is used to define the font family. Hence `pdf.add_font(fname="fonts/NotoSansArabic.ttf")` will define a font named `NotoSansArabic`.
- the output of [`embed_file()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.embed_file) is now a `PDFEmbeddedFile`, not a string, but the internal file name can be retrieved through its `.basename` property
- forbid use of `get_y()` & `local_context()` inside `unbreakable()` as it is currently not supported; [#557](https://github.com/py-pdf/fpdf2/discussions/557)
- [fontTools](https://fonttools.readthedocs.io/en/latest/) minimal version requirement set to 4.34.0; [#524](https://github.com/py-pdf/fpdf2/issues/524)

## [2.5.7] - 2022-09-08
### Added
- support for subscript, superscript, nominator and denominator char positioning as well as `<sub>` and `<sup>` HTML tags, thanks to @gmischler: [link to documentation](https://py-pdf.github.io/fpdf2/TextStyling.html#subscript-superscript-and-fractional-numbers)
- [`set_page_background()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_page_background): new method added by @semaeostomea: [link to documentation](https://py-pdf.github.io/fpdf2/PageFormatAndOrientation.html#per-page-format-orientation-and-background)
- [`embed_file()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.embed_file) & [`file_attachment_annotation()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.file_attachment_annotation): new methods to add file attachments - [link to documentation](https://py-pdf.github.io/fpdf2/FileAttachments.html)
- a new method [`set_char_spacing()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_char_spacing) allows to increase the spacing between individual characters, thanks to @gmischler: [link to documentation](https://py-pdf.github.io/fpdf2/TextStyling.html)
- workaround by @semaeostomea to support arabic and right-to-left scripts: [link to documentation](https://py-pdf.github.io/fpdf2/Unicode.html#right-to-left-arabic-script-workaround)
- documentation on shapes styling: [link to documentation](https://py-pdf.github.io/fpdf2/Shapes.html#path-styling)
- documentation on sharing the images cache among FPDF instances: [link to documentation](https://py-pdf.github.io/fpdf2/Images.html#sharing-the-image-cache-among-fpdf-instances)

### Changed
- HTML headings are now rendered with an additional leading of 20% the font size above and below them; [#520](https://github.com/py-pdf/fpdf2/issues/520)
- `fpdf2` now uses [fontTools](https://fonttools.readthedocs.io/en/latest/) to read and embed fonts in the PDF, thanks to @gmischler and @RedShy
- since the fonttools library offers similar functionality, the dependency to "svg.path" is gone again, thanks to @gmischler; [#525](https://github.com/py-pdf/fpdf2/issues/525)

### Fixed
- text following a HTML heading can't overlap with that heading anymore, thanks to @gmischler
- `arc()` not longer renders artefacts at intersection point, thanks to @Jmillan-Dev; [#488](https://github.com/py-pdf/fpdf2/issues/488)
- [`write_html()`](https://py-pdf.github.io/fpdf2/HTML.html):
    * `<em>` & `<strong>` HTML tags are now properly supported - they were ignored previously; [#498](https://github.com/py-pdf/fpdf2/issues/498)
    * `bgcolor` is now properly supported in `<table>` tags; [#512](https://github.com/py-pdf/fpdf2/issues/512)
- the `CreationDate` of PDFs & embedded files now includes the system timezone

## [2.5.6] - 2022-08-16
### Added
- new methods to allow signing PDF documents: [link to docs](https://py-pdf.github.io/fpdf2/Signing.html)
- support for colors defined with the `rgb()` syntax in SVG images - _cf._ [#480](https://github.com/py-pdf/fpdf2/issues/480)
- New translation of the tutorial in [Ελληνικά](https://py-pdf.github.io/fpdf2/Tutorial-gr.html), thanks to @sokratisvas
### Changed
- an `/ID` is now inserted in the trailer dictionary of all PDF documents generated.
  This ID can be controlled through the new [file_id()](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.file_id) method.
- the [svg.path](https://pypi.org/project/svg.path/) package was added as a dependency to better parse SVG images
### Fixed
- `font_stretching` doesn't make text spill out of `multi_cell()` and `write()` boundaries anymore, thanks to @gmischler
- `local_context()` now always restores the correct font settings after finishing, thanks to @gmischler
- properly parsing single-digits arguments in SVG paths - _cf._ [#450](https://github.com/py-pdf/fpdf2/issues/450)
- document outline encoding: it was found to be broken when using a thai font - _cf._ [#458](https://github.com/py-pdf/fpdf2/issues/458)

## [2.5.5] - 2022-06-17
### Added
- a new option `align="X"` to `.cell()` and `.multi_cell()` allows to center text around the current x position, thanks to @gmischler
- allowing to provide an [`AnnotationName`](https://py-pdf.github.io/fpdf2/fpdf/enums.html#fpdf.enums.AnnotationName)
  and [`AnnotationFlags`](https://py-pdf.github.io/fpdf2/fpdf/enums.html#fpdf.enums.AnnotationFlag)
  onto [text_annotation()](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.text_annotation)
- allowing correctly parsing of SVG files with CSS styling (`style="..."` attribute), thanks to @RedShy
- [`FPDF.star()`](https://py-pdf.github.io/fpdf2/Shapes.html#regular-star): new method added to draw regular stars, thanks to @digidigital and @RedShy
- [`FPDF.ink_annotation()`](https://py-pdf.github.io/fpdf2/Annotations.html#ink-annotations): new method added to add path annotations
- allowing embedding of indexed PNG images without converting them to RGB colorspace, thanks to @RedShy
- allowing to change appearance of [highlight annotations](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.highlight) by specifying a [`TextMarkupType`](https://py-pdf.github.io/fpdf2/fpdf/enums.html#fpdf.enums.TextMarkupType)
- documentation on how to control objects transparency: [link to docs](https://py-pdf.github.io/fpdf2/Transparency.html)
- documentation on how to create tables and charts using [pandas](https://pandas.pydata.org/) DataFrames: [link to docs](https://py-pdf.github.io/fpdf2/Maths.html), thanks to @iwayankurniawan
- added argument `round_corners` to `FPDF.rect()` that allows to draw rectangles with round corners: [link to docs](https://py-pdf.github.io/fpdf2/Shapes.html#rectangle) - thanks to @gonzalobarbaran
### Changed
- `FPDF.add_highlight()` as been renamed into [`FPDF.highlight()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.highlight)
### Fixed
- support for `"x"` & `"y"` attributes in SVG `<use>` tags - _cf._ [#446](https://github.com/py-pdf/fpdf2/issues/446)
- `CreationDate` of PDFs generated, that was broken - _cf._ [#451](https://github.com/py-pdf/fpdf2/issues/451)
- `multi_cell()` and `write()` ignored a trailing newline character in the supplied text since 2.5.1 - fixed thanks to @gmischler

## [2.5.4] - 2022-05-05
### Added
- new `FPDF.page_mode` property, allowing to display a PDF automatically in **full screen**: [link to docs](https://py-pdf.github.io/fpdf2/PageFormatAndOrientation.html#full-screen)
- new `FPDF.viewer_preferences` property: [link to docs](https://py-pdf.github.io/fpdf2/PageFormatAndOrientation.html#viewer-preferences)
### Fixed
- removed a debug `print()` statement (`multi_cell: new_x=... new_y=...`) that had been left in [multi_cell()](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell) method 🤦‍♂️
- preserved backward compatibility with PyFPDF for passing positional arguments to `cell()` & `multi_cell()`, which was broken in 2.5.2
### Modified
- when [`regular_polygon()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.regular_polygon) is called with `style="f"`,
  the shape outline is not drawn anymore. Use `style="DF"` to also draw a line around its perimeter.
### Deprecated
- the `fill` parameter of the [`polygon()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.polygon)
  & [`polyline()`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.polyline) methods have been replaced by a `style` argument,
  offering more control

## [2.5.3] - 2022-05-03
### Added
- new `round_clip()` & `elliptic_clip()` image clipping methods: [link to docs](https://py-pdf.github.io/fpdf2/Images.html#image-clipping)
- `CoerciveEnum` subclasses have been added: [`Align`](https://py-pdf.github.io/fpdf2/fpdf/enums.html#fpdf.enums.Align) & [`RenderStyle`](https://py-pdf.github.io/fpdf2/fpdf/enums.html#fpdf.enums.RenderStyle)
- documentation on how to embed Matplotlib charts: [link to docs](https://py-pdf.github.io/fpdf2/Maths.html)
- documentation on how to use `fpdf2` with [Flask](https://flask.palletsprojects.com), [streamlit](https://streamlit.io/), AWS lambdas: [link to docs](https://py-pdf.github.io/fpdf2/UsageInWebAPI.html)
- documentation on how to store PDFs in a database with [SQLAlchemy](https://www.sqlalchemy.org/): [link to docs](https://py-pdf.github.io/fpdf2/DatabaseStorage.html)
### Modified
- `TextMode`, `XPos` & `YPos` now inherit from `CoerciveEnum` and hence can simply be passed as string parameters
### Fixed
- infinite loop when calling `.multi_cell()` without enough horizontal space - _cf._ [#389](https://github.com/py-pdf/fpdf2/issues/389)
### Removed
- support for `.pkl` files passed to `add_font()`. This was deprecated since v2.5.1.
  As a consequence, `fpdf2` no more uses the `pickle` module \o/

## [2.5.2] - 2022-04-13
### Added
- new parameters `new_x` and `new_y` for `cell()` and `multi_cell()`, replacing `ln=0`, thanks to @gmischler
- new `highlight()` method to insert highlight annotations: [documentation](https://py-pdf.github.io/fpdf2/Annotations.html#highlights)
- new `offset_rendering()` method: [documentation](https://py-pdf.github.io/fpdf2/PageBreaks.html#unbreakable-sections)
- new `.text_mode` property: [documentation](https://py-pdf.github.io/fpdf2/TextStyling.html#text_mode)
- the page structure of the documentation has been revised, with a new page about [adding text](https://py-pdf.github.io/fpdf2/Text.html), thanks to @gmischler
- a warning is now raised if a context manager is used inside an `unbreakable()` section, which is not supported
### Changed
- `local_context()` can now "scope" even more properties, like `blend_mode`: [documentation](https://py-pdf.github.io/fpdf2/Images.html#blending-images)
### Fixed
- No font properties should be leaked anymore after using markdown or in any other situations (_cf._ [#359](https://github.com/py-pdf/fpdf2/issues/349)), thanks to @gmischler
- If `multi_cell(align="J")` is given text with multiple paragraphs (text followed by an empty line) at once, it now renders the last line of each paragraph left-aligned,
  instead of just the very last line (_cf._ [#364](https://github.com/py-pdf/fpdf2/issues/364)), thanks to @gmischler
- a regression: now again `multi_cell()` always renders a cell, even if `txt` is an empty string - _cf._ [#349](https://github.com/py-pdf/fpdf2/issues/349)
- a bug with string width calculation when Markdown is enabled - _cf._ [#351](https://github.com/py-pdf/fpdf2/issues/351)
- a few bugs when parsing some SVG files - _cf._ [#356](https://github.com/py-pdf/fpdf2/issues/356), [#358](https://github.com/py-pdf/fpdf2/issues/358) & [#376](https://github.com/py-pdf/fpdf2/issues/376)
- a bug when using `multi_cell(..., split_only=True)` inside an `unbreakable` section - _cf._ [#359](https://github.com/py-pdf/fpdf2/issues/359)
### Deprecated
- The parameter `ln` to `cell()` and `multi_cell()` is now deprecated: use `new_x` and `new_y` instead.
- The parameter `center` to `cell()` is now deprecated, use `align="C"` instead.

## [2.5.1] - 2022-03-07
### Added
- The documentation outline is revised, and a page about creating Text added, thanks to @gmischler
- support for soft-hyphen (`\u00ad`) break in `write()`, `cell()` & `multi_cell()` calls - thanks @oleksii-shyman & @gmischler!
  Documentation: [Line breaks](https://py-pdf.github.io/fpdf2/LineBreaks.html)
- new documentation page on [Emojis, Symbols & Dingbats](https://py-pdf.github.io/fpdf2/EmojisSymbolsDingbats.html)
- documentation on combining `borb` & `fpdf2`: [Creating a borb.pdf.document.Document from a FPDF instance](https://py-pdf.github.io/fpdf2/borb.html)

### Changed
- `write()` now supports soft hyphen characters, thanks to @gmischler
- `fname` is now a required parameter for `FPDF.add_font()`
- `image()` method now insert `.svg` images as PDF paths
- the [defusedxml](https://pypi.org/project/defusedxml/) package was added as dependency in order to make SVG parsing safer
- log level of `_substitute_page_number()` has been lowered from `INFO` to `DEBUG`

### Fixed
- a bug when rendering Markdown and setting a custom `text_color` or `fill_color`
- a bug in `get_string_width()` with unicode fonts and Markdown enabled,
  resulting in calls to `cell()` / `multi_cell()` with `align="R"` to display nothing - thanks @mcerveny for the fix!
- a bug with incorrect width calculation of markdown text

### Deprecated
- the font caching mechanism, that used the `pickle` module, has been removed, for security reasons,
  and because it provided little performance gain, and only for specific use cases - _cf._ [issue #345](https://github.com/py-pdf/fpdf2/issues/345).
  That means that the `font_cache_dir` optional parameter of `fpdf.FPDF` constructor
  and the `uni` optional argument of `FPDF.add_font()` are deprecated.
  The `fpdf.fpdf.load_cache` function has also been removed.

To be extra clear: `uni=True` can now be removed from all calls to `FPDF.add_font()`.
If the value of the `fname` argument passed to `add_font()` ends with `.ttf`, it is considered a TrueType font.

## [2.5.0] - 2022-01-22
### Added
Thanks to @torque for contributing this massive new feature:
- add [`fpdf.drawing`](https://py-pdf.github.io/fpdf2/Drawing.html) API for composing paths from an arbitrary sequence of lines and curves.
- add [`fpdf.svg.convert_svg_to_drawing`](https://py-pdf.github.io/fpdf2/SVG.html) function to support converting basic scalable vector graphics (SVG) images to PDF paths.

### Fixed
- `will_page_break()` & `accept_page_break` are not invoked anymore during a call to `multi_cell(split_only=True)`
- Unicode characters in headings are now properly displayed in the table of content, _cf._ [#320](https://github.com/py-pdf/fpdf2/issues/320) - thanks @lcomrade

## [2.4.6] - 2021-11-16
### Added
- New `FPDF.pages_count` property, thanks to @paulacampigotto
- Temporary changes to graphics state variables are now possible using `with FPDF.local_context():`, thanks to @gmischler
- a mechanism to detect & downscale oversized images,
  _cf._ [documentation](https://py-pdf.github.io/fpdf2/Images.html#oversized-images-detection-downscaling).
  [Feedbacks](https://github.com/py-pdf/fpdf2/discussions) on this new feature are welcome!
- New `set_dash_pattern()`, which works with all lines and curves, thanks to @gmischler.
- Templates now support drawing ellipses, thanks to @gmischler
- New documentation on how to display equations, using Google Charts or `matplotlib`: [Maths](https://py-pdf.github.io/fpdf2/Maths.html)
- The whole documentation can now be downloaded as a PDF: [fpdf2-manual.pdf](https://py-pdf.github.io/fpdf2/fpdf2-manual.pdf)
- New sections have been added to [the tutorial](https://py-pdf.github.io/fpdf2/Tutorial.html), thanks to @portfedh:

    5. [Creating Tables](https://py-pdf.github.io/fpdf2/Tutorial.html#tuto-5-creating-tables)
    6. [Creating links and mixing text styles](https://py-pdf.github.io/fpdf2/Tutorial.html#tuto-6-creating-links-and-mixing-text-styles)
- New translation of the tutorial in Hindi, thanks to @Mridulbirla13: [हिंदी संस्करण](https://py-pdf.github.io/fpdf2/Tutorial-hi.html); [Deutsch](https://py-pdf.github.io/fpdf2/Tutorial-de.html), thanks to @digidigital; and [Italian](https://py-pdf.github.io/fpdf2/Tutorial-it.html) thanks to @xit4; [Русский](https://py-pdf.github.io/fpdf2/Tutorial-ru.html) thanks to @AABur; and [português](https://py-pdf.github.io/fpdf2/Tutorial-pt.html) thanks to @fuscati; [français](https://py-pdf.github.io/fpdf2/Tutorial-fr.html), thanks to @Tititesouris
- While images transparency is still handled by default through the use of `SMask`,
  this can be disabled by setting `pdf.allow_images_transparency = False`
  in order to allow compliance with [PDF/A-1](https://en.wikipedia.org/wiki/PDF/A#Description)
- [`FPDF.arc`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.arc): new method added.
  It enables to draw arcs in a PDF document.
- [`FPDF.solid_arc`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.solid_arc): new method added.
  It enables to draw solid arcs in a PDF document. A solid arc combines an arc and a triangle to form a pie slice.
- [`FPDF.regular_polygon`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.regular_polygon): new method added, thanks to @bettman-latin
### Fixed
- All graphics state manipulations are now possible within a rotation context, thanks to @gmischler
- The exception making the "x2" template field optional for barcode elements did not work correctly, fixed by @gmischler
- It is now possible to get back to a previous page to add more content, _e.g._ with a 2-column layout, thanks to @paulacampigotto
### Changed
- All template elements now have a transparent default background instead of white, thanks to @gmischler
- To reduce the size of generated PDFs, no `SMask` entry is inserted for images that are fully opaque
  (= with an alpha channel containing only 0xff characters)
- The `rect`, `ellipse` & `circle` all have a `style` parameter in common.
  They now all properly accept a value of `"D"` and raise a `ValueError` for invalid values.
### Deprecated
- `dashed_line()` is now deprecated in favor of `set_dash_pattern()`

## [2.4.5] - 2021-10-03
### Fixed
- ensure support for old field names in `Template.code39` for backward compatibility

## [2.4.4] - 2021-10-01
### Added
- `Template()` has gained a more flexible cousin `FlexTemplate()`, _cf._ [documentation](https://py-pdf.github.io/fpdf2/Templates.html), thanks to @gmischler
- markdown support in `multi_cell()`, thanks to Yeshi Namkhai
- base 64 images can now be provided to `FPDF.image`, thanks to @MWhatsUp
- documentation on how to generate datamatrix barcodes using the `pystrich` lib: [documentation section](https://py-pdf.github.io/fpdf2/Barcodes.html#datamatrix),
  thanks to @MWhatsUp
- `write_html`: headings (`<h1>`, `<h2>`...) relative sizes can now be configured through an optional `heading_sizes` parameter
- a subclass of `HTML2FPDF` can now easily be used by setting `FPDF.HTML2FPDF_CLASS`,
  _cf._ [documentation](https://py-pdf.github.io/fpdf2/DocumentOutlineAndTableOfContents.html#with-html)
### Fixed
- `Template`: `split_multicell()` will not write spurious font data to the target document anymore, thanks to @gmischler
- `Template`: rotation now should work correctly in all situations, thanks to @gmischler
- `write_html`: headings (`<h1>`, `<h2>`...) can now contain non-ASCII characters without triggering a `UnicodeEncodeError`
- `Template`: CSV column types are now safely parsed, thanks to @gmischler
- `cell(..., markdown=True)` "leaked" its final style (bold / italics / underline) onto the following cells
### Changed
- `write_html`: the line height of headings (`<h1>`, `<h2>`...) is now properly scaled with its font size
- some `FPDF` methods should not be used inside a `rotation` context, or things can get broken.
  This is now forbidden: an exception is now raised in those cases.
### Deprecated
- `Template`: `code39` barcode input field names changed from `x/y/w/h` to `x1/y1/y2/size`

## [2.4.3] - 2021-09-01
### Added
- support for **emojis**! More precisely unicode characters above `0xFFFF` in general, thanks to @moe-25
- `Template` can now insert justified text
- [`get_scale_factor`](https://py-pdf.github.io/fpdf2/fpdf/util.html#fpdf.util.get_scale_factor) utility function to obtain `FPDF.k` without having to create a document
- [`convert_unit`](https://py-pdf.github.io/fpdf2/fpdf/util.html#fpdf.util.convert_unit) utility function to convert a number, `x,y` point, or list of `x,y` points from one unit to another unit
### Changed
- `fpdf.FPDF()` constructor now accepts ints or floats as a unit, and raises a `ValueError` if an invalid unit is provided.
### Fixed
- `Template` `background` property is now properly supported - [#203](https://github.com/py-pdf/fpdf2/pull/203)
  ⚠️ Beware that its default value changed from `0` to `0xffffff`, as a value of **zero would render the background as black**.
- `Template.parse_csv`: preserving numeric values when using CSV based templates - [#205](https://github.com/py-pdf/fpdf2/pull/205)
- the code snippet to generate Code 39 barcodes in the documentation was missing the start & end `*` characters.
This has been fixed, and a warning is now triggered by the [`FPDF.code39`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.code39) method when those characters are missing.
### Fixed
- Detect missing `uni=True` when loading cached fonts (page numbering was missing digits)

## [2.4.2] - 2021-06-29
### Added
- disable font caching when `fpdf.FPDF` constructor invoked with `font_cache_dir=None`, thanks to @moe-25 !
- [`FPDF.circle`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.circle): new method added, thanks to @viraj-shah18 !
- `write_html`: support setting HTML font colors by name and short hex codes
- [`FPDF.will_page_break`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.will_page_break)
utility method to let users know in advance when adding an element will trigger a page break.
This can be useful to repeat table headers on each page for example,
_cf._ [documentation on Tables](https://py-pdf.github.io/fpdf2/Tables.html#repeat-table-header-on-each-page).
- [`FPDF.set_link`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_link) now support a new optional `x` parameter to set the horizontal position after following the link
### Fixed
- fixed a bug when `fpdf.Template` was used to render QRCodes, due to a forced conversion to string (#175)

## [2.4.1] - 2021-06-12
### Fixed
- erroneous page breaks occurred for full-width / full-height images
- rendering issue of non-ASCII characters with unicode fonts

## [2.4.0] - 2021-06-11
### Changed
- now `fpdf2` uses the newly supported `DCTDecode` image filter for JPEG images,
  instead of `FlateDecode` before, in order to improve the compression ratio without any image quality loss.
  On test images, this reduced the size of embedded JPEG images by 90%.
- `FPDF.cell`: the `w` (width) parameter becomes optional, with a default value of `None`, meaning to generate a cell with the size of the text content provided
- the `h` (height) parameter of the `cell`, `multi_cell` & `write` methods gets a default value change, `None`, meaning to use the current font size
- removed the useless `w` & `h` parameters of the `FPDF.text_annotation()` method
### Added
- new `FPDF.add_action()` method, documented in the [Annotations section](https://py-pdf.github.io/fpdf2/Annotations.html)
- `FPDF.cell`: new optional `markdown=True` parameter that enables basic Markdown-like styling: `**bold**, __italics__, --underlined--`
- `FPDF.cell`: new optional boolean `center` parameter that positions the cell horizontally
- `FPDF.set_link`: new optional `zoom` parameter that sets the zoom level after following the link.
  Currently ignored by Sumatra PDF Reader, but observed by Adobe Acrobat reader.
- `write_html`: now support `align="justify"`
- new method `FPDF.image_filter` to control the image filters used for images
- `FPDF.add_page`: new optional `duration` & `transition` parameters
  used for [presentations (documentation page)](https://py-pdf.github.io/fpdf2/Presentations.html)
- extra documentation on [how to configure different page formats for specific pages](https://py-pdf.github.io/fpdf2/PageFormatAndOrientation.html)
- support for Code 39 barcodes in `fpdf.template`, using `type="C39"`
### Fixed
- avoid an `Undefined font` error when using `write_html` with unicode bold or italics fonts
### Deprecated
- the `FPDF.set_doc_option()` method is deprecated in favour of just setting the `core_fonts_encoding` property
  on an instance of `FPDF`
- the `fpdf.SYSTEM_TTFONTS` configurable module constant is now ignored

## [2.3.5] - 2021-05-12
### Fixed
- a bug in the `deprecation` module that prevented to configure `fpdf2` constants at the module level

## [2.3.4] - 2021-04-30
### Fixed
- a "fake duplicates" bug when a `Pillow.Image.Image` was passed to `FPDF.image`

## [2.3.3] - 2021-04-21
### Added
- new features: **document outline & table of contents**! Check out the new dedicated [documentation page](https://py-pdf.github.io/fpdf2/DocumentOutlineAndTableOfContents.html) for more information
- new method `FPDF.text_annotation` to insert... Text Annotations
- `FPDF.image` now also accepts an `io.BytesIO` as input
### Fixed
- `write_html`: properly handling `<img>` inside `<td>` & allowing to center them horizontally

## [2.3.2] - 2021-03-27
### Added
- `FPDF.set_xmp_metadata`
- made `<li>` bullets & indentation configurable through class attributes, instance attributes or optional method arguments, _cf._ [`test_customize_ul`](https://github.com/py-pdf/fpdf2/blob/2.3.2/test/html/test_html.py#L242)
### Fixed
- `FPDF.multi_cell`: line wrapping with justified content and unicode fonts, _cf._ [#118](https://github.com/py-pdf/fpdf2/issues/118)
- `FPDF.multi_cell`: when `ln=3`, automatic page breaks now behave correctly at the bottom of pages

## [2.3.1] - 2021-02-28
### Added
- `FPDF.polyline` & `FPDF.polygon` : new methods added by @uovodikiwi - thanks!
- `FPDF.set_margin` : new method to set the document right, left, top & bottom margins to the same value at once
- `FPDF.image` now accepts new optional `title` & `alt_text` parameters defining the image title
  and alternative text describing it, for accessibility purposes
- `FPDF.link` now honor its `alt_text` optional parameter and this alternative text describing links
  is now properly included in the resulting PDF document
- the document language can be set using `FPDF.set_lang`
### Fixed
- `FPDF.unbreakable` so that no extra page jump is performed when `FPDF.multi_cell` is called inside this context
### Deprecated
- `fpdf.FPDF_CACHE_MODE` & `fpdf.FPDF_CACHE_DIR` in favor of a configurable new `font_cache_dir` optional argument of the `fpdf.FPDF` constructor

## [2.3.0] - 2021-01-29
Many thanks to [@eumiro](https://github.com/py-pdf/fpdf2/pulls?q=is%3Apr+author%3Aeumiro) & [@fbernhart](https://github.com/py-pdf/fpdf2/pulls?q=is%3Apr+author%3Aeumiro) for their contributions to make `fpdf2` code cleaner!
### Added
- `FPDF.unbreakable` : a new method providing a context-manager in which automatic page breaks are disabled.
  _cf._ https://py-pdf.github.io/fpdf2/PageBreaks.html
- `FPDF.epw` & `FPDF.eph` : new `@property` methods to retrieve the **effective page width / height**, that is the page width / height minus its horizontal / vertical margins.
- `FPDF.image` now accepts also a `Pillow.Image.Image` as input
- `FPDF.multi_cell` parameters evolve in order to generate tables with multiline text in cells:
  * its `ln` parameter now accepts a value of `3` that sets the new position to the right without altering vertical offset
  * a new optional `max_line_height` parameter sets a maximum height of each sub-cell generated
- new documentation pages : how to add content to existing PDFs, HTML, links, tables, text styling & page breaks
- all PDF samples are now validated using 3 different PDF checkers
### Fixed
- `FPDF.alias_nb_pages`: fixed this feature that was broken since v2.0.6
- `FPDF.set_font`: fixed a bug where calling it several times, with & without the same parameters,
prevented strings passed first to the text-rendering methods to be displayed.
### Deprecated
- the `dest` parameter of `FPDF.output` method

## [2.2.0] - 2021-01-11
### Added
- new unit tests, a code formatter (`black`) and a linter (`pylint`) to improve code quality
- new boolean parameter `table_line_separators` for `write_html` & underlying `HTML2FPDF` constructor
### Changed
- the documentation URL is now simply https://py-pdf.github.io/fpdf2/
### Removed
- dropped support for external font definitions in `.font` Python files, that relied on a call to `exec`
### Deprecated
- the `type` parameter of `FPDF.image` method
- the `infile` parameter of `Template` constructor
- the `dest` parameter of `Template.render` method

## [2.1.0] - 2020-12-07
### Added
* [Introducing a rect_clip() function](https://github.com/reingart/pyfpdf/pull/158)
* [Adding support for Contents alt text on Links](https://github.com/reingart/pyfpdf/pull/163)
### Modified
* [Making FPDF.output() x100 time faster by using a bytearray buffer](https://github.com/reingart/pyfpdf/pull/164)
* Fix user's font path ([issue](https://github.com/reingart/pyfpdf/issues/166) [PR](https://github.com/py-pdf/fpdf2/pull/14))
### Deprecated
* [Deprecating .rotate() and introducing .rotation() context manager](https://github.com/reingart/pyfpdf/pull/161)
### Fixed
* [Fixing #159 issue with set_link + adding GitHub Actions pipeline & badges](https://github.com/reingart/pyfpdf/pull/160)
* `User defined path to font is ignored`
### Removed
* non-necessary dependency on `numpy`
* support for Python 2

## [2.0.6] - 2020-10-26
### Added
* Python 3.9 is now supported

## [2.0.5] - 2020-04-01
### Added
* new specific exceptions: `FPDFException` & `FPDFPageFormatException`
* tests to increase line coverage in `image_parsing` module
* a test which uses most of the HTML features
### Fixed
* handling of fonts by the HTML mixin (weight and style) - thanks `cgfrost`!

## [2.0.4] - 2020-03-26
### Fixed
* images centering - thanks `cgfrost`!
* added missing import statement for `urlopen` in `image_parsing` module
* changed urlopen import from `six` library to maintain python2 compatibility

## [2.0.3] - 2020-01-03
### Added
* Ability to use a `BytesIO` buffer directly. This can simplify loading `matplotlib` plots into the PDF.
### Modified
* `load_resource` now return argument if type is `BytesIO`, else load.

## [2.0.1] - 2018-11-15
### Modified
* introduced a dependency to `numpy` to improve performances by replacing pixel regexes in image parsing (s/o @pennersr)

## [2.0.0] - 2017-05-04
### Added
* support for more recent Python versions
* more documentation
### Fixed
* PDF syntax error when version is > 1.3 due to an invalid `/Transparency` dict
### Modified
* turned `accept_page_break` into a property
* unit tests now use the standard `unittest` lib
* massive code cleanup using `flake8`
