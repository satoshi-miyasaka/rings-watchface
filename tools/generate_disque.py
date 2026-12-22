#!/usr/bin/env python3
"""Generates the Rings Disque watch face.

Disque is the mechanical-watch take on Rings: the five rings become discs
that turn under a fixed window at 12 o'clock, so whatever sits under the
window is now and the coming hours and days read clockwise from it. It reads
the same companion data as Rings (wear/.../Rings.kt) and the same holidays,
so it only changes how they are drawn.

    python3 tools/generate_disque.py

Outputs:
    disque/src/main/res/raw/watchface.xml
    disque/src/main/res/drawable-nodpi/wx_*.png, mark_*.png, preview.png

Everything else is drawn with PartDraw and PartText, so the face needs only
a few small images. The disc numerals use Cormorant Garamond (SIL OFL,
disque/src/main/res/font/cormorant_bold.ttf, a Latin subset of the 700
weight). The disc lettering can also be set in Cormorant with lining
figures, Cinzel or Jost (all SIL OFL, licences in disque/FONT_LICENSES/).

Options in the watch face editor: the disc lettering font, how the seconds
disc moves (one step a second, eight steps a second, or not at all), the
size of the hour and minute numerals (one setting for both), the colour of
12/3/6/9 o'clock and 00/15/30/45 minutes, and marks at those quarters.
"""

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_watchface as rings  # noqa: E402  holidays and the companion's packing

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "disque" / "src" / "main" / "res"

SIZE = 450
C = SIZE / 2
# Discs from the outside in, as in Rings: radius of the band's centre line,
# and half the band's width. The week's events run along the weekday disc's
# outer edge, as the hours' and minutes' events do on theirs, so there are
# four bands; the seconds band is the narrowest.
R = {"sec": 208.5, "min": 182.0, "hour": 152.5, "dow": 123.0}
HALF = {"sec": 10.0, "min": 13.0, "hour": 13.0, "dow": 13.0}
FLANGE_R = 223.0
CENTER_R = 110.0
MOON = (C, 221.0)  # centre of the moon aperture and the gauge above it
MOON_R = 40.0  # radius of the moon aperture
# A full moon just touches the aperture's rim and the two humps, so it shows
# whole at the top; the humps are a little larger than the moons to hide them
# at new moon.
MOON_SIZE = 15.8  # radius of each moon
# 1.5 px in from the rim, so the rim's gold line does not cover the moon's top.
MOON_ORBIT = MOON_R - MOON_SIZE - 1.5  # distance of the moons from the disc's centre
HUMP_R = MOON_SIZE + 0.5  # the humps sit on the horizon under the moons at new moon
GAUGE_R = 50.0  # centre line of the battery gauge around the aperture

# Colours (ARGB)
INK = "FF2A2622"
MUTED = "FF6E6452"
FLANGE = "FFD8CFB9"
BAND_A = "FFF1EBDD"
BAND_B = "FFE3D9C3"
OPAL = "FFECE5D5"
GOLD = "FFC9A050"
NAVY = "FF24396A"
BURGUNDY = "FF6E1E2B"
RED = "FFB3262E"
BLUE = "FF2A4F9A"
GREEN = "FF2F6B45"
HAIR = "FF9C2A22"
LENS = "40FFFFFF"
NIGHT = "FF18264D"
MOON_GOLD = "FFE2BC62"
# Ambient: black dial, grey print, lume for what is coming up.
LUME = "FF9FDCC4"
AMB_INK = "FFB4B8BE"
AMB_LINE = "FF55595F"

BANDS = {"sec": BAND_A, "min": BAND_B, "hour": BAND_A, "dow": BAND_B}
FONT = "cormorant_bold"
SEG = 360 / 7

# Lettering on the discs, chosen in the editor: (id, font resource, height of
# a digit and of a capital per pixel of font size). Classic keeps the sizes in
# CLASSIC_SIZE because its old-style figures do not line up with the capitals;
# the others are sized so their letters reach the heights in LETTER_HEIGHT.
FONTS = (
    ("classic", "cormorant_bold", None, None),
    ("lining", "cormorant_lining", 0.66, 0.64),
    ("cinzel", "cinzel_bold", 0.72, 0.70),
    ("jost", "jost_semibold", 0.73, 0.70),
)
CLASSIC_SIZE = {"sec": 16, "min": 22.5, "minLarge": 27, "minQuarter": 29, "minSmall": 20,
                "hour": 20, "hourLarge": 24, "hourQuarter": 26, "hourSmall": 18, "dow": 19}
LETTER_HEIGHT = {"sec": 11, "min": 14, "minLarge": 16.5, "minQuarter": 17.5, "minSmall": 12.5,
                 "hour": 13.5, "hourLarge": 16, "hourQuarter": 17, "hourSmall": 12, "dow": 13}


def capitals(role):
    """Roman hours and weekday letters are capitals; the rest are digits."""
    return role.startswith("hour") or role == "dow"


# Size of the hour and minute numerals, one setting for both discs on purpose.
NUM_SIZES = ("normal", "large", "quarters")


def size_role(opt, disc, i):
    """The size role of numeral i (0-11) on the hour or minute disc."""
    if opt == "large":
        return disc + "Large"
    if opt == "quarters":
        return disc + ("Quarter" if i % 3 == 0 else "Small")
    return disc


# Colour of 12/3/6/9 o'clock and 00/15/30/45 minutes, and of the marks there:
# (id, on the dial, in ambient). "white" keeps the ink on the light dial and
# turns white in ambient mode, where the rest of the lettering is grey.
QUARTER_COLORS = (
    ("white", INK, "FFFFFFFF"),
    ("red", RED, "FFEC6E63"),
    ("blue", BLUE, "FF86AAF2"),
)

# How far each disc turns so that now sits under the window. The seconds
# disc moves in eighths of a second, like a 28,800 vph movement.
TURN = {
    "sec": "-(floor([SECOND_MILLISECOND] * 8) / 8) * 6",
    "min": "-[MINUTE_SECOND] * 6",
    "hour": "-[HOUR_0_11_MINUTE] * 30",
    "dow": "-(([DAY_OF_WEEK] - 1) + [HOUR_0_23_MINUTE] / 24) * 360 / 7",
}
TURN["week"] = TURN["dow"]

# How the seconds disc moves, chosen in the editor. Eight steps a second looks
# like a mechanical movement but makes the watch redraw continuously.
SEC_MOTION = (
    ("tick", "-[SECOND] * 6"),
    ("beat", TURN["sec"]),
    ("off", None),
)

