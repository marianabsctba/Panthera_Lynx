"""JSON completo e pacote de CSV (um arquivo por tabela, num ZIP).

CSV com ";" e BOM, que é como o Excel em português abre sem perguntar. Texto coletado é de
terceiros: célula que começa com =, +, -, @, tabulação ou retorno ganha um apóstrofo na frente
para não virar fórmula (injeção de CSV).
"""

import csv
import io
import json
import zipfile

PERIGOSOS = ("=", "+", "-", "@", "\t", "\r")


def celula(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "sim" if valor else "não"
    if isinstance(valor, (dict, list)):
        valor = json.dumps(valor, ensure_ascii=False, separators=(",", ":"))
    texto = str(valor)
    return "'" + texto if texto.startswith(PERIGOSOS) else texto


def _csv(cabecalho: list[str], linhas: list[list]) -> bytes:
    saida = io.StringIO()
    w = csv.writer(saida, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    w.writerow(cabecalho)
    for linha in linhas:
        w.writerow([celula(v) for v in linha])
    return ("﻿" + saida.getvalue()).encode("utf-8")


def gerar_json(dados: dict) -> bytes:
    return json.dumps(dados, ensure_ascii=False, indent=1, default=str).encode("utf-8")


def gerar_zip(dados: dict) -> bytes:
    nos = {n["id"]: n["rotulo"] for n in dados["grafo"]["nos"]}
    tabelas = {
        "achados.csv": (
            ["id", "coletor", "tipo", "fonte", "url", "titulo", "trecho", "conta", "publicada_em", "primeira_vez", "ultima_vez", "hash_conteudo"],
            [
                [a["id"], a["coletor"], a["tipo"], a["fonte"], a["url"], a["titulo"], a["trecho"], a["dados"].get("conta") or a["dados"].get("apelido"), a["dados"].get("publicada_em"), a["primeira_vez"], a["ultima_vez"], a["hash_conteudo"]]
                for a in dados["achados"]
            ],
        ),
        "linha_do_tempo.csv": (
            ["quando", "precisao_da_data", "tipo", "fonte", "conta", "titulo", "trecho", "url"],
            [[e["quando"], e["precisao"], e["tipo"], e["fonte"], e["conta"], e["titulo"], e["trecho"], e["url"]] for e in dados["linha_do_tempo"]],
        ),
        "ligacoes.csv": (
            ["de", "relacao", "para", "ocorrencias", "provas"],
            [[nos.get(a["de"], a["de"]), a["relacao"], nos.get(a["para"], a["para"]), a["peso"], " ".join(a["provas"])] for a in dados["grafo"]["arestas"]],
        ),
        "entidades.csv": (
            ["id", "tipo", "rotulo", "origem", "ligacoes", "ponte_entre_contas", "outros_alvos"],
            [[n["id"], n["tipo"], n["rotulo"], ",".join(n["origem"]), n["grau"], n.get("ponte", ""), ",".join(o["nome"] for o in n.get("outros_alvos", []))] for n in dados["grafo"]["nos"]],
        ),
        "alertas.csv": (
            ["id", "tipo", "titulo", "criado_em", "lido_em", "lido_por", "item", "prova"],
            [[a["id"], a["tipo"], a["titulo"], a["criado_em"], a["lido_em"], a["lido_por"], i["texto"], i["url"]] for a in dados["alertas"] for i in a["itens"]],
        ),
        "capturas.csv": (
            ["id", "url", "titulo", "nota", "operador", "capturada_em", "recebida_em", "imagem_sha256", "html_sha256", "hash_manifesto", "imagem_confere", "html_confere", "selo_confere"],
            [
                [c["id"], c["url"], c["titulo"], c["nota"], c["operador"], c["capturada_em"], c["recebida_em"], c["imagem_sha256"], c["html_sha256"], c["hash_manifesto"], c["conferencia"]["imagem"], c["conferencia"]["html"], c["conferencia"]["manifesto"]]
                for c in dados["capturas"]
            ],
        ),
        "auditoria.csv": (
            ["id", "quando", "operador", "acao", "detalhe", "hash"],
            [[r["id"], r["quando"], r["operador"], r["acao"], r["detalhe"], r["hash"]] for r in dados["auditoria"]],
        ),
    }
    r = dados["relatorio"]
    leia = (
        f"Panthera Lynx, relatório do alvo {dados['alvo']['id']}: {dados['alvo']['nome']}\r\n"
        f"Gerado em {r['gerado_em']} por {r['gerado_por']} (versão {r['versao']})\r\n"
        f"Hash dos dados (SHA-256 do conteúdo, igual no PDF e no JSON): {r['hash_dos_dados']}\r\n"
        f"Finalidade: {dados['alvo']['finalidade']}\r\n"
        f"Base legal: {dados['alvo']['base_legal_rotulo']}\r\n"
        "Arquivos em CSV com ponto e vírgula e UTF-8. Células que começavam com =, +, - ou @ ganharam um apóstrofo na frente.\r\n"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("LEIA-ME.txt", ("﻿" + leia).encode("utf-8"))
        for nome, (cab, linhas) in tabelas.items():
            z.writestr(nome, _csv(cab, linhas))
    return buf.getvalue()
