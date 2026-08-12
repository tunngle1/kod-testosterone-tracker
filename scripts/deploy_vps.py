"""Одноразовый деплой на VPS через SSH/SFTP. Пароль — только из env DEPLOY_SSH_PASSWORD."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = os.environ.get("DEPLOY_SSH_HOST", "200.165.231.215")
USER = os.environ.get("DEPLOY_SSH_USER", "root")
REMOTE_DIR = "/opt/tracker-bot"

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "uploads", ".cursor"}
SKIP_FILES = {".env", "tracker.db", ".DS_Store"}
SKIP_SUFFIXES = {".pyc", ".log", ".xlsx"}


def _should_skip(path: Path) -> bool:
    parts = set(path.parts)
    if parts & SKIP_DIRS:
        return True
    if path.name in SKIP_FILES:
        return True
    if path.suffix in SKIP_SUFFIXES:
        return True
    return False


def _collect_files() -> list[Path]:
    files: list[Path] = []
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if _should_skip(rel):
            continue
        files.append(rel)
    return sorted(files)


def main() -> int:
    password = os.environ.get("DEPLOY_SSH_PASSWORD")
    if not password:
        print("DEPLOY_SSH_PASSWORD не задан", file=sys.stderr)
        return 1

    try:
        import paramiko
    except ImportError:
        print("Установи paramiko: pip install paramiko", file=sys.stderr)
        return 1

    env_local = ROOT / ".env"
    if not env_local.exists():
        print(".env не найден локально", file=sys.stderr)
        return 1

    env_text = env_local.read_text(encoding="utf-8")
    if "WEBHOOK_PUBLIC_URL=" in env_text and "WEBHOOK_PUBLIC_URL=\n" in env_text.replace("\r\n", "\n"):
        env_text = env_text.replace(
            "WEBHOOK_PUBLIC_URL=",
            f"WEBHOOK_PUBLIC_URL=http://{HOST}:8080",
            1,
        )
    elif "WEBHOOK_PUBLIC_URL=\n" in env_text.replace("\r\n", "\n") or env_text.rstrip().endswith("WEBHOOK_PUBLIC_URL="):
        env_text = env_text.rstrip() + f"\nWEBHOOK_PUBLIC_URL=http://{HOST}:8080\n"
    elif f"WEBHOOK_PUBLIC_URL=http://{HOST}" not in env_text:
        lines = env_text.splitlines()
        for i, line in enumerate(lines):
            if line.startswith("WEBHOOK_PUBLIC_URL="):
                lines[i] = f"WEBHOOK_PUBLIC_URL=http://{HOST}:8080"
                break
        else:
            lines.append(f"WEBHOOK_PUBLIC_URL=http://{HOST}:8080")
        env_text = "\n".join(lines) + "\n"

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    print(f"Подключение к {USER}@{HOST}...")
    client.connect(HOST, username=USER, password=password, timeout=30)

    stdin, stdout, stderr = client.exec_command(f"mkdir -p {REMOTE_DIR}")
    stdout.channel.recv_exit_status()

    sftp = client.open_sftp()

    def mkdir_p(remote_path: str) -> None:
        parts = remote_path.strip("/").split("/")
        cur = ""
        for part in parts:
            cur += f"/{part}"
            try:
                sftp.stat(cur)
            except OSError:
                try:
                    sftp.mkdir(cur)
                except OSError:
                    pass

    files = _collect_files()
    print(f"Загрузка {len(files)} файлов...")
    for rel in files:
        remote = f"{REMOTE_DIR}/{rel.as_posix()}"
        mkdir_p(str(Path(remote).parent))
        sftp.put(str(ROOT / rel), remote)

    # .env отдельно — не в git
    with sftp.file(f"{REMOTE_DIR}/.env", "w") as rf:
        rf.write(env_text)

    sftp.close()

    print("Установка на сервере...")
    cmd = f"cd {REMOTE_DIR} && chmod +x deploy/install.sh && bash deploy/install.sh"
    stdin, stdout, stderr = client.exec_command(cmd, get_pty=True)
    out = stdout.read().decode("utf-8", errors="replace")
    err = stderr.read().decode("utf-8", errors="replace")
    code = stdout.channel.recv_exit_status()
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    client.close()

    if code != 0:
        print(f"install.sh завершился с кодом {code}", file=sys.stderr)
        return code

    print("Деплой завершён.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
