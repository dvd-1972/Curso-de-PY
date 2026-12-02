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
FORMA = "bico"                      # "bico", "subida", "obliqua", "perspectiva", "lateral", "aviao_unico", "aviao" ou "seta"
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


# ---------- vista oblíqua 3D (avião e faixas projetados pela mesma câmera) ----------
def _v_sub(a, b): return (a[0]-b[0], a[1]-b[1], a[2]-b[2])
def _v_dot(a, b): return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]
def _v_cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def _v_norm(a):
    L = math.sqrt(_v_dot(a, a)) or 1
    return (a[0]/L, a[1]/L, a[2]/L)


class _Camera:
    def __init__(self, pos, alvo, focal=1.0):
        self.pos = pos
        self.f = _v_norm(_v_sub(alvo, pos))
        self.r = _v_norm(_v_cross(self.f, (0, 0, 1)))
        self.u = _v_cross(self.r, self.f)
        self.focal = focal

    def proj(self, p):
        d = _v_sub(p, self.pos)
        z = _v_dot(d, self.f)
        return (self.focal * _v_dot(d, self.r) / z, -self.focal * _v_dot(d, self.u) / z, z)


def _modelo_aviao():
    """Faces 3D (metros) de um agrícola monomotor de asa baixa, proporções tipo
    Ipanema. X para frente, Y para a esquerda, Z para cima. (pontos, papel)"""
    F = []
    # fuselagem: estações (x, largura, altura, z da base)
    est = [(2.55, 0.40, 0.40, 0.45), (2.25, 1.30, 1.30, -0.05), (0.60, 1.45, 1.45, -0.10),
           (-1.10, 1.35, 1.35, -0.05), (-5.20, 0.30, 0.40, 0.60)]
    def sec(x, w, h, zb, n=8):
        return [(x, w/2 * math.cos(2*math.pi*(k+0.5)/n), zb + h/2 + h/2 * math.sin(2*math.pi*(k+0.5)/n))
                for k in range(n)]
    secs = [sec(*e) for e in est]
    for a, b in zip(secs, secs[1:]):
        for i in range(len(a)):
            j = (i + 1) % len(a)
            F.append(([a[i], a[j], b[j], b[i]], "corpo"))
    F.append((secs[0], "corpo"))
    # cabine (vidro)
    cab = [(0.9, 0.58, 1.30), (0.3, 0.44, 2.00), (-0.7, 0.44, 2.00), (-1.7, 0.56, 1.25)]
    cab_d = [(x, -y, z) for x, y, z in cab]
    F.append((cab + cab_d[::-1], "vidro_topo"))
    F.append(([cab[0], cab[1], cab[2], cab[3]], "vidro"))
    F.append(([cab_d[0], cab_d[1], cab_d[2], cab_d[3]], "vidro"))
    # asas com diedro
    for sgn in (1, -1):
        F.append(([(0.0, sgn*0.5, 0.0), (0.05, sgn*6.0, 0.45), (-1.45, sgn*6.0, 0.45),
                   (-1.85, sgn*0.5, 0.0)], "asa"))
        F.append(([(-4.30, sgn*0.15, 0.80), (-4.45, sgn*2.1, 0.84), (-5.15, sgn*2.1, 0.84),
                   (-5.20, sgn*0.15, 0.80)], "asa"))
    # deriva
    F.append(([(-3.8, 0, 1.00), (-5.25, 0, 1.00), (-5.40, 0, 2.55), (-4.85, 0, 2.55)], "corpo"))
    # barra de pulverização
    F.append(([(-1.80, 5.3, 0.30), (-1.80, -5.3, 0.30), (-1.95, -5.3, 0.25), (-1.95, 5.3, 0.25)], "corpo"))
    # trem de pouso
    for sgn in (1, -1):
        F.append(([(0.9, sgn*0.45, 0.0), (0.7, sgn*0.45, 0.0), (0.85, sgn*1.35, -1.05),
                   (1.05, sgn*1.35, -1.05)], "corpo"))
    # hélice (duas pás)
    a = math.radians(35)
    for sgn in (1, -1):
        cy, cz = sgn * 1.35 * math.cos(a), 0.65 + sgn * 1.35 * math.sin(a)
        F.append(([(2.60, 0.07, 0.65), (2.60, cy + 0.07, cz), (2.60, cy - 0.07, cz),
                   (2.60, -0.07, 0.65)], "corpo"))
    rodas = [(0.95, 1.40, -1.15, 0.33), (0.95, -1.40, -1.15, 0.33), (-5.0, 0, 0.35, 0.14)]
    return F, rodas


