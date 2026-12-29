<div dir="rtl" markdown="1">

# الدليل التعليمي #

التوثيق الكامل لأساليب الصنف `FPDF`: [`fpdf.FPDF` API doc](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF)

## الدرس 1 - مثال في أبسط صورة ##

لنبدأ بالمثال التقليدي:

```python
{% include "../tutorial/tuto1.py" %}
```

[ملف PDF الناتج](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto1.pdf)

بعد استيراد المكتبة، ننشئ كائنًا من الصنف `FPDF`. وفي هذا المثال، نستخدم
[مُنشئ الصنف](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF) بالقيم الافتراضية:
الصفحات بمقاس A4 بالوضع الطولي، ووحدة القياس هي المليمتر.
ويمكن تحديد هذه القيم بشكل صريح هكذا:

```python
pdf = FPDF(orientation="P", unit="mm", format="A4")
```

يمكن أيضًا جعل الصفحة بالوضع العرضي (`L`)، أو استخدام مقاسات أخرى
(مثل `Letter` و`Legal`) ووحدات قياس أخرى (`pt` و`cm` و`in`).

لا توجد أي صفحة حتى الآن، لذلك نضيف صفحة باستخدام
[add_page](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.add_page). نقطة الأصل هي الزاوية العليا اليسرى،
ويكون موضع المؤشر افتراضيًا على بُعد 1 سم من حواف الصفحة. ويمكن تغيير الهوامش
باستخدام [set_margins](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_margins).

قبل أن نطبع أي نص، يجب أن نختار خطًا باستخدام
[set_font](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_font)، وإلا فسيكون المستند غير صالح.
سنختار خط Helvetica الغامق بحجم 16:

```python
pdf.set_font('Helvetica', style='B', size=16)
```

كان بإمكاننا اختيار الخط المائل بالحرف `I`، أو وضع خط تحت النص بالحرف `U`، أو اختيار نمط الخط العادي
بتمرير سلسلة نصية فارغة، أو أي مزيج منها. لاحظ أن حجم الخط يُحدَّد بوحدة النقطة الطباعية (pt)
وليس بالمليمتر أو بأي وحدة أخرى تختارها، وهذا هو الاستثناء الوحيد.
الخطوط المدمجة الأخرى هي `Times` و`Courier` و`Symbol` و`ZapfDingbats`.

يمكننا الآن طباعة خلية باستخدام [cell](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.cell). الخلية مساحة
مستطيلة تحتوي على نص، ويمكن أن يكون لها إطار، وتُرسم عند موضع المؤشر الحالي.
نحدد أبعادها، ونصها ومحاذاته (في الوسط أو بمحاذاة أحد الجانبين)، وما إذا كنا نريد رسم حدود لها،
والموضع الذي ينتقل إليه المؤشر بعد إنشاء الخلية، سواء إلى اليمين أو إلى الأسفل أو إلى بداية السطر التالي.
لإضافة إطار نكتب:

```python
pdf.cell(40, 10, 'Hello World!', 1)
```

ولإضافة خلية أخرى بجانب الخلية السابقة، مع توسيط نصها والانتقال بعدها إلى السطر التالي، نكتب:

```python
pdf.cell(60, 10, 'Powered by FPDF.', new_x="LMARGIN", new_y="NEXT", align='C')
```

**ملاحظة**: يمكن كذلك الانتقال إلى سطر جديد باستخدام الأسلوب [ln](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.ln)،
الذي يتيح لك أيضًا تحديد مقدار المسافة الرأسية التي يضيفها الانتقال إلى السطر التالي.

أخيرًا، يُغلق المستند ويُحفظ في المسار المحدد باستخدام
[output](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.output). أما إذا استدعيت <code dir="ltr">output()</code> دون تمرير أي وسائط،
فسيُعيد الأسلوب المخزن المؤقت لملف PDF على هيئة كائن من النوع `bytearray`.

## الدرس 2 - رأس الصفحة وتذييلها وفاصل الصفحات والصورة ##

إليك مثالًا من صفحتين يحتوي على رأس وتذييل وشعار:

```python
{% include "../tutorial/tuto2.py" %}
```

[ملف PDF الناتج](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto2.pdf)

