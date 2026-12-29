# บทเรียนการใช้งาน #

เอกสารอ้างอิงเมธอดฉบับเต็ม: [เอกสาร API ของ `fpdf.FPDF`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF)

## บทที่ 1 - ตัวอย่างพื้นฐาน ##

เริ่มจากตัวอย่างคลาสสิก:

```python
{% include "../tutorial/tuto1.py" %}
```

[ไฟล์ PDF ที่ได้](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto1.pdf)

หลังจากนำเข้าไลบรารีแล้ว เราจะสร้างออบเจ็กต์ `FPDF` โดยใช้คอนสตรักเตอร์
[FPDF](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF) ที่มีค่าเริ่มต้นเป็นหน้ากระดาษ A4 แนวตั้ง และใช้หน่วยวัดเป็นมิลลิเมตร
สามารถระบุค่าเหล่านี้โดยตรงได้ดังนี้:

```python
pdf = FPDF(orientation="P", unit="mm", format="A4")
```

เราสามารถกำหนด PDF เป็นแนวนอน (`L`) หรือใช้ขนาดกระดาษอื่น
(เช่น `Letter` และ `Legal`) และหน่วยวัดอื่น (`pt`, `cm`, `in`) ได้

ขณะนี้ยังไม่มีหน้ากระดาษ จึงต้องเพิ่มหน้าด้วย
[add_page](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.add_page) จุดกำเนิดพิกัดอยู่ที่มุมซ้ายบน
และตำแหน่งปัจจุบันโดยค่าเริ่มต้นจะห่างจากขอบกระดาษ 1 ซม. เราสามารถเปลี่ยนระยะขอบได้ด้วย
[set_margins](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_margins)

ก่อนที่จะพิมพ์ข้อความ ต้องเลือกฟอนต์ด้วย
[set_font](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_font) มิฉะนั้นเอกสารจะไม่ถูกต้อง
ในตัวอย่างนี้เลือก Helvetica ตัวหนา ขนาด 16:

```python
pdf.set_font('Helvetica', style='B', size=16)
```

เราสามารถระบุตัวเอียงด้วย `I` ขีดเส้นใต้ด้วย `U` หรือใช้ตัวปกติโดยระบุสตริงว่าง (รวมถึงใช้รูปแบบร่วมกันได้)
สังเกตว่าขนาดฟอนต์ระบุเป็นพอยต์ ไม่ใช่มิลลิเมตรหรือหน่วยวัดอื่นที่ผู้ใช้กำหนด นี่เป็นข้อยกเว้นเพียงอย่างเดียว
ฟอนต์ในตัวอื่น ๆ ได้แก่ `Times`, `Courier`, `Symbol` และ `ZapfDingbats`

ตอนนี้เราสามารถพิมพ์เซลล์ด้วย [cell](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.cell)
เซลล์คือพื้นที่สี่เหลี่ยมผืนผ้าที่มีข้อความอยู่ภายใน จะมีกรอบหรือไม่ก็ได้ และจะแสดงผล ณ ตำแหน่งปัจจุบัน
เราระบุขนาด ข้อความ (จัดกึ่งกลางหรือชิดตามที่กำหนด) การวาดขอบ และตำแหน่งที่จะเลื่อนไปหลังจากพิมพ์เซลล์
(ไปทางขวา ลงด้านล่าง หรือไปยังจุดเริ่มต้นของบรรทัดถัดไป) หากต้องการเพิ่มกรอบ สามารถทำได้ดังนี้:

```python
pdf.cell(40, 10, 'Hello World!', 1)
```

หากต้องการเพิ่มเซลล์ถัดจากเซลล์เดิม จัดข้อความกึ่งกลาง และขึ้นบรรทัดใหม่ ให้ทำดังนี้:

```python
pdf.cell(60, 10, 'Powered by FPDF.', new_x="LMARGIN", new_y="NEXT", align='C')
```

