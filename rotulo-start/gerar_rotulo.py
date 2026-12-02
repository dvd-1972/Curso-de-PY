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
FORMA = "perspectiva"               # "perspectiva", "lateral", "aviao_unico", "aviao" ou "seta"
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


def _contorno(xb, wb, xt, wt, y_curva, y0=1900, n=80, prolongar=700):
    """Bordas esquerda e direita da haste (sem a cabeça), da base ao fim da curva.
    A base é prolongada em linha reta para sempre sair pela borda do painel."""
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
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy) or 1
    ex, ey = -dx / L * prolongar, -dy / L * prolongar
    esq.insert(0, (esq[0][0] + ex, esq[0][1] + ey))
    dir_.insert(0, (dir_[0][0] + ex, dir_[0][1] + ey))
    return esq, dir_


def _fechar(esq, dir_, xt, wt, y_ponta, cor):
    cab_l, cab_h = wt * 2.1, wt * 1.25
    yb = y_ponta + cab_h
    pts = esq + [(xt - wt / 2, yb), (xt - cab_l / 2, yb), (xt, y_ponta),
                 (xt + cab_l / 2, yb), (xt + wt / 2, yb)] + dir_[::-1]
    d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z"
    return f'<path d="{d}" fill="{cor}"/>'


def _x_na_altura(borda, y):
    """x de uma borda (lista de pontos) na altura y, por interpolação."""
    pts = sorted(borda, key=lambda p: p[1])
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        if ya <= y <= yb:
            return xa + (xb - xa) * ((y - ya) / ((yb - ya) or 1))
    return pts[0][0] if y < pts[0][1] else pts[-1][0]


def _faixa(esq, dir_, xt, wt, y_topo, cor):
    """Faixa de pulverização: haste com topo reto (sem cabeça de seta)."""
    pts = esq + [(xt - wt / 2, y_topo), (xt + wt / 2, y_topo)] + dir_[::-1]
    d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z"
    return f'<path d="{d}" fill="{cor}"/>'


def _aviao(cx, y_asa, env, cor=AZUL_NOITE):
    """Avião agrícola genérico visto de cima, bico para cima.
    cx: eixo; y_asa: bordo de ataque da asa; env: envergadura (unidades)."""
    def P(x, y):
        return f"{cx + x * env:.1f},{y_asa + y * env:.1f}"
    # Proporções inspiradas em um agrícola monomotor de asa baixa (tipo Ipanema):
    # comprimento ~0,63 da envergadura, asa reta com leve afilamento e pontas
    # retas, nariz curto (motor), cabine sobre a asa, empenagem ~1/3 da envergadura.
    fus = (f"M{P(-0.042,-0.19)} Q{P(-0.045,-0.225)} {P(0,-0.228)} Q{P(0.045,-0.225)} {P(0.042,-0.19)} "
           f"L{P(0.046,-0.06)} L{P(0.046,0.12)} L{P(0.02,0.40)} L{P(-0.02,0.40)} "
           f"L{P(-0.046,0.12)} L{P(-0.046,-0.06)} Z")
    asa = (f"M{P(-0.50,0.005)} L{P(0.50,0.005)} L{P(0.50,0.125)} L{P(0.045,0.155)} "
           f"L{P(-0.045,0.155)} L{P(-0.50,0.125)} Z")
    emp = (f"M{P(-0.17,0.335)} L{P(0.17,0.335)} L{P(0.165,0.405)} L{P(-0.165,0.405)} Z "
           f"M{P(-0.008,0.24)} L{P(0.008,0.24)} L{P(0.008,0.415)} L{P(-0.008,0.415)} Z")
    helice = f"M{P(-0.10,-0.248)} L{P(0.10,-0.248)} L{P(0.10,-0.234)} L{P(-0.10,-0.234)} Z"
    cabine = (f"M{P(-0.03,-0.02)} Q{P(0,-0.07)} {P(0.03,-0.02)} L{P(0.03,0.11)} "
              f"Q{P(0,0.13)} {P(-0.03,0.11)} Z")
    contorno = min(env * 0.035, 14)
    return (f'<g fill="{cor}" stroke="{GELO}" stroke-width="{contorno:.1f}" '
            f'stroke-linejoin="round" paint-order="stroke">'
            f'<path d="{fus} {asa} {emp} {helice}"/></g>'
            f'<path d="{cabine}" fill="{AZUL_CEU}"/>')


