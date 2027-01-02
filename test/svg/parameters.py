import pytest

from contextlib import contextmanager
import math
from pathlib import Path

# import fpdf
from fpdf.drawing import (
    DeviceRGB,
    Point,
    Transform,
    IntersectionRule,
    GraphicsStyle,
    Move,
    Line,
    BezierCurve,
    QuadraticBezierCurve,
    Arc as A,
    ImplicitClose,
    Close,
    RoundedRectangle,
    Ellipse,
)

from fpdf.svg import (
    resolve_length,
)

SVG_SOURCE_DIR = Path(__file__).resolve().parent / "svg_sources"


@contextmanager
def no_error():
    yield


def svgfile(*names):
    return SVG_SOURCE_DIR.joinpath(*names)


def P(x, y):
    return Point(float(x), float(y))


def pointifier(source_fn):
    def wrapper(*args):
        return source_fn(*(P(arg1, arg2) for arg1, arg2 in zip(args[::2], args[1::2])))

    return wrapper


M = pointifier(Move)
L = pointifier(Line)
C = pointifier(BezierCurve)
Q = pointifier(QuadraticBezierCurve)
iz = pointifier(ImplicitClose)
Z = pointifier(Close)

Re = pointifier(RoundedRectangle)
El = pointifier(Ellipse)


def Gs(**kwargs):
    style = GraphicsStyle()
    # this is set on all stylables by the SVG machinery
    style.auto_close = False
    for name, val in kwargs.items():
        setattr(style, name, val)

    return style


test_svg_shape_tags = (
    pytest.param(
        '<rect x="20" y="20" width="25.4mm" height="2.54 cm"/>',
        [M(0, 0), Re(20, 20, 72, 72, 0, 0)],
        no_error(),
        id="rect",
    ),
    pytest.param(
        '<rect x="20" y="20" width="60" height="60"/>',
        [M(0, 0), Re(20, 20, 60, 60, 0, 0)],
        no_error(),
        id="rect",
    ),
    pytest.param(
        '<rect x="20" y="20" width="60" height="60" rx="none" ry="none"/>',
        [M(0, 0), Re(20, 20, 60, 60, 0, 0)],
        no_error(),
        id="rect rx and ry none",
    ),
    pytest.param(
        '<rect x="20" y="20" width="60" height="60" rx="10" ry="none"/>',
        [M(0, 0), Re(20, 20, 60, 60, 10, 0)],
        no_error(),
        id="rect rx ry none",
    ),
    pytest.param(
        '<rect x="20" y="20" width="60" height="60" rx="10"/>',
        [M(0, 0), Re(20, 20, 60, 60, 10, 10)],
        no_error(),
        id="rect rx no ry",
    ),
    pytest.param(
        '<rect x="20" y="20" width="60" height="60" rx="10" ry="auto"/>',
        [M(0, 0), Re(20, 20, 60, 60, 10, 10)],
        no_error(),
        id="rect rx ry auto",
    ),
    pytest.param(
        '<rect x="20" y="20" width="60" height="60" ry="30"/>',
        [M(0, 0), Re(20, 20, 60, 60, 30, 30)],
        no_error(),
        id="rect ry no rx",
    ),
    pytest.param(
        '<rect x="20" y="20" width="60" height="60" rx="none" ry="30"/>',
        [M(0, 0), Re(20, 20, 60, 60, 0, 30)],
        no_error(),
        id="rect ry rx none",
    ),
    pytest.param(
        '<rect x="20" y="20" width="60" height="60" rx="auto" ry="30"/>',
        [M(0, 0), Re(20, 20, 60, 60, 30, 30)],
        no_error(),
        id="rect ry rx auto",
    ),
    pytest.param(
        '<rect x="20" y="20" width="500" height="60" rx="100" ry="10"/>',
        [M(0, 0), Re(20, 20, 500, 60, 100, 10)],
        no_error(),
        id="rect rx and ry",
    ),
    pytest.param(
        '<rect x="20" y="20" width="0" height="60" rx="10" ry="10"/>',
        [],
        no_error(),
        id="rect width 0",
    ),
    pytest.param(
        '<rect x="20" y="20" width="60" height="60" rx="60" ry="60"/>',
        [M(0, 0), Re(20, 20, 60, 60, 30, 30)],
        no_error(),
        id="rect overlarge rx and ry",
    ),
    pytest.param(  # spotted in issue #720
        '<rect x="1mm" y="1mm" width="100%" height="100%"/>',
        [M(0.0, 0.0), Re(2.834645669291339, 2.834645669291339, 100, 100, 0, 0)],
        no_error(),
        id="rect with mm and percents",
    ),
    pytest.param(
        '<rect x="20" y="20" width="500" height="60" rx="-100" ry="10"/>',
        [],
        pytest.raises(ValueError),
        id="rect negative rx",
    ),
    pytest.param(
        '<rect x="20" y="20" width="-500" height="60" rx="100" ry="10"/>',
        [],
        pytest.raises(ValueError),
        id="rect negative width",
    ),
    pytest.param(
        '<circle r="10"/>',
        [M(0, 0), El(10, 10, 0, 0)],
        no_error(),
        id="circle no cx no cy",
    ),
    pytest.param(
        '<circle cx="10" r="10"/>',
        [M(0, 0), El(10, 10, 10, 0)],
        no_error(),
        id="circle cx no cy",
    ),
    pytest.param(
        '<circle cy="10" r="10"/>',
        [M(0, 0), El(10, 10, 0, 10)],
        no_error(),
        id="circle cy no cx",
    ),
    pytest.param(
        '<circle cx="10" cy="20" r="10"/>',
        [M(0, 0), El(10, 10, 10, 20)],
        no_error(),
        id="circle cy cx",
    ),
    pytest.param(
        '<circle r="-10"/>',
        [],
        no_error(),
        id="circle negative r",
    ),
    pytest.param('<circle r="-1em"/>', [], no_error(), id="circle negative r em"),
    pytest.param('<circle cx="10" cy="10"/>', [], no_error(), id="circle no r"),
    pytest.param('<circle cx="10" cy="10" r="0"/>', [], no_error(), id="circle r 0"),
    pytest.param(
        '<ellipse rx="10"/>',
        [M(0, 0), El(10, 10, 0, 0)],
        no_error(),
        id="ellipse no cx no cy no ry",
    ),
    pytest.param(
        '<ellipse rx="10" ry="auto"/>',
        [M(0, 0), El(10, 10, 0, 0)],
        no_error(),
        id="ellipse no cx no cy ry auto",
    ),
    pytest.param(
        '<ellipse ry="10"/>',
        [M(0, 0), El(10, 10, 0, 0)],
        no_error(),
        id="ellipse no cx no cy no rx",
    ),
    pytest.param(
        '<ellipse rx="auto" ry="10"/>',
        [M(0, 0), El(10, 10, 0, 0)],
        no_error(),
        id="ellipse no cx no cy rx auto",
    ),
    pytest.param(
        "<ellipse/>",
        [],
        no_error(),
        id="ellipse empty",
    ),
    pytest.param(
        '<ellipse cx="10" rx="10"/>',
        [M(0, 0), El(10, 10, 10, 0)],
        no_error(),
        id="ellipse cx no cy",
    ),
    pytest.param(
        '<ellipse cy="10" rx="10"/>',
        [M(0, 0), El(10, 10, 0, 10)],
        no_error(),
        id="ellipse cy no cx",
    ),
    pytest.param(
        '<ellipse cx="10" cy="20" rx="10"/>',
        [M(0, 0), El(10, 10, 10, 20)],
        no_error(),
        id="ellipse cy cx",
    ),
    pytest.param(
        '<ellipse rx="-10"/>',
        [],
        no_error(),
        id="ellipse negative rx no ry",
    ),
    pytest.param(
        '<ellipse rx="-15" ry="-10"/>',
        [],
        no_error(),
        id="ellipse negative rx ry",
    ),
    pytest.param(
        '<ellipse rx="-1em" ry="-1ex"/>',
        [],
        no_error(),
        id="ellipse negative rx ry relative",
    ),
    pytest.param(
        '<ellipse rx="-15" ry="10"/>',
        [M(0, 0), El(10, 10, 0, 0)],
        no_error(),
        id="ellipse negative rx takes ry",
    ),
    pytest.param(
        '<ellipse rx="15" ry="-10"/>',
        [M(0, 0), El(15, 15, 0, 0)],
        no_error(),
        id="ellipse negative ry takes rx",
    ),
    pytest.param(
        '<ellipse rx="-15" ry="0"/>',
        [],
        no_error(),
        id="ellipse negative rx ry 0",
    ),
    pytest.param(
        '<ellipse rx="0" ry="1vw"/>',
        [],
        no_error(),
        id="ellipse rx 0 ry unsupported unit",
    ),
    pytest.param(
        '<ellipse rx="1vw" ry="0"/>',
        [],
        no_error(),
        id="ellipse rx unsupported unit ry 0",
    ),
    pytest.param('<ellipse rx="0px" ry="10"/>', [], no_error(), id="ellipse rx 0px"),
    pytest.param('<ellipse rx="10" ry="0px"/>', [], no_error(), id="ellipse ry 0px"),
    pytest.param(
        '<ellipse cx="-5" cy="-6" rx="10"/>',
        [M(0, 0), El(10, 10, -5, -6)],
        no_error(),
        id="ellipse negative cx cy",
    ),
    pytest.param(
        '<line x1="0" y1="0" x2="10" y2="10"/>',
        [M(0, 0), L(10, 10)],
        no_error(),
        id="line",
    ),
    pytest.param(
        '<line y1="0" x2="10" y2="10"/>',
        [M(0, 0), L(10, 10)],
        no_error(),
        id="line no x1",
    ),
    pytest.param(
        # a tick of a D3 axis
        '<line stroke="currentColor" y2="6"/>',
        [M(0, 0), L(0, 6)],
        no_error(),
        id="line only y2",
    ),
    pytest.param(
        '<polyline points="1, 0 10, 10, -20, -50"/>',
        [M(1, 0), L(10, 10), L(-20, -50)],
        no_error(),
        id="polyline",
    ),
    pytest.param(
        '<polyline points="0,0 5,5 10,20e 30,30"/>',
        [M(0, 0), L(5, 5)],
        no_error(),
        id="polyline stops before an incomplete exponent",
    ),
    pytest.param(
        '<polygon points="0,0 10,1e+ 20,20"/>',
        [M(0, 0), Z()],
        no_error(),
        id="polygon stops before an incomplete signed exponent",
    ),
    pytest.param(
        '<polyline points="0,0 1e+1,2E-1"/>',
        [M(0, 0), L(10, 0.2)],
        no_error(),
        id="polyline with signed exponents",
    ),
    pytest.param(
        "<polyline/>",
        [],
        no_error(),
        id="polyline no points",
    ),
    pytest.param(
        '<polyline points="1, 0 10, 10, -20"/>',
        [M(1, 0), L(10, 10)],
        no_error(),
        id="polyline odd number of coordinates",
    ),
    pytest.param(
        '<polyline points="1, 0 10, 10 x 20, 20"/>',
        [M(1, 0), L(10, 10)],
        no_error(),
        id="polyline stops at an invalid coordinate",
    ),
    pytest.param(
        '<polyline points="1, 0 10, 10,, 20, 20"/>',
        [M(1, 0), L(10, 10)],
        no_error(),
        id="polyline stops at a doubled comma",
    ),
    pytest.param(
        '<polyline points=""/>',
        [],
        no_error(),
        id="polyline empty points",
    ),
    pytest.param(
        '<polygon points="1, 0 10, 10, -20, -50"/>',
        [M(1, 0), L(10, 10), L(-20, -50), Z()],
        no_error(),
        id="polygon",
    ),
    pytest.param(
        "<polygon/>",
        [],
        no_error(),
        id="polygon no points",
    ),
    pytest.param(
        '<polygon points="1-2 10 10-20"/>',
        [M(1, -2), L(10, 10), Z()],
        no_error(),
        id="polygon odd number of compact coordinates",
    ),
    pytest.param(
        '<polygon points="1-2 10 10 20 x 30 30"/>',
        [M(1, -2), L(10, 10), Z()],
        no_error(),
        id="polygon stops at an invalid coordinate after an odd one",
    ),
    pytest.param(
        '<polygon points=" "/>',
        [],
        no_error(),
        id="polygon empty points",
    ),
    pytest.param(
        '<circle r="10" fill="rgb(100, 200)"/>',
        [],
        pytest.raises(ValueError),
        id="invalid rgb() color",
    ),
)

