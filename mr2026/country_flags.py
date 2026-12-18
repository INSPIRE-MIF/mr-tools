"""
Country names and flags used by generate_dashboard.py.

COUNTRIES maps every code of countries_config.csv to the full name shown in
the dashboard and to the key of its flag. Several catalogues can share the
same flag (the four Belgian ones use the flag of Belgium, Eurostat uses the
flag of the European Union).

The flags are square SVGs (viewBox 0 0 512 512), the same format as the flag
of the template, so they are displayed with exactly the same size: the size
on the page is set by the CSS class of the <img> (country-icon-md, 20x20 px),
not by the SVG.

Flags made only of stripes and crosses are drawn with their official
proportions (cropped to a square). Coats of arms and emblems (Croatia,
Cyprus, Liechtenstein, Malta, Moldova, Portugal, Slovakia, Slovenia, Spain)
are drawn in a simplified form, which is enough at 20x20 px.

A flag can be replaced with an exact one by saving the SVG as
flags/<key>.svg (for example flags/es.svg): generate_dashboard.py uses that
file instead of the built-in drawing. Square SVGs such as the "1x1" files of
the flag-icons project (https://github.com/lipis/flag-icons, MIT licence)
can be used as they are.
"""

import math


# ============================================================
# COUNTRIES
# ============================================================

# Code of countries_config.csv -> (full name, flag key)
COUNTRIES = {
    "AT": ("Austria", "at"),
    "BE-GEO": ("Belgium (federal)", "be"),
    "BE-GEOBRU": ("Belgium (Brussels-Capital Region)", "be"),
    "BE-VLAANDEREN": ("Belgium (Flanders)", "be"),
    "BE-WALLONIE": ("Belgium (Wallonia)", "be"),
    "BG": ("Bulgaria", "bg"),
    "CH": ("Switzerland", "ch"),
    "CY": ("Cyprus", "cy"),
    "CZ": ("Czechia", "cz"),
    "DE": ("Germany", "de"),
    "DK": ("Denmark", "dk"),
    "EE": ("Estonia", "ee"),
    "EL": ("Greece", "gr"),
    "ES": ("Spain", "es"),
    "EUROSTAT": ("Eurostat", "eu"),
    "FI": ("Finland", "fi"),
    "FR": ("France", "fr"),
    "HR": ("Croatia", "hr"),
    "HU": ("Hungary", "hu"),
    "IE": ("Ireland", "ie"),
    "IS": ("Iceland", "is"),
    "IT": ("Italy", "it"),
    "LI": ("Liechtenstein", "li"),
    "LT": ("Lithuania", "lt"),
    "LU": ("Luxembourg", "lu"),
    "LV": ("Latvia", "lv"),
    "MD": ("Moldova", "md"),
    "MT": ("Malta", "mt"),
    "NL": ("Netherlands", "nl"),
    "NO": ("Norway", "no"),
    "PL": ("Poland", "pl"),
    "PT": ("Portugal", "pt"),
    "RO": ("Romania", "ro"),
    "SE": ("Sweden", "se"),
    "SI": ("Slovenia", "si"),
    "SK": ("Slovakia", "sk"),
}


# ============================================================
# DRAWING HELPERS
# ============================================================

SIZE = 512


def _svg(body):

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" height="512" width="512" '
        f'viewBox="0 0 512 512">{body}</svg>'
    )


def _rect(x, y, width, height, fill):

    return (
        f'<rect x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}" '
        f'fill="{fill}"/>'
    )


def _stripes(colors, weights=None, vertical=False):
    """Horizontal (or vertical) stripes; weights are relative sizes."""

    weights = weights or [1] * len(colors)

    total = sum(weights)

    body = []
    position = 0.0

    for color, weight in zip(colors, weights):

        size = SIZE * weight / total

        if vertical:
            body.append(_rect(position, 0, size, SIZE, color))
        else:
            body.append(_rect(0, position, SIZE, size, color))

        position += size

    return "".join(body)


def _cross(background, cross, x, y, width, inner=None, inner_width=0):
    """
    Cross flag (Nordic or Swiss style). The vertical arm starts at x, the
    horizontal arm at y; both are width wide. An optional inner cross of
    inner_width is centred on the outer one.
    """

    body = _rect(0, 0, SIZE, SIZE, background)
    body += _rect(x, 0, width, SIZE, cross) + _rect(0, y, SIZE, width, cross)

    if inner:

        offset = (width - inner_width) / 2

        body += _rect(x + offset, 0, inner_width, SIZE, inner)
        body += _rect(0, y + offset, SIZE, inner_width, inner)

    return body