يستخدم هذا المثال الأسلوبين [header](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.header)
و[footer](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.footer) لمعالجة رأس الصفحة وتذييلها،
ويُستدعى الأسلوبان تلقائيًا. وهما موجودان أصلًا في الصنف FPDF لكنهما لا يفعلان شيئًا،
لذلك علينا إنشاء صنف مشتق منه وإعادة تعريفهما فيه.

يُطبع الشعار باستخدام الأسلوب [image](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.image) مع تحديد
موضع زاويته العليا اليسرى وعرضه. أما الارتفاع فيُحسب تلقائيًا
للحفاظ على نسب أبعاد الصورة.

لطباعة رقم الصفحة، نمرر القيمة صفر لعرض الخلية. ومعنى ذلك
أن تمتد الخلية حتى الهامش الأيمن للصفحة، وهذا مفيد
لتوسيط النص. ويعيد الأسلوب
[page_no](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.page_no) رقم الصفحة الحالية، أما
العدد الإجمالي فنحصل عليه بواسطة الرمز النائب `{nb}`
الذي يُستبدل بإجمالي عدد الصفحات عند إغلاق المستند (ويمكن تغيير هذا الرمز النائب باستخدام
[<span dir="ltr">alias_nb_pages()</span>](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.alias_nb_pages)).
لاحظ استخدام الأسلوب [set_y](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_y) الذي يتيح
ضبط موضع المؤشر عند نقطة مطلقة في الصفحة، بدءًا من أعلاها أو
من أسفلها.

نستخدم هنا ميزة أخرى مهمة، وهي الانتقال التلقائي إلى صفحة جديدة. فعندما
توشك خلية على تجاوز حد معيّن في الصفحة (على بُعد 2 سم من أسفلها
افتراضيًا)، يحدث الانتقال إلى الصفحة التالية، وتُستعاد إعدادات الخط السابقة. ومع أن الرأس
والتذييل يختاران خطهما الخاص (`helvetica`)، فإن متن المستند يستمر بخط `Times`.
وتنطبق آلية الاستعادة التلقائية هذه على الألوان وسُمك الخطوط المرسومة أيضًا.
ويمكن ضبط الحد الذي يؤدي إلى الانتقال إلى صفحة جديدة باستخدام
[set_auto_page_break](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_auto_page_break).


## الدرس 3 - فواصل الأسطر والألوان ##

لنتابع بمثال يطبع فقرات مضبوطة المحاذاة من الجانبين،
ويوضح أيضًا استخدام الألوان.

```python
{% include "../tutorial/tuto3.py" %}
```

[ملف PDF الناتج](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto3.pdf)