FULL = f'x="0" y="0" width="{SIZE}" height="{SIZE}"'
HIDE_IN_AMBIENT = '<Variant mode="AMBIENT" target="alpha" value="0"/>'
SHOW_IN_AMBIENT = '<Variant mode="AMBIENT" target="alpha" value="255"/>'

# Weather conditions (WEATHER.CONDITION, 0-15) and the icon for each. Rain and
# snow show their strength by the number of drops or asterisks; sleet counts
# as snow, fog and mist as cloud. 0 (unknown) shows nothing.
WEATHER_ICONS = (
    ("sun", (1, 8)),  # clear, sunny
    ("partly", (14,)),  # partly cloudy: the sun with a cloud over it
    ("cloud", (2, 3, 13)),  # cloudy, fog, mist
    ("rain1", (12,)),  # light rain
    ("rain2", (6,)),  # rain
    ("rain3", (4,)),  # heavy rain
    ("snow1", (11,)),  # light snow
    ("snow2", (7, 10)),  # snow, sleet
    ("snow3", (5,)),  # heavy snow
    ("storm", (9,)),  # thunderstorm
    ("wind", (15,)),  # windy
)
HOURLY = 8  # hours of forecast on the hour disc, from the current hour
DAILY = 7  # days of forecast on the weekday disc, from today

DOW_NAMES = ("SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT")
DOW_LETTERS = ("S", "M", "T", "W", "T", "F", "S")
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
ROMAN = ("XII", "I", "II", "III", "IIII", "V", "VI", "VII", "VIII", "IX", "X", "XI")


# ---------------------------------------------------------------- XML helpers

def point(angle, r, cx=C, cy=C):
    a = math.radians(angle)
    return cx + r * math.sin(a), cy - r * math.cos(a)


def mode_parts(mode):
    """(alpha attribute, variant) for a part shown in both modes, only the
    active one, or only ambient."""
    return {"both": ("", ""), "active": ("", HIDE_IN_AMBIENT), "ambient": (' alpha="0"', SHOW_IN_AMBIENT)}[mode]


def group(name, body, turn=None, angle=None, mode="both", box=FULL):
    alpha, variant = mode_parts(mode)
    ang = f' angle="{angle:.2f}"' if angle is not None else ""
    tr = f'<Transform target="angle" value="{turn}"/>' if turn else ""
    return (f'<Group name="{name}" {box} pivotX="0.5" pivotY="0.5"{ang}{alpha}>'
            f"{tr}{variant}{body}</Group>")


def draw(name, body, mode="both", box=FULL):
    alpha, variant = mode_parts(mode)
    return f'<PartDraw name="{name}" {box}{alpha}>{variant}{body}</PartDraw>'


def arc(r, a0, a1, color, width, cx=C, cy=C):
    return (f'<Arc centerX="{cx}" centerY="{cy}" width="{2 * r}" height="{2 * r}" '
            f'startAngle="{a0:.2f}" endAngle="{a1:.2f}">'
            f'<Stroke color="#{color}" thickness="{width}" cap="BUTT"/></Arc>')


def circle(r, color, width, cx=C, cy=C):
    return arc(r, 0, 360, color, width, cx, cy)


def disc_fill(r, color, cx=C, cy=C):
    return (f'<Ellipse x="{cx - r}" y="{cy - r}" width="{2 * r}" height="{2 * r}">'
            f'<Fill color="#{color}"/></Ellipse>')


def line(x1, y1, x2, y2, color, width, cap="BUTT"):
    return (f'<Line startX="{x1:.2f}" startY="{y1:.2f}" endX="{x2:.2f}" endY="{y2:.2f}">'
            f'<Stroke color="#{color}" thickness="{width}" cap="{cap}"/></Line>')


def radial_ticks(r1, r2, n, color, width, skip=0, cx=C, cy=C, a0=0.0, span=360.0, closed=True):
    out = []
    count = n if closed else n + 1
    for i in range(count):
        if skip and i % skip == 0:
            continue
        a = a0 + i * span / n
        x1, y1 = point(a, r1, cx, cy)
        x2, y2 = point(a, r2, cx, cy)
        out.append(line(x1, y1, x2, y2, color, width))
    return "".join(out)


def text(name, x, y, w, h, size, color, content, family=FONT, align="CENTER", spacing=None,
         weight="NORMAL", mode="both"):
    alpha, variant = mode_parts(mode)
    sp = f' letterSpacing="{spacing}"' if spacing else ""
    return (f'<PartText name="{name}" x="{round(x)}" y="{round(y)}" width="{round(w)}" height="{round(h)}"{alpha}>{variant}'
            f'<Text align="{align}" ellipsis="TRUE">'
            f'<Font family="{family}" size="{size}" weight="{weight}" color="#{color}"{sp}>'
            f"{content}</Font></Text></PartText>")


def template(fmt, *exprs):
    return "<Template>" + fmt + "".join(f'<Parameter expression="{e}"/>' for e in exprs) + "</Template>"


def on_disc(name, angle, r, w, h, size, color, content, mode="both", spacing=None, family=FONT):
    """Text centred at radius r on the disc's angle, upright when it is at 12."""
    return group(name, text(f"{name}T", C - w / 2, C - r - h / 2, w, h, size, color, content,
                            spacing=spacing, family=family), angle=angle, mode=mode)


_measure = {}


def lettering(font, role, content):
    """(size, box width, box height) for content in a font and size role."""
    _, res, digit, capital = font
    if digit is None:
        size = CLASSIC_SIZE[role]
    else:
        size = round(LETTER_HEIGHT[role] / (capital if capitals(role) else digit), 1)
    if res not in _measure:
        _measure[res] = ImageFont.truetype(str(RES / "font" / f"{res}.ttf"), 100)
    width = _measure[res].getlength(content) * size / 100
    return size, math.ceil(width * 1.2) + 6, math.ceil(size * 1.3)


def condition(name, expr, body, default=""):
    d = f"<Default>{default}</Default>" if default else ""
    return (f'<Condition><Expressions><Expression name="{name}"><![CDATA[{expr}]]></Expression>'
            f'</Expressions><Compare expression="{name}">{body}</Compare>{d}</Condition>')


def choose(prefix, cases, default=""):
    """One Condition with a Compare per (suffix, expression, body)."""
    exprs = "".join(f'<Expression name="{prefix}{s}"><![CDATA[{e}]]></Expression>' for s, e, _ in cases)
    compares = "".join(f'<Compare expression="{prefix}{s}">{b}</Compare>' for s, _, b in cases)
    d = f"<Default>{default}</Default>" if default else ""
    return f"<Condition><Expressions>{exprs}</Expressions>{compares}{d}</Condition>"