def _star(cx, cy, radius, fill):
    """Five-pointed star centred on (cx, cy)."""

    points = []

    for index in range(10):

        angle = math.radians(-90 + index * 36)

        r = radius if index % 2 == 0 else radius * 0.382

        points.append(f"{cx + r * math.cos(angle):.2f},{cy + r * math.sin(angle):.2f}")

    return f'<polygon fill="{fill}" points="{" ".join(points)}"/>'


# ============================================================
# FLAGS
# ============================================================

def _flag_eu():

    body = _rect(0, 0, SIZE, SIZE, "#003399")

    for index in range(12):

        angle = math.radians(index * 30)

        body += _star(
            256 + 170 * math.sin(angle),
            256 - 170 * math.cos(angle),
            28,
            "#ffcc00",
        )

    return body


def _flag_gr():

    stripe = SIZE / 9

    body = _stripes(["#0d5eaf", "#ffffff"] * 4 + ["#0d5eaf"])

    canton = stripe * 5

    body += _rect(0, 0, canton, canton, "#0d5eaf")
    body += _rect(stripe * 2, 0, stripe, canton, "#ffffff")
    body += _rect(0, stripe * 2, canton, stripe, "#ffffff")

    return body


def _flag_hr():

    body = _stripes(["#ff0000", "#ffffff", "#171796"])

    # Simplified chequy shield (5 x 5 red and white squares).
    square = 26
    left = 256 - square * 2.5
    top = 150

    for row in range(5):
        for column in range(5):
            color = "#ff0000" if (row + column) % 2 == 0 else "#ffffff"
            body += _rect(left + column * square, top + row * square, square, square, color)

    body += (
        f'<rect x="{left:g}" y="{top}" width="{square * 5}" height="{square * 5}" '
        'fill="none" stroke="#ff0000" stroke-width="4"/>'
    )

    return body


def _flag_es():

    body = _stripes(["#aa151b", "#f1bf00", "#aa151b"], [1, 2, 1])

    # Simplified coat of arms.
    body += '<path fill="#aa151b" stroke="#c8b100" stroke-width="8" d="M115 205h80v65a40 40 0 0 1-80 0z"/>'
    body += '<rect x="120" y="180" width="70" height="18" fill="#c8b100"/>'

    return body


def _flag_cy():

    body = _rect(0, 0, SIZE, SIZE, "#ffffff")

    # Simplified island and olive branches.
    body += (
        '<path fill="#d47600" d="M110 235 L185 205 L255 200 L330 172 '
        'L420 128 L392 178 L330 222 L262 250 L190 262 L132 262 Z"/>'
    )
    body += (
        '<path fill="none" stroke="#4e5b31" stroke-width="16" '
        'stroke-linecap="round" d="M170 320 Q256 380 342 320"/>'
    )

    return body


def _flag_li():

    body = _stripes(["#002b7f", "#ce1126"])

    # Simplified crown.
    body += (
        '<path fill="#ffd83d" d="M70 170 H190 L202 105 L165 135 L130 85 '
        'L95 135 L58 105 Z"/>'
    )

    return body


def _flag_md():

    body = _stripes(["#0046ae", "#ffd200", "#cc092f"], vertical=True)

    # Simplified eagle and shield.
    body += '<path fill="#b07e3b" d="M256 150 L300 190 L300 300 L256 350 L212 300 L212 190 Z"/>'
    body += '<path fill="#cc092f" d="M228 225h56v40a28 28 0 0 1-56 0z"/>'
    body += '<rect x="228" y="225" width="56" height="24" fill="#0046ae"/>'

    return body


def _flag_mt():

    body = _stripes(["#ffffff", "#cf142b"], vertical=True)

    # Simplified George Cross.
    body += '<path fill="#9fa1a3" stroke="#cf142b" stroke-width="5" d="M70 40h40v30h30v40h-30v30h-40v-30h-30v-40h30z"/>'

    return body


def _flag_pt():

    body = _stripes(["#006600", "#ff0000"], [2, 3], vertical=True)

    # Simplified armillary sphere and shield.
    body += '<circle cx="204.8" cy="256" r="82" fill="none" stroke="#ffe000" stroke-width="18"/>'
    body += '<path fill="#ff0000" d="M162 200h86v70a43 43 0 0 1-86 0z"/>'
    body += '<path fill="#ffffff" d="M182 218h46v48a23 23 0 0 1-46 0z"/>'

    return body


