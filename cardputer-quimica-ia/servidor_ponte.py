"""Servidor ponte entre o Cardputer e a API do Claude.

O Cardputer envia a pergunta por HTTP na rede local; este servidor guarda a
chave da API, o histórico da conversa e o prompt de sistema, chama o Claude
e devolve só o texto da resposta.

Uso:
    pip install anthropic
    ant auth login            # ou: export ANTHROPIC_API_KEY=...
    export TOKEN_CARDPUTER=uma-senha-qualquer
    python servidor_ponte.py
"""

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

import anthropic

PORTA = 8080
TOKEN = os.environ.get("TOKEN_CARDPUTER", "")
MAX_TURNOS = 10  # pares pergunta/resposta guardados no histórico

SISTEMA = (
    "Você é um tutor de química para estudantes do ensino médio e início da "
    "graduação. Responda em português do Brasil. A resposta aparece numa tela "
    "de 240x135 pixels, então seja curto: no máximo 6 linhas, sem markdown, "
    "sem tabelas e sem LaTeX. Escreva fórmulas em texto simples (H2O, CO2, "
    "Ca(OH)2) e unidades por extenso quando houver dúvida. Em cálculos, mostre "
    "a fórmula usada e o resultado com unidade. Se a pergunta envolver "
    "procedimento de laboratório perigoso, dê o alerta de segurança primeiro."
)

cliente = anthropic.Anthropic()
historico = []


def perguntar(texto):
    historico.append({"role": "user", "content": texto})
    resposta = cliente.beta.messages.create(
        model="claude-opus-5-5",
        max_tokens=4000,
        system=SISTEMA,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=historico,
    )
    if resposta.stop_reason == "refusal":
        historico.pop()
        return "Nao posso responder essa pergunta."
    historico.append({"role": "assistant", "content": resposta.content})
    del historico[: max(0, len(historico) - 2 * MAX_TURNOS)]
    texto_final = "".join(b.text for b in resposta.content if b.type == "text")
    return texto_final.strip() or "(sem resposta)"


class Handler(BaseHTTPRequestHandler):
    def _enviar(self, codigo, dados):
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self):
        if TOKEN and self.headers.get("X-Token") != TOKEN:
            return self._enviar(401, {"erro": "token invalido"})
        if self.path == "/limpar":
            historico.clear()
            return self._enviar(200, {"resposta": "Conversa apagada."})
        if self.path != "/perguntar":
            return self._enviar(404, {"erro": "rota inexistente"})
        tamanho = int(self.headers.get("Content-Length", 0))
        try:
            pergunta = json.loads(self.rfile.read(tamanho))["pergunta"].strip()
        except (ValueError, KeyError):
            return self._enviar(400, {"erro": "envie {\"pergunta\": \"...\"}"})
        try:
            return self._enviar(200, {"resposta": perguntar(pergunta)})
        except anthropic.RateLimitError:
            historico.pop()
            return self._enviar(429, {"erro": "limite de uso, tente em 1 min"})
        except anthropic.APIStatusError as e:
            historico.pop()
            return self._enviar(502, {"erro": "API: " + str(e.status_code)})
        except anthropic.APIConnectionError:
            historico.pop()
            return self._enviar(502, {"erro": "sem conexao com a API"})


if __name__ == "__main__":
    if not TOKEN:
        print("Aviso: TOKEN_CARDPUTER vazio, qualquer um na rede pode usar.")
    print(f"Servidor ponte em http://0.0.0.0:{PORTA}")
    HTTPServer(("0.0.0.0", PORTA), Handler).serve_forever()