# percentages of a viewport of 200 x 100, and of its normalized diagonal for r
test_svg_shape_tags_with_viewport = (
    pytest.param(
        '<rect x="10%" y="10%" width="80%" height="80%" rx="5%" ry="10%"/>',
        [M(0, 0), Re(20, 10, 160, 80, 10, 10)],
        id="rect with percents",
    ),
    pytest.param(
        # as python-barcode and draw.io write the background
        '<rect width="100%" height="100%"/>',
        [M(0, 0), Re(0, 0, 200, 100, 0, 0)],
        id="rect of the whole viewport",
    ),
    pytest.param(
        '<rect width="100" height="100" rx="10%"/>',
        [M(0, 0), Re(0, 0, 100, 100, 20, 20)],
        id="rect with a percent rx",
    ),
    pytest.param(
        '<circle cx="50%" cy="50%" r="10%"/>',
        [M(0, 0), El(0.1 * math.sqrt(25000), 0.1 * math.sqrt(25000), 100, 50)],
        id="circle with percents",
    ),
    pytest.param(
        '<ellipse cx="50%" rx="25%" ry="50%"/>',
        [M(0, 0), El(50, 50, 100, 0)],
        id="ellipse with percents",
    ),
    pytest.param(
        '<ellipse rx="10%"/>',
        [M(0, 0), El(20, 20, 0, 0)],
        id="ellipse with a percent rx",
    ),
    pytest.param(
        '<line x1="0" y1="100%" x2="100%" y2="0"/>',
        [M(0, 100), L(200, 0)],
        id="line with percents",
    ),
)