def _obliqua(esmaecer):
    """Vista oblíqua de cima e da frente: o avião vem em direção a quem olha
    (embaixo à direita) e as faixas ficam para trás, estreitando na distância."""
    cam = _Camera(pos=(-6.0, -34.0, 9.0), alvo=(-6.0, 0.0, -1.5), focal=1.0)
    ALVO_TELA, LARG_AVIAO = (1420, 1190), 900
    SUBIDA = 14                                   # inclinação do avião (graus, bico para cima)
    QUEDA = 5.0                                   # quanto a faixa desce até ficar horizontal (m)   # centro e largura do avião na tela
    ALT = 3.0                                     # altura do voo (m)
    BARRA, N_FAIXAS = 10.6, 5
    cores = [AZUL_CEU, AZUL_CALDA, AZUL_NOITE, AZUL_CALDA, AZUL_CEU]
    faces, rodas = _modelo_aviao()
    # inclina o avião (arfagem) para seguir a subida da faixa
    ca, sa = math.cos(math.radians(SUBIDA)), math.sin(math.radians(SUBIDA))
    def arfagem(p):
        x, y, z = p
        return (x * ca - z * sa, y, x * sa + z * ca)
    faces = [([arfagem(p) for p in f], papel) for f, papel in faces]
    rodas = [(*arfagem((x, y, z)), r) for x, y, z, r in rodas]
    xb, _, zb = arfagem((-1.87, 0, 0.27))         # barra de pulverização

    # escala: avião com LARG_AVIAO de largura na tela
    pts_av = [cam.proj(p) for f, _ in faces for p in f]
    xs, ys = [p[0] for p in pts_av], [p[1] for p in pts_av]
    esc = LARG_AVIAO / (max(xs) - min(xs))
    ox = ALVO_TELA[0] - esc * (max(xs) + min(xs)) / 2
    oy = ALVO_TELA[1] - esc * (max(ys) + min(ys)) / 2
    def tela(p):
        x, y, z = cam.proj(p)
        return (ox + esc * x, oy + esc * y, z)
    def caminho(pts):
        return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts) + " Z"

    out = []
    # faixas: saem da barra com a mesma inclinação do avião e vão ficando
    # horizontais para trás (curva suave). Ficam na horizontal, como uma fita.
    B = QUEDA / math.tan(math.radians(SUBIDA))
    ss = [0, 0.5, 1.5, 3, 5, 8, 12, 17, 23, 30, 40, 52, 68, 90, 120, 160, 220]
    def ponto(s, y):
        z = zb - QUEDA * (1 - math.exp(-s / B))
        return (xb - s, y * (1 + 0.004 * s), z)
    larg = BARRA / N_FAIXAS
    for i, cor in enumerate(cores):
        y0, y1 = BARRA / 2 - i * larg, BARRA / 2 - (i + 1) * larg
        borda_a = [tela(ponto(s, y0)) for s in ss]
        borda_b = [tela(ponto(s, y1 - 0.02)) for s in ss]
        fill = "url(#gradCentral)" if (i == 2 and esmaecer) else cor
        out.append(f'<path d="{caminho(borda_a + borda_b[::-1])}" fill="{fill}"/>')

    # avião: pintor (faces mais distantes primeiro). Superfícies voltadas para
    # cima em Azul Noite, laterais em Azul Calda (como as faixas de pintura).
    def tom(f, papel):
        if papel.startswith("vidro"):
            return AZUL_CEU
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = f[0], f[1], f[2]
        n = _v_norm(_v_cross((bx-ax, by-ay, bz-az), (cx-ax, cy-ay, cz-az)))
        return AZUL_NOITE if abs(n[2]) > 0.55 else AZUL_CALDA
    proj = []
    for f, papel in faces:
        pts = [tela(p) for p in f]
        proj.append((sum(p[2] for p in pts) / len(pts), pts, tom(f, papel)))
    for x, y, z, r in rodas:
        cx, cy, cz = tela((x, y, z))
        proj.append((cz - 50, ("roda", cx, cy, r * esc / cz), AZUL_NOITE))
    proj.sort(key=lambda t: -t[0])
    def desenha(pts, cor, traco, larg):
        if isinstance(pts, tuple):
            _, cx, cy, r = pts
            return (f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{cor}" '
                    f'stroke="{traco}" stroke-width="{larg}"/>')
        return (f'<path d="{caminho(pts)}" fill="{cor}" stroke="{traco}" '
                f'stroke-width="{larg}" stroke-linejoin="round"/>')
    out += [desenha(pts, GELO, GELO, 16) for _, pts, _ in proj]     # contorno
    out += [desenha(pts, cor, cor, 1.5) for _, pts, cor in proj]    # pintura
    return "\n    ".join(out)


