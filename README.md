# CRP Info API - On-Demand Read-Through Cache

API em Python (FastAPI + SQLAlchemy + Playwright) com padrão **Read-Through Cache**.

## 💡 Como Funciona
1. Ao enviar uma consulta (`crp`, `cpf`, `cnpj` ou `nome`), a API busca primeiramente no banco de dados interno (Cache).
2. Se o registro **já existir no cache**, a resposta é retornada instantaneamente com `"fonte": "cache"`.
3. Se o registro **não existir no cache**, a API executa o scraper sob demanda no CFP (resolvendo o reCAPTCHA v3 dinamicamente), obtém as informações, **salva no banco interno** e retorna a resposta com `"fonte": "cfp_live"`.
4. Consultas subsequentes para o mesmo CRP/CPF/CNPJ serão atendidas direto pelo cache sem precisar consultar o CFP novamente.

---

## 🗄️ Suporte a Banco de Dados
A API utiliza **SQLAlchemy** e suporta tanto **SQLite** (padrão) quanto **PostgreSQL**.

Para utilizar PostgreSQL em produção, basta definir a variável de ambiente `DATABASE_URL`:
```bash
export DATABASE_URL="postgresql://usuario:senha@localhost:5432/crp_db"
```

---

## 🚀 Como Executar

```bash
cd /Users/jefersonsouza/Developments/crp-info
uvicorn main:app --reload --port 8000
```
Swagger UI disponível em: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 📌 Endpoints

### 1. Consultar CRP / CPF / CNPJ / Nome
`GET /consultar`

**Parâmetros de Query:**
- `crp`: Número do CRP (ex: `06/7218` ou `7218`)
- `cpf`: CPF do profissional
- `cnpj`: CNPJ da empresa
- `nome`: Nome ou Razão Social
- `regiao`: Código do CRP (ex: `06` para SP)
- `tipo`: `PF` (Pessoa Física) ou `PJ` (Pessoa Jurídica)
- `force_refresh`: `true` para ignorar o cache e buscar dados novos direto no CFP.

**Exemplo de Resposta (Cache Hit):**
```json
{
  "existe": true,
  "fonte": "cache",
  "total": 1,
  "resultados": [
    {
      "codigo": "S1Y7IahbRSQ86ayVBH%2FXXN7Yozs863SHYBAHsBW7lTI%3D",
      "tipo": "PF",
      "nome": "ABEL SILVA BORGES",
      "crp": "06/7218",
      "registro": "7218",
      "regiao": "06",
      "nomeregional": "06ª Região - SP",
      "situacao": "CANCELADO",
      "data_inscricao": "1990-01-01",
      "cpf": null,
      "cnpj": null,
      "detalhes": {
        "Nome": "ABEL SILVA BORGES",
        "nomeregional": "06ª Região - SP",
        "registro": "7218",
        "situacao": "CANCELADO",
        "dataInscricao": "1990-01-01"
      },
      "cached_at": "2026-08-11T09:02:15.123456+00:00"
    }
  ]
}
```

---

### 2. Estatísticas do Cache
`GET /cache/stats`

Retorna total de registros em cache, contagem PF/PJ e o backend de banco em uso.

---

### 3. Limpar Cache
`DELETE /cache/limpar`

Limpa os registros armazenados no banco de dados.

---

### 4. Listar Registros em Cache
`GET /profissionais`

Lista os profissionais atualmente cacheados com filtros de `tipo`, `regiao`, `situacao` e paginação.
