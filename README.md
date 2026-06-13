# EdTech NLP-to-SQL API

## Project Overview

The goal of this project was to build a small backend service where a non-technical user can ask a question in plain English and get data back from an EdTech database.

I implemented it with FastAPI, SQLAlchemy, SQLite, and a Gemini-based NLP-to-SQL service. To keep the code simple for an AI & Python Backend assessment, the API uses a service layer but avoids unnecessary abstractions. If Gemini is unavailable or returns unsafe SQL, the app falls back to a small rule-based converter.

Example question:

```text
How many students enrolled in Python courses in 2024?
```

## Features

- FastAPI backend with `POST /query` and `GET /stats`
- SQLAlchemy 2.0 models for students, courses, enrollments, and query logs
- SQLite database by default
- Seed script with sample EdTech data
- Gemini integration for natural-language to SQL generation
- Rule-based fallback for common questions
- SELECT-only SQL validation before execution
- Query history tracking and basic keyword analytics
- Pytest tests for API, SQL validation, SQL execution, and NLP-to-SQL behavior
- Dockerfile and Kubernetes Pod manifest

## Architecture

```text
Client
  |
  v
FastAPI routes
  |
  +--> NLP-to-SQL service
  |      +--> Gemini when GEMINI_API_KEY is configured
  |      +--> rule-based fallback when Gemini is unavailable
  |
  +--> SQL executor service
  |      +--> validates SELECT-only SQL
  |      +--> executes query with SQLAlchemy
  |      +--> logs query history
  |
  +--> Analytics service
         +--> total query count
         +--> common keyword analysis
         +--> slowest query
```

## Folder Structure

```text
project/
|-- app/
|   |-- main.py
|   |-- database.py
|   |-- models.py
|   |-- schemas.py
|   |-- config.py
|   |-- api/
|   |   `-- routes.py
|   |-- services/
|   |   |-- nlp_to_sql.py
|   |   |-- sql_executor.py
|   |   `-- analytics.py
|   `-- seed.py
|-- tests/
|   |-- test_api.py
|   |-- test_nlp_to_sql.py
|   `-- test_sql_executor.py
|-- Dockerfile
|-- .dockerignore
|-- pod.yaml
|-- requirements.txt
`-- README.md
```

## Setup

Use Python 3.11 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

On macOS/Linux, activate with:

```bash
source .venv/bin/activate
```

## Environment Variables

Create a `.env` file in the project root:

```env
APP_NAME=EdTech NLP-to-SQL API
ENVIRONMENT=development
DEBUG=false
DATABASE_URL=sqlite:///./edtech.db
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-1.5-flash
```

`GEMINI_API_KEY` is optional. If it is missing or Gemini fails, the app uses the fallback logic in `app/services/nlp_to_sql.py`.

## Database Setup

Create the tables and seed sample data:

```bash
python -m app.seed
```

The seed script inserts:

- 10 students
- 5 courses
- 20 enrollments

The default SQLite database file is `edtech.db`.

## Run the API

```bash
uvicorn app.main:app --reload
```

Open the Swagger docs:

```text
http://127.0.0.1:8000/docs
```

Health check:

```bash
curl http://127.0.0.1:8000/health
```

## API Examples

### POST /query

Request on Windows PowerShell:

```bash
curl -X POST http://127.0.0.1:8000/query ^
  -H "Content-Type: application/json" ^
  -d "{\"question\":\"How many students enrolled in Python courses in 2024?\"}"
```

Request on macOS/Linux:

```bash
curl -X POST http://127.0.0.1:8000/query \
  -H "Content-Type: application/json" \
  -d '{"question":"How many students enrolled in Python courses in 2024?"}'
