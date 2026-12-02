import os
import json
from datetime import datetime, timezone
from sqlalchemy import create_engine, Column, String, DateTime, Text, Index, func
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./crp_cache.db")

if DATABASE_URL.startswith("sqlite:///"):
    path = DATABASE_URL.replace("sqlite:///", "")
    dir_name = os.path.dirname(path)
    if dir_name:
        os.makedirs(dir_name, exist_ok=True)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class CRPCache(Base):
    __tablename__ = "crp_cache"

    codigo = Column(String, primary_key=True, index=True)
    tipo = Column(String, index=True)
    nome = Column(String, index=True)
    regiao = Column(String, index=True)
    nomeregional = Column(String)
    registro = Column(String, index=True)
    crp_completo = Column(String, index=True)
    situacao = Column(String, index=True)
    data_inscricao = Column(String)
    cpf = Column(String, index=True, nullable=True)
    cnpj = Column(String, index=True, nullable=True)
    detalhes_json = Column(Text, nullable=True)
    cached_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

Index("idx_crp_lookup", CRPCache.registro, CRPCache.regiao)
Index("idx_crp_full", CRPCache.crp_completo)

def init_db():
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def save_to_cache(db_session, data: dict):
    codigo = data.get("codigo")
    if not codigo:
        return None

    registro = str(data.get("registro", "")).strip()
    regiao = str(data.get("regiao", "")).strip()
    crp_comp = f"{regiao.zfill(2)}/{registro}" if regiao and registro else registro

    detalhes = data.get("detalhes")
    detalhes_str = json.dumps(detalhes, ensure_ascii=False) if detalhes else None

    obj = db_session.query(CRPCache).filter(CRPCache.codigo == codigo).first()

    if not obj:
        obj = CRPCache(
            codigo=codigo,
            tipo=data.get("tipo", "PF"),
            nome=data.get("Nome") or data.get("nome"),
            regiao=regiao.zfill(2) if regiao else "",
            nomeregional=data.get("nomeregional"),
            registro=registro,
            crp_completo=crp_comp,
            situacao=data.get("situacao"),
            data_inscricao=data.get("dataInscricao") or data.get("data_inscricao"),
            cpf=data.get("cpf"),
            cnpj=data.get("cnpj"),
            detalhes_json=detalhes_str,
            cached_at=datetime.now(timezone.utc)
        )
        db_session.add(obj)
    else:
        obj.tipo = data.get("tipo", obj.tipo)
        obj.nome = data.get("Nome") or data.get("nome") or obj.nome
        obj.regiao = regiao.zfill(2) if regiao else obj.regiao
        obj.nomeregional = data.get("nomeregional") or obj.nomeregional
        obj.registro = registro or obj.registro
        obj.crp_completo = crp_comp or obj.crp_completo
        obj.situacao = data.get("situacao") or obj.situacao
        obj.data_inscricao = data.get("dataInscricao") or data.get("data_inscricao") or obj.data_inscricao
        if data.get("cpf"):
            obj.cpf = data.get("cpf")
        if data.get("cnpj"):
            obj.cnpj = data.get("cnpj")
        if detalhes_str:
            obj.detalhes_json = detalhes_str
        obj.updated_at = datetime.now(timezone.utc)

    db_session.commit()
    db_session.refresh(obj)
    return obj

def search_cache(db_session, crp: str = None, cpf: str = None, cnpj: str = None, nome: str = None, regiao: str = None, tipo: str = None):
    query = db_session.query(CRPCache)

    if tipo:
        query = query.filter(CRPCache.tipo == tipo.upper())

    if crp:
        crp_clean = crp.replace(".", "").replace("-", "").strip()
        if "/" in crp_clean:
            reg, regis = crp_clean.split("/", 1)
            reg_fmt = reg.zfill(2)
            regis_clean = regis.lstrip("0") or "0"
            query = query.filter(
                (CRPCache.regiao == reg_fmt) &
                ((func.ltrim(CRPCache.registro, "0") == regis_clean) | (CRPCache.registro == regis))
            )
        else:
            crp_unpadded = crp_clean.lstrip("0") or "0"
            query = query.filter(
                (func.ltrim(CRPCache.registro, "0") == crp_unpadded) |
                (CRPCache.registro == crp_clean) |
                (CRPCache.crp_completo == crp_clean)
            )

    if cpf:
        cpf_clean = cpf.replace(".", "").replace("-", "").strip()
        query = query.filter(CRPCache.cpf == cpf_clean)

    if cnpj:
        cnpj_clean = cnpj.replace(".", "").replace("-", "").replace("/", "").strip()
        query = query.filter(CRPCache.cnpj == cnpj_clean)

    if nome:
        query = query.filter(CRPCache.nome.ilike(f"%{nome}%"))

    if regiao:
        query = query.filter(CRPCache.regiao == regiao.zfill(2))

    return query.all()

def cache_stats(db_session):
    total = db_session.query(CRPCache).count()
    pf_count = db_session.query(CRPCache).filter(CRPCache.tipo == "PF").count()
    pj_count = db_session.query(CRPCache).filter(CRPCache.tipo == "PJ").count()
    return {
        "total_cached": total,
        "pessoa_fisica": pf_count,
        "pessoa_juridica": pj_count,
        "database_backend": DATABASE_URL.split("://")[0]
    }
