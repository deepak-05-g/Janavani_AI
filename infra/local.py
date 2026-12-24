"""Start a loopback-only demo with local credentials or run isolated API tests."""
import argparse
import os
from pathlib import Path
import secrets
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LOCAL = HERE / ".env"
KEYS = ("DB_PASSWORD", "AUTH_SECRET", "DEMO_SUBMITTER_PASSWORD",
        "DEMO_REVIEWER_PASSWORD", "DEMO_ADMIN_PASSWORD")


def initialize():
    if not LOCAL.exists():
        fd = os.open(LOCAL, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as output:
            for key in KEYS:
                output.write(f"JANAVANI_{key}={secrets.token_hex(24)}\n")
        print("Created infra/.env. Keep this file private and retain it with the demo database.")
    values = dict(line.split("=", 1) for line in LOCAL.read_text(encoding="utf-8").splitlines()
                  if "=" in line and not line.startswith("#"))
    if not all(values.get("JANAVANI_" + key) for key in KEYS):
        raise SystemExit("Missing settings in infra/.env. Existing file preserved.")
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "up", "stop", "test", "examples"])
    action = parser.parse_args().action
    if action == "stop" and not LOCAL.exists():
        raise SystemExit("No local configuration.")
    config = initialize()
    if action == "init":
        return
    command = ["docker", "compose", "--env-file", str(LOCAL), "-f", str(HERE / "docker-compose.yml")]
    env = {**os.environ, **config}
    if action in {"up", "stop"}:
        args = ["up", "-d", "--build", "--wait"] if action == "up" else ["stop"]
        subprocess.run(command + args, env=env, check=True)
    elif action == "test":
        api = HERE.parent / "services/api"
        python = api / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
        if not python.exists():
            raise SystemExit("Create services/api/.venv per services/api/README.md first.")
        port = env.get("JANAVANI_POSTGRES_PORT", "5434")
        env["JANAVANI_DATABASE_URL"] = (
            "postgresql+psycopg://janavani:" + config["JANAVANI_DB_PASSWORD"] +
            f"@127.0.0.1:{port}/janavani"
        )
        sys.exit(subprocess.call([str(python), "-m", "pytest", "-q", "tests"], env=env, cwd=api))
    else:
        import json
        import urllib.request

        url = "http://127.0.0.1:" + env.get("JANAVANI_API_PORT", "8000") + "/v1/"
        def post(path, data, **headers):
            req = urllib.request.Request(url + path, json.dumps(data).encode(),
                                         {"Content-Type": "application/json", **headers})
            with urllib.request.urlopen(req, timeout=15) as res:
                return json.load(res)
        auth = post("auth/login", {"username": "submitter@janavani.demo",
                                   "password": config["JANAVANI_DEMO_SUBMITTER_PASSWORD"]})
        for item in json.loads((HERE.parent / "fixtures/submissions.json").read_text(encoding="utf-8")):
            ack = post("submissions", item, Authorization="Bearer " + auth["access_token"],
                       **{"Idempotency-Key": item["submission_id"]})
            print(ack["template_id"], "replayed" if ack["idempotent_replay"] else "accepted")


if __name__ == "__main__":
    main()
