#!/usr/bin/env python3
"""
Radar de Licitações — coletor.

Busca no PNCP (Portal Nacional de Contratações Públicas) TODAS as contratações
com recebimento de propostas em aberto, marca as que se encaixam nas categorias
do config.json, guarda tudo em docs/dados/oportunidades.json (lido pelo painel,
onde dá para pesquisar qualquer serviço) e avisa no Telegram as novas das
categorias com "alertar": true.

Usa só a biblioteca padrão do Python (nada para instalar).

Uso:
  python coletor.py                    # coleta real no PNCP
  python coletor.py --amostra x.json   # testa os filtros com um arquivo local
  python coletor.py --sem-telegram     # coleta sem mandar alertas
"""
import argparse
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BASE = "https://pncp.gov.br/api/consulta/v1/contratacoes/proposta"
RAIZ = os.path.dirname(os.path.abspath(__file__))
ARQ_CONFIG = os.path.join(RAIZ, "config.json")
ARQ_DADOS = os.path.join(RAIZ, "docs", "dados", "oportunidades.json")
ARQ_ALERTADOS = os.path.join(RAIZ, "estado", "alertados.json")
BRT = timezone(timedelta(hours=-3))
SITUACOES_CANCELADAS = {2, 3}  # 2 = Revogada, 3 = Anulada


def log(msg):
    print(f"[{datetime.now(BRT):%H:%M:%S}] {msg}", flush=True)


