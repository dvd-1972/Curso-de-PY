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


# ---------- leque de setas (80°, mesmo ângulo do bico leque) ----------
def setas():
    ox, oy = W / 2, 2260           # origem comum, escondida atrás do rodapé
    angulos = [-40, -20, 0, 20, 40]
    comprimentos = [960, 1220, 1400, 1220, 960]
    esp = 64                        # espessura da haste
    cab_l, cab_h = 150, 150         # cabeça da seta
    out = []
    for a, L in zip(angulos, comprimentos):
        r = math.radians(a)
        ux, uy = math.sin(r), -math.cos(r)       # direção
        px, py = -uy, ux                         # perpendicular
        tx, ty = ox + ux * L, oy + uy * L        # ponta
        bx, by = tx - ux * cab_h, ty - uy * cab_h  # base da cabeça
        h = esp / 2
        c = cab_l / 2
        pts = [
            (ox + px * h, oy + py * h),
            (bx + px * h, by + py * h),
            (bx + px * c, by + py * c),
            (tx, ty),
            (bx - px * c, by - py * c),
            (bx - px * h, by - py * h),
            (ox - px * h, oy - py * h),
        ]
        d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z"
        out.append(f'<path d="{d}" fill="url(#gradSeta)"/>')
    return "\n    ".join(out)


def montar():
    f_bold = carregar_fonte(800)
    f_semi = carregar_fonte(600)

    logo_start, alt_start = logo("start-principal-cor.svg", 250, 210, 1500)
    logo_druppel, alt_dr = logo("druppel-horizontal-cor.svg", 40, 1915, 880)

    # converte a altura do número em mm para altura de maiúscula em unidades
    gs, cm = f_bold.getGlyphSet(), f_bold.getBestCmap()
    bp = BoundsPen(gs)
    gs[cm[ord(VOLUME[0])]].draw(bp)
    alt_num = bp.bounds[3] - bp.bounds[1]
    cap_vol = ALTURA_VOLUME_MM / MM * f_bold["OS/2"].sCapHeight / alt_num
    vol, _ = texto_em_curva(f_bold, VOLUME, 1900, 2150, cap_vol, AZUL_NOITE, "end")
    cont, _ = texto_em_curva(f_semi, "CONTEÚDO", 1900, 2040, 34, AZUL_NOITE, "end", espac=0.25)

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{LARGURA_MM}mm" height="{ALTURA_MM}mm" viewBox="0 0 {W} {H}">
  <title>Rótulo START Adjuvante Multitarefas {VOLUME}</title>
  <defs>
    <linearGradient id="gradSeta" x1="0" y1="1" x2="0" y2="0" gradientUnits="objectBoundingBox">
      <stop offset="0" stop-color="{AZUL_CEU}" stop-opacity="0"/>
      <stop offset="0.35" stop-color="{AZUL_CEU}"/>
      <stop offset="1" stop-color="{AZUL_CALDA}"/>
    </linearGradient>
    <clipPath id="areaSetas"><rect x="0" y="760" width="{W}" height="1110"/></clipPath>
  </defs>

  <!-- fundo -->
  <rect width="{W}" height="{H}" fill="#FFFFFF"/>
  <path d="M0,760 H{W} V1870 H0 Z" fill="{GELO}"/>

  <!-- faixa superior: Azul Noite + filete Azul Calda (retas; substitui azul/verde do Start-up) -->
  <rect x="0" y="0" width="{W}" height="115" fill="{AZUL_NOITE}"/>
  <rect x="0" y="140" width="{W}" height="26" fill="{AZUL_CALDA}"/>

  <!-- assinatura START com descritor (arquivo original, já inclui a área de proteção H/2) -->
  {logo_start}

  <!-- leque de setas a 80° -->
  <g clip-path="url(#areaSetas)">
    {setas()}
  </g>
  <path d="M0,1870 H{W}" stroke="{AZUL_CALDA}" stroke-width="6"/>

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
