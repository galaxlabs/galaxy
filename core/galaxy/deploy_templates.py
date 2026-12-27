"""Safe, injection-free Nginx / systemd / Supervisor config generators.

Foundation for UI-driven custom domain, reverse proxy, and SSL provisioning
on user-owned VPS / Linux servers.
"""

from __future__ import annotations

import re

_DOMAIN_RE = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_SAFE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,48}$")


def validate_domain(domain: str) -> str:
    d = (domain or "").strip().lower()
    if not _DOMAIN_RE.match(d):
        raise ValueError(f"Invalid domain name: {domain!r}")
    return d


def validate_service_name(name: str) -> str:
    n = (name or "").strip().lower()
    if not _SAFE_NAME_RE.match(n):
        raise ValueError(f"Invalid service name: {name!r}")
    return n


def render_nginx_site(
    domain: str,
    *,
    upstream_port: int,
    upstream_host: str = "127.0.0.1",
    enable_ssl: bool = True,
) -> str:
    d = validate_domain(domain)
    port = int(upstream_port)
    if not 1 <= port <= 65535:
        raise ValueError(f"Invalid port: {port}")
    if not re.match(r"^[0-9.a-zA-Z-]+$", upstream_host):
        raise ValueError(f"Invalid upstream host: {upstream_host!r}")
    if enable_ssl:
        return (
            f"server {{\n"
            f"    listen 80;\n"
            f"    server_name {d};\n"
            f"    return 301 https://$host$request_uri;\n"
            f"}}\n\n"
            f"server {{\n"
            f"    listen 443 ssl http2;\n"
            f"    server_name {d};\n"
            f"    ssl_certificate /etc/letsencrypt/live/{d}/fullchain.pem;\n"
            f"    ssl_certificate_key /etc/letsencrypt/live/{d}/privkey.pem;\n"
            f"    client_max_body_size 30m;\n"
            f"    location / {{\n"
            f"        proxy_pass http://{upstream_host}:{port};\n"
            f"        proxy_set_header Host $host;\n"
            f"        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n"
            f"        proxy_set_header X-Forwarded-Proto $scheme;\n"
            f"    }}\n"
            f"}}\n"
        )
    return (
        f"server {{\n"
        f"    listen 80;\n"
        f"    server_name {d};\n"
        f"    client_max_body_size 30m;\n"
        f"    location / {{\n"
        f"        proxy_pass http://{upstream_host}:{port};\n"
        f"        proxy_set_header Host $host;\n"
        f"        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n"
        f"        proxy_set_header X-Forwarded-Proto $scheme;\n"
        f"    }}\n"
        f"}}\n"
    )


def render_systemd_unit(
    service_name: str,
    *,
    working_dir: str,
    python_bin: str,
    port: int,
    user: str = "galaxy",
) -> str:
    name = validate_service_name(service_name)
    safe_port = int(port)
    if not 1 <= safe_port <= 65535:
        raise ValueError(f"Invalid port: {safe_port}")
    return (
        f"[Unit]\n"
        f"Description=Galaxy Site ({name})\n"
        f"After=network.target postgresql.service\n\n"
        f"[Service]\n"
        f"Type=simple\n"
        f"User={user}\n"
        f"WorkingDirectory={working_dir}\n"
        f"ExecStart={python_bin} -m uvicorn galaxy.web.serve:app_factory --factory --host 127.0.0.1 --port {safe_port} --proxy-headers\n"
        f"Restart=on-failure\n"
        f"RestartSec=3\n"
        f"NoNewPrivileges=true\n"
        f"PrivateTmp=true\n"
        f"ProtectSystem=full\n\n"
        f"[Install]\n"
        f"WantedBy=multi-user.target\n"
    )


def render_supervisor_conf(
    program_name: str,
    *,
    working_dir: str,
    command: str,
    user: str = "galaxy",
) -> str:
    name = validate_service_name(program_name)
    return (
        f"[program:{name}]\n"
        f"directory={working_dir}\n"
        f"command={command}\n"
        f"user={user}\n"
        f"autostart=true\n"
        f"autorestart=true\n"
        f"stopasgroup=true\n"
        f"killasgroup=true\n"
        f"redirect_stderr=true\n"
    )