def _aviao_unico(esmaecer):
    """Um avião grande no centro; as cinco faixas saem da barra de pulverização
    (bordo de fuga da asa), coladas umas às outras, e se abrem até a base."""
    xc = W / 2
    ENV, Y_ASA = 820, 1160            # envergadura e bordo de ataque da asa
    BARRA = 0.62                      # barra de pulverização = 62% da envergadura
    Y_BASE, ABERTURA = 1900, 420      # largura de cada faixa na base
    CURVA = 1.6                       # >1: as faixas abrem mais perto da base
    cores = [AZUL_CEU, AZUL_CALDA, AZUL_NOITE, AZUL_CALDA, AZUL_CEU]
    y_topo = Y_ASA + ENV * 0.16
    larg_topo = ENV * BARRA / 5
    # 6 divisas compartilhadas entre faixas vizinhas: nunca sobra fresta
    def divisa(k, y):
        x_t = xc + (k - 2.5) * larg_topo
        x_b = xc + (k - 2.5) * ABERTURA
        s = (y - y_topo) / (Y_BASE - y_topo)
        return x_t + (x_b - x_t) * s ** CURVA
    ys = [y_topo + (2300 - y_topo) * i / 100 for i in range(101)]
    out = []
    for i, cor in enumerate(cores):
        esq = [(divisa(i, y), y) for y in ys]
        dir_ = [(divisa(i + 1, y) + (2 if i < 4 else 0), y) for y in ys]
        pts = esq + dir_[::-1]
        d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z"
        fill = "url(#gradCentral)" if (i == 2 and esmaecer) else cor
        out.append(f'<path d="{d}" fill="{fill}"/>')
    out.append(_aviao(xc, Y_ASA, ENV))
    return "\n    ".join(out)


def _aviao_perfil(nx, ny, L, cor=AZUL_NOITE):
    """Avião agrícola genérico de perfil, voando para a direita.
    (nx, ny): ponta do nariz; L: comprimento (unidades). Devolve (svg, ponto da barra)."""
    def P(x, y):
        return f"{nx + x * L:.1f},{ny + y * L:.1f}"
    fus = (f"M{P(-0.02,-0.045)} L{P(-0.20,-0.06)} L{P(-0.24,-0.075)} "
           f"Q{P(-0.28,-0.165)} {P(-0.37,-0.155)} L{P(-0.47,-0.085)} L{P(-0.90,-0.05)} "
           f"L{P(-0.97,-0.21)} L{P(-1.04,-0.21)} L{P(-1.035,-0.02)} L{P(-1.0,0.01)} "
           f"L{P(-0.45,0.065)} L{P(-0.22,0.075)} L{P(-0.03,0.045)} Q{P(0.01,0)} {P(-0.02,-0.045)} Z")
    asa = (f"M{P(-0.17,0.07)} Q{P(-0.18,0.05)} {P(-0.26,0.058)} L{P(-0.43,0.072)} "
           f"L{P(-0.43,0.088)} L{P(-0.19,0.095)} Q{P(-0.16,0.09)} {P(-0.17,0.07)} Z")
    emp = f"M{P(-0.87,-0.005)} L{P(-1.04,-0.02)} L{P(-1.04,0.0)} L{P(-0.87,0.012)} Z"
    trem = (f"M{P(-0.235,0.08)} L{P(-0.20,0.08)} L{P(-0.165,0.19)} L{P(-0.185,0.195)} Z "
            f"M{P(-0.13,0.205)} A{0.036*L:.1f},{0.036*L:.1f} 0 1 0 {P(-0.202,0.205)} "
            f"A{0.036*L:.1f},{0.036*L:.1f} 0 1 0 {P(-0.13,0.205)} Z "
            f"M{P(-0.965,0.03)} A{0.014*L:.1f},{0.014*L:.1f} 0 1 0 {P(-0.993,0.03)} "
            f"A{0.014*L:.1f},{0.014*L:.1f} 0 1 0 {P(-0.965,0.03)} Z")
    helice = f"M{P(0.008,-0.15)} L{P(0.020,-0.15)} L{P(0.020,0.15)} L{P(0.008,0.15)} Z"
    barra = f"M{P(-0.43,0.095)} L{P(-0.22,0.098)} L{P(-0.22,0.108)} L{P(-0.43,0.105)} Z"
    cabine = f"M{P(-0.27,-0.078)} Q{P(-0.30,-0.145)} {P(-0.365,-0.14)} L{P(-0.445,-0.088)} Z"
    svg = (f'<g fill="{cor}" stroke="{GELO}" stroke-width="12" stroke-linejoin="round" '
           f'paint-order="stroke"><path d="{fus} {asa} {emp} {trem} {helice} {barra}"/></g>'
           f'<path d="{cabine}" fill="{AZUL_CEU}"/>')
    return svg, (nx - 0.33 * L, ny + 0.105 * L)


