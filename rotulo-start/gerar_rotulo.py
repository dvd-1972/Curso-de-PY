"""Gera o rótulo frontal 1 L dos adjuvantes da linha (START, TOTEN, QUILHA): bico leque
com o jato em cinco faixas, marca Druppel em negativo sobre a faixa escura.

Uso:  python gerar_rotulo.py [start|toten|quilha]   (sem argumento: todos)
Saídas em ./saida: rotulo-<produto>-<volume>.svg, .png (300 dpi) e .pdf.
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

# Paleta da prancha START (STR-ID-001)
AZUL_NOITE = "#0B2C5A"
AZUL_CALDA = "#2E9BDB"
AZUL_CEU = "#9ED6F3"
GELO = "#EEF5FB"

# Produtos: mesmo grafismo, paletas diferentes.
#  escuro: palavra, faixas topo/base, faixa central do leque, bico
#  medio:  filetes, destaque da palavra, faixas 2 e 4, ponta do bico
#  claro:  faixas externas do leque (onde fica o "1 L")
#  gelo:   fundo do painel
PRODUTOS = {
    "start": {
        "cores": {"escuro": AZUL_NOITE, "medio": AZUL_CALDA, "claro": AZUL_CEU, "gelo": GELO},
        "logo": "start-principal-cor.svg",          # logo original (Drive)
    },
    "toten": {
        # verdes tirados do rótulo do Ares (Ares-5litros_novo-logo.png)
        "cores": {"escuro": "#014619", "medio": "#00984B", "claro": "#96BC33", "gelo": "#EDF6EF"},
        "assinatura": [("TO", "escuro"), ("T", "medio"), ("EN", "escuro")],
        "descritor": "ADJUVANTE AGRÍCOLA",
        "largura": 1819.714 * 1500 / 2119.714,     # mesma largura da palavra START
    },
    "quilha": {
        # cores do rótulo do Teiken (Teiken-5litros_novo-logo.png): preto e ouro ocre;
        # o ouro claro e o creme são derivados do ocre (45% e 92% de branco)
        "cores": {"escuro": "#111111", "medio": "#C78000", "claro": "#E0B973", "gelo": "#F8F3EA"},
        "assinatura": [("QUILH", "escuro"), ("A", "medio")],
        "descritor": "ADJUVANTE AGRÍCOLA",
        "altura": 208.7,                            # mesma altura de letra do START
    },
}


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


# ---------- assinatura no padrão da prancha START (STR-ID-001) ----------
# Archivo Expanded ExtraBold, espaçamento +10, com kerning (HarfBuzz).
# Descritor em SemiBold, maiúsculas, altura 0,16H, a 0,29H da linha de base,
# largura = 0,80 da palavra, centralizado no eixo.
def _forma_texto(fonte, texto, track_em):
    """Glifos posicionados com kerning. Devolve [(nome, x)], largura da tinta, x inicial da tinta."""
    import io
    import uharfbuzz as hb
    chave = id(fonte)
    if chave not in _HB:
        bio = io.BytesIO()
        fonte.flavor = None
        fonte.save(bio)
        _HB[chave] = hb.Font(hb.Face(bio.getvalue()))
    buf = hb.Buffer()
    buf.add_str(texto)
    buf.guess_segment_properties()
    hb.shape(_HB[chave], buf, {"kern": True})
    gs, ordem, upm = fonte.getGlyphSet(), fonte.getGlyphOrder(), fonte["head"].unitsPerEm
    x, glifos, ini, fim = 0, [], None, None
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        nome = ordem[info.codepoint]
        bp = BoundsPen(gs)
        gs[nome].draw(bp)
        if bp.bounds:
            a, b = x + pos.x_offset + bp.bounds[0], x + pos.x_offset + bp.bounds[2]
            ini = a if ini is None else min(ini, a)
            fim = b if fim is None else max(fim, b)
        glifos.append((nome, x + pos.x_offset))
        x += pos.x_advance + track_em * upm
    return glifos, fim - ini, ini


_HB = {}


def assinatura(partes, descritor, cor_desc, cx, y_topo, largura, desc_cap=None, desc_track=None):
    """Desenha a palavra (partes = [(texto, cor)]) e o descritor, centralizados em cx.
    y_topo: topo das maiúsculas; largura: largura da palavra (tinta).
    desc_cap/desc_track: fixam altura (unidades) e espaçamento (em) do descritor,
    para ele ficar igual em toda a linha de produtos; sem eles, segue a regra
    da prancha (0,16H e largura 0,80 da palavra)."""
    f_b, f_s = carregar_fonte(800), carregar_fonte(600)
    cap_b, cap_s = f_b["OS/2"].sCapHeight, f_s["OS/2"].sCapHeight
    palavra = "".join(t for t, _ in partes)
    glifos, larg_u, ini = _forma_texto(f_b, palavra, 0.010)
    esc = largura / larg_u
    H = cap_b * esc
    x0, base = cx - largura / 2 - ini * esc, y_topo + H
    gs = f_b.getGlyphSet()
    out, k = [], 0
    for texto, cor in partes:
        cmds = []
        for nome, gx in glifos[k:k + len(texto)]:
            pen = SVGPathPen(gs)
            gs[nome].draw(TransformPen(pen, (esc, 0, 0, -esc, x0 + gx * esc, base)))
            cmds.append(pen.getCommands())
        out.append(f'<path fill="{cor}" d="{" ".join(c for c in cmds if c)}"/>')
        k += len(texto)
    # descritor: altura 0,16H; espaçamento ajustado para largura = 0,80 da palavra
    esc_d = (desc_cap or 0.16 * H) / cap_s
    if desc_track is not None:
        tr = desc_track
    else:
        alvo, lo, hi = 0.80 * largura, -0.2, 1.0
        for _ in range(40):
            tr = (lo + hi) / 2
            _, lw, _ = _forma_texto(f_s, descritor, tr)
            lo, hi = (tr, hi) if lw * esc_d < alvo else (lo, tr)
    glifos_d, lw, ini_d = _forma_texto(f_s, descritor, tr)
    xd0, base_d = cx - lw * esc_d / 2 - ini_d * esc_d, base + 0.29 * H + esc_d * cap_s
    gs_s = f_s.getGlyphSet()
    cmds = []
    for nome, gx in glifos_d:
        pen = SVGPathPen(gs_s)
        gs_s[nome].draw(TransformPen(pen, (esc_d, 0, 0, -esc_d, xd0 + gx * esc_d, base_d)))
        cmds.append(pen.getCommands())
    out.append(f'<path fill="{cor_desc}" d="{" ".join(c for c in cmds if c)}"/>')
    return "".join(out), H, base_d, tr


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
def leque_e_bico(c):
    """Bico de pulverização tipo leque no alto à direita; o jato abre em cinco
    faixas que descem até a faixa inferior do rótulo. c = paleta do produto."""
    OX, OY = 1790, 975                 # orifício do bico
    ESC_BICO = 0.6                     # tamanho do bico e porta-bico
    # divisas das faixas (graus; 180 = horizontal para a esquerda, 90 = para baixo).
    # 151: a faixa escura cobre a marca Druppel inteira;
    # 108/82: a faixa clara cobre o "1 L" inteiro.
    DIVISAS = [None, 168, 151, 128, 108, 82]
    # borda de cima: deixa entre o leque e o topo do painel (y=760, na borda
    # esquerda) a mesma folga que sobra embaixo à direita, entre a borda
    # direita do leque e a lateral do rótulo (na faixa inferior, y=2294).
    folga = W - (OX + (2294 - OY) / math.tan(math.radians(DIVISAS[-1])))
    DIVISAS[0] = 180 + math.degrees(math.atan((OY - (760 + folga)) / OX))
    EIXO = (DIVISAS[0] + DIVISAS[-1]) / 2   # direção do jato
    R = 2600                           # alcance (sai do painel)
    cores = [c["claro"], c["medio"], c["escuro"], c["medio"], c["claro"]]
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
        f'<g stroke="{c["gelo"]}" stroke-width="16" fill="{c["gelo"]}">{tubo}{porca}{capa}{ponta}</g>'
        f'<g fill="{c["escuro"]}">{tubo}{porca}{capa}</g>'
        f'<path d="M-400,-125 L-400,125 M-320,-125 L-320,125" stroke="{c["medio"]}" stroke-width="8"/>'
        f'<path d="M-250,-118 L-130,-118" stroke="{c["medio"]}" stroke-width="10" stroke-linecap="round"/>'
        f'<g fill="{c["medio"]}">{ponta}</g>'
        f'<path d="M-2,-46 L-2,46" stroke="{c["escuro"]}" stroke-width="10" stroke-linecap="round"/>'
        f'</g>')
    return "\n    ".join(out)


def montar(produto):
    cfg = PRODUTOS[produto]
    c = cfg["cores"]
    f_bold = carregar_fonte(800)
    f_semi = carregar_fonte(600)

    if "logo" in cfg:
        # logo original do Drive (já inclui a área de proteção H/2)
        marca, _ = logo(cfg["logo"], 250, 173, 1500)
    else:
        # assinatura montada pela regra da prancha START, centrada na área
        # branca (y=433). O descritor usa a mesma altura e o mesmo espaçamento do
        # START (H do START = 208,7 un.; espaçamento 0,168 em), para a linha ficar igual.
        f_b = carregar_fonte(800)
        _, lu, _ = _forma_texto(f_b, "".join(t for t, _ in cfg["assinatura"]), 0.010)
        largura = (cfg["altura"] * lu / f_b["OS/2"].sCapHeight if "altura" in cfg
                   else cfg.get("largura", 1500))
        Hs = f_b["OS/2"].sCapHeight * largura / lu
        desc_cap = 0.16 * 208.7
        bloco = Hs + 0.29 * Hs + desc_cap
        partes = [(t, c[k]) for t, k in cfg["assinatura"]]
        marca, _, _, _ = assinatura(partes, cfg["descritor"], c["escuro"], 1000, 433 - bloco / 2,
                                    largura, desc_cap=desc_cap, desc_track=0.168)
    # a faixa escura passa por baixo da marca: usa o negativo do manual Druppel
    logo_druppel, _ = logo("druppel-horizontal-negativo.svg", 40, 1956, 820)

    # converte a altura do número em mm para altura de maiúscula em unidades
    gs, cm = f_bold.getGlyphSet(), f_bold.getBestCmap()
    bp = BoundsPen(gs)
    gs[cm[ord(VOLUME[0])]].draw(bp)
    alt_num = bp.bounds[3] - bp.bounds[1]
    cap_vol = ALTURA_VOLUME_MM / MM * f_bold["OS/2"].sCapHeight / alt_num
    vol, _ = texto_em_curva(f_bold, VOLUME, 1900, 2180, cap_vol, c["escuro"], "end")
    cont, _ = texto_em_curva(f_semi, "CONTEÚDO", 1900, 2070, 34, c["escuro"], "end", espac=0.25)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{LARGURA_MM}mm" height="{ALTURA_MM}mm" viewBox="0 0 {W} {H}">
  <title>Rótulo {produto.upper()} {VOLUME}</title>
  <defs>
    <clipPath id="painel"><rect x="0" y="760" width="{W}" height="1534"/></clipPath>
  </defs>

  <!-- fundo: branco em cima, painel claro de y=760 até a faixa inferior -->
  <rect width="{W}" height="{H}" fill="#FFFFFF"/>
  <rect x="0" y="760" width="{W}" height="1534" fill="{c["gelo"]}"/>

  <!-- faixa superior -->
  <rect x="0" y="0" width="{W}" height="55" fill="{c["escuro"]}"/>
  <rect x="0" y="80" width="{W}" height="26" fill="{c["medio"]}"/>

  <!-- assinatura do produto -->
  {marca}

  <!-- leque do bico em cinco faixas -->
  <g clip-path="url(#painel)">
    {leque_e_bico(c)}
  </g>

  <!-- empresa (negativo) e conteúdo -->
  {logo_druppel}
  {cont}
  {vol}

  <!-- faixa inferior -->
  <rect x="0" y="2294" width="{W}" height="26" fill="{c["medio"]}"/>
  <rect x="0" y="2345" width="{W}" height="55" fill="{c["escuro"]}"/>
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
    import sys
    SAIDA.mkdir(exist_ok=True)
    for produto in (sys.argv[1:] or list(PRODUTOS)):
        destino = (SAIDA / f"rotulo-{produto}-{VOLUME.replace(' ', '')}.svg").resolve()
        destino.write_text(montar(produto), encoding="utf-8")
        exportar(destino)
        print("Gerado:", destino.with_suffix(".*"))
