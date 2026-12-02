"""Gera o rótulo frontal do adjuvante START (frasco 1 L).

Uso:  python gerar_rotulo.py
Saídas em ./saida: rotulo-start-<volume>.svg, .png (300 dpi) e .pdf.

Todos os textos são convertidos em curvas, então o SVG/PDF abre igual em
qualquer máquina, sem precisar das fontes instaladas.
"""
import math
import re
import subprocess
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

BASE = Path(__file__).parent
LOGOS = BASE / "logos"
SAIDA = BASE / "saida"
FONTE = BASE / "fontes" / "archivo-latin-wdth-normal.woff2"

# ---- PARÂMETROS DO RÓTULO ----
VOLUME = "1 L"
ALTURA_VOLUME_MM = 4               # altura real do número (ex.: o "1")
LARGURA_MM, ALTURA_MM = 100, 120   # área útil da frente do frasco

# Grade de desenho fixa (2000 x 2400); o SVG é escalado para LARGURA_MM.
# Mantenha a proporção 5:6 ou ajuste o layout.
W, H = 2000, 2400
MM = LARGURA_MM / W                 # mm por unidade

# Paleta da prancha START (STR-ID-001) e Druppel (DRP-ID-001)
AZUL_NOITE = "#0B2C5A"
AZUL_CALDA = "#2E9BDB"
AZUL_CEU = "#9ED6F3"
GELO = "#EEF5FB"


# ---------- texto em curvas (Archivo Expanded) ----------
def carregar_fonte(peso):
    f = TTFont(FONTE)
    return instantiateVariableFont(f, {"wdth": 125, "wght": peso})


def texto_em_curva(fonte, texto, x, y_base, altura_caixa, cor, ancora="start", espac=0.0):
    """Converte texto em <path>. altura_caixa = altura das maiúsculas em unidades."""
    gs = fonte.getGlyphSet()
    cmap = fonte.getBestCmap()
    cap = fonte["OS/2"].sCapHeight
    esc = altura_caixa / cap
    nomes = [cmap[ord(c)] for c in texto]
    larguras = [gs[n].width for n in nomes]
    total = (sum(larguras) + espac * cap * (len(nomes) - 1)) * esc
    if ancora == "middle":
        x -= total / 2
    elif ancora == "end":
        x -= total
    partes = []
    cx = x
    for n, lw in zip(nomes, larguras):
        pen = SVGPathPen(gs)
        gs[n].draw(TransformPen(pen, (esc, 0, 0, -esc, cx, y_base)))
        d = pen.getCommands()
        if d:
            partes.append(d)
        cx += (lw + espac * cap) * esc
    return f'<path fill="{cor}" d="{" ".join(partes)}"/>', total


# ---------- logos (SVG originais do Drive, embutidos) ----------
def logo(arquivo, x, y, largura):
    src = (LOGOS / arquivo).read_text()
    vb = re.search(r'viewBox="([^"]+)"', src).group(1)
    vw, vh = map(float, vb.split()[2:])
    alt = largura * vh / vw
    corpo = re.sub(r"^<svg[^>]*>|</svg>\s*$", "", src.strip())
    return (f'<svg x="{x:.1f}" y="{y:.1f}" width="{largura:.1f}" height="{alt:.1f}" '
            f'viewBox="{vb}">{corpo}</svg>'), alt


# ---------- setas ascendentes (abrem embaixo, curvam e sobem paralelas) ----------
def _cubica(p0, p1, p2, p3, t):
    u = 1 - t
    pt = tuple(u**3*a + 3*u*u*t*b + 3*u*t*t*c + t**3*d for a, b, c, d in zip(p0, p1, p2, p3))
    dv = tuple(3*u*u*(b-a) + 6*u*t*(c-b) + 3*t*t*(d-c) for a, b, c, d in zip(p0, p1, p2, p3))
    return pt, dv


def _seta(xb, wb, xt, wt, y_curva, y_ponta, cor, y0=1900, n=80, prolongar=700):
    """xb/wb: posição e largura na base; xt/wt: no trecho vertical.
    A base é prolongada em linha reta (na direção em que a seta já vem) por
    `prolongar` unidades, para sempre sair pela borda do painel."""
    cab_l, cab_h = wt * 2.1, wt * 1.25
    p0, p3 = (xb, y0), (xt, y_curva)
    p1 = (xb + (xt - xb) * 0.45, y0 - (y0 - y_curva) * 0.30)
    p2 = (xt, y_curva + (y0 - y_curva) * 0.55)
    esq, dir_ = [], []
    for i in range(n + 1):
        t = i / n
        (x, y), (dx, dy) = _cubica(p0, p1, p2, p3, t)
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L, dx / L
        k = t * t * (3 - 2 * t)
        h = (wb + (wt - wb) * k) / 2
        esq.append((x - nx * h, y - ny * h))
        dir_.append((x + nx * h, y + ny * h))
    if esq[-1][0] > dir_[-1][0]:
        esq, dir_ = dir_, esq
    # prolongamento reto da base
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy) or 1
    ex, ey = -dx / L * prolongar, -dy / L * prolongar
    esq.insert(0, (esq[0][0] + ex, esq[0][1] + ey))
    dir_.insert(0, (dir_[0][0] + ex, dir_[0][1] + ey))
    yb = y_ponta + cab_h
    pts = esq + [(xt - wt / 2, yb), (xt - cab_l / 2, yb), (xt, y_ponta),
                 (xt + cab_l / 2, yb), (xt + wt / 2, yb)] + dir_[::-1]
    d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z"
    return f'<path d="{d}" fill="{cor}"/>'


