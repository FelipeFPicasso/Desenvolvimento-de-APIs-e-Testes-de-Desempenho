# Comparação de APIs de usuários: Node.js × Go × Python

Projeto desenvolvido para comparar o desempenho de três APIs REST com as mesmas funcionalidades de CRUD de usuários, utilizando diferentes linguagens e frameworks.

As três APIs utilizam o mesmo PostgreSQL e seguem o mesmo contrato. As requisições passam por um gateway Nginx, que distribui a carga entre as réplicas utilizando o algoritmo round-robin.

| Serviço | Tecnologias | Schema |
|---|---|---|
| `node-api` | Node.js 22, Express e pg | `node_api` |
| `go-api` | Go 1.25, net/http e pgx | `go_api` |
| `python-api` | Python 3.12, FastAPI e asyncpg | `python_api` |

## Pré-requisitos

- Docker com Docker Compose v2.
- Git.

## Como executar

O ambiente completo pode ser iniciado com um único comando. Basta seguir os passos de acordo com o sistema operacional.

### Linux (Ubuntu/Debian)

**1. Instale o Docker e o Compose:**

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
```

Depois, encerre e inicie novamente a sessão.

**2. Baixe o projeto:**

```bash
git clone https://github.com/FelipeFPicasso/Desenvolvimento-de-APIs-e-Testes-de-Desempenho.git
cd Desenvolvimento-de-APIs-e-Testes-de-Desempenho
```

**3. Inicie o ambiente:**

```bash
docker compose up --build
```

Esse comando inicia o PostgreSQL, o gateway e três réplicas de cada API.

Para executar em segundo plano, adicione `-d` ao comando.

### Windows 10/11

**1. Instale o [Docker Desktop](https://www.docker.com/products/docker-desktop/)** com suporte ao WSL 2 e aguarde o status *Engine running*.

**2. Instale o Git for Windows.**

**3. Abra o PowerShell ou Git Bash e execute:**

```bash
git clone https://github.com/FelipeFPicasso/Desenvolvimento-de-APIs-e-Testes-de-Desempenho.git
cd Desenvolvimento-de-APIs-e-Testes-de-Desempenho
docker compose up --build
```

## Testando as APIs

Após a inicialização, o gateway estará disponível em `http://localhost:8080`.

Para verificar se uma API está funcionando:

```bash
curl -i localhost:8080/go/health
```

Também é possível conferir o estado dos contêineres:

```bash
docker compose ps
```

Aguarde até que os serviços estejam saudáveis (*healthy*).

### Rotas disponíveis

Cada API possui seu próprio prefixo:

- `/node/users`
- `/go/users`
- `/python/users`

Todas oferecem as mesmas operações:

| Método | Rota | Descrição |
|---|---|---|
| `POST` | `/users` | Criar usuário |
| `GET` | `/users` | Listar usuários |
| `GET` | `/users/{id}` | Buscar por ID |
| `PUT` | `/users/{id}` | Atualizar usuário |
| `DELETE` | `/users/{id}` | Remover usuário |

Os campos de usuário são `id`, `name`, `email`, `user` e `password`.

**Exemplo de uso:**

```bash
curl -i -X POST localhost:8080/go/users \
  -H 'Content-Type: application/json' \
  -d '{"name":"Ana","email":"ana@x.com","user":"ana","password":"123"}'

curl -i localhost:8080/go/users
```

O header `X-Upstream` identifica qual réplica respondeu à requisição.

As respostas seguem os seguintes códigos HTTP:

- `201`: usuário criado.
- `200`: consulta ou atualização realizada.
- `204`: usuário removido.
- `400`: dados ou ID inválidos.
- `404`: usuário não encontrado.

As senhas são armazenadas como hash SHA-256 e não são retornadas nas consultas.

## Balanceamento de carga

O Nginx distribui as requisições entre as réplicas utilizando round-robin, alternando entre elas a cada nova requisição.

Essa estratégia foi escolhida porque todas as réplicas são iguais, não mantêm estado próprio e realizam operações de custo semelhante. Assim, não é necessário adicionar mecanismos de coordenação mais complexos.

As conexões keepalive também são utilizadas para reduzir o custo de abertura de novas conexões.

É possível alterar a quantidade de réplicas:

```bash
API_REPLICAS=5 docker compose up --build
docker compose restart gateway
```

## Decisões de projeto

- Cada API utiliza um schema próprio no mesmo PostgreSQL.
- Os schemas e as tabelas são criados automaticamente na inicialização.
- Um `pg_advisory_lock` evita conflitos durante a inicialização das réplicas.
- Cada réplica possui limite de 1 CPU e 512 MB de memória.
- Cada API utiliza um pool de 10 conexões com o banco.
- O PostgreSQL utiliza `max_connections=300`.
- O SHA-256 foi escolhido para evitar que o custo do hash de senhas influencie significativamente a comparação de desempenho.
- O Python utiliza apenas um worker por contêiner, mantendo o escalonamento baseado em réplicas.

## Ambiente de testes

Os testes de carga e estresse foram realizados com Apache JMeter 5.6.3 e Java 8, na mesma máquina utilizada para executar os serviços.

| Item | Configuração |
|---|---|
| Processador | AMD Ryzen 7 5700X3D |
| Memória | 32 GB DDR4 3200 MHz |
| Sistema operacional | Windows 10 Pro |
| Docker Desktop | 4.100.1 |
| Docker Engine | 29.9.3 |
| Docker Compose | 5.7.1 |

Os resultados podem variar conforme o hardware utilizado, já que os serviços e o JMeter compartilham os recursos da máquina.

## Comandos úteis

```bash
docker compose ps                 # Verificar contêineres
docker compose logs -f go-api     # Acompanhar logs de uma API
docker compose down               # Parar o ambiente
docker compose down -v            # Parar e remover os dados do banco
```

## Problemas comuns

- **Porta ocupada:** verifique se outro programa está utilizando as portas 8080 ou 5432. Se necessário, altere as portas no `docker-compose.yml`.
- **502 Bad Gateway:** as APIs podem ainda estar iniciando. Aguarde até que fiquem `healthy`.
- **Falha no build do Go:** verifique a conexão com a internet e a imagem base `golang:1.25-alpine`.