test_svg_transforms = (
    pytest.param(
        "matrix(1e0,2E0,3e+0,4e0,5e1,-6E1)",
        Transform(1, 2, 3, 4, 50, -60),
        no_error(),
        id="matrix exponents",
    ),
    pytest.param(
        "scale(1e-3,2E+1)",
        Transform.scaling(x=0.001, y=20),
        no_error(),
        id="scale exponents",
    ),
    pytest.param(
        "rotate(3e1,1e2,-2E1)",
        Transform.rotation_d(30).about(100, -20),
        no_error(),
        id="rotate exponents",
    ),
    pytest.param(
        "skewX(3e1)",
        Transform.shearing(x=math.tan(math.radians(30)), y=0),
        no_error(),
        id="skew exponents",
    ),
    pytest.param(
        "translate(1e2,2E1) scale(2)",
        Transform.scaling(x=2, y=2).translate(100, 20),
        no_error(),
        id="combined transforms with exponents",
    ),
    pytest.param(
        "translate(10-5) scale(.5.5) matrix(1 0 0 1-1e-1+2)",
        Transform.translation(x=-0.1, y=2).scale(0.5, 0.5).translate(10, -5),
        no_error(),
        id="numbers without a separator",
    ),
    pytest.param(
        "translate(100-5) scale(1e-2.5)",
        Transform.scaling(x=0.01, y=0.5).translate(100, -5),
        no_error(),
        id="exponent followed by a number without a separator",
    ),
    pytest.param(
        "matrix(1,2,3,4,5,6)",
        Transform(1, 2, 3, 4, 5, 6),
        no_error(),
        id="matrix",
    ),
    pytest.param(
        "matrix(.5.6.7 1 10 20)",
        Transform(0.5, 0.6, 0.7, 1, 10, 20),
        no_error(),
        id="three numbers with a leading point and no separator",
    ),
    pytest.param(
        "matrix(1.5.6.7.8 2 3)",
        Transform(1.5, 0.6, 0.7, 0.8, 2, 3),
        no_error(),
        id="a point that starts the next number is not taken by the one before",
    ),
    pytest.param(
        "rotate(30)",
        Transform.rotation_d(30),
        no_error(),
        id="rotate",
    ),
    pytest.param(
        "rotate(30, 10, 10)",
        Transform.rotation_d(30).about(10, 10),
        no_error(),
        id="rotate about",
    ),
    pytest.param(
        "rotate(30, 10)",
        Transform.identity(),
        pytest.raises(ValueError),
        id="rotate bad syntax",
    ),
    pytest.param(
        "scale(2)",
        Transform.scaling(x=2, y=2),
        no_error(),
        id="scale combined",
    ),
    pytest.param(
        "scale(2, 1)",
        Transform.scaling(x=2, y=1),
        no_error(),
        id="scale x",
    ),
    pytest.param(
        "scale(1 2)",
        Transform.scaling(x=1, y=2),
        no_error(),
        id="scale y",
    ),
    pytest.param(
        "scale(1 2 3)",
        Transform.identity(),
        pytest.raises(ValueError),
        id="scale bad syntax",
    ),
    pytest.param(
        "scaleX(2)",
        Transform.scaling(x=2, y=1),
        no_error(),
        id="scaleX",
    ),
    pytest.param(
        "scaleY(2)",
        Transform.scaling(x=1, y=2),
        no_error(),
        id="scaleY",
    ),
    pytest.param(
        "skew(2)",
        Transform.shearing(x=math.tan(math.radians(2)), y=0),
        no_error(),
        id="skew x-only",
    ),
    pytest.param(
        "skew(3, 3)",
        Transform.shearing(x=math.tan(math.radians(3))),
        no_error(),
        id="skew x and y",
    ),
    pytest.param(
        "skew(2, 3, 4, 5, 6)",
        None,
        pytest.raises(ValueError),
        id="skew too many args",
    ),
    pytest.param(
        "skewX(2)",
        Transform.shearing(x=math.tan(math.radians(2)), y=0),
        no_error(),
        id="skewX",
    ),
    pytest.param(
        "skewY(2)",
        Transform.shearing(x=0, y=math.tan(math.radians(2))),
        no_error(),
        id="skewY",
    ),
    pytest.param(
        "translate(20)",
        Transform.translation(x=20, y=0),
        no_error(),
        id="translate x-only",
    ),
    pytest.param(
        "translate(20, 30)",
        Transform.translation(x=20, y=30),
        no_error(),
        id="translate x and y",
    ),
    pytest.param(
        "translate(20, 30, 45)",
        None,
        pytest.raises(ValueError),
        id="translate too many args",
    ),
    pytest.param(
        "translateX(10)",
        Transform.translation(x=10, y=0),
        no_error(),
        id="translateX",
    ),
    pytest.param(
        "translateY(10)",
        Transform.translation(x=0, y=10),
        no_error(),
        id="translateY",
    ),
    pytest.param(
        "skewX(30) scale(1, 1.25) translate(200, 200) rotate(45) translate(-500, -500)",
        Transform.translation(-500, -500)
        .rotate_d(45)
        .translate(200, 200)
        .scale(1, 1.25)
        .shear(math.tan(math.radians(30)), 0),
        no_error(),
        id="multiple",
    ),
    # CSS writes the arguments with units, which were ignored
    pytest.param(
        "rotate(90deg) translate(4px, 1in)",
        Transform.translation(3, 72).rotate_d(90),
        no_error(),
        id="units",
    ),
    pytest.param("rotate(0.25turn)", Transform.rotation_d(90), no_error(), id="turn"),
    pytest.param(
        "scale(50%, 200%)", Transform.scaling(0.5, 2), no_error(), id="scale percent"
    ),
)

test_svg_transform_documents = (
    pytest.param(svgfile("transforms", "matrix.svg"), id="matrix"),
    pytest.param(svgfile("transforms", "rotate.svg"), id="rotate"),
    pytest.param(svgfile("transforms", "scale.svg"), id="scale"),
    pytest.param(svgfile("transforms", "skew.svg"), id="skew"),
    pytest.param(svgfile("transforms", "translate.svg"), id="translate"),
    pytest.param(svgfile("transforms", "multi.svg"), id="multiple"),
)

