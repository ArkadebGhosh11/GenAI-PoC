import os
from openai import OpenAI

client = OpenAI()

def suggest_dockerfile(artifact_file, artifact_type):
    """
    Uses LLM to generate a Dockerfile dynamically based on artifact type.
    """
    prompt = f"""
    You are a DevOps assistant.
    Generate a minimal Dockerfile for a {artifact_type} application with the artifact file: {artifact_file}.
    It will run on a local Docker engine for testing.
    
    Use best practices:
    - small base image
    - expose port 8080
    - run the app simply
    - keep it short and readable
    """
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}]
    )

    dockerfile_content = response.choices[0].message.content.strip()

    dockerfile_path = os.path.join(os.path.dirname(artifact_file), "Dockerfile")
    with open(dockerfile_path, "w") as f:
        f.write(dockerfile_content)

    return dockerfile_path


def suggest_deployment_plan(artifact_path, artifact_type):
    """
    Uses LLM to infer deployment steps if the artifact type is unknown
    or if you want more flexible reasoning.
    """
    prompt = f"""
    You are a deployment planner.
    Given this artifact path: {artifact_path}
    and artifact type: {artifact_type},
    suggest a set of shell commands to deploy it locally using Docker.
    """

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}]
    )

    return response.choices[0].message.content.strip()