def normalizar(txt):
    txt = unicodedata.normalize("NFKD", txt or "")
    txt = "".join(c for c in txt if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", txt.lower())


# ---------------------------------------------------------------- PNCP ----

def baixar_json(url, tentativas=5):
    espera = 3
    for n in range(1, tentativas + 1):
        try:
            req = urllib.request.Request(url, headers={
                "Accept": "application/json",
                "User-Agent": "RadarLicitacoes/1.0 (uso pessoal)",
            })
            with urllib.request.urlopen(req, timeout=90) as r:
                if r.status == 204:
                    return None
                corpo = r.read()
                return json.loads(corpo) if corpo.strip() else None
        except urllib.error.HTTPError as e:
            if e.code == 204:
                return None
            if e.code == 429:
                espera = max(espera, int(e.headers.get("Retry-After") or 0) or 20)
            elif e.code in (400, 404, 422):
                log(f"  PNCP recusou a consulta ({e.code}): {url}")
                return None
            log(f"  erro HTTP {e.code} (tentativa {n}/{tentativas})")
        except Exception as e:  # timeout, conexão, JSON quebrado
            log(f"  falha: {e.__class__.__name__}: {e} (tentativa {n}/{tentativas})")
        time.sleep(espera)
        espera = min(espera * 2, 60)
    raise RuntimeError(f"PNCP não respondeu depois de {tentativas} tentativas: {url}")


def buscar_pncp(cfg):
    data_final = (datetime.now(BRT) + timedelta(days=365)).strftime("%Y%m%d")
    ufs = cfg.get("ufs") or [None]
    registros, falhas = [], 0
    for mod in cfg["modalidades"]:
        for uf in ufs:
            pagina = 1
            while True:
                params = {"dataFinal": data_final, "codigoModalidadeContratacao": mod,
                          "pagina": pagina, "tamanhoPagina": 50}  # máximo aceito pelo PNCP
                if uf:
                    params["uf"] = uf
                url = BASE + "?" + urllib.parse.urlencode(params)
                try:
                    resp = baixar_json(url)
                except RuntimeError as e:
                    log(str(e))
                    falhas += 1
                    break
                if not resp or not resp.get("data"):
                    break
                registros.extend(resp["data"])
                total_pag = resp.get("totalPaginas") or 1
                log(f"modalidade {mod}{' ' + uf if uf else ''}: página {pagina}/{total_pag} "
                    f"({len(resp['data'])} registros)")
                if pagina >= total_pag or not resp.get("paginasRestantes"):
                    break
                pagina += 1
                time.sleep(1.0)  # o PNCP limita a quantidade de consultas por minuto (erro 429)
    return registros, falhas


# ------------------------------------------------- portais Paradigma ----
# Sistema S (Sesc RJ, Firjan SESI/SENAI etc.) segue regulamento próprio e não
# publica no PNCP. Vários usam a plataforma Paradigma, cuja lista de editais é
# pública (sem login). Cada portal fica configurado em "portais_paradigma".

PARADIGMA_EXCLUIR = re.compile(r"homolog|encerr|cancel|revog|desert|fracass|anulad|suspens|adjudic|conclu", re.I)


def _post_paradigma(base, metodo, corpo):
    req = urllib.request.Request(
        f"{base}/WebService/Servicos.asmx/{metodo}", data=corpo.encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8", "Accept": "application/json",
                 "User-Agent": "RadarLicitacoes/1.0 (uso pessoal)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read()).get("d")


def _data_net(s):
    m = re.search(r"-?\d+", s or "")
    if not m or int(m.group(0)) < 946684800000:  # antes de 2000 = vazio
        return None
    return datetime.fromtimestamp(int(m.group(0)) / 1000, BRT).isoformat(timespec="minutes")[:16]


def buscar_paradigma(portal):
    nome, base = portal["nome"], portal["base"].rstrip("/")
    agora = datetime.now(BRT)
    dto = {"nAnoFinalizacao": 0, "tmpTipoMuralProcesso": 2, "nCdModulo": 0, "nCdModalidade": 0,
           "nCdModalidadeFase": 0, "nCdTipoModalidade": 0, "tmpTipoMuralVisao": 0, "nCdSituacao": 0,
           "nCdTipoProcesso": 0, "nCdEmpresa": 0, "sNrProcesso": "", "nCdProcesso": 0, "sDsObjeto": "",
           "sDtPeriodoDe": "", "sDtPeriodoAte": "", "sOrdenarPor": "NCDPROCESSO", "sOrdenarPorDirecao": "DESC",
           "dtoPaginacao": {"nPaginaDe": 1, "nPaginaAte": portal.get("max_processos", 300)},
           "dtoIdioma": {"nCdIdioma": 1}}
    try:
        lista = _post_paradigma(base, "PesquisarProcessos", "{dtoProcesso:" + json.dumps(dto) + "}") or []
    except Exception as e:
        log(f"{nome}: não consegui ler o portal ({e})")
        return []
    dias = portal.get("dias_publicacao", 60)
    regs = []
    for x in lista:
        if PARADIGMA_EXCLUIR.search(x.get("sDsImagem") or ""):
            continue
        pub = _data_net(x.get("tDtInicial"))
        modal = (x.get("sNmModalidade") or "").strip()
        limite = 365 if "credenciamento" in modal.lower() else dias
        if not pub or parse_data(pub) < agora - timedelta(days=limite):
            continue
        enc = _data_net(x.get("tDtFinal"))
        if not enc:
          try:  # quando a lista não traz o prazo, ele vem no detalhe
            det = _post_paradigma(base, "PesquisarProcessoDetalhes", "{dtoProcesso:" + json.dumps({
                "nCdProcesso": x["nCdProcesso"], "nCdModulo": x.get("nCdModulo"), "nCdSituacao": x.get("nCdSituacao"),
                "sNrProcesso": x.get("sNrEdital"), "nCdEdital": x.get("nCdEdital"), "tmpTipoMuralProcesso": 2,
                "dtoIdioma": {"nCdIdioma": 1}}) + "}")
            det = det[0] if isinstance(det, list) else (det or {})
            enc = _data_net(det.get("tDtFinal")) or _data_net(det.get("tDtAberturaSessao"))
            time.sleep(0.2)
          except Exception:
            pass
        if enc and parse_data(enc) < agora:
            continue
        nr = (x.get("sNrEdital") or x.get("sNrProcessoDisplay") or "").strip()
        unidade = re.sub(r"^[\d./-]+\s*-\s*", "", (x.get("sNmEmpresa") or "").strip())  # tira o CNPJ do nome
        regs.append({
            "id": f"{portal['prefixo']}-{x['nCdProcesso']}",
            "o": re.sub(r"\s+", " ", (x.get("sDsObjeto") or "")).strip()[:700],
            "g": f"{portal.get('orgao', nome)} · {unidade}" if unidade else portal.get("orgao", nome),
            "uf": portal.get("uf", "RJ"),
            "md": f"{nome} · {modal or 'Processo'}",
            "e": enc,
            "p": pub,
            "n": nr,
            "f": nome,
            "lp": (f"{base}/Mural.aspx?" + urllib.parse.urlencode(
                {"nNmTela": "E", "sDsProcesso": nr, "nCdModulo": x.get("nCdModulo")}))
            if portal.get("link_direto", True) else f"{base}/Mural.aspx?nNmTela=E",
        })
    log(f"{nome}: {len(regs)} processos recentes em aberto")
    return regs


# ------------------------------------------------------------- filtros ----

def compilar_categorias(cfg):
    cats = []
    for c in cfg["categorias"]:
        cats.append({
            "nome": c["nome"],
            "alertar": c.get("alertar", True),
            "termos": [re.compile(t) for t in c.get("termos", [])],
            "excluir": [re.compile(t) for t in c.get("excluir", [])],
        })
    return cats


def classificar(texto_norm, cats):
    achou, termos = [], set()
    for c in cats:
        hits = [m.group(0) for p in c["termos"] for m in [p.search(texto_norm)] if m]
        if hits and not any(p.search(texto_norm) for p in c["excluir"]):
            achou.append(c["nome"])
            termos.update(h.strip() for h in hits)
    return achou, sorted(termos)


def link_pncp(reg):
    cnpj = (reg.get("orgaoEntidade") or {}).get("cnpj")
    ano, seq = reg.get("anoCompra"), reg.get("sequencialCompra")
    if cnpj and ano and seq:
        return f"https://pncp.gov.br/app/editais/{cnpj}/{ano}/{seq}"
    return None


def montar_item(reg, categorias, termos):
    """Formato compacto (o painel carrega milhares de itens)."""
    org = reg.get("orgaoEntidade") or {}
    uni = reg.get("unidadeOrgao") or {}
    objeto = re.sub(r"\s+", " ", (reg.get("objetoCompra") or "")).strip()
    item = {
        "id": reg.get("numeroControlePNCP"),
        "o": objeto[:700],
        "g": (org.get("razaoSocial") or org.get("razaosocial") or "").strip(),
        "m": uni.get("municipioNome"),
        "uf": uni.get("ufSigla"),
        "es": org.get("esferaId"),
        "md": reg.get("modalidadeNome"),
        "v": reg.get("valorTotalEstimado") or None,
        "e": (reg.get("dataEncerramentoProposta") or "")[:16] or None,
        "p": (reg.get("dataPublicacaoPncp") or "")[:16] or None,
        "n": f"{reg.get('numeroCompra') or ''}/{reg.get('anoCompra') or ''}",
        "lp": link_pncp(reg),
    }
    if reg.get("srp"):
        item["srp"] = 1
    if categorias:  # detalhes extras só para as que interessam à Precisa
        item.update({
            "c": categorias,
            "t": termos,
            "un": (uni.get("nomeUnidade") or "").strip(),
            "d": reg.get("modoDisputaNome"),
            "cp": re.sub(r"\s+", " ", (reg.get("informacaoComplementar") or "")).strip()[:600],
            "lo": reg.get("linkSistemaOrigem"),
            "pt": reg.get("usuarioNome"),
        })
    return {k: v for k, v in item.items() if v not in (None, "", [])}


def filtrar(registros, cfg):
    cats = compilar_categorias(cfg)
    vmin = cfg.get("valor_minimo") or 0
    encontrados = {}
    for reg in registros:
        if not reg.get("numeroControlePNCP"):
            continue
        if reg.get("situacaoCompraId") in SITUACOES_CANCELADAS:
            continue
        texto = normalizar((reg.get("objetoCompra") or "") + " " + (reg.get("informacaoComplementar") or ""))
        categorias, termos = classificar(texto, cats)
        valor = reg.get("valorTotalEstimado")
        if categorias and vmin and valor and valor < vmin:
            categorias, termos = [], []
        item = montar_item(reg, categorias, termos)
        if item["id"]:
            encontrados[item["id"]] = item
    return encontrados


# --------------------------------------------------------- persistência ----

def carregar_anterior(cfg):
    """Base da rodada anterior: arquivo local (cache do GitHub) ou o painel publicado."""
    if os.path.exists(ARQ_DADOS):
        try:
            with open(ARQ_DADOS, encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            log(f"base local ilegível: {e}")
    painel = cfg.get("painel_url") or os.environ.get("PAINEL_URL")
    if painel:
        try:
            return baixar_json(painel.rstrip("/") + "/dados/oportunidades.json", tentativas=2) or {}
        except Exception as e:
            log(f"não consegui ler a base publicada: {e}")
    return {}


def parse_data(s):
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", ""))
        return d if d.tzinfo else d.replace(tzinfo=BRT)
    except ValueError:
        return None


def mesclar(antigos, encontrados, cfg, agora):
    """Junta a coleta nova com a anterior. Guarda a data em que cada uma apareceu
    (selo NOVA no painel) e mantém por um tempo as da Precisa já encerradas."""
    vistos = {i["id"]: i.get("vi") for i in antigos}
    agora_s = agora.isoformat(timespec="minutes")
    itens = []
    for id_, item in encontrados.items():
        item["vi"] = vistos.get(id_) or agora_s
        itens.append(item)
    limite = agora - timedelta(days=cfg.get("dias_manter_encerradas", 45))
    for old in antigos:
        if old["id"] in encontrados or not old.get("c"):
            continue
        enc = parse_data(old.get("e"))
        if enc and limite <= enc < agora:
            itens.append(old)
    itens.sort(key=lambda i: i.get("e") or "9999")
    return itens


def salvar(itens, agora, falhas):
    os.makedirs(os.path.dirname(ARQ_DADOS), exist_ok=True)
    dados = {
        "atualizado_em": agora.isoformat(timespec="seconds"),
        "coleta_incompleta": falhas > 0,
        "total": len(itens),
        "itens": itens,
    }
    tmp = ARQ_DADOS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, ARQ_DADOS)


def carregar_alertados():
    if os.path.exists(ARQ_ALERTADOS):
        with open(ARQ_ALERTADOS, encoding="utf-8") as f:
            return json.load(f)
    return None


def salvar_alertados(alertados, agora):
    limite = (agora - timedelta(days=180)).isoformat()
    alertados = {k: v for k, v in alertados.items() if v >= limite}
    os.makedirs(os.path.dirname(ARQ_ALERTADOS), exist_ok=True)
    with open(ARQ_ALERTADOS, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(alertados.items())), f, ensure_ascii=False, indent=0)


# ------------------------------------------------------------- telegram ----

def fmt_valor(v):
    if not v:
        return "Não informado / sigiloso"
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def fmt_data(s):
    d = parse_data(s)
    return d.strftime("%d/%m/%Y às %H:%M") if d else "—"


def msg_item(item):
    e = html.escape
    objeto = item["o"]
    if len(objeto) > 450:
        objeto = objeto[:450].rsplit(" ", 1)[0] + "…"
    local = " / ".join(x for x in [item.get("m"), item.get("uf")] if x)
    links = []
    if item.get("lp"):
        links.append(f'<a href="{e(item["lp"])}">Edital no PNCP</a>')
    if item.get("lo"):
        links.append(f'<a href="{e(item["lo"])}">Portal da disputa</a>')
    linhas = [
        f"🔔 <b>{e(' + '.join(item.get('c', [])))}</b>",
        "",
        f"<b>{e(objeto)}</b>",
        "",
        f"🏛 {e(item.get('g') or '')}",
        f"📍 {e(local)}",
        f"📋 {e(item.get('md') or '')}{' · SRP' if item.get('srp') else ''}",
        f"💰 {fmt_valor(item.get('v'))}",
        f"⏰ Propostas até <b>{fmt_data(item.get('e'))}</b>",
    ]
    if links:
        linhas += ["", " · ".join(links)]
    return "\n".join(linhas)


def enviar_telegram(texto):
    token = os.environ.get("TELEGRAM_TOKEN")
    chat = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return False
    corpo = urllib.parse.urlencode({
        "chat_id": chat, "text": texto, "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode()
    for n in range(3):
        try:
            with urllib.request.urlopen(
                    f"https://api.telegram.org/bot{token}/sendMessage", corpo, timeout=30):
                return True
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(int(e.headers.get("Retry-After", 5)) + 1)
                continue
            log(f"Telegram recusou ({e.code}): {e.read()[:200]!r}")
            return False
        except Exception as e:
            log(f"Telegram falhou: {e}")
            time.sleep(3)
    return False


def alertar(itens, cfg, agora):
    """Avisa as oportunidades abertas das categorias com alertar=true que
    ainda não foram avisadas. Na primeira vez, só manda um resumo."""
    cats_alerta = {c["nome"] for c in cfg["categorias"] if c.get("alertar", True)}
    alvo = [i for i in itens if cats_alerta.intersection(i.get("c", []))
            and (parse_data(i.get("e")) or agora) >= agora]
    alertados = carregar_alertados()
    tem_telegram = bool(os.environ.get("TELEGRAM_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))
    painel = cfg.get("painel_url") or os.environ.get("PAINEL_URL") or ""
    link_painel = f'\n\n👉 <a href="{html.escape(painel)}">Abrir o painel</a>' if painel else ""
    agora_s = agora.isoformat(timespec="minutes")

    os.makedirs(os.path.dirname(ARQ_ALERTADOS), exist_ok=True)
    with open(os.path.join(os.path.dirname(ARQ_ALERTADOS), "LEIA.txt"), "w", encoding="utf-8") as f:
        f.write("Lista das licitações já avisadas no Telegram (para não repetir aviso).\n")

    if alertados is None:  # primeira execução com o Telegram configurado
        if not tem_telegram:
            log("Telegram ainda não configurado — o resumo inicial sai quando ele for configurado.")
            return
        alertados = {i["id"]: agora_s for i in alvo}
        nomes = ", ".join(sorted(cats_alerta))
        enviar_telegram(f"✅ <b>Radar de Licitações ativado!</b>\n\nAgora há <b>{len(alvo)}</b> licitações "
                        f"abertas de <b>{html.escape(nomes)}</b> no Brasil. A partir de agora eu aviso aqui "
                        f"cada nova que aparecer.\n\nPara outros serviços, pesquise no painel.{link_painel}")
        salvar_alertados(alertados, agora)
        return

    novos = [i for i in alvo if i["id"] not in alertados]
    log(f"{len(novos)} oportunidades novas para avisar")
    if not tem_telegram:
        log("Telegram não configurado — pulando alertas.")
        return  # não marca como avisadas: avisa quando o Telegram for configurado
    maximo = cfg.get("max_alertas_por_execucao", 25)
    for item in novos[:maximo]:
        if enviar_telegram(msg_item(item)):
            alertados[item["id"]] = agora_s
        time.sleep(1.1)
    if len(novos) > maximo:
        for item in novos[maximo:]:
            alertados[item["id"]] = agora_s
        enviar_telegram(f"➕ Mais <b>{len(novos) - maximo}</b> oportunidades novas nesta rodada.{link_painel}")
    salvar_alertados(alertados, agora)


# ---------------------------------------------------------------- main ----

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--amostra", help="arquivo JSON com registros no formato do PNCP (teste offline)")
    ap.add_argument("--sem-telegram", action="store_true")
    args = ap.parse_args()

    with open(ARQ_CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    agora = datetime.now(BRT)

    if args.amostra:
        with open(args.amostra, encoding="utf-8") as f:
            bruto = json.load(f)
        registros, falhas = (bruto.get("data", bruto) if isinstance(bruto, dict) else bruto), 0
    else:
        registros, falhas = buscar_pncp(cfg)
    log(f"{len(registros)} contratações com propostas abertas lidas do PNCP")

    if not registros and falhas:
        log("Nenhum dado obtido — mantendo a base anterior sem mudanças.")
        sys.exit(1)

    encontrados = filtrar(registros, cfg)
    if not args.amostra:
        cats = compilar_categorias(cfg)
        portais = [p for p in cfg.get("portais_paradigma", []) if p.get("ativo", True)]
        for it in (r for p in portais for r in buscar_paradigma(p)):
            c, t = classificar(normalizar(it["o"]), cats)
            if c:
                it.update({"c": c, "t": t, "un": it["g"]})
            encontrados[it["id"]] = it
    log(f"{len(encontrados)} abertas; {sum(1 for i in encontrados.values() if i.get('c'))} nas categorias da Precisa")

    anterior = carregar_anterior(cfg)
    itens = mesclar(anterior.get("itens", []), encontrados, cfg, agora)
    salvar(itens, agora, falhas)
    log(f"base salva: {len(itens)} oportunidades, {os.path.getsize(ARQ_DADOS) / 1e6:.1f} MB")

    if not args.sem_telegram:
        alertar(itens, cfg, agora)


if __name__ == "__main__":
    main()
