# app/tools_deploy.py
import os
import subprocess
import tempfile
import shutil

# -------------------------
# Static Artifact Detection
# -------------------------
def detect_artifact_type(artifact_path):
    for root, dirs, files in os.walk(artifact_path):
        for file in files:
            if file.endswith(".tar"):
                return "docker", os.path.relpath(os.path.join(root, file), artifact_path)
            elif file.endswith(".dll") or file.endswith(".zip"):
                return "dotnet", os.path.relpath(os.path.join(root, file), artifact_path)
            elif file.endswith(".jar") or file.endswith(".war"):
                return "java", os.path.relpath(os.path.join(root, file), artifact_path)
            elif file.endswith(".whl"):
                return "python", os.path.relpath(os.path.join(root, file), artifact_path)
            elif file.endswith(".yaml") or file.endswith(".yml"):
                return "manifest", os.path.relpath(os.path.join(root, file), artifact_path)
    return None, None


# -------------------------
# Helper: Run shell commands
# -------------------------
def run_cmd(cmd, cwd=None):
    process = subprocess.run(
        cmd, shell=True, cwd=cwd,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    return process.returncode, process.stdout, process.stderr

# -------------------------
# Deployment Handler
# -------------------------
def deploy_handler(repo_url: str, branch: str = "ARTIFACTS", env: str = "staging") -> dict:
    """
    Generate deployment plan for a GitHub repo branch containing artifacts.
    """
    print(f"🧩 [DEBUG] Starting deploy_handler for repo: {repo_url}, branch: {branch}, env: {env}")

    plan = {
        "environment": env,
        "deployment_type": None,
        "instructions": [],
        "status": "ready",
        "notes": ""
    }

    # 1️⃣ Create temporary folder
    tmp_dir = tempfile.mkdtemp()
    print(f"[INFO] Cloning repository into temporary folder: {tmp_dir}")

    # 2️⃣ Clone the specific branch
    clone_cmd = f"git clone --depth 1 -b {branch} {repo_url} {tmp_dir}"
    code, out, err = run_cmd(clone_cmd)
    if code != 0:
        plan["status"] = "failed"
        plan["notes"] = f"Git clone failed: {err.strip()}"
        print(f"❌ [ERROR] {plan['notes']}")
        shutil.rmtree(tmp_dir)
        return plan

    print(f"✅ [DEBUG] Repository cloned to {tmp_dir}")

    # 3️⃣ Detect artifact inside cloned folder
    artifact_type, artifact_file = detect_artifact_type(tmp_dir)
    if not artifact_type or not artifact_file:
        plan["status"] = "failed"
        plan["notes"] = "No recognized artifact found in ARTIFACTS branch."
        print(f"❌ [DEBUG] {plan['notes']}")
        shutil.rmtree(tmp_dir)
        return plan

    full_path = os.path.join(tmp_dir, artifact_file)
    plan["deployment_type"] = artifact_type
    print(f"🧩 [DEBUG] Detected artifact: {artifact_file}, type: {artifact_type}")

    # 4️⃣ Dockerfile generation
    dockerfile_path = os.path.join(tmp_dir, "Dockerfile")
    if not os.path.exists(dockerfile_path):
        print("🧩 [DEBUG] Dockerfile not found, generating automatically...")
        with open(dockerfile_path, "w") as f:
            if artifact_type == "java":
                f.write(
                    f"FROM openjdk:17-jdk-slim\n"
                    f"COPY {artifact_file} /app/{artifact_file}\n"
                    f"WORKDIR /app\n"
                    f"CMD [\"java\",\"-jar\",\"{artifact_file}\"]\n"
                )
            elif artifact_type == "python":
                f.write(
                    f"FROM python:3.11-slim\n"
                    f"COPY {artifact_file} /app/{artifact_file}\n"
                    f"WORKDIR /app\n"
                    f"RUN pip install {artifact_file}\n"
                    f"CMD [\"python\",\"-m\",\"your_module_name\"]\n"
                )
            elif artifact_type == "dotnet":
                f.write(
                    f"FROM mcr.microsoft.com/dotnet/sdk:7.0\n"
                    f"COPY {artifact_file} /app/{artifact_file}\n"
                    f"WORKDIR /app\n"
                    f"CMD [\"dotnet\",\"run\"]\n"
                )
            else:
                f.write(
                    f"FROM alpine:latest\n"
                    f"COPY {artifact_file} /app/{artifact_file}\n"
                    f"WORKDIR /app\n"
                    f"CMD [\"echo\",\"Running artifact\"]\n"
                )

    plan["instructions"] = [
        f"cd {tmp_dir}",
        f"docker build -t {artifact_type}_app -f {dockerfile_path} .",
        f"docker run -d -p 8080:8080 {artifact_type}_app"
    ]
    plan["notes"] = f"Detected {artifact_type} artifact; Dockerfile generated automatically for deployment."
    print("✅ [DEBUG] Deployment plan successfully created.")

    # 5️⃣ Cleanup will be handled by caller after execution
    plan["tmp_dir"] = tmp_dir  # So caller knows where repo is cloned

    return plan