test_svg_attribute_conversion = (
    pytest.param(
        '<path fill="none"/>',
        Gs(fill_color=None),
        no_error(),
        id="fill color none",
    ),
    pytest.param(
        '<path fill="inherit"/>',
        Gs(fill_color=GraphicsStyle.INHERIT),
        no_error(),
        id="fill color inherit",
    ),
    # as in the Font Awesome icons of web pages
    pytest.param(
        '<path fill="currentcolor"/>',
        Gs(fill_color=GraphicsStyle.INHERIT),
        no_error(),
        id="fill color currentcolor lowercase",
    ),
    pytest.param(
        '<path stroke="CurrentColor"/>',
        Gs(stroke_color=GraphicsStyle.INHERIT),
        no_error(),
        id="stroke color CurrentColor",
    ),
    pytest.param(
        '<path fill="black"/>',
        Gs(fill_color="#000"),
        no_error(),
        id="fill color name",
    ),
    pytest.param(
        '<path fill="rgb(100%, 0%, 0%)"/>',
        Gs(fill_color="#f00"),
        no_error(),
        id="fill color rgb() percentages",
    ),
    pytest.param(
        # the label background of Mermaid's default theme
        '<path fill="rgba(232,232,232, 0.8)"/>',
        Gs(
            fill_color=DeviceRGB(232 / 255, 232 / 255, 232 / 255, 0.8), fill_opacity=0.8
        ),
        no_error(),
        id="fill color rgba()",
    ),
    pytest.param(
        # around the rect blocks of Mermaid sequence diagrams
        '<path stroke="rgb(0,0,0, 0.5)"/>',
        Gs(stroke_color=DeviceRGB(0, 0, 0, 0.5), stroke_opacity=0.5),
        no_error(),
        id="stroke color rgb() with a fractional alpha",
    ),
    pytest.param(
        '<path fill="rgb(255, 0, 0, 25%)"/>',
        Gs(fill_color=DeviceRGB(1, 0, 0, 0.25), fill_opacity=0.25),
        no_error(),
        id="fill color rgb() with a percentage alpha",
    ),
    pytest.param(
        # an integer alpha, with or without a sign, keeps fpdf2's scale from 0 to 255
        '<path fill="rgb(255, 0, 0, +51)"/>',
        Gs(fill_color=DeviceRGB(1, 0, 0, 0.2), fill_opacity=0.2),
        no_error(),
        id="fill color rgb() with a signed integer alpha",
    ),
    pytest.param(
        '<path fill="rgb(255, 0, 0, 51)"/>',
        Gs(fill_color=DeviceRGB(1, 0, 0, 0.2), fill_opacity=0.2),
        no_error(),
        id="fill color rgb() with an integer alpha",
    ),
    pytest.param(
        # numbers that are not integers are allowed in CSS Color 4
        '<path fill="rgb(0, 127.5, 1e2)"/>',
        Gs(fill_color=DeviceRGB(0, 0.5, 100 / 255)),
        no_error(),
        id="fill color rgb() with numbers that are not integers",
    ),
    pytest.param(
        '<path fill="rgb(255, 127.5, 0, 51)"/>',
        Gs(fill_color=DeviceRGB(1, 0.5, 0, 0.2), fill_opacity=0.2),
        no_error(),
        id="fill color rgb() with a number that is not an integer and an alpha",
    ),
    pytest.param(
        '<path fill="rgb(0, 127.5, 0, 51, 99)"/>',
        Gs(),
        pytest.raises(ValueError),
        id="invalid rgb() color with a number that is not an integer and 5 values",
    ),
    pytest.param(
        '<path fill="rgb(0, 127.5, 0"/>',
        Gs(),
        pytest.raises(ValueError),
        id="invalid rgb() color with a number that is not an integer and no ')'",
    ),
    pytest.param(
        '<path fill="rgb(0, 127.5, 0))"/>',
        Gs(),
        pytest.raises(ValueError),
        id="invalid rgb() color with a number that is not an integer and two ')'",
    ),
    pytest.param(
        '<path fill="rgb(255 0 0)"/>',
        Gs(fill_color="#f00"),
        no_error(),
        id="fill color rgb() space-separated",
    ),
    pytest.param(
        '<path fill="rgb(100% 0% 0% / 25%)"/>',
        Gs(fill_color=DeviceRGB(1, 0, 0, 0.25), fill_opacity=0.25),
        no_error(),
        id="fill color rgb() space-separated with alpha",
    ),
    pytest.param(
        '<path fill="rgba(255, 0)"/>',
        Gs(),
        pytest.raises(ValueError),
        id="invalid rgba() color",
    ),
    pytest.param(
        '<path fill="ReD" stroke="bLuE"/>',
        Gs(fill_color="#f00", stroke_color="#00f"),
        no_error(),
        id="mixed-case color names",
    ),
    pytest.param(
        '<path fill=" RED " stroke=" Transparent "/>',
        Gs(fill_color="#f00", stroke_color=None),
        no_error(),
        id="whitespace around color names",
    ),
    pytest.param(
        '<path fill="RGB(255,0,0)" stroke="RGB(0,0,255)"/>',
        Gs(fill_color="#f00", stroke_color="#00f"),
        no_error(),
        id="uppercase RGB function",
    ),
    pytest.param(
        '<path fill="BLACK"/>',
        Gs(fill_color="#000"),
        no_error(),
        id="fill color name uppercase",
    ),
    pytest.param(
        '<path fill="transparent"/>',
        Gs(fill_color=None),
        no_error(),
        id="fill color transparent",
    ),
    pytest.param(
        '<path fill="hsl(120, 100%, 25%)"/>',
        Gs(fill_color=DeviceRGB(0, 0.5, 0)),
        no_error(),
        id="fill color hsl()",
    ),
    pytest.param(
        '<path fill="hsl(0 0% 30%)"/>',
        Gs(fill_color=DeviceRGB(0.3, 0.3, 0.3)),
        no_error(),
        id="fill color hsl() not rounded to 8 bits",
    ),
    pytest.param(
        '<path fill="hsl(1turn 100% 50% / 25%)"/>',
        Gs(fill_color=DeviceRGB(1, 0, 0, 0.25), fill_opacity=0.25),
        no_error(),
        id="fill color hsl() space-separated with alpha",
    ),
    pytest.param(
        '<path stroke="HSLA(240deg, 100%, 50%, 0.5)"/>',
        Gs(stroke_color=DeviceRGB(0, 0, 1, 0.5), stroke_opacity=0.5),
        no_error(),
        id="stroke color hsla()",
    ),
    pytest.param(
        '<path fill="hsl(120, 100%)"/>',
        Gs(),
        pytest.raises(ValueError),
        id="invalid hsl() color",
    ),
    pytest.param(
        '<path fill="oklch(50% 0.1)"/>',
        Gs(),
        pytest.raises(ValueError),
        id="invalid oklch() color",
    ),
    pytest.param(
        # as Inkscape writes, e.g. in the icon of Deluge
        '<path fill="#094491 icc-color(sRGB, 0.18046845, 0.27837034, 0.41960784)"/>',
        Gs(fill_color="#094491"),
        no_error(),
        id="fill color with an ICC color",
    ),
    pytest.param(
        '<path stroke="red ICC-COLOR(sRGB-IEC61966-2, 0.1, 1, 0, 0)"/>',
        Gs(stroke_color="#f00"),
        no_error(),
        id="stroke color name with an ICC color",
    ),
    pytest.param(
        '<path fill="#0007"/>',
        Gs(fill_color="#0007", fill_opacity=0x77 / 0xFF),
        no_error(),
        id="fill color rgba",
    ),
    pytest.param(
        '<path fill="1"/>',
        Gs(),
        pytest.raises(ValueError),
        id="fill color invalid",
    ),
    pytest.param(
        '<path fill="light-dark(rgb(255, 0, 0), rgba(226, 228, 233, 0.82))"/>',
        Gs(fill_color="#f00"),
        no_error(),
        id="fill color light-dark()",
    ),
    pytest.param(
        # as Mermaid writes the style of a node
        '<path style="fill:#f9f !important;stroke:none!IMPORTANT"/>',
        Gs(fill_color="#f9f", stroke_color=None),
        no_error(),
        id="style with !important",
    ),
    pytest.param(
        '<path stroke="Light-Dark(#00f, white)"/>',
        Gs(stroke_color="#00f"),
        no_error(),
        id="stroke color light-dark() uppercase",
    ),
    pytest.param(
        '<path fill="light-dark(1, red)"/>',
        Gs(),
        pytest.raises(ValueError),
        id="fill color light-dark() invalid",
    ),
    pytest.param(
        '<path fill="light-dark(transparent, red)"/>',
        Gs(fill_color=None),
        no_error(),
        id="fill color light-dark() transparent",
    ),
    pytest.param(
        '<path stroke="light-dark(currentColor, white)"/>',
        Gs(stroke_color=GraphicsStyle.INHERIT),
        no_error(),
        id="stroke color light-dark() currentColor",
    ),
    pytest.param(
        '<path fill-rule="inherit"/>',
        Gs(intersection_rule=GraphicsStyle.INHERIT),
        no_error(),
        id="fill-rule inherit",
    ),
    pytest.param(
        '<path fill-rule="nonzero"/>',
        Gs(intersection_rule=IntersectionRule.NONZERO),
        no_error(),
        id="fill-rule nonzero",
    ),
    pytest.param(
        '<path fill-rule="evenodd"/>',
        Gs(intersection_rule=IntersectionRule.EVENODD),
        no_error(),
        id="fill-rule evenodd",
    ),
    pytest.param(
        '<path fill-rule="none"/>',
        Gs(),
        pytest.raises(ValueError),
        id="fill-rule invalid",
    ),
    pytest.param(
        '<path fill-opacity="0.5"/>',
        Gs(fill_opacity=0.5),
        no_error(),
        id="fill-opacity 0.5",
    ),
    pytest.param(
        '<path fill-opacity="-2"/>',
        Gs(fill_opacity=0.0),
        no_error(),
        id="fill-opacity too small",
    ),
    pytest.param(
        '<path fill-opacity="5"/>',
        Gs(fill_opacity=1.0),
        no_error(),
        id="fill-opacity too big",
    ),
    pytest.param(
        '<path fill-opacity="50%"/>',
        Gs(fill_opacity=0.5),
        no_error(),
        id="fill-opacity percentage",
    ),
    pytest.param(
        '<path fill-opacity="inherit"/>',
        Gs(fill_opacity=GraphicsStyle.INHERIT),
        no_error(),
        id="fill-opacity inherit",
    ),
    pytest.param(
        '<path fill-opacity="none"/>',
        Gs(),
        pytest.raises(ValueError),
        id="fill-opacity invalid",
    ),
    pytest.param(
        '<path stroke="none"/>',
        Gs(stroke_color=None),
        no_error(),
        id="stroke color none",
    ),
    pytest.param(
        '<path stroke="inherit"/>',
        Gs(stroke_color=GraphicsStyle.INHERIT),
        no_error(),
        id="stroke color inherit",
    ),
    pytest.param(
        '<path stroke="black"/>',
        Gs(stroke_color="#000"),
        no_error(),
        id="stroke color name",
    ),
    pytest.param(
        '<path stroke="Transparent"/>',
        Gs(stroke_color=None),
        no_error(),
        id="stroke color transparent",
    ),
    pytest.param(
        '<path stroke="#0007"/>',
        Gs(stroke_color="#0007", stroke_opacity=0x77 / 0xFF),
        no_error(),
        id="stroke color rgba",
    ),
    pytest.param(
        '<path stroke="1"/>',
        Gs(),
        pytest.raises(ValueError),
        id="stroke color invalid",
    ),
    pytest.param(
        '<path stroke-width="0"/>',
        Gs(stroke_width=None),
        no_error(),
        id="stroke-width 0",
    ),
    pytest.param(
        '<path stroke-width="2"/>',
        Gs(stroke_width=2),
        no_error(),
        id="stroke-width number",
    ),
    pytest.param(  # issue #526
        '<path stroke-width="2px"/>',
        Gs(stroke_width=2 * 0.75),
        no_error(),
        id="stroke-width number",
    ),
    pytest.param(
        '<path stroke-width="inherit"/>',
        Gs(),
        no_error(),
        id="stroke-width inherit",
    ),
    pytest.param(
        '<path stroke-width="-2"/>',
        Gs(),
        pytest.raises(ValueError),
        id="stroke-width negative",
    ),
    pytest.param(
        '<path stroke-width="bad"/>',
        Gs(),
        pytest.raises(ValueError),
        id="stroke-width invalid",
    ),
    pytest.param(
        '<path stroke-dasharray="1 2 3 4 5"/>',
        Gs(stroke_dash_pattern=[1, 2, 3, 4, 5]),
        no_error(),
        id="stroke-dasharray list",
    ),
    pytest.param(
        '<path stroke-dasharray="1"/>',
        Gs(stroke_dash_pattern=[1]),
        no_error(),
        id="stroke-dasharray single value",
    ),
    pytest.param(
        # as Mermaid gives its solid edges: values that are all 0 are a solid line
        '<path stroke-dasharray="0"/>',
        Gs(stroke_dash_pattern=None),
        no_error(),
        id="stroke-dasharray 0",
    ),
    pytest.param(
        '<path style="stroke-dasharray: 0px, 0"/>',
        Gs(stroke_dash_pattern=None),
        no_error(),
        id="stroke-dasharray of 0 values",
    ),
    pytest.param(
        '<path stroke-dasharray="0 5"/>',
        Gs(stroke_dash_pattern=[0, 5]),
        no_error(),
        id="stroke-dasharray with a 0 dash",
    ),
    pytest.param(
        '<path stroke-dasharray="inherit"/>',
        Gs(),
        no_error(),
        id="stroke-dasharray inherit",
    ),
    pytest.param(
        '<path stroke-dasharray="bad"/>',
        Gs(),
        pytest.raises(ValueError),
        id="stroke-dasharray invalid",
    ),
    pytest.param(
        '<path stroke-dasharray="nan 2"/>',
        Gs(),
        pytest.raises(ValueError, match="must only contain finite numbers"),
        id="stroke-dasharray NaN",
    ),
    pytest.param(
        '<path stroke-dasharray="1" stroke-dashoffset="inf"/>',
        Gs(),
        pytest.raises(ValueError, match="must be a finite number"),
        id="stroke-dashoffset infinite",
    ),
    pytest.param(
        '<path stroke-dasharray="1" stroke-dashoffset="1"/>',
        Gs(stroke_dash_pattern=[1], stroke_dash_phase=1),
        no_error(),
        id="stroke-dashoffset",
    ),
    pytest.param(
        '<path stroke-dasharray="4px, 2px" stroke-dashoffset="2px"/>',
        Gs(stroke_dash_pattern=[4 * 0.75, 2 * 0.75], stroke_dash_phase=2 * 0.75),
        no_error(),
        id="stroke-dasharray and stroke-dashoffset with units",
    ),
    pytest.param(
        '<path stroke-dasharray="1mm 2"/>',
        Gs(stroke_dash_pattern=[72 / 25.4, 2]),
        no_error(),
        id="stroke-dasharray mixed units",
    ),
    pytest.param(
        '<path stroke-linecap="butt"/>',
        Gs(stroke_cap_style="butt"),
        no_error(),
        id="stroke-linecap butt",
    ),
    pytest.param(
        '<path stroke-linecap="round"/>',
        Gs(stroke_cap_style="round"),
        no_error(),
        id="stroke-linecap round",
    ),
    pytest.param(
        '<path stroke-linecap="square"/>',
        Gs(stroke_cap_style="square"),
        no_error(),
        id="stroke-linecap square",
    ),
    pytest.param(
        '<path stroke-linecap="inherit"/>',
        Gs(stroke_cap_style=GraphicsStyle.INHERIT),
        no_error(),
        id="stroke-linecap inherit",
    ),
    pytest.param(
        '<path stroke-linecap="bad"/>',
        Gs(),
        pytest.raises(ValueError),
        id="stroke-linecap invalid",
    ),
    pytest.param(
        '<path stroke-linejoin="miter"/>',
        Gs(stroke_join_style="miter"),
        no_error(),
        id="stroke-linejoin miter",
    ),
    pytest.param(
        '<path stroke-linejoin="round"/>',
        Gs(stroke_join_style="round"),
        no_error(),
        id="stroke-linejoin round",
    ),
    pytest.param(
        '<path stroke-linejoin="bevel"/>',
        Gs(stroke_join_style="bevel"),
        no_error(),
        id="stroke-linejoin bevel",
    ),
    pytest.param(
        '<path stroke-linejoin="inherit"/>',
        Gs(stroke_join_style=GraphicsStyle.INHERIT),
        no_error(),
        id="stroke-linejoin inherit",
    ),
    pytest.param(
        '<path stroke-linejoin="bad"/>',
        Gs(),
        pytest.raises(ValueError),
        id="stroke-linejoin invalid",
    ),
    pytest.param(
        '<path stroke-miterlimit="2"/>',
        Gs(stroke_miter_limit=2),
        no_error(),
        id="stroke-miterlimit",
    ),
    pytest.param(
        '<path stroke-miterlimit="inherit"/>',
        Gs(stroke_miter_limit=GraphicsStyle.INHERIT),
        no_error(),
        id="stroke-miterlimit inherit",
    ),
    pytest.param(
        '<path stroke-miterlimit="0.5"/>',
        Gs(),
        pytest.raises(ValueError),
        id="stroke-miterlimit too small",
    ),
    pytest.param(
        '<path stroke-miterlimit="nan"/>',
        Gs(),
        pytest.raises(ValueError, match="must be a finite number"),
        id="stroke-miterlimit NaN",
    ),
    pytest.param(
        '<path stroke-miterlimit="inf"/>',
        Gs(),
        pytest.raises(ValueError, match="must be a finite number"),
        id="stroke-miterlimit infinite",
    ),
    pytest.param(
        '<path stroke-miterlimit="bad"/>',
        Gs(),
        pytest.raises(ValueError),
        id="stroke-miterlimit invalid",
    ),
    pytest.param(
        '<path stroke-opacity="0.5"/>',
        Gs(stroke_opacity=0.5),
        no_error(),
        id="stroke-opacity 0.5",
    ),
    pytest.param(
        '<path stroke-opacity="-2"/>',
        Gs(stroke_opacity=0.0),
        no_error(),
        id="stroke-opacity too small",
    ),
    pytest.param(
        '<path stroke-opacity="5"/>',
        Gs(stroke_opacity=1.0),
        no_error(),
        id="stroke-opacity too big",
    ),
    pytest.param(
        '<path stroke-opacity="150%"/>',
        Gs(stroke_opacity=1.0),
        no_error(),
        id="stroke-opacity percentage too big",
    ),
    pytest.param(
        '<path opacity="25%"/>',
        Gs(fill_opacity=0.25, stroke_opacity=0.25),
        no_error(),
        id="opacity percentage",
    ),
    pytest.param(
        '<path opacity="1.5"/>',
        Gs(fill_opacity=1.0, stroke_opacity=1.0),
        no_error(),
        id="opacity too big",
    ),
    pytest.param(
        '<path opacity="-1"/>',
        Gs(fill_opacity=0.0, stroke_opacity=0.0),
        no_error(),
        id="opacity too small",
    ),
    pytest.param(
        '<path stroke-opacity="inherit"/>',
        Gs(stroke_opacity=GraphicsStyle.INHERIT),
        no_error(),
        id="stroke-opacity inherit",
    ),
    pytest.param(
        '<path stroke-opacity="none"/>',
        Gs(),
        pytest.raises(ValueError),
        id="stroke-opacity invalid",
    ),
    pytest.param(
        '<path stroke-dasharray="" opacity="" transform=""/>',
        Gs(),
        no_error(),
        id="empty attribute values",
    ),
)

