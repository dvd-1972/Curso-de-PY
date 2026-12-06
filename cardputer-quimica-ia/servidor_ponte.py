"""Servidor ponte entre o Cardputer e uma API de IA.

O Cardputer envia a pergunta por HTTP na rede local; este servidor guarda a
chave da API, o histórico da conversa e o prompt de sistema, chama a IA
e devolve só o texto da resposta.

O provedor de IA é escolhido pela variável PROVEDOR:

    zai     GLM-4.7-Flash da Z.ai (Zhipu), plano gratuito   <- padrão
    claude  Claude Opus 5.5 da Anthropic, pago por uso
    openai  qualquer API compatível com OpenAI (DeepSeek, OpenRouter...),
            definida por LLM_BASE_URL, LLM_MODELO e LLM_CHAVE

Uso com a Z.ai (gratuito):
    pip install openai
    export ZAI_API_KEY=sua-chave-da-z.ai
    export TOKEN_CARDPUTER=uma-senha-qualquer
    python servidor_ponte.py

Uso com o Claude:
    pip install anthropic
    ant auth login            # ou: export ANTHROPIC_API_KEY=...
    PROVEDOR=claude python servidor_ponte.py
"""

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

PROVEDOR = os.environ.get("PROVEDOR", "zai")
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

historico = []


def _perguntar_claude(mensagens):
    resposta = _cliente.beta.messages.create(
        model="claude-opus-5-5",
        max_tokens=4000,
        system=SISTEMA,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=mensagens,
    )
    if resposta.stop_reason == "refusal":
        return None, None
    texto = "".join(b.text for b in resposta.content if b.type == "text")
    return texto, resposta.content


def _perguntar_openai(mensagens):
    extras = {}
    if PROVEDOR == "zai":
        # Desliga o modo de raciocínio: resposta mais rápida para perguntas curtas.
        extras["extra_body"] = {"thinking": {"type": "disabled"}}
    resposta = _cliente.chat.completions.create(
        model=_modelo,
        max_tokens=2000,
        messages=[{"role": "system", "content": SISTEMA}] + mensagens,
        **extras,
    )
    texto = resposta.choices[0].message.content or ""
    return texto, texto


if PROVEDOR == "claude":
    import anthropic

    _cliente = anthropic.Anthropic()
    _chamar = _perguntar_claude
else:
    from openai import OpenAI

    if PROVEDOR == "zai":
        _base = "https://api.z.ai/api/paas/v4"
        _modelo = os.environ.get("LLM_MODELO", "glm-4.7-flash")
        _chave = os.environ.get("ZAI_API_KEY")
    else:
        _base = os.environ["LLM_BASE_URL"]
        _modelo = os.environ["LLM_MODELO"]
        _chave = os.environ["LLM_CHAVE"]
    _cliente = OpenAI(api_key=_chave, base_url=_base)
    _chamar = _perguntar_openai


def perguntar(texto):
    historico.append({"role": "user", "content": texto})
    try:
        resposta_texto, conteudo = _chamar(historico)
    except Exception:
        historico.pop()
        raise
    if resposta_texto is None:
        historico.pop()
        return "Nao posso responder essa pergunta."
    historico.append({"role": "assistant", "content": conteudo})
    del historico[: max(0, len(historico) - 2 * MAX_TURNOS)]
    return resposta_texto.strip() or "(sem resposta)"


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
        except Exception as e:  # erros do SDK da Anthropic ou da OpenAI
            status = getattr(e, "status_code", None)
            if status == 429:
                msg = "limite de uso, tente em 1 min"
            elif status:
                msg = "API: " + str(status)
            else:
                msg = "sem conexao com a API"
            print("Erro:", repr(e))
            return self._enviar(502, {"erro": msg})

if __name__ == "__main__":
    if not TOKEN:
        print("Aviso: TOKEN_CARDPUTER vazio, qualquer um na rede pode usar.")
    print(f"Provedor: {PROVEDOR}. Servidor ponte em http://0.0.0.0:{PORTA}")
    HTTPServer(("0.0.0.0", PORTA), Handler).serve_forever()
