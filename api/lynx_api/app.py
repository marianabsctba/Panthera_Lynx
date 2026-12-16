import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .banco import Base, FabricaDeSessao, motor
from .retencao import apagar_vencidos
from .rotas import alertas, alvos, analise, auditoria, capturas, coletas, relatorios, sessao
from .trabalhador import laco

ESTATICO = Path(__file__).parent / "estatico"
CONSOLE = ESTATICO / "console"


@asynccontextmanager
async def ciclo(_: FastAPI):
    Base.metadata.create_all(motor)
    with FabricaDeSessao() as s:
        apagar_vencidos(s)
    parar = asyncio.Event()
    tarefa = asyncio.create_task(laco(parar)) if config.TRABALHADOR_EMBUTIDO else None
    yield
    if tarefa:
        parar.set()
        await tarefa


app = FastAPI(title="Panthera Lynx", lifespan=ciclo, docs_url=None, redoc_url=None)
app.include_router(sessao.rota)
app.include_router(alvos.rota)
app.include_router(auditoria.rota)
app.include_router(coletas.rota)
app.include_router(capturas.rota)
app.include_router(analise.rota)
app.include_router(alertas.rota)
app.include_router(relatorios.rota)
app.mount("/estatico", StaticFiles(directory=ESTATICO), name="estatico")


@app.middleware("http")
async def cabecalhos(request: Request, chamar):
    resposta = await chamar(request)
    resposta.headers["X-Content-Type-Options"] = "nosniff"
    resposta.headers["Referrer-Policy"] = "no-referrer"
    resposta.headers["X-Frame-Options"] = "DENY"
    # Rota que define a própria política (o download do HTML capturado usa sandbox) fica com a dela.
    resposta.headers.setdefault("Content-Security-Policy", (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    ))
    if request.url.path.startswith("/api/"):
        resposta.headers["Cache-Control"] = "no-store"
    return resposta


@app.get("/{caminho:path}", include_in_schema=False)
def console(caminho: str):
    if caminho.startswith("api/"):
        return HTMLResponse(status_code=404)
    indice = CONSOLE / "index.html"
    if not indice.exists():
        return HTMLResponse("<p>Console ainda não construída: rode <code>npm run construir</code> na pasta web.</p>", status_code=503)
    return FileResponse(indice)