```

Example response after running the seed script:

```json
{
  "question": "How many students enrolled in Python courses in 2024?",
  "generated_sql": "SELECT COUNT(DISTINCT students.id) AS student_count FROM students JOIN enrollments ON students.id = enrollments.student_id JOIN courses ON courses.id = enrollments.course_id WHERE LOWER(courses.name) LIKE :course_name AND strftime('%Y', enrollments.enrolled_at) = :year",
  "result": 5,
  "execution_time_ms": 5.12
}
```

The exact `execution_time_ms` value will be different on each machine.

### GET /stats

```bash
curl http://127.0.0.1:8000/stats
```

Example response after one query:

```json
{
  "total_queries": 1,
  "common_keywords": ["students", "enrolled", "python", "courses"],
  "slowest_query": {
    "sql": "SELECT COUNT(DISTINCT students.id) AS student_count FROM students JOIN enrollments ON students.id = enrollments.student_id JOIN courses ON courses.id = enrollments.course_id WHERE LOWER(courses.name) LIKE :course_name AND strftime('%Y', enrollments.enrolled_at) = :year",
    "execution_time_ms": 5.12
  }
}
```

## NLP-to-SQL Explanation

The NLP-to-SQL logic is in `app/services/nlp_to_sql.py`.

I used Gemini as the first option when `GEMINI_API_KEY` is available. The prompt includes the database schema and tells Gemini to return only one SQLite `SELECT` query. The service also removes common formatting like Markdown code fences before passing SQL to the executor.

If Gemini is unavailable, the API key is missing, or Gemini returns unsafe SQL, the code uses a rule-based fallback. The fallback currently supports simple questions like:

- counting students enrolled in Python courses for a given year
- listing courses
- listing students

This keeps the project easy to run even without an external LLM key.

## Security

The app does not execute raw user text directly. The flow is:

1. The question is converted into SQL by Gemini or by fallback rules.
2. The generated SQL is checked before execution.
3. Only `SELECT` queries are allowed.
4. Multiple statements are blocked.
5. Unsafe keywords are blocked, including `DELETE`, `DROP`, `UPDATE`, `INSERT`, `ALTER`, `TRUNCATE`, `CREATE`, and `REPLACE`.

The main validation is in `app/services/sql_executor.py`. Gemini output is also checked in `app/services/nlp_to_sql.py` before it is accepted.

## Testing

Run tests with:

```bash
pytest
```

Run tests with coverage:

```bash
pytest --cov=app --cov-report=term-missing
```

The tests cover:

- `POST /query`
- `GET /stats`
- rule-based NLP-to-SQL conversion
- Gemini fallback behavior
- SQL validation
- blocked SQL keywords
- SQL execution and query logging

## Test Results

I ran the test suite after adding the tests:

```text
19 passed in 0.84s
```

The tests use in-memory SQLite databases, so they do not depend on the local `edtech.db` file.

## Docker

Build the image:

```bash
docker build -t edtech-nlp-sql-api:latest .
```

Run the container:

```bash
docker run --rm -p 8000:8000 --env-file .env edtech-nlp-sql-api:latest
```

Then open:

```text
http://127.0.0.1:8000/docs
```

To seed the database inside a one-off container:

```bash
docker run --rm --env-file .env edtech-nlp-sql-api:latest python -m app.seed
```

For persistent SQLite data, mount a local directory and set `DATABASE_URL` to a path inside that mounted directory.

## Kubernetes

Create a secret for Gemini:

```bash
kubectl create secret generic edtech-nlp-sql-secrets \
  --from-literal=gemini-api-key=your_gemini_api_key_here
```

Apply the Pod manifest:

```bash
kubectl apply -f pod.yaml
```

Check the Pod:

```bash
kubectl get pods
kubectl describe pod edtech-nlp-sql-api
kubectl logs edtech-nlp-sql-api
```

Port-forward locally:

```bash
kubectl port-forward pod/edtech-nlp-sql-api 8000:8000
```

Open:

```text
http://127.0.0.1:8000/docs
```

## Notes

This project was created for a Junior AI & Python Backend assessment. I focused on clear code, basic safety checks, tests, and simple service separation instead of making the app bigger than it needs to be.