def _subida(esmaecer):
    """Avião de perfil em subida (bico para cima); a faixa vem da esquerda quase
    na horizontal e curva para cima até a barra, na mesma inclinação do avião."""
    NARIZ, L, SUB = (1700, 1210), 600, 12        # nariz, comprimento, subida (graus)
    T_BARRA, T_ESQ = 44, 480                      # espessura da faixa na barra e na esquerda
    Y_ESQ = 1580                                  # altura da faixa na borda esquerda
    nx, ny = NARIZ
    aviao, (bx0, by0) = _aviao_perfil(nx, ny, L)
    a = math.radians(-SUB)
    vx, vy = bx0 - nx, by0 - ny
    bx = nx + vx * math.cos(a) - vy * math.sin(a)
    by = ny + vx * math.sin(a) + vy * math.cos(a)
    eixo = (-math.cos(math.radians(SUB)), math.sin(math.radians(SUB)))  # para trás, na inclinação
    P0, P3 = (bx, by), (-150, Y_ESQ)
    P1 = (bx + eixo[0] * 380, by + eixo[1] * 380)
    P2 = (bx - 900, Y_ESQ)
    cores = [AZUL_CEU, AZUL_CALDA, AZUL_NOITE, AZUL_CALDA, AZUL_CEU]
    n = 120
    centro = [_cubica(P0, P1, P2, P3, i / n) for i in range(n + 1)]
    def borda(k):
        pts = []
        for i, ((x, y), (dx, dy)) in enumerate(centro):
            u = i / n
            t = T_BARRA + (T_ESQ - T_BARRA) * u ** 0.8
            Ln = math.hypot(dx, dy) or 1
            nxv, nyv = -dy / Ln, dx / Ln
            o = (k / 5 - 0.5) * t
            pts.append((x + nxv * o, y + nyv * o))
        return pts
    bordas = [borda(k) for k in range(6)]
    out = []
    for i, cor in enumerate(cores):
        pts = bordas[i] + bordas[i + 1][::-1]
        d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z"
        fill = "url(#gradCentral)" if (i == 2 and esmaecer) else cor
        out.append(f'<path d="{d}" fill="{fill}" stroke="{fill}" stroke-width="1.5"/>')
    out.append(f'<g transform="rotate({-SUB} {nx} {ny})">{aviao}</g>')
    return "\n    ".join(out)


