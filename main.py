from fastapi import FastAPI, Depends, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from contextlib import asynccontextmanager
from typing import Optional
import json

from database import init_db, get_db, search_cache, save_to_cache, cache_stats, CRPCache
from scraper import CFPScraper

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(
    title="CRP Info API - On-Demand Cache",
    description="API para verificação de CRP/CPF/CNPJ com sistema de cache read-through integrado ao CFP",
    version="2.0.0",
    lifespan=lifespan
)

origins = [
    "http://177.101.139.151",
    "https://177.101.139.151",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"https?://([a-zA-Z0-9-]+\.)*prontuare\.com",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def read_root(db: Session = Depends(get_db)):
    return {
        "api": "CRP Info API",
        "version": "2.0.0",
        "modo": "on-demand cache",
        "estatisticas_cache": cache_stats(db)
    }

@app.get("/consultar")
async def consultar(
    crp: Optional[str] = Query(None, description="Número do CRP ou no formato UF/Registro (ex: 06/7218)"),
    cpf: Optional[str] = Query(None, description="CPF do profissional"),
    cnpj: Optional[str] = Query(None, description="CNPJ da pessoa jurídica"),
    nome: Optional[str] = Query(None, description="Nome ou razão social"),
    regiao: Optional[str] = Query(None, description="Código da região/UF (ex: 06 para SP)"),
    tipo: Optional[str] = Query("PF", description="PF para Pessoa Física, PJ para Pessoa Jurídica"),
    force_refresh: bool = Query(False, description="Se True, ignora o cache e busca dados atualizados no CFP"),
    db: Session = Depends(get_db)
):
    if not (crp or cpf or cnpj or nome or regiao):
        raise HTTPException(status_code=400, detail="Informe ao menos um parâmetro para consulta (crp, cpf, cnpj, nome ou regiao).")

    fonte = "cache"
    encontrados = []

    if not force_refresh:
        encontrados = search_cache(db, crp=crp, cpf=cpf, cnpj=cnpj, nome=nome, regiao=regiao, tipo=tipo)

    if not encontrados:
        fonte = "cfp_live"
        scraper = CFPScraper()
        try:
            await scraper.start()
            registro_candidates = [crp or ""]
            if crp and "/" in crp:
                reg_part, regis_part = crp.strip().split("/", 1)
                reg_fmt = reg_part.strip().zfill(2)
                regis_clean = regis_part.strip()
                if regis_clean.isdigit():
                    unpadded = regis_clean.lstrip("0") or "0"
                    registro_candidates = [f"{reg_fmt}/{regis_clean}"]
                    for candidate in (f"{reg_fmt}/{unpadded}", f"{reg_fmt}/{unpadded.zfill(5)}" if len(unpadded) < 5 else None):
                        if candidate and candidate not in registro_candidates:
                            registro_candidates.append(candidate)

            raw_results = []
            for candidate in registro_candidates:
                raw_results = await scraper.search_cfp(
                    tipo=tipo,
                    regiao=regiao or "",
                    nome=nome or "",
                    cpf=cpf or "",
                    cnpj=cnpj or "",
                    registro=candidate
                )
                if raw_results:
                    break

            for item in raw_results:
                codigo = item.get("codigo")
                if codigo:
                    details = await scraper.get_details(codigo)
                    if details:
                        item["detalhes"] = details
                save_to_cache(db, item)

            encontrados = search_cache(db, crp=crp, cpf=cpf, cnpj=cnpj, nome=nome, regiao=regiao, tipo=tipo)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=503, detail="Consulta ao conselho temporariamente indisponível.")
        finally:
            await scraper.stop()

    resultados = []
    for item in encontrados:
        detalhes = json.loads(item.detalhes_json) if item.detalhes_json else None
        resultados.append({
            "codigo": item.codigo,
            "tipo": item.tipo,
            "nome": item.nome,
            "crp": item.crp_completo,
            "registro": item.registro,
            "regiao": item.regiao,
            "nomeregional": item.nomeregional,
            "situacao": item.situacao,
            "data_inscricao": item.data_inscricao,
            "cpf": item.cpf,
            "cnpj": item.cnpj,
            "detalhes": detalhes,
            "cached_at": item.cached_at.isoformat() if item.cached_at else None,
            "updated_at": item.updated_at.isoformat() if item.updated_at else None
        })

    return {
        "existe": len(resultados) > 0,
        "fonte": fonte if len(resultados) > 0 else "nenhum_resultado",
        "total": len(resultados),
        "resultados": resultados
    }

@app.get("/profissionais")
def listar_profissionais(
    tipo: Optional[str] = Query(None),
    regiao: Optional[str] = Query(None),
    situacao: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    query = db.query(CRPCache)
    if tipo:
        query = query.filter(CRPCache.tipo == tipo.upper())
    if regiao:
        query = query.filter(CRPCache.regiao == regiao.zfill(2))
    if situacao:
        query = query.filter(CRPCache.situacao.ilike(f"%{situacao}%"))

    total = query.count()
    items = query.offset(offset).limit(limit).all()

    resultados = []
    for item in items:
        detalhes = json.loads(item.detalhes_json) if item.detalhes_json else None
        resultados.append({
            "codigo": item.codigo,
            "tipo": item.tipo,
            "nome": item.nome,
            "crp": item.crp_completo,
            "registro": item.registro,
            "regiao": item.regiao,
            "nomeregional": item.nomeregional,
            "situacao": item.situacao,
            "data_inscricao": item.data_inscricao,
            "cpf": item.cpf,
            "cnpj": item.cnpj,
            "detalhes": detalhes
        })

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "resultados": resultados
    }

@app.get("/profissionais/{codigo}")
async def obter_profissional(codigo: str, db: Session = Depends(get_db)):
    obj = db.query(CRPCache).filter(CRPCache.codigo == codigo).first()
    if not obj:
        scraper = CFPScraper()
        try:
            await scraper.start()
            details = await scraper.get_details(codigo)
            if details:
                obj = save_to_cache(db, details)
        finally:
            await scraper.stop()

    if not obj:
        raise HTTPException(status_code=404, detail="Profissional não encontrado.")

    detalhes = json.loads(obj.detalhes_json) if obj.detalhes_json else None
    return {
        "codigo": obj.codigo,
        "tipo": obj.tipo,
        "nome": obj.nome,
        "crp": obj.crp_completo,
        "registro": obj.registro,
        "regiao": obj.regiao,
        "nomeregional": obj.nomeregional,
        "situacao": obj.situacao,
        "data_inscricao": obj.data_inscricao,
        "cpf": obj.cpf,
        "cnpj": obj.cnpj,
        "detalhes": detalhes
    }

@app.get("/cache/stats")
def obter_stats_cache(db: Session = Depends(get_db)):
    return cache_stats(db)

@app.delete("/cache/limpar")
def limpar_cache(db: Session = Depends(get_db)):
    count = db.query(CRPCache).delete()
    db.commit()
    return {"status": "sucesso", "registros_removidos": count}
