"""Server-side inline SVG charts (no JS, no CDN, theme-aware via CSS classes)."""
import math
from markupsafe import Markup, escape
W, H = 360, 200
def _t(x, y, s, a="start"): return f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{a}" class="tx">{escape(s)}</text>'
def _empty(msg="No data yet"): return Markup(f'<p class="muted">{escape(msg)}</p>')

def bars(items):
    if not items or not any(v for _, v in items): return _empty()
    mx, n = max(abs(v) for _, v in items), len(items); bw = (W - 40) / n
    o = [f'<svg viewBox="0 0 {W} {H}" class="chart" role="img"><line x1="20" y1="{H-30}" x2="{W-20}" y2="{H-30}" class="ax"/>']
    for i, (l, v) in enumerate(items):
        h = max((H - 75) * abs(v) / mx, 1); x = 20 + i * bw + bw * .2; y = H - 30 - h
        o.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw*.6:.1f}" height="{h:.1f}" rx="6" class="{"neg" if v < 0 else "b%d" % (i % 4)}"/>')
        o += [_t(x + bw * .3, y - 6, f"{v:,.0f}", "middle"), _t(x + bw * .3, H - 12, l, "middle")]
    return Markup("".join(o) + "</svg>")

def donut(parts):
    tot = sum(v for _, v in parts)
    if tot <= 0: return _empty()
    C, off = 2 * math.pi * 60, 0
    o = [f'<svg viewBox="0 0 {W} {H}" class="chart" role="img"><g transform="rotate(-90 100 100)">']
    for i, (_, v) in enumerate(parts):
        d = C * v / tot; o.append(f'<circle cx="100" cy="100" r="60" fill="none" stroke-width="28" class="s{i%4}" stroke-dasharray="{d:.1f} {C-d:.1f}" stroke-dashoffset="{-off:.1f}"/>'); off += d
    o.append("</g>")
    for i, (l, v) in enumerate(parts): o += [f'<rect x="215" y="{70+i*28}" width="12" height="12" rx="3" class="b{i%4}"/>', _t(235, 81 + i * 28, f"{l} {v/tot:.0%}")]
    return Markup("".join(o) + "</svg>")

def line(pts):
    if len(pts) < 2: return _empty("Appears after two days of activity")
    vs = [v for _, v in pts]; lo, hi = min(vs), max(vs); sp = (hi - lo) or 1
    xy = [(30 + (W - 60) * i / (len(pts) - 1), H - 40 - (H - 85) * (v - lo) / sp) for i, (_, v) in enumerate(pts)]
    p = " ".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    return Markup(f'<svg viewBox="0 0 {W} {H}" class="chart" role="img"><polygon points="30,{H-40} {p} {xy[-1][0]:.1f},{H-40}" class="ar"/><polyline points="{p}" class="ln"/>'
                  f'{_t(30, H-18, pts[0][0])}{_t(W-30, H-18, pts[-1][0], "end")}{_t(W-30, xy[-1][1]-8, f"{vs[-1]:,.0f}", "end")}</svg>')
