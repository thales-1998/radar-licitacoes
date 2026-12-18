"""Gera uma amostra no formato do PNCP para testar filtros e painel sem internet."""
import json, random, sys
from datetime import datetime, timedelta

random.seed(7)
hoje = datetime(2026, 12, 18, 10, 0)

casos = [
    # (objeto, deve_bater)
    ("Contratação de empresa especializada para prestação de serviços de manutenção preventiva e corretiva em aparelhos de ar-condicionado tipo split, com fornecimento de peças", True),
    ("Registro de preços para aquisição de condicionadores de ar tipo split inverter 12.000 a 60.000 BTUs", True),
    ("Serviços de manutenção do sistema de climatização (chillers, fancoils e self contained) do edifício sede, incluindo elaboração de PMOC", True),
    ("Contratação de serviço de limpeza e higienização de dutos de ar condicionado central do Hospital Regional", True),
    ("Manutenção predial preventiva e corretiva com fornecimento de materiais e mão de obra", True),
    ("Obras de reforma e ampliação da Escola Municipal Professora Ana Lúcia", True),
    ("Fornecimento e instalação de divisórias, forro de gesso e portas de vidro temperado no anexo administrativo", True),
    ("Serviços de serralheria para confecção de grades e portões", True),
    ("Manutenção de veículos da frota oficial, incluindo sistema de ar-condicionado automotivo", False),
    ("Aquisição de gêneros alimentícios e refrigerantes para a merenda escolar", False),
    ("Contratação de mão de obra terceirizada de limpeza e conservação", False),
    ("Obras de pavimentação asfáltica em vias urbanas", False),
    ("Aquisição de material de expediente", False),
    ("Serviços de exaustão e limpeza de coifas da cozinha industrial do restaurante universitário", True),
    ("Locação de veículos com motorista", False),
    ("Aquisição de câmara fria para armazenamento de vacinas", True),
    ("Serviços comuns de engenharia para manutenção das instalações elétricas", True),
    ("Aquisição de produtos de limpeza", False),
    ("Serviço de limpeza e higienização da rede de dutos do sistema de ar condicionado central, conforme NBR 13971", True),
    ("Execução de rede de dutos de esgoto e drenagem pluvial", False),
    ("Manutenção de dutos e fancoils do sistema de climatização do Fórum", True),
]
orgaos = [("00394460000141", "MINISTÉRIO DA FAZENDA", "F", "Brasília", "DF"),
          ("02773120000150", "TRIBUNAL DE JUSTIÇA DO ESTADO DE GOIÁS", "E", "Goiânia", "GO"),
          ("42498733000148", "MUNICÍPIO DE NITERÓI", "M", "Niterói", "RJ"),
          ("07954480000179", "EMPRESA BRASILEIRA DE SERVIÇOS HOSPITALARES", "F", "Vitória", "ES"),
          ("88630413000109", "PREFEITURA MUNICIPAL DE CANOAS", "M", "Canoas", "RS"),
          ("46395000000139", "PREFEITURA DE SÃO PAULO", "M", "São Paulo", "SP")]
mods = [(6, "Pregão - Eletrônico"), (4, "Concorrência - Eletrônica"), (8, "Dispensa"), (6, "Pregão - Eletrônico")]

dados = []
for i, (obj, _) in enumerate(casos):
    cnpj, nome, esf, mun, uf = random.choice(orgaos)
    mid, mnome = random.choice(mods)
    pub = hoje - timedelta(days=random.randint(0, 20))
    enc = hoje + timedelta(days=random.choice([1, 2, 4, 6, 9, 13, 20, 33]), hours=random.randint(0, 6))
    dados.append({
        "numeroControlePNCP": f"{cnpj}-1-{i+1:06d}/2026", "numeroCompra": f"9{i:04d}", "anoCompra": 2026,
        "sequencialCompra": 100 + i, "processo": f"23000.{i:06d}/2026", "modalidadeId": mid, "modalidadeNome": mnome,
        "modoDisputaNome": "Aberto", "situacaoCompraId": 1, "situacaoCompraNome": "Divulgada no PNCP",
        "objetoCompra": obj, "informacaoComplementar": "", "srp": "Registro de preços" in obj,
        "valorTotalEstimado": random.choice([0.0, 18500.0, 92340.5, 245000.0, 1380000.0, 4720000.0]),
        "dataAberturaProposta": pub.isoformat(), "dataEncerramentoProposta": enc.isoformat(),
        "dataPublicacaoPncp": pub.isoformat(),
        "orgaoEntidade": {"cnpj": cnpj, "razaoSocial": nome, "esferaId": esf, "poderId": "E"},
        "unidadeOrgao": {"nomeUnidade": "UNIDADE GESTORA", "municipioNome": mun, "ufSigla": uf},
        "usuarioNome": "Compras.gov.br", "linkSistemaOrigem": "https://www.gov.br/compras/",
    })
# uma revogada que bateria — deve ser ignorada
d = dict(dados[0]); d["numeroControlePNCP"] = "X-REVOGADA"; d["situacaoCompraId"] = 2; dados.append(d)

json.dump({"data": dados}, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
print(json.dumps([c[1] for c in casos]))
