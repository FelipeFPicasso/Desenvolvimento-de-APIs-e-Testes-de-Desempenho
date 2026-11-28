# Comparação de APIs de usuários: Node.js × Go × Python

Três APIs REST independentes (CRUD de `users`), mesmo contrato, mesmo PostgreSQL, atrás de um gateway Nginx.

| Serviço | Stack | Schema no PostgreSQL |
|---|---|---|
| `node-api` | Node 22 + Express + pg | `node_api` |
| `go-api` | Go 1.24 + net/http + pgx | `go_api` |
| `python-api` | Python 3.12 + FastAPI + asyncpg (1 worker uvicorn) | `python_api` |

## Subir

```bash
docker compose up --build          # 3 réplicas de cada API + gateway + postgres
API_REPLICAS=5 docker compose up --build   # outro número de réplicas
```

Gateway em `http://localhost:8080`: `/node/users`, `/go/users`, `/python/users`.

```bash
curl -i -X POST localhost:8080/go/users -H 'Content-Type: application/json' \
  -d '{"name":"Ana","email":"ana@x.com","user":"ana","password":"123"}'
curl -i localhost:8080/go/users      # o header X-Upstream mostra a réplica que respondeu
```

Respostas: `201` (POST), `200` (GET/PUT), `204` (DELETE), `400` (dados/ID inválidos), `404` (não encontrado). A senha é gravada como SHA-256 e nunca é devolvida.