test_svg_sources = (
    pytest.param(svgfile("arcs01.svg"), id="SVG spec arcs01"),
    pytest.param(svgfile("tilling_and_gradient.svg"), id="MDN tiling and gradients"),
    pytest.param(svgfile("arcs02.svg"), id="SVG spec arcs02"),
    pytest.param(svgfile("circle01.svg"), id="SVG spec circle01"),
    pytest.param(svgfile("cubic01.svg"), id="SVG spec cubic01 (modified)"),
    pytest.param(svgfile("cubic02.svg"), id="SVG spec cubic02 (modified)"),
    pytest.param(svgfile("ellipse01.svg"), id="SVG spec ellipse01"),
    pytest.param(svgfile("line01.svg"), id="SVG spec line01"),
    pytest.param(svgfile("polygon01.svg"), id="SVG spec polygon01"),
    pytest.param(svgfile("polyline01.svg"), id="SVG spec polyline01"),
    pytest.param(svgfile("quad01.svg"), id="SVG spec quad01"),
    pytest.param(svgfile("rect01.svg"), id="SVG spec rect01"),
    pytest.param(svgfile("rect02.svg"), id="SVG spec rect02"),
    pytest.param(svgfile("triangle01.svg"), id="SVG spec triangle01"),
    pytest.param(svgfile("SVG_logo.svg"), id="SVG logo from wikipedia"),
    pytest.param(svgfile("viewbox.svg"), id="weird viewbox"),
    pytest.param(svgfile("search.svg"), id="search icon"),  # issue 356
    # discovered while investigating issue 358:
    pytest.param(svgfile("issue_358b.svg"), id="repeated relative move"),
    pytest.param(svgfile("issue_358.svg"), id="arc start & initial point"),  # issue 358
    pytest.param(svgfile("Ghostscript_colorcircle.svg"), id="ghostscript colorcircle"),
    pytest.param(svgfile("Ghostscript_escher.svg"), id="ghostscript escher"),
    pytest.param(svgfile("use-xlink-href.svg"), id="use xlink:href - issue #446"),
    pytest.param(svgfile("rgb-color-issue-480.svg"), id="rgb() color - issue #480"),
    pytest.param(
        svgfile("shapes_def_test.svg"), id="shapes defined in 'defs' tag - issue #858"
    ),
    pytest.param(svgfile("clip_path.svg"), id="clip path - issue #858"),
    pytest.param(svgfile("embedded-raster-images.svg"), id="Raster <image> tests"),
    pytest.param(
        svgfile("use-image-def.svg"),
        id="Use xlink:href to insert an <image> from <defs>",
    ),
    pytest.param(
        svgfile("issue-1076.svg"),
        id="<clipPath> containing a <path>",
    ),
    pytest.param(
        svgfile("path_clippingpath.svg"),
        id="<clipPath> containing a <path> used in a group with color - issue #1147",
    ),
    pytest.param(svgfile("text-samples.svg"), id="<text> tests"),
    pytest.param(svgfile("text01.svg"), id="<text> test"),
    pytest.param(svgfile("tspan01.svg"), id="<text> with <tspan>"),
    pytest.param(svgfile("tspan02.svg"), id="<text> with multiple <tspan>"),
    pytest.param(svgfile("gradient_linear.svg"), id="Linear gradient"),
    pytest.param(svgfile("gradient_radial.svg"), id="Radial gradient"),
    pytest.param(svgfile("gradient_multiple.svg"), id="Multiple gradients"),
    pytest.param(svgfile("gradient_opacity.svg"), id="Gradient with opacity"),
    pytest.param(svgfile("gradient_spread_methods.svg"), id="Gradient spread methods"),
    # issue 1831
    pytest.param(svgfile("sunburst.svg"), id="small arc round to zero"),
    pytest.param(svgfile("symbol.svg"), id="symbol reused in different placements"),
)