def _bico(esmaecer):
    """Bico de pulverização tipo leque no alto à direita; o jato abre em 80°
    (o ângulo do manual Druppel) e se divide nas cinco faixas."""
    import random
    OX, OY = 1790, 975                 # orifício do bico
    ESC_BICO = 0.6                     # tamanho do bico e porta-bico
    # divisas das faixas (graus; 180 = horizontal para a esquerda, 90 = para baixo).
    # 190: a borda de cima sobe e invade a área branca; 151: a faixa azul-noite
    # cobre a marca Druppel inteira; 108/82: o Azul Céu cobre o "1 L" inteiro.
    DIVISAS = [None, 168, 151, 128, 108, 82]
    # borda de cima: deixa entre o leque e o topo do painel (y=760, na borda
    # esquerda) a mesma folga cinza que sobra embaixo à direita, entre a borda
    # direita do leque e a lateral do painel (na faixa inferior, y=2294).
    folga = W - (OX + (2294 - OY) / math.tan(math.radians(DIVISAS[-1])))
    DIVISAS[0] = 180 + math.degrees(math.atan((OY - (760 + folga)) / OX))
    BORDA_SUP, LEQUE = DIVISAS[0], DIVISAS[0] - DIVISAS[-1]
    EIXO = BORDA_SUP - LEQUE / 2       # direção do jato
    R = 2600                           # alcance (sai do painel)
    cores = [AZUL_CEU, AZUL_CALDA, AZUL_NOITE, AZUL_CALDA, AZUL_CEU]
    def dirv(g):
        r = math.radians(g)
        return math.cos(r), math.sin(r)
    out = []
    # leque: 5 setores; começam numa fenda de 40 unidades (não num ponto)
    px, py = dirv(EIXO + 90)
    for i, cor in enumerate(cores):
        a0, a1 = DIVISAS[i], DIVISAS[i + 1]
        f0 = f1 = 0                    # todas as faixas saem do orifício
        pts = [(OX + px * f0, OY + py * f0)]
        for k in range(21):
            g = a0 + (a1 - a0) * k / 20
            dx, dy = dirv(g)
            pts.append((OX + dx * R, OY + dy * R))
        pts.append((OX + px * f1, OY + py * f1))
        d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z"
        fill = "url(#gradCentral)" if (i == 2 and esmaecer) else cor
        out.append(f'<path d="{d}" fill="{fill}" stroke="{fill}" stroke-width="1.5"/>')
    # gotículas (posições fixas por semente, para o arquivo não mudar a cada geração)
    GOTAS_N, GOTAS_R = 0, 10           # quantidade e raio (10 = 1 mm de diâmetro)
    rnd = random.Random(7)
    gotas, centros, tentativas = [], [], 0
    while len(centros) < GOTAS_N and tentativas < 20000:
        tentativas += 1
        g = EIXO + rnd.uniform(-LEQUE / 2 + 2, LEQUE / 2 - 2)
        dist = 150 + rnd.random() ** 0.8 * 1500
        dx, dy = dirv(g)
        cx, cy = OX + dx * dist, OY + dy * dist
        if not (0 < cx < W and 780 < cy < 1860):
            continue
        if any((cx - x) ** 2 + (cy - y) ** 2 < (GOTAS_R * 4) ** 2 for x, y in centros):
            continue
        centros.append((cx, cy))
        gotas.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{GOTAS_R}"/>')
    if gotas:
        out.append(f'<g fill="{GELO}">' + "".join(gotas) + '</g>')
    # bico desenhado no referencial do jato (x = direção do jato, 0 = orifício)
    corpo = (
        f'<rect x="-1100" y="-72" width="700" height="144" fill="{AZUL_NOITE}"/>'           # tubo
        f'<path d="M-440,-125 L-270,-125 L-270,125 L-440,125 Z" fill="{AZUL_NOITE}"/>'      # porca
        f'<path d="M-400,-125 L-400,125 M-320,-125 L-320,125" stroke="{AZUL_CALDA}" stroke-width="8"/>'
        f'<path d="M-280,-150 L-110,-150 Q-55,-150 -55,-95 L-55,95 Q-55,150 -110,150 '
        f'L-280,150 Z" fill="{AZUL_NOITE}"/>'                                                # capa
        f'<path d="M-250,-118 L-130,-118" stroke="{AZUL_CALDA}" stroke-width="10" stroke-linecap="round"/>'
        f'<path d="M-80,-78 L-18,-78 Q0,-78 0,-60 L0,60 Q0,78 -18,78 L-80,78 Z" fill="{AZUL_CALDA}"/>'  # ponta
        f'<path d="M-2,-46 L-2,46" stroke="{AZUL_NOITE}" stroke-width="10" stroke-linecap="round"/>'    # fenda
    )
    out.append(f'<g transform="translate({OX} {OY}) rotate({EIXO}) scale({ESC_BICO})" stroke-linejoin="round">'
               f'<g stroke="{GELO}" stroke-width="16" fill="{GELO}">'
               f'<rect x="-1100" y="-72" width="700" height="144"/>'
               f'<path d="M-440,-125 L-270,-125 L-270,125 L-440,125 Z"/>'
               f'<path d="M-280,-150 L-110,-150 Q-55,-150 -55,-95 L-55,95 Q-55,150 -110,150 L-280,150 Z"/>'
               f'<path d="M-80,-78 L-18,-78 Q0,-78 0,-60 L0,60 Q0,78 -18,78 L-80,78 Z"/></g>'
               f'{corpo}</g>')
    return "\n    ".join(out)