[نص جول فيرن](https://github.com/py-pdf/fpdf2/raw/master/tutorial/20k_c1.txt)

يتيح الأسلوب [get_string_width](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.get_string_width) معرفة
عرض سلسلة نصية بالخط الحالي، ونستخدمه هنا لحساب
موضع الإطار المحيط بالعنوان وعرضه. بعد ذلك نضبط الألوان
(باستخدام [set_draw_color](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_draw_color)
و[set_fill_color](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_fill_color)
و[set_text_color](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_text_color))، ونضبط سُمك الخط المرسوم
على 1 مم (بدلًا من 0.2 مم افتراضيًا) باستخدام
[set_line_width](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_line_width). وأخيرًا نطبع الخلية (وتشير
القيمة `True` للمعامل الأخير `fill` إلى وجوب تعبئة خلفية الخلية).

الأسلوب المستخدم لطباعة الفقرات هو [multi_cell](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell). وتكون محاذاة النص مضبوطة من الجانبين افتراضيًا.
وكلما بلغ السطر الطرف الأيمن للخلية أو صادف محرف السطر الجديد (<code dir="ltr">\n</code>)،
يحدث انتقال إلى سطر جديد وتُنشأ تلقائيًا خلية جديدة تحت الخلية الحالية.
ويحدث الانتقال التلقائي عند أقرب مسافة أو واصلة لينة (<code dir="ltr">\u00ad</code>) قبل الحد الأيمن.
وتُستبدل الواصلة اللينة بواصلة عادية إذا أدت إلى الانتقال إلى سطر جديد، وتُتجاهل فيما عدا ذلك.

حددنا خاصيتين للمستند: العنوان
([set_title](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_title)) والمؤلف
([set_author](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_author)). ويمكن عرض الخصائص بطريقتين.
الأولى أن تفتح المستند مباشرة في Acrobat Reader، ثم تنتقل إلى قائمة «ملف» (File)
وتختار «خصائص المستند» (Document Properties). والثانية، وهي متاحة أيضًا من
الإضافة (plug-in)، أن تنقر بزر الفأرة الأيمن وتختار «خصائص المستند».

## الدرس 4 - الأعمدة المتعددة ##

هذا المثال صيغة معدّلة من المثال السابق، ويوضح كيفية توزيع النص على عدة أعمدة.

```python
{% include "../tutorial/tuto4.py" %}
```

[ملف PDF الناتج](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto4.pdf)

[نص جول فيرن](https://github.com/py-pdf/fpdf2/raw/master/tutorial/20k_c1.txt)

الفرق الأساسي عن الدرس السابق هو استخدام الأسلوب
[`text_columns`](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.text_columns).
يجمع هذا الأسلوب النص كله، على دفعات إن لزم، ويوزعه على عدد الأعمدة المطلوب، ويُدرج فواصل الصفحات تلقائيًا عند الحاجة. لاحظ أنه يمكن تغيير أنماط النص وخصائص الخط الأخرى ما دامت نسخة `TextColumns` نشطة بدور مدير السياق (Context Manager). وتبقى هذه التغييرات محصورة داخل السياق، وعند انتهائه تُستعاد الإعدادات السابقة.


## الدرس 5 - إنشاء الجداول ##

يشرح هذا الدرس كيفية إنشاء جدولين مختلفين،
لتوضيح ما يمكن تحقيقه ببعض التعديلات البسيطة.

```python
{% include "../tutorial/tuto5.py" %}
```

[ملف PDF الناتج](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto5.pdf) -
[بيانات الدول بصيغة CSV](https://github.com/py-pdf/fpdf2/raw/master/tutorial/countries.txt)

أُنشئ المثال الأول بأبسط طريقة ممكنة، وهي تمرير البيانات إلى [<code dir="ltr">FPDF.table()</code>](https://py-pdf.github.io/fpdf2/Tables.html). النتيجة بسيطة، لكن يمكن الحصول عليها بسرعة كبيرة.

أما الجدول الثاني ففيه بعض التحسينات: ألوان، وعرض محدود للجدول، وارتفاع أقل للأسطر،
وعناوين في المنتصف، وأعمدة بعروض مخصصة، وأرقام محاذاة إلى اليمين...
كما أُزيلت الخطوط الأفقية.
وتحقق ذلك باختيار قيمة للمعامل `borders_layout` من القيم المتاحة في
[`TableBordersLayout`](https://py-pdf.github.io/fpdf2/fpdf/enums.html#fpdf.enums.TableBordersLayout).

## الدرس 6 - إنشاء الروابط والمزج بين أنماط النص ##

يشرح هذا الدرس عدة طرق لإدراج روابط داخل مستند PDF،
وكذلك إضافة روابط إلى مصادر خارجية.

ويوضح أيضًا عدة طرق لاستخدام أنماط مختلفة
(الغامق والمائل ووضع خط تحت النص) داخل النص نفسه.

```python
{% include "../tutorial/tuto6.py" %}
```

[ملف PDF الناتج](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto6.pdf) -
[شعار fpdf2](https://py-pdf.github.io/fpdf2/fpdf2-logo.png)

الأسلوب الجديد المستخدم هنا لطباعة النص هو
[<span dir="ltr">write()</span>](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write).
وهو يشبه كثيرًا
[<span dir="ltr">multi_cell()</span>](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell)،
والفرقان الأساسيان بينهما هما:

- ينتهي السطر عند الهامش الأيمن، ويبدأ السطر التالي عند الهامش
 الأيسر.
- ينتقل موضع المؤشر إلى نهاية النص.

ولذلك يتيح لنا هذا الأسلوب كتابة جزء من النص، ثم تغيير نمط الخط،
ثم المتابعة من الموضع نفسه الذي توقفنا عنده.
لكن عيبه الرئيسي أنه لا يمكننا ضبط النص من الجانبين كما
نفعل مع الأسلوب
[<span dir="ltr">multi_cell()</span>](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.multi_cell).

في الصفحة الأولى من المثال، استخدمنا
[<span dir="ltr">write()</span>](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.write)
لهذا الغرض. فقد كتبنا بداية الجملة بنمط الخط العادي،
ثم انتقلنا باستخدام الأسلوب
[<span dir="ltr">set_font()</span>](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.set_font)
إلى نمط الخط الذي تحته خط، وأكملنا الجملة.

لإضافة رابط داخلي يشير إلى الصفحة الثانية، استخدمنا الأسلوب
[<span dir="ltr">add_link()</span>](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.add_link)
لإنشاء الرابط الداخلي، وأسندنا مُعرّفه إلى المتغير `link`. ثم مررنا هذا المتغير إلى الأسلوب
<code dir="ltr">write()</code> ليصبح النص "here" قابلًا للنقر وينقل القارئ إلى الصفحة الثانية داخل المستند.

ولإنشاء الرابط الخارجي باستخدام صورة، استخدمنا
[<span dir="ltr">image()</span>](https://py-pdf.github.io/fpdf2/fpdf/fpdf.html#fpdf.fpdf.FPDF.image).
ويتيح هذا الأسلوب
تمرير رابط بوصفه أحد وسائطه. ويمكن أن يكون الرابط داخليًا
أو خارجيًا.

وهناك خيار بديل لتغيير نمط الخط وإضافة الروابط، وهو
استخدام الأسلوب <code dir="ltr">write_html()</code>. وهو محلل HTML يتيح إضافة النص
وتغيير نمط الخط وإضافة الروابط باستخدام HTML.

## الدرس 7 - إنشاء مستندات PDF/A ##

_جديد في الإصدار [:octicons-tag-24: 2.8.3](https://github.com/py-pdf/fpdf2/blob/master/CHANGELOG.md)_

### معايير PDF/A ###

يستخدم <b>PDF/A-1</b> الإصدار 1.4 من PDF. ويجب تضمين جميع الموارد (الصور والرسوميات والخطوط) في المستند. ويجب أن تكون إدارة الألوان دقيقة ومستقلة عن المنصة، وأن تُحدَّد باستخدام ملفات تعريف الألوان ICC، وأن تُقدَّم البيانات الوصفية للمستند بصيغة XMP.

يستخدم <b>PDF/A-2</b> الإصدار 1.7 من PDF. ويسمح بالضغط بصيغة JPEG2000 والعناصر الشفافة وخطوط OpenType والتوقيعات الرقمية.

الإضافة الوحيدة في <b>PDF/A-3</b> هي إمكانية تضمين أي نوع من الملفات داخل المستند.

### فئات المطابقة ###

المستوى A (إمكانية الوصول، Accessible) يشمل جميع متطلبات المعيار، ومنها تضمين بنية المحتوى وترتيب القراءة الصحيح لعناصر المستند. ويجب أن يكون المحتوى النصي قابلًا للاستخراج، وأن تعكس البنية التسلسل الطبيعي للقراءة.

المستوى B (الأساسي، Basic) يضمن إعادة عرض المحتوى بصريًا بوضوح. وإنشاء المستوى B أسهل عمومًا من إنشاء المستوى A، لكنه لا يضمن استخراج النص أو إمكانية البحث فيه بنسبة 100 في المئة. ولا يضمن هذا المستوى بالضرورة إمكانية إعادة استخدام المحتوى بسهولة.

ولتحقيق ذلك، إليك مثالًا صغيرًا:

```python
{% include "../tutorial/tuto7.py" %}
```

[ملف PDF الناتج: tuto7.pdf](https://github.com/py-pdf/fpdf2/raw/master/tutorial/tuto7.pdf)

يمكن لأدوات مثل [VeraPDF](https://verapdf.org/) التحقق من مطابقة مستندات PDF الناتجة:

    verapdf --format text -v tutorial/tuto7.pdf

وتكون النتيجة:

    PASS fpdf2/tutorial/tuto7.pdf 3b

</div>
