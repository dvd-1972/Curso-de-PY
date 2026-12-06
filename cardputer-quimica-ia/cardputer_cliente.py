# Cliente MicroPython para o Cardputer (salve como main.py no aparelho).
# Conecta no Wi-Fi, lê a pergunta e mostra a resposta do servidor ponte.
#
# Esta versão usa input()/print(), que funcionam pela REPL USB (Thonny).
# Para usar sem computador, troque ler_linha() e mostrar() pelas funções de
# teclado e tela do firmware UIFlow2 do Cardputer.

import time
import network
import ujson
import urequests

WIFI_NOME = "SUA_REDE"
WIFI_SENHA = "SUA_SENHA"
SERVIDOR = "http://192.168.0.10:8080"  # IP do PC que roda servidor_ponte.py
TOKEN = "uma-senha-qualquer"           # o mesmo TOKEN_CARDPUTER do servidor


def conectar_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(WIFI_NOME, WIFI_SENHA)
        for _ in range(20):
            if wlan.isconnected():
                break
            time.sleep(0.5)
    if not wlan.isconnected():
        raise RuntimeError("Falha no Wi-Fi")
    return wlan.ifconfig()[0]


def enviar(rota, dados=None):
    corpo = ujson.dumps(dados or {})
    cab = {"Content-Type": "application/json", "X-Token": TOKEN}
    r = urequests.post(SERVIDOR + rota, data=corpo.encode("utf-8"), headers=cab)
    try:
        resposta = r.json()
    finally:
        r.close()
    return resposta.get("resposta") or ("Erro: " + resposta.get("erro", "?"))


def ler_linha():
    return input("> ")


def mostrar(texto):
    print(texto)


def main():
    mostrar("IP: " + conectar_wifi())
    mostrar("Pergunte sobre quimica. /limpar zera a conversa.")
    while True:
        pergunta = ler_linha().strip()
        if not pergunta:
            continue
        mostrar("Pensando...")
        try:
            if pergunta == "/limpar":
                mostrar(enviar("/limpar"))
            else:
                mostrar(enviar("/perguntar", {"pergunta": pergunta}))
        except OSError as e:
            mostrar("Erro de rede: " + str(e))


main()
