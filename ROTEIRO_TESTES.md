# Roteiro: testes de carga e estresse

Testar as três APIs (Node.js, Go, Python) do projeto e entregar os números para o artigo. Não é preciso alterar o código.

Repositório: https://github.com/FelipeFPicasso/Desenvolvimento-de-APIs-e-Testes-de-Desempenho
(o `README.md` explica como subir o ambiente)

## Endereços (todos via gateway, porta 8080)

| API | Base |
|---|---|
| Node.js | `/node` |
| Go | `/go` |
| Python | `/python` |

## Plano no JMeter

Um Thread Group, com HTTP Request Defaults (host e porta 8080) e Header Manager com `Content-Type: application/json`. Requisições em sequência:

| # | Requisição | Corpo | Esperado |
|---|---|---|---|
| 1 | `POST /{api}/users` | `{"name":"User ${__UUID()}","email":"${__UUID()}@test.com","user":"u${__threadNum}","password":"secret123"}` | 201 |
| 2 | `GET /{api}/users/${userId}` | | 200 |
| 3 | `PUT /{api}/users/${userId}` | mesmo formato, valores diferentes | 200 |
| 4 | `GET /{api}/users` | | 200 |
| 5 | `DELETE /{api}/users/${userId}` | | 204 |

- No POST, um JSON Extractor guarda o id (variável `userId`, expressão `$.id`).
- Response Assertion no código de resposta de cada requisição.
- O DELETE final mantém a tabela pequena; sem ele a listagem piora ao longo do teste.
- Loops infinitos, controlados pela duração do Thread Group.

## Testes

Uma API por vez, mesmas condições para as três.

1. **Carga:** 100 usuários, ramp-up 120 s, duração 180 s.
2. **Estresse:** 50, 100, 200, 400, 800 e 1600 usuários (60 s cada, ramp-up 20 s), parando quando o erro passar de ~5% ou o throughput cair. O ponto de saturação é onde o throughput para de crescer ou o erro passa de ~1%.
3. **Escala:** repetir o estresse com 1 réplica e com 3 réplicas (o README mostra como mudar), para comparar.

## Métricas (uma linha por API e por degrau)

| API | Usuários | Réplicas | Tempo médio (ms) | p95 (ms) | Throughput (req/s) | Erros (%) | CPU API (%) | Mem API (MB) |
|---|---|---|---|---|---|---|---|---|

Tempo médio, p95, throughput e erros vêm do Summary Report / Aggregate Report do JMeter. CPU e memória vêm do painel de containers do Docker Desktop durante o teste (média das réplicas da API); anote também o PostgreSQL.