def _lateral(esmaecer):
    """Vista lateral: o avião voa para a direita e a calda sai da barra,
    fica para trás e cai até o chão em cinco faixas coladas."""
    NARIZ, L = (1700, 1010), 700
    aviao, (bx, by) = _aviao_perfil(*NARIZ, L)
    cores = [AZUL_CEU, AZUL_CALDA, AZUL_NOITE, AZUL_CALDA, AZUL_CEU]
    # 6 divisas: (fim x, fim y, controle x, controle y). A primeira sai quase na
    # horizontal para trás; a última cai quase reta. Ficam além do recorte.
    fins = [(-500, 1700), (-250, 2000), (150, 2000), (550, 2000), (930, 2000), (1250, 2000)]
    ctrl = [(bx - 1000, by + 20), (bx - 850, by + 60), (bx - 650, by + 110),
            (bx - 430, by + 170), (bx - 230, by + 230), (bx - 60, by + 300)]
    inicio = [(bx - 40 + 16 * k, by) for k in range(6)]   # barra vista de lado
    def curva(k, n=90):
        (x0, y0), (cx, cy), (x1, y1) = inicio[k], ctrl[k], fins[k]
        pts = []
        for i in range(n + 1):
            t = i / n
            u = 1 - t
            pts.append((u*u*x0 + 2*u*t*cx + t*t*x1, u*u*y0 + 2*u*t*cy + t*t*y1))
        return pts
    bordas = [curva(k) for k in range(6)]
    out = []
    for i, cor in enumerate(cores):
        pts = bordas[i] + bordas[i + 1][::-1]
        d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z"
        fill = "url(#gradCentral)" if (i == 2 and esmaecer) else cor
        out.append(f'<path d="{d}" fill="{fill}" stroke="{fill}" stroke-width="2"/>')
    out.append(aviao)
    return "\n    ".join(out)


def _perspectiva(esmaecer):
    """Avião e faixas no mesmo plano em perspectiva. Tudo é desenhado num
    referencial local (avião visto de cima, bico para cima, faixas atrás dele) e
    depois girado na direção do voo e achatado na vertical, igual para os dois."""
    CX, CY = 1400, 990              # centro da asa na tela
    GIRO, ACHATA = 38, 0.58          # direção do voo (graus) e inclinação do chão
    ENV, BARRA = 600, 0.62           # envergadura local e fração com barra
    COMPR, ABERTURA, CURVA = 2900, 560, 1.35
    cores = [AZUL_CEU, AZUL_CALDA, AZUL_NOITE, AZUL_CALDA, AZUL_CEU]
    y_topo = ENV * 0.16              # bordo de fuga (barra de pulverização)
    larg_topo = ENV * BARRA / 5
    def divisa(k, y):
        s = (y - y_topo) / (COMPR - y_topo)
        x_t, x_b = (k - 2.5) * larg_topo, (k - 2.5) * ABERTURA
        return x_t + (x_b - x_t) * s ** CURVA
    ys = [y_topo + (COMPR - y_topo) * i / 120 for i in range(121)]
    faixas = []
    for i, cor in enumerate(cores):
        pts = [(divisa(i, y), y) for y in ys] + [(divisa(i + 1, y) + (2 if i < 4 else 0), y) for y in ys[::-1]]
        d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z"
        fill = "url(#gradCentral)" if (i == 2 and esmaecer) else cor
        faixas.append(f'<path d="{d}" fill="{fill}"/>')
    t = f'translate({CX},{CY}) scale(1,{ACHATA}) rotate({GIRO})'
    return (f'<g transform="{t}">' + "".join(faixas) + _aviao(0, 0, ENV) + '</g>')