**หมายเหตุ**: สามารถขึ้นบรรทัดใหม่ด้วย [ln](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.ln) ได้เช่นกัน
เมธอดนี้ยังให้เราระบุความสูงของระยะที่เลื่อนลงได้ด้วย

สุดท้าย ปิดเอกสารและบันทึกไปยังพาธไฟล์ที่กำหนดด้วย
[output](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.output)
หากไม่ส่งพารามิเตอร์ใด ๆ ให้ `output()` จะคืนบัฟเฟอร์ข้อมูล PDF ในรูปแบบ `bytearray`

## บทที่ 2 - หัวกระดาษ ท้ายกระดาษ การขึ้นหน้าใหม่ และรูปภาพ ##

ต่อไปคือตัวอย่างเอกสารสองหน้าที่มีหัวกระดาษ ท้ายกระดาษ และโลโก้:

```python
{% include "../tutorial/tuto2.py" %}
```

[ไฟล์ PDF ที่ได้](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto2.pdf)

ตัวอย่างนี้ใช้เมธอด [header](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.header) และ
[footer](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.footer) เพื่อจัดการหัวกระดาษและท้ายกระดาษของแต่ละหน้า
เมธอดทั้งสองจะถูกเรียกใช้โดยอัตโนมัติ มีอยู่ในคลาส FPDF แล้ว แต่ยังไม่ทำอะไร
ดังนั้นเราต้องสืบทอดคลาสและเขียนเมธอดทับ (override) เพื่อกำหนดการทำงานเอง

พิมพ์โลโก้ด้วยเมธอด [image](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.image)
โดยระบุตำแหน่งมุมซ้ายบนและความกว้างของรูป ความสูงจะคำนวณโดยอัตโนมัติเพื่อรักษาสัดส่วนของรูปภาพ

สำหรับการพิมพ์เลขหน้า กำหนดความกว้างเซลล์เป็นศูนย์ ซึ่งหมายความว่าเซลล์จะยาวไปจนถึงระยะขอบขวาของหน้า
จึงสะดวกต่อการจัดข้อความกึ่งกลาง เลขหน้าปัจจุบันจะได้จากเมธอด
[page_no](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.page_no)
ส่วนจำนวนหน้าทั้งหมดจะได้จากค่าพิเศษ `{nb}` ซึ่งจะถูกแทนที่ด้วยจำนวนหน้าจริงเมื่อปิดเอกสาร
(สามารถเปลี่ยนค่าพิเศษนี้ได้ด้วย [alias_nb_pages()](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.alias_nb_pages))
สังเกตการใช้เมธอด [set_y](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_y)
ซึ่งให้เรากำหนดพิกัดแนวตั้งแบบสัมบูรณ์ของหน้า โดยวัดจากด้านบนหรือด้านล่างของหน้าได้

อีกความสามารถที่น่าสนใจในตัวอย่างนี้คือการขึ้นหน้าใหม่โดยอัตโนมัติ เมื่อเซลล์กำลังจะเกินขีดจำกัดของหน้า
(ค่าเริ่มต้นอยู่ที่ 2 เซนติเมตรจากด้านล่าง) ระบบจะขึ้นหน้าใหม่และคืนค่าฟอนต์เดิม แม้ว่าหัวกระดาษและท้ายกระดาษจะเลือกฟอนต์ของตนเอง
(`helvetica`) เนื้อหาหลักก็ยังคงใช้ `Times` ต่อไป กลไกการคืนค่าอัตโนมัตินี้ใช้กับสีและความหนาของเส้นด้วย
สามารถกำหนดขีดจำกัดที่ทำให้ขึ้นหน้าใหม่ได้ด้วย
[set_auto_page_break](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_auto_page_break)

## บทที่ 3 - การขึ้นบรรทัดใหม่และการใช้สี ##

ต่อด้วยตัวอย่างการพิมพ์ย่อหน้าที่จัดข้อความชิดขอบทั้งสองด้าน พร้อมแสดงวิธีใช้สี

