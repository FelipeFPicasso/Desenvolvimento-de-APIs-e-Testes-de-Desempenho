# Comparação de APIs de usuários: Node.js × Go × Python

Três APIs REST independentes (CRUD de `users`), com o mesmo contrato e o mesmo PostgreSQL, atrás de um gateway Nginx com balanceamento round-robin.

| Serviço | Stack | Schema no PostgreSQL |
|---|---|---|
| `node-api` | Node 22 + Express + pg | `node_api` |
| `go-api` | Go 1.25 + net/http + pgx | `go_api` |
| `python-api` | Python 3.12 + FastAPI + asyncpg (1 worker uvicorn) | `python_api` |

## Pré-requisitos

- Docker com Docker Compose v2.
- Git.

## Como subir

O ambiente inteiro sobe com um único comando. Os passos abaixo mudam só na instalação do Docker.

### Linux (Ubuntu/Debian)

```bash
# 1. Instalar o Docker Engine e o plugin Compose
#    (outras distribuições: https://docs.docker.com/engine/install/)
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER      # depois saia e entre na sessão de novo
docker compose version             # deve mostrar v2.x

# 2. Clonar o projeto
git clone https://github.com/FelipeFPicasso/Desenvolvimento-de-APIs-e-Testes-de-Desempenho.git
cd Desenvolvimento-de-APIs-e-Testes-de-Desempenho

# 3. Subir (3 réplicas de cada API + gateway + PostgreSQL)
docker compose up --build
```

Sem o `usermod`, use `sudo docker compose up --build`. Para rodar em segundo plano, acrescente `-d`.

### Windows 10/11

1. Instale o **Docker Desktop** (https://www.docker.com/products/docker-desktop/) com o backend **WSL 2**. Se o instalador pedir, ative o recurso "Virtual Machine Platform" (PowerShell como administrador: `wsl --install`) e reinicie o Windows.
2. Abra o Docker Desktop e espere o status **Engine running**.
3. Instale o **Git for Windows** e, no **Git Bash** (ou no PowerShell):

```bash
git clone https://github.com/FelipeFPicasso/Desenvolvimento-de-APIs-e-Testes-de-Desempenho.git
cd Desenvolvimento-de-APIs-e-Testes-de-Desempenho
docker compose up --build
```

### Depois de subir

A primeira execução demora, pois baixa as imagens e compila as APIs. Acompanhe com `docker compose ps`: os serviços devem ficar `healthy`. Para testar:

```bash
curl -i localhost:8080/go/health
```

Outro número de réplicas:

```bash
API_REPLICAS=5 docker compose up --build
docker compose restart gateway     # o Nginx resolve os endereços das réplicas ao iniciar
```

## Uso

O gateway fica em `http://localhost:8080`, com um prefixo por API: `/node/users`, `/go/users` e `/python/users`.

| Método | Rota | Descrição |
|---|---|---|
| `POST` | `/users` | cria um usuário |
| `GET` | `/users` | lista todos |
| `GET` | `/users/{id}` | consulta por ID |
| `PUT` | `/users/{id}` | atualiza |
| `DELETE` | `/users/{id}` | remove |

Campos de `users`: `id`, `name`, `email`, `user`, `password`.

```bash
curl -i -X POST localhost:8080/go/users -H 'Content-Type: application/json' \
  -d '{"name":"Ana","email":"ana@x.com","user":"ana","password":"123"}'
curl -i localhost:8080/go/users      # o header X-Upstream mostra a réplica que respondeu
```

Respostas: `201` (POST), `200` (GET e PUT), `204` (DELETE), `400` (dados ou ID inválidos) e `404` (não encontrado). A senha é gravada como hash SHA-256 e nunca é devolvida.

## Gateway: round-robin

O gateway é um Nginx (`gateway/nginx.conf`). O nome do serviço no Docker resolve para o IP de cada réplica e o Nginx distribui as requisições em sequência circular (round-robin, o padrão).

Escolhi esse algoritmo porque as réplicas são idênticas e sem estado (o estado fica no banco), as requisições têm custo parecido (uma consulta simples cada) e ele não acrescenta custo de coordenação. `least_conn` só compensaria com requisições de duração muito desigual, e `ip_hash` não faz sentido sem sessão. Conexões keepalive com as réplicas evitam reabrir conexões a cada requisição.

## Decisões de projeto

- Cada API usa o seu próprio schema no mesmo PostgreSQL e cria schema e tabela ao iniciar (`CREATE ... IF NOT EXISTS`). Um `pg_advisory_lock` evita corrida entre réplicas.
- Cada réplica é limitada a 1 CPU e 512 MB, e abre um pool de 10 conexões (`DB_POOL_SIZE`). O PostgreSQL roda com `max_connections=300`.
- A senha usa SHA-256 (e não bcrypt) para que o custo da criptografia não domine a comparação entre as stacks.
- O Python roda com 1 worker por contêiner, para escalar apenas por réplicas, como as outras.

## Ambiente de teste

O projeto foi desenvolvido e medido na máquina abaixo (os testes de carga e estresse foram feitos com o Apache JMeter 5.6.3, Java 8, rodando no mesmo computador).

| Item | Configuração |
|---|---|
| CPU | AMD Ryzen 7 5700X3D (8 núcleos, 16 threads) |
| Memória | 32 GB, 3200 MHz |
| Sistema | Windows 10 Pro |
| Contêineres | Docker Desktop 4.100.1 (WSL 2), Docker 29.9.3, Compose v5.7.1 |

Os resultados dependem do hardware, e o gerador de carga compartilha a máquina com o sistema.

## Comandos úteis

```bash
docker compose ps                  # estado dos contêineres
docker compose logs -f go-api      # logs de uma API
docker compose down                # parar
docker compose down -v             # parar e apagar o banco
```

## Problemas comuns

- **Porta ocupada (8080 ou 5432):** outro programa usa a porta. Pare-o, ou mude o lado esquerdo de `ports:` no `docker-compose.yml`.
- **`502 Bad Gateway` logo após subir:** as APIs ainda estão iniciando; espere ficarem `healthy` em `docker compose ps`.
- **Falha no build do `go-api`:** costuma ser rede (download dos módulos) ou versão do Go; confira que a imagem base é `golang:1.25-alpine`.