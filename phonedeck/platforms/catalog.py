"""Apps comuns sugeridos na primeira execução (só entram os que estiverem instalados)."""

from __future__ import annotations

# (id, nome no painel, nomes possíveis no sistema, argumentos, selo)
CATALOG: list[tuple[str, str, list[str], list[str], str | None]] = [
    ("terminal", "Terminal", ["Terminal", "Windows Terminal", "GNOME Terminal", "Konsole", "Console"], [], None),
    ("iterm", "iTerm", ["iTerm"], [], None),
    ("warp", "Warp", ["Warp"], [], None),
    ("ghostty", "Ghostty", ["Ghostty"], [], None),
    ("vscode", "VS Code", ["Visual Studio Code", "Code"], [], None),
    ("cursor", "Cursor", ["Cursor"], [], None),
    ("chrome", "Chrome", ["Google Chrome"], [], None),
    ("chrome-incognito", "Chrome anônimo", ["Google Chrome"], ["--incognito"], "anônimo"),
    ("firefox", "Firefox", ["Firefox", "Mozilla Firefox", "Firefox Web Browser"], [], None),
    ("slack", "Slack", ["Slack"], [], None),
    ("teams", "Teams", ["Microsoft Teams", "Microsoft Teams (work or school)", "Teams"], [], None),
    ("outlook", "Outlook", ["Microsoft Outlook", "Outlook", "Outlook (new)"], [], None),
    ("notion", "Notion", ["Notion"], [], None),
    ("obsidian", "Obsidian", ["Obsidian"], [], None),
    ("postman", "Postman", ["Postman"], [], None),
    ("docker", "Docker", ["Docker", "Docker Desktop"], [], None),
    ("spotify", "Spotify", ["Spotify"], [], None),
]

MAX_SUGGESTED = 12


def suggest(inventory: list[dict]) -> list[dict]:
    by_name = {}
    for item in inventory:
        by_name.setdefault(item["name"].lower(), item)
    apps = []
    for app_id, label, names, args, badge in CATALOG:
        item = next((by_name[n.lower()] for n in names if n.lower() in by_name), None)
        if item is None:
            continue
        apps.append({"id": app_id, "name": label, "target": item["target"], "args": list(args), "badge": badge})
        if len(apps) >= MAX_SUGGESTED:
            break
    return apps