svg_path_edge_cases = (
    pytest.param(
        "M0 1L2 3z", [M(0, 1), L(2, 3), Z()], id="no whitespace around commands"
    ),
    pytest.param(
        " M    0   1  L  2   3 z  ", [M(0, 1), L(2, 3), Z()], id="extra whitespace"
    ),
    pytest.param("M0,1l2,3", [M(0, 1), L(2, 4)], id="comma separation"),
    pytest.param("M 0 , 1 L 2 , 3", [M(0, 1), L(2, 3)], id="commas and spaces"),
    pytest.param("M 0,1 L-2-3", [M(0, 1), L(-2, -3)], id="negative number separation"),
    pytest.param("M 0,1 L+2+3", [M(0, 1), L(2, 3)], id="unary plus number separation"),
    pytest.param("M 0 1 2 3 4 5", [M(0, 1), L(2, 3), L(4, 5)], id="implicit L"),
    pytest.param("m 0 1 2 3 4 5", [M(0, 1), L(2, 4), L(6, 9)], id="implicit l"),
    pytest.param(
        "m 0. .1 L 2.2 3.3",
        [M(0, 0.1), L(2.2, 3.3)],
        id="floating point numbers",
    ),
    pytest.param("M0..1L.2.3.4.5", [M(0.0, 0.1), L(0.2, 0.3), L(0.4, 0.5)], id="why"),
)

