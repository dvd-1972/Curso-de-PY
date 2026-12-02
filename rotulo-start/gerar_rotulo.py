"""Gera o rótulo frontal do adjuvante START (frasco 1 L): bico leque com o jato
em cinco faixas, marca Druppel em negativo sobre a faixa azul-noite.

Uso:  python gerar_rotulo.py
Saídas em ./saida: rotulo-start-<volume>.svg, .png (300 dpi) e .pdf.
Versões anteriores (setas, aviões etc.) ficam no histórico do git.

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


# ---------- leque do bico ----------
def leque_e_bico():
    """Bico de pulverização tipo leque no alto à direita; o jato abre em cinco
    faixas que descem até a faixa inferior do rótulo."""
    OX, OY = 1790, 975                 # orifício do bico
    ESC_BICO = 0.6                     # tamanho do bico e porta-bico
    # divisas das faixas (graus; 180 = horizontal para a esquerda, 90 = para baixo).
    # 151: a faixa azul-noite cobre a marca Druppel inteira;
    # 108/82: o Azul Céu cobre o "1 L" inteiro.
    DIVISAS = [None, 168, 151, 128, 108, 82]
    # borda de cima: deixa entre o leque e o topo do painel (y=760, na borda
    # esquerda) a mesma folga cinza que sobra embaixo à direita, entre a borda
    # direita do leque e a lateral do rótulo (na faixa inferior, y=2294).
    folga = W - (OX + (2294 - OY) / math.tan(math.radians(DIVISAS[-1])))
    DIVISAS[0] = 180 + math.degrees(math.atan((OY - (760 + folga)) / OX))
    EIXO = (DIVISAS[0] + DIVISAS[-1]) / 2   # direção do jato
    R = 2600                           # alcance (sai do painel)
    cores = [AZUL_CEU, AZUL_CALDA, AZUL_NOITE, AZUL_CALDA, AZUL_CEU]
    out = []
    for i, cor in enumerate(cores):
        a0, a1 = DIVISAS[i], DIVISAS[i + 1]
        pts = [(OX, OY)]
        for k in range(21):
            g = math.radians(a0 + (a1 - a0) * k / 20)
            pts.append((OX + math.cos(g) * R, OY + math.sin(g) * R))
        pts.append((OX, OY))
        d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z"
        out.append(f'<path d="{d}" fill="{cor}" stroke="{cor}" stroke-width="1.5"/>')
    # bico no referencial do jato (x = direção do jato, 0 = orifício)
    tubo = '<rect x="-1100" y="-72" width="700" height="144"/>'
    porca = '<path d="M-440,-125 L-270,-125 L-270,125 L-440,125 Z"/>'
    capa = ('<path d="M-280,-150 L-110,-150 Q-55,-150 -55,-95 L-55,95 Q-55,150 -110,150 '
            'L-280,150 Z"/>')
    ponta = '<path d="M-80,-78 L-18,-78 Q0,-78 0,-60 L0,60 Q0,78 -18,78 L-80,78 Z"/>'
    out.append(
        f'<g transform="translate({OX} {OY}) rotate({EIXO}) scale({ESC_BICO})" stroke-linejoin="round">'
        f'<g stroke="{GELO}" stroke-width="16" fill="{GELO}">{tubo}{porca}{capa}{ponta}</g>'
        f'<g fill="{AZUL_NOITE}">{tubo}{porca}{capa}</g>'
        f'<path d="M-400,-125 L-400,125 M-320,-125 L-320,125" stroke="{AZUL_CALDA}" stroke-width="8"/>'
        f'<path d="M-250,-118 L-130,-118" stroke="{AZUL_CALDA}" stroke-width="10" stroke-linecap="round"/>'
        f'<g fill="{AZUL_CALDA}">{ponta}</g>'
        f'<path d="M-2,-46 L-2,46" stroke="{AZUL_NOITE}" stroke-width="10" stroke-linecap="round"/>'
        f'</g>')
    return "\n    ".join(out)


def montar():
    f_bold = carregar_fonte(800)
    f_semi = carregar_fonte(600)

    logo_start, _ = logo("start-principal-cor.svg", 250, 173, 1500)
    # a faixa azul-noite passa por baixo da marca: usa o negativo do manual Druppel
    logo_druppel, _ = logo("druppel-horizontal-negativo.svg", 40, 1956, 820)

    # converte a altura do número em mm para altura de maiúscula em unidades
    gs, cm = f_bold.getGlyphSet(), f_bold.getBestCmap()
    bp = BoundsPen(gs)
    gs[cm[ord(VOLUME[0])]].draw(bp)
    alt_num = bp.bounds[3] - bp.bounds[1]
    cap_vol = ALTURA_VOLUME_MM / MM * f_bold["OS/2"].sCapHeight / alt_num
    vol, _ = texto_em_curva(f_bold, VOLUME, 1900, 2180, cap_vol, AZUL_NOITE, "end")
    cont, _ = texto_em_curva(f_semi, "CONTEÚDO", 1900, 2070, 34, AZUL_NOITE, "end", espac=0.25)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{LARGURA_MM}mm" height="{ALTURA_MM}mm" viewBox="0 0 {W} {H}">
  <title>Rótulo START Adjuvante Multitarefas {VOLUME}</title>
  <defs>
    <clipPath id="painel"><rect x="0" y="760" width="{W}" height="1534"/></clipPath>
  </defs>

  <!-- fundo: branco em cima, painel Gelo de y=760 até a faixa inferior -->
  <rect width="{W}" height="{H}" fill="#FFFFFF"/>
  <rect x="0" y="760" width="{W}" height="1534" fill="{GELO}"/>

  <!-- faixa superior: Azul Noite + filete Azul Calda -->
  <rect x="0" y="0" width="{W}" height="55" fill="{AZUL_NOITE}"/>
  <rect x="0" y="80" width="{W}" height="26" fill="{AZUL_CALDA}"/>

  <!-- assinatura START com descritor (arquivo original, já inclui a área de proteção H/2) -->
  {logo_start}

  <!-- leque do bico em cinco faixas -->
  <g clip-path="url(#painel)">
    {leque_e_bico()}
  </g>

  <!-- empresa (negativo) e conteúdo -->
  {logo_druppel}
  {cont}
  {vol}

  <!-- faixa inferior -->
  <rect x="0" y="2294" width="{W}" height="26" fill="{AZUL_CALDA}"/>
  <rect x="0" y="2345" width="{W}" height="55" fill="{AZUL_NOITE}"/>
</svg>
'''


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
    print("Gerado:", destino.with_suffix(".*"))
