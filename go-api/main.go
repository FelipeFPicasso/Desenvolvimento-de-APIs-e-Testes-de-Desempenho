package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"net/http"
	"os"
	"strconv"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
)

const schema = "go_api"

type User struct {
	ID    int    `json:"id"`
	Name  string `json:"name"`
	Email string `json:"email"`
	User  string `json:"user"`
}

type UserIn struct {
	Name     string `json:"name"`
	Email    string `json:"email"`
	User     string `json:"user"`
	Password string `json:"password"`
}

func (u UserIn) valid() bool {
	return u.Name != "" && u.Email != "" && u.User != "" && u.Password != ""
}

var pool *pgxpool.Pool

func env(k, d string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return d
}

func hash(p string) string {
	h := sha256.Sum256([]byte(p))
	return hex.EncodeToString(h[:])
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(v)
}

func writeErr(w http.ResponseWriter, status int, msg string) {
	writeJSON(w, status, map[string]string{"error": msg})
}

func parseID(r *http.Request) (int, bool) {
	id, err := strconv.Atoi(r.PathValue("id"))
	return id, err == nil && id > 0 && id <= 2147483647
}

// Cria schema e tabela. O advisory lock evita corrida entre replicas.
func migrate(ctx context.Context) error {
	conn, err := pool.Acquire(ctx)
	if err != nil {
		return err
	}
	defer conn.Release()
	if _, err := conn.Exec(ctx, "SELECT pg_advisory_lock(42)"); err != nil {
		return err
	}
	defer conn.Exec(ctx, "SELECT pg_advisory_unlock(42)")
	if _, err := conn.Exec(ctx, "CREATE SCHEMA IF NOT EXISTS "+schema); err != nil {
		return err
	}
	_, err = conn.Exec(ctx, `CREATE TABLE IF NOT EXISTS `+schema+`.users (
		id       SERIAL PRIMARY KEY,
		name     TEXT NOT NULL,
		email    TEXT NOT NULL,
		"user"   TEXT NOT NULL,
		password TEXT NOT NULL
	)`)
	return err
}

func createUser(w http.ResponseWriter, r *http.Request) {
	var in UserIn
	if err := json.NewDecoder(r.Body).Decode(&in); err != nil || !in.valid() {
		writeErr(w, 400, "campos obrigatorios: name, email, user, password")
		return
	}
	var u User
	err := pool.QueryRow(r.Context(),
		`INSERT INTO `+schema+`.users (name, email, "user", password) VALUES ($1,$2,$3,$4)
		 RETURNING id, name, email, "user"`,
		in.Name, in.Email, in.User, hash(in.Password)).Scan(&u.ID, &u.Name, &u.Email, &u.User)
	if err != nil {
		log.Println(err)
		writeErr(w, 500, "erro interno")
		return
	}
	writeJSON(w, 201, u)
}

func listUsers(w http.ResponseWriter, r *http.Request) {
	rows, err := pool.Query(r.Context(), `SELECT id, name, email, "user" FROM `+schema+`.users ORDER BY id`)
	if err != nil {
		log.Println(err)
		writeErr(w, 500, "erro interno")
		return
	}
	defer rows.Close()
	users := []User{}
	for rows.Next() {
		var u User
		if err := rows.Scan(&u.ID, &u.Name, &u.Email, &u.User); err != nil {
			log.Println(err)
			writeErr(w, 500, "erro interno")
			return
		}
		users = append(users, u)
	}
	writeJSON(w, 200, users)
}

func getUser(w http.ResponseWriter, r *http.Request) {
	id, ok := parseID(r)
	if !ok {
		writeErr(w, 400, "id invalido")
		return
	}
	var u User
	err := pool.QueryRow(r.Context(), `SELECT id, name, email, "user" FROM `+schema+`.users WHERE id=$1`, id).
		Scan(&u.ID, &u.Name, &u.Email, &u.User)
	if errors.Is(err, pgx.ErrNoRows) {
		writeErr(w, 404, "nao encontrado")
		return
	}
	if err != nil {
		log.Println(err)
		writeErr(w, 500, "erro interno")
		return
	}
	writeJSON(w, 200, u)
}

func updateUser(w http.ResponseWriter, r *http.Request) {
	id, ok := parseID(r)
	if !ok {
		writeErr(w, 400, "id invalido")
		return
	}
	var in UserIn
	if err := json.NewDecoder(r.Body).Decode(&in); err != nil || !in.valid() {
		writeErr(w, 400, "campos obrigatorios: name, email, user, password")
		return
	}
	var u User
	err := pool.QueryRow(r.Context(),
		`UPDATE `+schema+`.users SET name=$1, email=$2, "user"=$3, password=$4 WHERE id=$5
		 RETURNING id, name, email, "user"`,
		in.Name, in.Email, in.User, hash(in.Password), id).Scan(&u.ID, &u.Name, &u.Email, &u.User)
	if errors.Is(err, pgx.ErrNoRows) {
		writeErr(w, 404, "nao encontrado")
		return
	}
	if err != nil {
		log.Println(err)
		writeErr(w, 500, "erro interno")
		return
	}
	writeJSON(w, 200, u)
}

func deleteUser(w http.ResponseWriter, r *http.Request) {
	id, ok := parseID(r)
	if !ok {
		writeErr(w, 400, "id invalido")
		return
	}
	tag, err := pool.Exec(r.Context(), `DELETE FROM `+schema+`.users WHERE id=$1`, id)
	if err != nil {
		log.Println(err)
		writeErr(w, 500, "erro interno")
		return
	}
	if tag.RowsAffected() == 0 {
		writeErr(w, 404, "nao encontrado")
		return
	}
	w.WriteHeader(204)
}

func main() {
	size, _ := strconv.Atoi(env("DB_POOL_SIZE", "10"))
	dsn := fmt.Sprintf("postgres://%s:%s@%s:%s/%s",
		env("DB_USER", "app"), env("DB_PASSWORD", "app"),
		env("DB_HOST", "postgres"), env("DB_PORT", "5432"), env("DB_NAME", "usersdb"))
	cfg, err := pgxpool.ParseConfig(dsn)
	if err != nil {
		log.Fatal(err)
	}
	cfg.MaxConns = int32(size)

	ctx := context.Background()
	for i := 0; i < 30; i++ {
		if pool, err = pgxpool.NewWithConfig(ctx, cfg); err == nil {
			if err = migrate(ctx); err == nil {
				break
			}
			pool.Close()
		}
		log.Println("banco indisponivel, tentando de novo:", err)
		time.Sleep(2 * time.Second)
	}
	if err != nil {
		log.Fatal(err)
	}

	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", func(w http.ResponseWriter, r *http.Request) { w.Write([]byte("ok")) })
	mux.HandleFunc("POST /users", createUser)
	mux.HandleFunc("GET /users", listUsers)
	mux.HandleFunc("GET /users/{id}", getUser)
	mux.HandleFunc("PUT /users/{id}", updateUser)
	mux.HandleFunc("DELETE /users/{id}", deleteUser)

	log.Println("go-api na porta 3000")
	log.Fatal(http.ListenAndServe(":3000", mux))
}