def lit(name, r, a0, a1, color, width, ambient=LUME, ambient_alpha=150):
    """A lit segment: its colour on the dial, lume in ambient."""
    return (draw(name, arc(r, a0, a1, color, width), mode="active")
            + f'<PartDraw name="{name}A" {FULL} alpha="0">'
            f'<Variant mode="AMBIENT" target="alpha" value="{ambient_alpha}"/>'
            f"{arc(r, a0, a1, ambient, width)}</PartDraw>")


# ---------------------------------------------------------------- the dial

# Where events sit on each disc: (radius, width).
MIN_EVENT = (R["min"] + HALF["min"] - 2.75, 5.5)
HOUR_EVENT = (R["hour"] + HALF["hour"] - 2.75, 5.5)
WEEK_EVENT = (R["dow"] + HALF["dow"] - 2.75, 5.5)
# Where a run of events ends, its line stops this many degrees short of the
# boundary, so an event that ends at 18:00 does not seem to reach the VI.
EVENT_END_GAP = {"hour": 2.5, "min": 2.0, "week": 1.5}
# Weekday letters sit between the week's events on the outer edge and the inner edge.
DOW_LETTER_R = R["dow"] - 2.5
# Letter colours for days off and all-day events: (on the dial, in ambient).
DAY_RED = (RED, "FFEC6E63")
DAY_BLUE = (BLUE, "FF86AAF2")
DAY_GREEN = (GREEN, "FF7CC496")


def dial_edges():
    return [R["sec"] + HALF["sec"]] + [(R[a] - HALF[a] + R[b] + HALF[b]) / 2 for a, b in
                              (("sec", "min"), ("min", "hour"), ("hour", "dow"))] + [CENTER_R]


def dial():
    edges = dial_edges()
    face = (disc_fill(FLANGE_R, FLANGE)
            + "".join(circle(R[k], BANDS[k], 2 * HALF[k]) for k in R)
            + disc_fill(CENTER_R, OPAL))
    seps = "".join(circle(r, INK, 0.7) for r in edges)
    amb_seps = "".join(circle(r, AMB_LINE, 1.2) for r in edges)
    flange = radial_ticks(FLANGE_R, R["sec"] + HALF["sec"] + 0.5, 120, INK, 0.6)
    return (draw("face", face, mode="active")
            + draw("separators", seps, mode="active")
            + draw("flangeTicks", flange, mode="active")
            + draw("separatorsAmbient", amb_seps, mode="ambient"))


def disc_print(ink, mode, font):
    """The printing on the discs (numerals, labels, dividers), turned with them."""
    fid, res = font[0], font[1]
    tag = f"{mode}{fid}"
    out = []

    def label(name, angle, r, role, content, color=ink):
        size, w, h = lettering(font, role, content)
        return on_disc(name, angle, r, w, h, size, color, content, family=res)

    def numerals(disc, texts):
        """The 12 numerals of the hour or minute disc under the shared size
        option, with 12/3/6/9 (00/15/30/45) under the colour option."""
        r = R[disc] - 3
        sizes = []
        for opt in NUM_SIZES:
            name = f"{disc}{tag}{opt}"
            plain = "".join(label(f"{name}{i}", i * 30, r, size_role(opt, disc, i), t)
                            for i, t in enumerate(texts) if i % 3)
            colors = "".join(
                f'<ListOption id="{cid}">'
                + group(f"{name}{cid}", "".join(
                    label(f"{name}{cid}{i}", i * 30, r, size_role(opt, disc, i), texts[i],
                          dial if mode == "active" else amb) for i in range(0, 12, 3)))
                + "</ListOption>" for cid, dial, amb in QUARTER_COLORS)
            sizes.append(f'<ListOption id="{opt}">'
                         + group(name, plain + f'<ListConfiguration id="quarterColor">{colors}</ListConfiguration>')
                         + "</ListOption>")
        return f'<ListConfiguration id="numSize">{"".join(sizes)}</ListConfiguration>'

    if mode == "active":  # the seconds disc stays out of ambient
        r = R["sec"]
        body = draw(f"secTicks{fid}", radial_ticks(r + HALF["sec"], r + HALF["sec"] - 3, 60, ink, 0.9, skip=5))
        body += "".join(label(f"sec{fid}{i}", i * 30, r - 0.5, "sec", f"{i * 5:02d}") for i in range(12))
        options = "".join(
            f'<ListOption id="{opt}">'
            + (group(f"secDisc{fid}{opt}", body, turn=turn) if turn else rings.empty())
            + "</ListOption>" for opt, turn in SEC_MOTION)
        out.append(group(f"secDisc{fid}", f'<ListConfiguration id="secMotion">{options}</ListConfiguration>',
                         mode=mode))

    r = R["min"]
    body = (draw(f"minTicks{tag}", radial_ticks(r - HALF["min"], r - HALF["min"] + 2.8, 60, ink, 0.7, skip=5))
            + numerals("min", [f"{i * 5:02d}" for i in range(12)]))
    out.append(group(f"minDisc{tag}", body, turn=TURN["min"], mode=mode))

    # The hours sit where the dividers used to be: each numeral marks the start of its hour.
    out.append(group(f"hourDisc{tag}", numerals("hour", ROMAN), turn=TURN["hour"], mode=mode))

    # Like the hours, each weekday's letter sits at the start of its day, with no dividers.
    r = R["dow"]
    body = "".join(label(f"dow{tag}{i}", i * SEG, DOW_LETTER_R, "dow", DOW_LETTERS[i]) for i in range(7))
    out.append(group(f"dowDisc{tag}", body, turn=TURN["dow"], mode=mode))
    return "".join(out)


def disc_lettering():
    """disc_print in each font, under the font option."""
    options = "".join(
        f'<ListOption id="{font[0]}">'
        + group(f"lettering{font[0]}", disc_print(INK, "active", font) + disc_print(AMB_INK, "ambient", font))
        + "</ListOption>" for font in FONTS)
    return f'<ListConfiguration id="discFont">{options}</ListConfiguration>'


