# Deployment Agent MVP

This project provides a Deployment Agent that takes build artifacts and deploys them in Docker locally.

## Features

- Supports Java (`.jar`), .NET (`.dll`/`.zip`), Python (`.whl`/`.py`), and Docker artifacts.
- Automatically generates Dockerfile for each artifact type.
- Runs artifacts as Docker containers on local machine.
- FastAPI server provides `/deploy` endpoint.

## Usage

1. Install dependencies:

```bash
pip install -r requirements.txt

2. Start the API

uvicorn app.main:app --reload --host 0.0.0.0 --port 8080

3. Deploy an artifact

curl -X POST "http://localhost:8080/deploy" \
-H "Content-Type: application/json" \
-d '{"user": "arkadeb", "artifact_path": "/path/to/artifact"}'

