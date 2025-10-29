import os
import subprocess

# -------------------------
# Artifact Detection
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
        elif file.endswith(".whl") or file.endswith(".py"):
            return "python", file
        elif file.endswith(".yaml") or file.endswith(".yml"):
            return "manifest", file
    return None, None

# -------------------------
# Dockerfile Generator
# -------------------------
def generate_dockerfile(artifact_type, artifact_file, artifact_path):
    dockerfile_path = os.path.join(artifact_path, "Dockerfile")
    full_artifact_path = os.path.join("/app", artifact_file)

    if artifact_type == "docker":
        return None  # Already a Docker image

    lines = ["WORKDIR /app"]

    if artifact_type == "java":
        lines.insert(0, "FROM openjdk:17-jdk-slim")
        lines.append(f"COPY {artifact_file} {full_artifact_path}")
        lines.append(f'CMD ["java", "-jar", "{full_artifact_path}"]')
    elif artifact_type == "dotnet":
        lines.insert(0, "FROM mcr.microsoft.com/dotnet/sdk:7.0")
        lines.append(f"COPY {artifact_file} {full_artifact_path}")
        lines.append(f'CMD ["dotnet", "{full_artifact_path}"]')
    elif artifact_type == "python":
        lines.insert(0, "FROM python:3.13-slim")
        lines.append(f"COPY {artifact_file} {full_artifact_path}")
        lines.append(f'CMD ["python", "{full_artifact_path}"]')
    elif artifact_type == "manifest":
        return None  # Skipping manifests for MVP Docker deployment

    with open(dockerfile_path, "w") as f:
        f.write("\n".join(lines))

    return dockerfile_path

# -------------------------
# Deployment Handler
# -------------------------
def deploy_handler(artifact_path, env="staging"):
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
        return plan

    artifact_type, artifact_file = detect_artifact_type(artifact_path)

    if not artifact_type:
        plan["status"] = "failed"
        plan["notes"] = "No recognized artifact found for deployment."
        return plan

    plan["deployment_type"] = artifact_type

    # Docker image artifact
    if artifact_type == "docker":
        plan["instructions"] = [
            f"docker load -i {os.path.join(artifact_path, artifact_file)}",
            "docker images",
            "docker run -d -p 8080:80 <image_name>"
        ]
        plan["notes"] = "Docker image detected; ready for local deployment."
        return plan

    # Generate Dockerfile and build/run
    dockerfile_path = generate_dockerfile(artifact_type, artifact_file, artifact_path)
    if dockerfile_path:
        image_name = f"{artifact_type}-artifact:latest"
        plan["instructions"] = [
            f"cd {artifact_path}",
            f"docker build -t {image_name} .",
            f"docker run -d -p 8080:8080 {image_name}"
        ]
        plan["notes"] = f"{artifact_type} artifact detected; built and run in Docker."

    return plan