def setas():
    """Cinco faixas em perspectiva: a base abre FATOR_X vezes o espaçamento do
    topo e alarga FATOR_W vezes."""
    FATOR_X, FATOR_W, Y_CURVA = 4.6, 2.6, 1470
    # (deslocamento do eixo no topo, largura no topo, ponta, cor)
    conf = [
        (-300, 74, 1180, AZUL_CEU),
        (-150, 84, 1000, AZUL_CALDA),
        (0, 96, 860, AZUL_NOITE),
        (150, 84, 1120, AZUL_CALDA),
        (300, 74, 1280, AZUL_CEU),
    ]
    ordem = [0, 4, 1, 3, 2]          # externas atrás, central na frente
    out = []
    for i in ordem:
        off, wt, ponta, cor = conf[i]
        out.append(_seta(W / 2 + off * FATOR_X, wt * FATOR_W, W / 2 + off, wt,
                         Y_CURVA, ponta, cor))
    return "\n    ".join(out)


def montar():
    f_bold = carregar_fonte(800)
    f_semi = carregar_fonte(600)

    logo_start, alt_start = logo("start-principal-cor.svg", 250, 210, 1500)
    logo_druppel, alt_dr = logo("druppel-horizontal-cor.svg", 40, 1926, 820)

    # converte a altura do número em mm para altura de maiúscula em unidades
    gs, cm = f_bold.getGlyphSet(), f_bold.getBestCmap()
    bp = BoundsPen(gs)
    gs[cm[ord(VOLUME[0])]].draw(bp)
    alt_num = bp.bounds[3] - bp.bounds[1]
    cap_vol = ALTURA_VOLUME_MM / MM * f_bold["OS/2"].sCapHeight / alt_num
    vol, _ = texto_em_curva(f_bold, VOLUME, 1900, 2150, cap_vol, AZUL_NOITE, "end")
    cont, _ = texto_em_curva(f_semi, "CONTEÚDO", 1900, 2040, 34, AZUL_NOITE, "end", espac=0.25)

    Y_NEVOA_INI, Y_NEVOA_FIM = 1640, 1900
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{LARGURA_MM}mm" height="{ALTURA_MM}mm" viewBox="0 0 {W} {H}">
  <title>Rótulo START Adjuvante Multitarefas {VOLUME}</title>
  <defs>
    <clipPath id="areaSetas"><rect x="0" y="760" width="{W}" height="1474"/></clipPath>
    <!-- esmaece a base das setas no fundo Gelo -->
    <linearGradient id="nevoa" x1="0" y1="{Y_NEVOA_INI}" x2="0" y2="{Y_NEVOA_FIM}" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="{GELO}" stop-opacity="0"/>
      <stop offset="1" stop-color="{GELO}" stop-opacity="1"/>
    </linearGradient>
  </defs>

  <!-- fundo -->
  <rect width="{W}" height="{H}" fill="#FFFFFF"/>
  <path d="M0,760 H{W} V2234 H0 Z" fill="{GELO}"/>

  <!-- faixa superior: Azul Noite + filete Azul Calda (retas; substitui azul/verde do Start-up) -->
  <rect x="0" y="0" width="{W}" height="115" fill="{AZUL_NOITE}"/>
  <rect x="0" y="140" width="{W}" height="26" fill="{AZUL_CALDA}"/>

  <!-- assinatura START com descritor (arquivo original, já inclui a área de proteção H/2) -->
  {logo_start}

  <!-- setas ascendentes -->
  <g clip-path="url(#areaSetas)">
    {setas()}
  </g>
  <rect x="0" y="{Y_NEVOA_INI}" width="{W}" height="{2234 - Y_NEVOA_INI}" fill="url(#nevoa)"/>

  <!-- empresa -->
  {logo_druppel}

  <!-- conteúdo -->
  {cont}
  {vol}

  <!-- rodapé -->
  <rect x="0" y="2234" width="{W}" height="26" fill="{AZUL_CALDA}"/>
  <rect x="0" y="2285" width="{W}" height="115" fill="{AZUL_NOITE}"/>
</svg>
'''
    return svg


def exportar(svg_path):
    """PNG 300 dpi e PDF vetorial via Chromium (Playwright)."""
    px_w, px_h = round(LARGURA_MM / 25.4 * 96), round(ALTURA_MM / 25.4 * 96)
    script = f"""
const {{ chromium }} = require('playwright');
(async () => {{
  const b = await chromium.launch();
  const p = await b.newPage({{ viewport: {{ width: {px_w}, height: {px_h} }}, deviceScaleFactor: 3.125 }});
  await p.goto('file://{svg_path}');
  await p.screenshot({{ path: '{svg_path.with_suffix(".png")}', clip: {{x:0,y:0,width:{px_w},height:{px_h}}} }});
  await p.pdf({{ path: '{svg_path.with_suffix(".pdf")}', width: '{LARGURA_MM}mm', height: '{ALTURA_MM}mm', printBackground: true, pageRanges: '1' }});
  await b.close();
}})();
"""
    subprocess.run(["node", "-e", script], check=True)


if __name__ == "__main__":
    SAIDA.mkdir(exist_ok=True)
    destino = (SAIDA / f"rotulo-start-{VOLUME.replace(' ', '')}.svg").resolve()
    destino.write_text(montar(), encoding="utf-8")
    exportar(destino)
    print("Gerado:", destino, destino.with_suffix(".png"), destino.with_suffix(".pdf"))