def setas(esmaecer=True, forma=None):
    """Cinco faixas em perspectiva. A central se abre embaixo até encostar nas
    faixas 2 e 4, como passadas sobrepostas de uma aplicação sem falhas.
    forma = "aviao": cada faixa é o rastro de um avião agrícola; "seta": setas."""
    forma = forma or FORMA
    if forma == "bico":
        return _bico(esmaecer)
    if forma == "subida":
        return _subida(esmaecer)
    if forma == "obliqua":
        return _obliqua(esmaecer)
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
    if FORMA == "bico":
        esmaecer = False               # o leque desce até a base; névoa apagaria a marca
    """esmaecer=True: setas somem numa névoa; False: setas sólidas com corte reto."""
    f_bold = carregar_fonte(800)
    f_semi = carregar_fonte(600)

    logo_start, alt_start = logo("start-principal-cor.svg", 250, 173, 1500)
    # no layout do bico a faixa azul-noite passa por baixo da marca: usa o negativo do manual
    arq_druppel = "druppel-horizontal-negativo.svg" if FORMA == "bico" else "druppel-horizontal-cor.svg"
    logo_druppel, alt_dr = logo(arq_druppel, 40, 1956, 820)

    # converte a altura do número em mm para altura de maiúscula em unidades
    gs, cm = f_bold.getGlyphSet(), f_bold.getBestCmap()
    bp = BoundsPen(gs)
    gs[cm[ord(VOLUME[0])]].draw(bp)
    alt_num = bp.bounds[3] - bp.bounds[1]
    cap_vol = ALTURA_VOLUME_MM / MM * f_bold["OS/2"].sCapHeight / alt_num
    vol, _ = texto_em_curva(f_bold, VOLUME, 1900, 2180, cap_vol, AZUL_NOITE, "end")
    cont, _ = texto_em_curva(f_semi, "CONTEÚDO", 1900, 2070, 34, AZUL_NOITE, "end", espac=0.25)

    Y_NEVOA_INI, Y_NEVOA_FIM = 1640, 1900
    Y_TOPO = 760
    Y_CORTE = 2294 if FORMA == "bico" else 1880   # fim das faixas (bico: até a faixa inferior)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{LARGURA_MM}mm" height="{ALTURA_MM}mm" viewBox="0 0 {W} {H}">
  <title>Rótulo START Adjuvante Multitarefas {VOLUME}</title>
  <defs>
    <clipPath id="areaSetas"><rect x="0" y="{Y_TOPO}" width="{W}" height="{(2294 if esmaecer else Y_CORTE) - Y_TOPO}"/></clipPath>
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
