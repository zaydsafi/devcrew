"""Test setup: a real local server, an isolated data folder, the offline fake model, no Docker."""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ["DEVCREW_HOME"] = tempfile.mkdtemp(prefix="devcrew-unit-")
os.environ["DEVCREW_NO_DOCKER"] = "1"
os.environ["DEVCREW_FAKE"] = "1"

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import httpx  # noqa: E402
import pytest  # noqa: E402


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def server():
    """A real uvicorn process, so background run tasks behave as in production."""
    home = tempfile.mkdtemp(prefix="devcrew-test-")
    port = _free_port()
    env = os.environ.copy()
    env.update({"DEVCREW_HOME": home, "DEVCREW_FAKE": "1", "DEVCREW_NO_DOCKER": "1"})
    log = open(Path(home) / "server.log", "wb")
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=str(BACKEND), env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 25
    while time.time() < deadline:
        try:
            if httpx.get(f"{base_url}/api/health", timeout=1).status_code == 200:
                break
        except Exception:
            time.sleep(0.2)
    else:
        process.terminate()
        raise RuntimeError("Test server did not start: " + (Path(home) / "server.log").read_text("utf-8", errors="ignore")[-2000:])
    yield base_url
    process.terminate()
    try:
        process.wait(5)
    except subprocess.TimeoutExpired:
        process.kill()
    log.close()


@pytest.fixture()
def client(server):
    with httpx.Client(base_url=server, timeout=30) as http:
        http.put("/api/settings", json={"demo_mode": True, "require_command_approval": False, "test_command": ""})
        yield http


@pytest.fixture()
def project(tmp_path: Path, client) -> dict:
    folder = tmp_path / "project"
    folder.mkdir()
    response = client.post("/api/projects/open", json={"path": str(folder)})
    assert response.status_code == 200, response.text
    return response.json()


requires_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
