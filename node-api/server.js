const express = require('express');
const { Pool } = require('pg');
const crypto = require('crypto');

const SCHEMA = 'node_api';
const pool = new Pool({
  host: process.env.DB_HOST || 'postgres',
  port: Number(process.env.DB_PORT || 5432),
  user: process.env.DB_USER || 'app',
  password: process.env.DB_PASSWORD || 'app',
  database: process.env.DB_NAME || 'usersdb',
  max: Number(process.env.DB_POOL_SIZE || 10),
});

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const hash = (p) => crypto.createHash('sha256').update(p).digest('hex');
const FIELDS = ['name', 'email', 'user', 'password'];
const valid = (b) => b && FIELDS.every((k) => typeof b[k] === 'string' && b[k].length > 0);
const parseId = (s) => {
  const id = Number(s);
  return Number.isInteger(id) && id > 0 && id <= 2147483647 ? id : null;
};

// Cria schema e tabela. O advisory lock evita corrida entre replicas.
async function migrate() {
  for (let i = 0; i < 30; i++) {
    let client;
    try {
      client = await pool.connect();
      await client.query('SELECT pg_advisory_lock(42)');
      await client.query(`CREATE SCHEMA IF NOT EXISTS ${SCHEMA}`);
      await client.query(`CREATE TABLE IF NOT EXISTS ${SCHEMA}.users (
        id       SERIAL PRIMARY KEY,
        name     TEXT NOT NULL,
        email    TEXT NOT NULL,
        "user"   TEXT NOT NULL,
        password TEXT NOT NULL
      )`);
      await client.query('SELECT pg_advisory_unlock(42)');
      client.release();
      return;
    } catch (e) {
      console.log('banco indisponivel, tentando de novo:', e.message);
      if (client) client.release(true);
      await sleep(2000);
    }
  }
  throw new Error('nao foi possivel conectar ao banco');
}

const app = express();
app.use(express.json());
const wrap = (fn) => (req, res, next) => fn(req, res).catch(next);
const OUT = 'id, name, email, "user"';

app.get('/health', (req, res) => res.send('ok'));

app.post('/users', wrap(async (req, res) => {
  if (!valid(req.body)) return res.status(400).json({ error: 'campos obrigatorios: name, email, user, password' });
  const { name, email, user, password } = req.body;
  const r = await pool.query(
    `INSERT INTO ${SCHEMA}.users (name, email, "user", password) VALUES ($1,$2,$3,$4) RETURNING ${OUT}`,
    [name, email, user, hash(password)]);
  res.status(201).json(r.rows[0]);
}));

app.get('/users', wrap(async (req, res) => {
  const r = await pool.query(`SELECT ${OUT} FROM ${SCHEMA}.users ORDER BY id`);
  res.json(r.rows);
}));

app.get('/users/:id', wrap(async (req, res) => {
  const id = parseId(req.params.id);
  if (!id) return res.status(400).json({ error: 'id invalido' });
  const r = await pool.query(`SELECT ${OUT} FROM ${SCHEMA}.users WHERE id=$1`, [id]);
  if (!r.rowCount) return res.status(404).json({ error: 'nao encontrado' });
  res.json(r.rows[0]);
}));

app.put('/users/:id', wrap(async (req, res) => {
  const id = parseId(req.params.id);
  if (!id) return res.status(400).json({ error: 'id invalido' });
  if (!valid(req.body)) return res.status(400).json({ error: 'campos obrigatorios: name, email, user, password' });
  const { name, email, user, password } = req.body;
  const r = await pool.query(
    `UPDATE ${SCHEMA}.users SET name=$1, email=$2, "user"=$3, password=$4 WHERE id=$5 RETURNING ${OUT}`,
    [name, email, user, hash(password), id]);
  if (!r.rowCount) return res.status(404).json({ error: 'nao encontrado' });
  res.json(r.rows[0]);
}));

app.delete('/users/:id', wrap(async (req, res) => {
  const id = parseId(req.params.id);
  if (!id) return res.status(400).json({ error: 'id invalido' });
  const r = await pool.query(`DELETE FROM ${SCHEMA}.users WHERE id=$1`, [id]);
  if (!r.rowCount) return res.status(404).json({ error: 'nao encontrado' });
  res.status(204).end();
}));

// JSON malformado => 400; demais erros => 500
app.use((err, req, res, next) => {
  if (err.type === 'entity.parse.failed') return res.status(400).json({ error: 'json invalido' });
  console.error(err);
  res.status(500).json({ error: 'erro interno' });
});

migrate().then(() => app.listen(3000, () => console.log('node-api na porta 3000')))
  .catch((e) => { console.error(e); process.exit(1); });