def quarter_marks():
    """An inward triangle at 12 o'clock and 00 minutes and short lines at the
    other quarters, on the outer edge of the hour and minute discs over the
    events, in the quarter colour; switched in the editor."""
    def marks(disc, cid, dial, amb):
        r = R[disc] + HALF[disc]
        lines = lambda color: "".join(line(*point(a, r), *point(a, r - 5.5), color, 1.8) for a in (90, 180, 270))
        tri = lambda name, res, alpha: (f'<PartImage name="{name}" x="{round(C - 5)}" y="{round(C - r)}" '
                                        f'width="10" height="8"{alpha}><Image resource="{res}"/>'
                                        + (SHOW_IN_AMBIENT if alpha else HIDE_IN_AMBIENT) + "</PartImage>")
        name = f"{disc}Marks{cid}"
        body = (draw(f"{name}Lines", lines(dial), mode="active") + draw(f"{name}LinesAmb", lines(amb), mode="ambient")
                + tri(f"{name}Top", f"mark_{cid}", "") + tri(f"{name}TopAmb", f"mark_{cid}_amb", ' alpha="0"'))
        return group(name, body, turn=TURN[disc])

    colors = "".join(f'<ListOption id="{cid}">'
                     + group(f"marks{cid}", marks("hour", cid, dial, amb) + marks("min", cid, dial, amb))
                     + "</ListOption>" for cid, dial, amb in QUARTER_COLORS)
    return ('<BooleanConfiguration id="quarterMarks">'
            f'<BooleanOption id="TRUE">{group("marks", f"<ListConfiguration id=\"quarterColor\">{colors}</ListConfiguration>")}'
            "</BooleanOption>"
            f'<BooleanOption id="FALSE">{rings.empty()}</BooleanOption>'
            "</BooleanConfiguration>")


def user_configurations():
    def options(ids, prefix):
        return "".join(f'<ListOption id="{i}" displayName="@string/{prefix}_{i}"/>' for i in ids)

    return ("<UserConfigurations>"
            '<ListConfiguration id="discFont" displayName="@string/cfg_disc_font" defaultValue="classic">'
            + options([f[0] for f in FONTS], "font") + "</ListConfiguration>"
            '<ListConfiguration id="numSize" displayName="@string/cfg_num_size" defaultValue="normal">'
            + options(NUM_SIZES, "num_size") + "</ListConfiguration>"
            '<ListConfiguration id="quarterColor" displayName="@string/cfg_quarter_color" defaultValue="white">'
            + options([q[0] for q in QUARTER_COLORS], "quarter_color") + "</ListConfiguration>"
            '<BooleanConfiguration id="quarterMarks" displayName="@string/cfg_quarter_marks" defaultValue="FALSE"/>'
            + "".join(f'<BooleanConfiguration id="restDay{i}" displayName="@string/cfg_rest_day_{i}" '
                      f'defaultValue="{"TRUE" if i in REST_DAYS_DEFAULT else "FALSE"}"/>' for i in range(7))
            + '<ListConfiguration id="secMotion" displayName="@string/cfg_sec_motion" defaultValue="tick">'
            + options([m[0] for m in SEC_MOTION], "sec_motion") + "</ListConfiguration>"
            "</UserConfigurations>")


REST_DAYS_DEFAULT = (0, 6)  # Sunday and Saturday


def day_letter(name, i, colors):
    """Weekday letter i redrawn in a colour over the plain one, in the chosen
    font, on the dial and in ambient. Not turned: put it in a group that turns
    with the weekday disc."""
    dial, amb = colors
    options = ""
    for font in FONTS:
        fid, res = font[0], font[1]
        size, w, h = lettering(font, "dow", DOW_LETTERS[i])
        options += (f'<ListOption id="{fid}">'
                    + group(f"{name}{fid}",
                            on_disc(f"{name}{fid}D", i * SEG, DOW_LETTER_R, w, h, size, dial, DOW_LETTERS[i],
                                    mode="active", family=res)
                            + on_disc(f"{name}{fid}A", i * SEG, DOW_LETTER_R, w, h, size, amb, DOW_LETTERS[i],
                                      mode="ambient", family=res))
                    + "</ListOption>")
    return f'<ListConfiguration id="discFont">{options}</ListConfiguration>'


def day_marks():
    """Weekday letters in colour for the regular days off chosen in the editor
    (Saturday in blue, the rest in red) and for holidays in the coming week (red)."""
    body = ""
    for i in range(7):
        colors = DAY_BLUE if i == 6 else DAY_RED
        body += (f'<BooleanConfiguration id="restDay{i}">'
                 f'<BooleanOption id="TRUE">{group(f"restDay{i}", day_letter(f"restDay{i}", i, colors))}'
                 f'</BooleanOption><BooleanOption id="FALSE">{rings.empty()}</BooleanOption>'
                 "</BooleanConfiguration>")
    by_index = {i: [] for i in range(7)}
    for year in rings.HOLIDAY_YEARS:
        for d in rings.japanese_holidays(year):
            idx = rings.ring_index(d)
            lo = d - rings.dt.timedelta(days=6)
            by_index[idx].append((int(lo.strftime("%Y%m%d")), int(d.strftime("%Y%m%d"))))
    for idx, ranges in by_index.items():
        if ranges:
            terms = " || ".join(f"({rings.DATE_NUM} >= {lo} && {hi} >= {rings.DATE_NUM})" for lo, hi in ranges)
            body += condition(f"holiday{idx}", terms, group(f"holiday{idx}", day_letter(f"holiday{idx}", idx, DAY_RED)))
    return group("dayMarks", body, turn=TURN["dow"])


# ---------------------------------------------------------------- companion data

V = rings.V
T = rings.T


def data_slot(slot_id, name, source, body):
    """As in Rings: a full-face slot fixed to one of the companion's sources.
    Keep the slot order once people use the face (see generate_watchface.py)."""
    return (f'<ComplicationSlot slotId="{slot_id}" name="{name}" displayName="@string/{name}" '
            f'{FULL} supportedTypes="GOAL_PROGRESS" isCustomizable="FALSE">'
            f'<DefaultProviderPolicy defaultSystemProvider="EMPTY" defaultSystemProviderType="GOAL_PROGRESS" '
            f'primaryProvider="{rings.COMPANION}{source}" primaryProviderType="GOAL_PROGRESS"/>'
            f'<BoundingBox {FULL}/>'
            f'<Complication type="GOAL_PROGRESS">{body}</Complication></ComplicationSlot>')


def bit(field, i):
    return rings.bit(field, i)


def event_segment(name, this, after, r, a0, a1, gap, color, width, **kw):
    """A lit segment from a0 to a1 while [this] is set. When the next segment
    is off it stops gap degrees short, so a run of events ends visibly before
    the next boundary. after is None where the next segment lives in another
    complication and cannot be read; the segment then runs to the boundary."""
    full = lit(f"{name}F", r, a0, a1, color, width, **kw)
    if after is None:
        return condition(name, this, full)
    return choose(name, [("Run", f"({this}) && ({after})", full),
                         ("End", this, lit(f"{name}E", r, a0, a1 - gap, color, width, **kw))])


def minute_segments(prefix, field, shift, ks, after_last=None):
    """Minutes ks from field (bit k - shift). after_last: the bit after the
    last one, if it is in the same complication."""
    r, w = MIN_EVENT
    last = ks[-1]
    return "".join(event_segment(f"{prefix}{k}", bit(field, k - shift),
                                 bit(field, k + 1 - shift) if k < last else after_last,
                                 r, k * 6, (k + 1) * 6, EVENT_END_GAP["min"], NAVY, w) for k in ks)