svg_path_directives = (
    pytest.param("M 0 1 L 2 3", [M(0, 1), L(2, 3)], id="line"),
    pytest.param("m 0 1 l 2 3", [M(0, 1), L(2, 4)], id="relative line"),
    pytest.param("M 0 1 H 2", [M(0, 1), L(2, 1)], id="horizontal line"),
    pytest.param("M 0 1 h 2", [M(0, 1), L(2, 1)], id="relative horizontal line"),
    pytest.param("M 0 1 V 2", [M(0, 1), L(0, 2)], id="vertical line"),
    pytest.param("M 0 1 v 2", [M(0, 1), L(0, 3)], id="relative vertical line"),
    pytest.param(
        "M 0 1 C 2 3 4 5 6 7", [M(0, 1), C(2, 3, 4, 5, 6, 7)], id="cubic bezier"
    ),
    pytest.param(
        "M 0 1 c 2 3 4 5 6 7",
        [M(0, 1), C(2, 4, 4, 6, 6, 8)],
        id="relative cubic bezier",
    ),
    pytest.param("M 0 1 Q 2 3 4 5", [M(0, 1), Q(2, 3, 4, 5)], id="quadratic bezier"),
    pytest.param(
        "M 0 1 q 2 3 4 5", [M(0, 1), Q(2, 4, 4, 6)], id="relative quadratic bezier"
    ),
    pytest.param(
        "M 0 1 A 2 3 0 1 0 4 5",
        [M(0, 1), A(P(2, 3), 0, True, False, P(4, 5))],
        id="arc",
    ),
    pytest.param(
        "M 0 1 a 2 3 0 1 0 4 5",
        [M(0, 1), A(P(2, 3), 0, True, False, P(4, 6))],
        id="relative arc",
    ),
    pytest.param(
        "M 0 1 C 2 3 4 5 6 7 S 8 9 10 11",
        [M(0, 1), C(2, 3, 4, 5, 6, 7), C(8, 9, 8, 9, 10, 11)],
        id="smooth cubic bezier",
    ),
    pytest.param(
        "M 0 1 C 2 3 4 5 6 7 s 8 9 10 11",
        [M(0, 1), C(2, 3, 4, 5, 6, 7), C(8, 9, 14, 16, 16, 18)],
        id="relative smooth cubic bezier",
    ),
    pytest.param(
        "M 0 1 Q 2 3 4 5 T 6 7",
        [M(0, 1), Q(2, 3, 4, 5), Q(6, 7, 6, 7)],
        id="smooth quadratic bezier",
    ),
    pytest.param(
        "M 0 1 Q 2 3 4 5 t 6 7",
        [M(0, 1), Q(2, 3, 4, 5), Q(6, 7, 10, 12)],
        id="relative smooth quadratic bezier",
    ),
    pytest.param("M 0 1 z", [M(0, 1), Z()], id="close"),
    pytest.param(
        "M 0 1 L 2 3 M 3 4 L 5 6",
        [M(0, 1), L(2, 3), iz(), M(3, 4), L(5, 6)],
        id="implicit close",
    ),
    pytest.param(
        "M 0 0 c -7e-5 -4e-5 -8.8492 -3.1382 -8.8493 -3.1383",
        [M(0, 0), C(-7e-5, -4e-5, -8.8492, -3.1382, -8.8493, -3.1383)],
        id="exponentiated numbers",  # cf. issue #376
    ),
    pytest.param(
        "M 0 1 a5.168 5.168 0 013.06-1.837",
        [M(0, 1), A(P(5.168, 5.168), 0.0, False, True, P(3.06, -0.837))],
        id="arc with joined arguments",  # cf. issue #450
    ),
    # an error is rendered up to the last correct command, as in browsers
    pytest.param(
        "M 0 1 L 2 3 Z 4 5", [M(0, 1), L(2, 3), Z()], id="numbers after closepath"
    ),
    pytest.param("M 0 1 L 2 3 L", [M(0, 1), L(2, 3)], id="command without numbers"),
    pytest.param("M 0 1 L 2 3 A", [M(0, 1), L(2, 3)], id="arc without numbers"),
    pytest.param(
        "M 0 1 L 2 3 A 5 5 0 0", [M(0, 1), L(2, 3)], id="arc without all its numbers"
    ),
    pytest.param(
        "M 0 1 L 2 3 A 5 5 0 0 0 20 0 5",
        [M(0, 1), L(2, 3), A(P(5, 5), 0, False, False, P(20, 0))],
        id="repeated arc without all its numbers",
    ),
    pytest.param(
        "M 0 1 L 2 3 4 A",
        [M(0, 1), L(2, 3)],
        id="repeated line without all its numbers",
    ),
    pytest.param(
        "M 0 1 L 2 3 Z 4 A 5",
        [M(0, 1), L(2, 3), Z()],
        id="numbers after closepath, then an arc without its numbers",
    ),
)

svg_path_render_tests = (
    pytest.param(
        "M 0 1 C 2 3 4 5 6 7 S 8 9 10 11",
        "q 0 1 m 2 3 4 5 6 7 c 8 9 8 9 10 11 c h B Q",
        id="smooth cubic bezier",
    ),
    pytest.param(
        "M 0 1 S 8 9 10 11",
        "q 0 1 m 0 1 8 9 10 11 c h B Q",
        id="smooth cubic bezier unchained",
    ),
    pytest.param(
        "M 0 1 C 2 3 4 5 6 7 s 8 9 10 11",
        "q 0 1 m 2 3 4 5 6 7 c 8 9 14 16 16 18 c h B Q",
        id="relative smooth cubic bezier",
    ),
    pytest.param(
        "M 0 1 s 8 9 10 11",
        "q 0 1 m 0 1 8 10 10 12 c h B Q",
        id="relative smooth cubic bezier unchained",
    ),
    pytest.param(
        "M 0 1 Q 2 3 4 5 T 6 7",
        "q 0 1 m 1.3333 2.3333 2.6667 3.6667 4 5 c 5.3333 6.3333 6 7 6 7 c h B Q",
        id="smooth quadratic bezier",
    ),
    pytest.param(
        "M 0 1 T 6 7",
        "q 0 1 m 0 1 2 3 6 7 c h B Q",
        id="smooth quadratic bezier unchained",
    ),
    pytest.param(
        "M 0 1 Q 2 3 4 5 t 6 7",
        "q 0 1 m 1.3333 2.3333 2.6667 3.6667 4 5 c 5.3333 6.3333 7.3333 8.6667 10 12 c h B Q",
        id="relative smooth quadratic bezier",
    ),
    pytest.param(
        "M 0 1 t 6 7",
        "q 0 1 m 0 1 2 3.3333 6 8 c h B Q",
        id="relative smooth quadratic bezier unchained",
    ),
    pytest.param(
        "M 0 1 L 4 5 A 2 2 0 0 1 4 5 L 6 1",
        "q 0 1 m 4 5 l 6 1 l h B Q",
        id="arc ending at its start point is omitted",
    ),
    pytest.param(
        "M 4 5 a 2 2 0 1 1 0 0 L 6 1",
        "q 4 5 m 6 1 l h B Q",
        id="relative arc ending at its start point is omitted",
    ),
    pytest.param(
        # the rings of Font Awesome's instagram.svg: rounding made the radii of the
        # second ring look a bit too small for the arc, which made sqrt() fail
        (
            "M224.3 141a115 115 0 1 0 -.6 230 115 115 0 1 0 .6-230z"
            "m-.6 40.4a74.6 74.6 0 1 1 .6 149.2 74.6 74.6 0 1 1 -.6-149.2z"
        ),
        (
            "q 224.3 141 m 160.7873 140.8343 109.1657 192.1873 109 255.7 c "
            "108.8343 319.2127 160.1873 370.8343 223.7 371 c "
            "287.2127 371.1657 338.8343 319.8127 339 256.3 c "
            "339.1657 192.7873 287.8127 141.1657 224.3 141 c h "
            "223.7 181.4 m 264.9004 181.2343 298.4343 214.4996 298.6 255.7 c "
            "298.7657 296.9004 265.5004 330.4343 224.3 330.6 c "
            "183.0996 330.7657 149.5657 297.5004 149.4 256.3 c "
            "149.2343 215.0996 182.4996 181.5657 223.7 181.4 c h B Q"
        ),
        id="arc whose radii are scaled up to fit, with rounding errors",
    ),
)

