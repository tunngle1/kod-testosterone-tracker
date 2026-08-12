"""Одноразовый деплой на VPS через SSH. Пароль — только из env DEPLOY_SSH_PASSWORD."""

from __future__ import annotations

import io
import os
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = os.environ.get("DEPLOY_SSH_HOST", "200.165.231.215")
USER = os.environ.get("DEPLOY_SSH_USER", "root")
REMOTE_DIR = "/opt/tracker-bot"

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "uploads", ".cursor"}
SKIP_FILES = {".env", "tracker.db", ".DS_Store"}
SKIP_SUFFIXES = {".pyc", ".log", ".xlsx"}


def _should_skip(path: Path) -> bool:
    if any(part in SKIP_DIRS for part in path.parts):
        return True
    if path.name in SKIP_FILES:
        return True
    if path.suffix in SKIP_SUFFIXES:
        return True
    return False


def _build_env() -> str:
    env_local = ROOT / ".env"
    lines = env_local.read_text(encoding="utf-8").splitlines()
    new_lines: list[str] = []
    for line in lines:
        if line.startswith("WEBHOOK_PUBLIC_URL="):
            new_lines.append(f"WEBHOOK_PUBLIC_URL=http://{HOST}:8080")
        else:
            new_lines.append(line)
    return "\n".join(new_lines) + "\n"


def _build_archive(*, include_env: bool) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for p in sorted(ROOT.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(ROOT)
            if _should_skip(rel):
                continue
            arcname = rel.as_posix()
            if p.suffix in {".sh", ".service"}:
                data = p.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
                info = tarfile.TarInfo(name=arcname)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
            else:
                tar.add(p, arcname=arcname)
        if include_env:
            env_data = _build_env().encode("utf-8")
            info = tarfile.TarInfo(name=".env")
            info.size = len(env_data)
            tar.addfile(info, io.BytesIO(env_data))
    return buf.getvalue()


def _remote_file_exists(sftp, path: str) -> bool:
    try:
        sftp.stat(path)
        return True
    except OSError:
        return False


def main() -> int:
    password = os.environ.get("DEPLOY_SSH_PASSWORD")
    if not password:
        print("DEPLOY_SSH_PASSWORD не задан", file=sys.stderr)
        return 1
    if not (ROOT / ".env").exists():
        print(".env не найден локально", file=sys.stderr)
        return 1

    try:
        import paramiko
    except ImportError:
        print("Установи paramiko: pip install paramiko", file=sys.stderr)
        return 1

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    print(f"Подключение к {USER}@{HOST}...")
    client.connect(HOST, username=USER, password=password, timeout=60, banner_timeout=60, auth_timeout=60)

    sftp = client.open_sftp()
    remote_env = f"{REMOTE_DIR}/.env"
    include_env = not _remote_file_exists(sftp, remote_env)
    if include_env:
        print("Первый деплой: загружаю .env на сервер")
    else:
        print("Обновление: .env и tracker.db на сервере сохраняются")

    archive = _build_archive(include_env=include_env)
    print(f"Архив: {len(archive) // 1024} KB")

    stdin, stdout, stderr = client.exec_command(f"mkdir -p {REMOTE_DIR}")
    stdout.channel.recv_exit_status()

    remote_tar = f"{REMOTE_DIR}/release.tar.gz"
    with sftp.file(remote_tar, "wb") as rf:
        rf.write(archive)
    sftp.close()

    install_cmds = f"""
set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip curl
cd {REMOTE_DIR}
python3 -m venv .venv
.venv/bin/pip install --upgrade pip -q
.venv/bin/pip install -r requirements.txt -q
cp deploy/tracker-bot.service /etc/systemd/system/tracker-bot.service
systemctl daemon-reload
systemctl enable tracker-bot.service
systemctl restart tracker-bot.service
if command -v ufw >/dev/null 2>&1; then
  ufw allow OpenSSH || true
  ufw allow 8080/tcp || true
  ufw --force enable || true
fi
sleep 2
systemctl --no-pager status tracker-bot.service || true
curl -sf http://127.0.0.1:8080/health && echo ' health OK' || echo ' health pending'
"""
    cmd = (
        f"mkdir -p {REMOTE_DIR} && "
        f"cd {REMOTE_DIR} && "
        f"[ -f tracker.db ] && cp tracker.db /tmp/tracker.db.bak || true && "
        f"[ -f .env ] && cp .env /tmp/tracker-bot.env.bak || true && "
        f"tar xzf release.tar.gz && rm release.tar.gz && "
        f"[ -f /tmp/tracker.db.bak ] && mv /tmp/tracker.db.bak tracker.db || true && "
        f"[ -f /tmp/tracker-bot.env.bak ] && mv /tmp/tracker-bot.env.bak .env || true && "
        f"bash -s <<'EOS'\n{install_cmds}\nEOS"
    )
    print("Установка на сервере...")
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
        print(f"Ошибка установки, код {code}", file=sys.stderr)
        return code

    print("Деплой завершён.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
