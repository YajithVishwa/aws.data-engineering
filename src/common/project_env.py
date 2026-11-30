"""Reads config/project.env, so Python uses the same settings as the PowerShell scripts."""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_env():
    env = {}
    path = ROOT / "config" / "project.env"
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = re.sub(r"\$\{(\w+)\}", lambda m: env.get(m.group(1), ""), value.strip())
    os.environ.setdefault("AWS_REGION", env.get("AWS_REGION", "ap-southeast-2"))
    os.environ.setdefault("AWS_DEFAULT_REGION", env.get("AWS_REGION", "ap-southeast-2"))
    return env


def render(text, env):
    return re.sub(r"\$\{(\w+)\}", lambda m: env.get(m.group(1), m.group(0)), text)