svg_path_implicit_directives = (
    pytest.param("M 0 1 L 2 3 4 5", [M(0, 1), L(2, 3), L(4, 5)], id="line"),
    pytest.param("m 0 1 l 2 3 4 5", [M(0, 1), L(2, 4), L(6, 9)], id="relative line"),
    pytest.param("M 0 1 H 2 3", [M(0, 1), L(2, 1), L(3, 1)], id="horizontal line"),
    pytest.param(
        "M 0 1 h 2 3", [M(0, 1), L(2, 1), L(5, 1)], id="relative horizontal line"
    ),
    pytest.param("M 0 1 V 2 3", [M(0, 1), L(0, 2), L(0, 3)], id="vertical line"),
    pytest.param(
        "M 0 1 v 2 3", [M(0, 1), L(0, 3), L(0, 6)], id="relative vertical line"
    ),
    pytest.param(
        "M 0 1 C 2 3 4 5 6 7 8 9 10 11 12 13",
        [M(0, 1), C(2, 3, 4, 5, 6, 7), C(8, 9, 10, 11, 12, 13)],
        id="cubic bezier",
    ),
    pytest.param(
        "M 0 1 c 2 3 4 5 6 7 8 9 10 11 12 13",
        [M(0, 1), C(2, 4, 4, 6, 6, 8), C(14, 17, 16, 19, 18, 21)],
        id="relative cubic bezier",
    ),
    pytest.param(
        "M 0 1 Q 2 3 4 5 6 7 8 9",
        [M(0, 1), Q(2, 3, 4, 5), Q(6, 7, 8, 9)],
        id="quadratic bezier",
    ),
    pytest.param(
        "M 0 1 q 2 3 4 5 6 7 8 9",
        [M(0, 1), Q(2, 4, 4, 6), Q(10, 13, 12, 15)],
        id="relative quadratic bezier",
    ),
    pytest.param(
        "M 0 1 A 2 3 0 1 0 4 5 6 7 0 1 0 8 9",
        [
            M(0, 1),
            A(P(2, 3), 0, True, False, P(4, 5)),
            A(P(6, 7), 0, True, False, P(8, 9)),
        ],
        id="arc",
    ),
    pytest.param(
        "M 0 1 a 2 3 0 1 0 4 5 6 7 0 1 0 8 9",
        [
            M(0, 1),
            A(P(2, 3), 0, True, False, P(4, 6)),
            A(P(6, 7), 0, True, False, P(12, 15)),
        ],
        id="relative arc",
    ),
    pytest.param(
        "M 0 1 C 2 3 4 5 6 7 S 8 9 10 11 12 13 14 15",
        [
            M(0, 1),
            C(2, 3, 4, 5, 6, 7),
            C(8, 9, 8, 9, 10, 11),
            C(12, 13, 12, 13, 14, 15),
        ],
        id="smooth cubic bezier",
    ),
    pytest.param(
        "M 0 1 C 2 3 4 5 6 7 s 8 9 10 11 12 13 14 15",
        [
            M(0, 1),
            C(2, 3, 4, 5, 6, 7),
            C(8, 9, 14, 16, 16, 18),
            C(18, 20, 28, 31, 30, 33),
        ],
        id="relative smooth cubic bezier",
    ),
    pytest.param(
        "M 0 1 Q 2 3 4 5 T 6 7 8 9",
        [M(0, 1), Q(2, 3, 4, 5), Q(6, 7, 6, 7), Q(6, 7, 8, 9)],
        id="smooth quadratic bezier",
    ),
    pytest.param(
        "M 0 1 Q 2 3 4 5 t 6 7 8 9",
        [M(0, 1), Q(2, 3, 4, 5), Q(6, 7, 10, 12), Q(14, 17, 18, 21)],
        id="relative smooth quadratic bezier",
    ),
)


def svg_snippet(width="", height="", viewbox="", aspect=True):
    if width:
        width = f'width="{width}"'
    if height:
        height = f'height="{height}"'
    if viewbox:
        viewbox = f'viewBox="{viewbox}"'
    if aspect:
        aspect = 'preserveAspectRatio="xMidYMid"'
    else:
        aspect = 'preserveAspectRatio="none"'

    return f"""<?xml version="1.0" standalone="no"?>
        <svg {width} {height} {viewbox} {aspect} xmlns="http://www.w3.org/2000/svg" version="1.1">
        </svg>
        """


# test "renders" these onto a 10pt by 10pt page.
svg_shape_info_tests = (
    pytest.param(
        svg_snippet(width="10mm"),
        (resolve_length("10mm"), 10),
        Transform.identity(),
        no_error(),
        id="width only",
    ),
    pytest.param(
        svg_snippet(height="10mm"),
        (10, resolve_length("10mm")),
        Transform.identity(),
        no_error(),
        id="height only",
    ),
    pytest.param(
        svg_snippet(width="100%", height="100%"),
        (10, 10),
        Transform.identity(),
        no_error(),
        id="fit percent",
    ),
    pytest.param(
        svg_snippet(width="50%", height="50%"),
        (5, 5),
        Transform.identity(),
        no_error(),
        id="small percent",
    ),
    pytest.param(
        svg_snippet(width="10mm", height="10mm"),
        (resolve_length("10mm"),) * 2,
        Transform.identity(),
        no_error(),
        id="same shape",
    ),
    pytest.param(
        svg_snippet(width="11mm", height="9mm"),
        (resolve_length("11mm"), resolve_length("9mm")),
        Transform.identity(),
        no_error(),
        id="different shape",
    ),
    # as written by icon sets, relative to the default font size of 16px
    pytest.param(
        svg_snippet(width="1em", height="1em"),
        (resolve_length("16px"),) * 2,
        Transform.identity(),
        no_error(),
        id="em",
    ),
    pytest.param(
        svg_snippet(width="2em", height="1ex"),
        (resolve_length("32px"), resolve_length("8px")),
        Transform.identity(),
        no_error(),
        id="em and ex",
    ),
    pytest.param(
        svg_snippet(width="110%", height="90%"),
        (11, 9),
        Transform.identity(),
        no_error(),
        id="different shape, percent",
    ),
    pytest.param(
        svg_snippet(viewbox="0 0 100 100"),
        (10, 10),
        Transform.scaling(0.1),
        no_error(),
        id="viewbox 100",
    ),
    pytest.param(
        svg_snippet(width="5mm", height="6mm", viewbox="0 0 100 100"),
        (resolve_length("5mm"), resolve_length("6mm")),
        Transform.scaling(resolve_length("5mm") / 100).translate(
            x=0, y=10 * resolve_length("5mm") / 100
        ),
        no_error(),
        id="fixed size, viewbox 100",
    ),
    pytest.param(
        svg_snippet(viewbox="0 0 110 90"),
        (10, 10),
        Transform.scaling(10 / 110).translate(x=0, y=10 * 10 / 110),
        no_error(),
        id="viewbox wide",
    ),
    pytest.param(
        svg_snippet(viewbox="0 0 90 110"),
        (10, 10),
        Transform.scaling(10 / 110).translate(x=10 * 10 / 110, y=0),
        no_error(),
        id="viewbox tall",
    ),
    pytest.param(
        svg_snippet(viewbox="0 0 110 90", aspect=False),
        (10, 10),
        Transform.scaling(10 / 110, 10 / 90),
        no_error(),
        id="viewbox wide, no aspect preservation",
    ),
    pytest.param(
        svg_snippet(viewbox="0 0 90 110", aspect=False),
        (10, 10),
        Transform.scaling(10 / 90, 10 / 110),
        no_error(),
        id="viewbox tall, no aspect preservation",
    ),
    pytest.param(
        svg_snippet(viewbox="45 55 90 110"),
        (10, 10),
        Transform.scaling(10 / 110, 10 / 110).translate(-35 / 11, -5),
        no_error(),
        id="viewbox tall and shifted",
    ),
    pytest.param(
        svg_snippet(viewbox="45 55 90 110", aspect=False),
        (10, 10),
        Transform.scaling(10 / 90, 10 / 110).translate(-5, -5),
        no_error(),
        id="viewbox tall and shifted, no aspect preservation",
    ),
    pytest.param(
        svg_snippet(viewbox="0 0 -90 110", aspect=False),
        (10, 10),
        None,
        pytest.raises(ValueError),
        id="invalid viewbox",
    ),
    pytest.param(
        svg_snippet(viewbox="0 0 nan 110", aspect=False),
        (10, 10),
        None,
        pytest.raises(ValueError, match="invalid viewBox"),
        id="NaN viewbox width",
    ),
    pytest.param(
        svg_snippet(viewbox="0 0 90 inf", aspect=False),
        (10, 10),
        None,
        pytest.raises(ValueError, match="invalid viewBox"),
        id="infinite viewbox height",
    ),
    pytest.param(
        svg_snippet(viewbox="-inf 0 90 110", aspect=False),
        (10, 10),
        None,
        pytest.raises(ValueError, match="invalid viewBox"),
        id="infinite viewbox origin",
    ),
)

svg_current_color = (
    # if there's no color defined in the graphics context, we expect black
    # (that's the behaviour when the SVG is opened in a browser)
    pytest.param(
        None,
        None,
        "_black_by_default",
        id="red draw and",
    ),
    pytest.param(
        (255, 0, 0),
        (255, 0, 0),
        "_red_fill_draw",
        id="red fill and draw colors",
    ),
)
