from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
from app.tools_deploy import deploy_handler
import subprocess
import uuid
from threading import Lock

app = FastAPI(title="Deployment Agent", version="2.0")

# In-memory store for logs
execution_logs = {}
log_lock = Lock()

# ----------- Request Models -----------

class TaskRequest(BaseModel):
    artifact_path: str
    env: str = "staging"


class ExecuteRequest(BaseModel):
    commands: list[str]


# ----------- Routes -----------

@app.get("/")
def health_check():
    return {"message": "✅ Deployment Agent API is running", "version": "2.0"}


@app.post("/deploy")
def deploy_task(req: TaskRequest):
    try:
        print(f"🚀 [INFO] Received deploy request: path={req.artifact_path}, env={req.env}")
        plan = deploy_handler(req.artifact_path, req.env)

        if not plan or not isinstance(plan, dict):
            raise ValueError("Deployment handler returned an invalid response")

        print(f"✅ [INFO] Deployment plan created successfully: {plan}")
        return {"status": plan.get("status", "unknown"), "deploy_plan": plan}

    except Exception as e:
        print(f"❌ [ERROR] {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# ----------- Background Command Executor -----------

def run_commands(job_id: str, commands: list[str]):
    """Run shell commands sequentially and capture logs."""
    with log_lock:
        execution_logs[job_id] = []

    for cmd in commands:
        entry = {"command": cmd, "status": "running", "stdout": "", "stderr": ""}
        with log_lock:
            execution_logs[job_id].append(entry)

        try:
            print(f"⚙️ [EXEC] {cmd}")
            result = subprocess.run(
                cmd,
                shell=True,
                capture_output=True,
                text=True,
                check=True,
                executable="/bin/bash",
            )
            entry["status"] = "success"
            entry["stdout"] = result.stdout.strip()
            entry["stderr"] = result.stderr.strip()
        except subprocess.CalledProcessError as e:
            entry["status"] = "failed"
            entry["stdout"] = e.stdout.strip()
            entry["stderr"] = e.stderr.strip()
            break

        with log_lock:
            execution_logs[job_id][-1] = entry


@app.post("/execute")
def execute_plan(req: ExecuteRequest, background_tasks: BackgroundTasks):
    """Run provided shell commands asynchronously."""
    if not req.commands:
        raise HTTPException(status_code=400, detail="No commands provided")

    job_id = str(uuid.uuid4())
    print(f"🚀 [INFO] Starting background execution for job: {job_id}")

    background_tasks.add_task(run_commands, job_id, req.commands)

    return {
        "status": "started",
        "job_id": job_id,
        "message": "Commands running in background. Use /logs/{job_id} to check status."
    }


@app.get("/logs/{job_id}")
def get_logs(job_id: str):
    """Retrieve execution logs for a given job ID."""
    with log_lock:
        logs = execution_logs.get(job_id)

    if logs is None:
        raise HTTPException(status_code=404, detail=f"No logs found for job ID: {job_id}")

    return {"job_id": job_id, "logs": logs}