def week_day(day, field, shift, offset="", after_last=None):
    """The 2-hour blocks of one weekday. after_last: the next day's first
    block, if it is in the same complication."""
    r, w = WEEK_EVENT
    block = SEG / 12
    f = f"({field}{offset})"
    return "".join(event_segment(f"week{day}b{b}", bit(f, shift + b),
                                 bit(f, shift + b + 1) if b < 11 else after_last,
                                 r, day * SEG + b * block, day * SEG + (b + 1) * block, EVENT_END_GAP["week"],
                                 BURGUNDY, w, ambient_alpha=110)
                   for b in range(12))


def gauge_parts(battery, valid):
    """The phone's battery as a power-reserve gauge above the moon, -70 to +70 degrees."""
    cx, cy = MOON
    angle = f"-70 + ({battery}) * 1.4"
    fill = (f'<PartDraw name="gaugeFill" {FULL}>{HIDE_IN_AMBIENT}'
            f'<Arc centerX="{cx}" centerY="{cy}" width="{2 * GAUGE_R}" height="{2 * GAUGE_R}" startAngle="-70" endAngle="-70">'
            f'<Stroke color="#{GOLD}" thickness="3" cap="BUTT"/>'
            f'<Transform target="endAngle" value="{angle}"/></Arc></PartDraw>')
    box = f'x="{round(cx - 60)}" y="{round(cy - 60)}" width="120" height="120"'
    marker = group("gaugeMarker", draw("gaugeMarkerLine", line(60, 60 - GAUGE_R + 7.5, 60, 60 - GAUGE_R + 3, NAVY, 2.6, "ROUND"))
                   + f'<PartDraw name="gaugeMarkerAmb" x="0" y="0" width="120" height="120" alpha="0">'
                   f"{SHOW_IN_AMBIENT}{line(60, 60 - GAUGE_R + 7.5, 60, 60 - GAUGE_R + 3, LUME, 2.6, 'ROUND')}</PartDraw>",
                   turn=angle, box=box)
    # The reading sits beside the full end of the gauge.
    x, y = point(70, GAUGE_R + 2, cx, cy)
    label = (text("gaugeLabel", x + 4, y - 9, 30, 16, 12, MUTED, template("%d", battery), align="START",
                  mode="active")
             + text("gaugeLabelAmb", x + 4, y - 9, 30, 16, 12, AMB_INK, template("%d", battery), align="START",
                    mode="ambient"))
    return condition("phoneValid", valid, fill + marker + label)


def companion_slots():
    r, w = HOUR_EVENT
    # 24 half-hour segments, as in Rings.
    hour = "".join(event_segment(f"hourBit{i}", bit(V, i), bit(V, (i + 1) % 24), r, i * 15, (i + 1) * 15,
                                 EVENT_END_GAP["hour"], NAVY, w) for i in range(24))
    hour_slot = (group("hourEvents", hour, turn=TURN["hour"])
                 + group("minEventsLow", minute_segments("minLo", f"({T} - 1)", 0, range(24)), turn=TURN["min"]))

    t1 = f"({T} - 1)"
    week_a = (week_day(0, V, 0, after_last=bit(V, 12)) + week_day(1, V, 12, after_last=bit(t1, 0))
              + week_day(2, T, 0, " - 1", after_last=bit(t1, 12)) + week_day(3, T, 12, " - 1"))
    week_b = (week_day(4, V, 0, after_last=bit(V, 12)) + week_day(5, V, 12, after_last=bit(t1, 0))
              + week_day(6, T, 0, " - 1"))

    all_day_b = "".join(condition(f"allDay{d}", bit(f"({T} - 1)", 19 + d),
                                  group(f"allDay{d}", day_letter(f"allDay{d}", d, DAY_GREEN)))
                        for d in range(5))
    all_day_m = "".join(condition(f"allDay{d}", bit(f"({T} - 1)", 20 + d - 5),
                                  group(f"allDay{d}", day_letter(f"allDay{d}", d, DAY_GREEN)))
                        for d in range(5, 7))
    days_off = "".join(condition(f"dayOff{d}", bit(f"({T} - 1)", 12 + d),
                                 group(f"dayOff{d}", day_letter(f"dayOff{d}", d, DAY_RED)))
                       for d in range(7))

    minutes_high = (minute_segments("minHi", V, 24, range(24, 48), after_last=bit(f"({T} - 1)", 0))
                    + minute_segments("minTop", f"({T} - 1)", 48, range(48, 60)))
    battery = f"(floor(({T} - 1) / 4096) % 128)"
    minute_slot = (group("minEventsHigh", minutes_high, turn=TURN["min"])
                   + group("allDayLate", all_day_m, turn=TURN["dow"])
                   + gauge_parts(battery, bit(f"({T} - 1)", 19)))

    return (data_slot(1, "ring_hour", "HourRingDataSource", hour_slot)
            + data_slot(2, "ring_week_a", "WeekADataSource", group("weekA", week_a, turn=TURN["week"]))
            + data_slot(3, "ring_week_b", "WeekBDataSource",
                        group("weekB", week_b, turn=TURN["week"])
                        + group("dayFlags", all_day_b + days_off, turn=TURN["dow"]))
            + data_slot(4, "ring_minute", "MinuteRingDataSource", minute_slot))


# ---------------------------------------------------------------- weather

ICON = 20  # icon size on the face


def weather_icon(prefix, avail, cond, angle, r, suffix=""):
    """The icon for a forecast, centred at radius r and the given angle from 12.
    suffix picks the image set: "" in colour, "_amb" in grey for ambient."""
    img = lambda kind: (f'<PartImage name="{prefix}{kind}" x="{round(C - ICON / 2)}" y="{round(C - r - ICON / 2)}" '
                        f'width="{ICON}" height="{ICON}"><Image resource="wx_{kind}{suffix}"/></PartImage>')
    cases = [(kind, f"{avail} && (" + " || ".join(f"{cond} == {v}" for v in values) + ")", img(kind))
             for kind, values in WEATHER_ICONS]
    return group(f"{prefix}Icon", choose(prefix, cases), angle=angle)