def _flag_si():

    body = _stripes(["#ffffff", "#005ce5", "#ed1c24"])

    # Simplified coat of arms (shield with Triglav).
    body += '<path fill="#005ce5" stroke="#ed1c24" stroke-width="7" d="M115 110h85v85a42.5 42.5 0 0 1-85 0z"/>'
    body += '<path fill="#ffffff" d="M125 205 L145 165 L157 185 L170 150 L190 205 Z"/>'

    return body


def _flag_sk():

    body = _stripes(["#ffffff", "#0b4ea2", "#ee1c25"])

    # Simplified coat of arms: red shield, white double cross, blue hills.
    body += '<path fill="#ee1c25" stroke="#ffffff" stroke-width="8" d="M110 135h150v120a75 75 0 0 1-150 0z"/>'
    body += '<rect x="176" y="160" width="18" height="140" fill="#ffffff"/>'
    body += '<rect x="150" y="185" width="70" height="16" fill="#ffffff"/>'
    body += '<rect x="140" y="220" width="90" height="16" fill="#ffffff"/>'
    body += '<path fill="#0b4ea2" d="M128 292 Q155 262 185 285 Q215 262 242 292 L230 312 Q185 345 140 312 Z"/>'

    return body


FLAGS = {
    "at": lambda: _stripes(["#ed2939", "#ffffff", "#ed2939"]),
    "be": lambda: _stripes(["#000000", "#fdda24", "#ef3340"], vertical=True),
    "bg": lambda: _stripes(["#ffffff", "#00966e", "#d62612"]),
    "ch": lambda: (
        _rect(0, 0, SIZE, SIZE, "#d52b1e")
        + _rect(208, 96, 96, 320, "#ffffff")
        + _rect(96, 208, 320, 96, "#ffffff")
    ),
    "cy": _flag_cy,
    "cz": lambda: (
        _stripes(["#ffffff", "#d7141a"])
        + '<path fill="#11457e" d="M0 0 L256 256 L0 512 Z"/>'
    ),
    "de": lambda: _stripes(["#000000", "#dd0000", "#ffce00"]),
    "dk": lambda: _cross("#c8102e", "#ffffff", 146, 219.4, 73.2),
    "ee": lambda: _stripes(["#0072ce", "#000000", "#ffffff"]),
    "es": _flag_es,
    "eu": _flag_eu,
    "fi": lambda: _cross("#ffffff", "#002f6c", 140, 186.2, 139.6),
    "fr": lambda: _stripes(["#002654", "#ffffff", "#ce1126"], vertical=True),
    "gr": _flag_gr,
    "hr": _flag_hr,
    "hu": lambda: _stripes(["#ce2939", "#ffffff", "#477050"]),
    "ie": lambda: _stripes(["#169b62", "#ffffff", "#ff883e"], vertical=True),
    "is": lambda: _cross("#02529c", "#ffffff", 143, 199.1, 113.8, "#dc1e35", 56.9),
    "it": lambda: _stripes(["#009246", "#ffffff", "#ce2b37"], vertical=True),
    "li": _flag_li,
    "lt": lambda: _stripes(["#fdb913", "#006a44", "#c1272d"]),
    "lu": lambda: _stripes(["#ed2939", "#ffffff", "#00a1de"]),
    "lv": lambda: _stripes(["#9e3039", "#ffffff", "#9e3039"], [2, 1, 2]),
    "md": _flag_md,
    "mt": _flag_mt,
    "nl": lambda: _stripes(["#ae1c28", "#ffffff", "#21468b"]),
    "no": lambda: _cross("#ba0c2f", "#ffffff", 160, 192, 128, "#00205b", 64),
    "pl": lambda: _stripes(["#ffffff", "#dc143c"]),
    "pt": _flag_pt,
    "ro": lambda: _stripes(["#002b7f", "#fcd116", "#ce1126"], vertical=True),
    "se": lambda: _cross("#006aa7", "#fecc00", 160, 204.8, 102.4),
    "si": _flag_si,
    "sk": _flag_sk,
}


# ============================================================
# PUBLIC API
# ============================================================

def country_info(code):
    """Return (full name, flag key) for a code of countries_config.csv."""

    return COUNTRIES.get(code.upper(), (None, None))


def builtin_flag_svg(key):
    """Return the built-in SVG of a flag key, or None if there is none."""

    draw = FLAGS.get(key)

    return _svg(draw()) if draw else None