def setas(esmaecer=True, forma=None):
    """Cinco faixas em perspectiva. A central se abre embaixo até encostar nas
    faixas 2 e 4, como passadas sobrepostas de uma aplicação sem falhas.
    forma = "aviao": cada faixa é o rastro de um avião agrícola; "seta": setas."""
    forma = forma or FORMA
    if forma == "perspectiva":
        return _perspectiva(esmaecer)
    if forma == "lateral":
        return _lateral(esmaecer)
    if forma == "aviao_unico":
        return _aviao_unico(esmaecer)
    Y_CURVA = 1470
    Y_ABRE_INI, Y_ABRE_FIM = 1380, 1720   # onde a central começa e termina de abrir
    SOBREPOR = 6                          # sobreposição para não sobrar fresta
    if forma == "aviao":
        FATOR_X, FATOR_W = 2.6, 1.8
        Y_ABRE_INI, Y_ABRE_FIM = 1520, 1820
        # (deslocamento do eixo, envergadura, bordo de ataque da asa, cor da faixa)
        avioes = [
            (-560, 240, 1260, AZUL_CEU),
            (-280, 260, 1080, AZUL_CALDA),
            (0, 280, 960, AZUL_NOITE),
            (280, 260, 1160, AZUL_CALDA),
            (560, 240, 1340, AZUL_CEU),
        ]
        # faixa = 62% da envergadura, começando no bordo de fuga (barra de pulverização)
        conf = [(off, env * 0.62, y + env * 0.16, cor) for off, env, y, cor in avioes]
    else:
        FATOR_X, FATOR_W = 4.6, 2.6
        conf = [
            (-300, 74, 1180, AZUL_CEU),
            (-150, 84, 1000, AZUL_CALDA),
            (0, 96, 860, AZUL_NOITE),
            (150, 84, 1120, AZUL_CALDA),
            (300, 74, 1280, AZUL_CEU),
        ]
    fechar = _faixa if forma == "aviao" else _fechar
    xc = W / 2
    bordas, out = {}, []
    for i in [0, 4, 1, 3]:            # externas atrás, depois as 2 e 4
        off, wt, ponta, cor = conf[i]
        esq, dir_ = _contorno(xc + off * FATOR_X, wt * FATOR_W, xc + off, wt, Y_CURVA)
        bordas[i] = (esq, dir_)
        out.append(fechar(esq, dir_, xc + off, wt, ponta, cor))

    # faixa central: reta, abrindo até a borda interna das faixas 2 e 4
    _, wt, ponta, cor = conf[2]
    borda_esq = bordas[1][1]
    borda_dir = bordas[3][0]
    ys = [2300 - (2300 - Y_ABRE_INI) * k / 120 for k in range(121)]
    esq, dir_ = [], []
    for y in ys:
        s = min(1, max(0, (y - Y_ABRE_INI) / (Y_ABRE_FIM - Y_ABRE_INI)))
        s = s * s * (3 - 2 * s)
        xe = min(xc - wt / 2, _x_na_altura(borda_esq, y) - SOBREPOR)
        xd = max(xc + wt / 2, _x_na_altura(borda_dir, y) + SOBREPOR)
        esq.append((xc - wt / 2 + (xe - (xc - wt / 2)) * s, y))
        dir_.append((xc + wt / 2 + (xd - (xc + wt / 2)) * s, y))
    out.append(fechar(esq, dir_, xc, wt, ponta, "url(#gradCentral)" if esmaecer else cor))

    if forma == "aviao":
        for off, env, y, _ in avioes:
            out.append(_aviao(xc + off, y, env))
    return "\n    ".join(out)


