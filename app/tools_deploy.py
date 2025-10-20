# app/tools_deploy.py
import os
import subprocess
#from langchain.agents import initialize_agent, Tool
#from langchain_community.llms import OpenAI
from dotenv import load_dotenv

# Load API key
#load_dotenv()
#OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
#if not OPENAI_API_KEY:
 #   raise ValueError("❌ Missing OPENAI_API_KEY in .env")


# -------------------------
# Static Artifact Detection
# -------------------------
def detect_artifact_type(artifact_path):
    files = os.listdir(artifact_path)
    for file in files:
        if file.endswith(".tar"):
            return "docker", file
        elif file.endswith(".dll") or file.endswith(".zip"):
            return "dotnet", file
        elif file.endswith(".jar") or file.endswith(".war"):
            return "java", file
        elif file.endswith(".whl"):
            return "python", file
        elif file.endswith(".yaml") or file.endswith(".yml"):
            return "manifest", file
    return None, None


# -------------------------
# Helper: Run shell commands
# -------------------------
def run_cmd(cmd, cwd=None):
    """Run shell command and return exit code, stdout, stderr."""
    print(f"[INFO] Executing: {cmd}")
    process = subprocess.run(
        cmd, shell=True, cwd=cwd,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    return process.returncode, process.stdout, process.stderr


# -------------------------
# Deployment Handler
# -------------------------
def deploy_handler(artifact_path: str, env: str = "staging") -> dict:
    print(f"🧩 [DEBUG] Starting deploy_handler for path: {artifact_path} and env: {env}")

    plan = {
        "environment": env,
        "deployment_type": None,
        "instructions": [],
        "status": "ready",
        "notes": ""
    }

    if not os.path.exists(artifact_path):
        plan["status"] = "failed"
        plan["notes"] = f"Artifact path {artifact_path} does not exist."
        print(f"❌ [DEBUG] {plan['notes']}")
        return plan

    artifact_type, artifact_file = detect_artifact_type(artifact_path)
    print(f"🧩 [DEBUG] Detected type: {artifact_type}, file: {artifact_file}")

    if not artifact_type or not artifact_file:
        plan["status"] = "failed"
        plan["notes"] = "No recognized artifact found for deployment."
        print(f"❌ [DEBUG] {plan['notes']}")
        return plan

    full_path = os.path.join(artifact_path, artifact_file)
    plan["deployment_type"] = artifact_type
    print(f"🧩 [DEBUG] Full artifact path: {full_path}")

    try:
        dockerfile_path = os.path.join(artifact_path, "Dockerfile")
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
            f"cd {artifact_path}",
            f"docker build -t {artifact_type}_app -f {dockerfile_path} .",
            f"docker run -d -p 8080:8080 {artifact_type}_app"
        ]
        plan["notes"] = f"Detected {artifact_type} artifact; Dockerfile generated automatically for local deployment."
        print("✅ [DEBUG] Deployment plan successfully created.")

    except Exception as e:
        plan["status"] = "failed"
        plan["notes"] = f"Exception occurred: {str(e)}"
        print(f"❌ [ERROR] Exception inside deploy_handler: {str(e)}")

    # ✅ Always return plan, even if error occurred
    return plan

   