```python
{% include "../tutorial/tuto3.py" %}
```

[ไฟล์ PDF ที่ได้](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto3.pdf)

[ข้อความจากผลงานของ Jules Verne](https://github.com/py-pdf/fpdf2/raw/master/tutorial/20k_c1.txt)

เมธอด [get_string_width](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.get_string_width)
ใช้วัดความกว้างของสตริงด้วยฟอนต์ปัจจุบัน ในตัวอย่างนี้นำไปใช้คำนวณตำแหน่งและความกว้างของกรอบรอบชื่อเรื่อง จากนั้นกำหนดสี
(ผ่าน [set_draw_color](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_draw_color),
[set_fill_color](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_fill_color) และ
[set_text_color](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_text_color))
แล้วกำหนดความหนาเส้นเป็น 1 มม. (จากค่าเริ่มต้น 0.2 มม.) ด้วย
[set_line_width](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_line_width)
สุดท้ายจึงแสดงเซลล์ (การกำหนดพารามิเตอร์สุดท้ายเป็น true หมายถึงให้เติมสีพื้นหลัง)

เมธอดที่ใช้พิมพ์ย่อหน้าคือ [multi_cell](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell)
โดยค่าเริ่มต้นจะจัดข้อความชิดขอบทั้งสองด้าน ทุกครั้งที่ข้อความถึงขอบขวาของเซลล์หรือพบอักขระขึ้นบรรทัดใหม่ (`\n`)
ระบบจะขึ้นบรรทัดใหม่และสร้างเซลล์ใหม่ใต้เซลล์ปัจจุบันโดยอัตโนมัติ การตัดบรรทัดอัตโนมัติจะเกิดขึ้นตรงช่องว่าง
หรืออักขระ soft hyphen (`\u00ad`) ตัวสุดท้ายก่อนถึงขอบด้านขวา
เมื่อใช้ soft hyphen เป็นจุดตัดบรรทัด อักขระดังกล่าวจะแสดงเป็นยัติภังค์ปกติ แต่หากไม่ได้ใช้ตัดบรรทัดก็จะไม่แสดง

กำหนดคุณสมบัติของเอกสารสองรายการ ได้แก่ ชื่อเรื่อง
([set_title](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_title)) และผู้เขียน
([set_author](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_author))
สามารถดูคุณสมบัติเหล่านี้ได้สองวิธี วิธีแรกคือเปิดเอกสารด้วย Acrobat Reader โดยตรง ไปที่เมนู File และเลือก Document Properties
วิธีที่สอง ซึ่งทำได้ผ่านปลั๊กอินเช่นกัน คือคลิกขวาแล้วเลือก Document Properties

## บทที่ 4 - การจัดข้อความหลายคอลัมน์ ##

ตัวอย่างนี้ดัดแปลงจากตัวอย่างก่อนหน้า เพื่อแสดงวิธีจัดข้อความให้ไหลข้ามหลายคอลัมน์

```python
{% include "../tutorial/tuto4.py" %}
```

[ไฟล์ PDF ที่ได้](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto4.pdf)

[ข้อความจากผลงานของ Jules Verne](https://github.com/py-pdf/fpdf2/raw/master/tutorial/20k_c1.txt)

ความแตกต่างสำคัญจากบทก่อนหน้าคือการใช้เมธอด
[`text_columns`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.text_columns)
เมธอดนี้รวบรวมข้อความทั้งหมด (ซึ่งอาจทยอยเพิ่มเข้ามา) แล้วกระจายข้อความไปตามจำนวนคอลัมน์ที่กำหนด
พร้อมขึ้นหน้าใหม่โดยอัตโนมัติเมื่อจำเป็น สังเกตว่าในขณะที่อินสแตนซ์ `TextColumns` ทำงานในฐานะ context manager
สามารถเปลี่ยนรูปแบบข้อความและคุณสมบัติอื่น ๆ ของฟอนต์ได้ การเปลี่ยนแปลงจะมีผลเฉพาะภายในบริบทนั้น
เมื่อออกจากบริบท ระบบจะคืนค่าการตั้งค่าเดิม

## บทที่ 5 - การสร้างตาราง ##

บทเรียนนี้อธิบายการสร้างตารางสองแบบที่แตกต่างกัน เพื่อแสดงให้เห็นว่าสามารถทำอะไรได้บ้างด้วยการปรับค่าเพียงเล็กน้อย

```python
{% include "../tutorial/tuto5.py" %}
```

[ไฟล์ PDF ที่ได้](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto5.pdf) -
[ข้อมูลประเทศในรูปแบบ CSV](https://github.com/py-pdf/fpdf2/raw/master/tutorial/countries.txt)

ตัวอย่างแรกใช้วิธีพื้นฐานที่สุด โดยส่งข้อมูลให้ [`FPDF.table()`](https://py-pdf.github.io/fpdf2/Tables.html)
ผลลัพธ์เป็นตารางเรียบง่าย แต่สร้างได้อย่างรวดเร็ว

ตารางที่สองปรับปรุงเพิ่มเติมในหลายด้าน ได้แก่ การใช้สี การจำกัดความกว้างตาราง การลดความสูงของบรรทัด
การจัดหัวตารางกึ่งกลาง การกำหนดความกว้างแต่ละคอลัมน์ และการจัดตัวเลขชิดขวา นอกจากนี้ยังนำเส้นแนวนอนออก
โดยเลือก `borders_layout` จากค่าที่มีให้ใน
[`TableBordersLayout`](https://py-pdf.github.io/fpdf2/fpdf/enums.html#fpdf.enums.TableBordersLayout)

## บทที่ 6 - การสร้างลิงก์และใช้รูปแบบข้อความร่วมกัน ##

บทเรียนนี้อธิบายวิธีแทรกลิงก์ในเอกสาร PDF หลายวิธี รวมถึงการเพิ่มลิงก์ไปยังแหล่งข้อมูลภายนอก
และแสดงวิธีใช้รูปแบบข้อความที่แตกต่างกัน (ตัวหนา ตัวเอียง ขีดเส้นใต้) ภายในข้อความเดียวกัน

```python
{% include "../tutorial/tuto6.py" %}
```

[ไฟล์ PDF ที่ได้](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto6.pdf) -
[โลโก้ fpdf2](https://py-pdf.github.io/fpdf2/fpdf2-logo.png)

เมธอดใหม่สำหรับพิมพ์ข้อความในบทนี้คือ
[write()](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write)
ซึ่งคล้ายกับ [multi_cell()](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell)
มาก โดยมีความแตกต่างสำคัญดังนี้:

- บรรทัดสิ้นสุดที่ระยะขอบขวา และบรรทัดถัดไปเริ่มที่ระยะขอบซ้าย
- ตำแหน่งปัจจุบันจะเลื่อนไปอยู่ที่ท้ายข้อความ

ดังนั้นเมธอดนี้จึงช่วยให้เราพิมพ์ข้อความส่วนหนึ่ง เปลี่ยนรูปแบบฟอนต์ และพิมพ์ต่อจากตำแหน่งเดิมได้พอดี
แต่ข้อจำกัดหลักคือไม่สามารถจัดข้อความชิดขอบทั้งสองด้านเหมือนกับเมธอด
[multi_cell()](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell) ได้

ในหน้าแรกของตัวอย่าง เราใช้ [write()](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write)
เพื่อจุดประสงค์นี้ ช่วงต้นประโยคพิมพ์ด้วยรูปแบบปกติ จากนั้นใช้เมธอด
[set_font()](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_font)
เปลี่ยนเป็นแบบขีดเส้นใต้แล้วพิมพ์ส่วนที่เหลือของประโยค

ในการเพิ่มลิงก์ภายในที่ชี้ไปยังหน้าที่สอง เราใช้เมธอด
[add_link()](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.add_link)
ซึ่งสร้างลิงก์ที่เราตั้งชื่อว่า "link" สำหรับพื้นที่ที่คลิกได้ โดยชี้ไปยังหน้าอื่นภายในเอกสาร

ในการสร้างลิงก์ภายนอกผ่านรูปภาพ เราใช้เมธอด
[image()](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.image)
เมธอดนี้รองรับการส่งลิงก์เป็นอาร์กิวเมนต์ตัวหนึ่ง ซึ่งอาจเป็นลิงก์ภายในหรือภายนอกก็ได้

อีกทางเลือกหนึ่งสำหรับเปลี่ยนรูปแบบฟอนต์และเพิ่มลิงก์คือใช้เมธอด `write_html()`
ซึ่งเป็นตัวประมวลผล HTML ที่ช่วยเพิ่มข้อความ เปลี่ยนรูปแบบฟอนต์ และเพิ่มลิงก์ด้วย HTML

## บทที่ 7 - การสร้างเอกสาร PDF/A ##

_เพิ่มใน [:octicons-tag-24: 2.8.3](https://github.com/py-pdf/fpdf2/blob/master/CHANGELOG.md)_

### มาตรฐาน PDF/A ###

<b>PDF/A-1</b> ใช้ PDF เวอร์ชัน 1.4 ทรัพยากรทั้งหมด (รูปภาพ กราฟิก ฟอนต์) ต้องฝังไว้ในเอกสาร
ต้องกำหนดการจัดการสีอย่างแม่นยำและไม่ขึ้นกับแพลตฟอร์มด้วยโปรไฟล์ ICC และระบุข้อมูลเมตาของเอกสารด้วยข้อมูลเมตา XMP

<b>PDF/A-2</b> ใช้ PDF เวอร์ชัน 1.7 รองรับการบีบอัดแบบ JPEG2000 องค์ประกอบโปร่งใส ฟอนต์ OpenType และลายเซ็นดิจิทัล

สิ่งที่เพิ่มขึ้นเพียงอย่างเดียวใน <b>PDF/A-3</b> คือความสามารถในการฝังไฟล์ประเภทใดก็ได้

### ระดับความสอดคล้องตามมาตรฐาน ###

ระดับ A (Accessible) ครอบคลุมข้อกำหนดทั้งหมดของมาตรฐาน รวมถึงการกำหนดโครงสร้างเนื้อหาและลำดับการอ่านเนื้อหาภายในเอกสารอย่างถูกต้อง
ต้องสามารถแยกข้อความออกมาได้ และโครงสร้างต้องสะท้อนลำดับการอ่านตามธรรมชาติ

ระดับ B (Basic) รับประกันว่าสามารถแสดงเนื้อหาในรูปแบบที่มองเห็นได้อย่างชัดเจนและคงเดิม
โดยทั่วไปการสร้างเอกสารระดับ B ทำได้ง่ายกว่าระดับ A แต่ไม่ได้รับประกันว่าจะสามารถแยกข้อความหรือค้นหาได้ครบ 100%
จึงไม่ได้หมายความว่าจะสามารถนำเนื้อหาไปใช้ซ้ำได้โดยไม่มีปัญหาเสมอไป

ตัวอย่างการสร้างเอกสารดังกล่าว:

```python
{% include "../tutorial/tuto7.py" %}
```

[ไฟล์ PDF ที่ได้: tuto7.pdf](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto7.pdf)

เครื่องมืออย่าง [VeraPDF](https://verapdf.org/) สามารถตรวจสอบว่าเอกสาร PDF ที่สร้างขึ้นสอดคล้องตามมาตรฐานหรือไม่:

    verapdf --format text -v tutorial/tuto7.pdf

ผลลัพธ์:

    PASS fpdf2/tutorial/tuto7.pdf 3b
