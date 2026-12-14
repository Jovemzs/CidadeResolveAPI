"""Cabeçalhos de segurança em todas as respostas, inclusive as de erro."""

from starlette.types import ASGIApp, Message, Receive, Scope, Send

# O site usa: Leaflet (unpkg), mapas do OpenStreetMap, fontes do Google, ViaCEP e
# fotos privadas exibidas como blob:. Nada além disso é carregado.
CSP_SITE = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' https://unpkg.com",
        # 'unsafe-inline' só para estilo: o Leaflet e as barras do painel usam style="".
        "style-src 'self' 'unsafe-inline' https://unpkg.com https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com",
        "img-src 'self' data: blob: https://tile.openstreetmap.org https://*.tile.openstreetmap.org https://unpkg.com",
        "connect-src 'self' https://viacep.com.br",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)

# O Swagger (/docs) e o ReDoc carregam scripts de CDN e scripts inline: ficam sem CSP
# própria, mas com os demais cabeçalhos.
CAMINHOS_DOCUMENTACAO = ("/docs", "/redoc")

CABECALHOS_FIXOS = {
    b"x-content-type-options": b"nosniff",
    b"x-frame-options": b"DENY",
    b"referrer-policy": b"strict-origin-when-cross-origin",
    # Localização só pelo próprio site (botão "usar minha localização"); o resto, desligado.
    b"permissions-policy": b"geolocation=(self), camera=(), microphone=(), payment=(), usb=()",
    b"cross-origin-opener-policy": b"same-origin",
}
HSTS = b"max-age=31536000; includeSubDomains"


class CabecalhosDeSeguranca:
    def __init__(self, app: ASGIApp, hsts: bool):
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        caminho = scope.get("path", "")
        com_csp = not caminho.startswith(CAMINHOS_DOCUMENTACAO)

        async def enviar(mensagem: Message) -> None:
            if mensagem["type"] == "http.response.start":
                existentes = {nome.lower() for nome, _ in mensagem.get("headers", [])}
                extras = [(n, v) for n, v in CABECALHOS_FIXOS.items() if n not in existentes]
                if com_csp and b"content-security-policy" not in existentes:
                    extras.append((b"content-security-policy", CSP_SITE.encode()))
                if self.hsts:
                    extras.append((b"strict-transport-security", HSTS))
                mensagem["headers"] = list(mensagem.get("headers", [])) + extras
            await send(mensagem)

        await self.app(scope, receive, enviar)
