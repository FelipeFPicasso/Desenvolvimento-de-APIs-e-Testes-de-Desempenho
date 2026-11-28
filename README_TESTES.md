# Como executar os testes de carga

Este documento explica como preparar e executar os testes de carga das tres APIs
e como medir CPU e memoria durante os testes.

## Requisitos

- Docker Desktop e Docker Compose
- Apache JMeter 5.6.3 ou superior
- Python 3
- Pelo menos 16 GB de memoria RAM (o modo de estresse pode exigir mais)

O JMeter precisa estar disponivel no `PATH`. No Windows, adicione o diretorio
`apache-jmeter-5.6.3/bin` a variavel `PATH` e confirme com:

```powershell
jmeter -n -v
```

## Subir o ambiente

Na raiz do projeto:

```bash
docker compose up --build
```

Confirme que o gateway esta disponivel em `http://localhost:8080`. Para usar tres
instancias de cada API:

```bash
docker compose up --build --scale node-api=3 --scale go-api=3 --scale python-api=3
```

## Plano de carga

Cada usuario virtual deve repetir a mesma sequencia de operacoes:

1. Criar um usuario com `POST /{api}/users`.
2. Ler o ID retornado.
3. Consultar o usuario com `GET /{api}/users/{id}`.
4. Atualizar o usuario com `PUT /{api}/users/{id}`.
5. Listar todos os usuarios com `GET /{api}/users`.
6. Remover o usuario com `DELETE /{api}/users/{id}`.

Use dados diferentes a cada requisicao e espere os seguintes status:

| Operacao | Status esperado |
|---|---|
| POST | 201 |
| GET por ID | 200 |
| PUT | 200 |
| GET da lista | 200 |
| DELETE | 204 |

## Executar no JMeter

Abra o JMeter em modo grafico para criar ou editar o plano de teste:

```bash
jmeter
```

Salve o plano criado como `users_api.jmx` na raiz do projeto.

Configure no plano:

- Host: `localhost`
- Porta: `8080`
- APIs: `/node`, `/go` e `/python`
- Duracao da subida gradual: 120 segundos
- Duracao da medicao: pelo menos 180 segundos
- Usuarios virtuais: 10, 50, 100, 200, 400, 800 e 1600
- `Content-Type: application/json`

Para executar sem interface grafica:

```bash
jmeter -n -t users_api.jmx -Jhost=localhost -Jport=8080 -Japi=node \
  -Jthreads=100 -Jramp=120 -Jduration=180 -l node_100.jtl
```

Repita o comando alterando `-Japi` e `-Jthreads` para comparar Node.js, Go e
Python. Exemplo para Go com 400 usuarios:

```bash
jmeter -n -t users_api.jmx -Jhost=localhost -Jport=8080 -Japi=go \
  -Jthreads=400 -Jramp=120 -Jduration=180 -l go_400.jtl
```

## Monitorar os recursos

Em outro terminal, monitore os containers durante cada teste:

```bash
docker stats
```

Para capturar uma amostra em modo nao interativo:

```bash
docker stats --no-stream
```

Considere os seguintes indicadores:

- CPU por API
- Memoria por API
- CPU e memoria do PostgreSQL
- CPU e memoria do gateway
- Throughput em requisicoes por segundo
- Tempo medio e percentis 95 e 99
- Percentual de erros

## Interpretação dos resultados

- Execute pelo menos tres vezes cada carga.
- Aguarde cerca de 20 segundos entre as execucoes.
- Reinicie o ambiente entre rodadas se o banco acumular muitos usuarios.
- Compare Node.js, Go e Python com os mesmos parametros.
- O ponto de saturacao e a carga em que o tempo de resposta ou o percentual de
  erros comeca a aumentar de forma significativa.

## Parar o ambiente

```bash
docker compose down
```

Para excluir tambem o volume do banco:

```bash
docker compose down -v
```