def forecasts():
    """Icons in colour on the dial and in grey in ambient mode."""
    out = []
    for mode, sfx, img in (("active", "", ""), ("ambient", "A", "_amb")):
        r = R["hour"] - 3
        for k in range(HOURLY):
            avail = f"[WEATHER.HOURS.{k}.IS_AVAILABLE]"
            # The hour starting k hours after this one, relative to the window.
            turn = f"{k * 30} - ([MINUTE_SECOND]) * 0.5"
            body = weather_icon(f"wxH{sfx}{k}", avail, f"[WEATHER.HOURS.{k}.CONDITION]", 15, r, img)
            out.append(group(f"wxHour{sfx}{k}", condition(f"wxH{sfx}{k}On", avail, body), turn=turn, mode=mode))
        r = DOW_LETTER_R
        for d in range(DAILY):
            avail = f"[WEATHER.DAYS.{d}.IS_AVAILABLE]"
            turn = f"({d} + 0.5) * {SEG:.4f} - [HOUR_0_23_MINUTE] / 24 * {SEG:.4f}"
            body = weather_icon(f"wxD{sfx}{d}", avail, f"[WEATHER.DAYS.{d}.CONDITION_DAY]", 0, r, img)
            out.append(group(f"wxDay{sfx}{d}", condition(f"wxD{sfx}{d}On", avail, body), turn=turn, mode=mode))
    return "".join(out)


# ---------------------------------------------------------------- centre

def moon():
    """Moon phase: a night-blue disc with two moons turning half a turn per
    lunation, seen through a window with two humps, as on a mechanical watch."""
    cx, cy = MOON
    half = 42  # half the size of the turning disc's box
    box = f'x="{round(cx - half)}" y="{round(cy - half)}" width="{2 * half}" height="{2 * half}"'
    moons = draw("moons", disc_fill(MOON_SIZE, MOON_GOLD, half - MOON_ORBIT, half)
                 + disc_fill(MOON_SIZE, MOON_GOLD, half + MOON_ORBIT, half),
                 box=f'x="0" y="0" width="{2 * half}" height="{2 * half}"')
    # Below the horizon, and the humps that hide the moons around new moon.
    # The night disc is MOON_R + 2, so the cover reaches past its lower edge.
    cover = (f'<Rectangle x="{cx - MOON_R - 4}" y="{cy}" width="{2 * MOON_R + 8}" height="{MOON_R + 6}">'
             f'<Fill color="#{OPAL}"/></Rectangle>'
             + disc_fill(HUMP_R, OPAL, cx - MOON_ORBIT, cy) + disc_fill(HUMP_R, OPAL, cx + MOON_ORBIT, cy))
    frame = (f'<Arc centerX="{cx}" centerY="{cy}" width="{2 * MOON_R}" height="{2 * MOON_R}" '
             f'startAngle="-90" endAngle="90"><Stroke color="#{GOLD}" thickness="1.5" cap="BUTT"/></Arc>'
             + line(cx - MOON_R - 6, cy, cx + MOON_R + 6, cy, GOLD, 1.1))
    # The full moon is at the top when MOON_PHASE_POSITION is half way through its 0-27 cycle.
    return group("moon", draw("night", disc_fill(MOON_R + 2, NIGHT))
                 + group("moonDisc", moons, turn="[MOON_PHASE_POSITION] / 28 * 180", box=box)
                 + draw("moonCover", cover) + draw("moonFrame", frame), mode="active")


def gauge_static():
    cx, cy = MOON
    track = (f'<Arc centerX="{cx}" centerY="{cy}" width="{2 * GAUGE_R}" height="{2 * GAUGE_R}" startAngle="-70" endAngle="70">'
             f'<Stroke color="#FFD2C6AB" thickness="3" cap="BUTT"/></Arc>')
    ticks = "".join(
        line(*point(-70 + 14 * i, GAUGE_R - 1.5, cx, cy),
             *point(-70 + 14 * i, GAUGE_R - 1.5 - (2.8 if i % 5 == 0 else 1.7), cx, cy),
             INK, 0.7) for i in range(1, 10))
    # Empty and full stand out on the dial and stay lit in ambient mode.
    ends = lambda color: "".join(line(*point(a, GAUGE_R + 3, cx, cy), *point(a, GAUGE_R - 5.5, cx, cy), color, 2.2, "ROUND")
                                 for a in (-70, 70))
    return (draw("gauge", track + ticks + ends(GOLD), mode="active")
            + draw("gaugeEndsAmb", ends(LUME), mode="ambient"))


def centre():
    rings_logo = (text("logo", C - 60, 140, 120, 20, 17, INK, "RINGS", spacing=0.35, mode="active")
                  + text("logoAmb", C - 60, 140, 120, 20, 17, AMB_INK, "RINGS", spacing=0.35, mode="ambient"))

    def weather_text(color, mode, sfx):
        return condition(f"weather{sfx}", "[WEATHER.IS_AVAILABLE] && !([WEATHER.IS_ERROR])",
                         text(f"weatherText{sfx}", C - 75, 254, 150, 22, 16, color,
                              template("%d° %s", "[WEATHER.TEMPERATURE]", "[WEATHER.CONDITION_NAME]"),
                              family="SYNC_TO_DEVICE", mode=mode),
                         text(f"weatherNone{sfx}", C - 75, 254, 150, 22, 16, color, "--°",
                              family="SYNC_TO_DEVICE", mode=mode))

    def date(color, mode, sfx):
        return choose(f"dateMon{sfx}", [(str(i), f"[MONTH] == {i + 1}",
                                         text(f"dateMon{sfx}{i}", C - 60, 276, 120, 18, 14, color,
                                              template(f"{name} %d", "[DAY]"), spacing=0.12, mode=mode))
                                        for i, name in enumerate(MONTHS)])

    return (moon() + gauge_static() + rings_logo
            + weather_text(INK, "active", "") + weather_text(AMB_INK, "ambient", "Amb")
            + date(MUTED, "active", "") + date(AMB_INK, "ambient", "Amb"))


def next_event():
    event = template("%s %s", "[COMPLICATION.TITLE]", "[COMPLICATION.TEXT]")
    return ('<ComplicationSlot slotId="0" name="nextEvent" displayName="@string/next_event" '
            'x="137" y="229" width="176" height="26" supportedTypes="LONG_TEXT" isCustomizable="TRUE">'
            '<DefaultProviderPolicy defaultSystemProvider="NEXT_EVENT" defaultSystemProviderType="LONG_TEXT"/>'
            '<BoundingBox x="0" y="0" width="176" height="26"/>'
            '<Complication type="LONG_TEXT">'
            + text("eventLong", 0, 0, 176, 26, 16, NAVY, event, family="SYNC_TO_DEVICE", weight="BOLD",
                   mode="active")
            + text("eventLongAmb", 0, 0, 176, 26, 16, LUME, event, family="SYNC_TO_DEVICE", weight="BOLD",
                   mode="ambient")
            + "</Complication></ComplicationSlot>")


