from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
from app.tools_deploy import deploy_handler
import subprocess, uuid, os, tempfile, shutil
from threading import Lock
from datetime import datetime

app = FastAPI(title="Deployment Agent", version="3.1")

# ---------------- In-Memory Stores ----------------
deployment_plans = {}
execution_logs = {}
log_lock = Lock()

# ---------------- Models ----------------
class TaskRequest(BaseModel):
    artifact_path: str
    branch: str = "ARTIFACTS"
    env: str = "staging"

class ExecuteRequest(BaseModel):
    commands: list[str]
    plan_id: str

# ---------------- Health ----------------
@app.get("/")
def health_check():
    return {"message": "✅ Deployment Agent API is running", "version": "3.1"}

# ---------------- DEPLOY (Plan Creation) ----------------
@app.post("/deploy")
def deploy_task(req: TaskRequest):
    try:
        print(f"🚀 [INFO] Received deploy request: repo={req.artifact_path}, branch={req.branch}, env={req.env}")

        # Clone repo to a temp directory
        tmp_dir = tempfile.mkdtemp(prefix="artifact_")
        print(f"📦 [DEBUG] Cloning {req.artifact_path}@{req.branch} into {tmp_dir}")
        subprocess.run(
            ["git", "clone", "-b", req.branch, "--single-branch", req.artifact_path, tmp_dir],
            check=True
        )

        plan = deploy_handler(tmp_dir, req.env)
        if not plan or not isinstance(plan, dict):
            raise ValueError("Deployment handler returned an invalid response")

        plan_id = str(uuid.uuid4())
        deployment_plans[plan_id] = {
            "plan": plan,
            "artifact_path": tmp_dir,
            "created_at": datetime.utcnow().isoformat()
        }

        print(f"✅ [INFO] Deployment plan ready (plan_id={plan_id})")
        return {
            "status": "ready",
            "plan_id": plan_id,
            "deploy_plan": plan,
            "message": "Deployment plan ready. Awaiting approval."
        }

    except subprocess.CalledProcessError as e:
        raise HTTPException(status_code=500, detail=f"Git clone failed: {e.stderr}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---------------- Background Executor ----------------
def run_commands(job_id: str, plan_id: str, commands: list[str]):
    """Executes commands and stores logs."""
    with log_lock:
        execution_logs[job_id] = {"logs": [], "status": "running"}

    container_id = None
    all_success = True

    for cmd in commands:
        entry = {"command": cmd, "status": "running", "stdout": "", "stderr": ""}
        with log_lock:
            execution_logs[job_id]["logs"].append(entry)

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

            # Detect container ID from docker run
            if "docker run" in cmd:
                container_id = result.stdout.strip().split("\n")[-1]

        except subprocess.CalledProcessError as e:
            entry["status"] = "failed"
            entry["stdout"] = e.stdout.strip()
            entry["stderr"] = e.stderr.strip()
            all_success = False
            break

        with log_lock:
            execution_logs[job_id]["logs"][-1] = entry

    execution_logs[job_id]["status"] = "completed"
    execution_logs[job_id]["completed_at"] = datetime.utcnow().isoformat()
    execution_logs[job_id]["container_id"] = container_id or "N/A"
    execution_logs[job_id]["message"] = (
        "✅ Deployment completed successfully" if all_success else "❌ Deployment failed"
    )

# ---------------- APPROVE (Execute) ----------------
@app.post("/approve/{plan_id}")
def approve_plan(plan_id: str, background_tasks: BackgroundTasks):
    if plan_id not in deployment_plans:
        raise HTTPException(status_code=404, detail=f"No deployment plan found for {plan_id}")

    plan = deployment_plans[plan_id]["plan"]
    commands = plan["instructions"]

    job_id = str(uuid.uuid4())
    print(f"🚀 [INFO] Approval received. Starting execution for plan_id={plan_id}, job_id={job_id}")

    background_tasks.add_task(run_commands, job_id, plan_id, commands)

    return {
        "status": "started",
        "plan_id": plan_id,
        "job_id": job_id,
        "image_name": plan.get("deployment_type", "unknown"),
        "port_mapping": "8080:8080",
        "message": "Deployment execution started. Use /logs/{job_id} to monitor."
    }

# ---------------- LOGS ----------------
@app.get("/logs/{job_id}")
def get_logs(job_id: str):
    with log_lock:
        logs = execution_logs.get(job_id)

    if not logs:
        raise HTTPException(status_code=404, detail=f"No logs found for job ID: {job_id}")

    return {
        "job_id": job_id,
        "status": logs.get("status"),
        "container_id": logs.get("container_id"),
        "completed_at": logs.get("completed_at"),
        "message": logs.get("message"),
        "logs": logs.get("logs", [])
    }