def montar(esmaecer=True):
    """esmaecer=True: setas somem numa névoa; False: setas sólidas com corte reto."""
    f_bold = carregar_fonte(800)
    f_semi = carregar_fonte(600)

    logo_start, alt_start = logo("start-principal-cor.svg", 250, 173, 1500)
    logo_druppel, alt_dr = logo("druppel-horizontal-cor.svg", 40, 1956, 820)

    # converte a altura do número em mm para altura de maiúscula em unidades
    gs, cm = f_bold.getGlyphSet(), f_bold.getBestCmap()
    bp = BoundsPen(gs)
    gs[cm[ord(VOLUME[0])]].draw(bp)
    alt_num = bp.bounds[3] - bp.bounds[1]
    cap_vol = ALTURA_VOLUME_MM / MM * f_bold["OS/2"].sCapHeight / alt_num
    vol, _ = texto_em_curva(f_bold, VOLUME, 1900, 2180, cap_vol, AZUL_NOITE, "end")
    cont, _ = texto_em_curva(f_semi, "CONTEÚDO", 1900, 2070, 34, AZUL_NOITE, "end", espac=0.25)

    Y_NEVOA_INI, Y_NEVOA_FIM = 1640, 1900
    Y_CORTE = 1880                      # fim das setas na versão sólida
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{LARGURA_MM}mm" height="{ALTURA_MM}mm" viewBox="0 0 {W} {H}">
  <title>Rótulo START Adjuvante Multitarefas {VOLUME}</title>
  <defs>
    <clipPath id="areaSetas"><rect x="0" y="760" width="{W}" height="{(2294 if esmaecer else Y_CORTE) - 760}"/></clipPath>
    <!-- base da seta central: Azul Noite clareando para Azul Calda (evita cinza na névoa) -->
    <linearGradient id="gradCentral" x1="0" y1="1480" x2="0" y2="1760" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="{AZUL_NOITE}"/>
      <stop offset="1" stop-color="{AZUL_CALDA}"/>
    </linearGradient>
    <!-- esmaece a base das setas no fundo Gelo -->
    <linearGradient id="nevoa" x1="0" y1="{Y_NEVOA_INI}" x2="0" y2="{Y_NEVOA_FIM}" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="{GELO}" stop-opacity="0"/>
      <stop offset="1" stop-color="{GELO}" stop-opacity="1"/>
    </linearGradient>
  </defs>

  <!-- fundo -->
  <rect width="{W}" height="{H}" fill="#FFFFFF"/>
  <path d="M0,760 H{W} V2294 H0 Z" fill="{GELO}"/>

  <!-- faixa superior: Azul Noite + filete Azul Calda (retas; substitui azul/verde do Start-up) -->
  <rect x="0" y="0" width="{W}" height="55" fill="{AZUL_NOITE}"/>
  <rect x="0" y="80" width="{W}" height="26" fill="{AZUL_CALDA}"/>

  <!-- assinatura START com descritor (arquivo original, já inclui a área de proteção H/2) -->
  {logo_start}

  <!-- setas ascendentes -->
  <g clip-path="url(#areaSetas)">
    {setas(esmaecer)}
  </g>
  {f'<rect x="0" y="{Y_NEVOA_INI}" width="{W}" height="{2294 - Y_NEVOA_INI}" fill="url(#nevoa)"/>' if esmaecer else ""}

  <!-- empresa -->
  {logo_druppel}

  <!-- conteúdo -->
  {cont}
  {vol}

  <!-- rodapé -->
  <rect x="0" y="2294" width="{W}" height="26" fill="{AZUL_CALDA}"/>
  <rect x="0" y="2345" width="{W}" height="55" fill="{AZUL_NOITE}"/>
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
    base = f"rotulo-start-{VOLUME.replace(' ', '')}"
    for sufixo, esm in (("", True), ("-solido", False)):
        destino = (SAIDA / f"{base}{sufixo}.svg").resolve()
        destino.write_text(montar(esm), encoding="utf-8")
        exportar(destino)
        print("Gerado:", destino.with_suffix(".*"))