def index_window():
    x, y0, y1, w = C - 14, 3.0, C - CENTER_R + 1, 28
    lens = (f'<RoundRectangle x="{x}" y="{y0}" width="{w}" height="{y1 - y0}" cornerRadiusX="3.5" '
            f'cornerRadiusY="3.5"><Fill color="#{LENS}"/><Stroke color="#{GOLD}" thickness="1.7"/></RoundRectangle>'
            + line(C, y0 + 3, C, y1 - 3, HAIR, 0.8))
    lens_amb = (f'<RoundRectangle x="{x}" y="{y0}" width="{w}" height="{y1 - y0}" cornerRadiusX="3.5" '
                f'cornerRadiusY="3.5"><Stroke color="#{LUME}" thickness="1.7"/></RoundRectangle>'
                + line(C, y0 + 3, C, y1 - 3, LUME, 0.8))
    return draw("lens", lens, mode="active") + draw("lensAmb", lens_amb, mode="ambient")


def watchface_xml():
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!-- Generated by tools/generate_disque.py. Edit the script, not this file. -->
<WatchFace width="{SIZE}" height="{SIZE}" clipShape="CIRCLE">
  <Metadata key="CLOCK_TYPE" value="ANALOG"/>
  <Metadata key="PREVIEW_TIME" value="10:08:32"/>
  {user_configurations()}
  <Scene backgroundColor="#FF000000">
    {dial()}
    {disc_lettering()}
    {day_marks()}
    {companion_slots()}
    {quarter_marks()}
    {forecasts()}
    {centre()}
    {next_event()}
    {index_window()}
  </Scene>
