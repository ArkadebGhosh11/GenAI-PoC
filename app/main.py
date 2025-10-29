# app/main.py
from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
from app.tools_deploy import deploy_handler, run_cmd
import uuid
from threading import Lock
import shutil
import os

app = FastAPI(title="Deployment Agent", version="3.0")

# -------------------------
# In-memory execution logs
# -------------------------
execution_logs = {}
log_lock = Lock()

# -------------------------
# Request Models
# -------------------------
class DeployRequest(BaseModel):
    artifact_path: str  # GitHub repo URL
    env: str = "staging"

class ExecuteRequest(BaseModel):
    commands: list[str]

# -------------------------
# Health check
# -------------------------
@app.get("/")
def health_check():
    return {"message": "✅ Deployment Agent API is running", "version": "3.0"}

# -------------------------
# /deploy endpoint
# -------------------------
@app.post("/deploy")
def deploy_task(req: DeployRequest):
    try:
        print(f"🚀 [INFO] Received deploy request: repo={req.artifact_path}, env={req.env}")
        plan = deploy_handler(req.artifact_path, branch="ARTIFACTS", env=req.env)

        if not plan or not isinstance(plan, dict):
            raise ValueError("Deployment handler returned an invalid response")

        print(f"✅ [INFO] Deployment plan created successfully: {plan}")
        return {"status": plan.get("status", "unknown"), "deploy_plan": plan}

    except Exception as e:
        print(f"❌ [ERROR] {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# -------------------------
# Background command executor
# -------------------------
def run_commands(job_id: str, commands: list[str], tmp_dir: str = None):
    """Run shell commands sequentially and capture logs."""
    with log_lock:
        execution_logs[job_id] = []

    for cmd in commands:
        entry = {"command": cmd, "status": "running", "stdout": "", "stderr": ""}
        with log_lock:
            execution_logs[job_id].append(entry)

        try:
            print(f"⚙️ [EXEC] {cmd}")
            result = run_cmd(cmd, cwd=tmp_dir)
            exit_code, stdout, stderr = result
            if exit_code == 0:
                entry["status"] = "success"
            else:
                entry["status"] = "failed"

            entry["stdout"] = stdout.strip()
            entry["stderr"] = stderr.strip()

            if exit_code != 0:
                break

        except Exception as e:
            entry["status"] = "failed"
            entry["stderr"] = str(e)
            break

        with log_lock:
            execution_logs[job_id][-1] = entry

    # Cleanup temporary folder after execution
    if tmp_dir and os.path.exists(tmp_dir):
        shutil.rmtree(tmp_dir)
        print(f"🗑️  [INFO] Temporary folder {tmp_dir} cleaned up")

# -------------------------
# /execute endpoint
# -------------------------
@app.post("/execute")
def execute_plan(req: ExecuteRequest, background_tasks: BackgroundTasks):
    if not req.commands:
        raise HTTPException(status_code=400, detail="No commands provided")

    job_id = str(uuid.uuid4())
    print(f"🚀 [INFO] Starting background execution for job: {job_id}")

    # Check if tmp_dir is provided in commands (for cloned repo)
    tmp_dir = None
    for cmd in req.commands:
        if cmd.startswith("cd "):
            tmp_dir = cmd[3:].strip()
            break

    background_tasks.add_task(run_commands, job_id, req.commands, tmp_dir)

    return {
        "status": "started",
        "job_id": job_id,
        "message": "Commands running in background. Use /logs/{job_id} to check status."
    }

# -------------------------
# /logs endpoint
# -------------------------
@app.get("/logs/{job_id}")
def get_logs(job_id: str):
    with log_lock:
        logs = execution_logs.get(job_id)

    if logs is None:
        raise HTTPException(status_code=404, detail=f"No logs found for job ID: {job_id}")

    return {"job_id": job_id, "logs": logs}