</WatchFace>
"""


# ---------------------------------------------------------------- images

SS = 8


def rgba(argb):
    return tuple(int(argb[i:i + 2], 16) for i in (2, 4, 6, 0))


WX_COLORS = {"sun": "FFC08A1E", "cloud": "FF858891", "rain": "FF2F5D9E", "snow": "FF5F86B8", "bolt": "FF7A3FA0",
             "wind": "FF5A7078"}


def icons():
    """The weather icons of WEATHER_ICONS, in colour and in the ambient grey.
    Drawn on a 12-unit grid at 8 px a unit, then scaled down to 48 px."""
    out = RES / "drawable-nodpi"
    u = 8  # pixels per unit while drawing
    clear = (0, 0, 0, 0)

    def sun(d, col, cx=6, cy=6, r=2.3, ray=(3.5, 5.0), w=0.9):
        d.ellipse([(cx - r) * u, (cy - r) * u, (cx + r) * u, (cy + r) * u], fill=col)
        for i in range(8):
            a = i / 8 * 2 * math.pi
            d.line([((cx + ray[0] * math.cos(a)) * u, (cy + ray[0] * math.sin(a)) * u),
                    ((cx + ray[1] * math.cos(a)) * u, (cy + ray[1] * math.sin(a)) * u)], fill=col, width=round(w * u))

    def cloud(d, col, ox=0.0, oy=0.0, k=1.0):
        for cx, cy, r in ((-2.4, 0.9, 2.3), (0.3, -0.6, 3.1), (2.8, 1.0, 2.2)):
            x, y, rr = 6 + ox + cx * k, 6 + oy + cy * k, r * k
            d.ellipse([(x - rr) * u, (y - rr) * u, (x + rr) * u, (y + rr) * u], fill=col)
        d.rectangle([(6 + ox - 2.4 * k) * u, (6 + oy + k) * u, (6 + ox + 2.8 * k) * u, (6 + oy + 3.2 * k) * u], fill=col)

    def drop(d, col, cx, cy, r):
        d.ellipse([(cx - r) * u, (cy - r) * u, (cx + r) * u, (cy + r) * u], fill=col)
        d.polygon([((cx - r * 0.93) * u, (cy - r * 0.35) * u), ((cx + r * 0.93) * u, (cy - r * 0.35) * u),
                   (cx * u, (cy - r * 2.3) * u)], fill=col)

    def asterisk(d, col, cx, cy, r, w):
        for i in range(3):
            a = i / 3 * math.pi + math.pi / 2
            d.line([((cx + r * math.cos(a)) * u, (cy + r * math.sin(a)) * u),
                    ((cx - r * math.cos(a)) * u, (cy - r * math.sin(a)) * u)], fill=col, width=round(w * u))

    drops = {1: [(6, 7.2, 2.7)], 2: [(4.0, 5.6, 2.2), (8.0, 8.4, 2.2)],
             3: [(3.2, 5.0, 1.9), (8.8, 5.0, 1.9), (6.0, 9.4, 1.9)]}
    stars = {1: [(6, 6, 4.8, 1.1)], 2: [(3.8, 3.9, 3.0, 1.0), (8.2, 8.1, 3.0, 1.0)],
             3: [(3.3, 3.5, 2.6, 0.95), (8.7, 3.5, 2.6, 0.95), (6.0, 8.6, 2.6, 0.95)]}

    def draw_icon(d, kind, col):
        if kind == "sun":
            sun(d, col["sun"])
        elif kind == "partly":
            # the cloud over the sun's lower right, with a thin gap cut around it
            sun(d, col["sun"], cx=4.6, cy=4.4, r=2.0, ray=(3.0, 4.2), w=0.8)
            cloud(d, clear, ox=1.4, oy=1.9, k=0.95 * 1.12)
            cloud(d, col["cloud"], ox=1.4, oy=1.9, k=0.95)
        elif kind == "cloud":
            cloud(d, col["cloud"])
        elif kind.startswith("rain"):
            for cx, cy, r in drops[int(kind[-1])]:
                drop(d, col["rain"], cx, cy, r)
        elif kind.startswith("snow"):
            for cx, cy, r, w in stars[int(kind[-1])]:
                asterisk(d, col["snow"], cx, cy, r, w)
        elif kind == "storm":
            pts = [(7.2, 0.6), (3.2, 6.6), (5.8, 6.6), (4.6, 11.4), (8.8, 5.0), (6.2, 5.0), (7.6, 0.6)]
            d.polygon([(x * u, y * u) for x, y in pts], fill=col["bolt"])
        elif kind == "wind":
            w = round(1.0 * u)
            c = col["wind"]
            d.line([(1.0 * u, 4.0 * u), (8.0 * u, 4.0 * u)], fill=c, width=w)
            d.arc([6.6 * u, 1.2 * u, 9.4 * u, 4.0 * u], 180, 450, fill=c, width=w)
            d.line([(1.0 * u, 6.4 * u), (10.4 * u, 6.4 * u)], fill=c, width=w)
            d.line([(1.0 * u, 8.8 * u), (6.6 * u, 8.8 * u)], fill=c, width=w)
            d.arc([5.2 * u, 8.8 * u, 8.0 * u, 11.6 * u], 270, 540, fill=c, width=w)

    for suffix, palette in (("", WX_COLORS), ("_amb", {k: AMB_INK for k in WX_COLORS})):
        col = {k: rgba(v) for k, v in palette.items()}
        for kind, _ in WEATHER_ICONS:
            img = Image.new("RGBA", (12 * u, 12 * u), clear)
            draw_icon(ImageDraw.Draw(img), kind, col)
            img.resize((48, 48), Image.LANCZOS).save(out / f"wx_{kind}{suffix}.png")


def mark_images():
    """The inward triangle of quarter_marks in each quarter colour, on the dial and in ambient."""
    for name, color in [(f"mark_{cid}", dial) for cid, dial, _ in QUARTER_COLORS] + \
                       [(f"mark_{cid}_amb", amb) for cid, _, amb in QUARTER_COLORS]:
        img = Image.new("RGBA", (10 * SS, 8 * SS), (0, 0, 0, 0))
        ImageDraw.Draw(img).polygon([(0, 0), (10 * SS, 0), (5 * SS, 8 * SS)], fill=rgba(color))
        img.resize((40, 32), Image.LANCZOS).save(RES / "drawable-nodpi" / f"{name}.png", optimize=True)


def preview_png():
    """A still of the face at 10:08:32 on a Thursday, for the watch face picker."""
    k = SIZE * 2
    s = 2
    img = Image.new("RGBA", (k, k), (0, 0, 0, 255))
    font_path = RES / "font" / f"{FONT}.ttf"

    def font(size):
        return ImageFont.truetype(str(font_path), int(size * s))

    def ring(r, width, color, a0=0, a1=360):
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        box = [(C - r) * s, (C - r) * s, (C + r) * s, (C + r) * s]
        ImageDraw.Draw(layer).arc(box, a0 - 90, a1 - 90, fill=rgba(color), width=max(1, int(width * s)))
        img.alpha_composite(layer)

    d = ImageDraw.Draw(img)
    d.ellipse([(C - FLANGE_R) * s] * 2 + [(C + FLANGE_R) * s] * 2, fill=rgba(FLANGE))
    for key, r in R.items():
        ring(r, 2 * HALF[key], BANDS[key])
    d.ellipse([(C - CENTER_R) * s] * 2 + [(C + CENTER_R) * s] * 2, fill=rgba(OPAL))
    turns = {"sec": -32 * 6, "min": -(8 + 32 / 60) * 6, "hour": -(10 + 8 / 60) * 30,
             "dow": -(4 + 10.14 / 24) * SEG}

    def label(txt, angle, r, size, color=INK):
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).text((C * s, (C - r) * s), txt, font=font(size), fill=rgba(color), anchor="mm")
        img.alpha_composite(layer.rotate(-angle, resample=Image.BICUBIC, center=(C * s, C * s)))

    ring(HOUR_EVENT[0], HOUR_EVENT[1], NAVY, 14 * 30 % 360 + turns["hour"], 15 * 30 % 360 + turns["hour"])
    ring(WEEK_EVENT[0], WEEK_EVENT[1], BURGUNDY, 4 * SEG + 5 * SEG / 12 + turns["dow"],
         4 * SEG + 6 * SEG / 12 + turns["dow"])
    for i in range(12):
        label(f"{i * 5:02d}", i * 30 + turns["sec"], R["sec"] - 0.5, 16)
        label(f"{i * 5:02d}", i * 30 + turns["min"], R["min"] - 3, 20)
        label(ROMAN[i], i * 30 + turns["hour"], R["hour"] - 3, 18)
    for i in range(7):
        color = DAY_RED[0] if i == 0 else DAY_BLUE[0] if i == 6 else INK
        label(DOW_LETTERS[i], i * SEG + turns["dow"], DOW_LETTER_R, 17, color)
    d = ImageDraw.Draw(img)
    for r in dial_edges():
        ring(r, 0.7, INK)
    cx, cy = MOON
    d.pieslice([(cx - MOON_R) * s, (cy - MOON_R) * s, (cx + MOON_R) * s, (cy + MOON_R) * s], 180, 360,
               fill=rgba(NIGHT))
    m = MOON_ORBIT
    d.ellipse([(cx - MOON_SIZE) * s, (cy - m - MOON_SIZE) * s, (cx + MOON_SIZE) * s, (cy - m + MOON_SIZE) * s],
              fill=rgba(MOON_GOLD))
    for hx in (cx - m, cx + m):
        d.ellipse([(hx - HUMP_R) * s, (cy - HUMP_R) * s, (hx + HUMP_R) * s, (cy + HUMP_R) * s], fill=rgba(OPAL))
    d.rectangle([(cx - MOON_R - 4) * s, cy * s, (cx + MOON_R + 4) * s, (cy + MOON_R) * s], fill=rgba(OPAL))
    d.arc([(cx - MOON_R) * s, (cy - MOON_R) * s, (cx + MOON_R) * s, (cy + MOON_R) * s], 180, 360,
          fill=rgba(GOLD), width=3)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    g = GAUGE_R
    ImageDraw.Draw(layer).arc([(cx - g) * s, (cy - g) * s, (cx + g) * s, (cy + g) * s], -160, -20,
                              fill=rgba("FFD2C6AB"), width=3 * s)
    img.alpha_composite(layer)
    d = ImageDraw.Draw(img)
    d.text((C * s, 150 * s), "RINGS", font=font(17), fill=rgba(INK), anchor="mm")
    d.text((C * s, 285 * s), "OCT 15", font=font(14), fill=rgba(MUTED), anchor="mm")
    x, y0, y1, w = C - 14, 3.0, C - CENTER_R + 1, 28
    d.rounded_rectangle([x * s, y0 * s, (x + w) * s, y1 * s], radius=7, outline=rgba(GOLD), width=3)
    d.line([(C * s, (y0 + 3) * s), (C * s, (y1 - 3) * s)], fill=rgba(HAIR), width=1)
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).ellipse([0, 0, k - 1, k - 1], fill=255)
    out = Image.new("RGB", img.size, (0, 0, 0))
    out.paste(img, mask=mask)
    out.resize((SIZE, SIZE), Image.LANCZOS).save(RES / "drawable-nodpi" / "preview.png", optimize=True)


def main():
    for sub in ("raw", "drawable-nodpi"):
        (RES / sub).mkdir(parents=True, exist_ok=True)
    (RES / "raw" / "watchface.xml").write_text(watchface_xml(), encoding="utf-8")
    icons()
    mark_images()
    preview_png()


if __name__ == "__main__":
    main()
