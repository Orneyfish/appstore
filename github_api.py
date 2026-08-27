"""Curated applications and GitHub star metadata."""

import json
import os
import time
import urllib.error
import urllib.request

from gi.repository import GLib

from package_manager import Pkg, get_installed_set


STAR_CACHE_TTL = 12 * 3600
STAR_CACHE_PATH = os.path.join(GLib.get_user_cache_dir(), "appstore", "gh_stars.json")
CURATED_APPS = [
    ("Visual Studio Code", "microsoft/vscode", "code", False),
    ("Neovim", "neovim/neovim", "neovim", False),
    ("Helix", "helix-editor/helix", "helix", False),
    ("Zed", "zed-industries/zed", "zed", False),
    ("Alacritty", "alacritty/alacritty", "alacritty", False),
    ("Micro", "zyedidia/micro", "micro", False),
    ("Lazygit", "jesseduffield/lazygit", "lazygit", False),
    ("Fish shell", "fish-shell/fish-shell", "fish", False),
    ("Starship prompt", "starship/starship", "starship", False),
    ("Brave Browser", "brave/brave-browser", "brave-bin", True),
    ("Chromium", "chromium/chromium", "chromium", False),
    ("qutebrowser", "qutebrowser/qutebrowser", "qutebrowser", False),
    ("OBS Studio", "obsproject/obs-studio", "obs-studio", False),
    ("VLC", "videolan/vlc", "vlc", False),
    ("mpv", "mpv-player/mpv", "mpv", False),
    ("Audacity", "audacity/audacity", "audacity", False),
    ("Shotcut", "mltframework/shotcut", "shotcut", False),
    ("Kdenlive", "KDE/kdenlive", "kdenlive", False),
    ("GIMP", "GNOME/gimp", "gimp", False),
    ("Inkscape", "inkscape/inkscape", "inkscape", False),
    ("Blender", "blender/blender", "blender", False),
    ("Krita", "KDE/krita", "krita", False),
    ("Flameshot", "flameshot-org/flameshot", "flameshot", False),
    ("Peek", "phw/peek", "peek", False),
    ("Bitwarden", "bitwarden/clients", "bitwarden", False),
    ("KeePassXC", "keepassxreboot/keepassxc", "keepassxc", False),
    ("Joplin", "laurent22/joplin", "joplin-desktop", False),
    ("Standard Notes", "standardnotes/app", "standardnotes-bin", True),
    ("Syncthing", "syncthing/syncthing", "syncthing", False),
    ("qBittorrent", "qbittorrent/qBittorrent", "qbittorrent", False),
    ("Transmission", "transmission/transmission", "transmission-gtk", False),
    ("Zathura", "pwmt/zathura", "zathura", False),
    ("Nautilus (Files)", "GNOME/nautilus", "nautilus", False),
    ("Ranger", "ranger/ranger", "ranger", False),
    ("btop", "aristocratos/btop", "btop", False),
    ("htop", "htop-dev/htop", "htop", False),
    ("Fastfetch", "fastfetch-cli/fastfetch", "fastfetch", False),
    ("Lutris", "lutris/lutris", "lutris", False),
    ("Heroic Games Launcher", "Heroic-Games-Launcher/HeroicGamesLauncher", "heroic-games-launcher-bin", True),
    ("LibreOffice", "LibreOffice/core", "libreoffice-fresh", False),
    ("Signal Desktop", "signalapp/Signal-Desktop", "signal-desktop", False),
    ("Element (Matrix)", "element-hq/element-desktop", "element-desktop", False),
    ("GNU Emacs", "emacs-mirror/emacs", "emacs", False),
    ("Docker", "moby/moby", "docker", False),
    ("Podman", "containers/podman", "podman", False),
    ("Wireshark", "wireshark/wireshark", "wireshark-qt", False),
    ("Wezterm", "wezterm/wezterm", "wezterm", False),
    ("Foot terminal", "dnkl/foot", "foot", False),
    ("Ghostty", "ghostty-org/ghostty", "ghostty", False),
    ("Yazi", "sxyazi/yazi", "yazi", False),
    ("Zellij", "zellij-org/zellij", "zellij", False),
    ("Tmux", "tmux/tmux", "tmux", False),
]


class RateLimited(Exception):
    pass


def load_star_cache():
    try:
        with open(STAR_CACHE_PATH) as cache_file:
            return json.load(cache_file)
    except (OSError, ValueError):
        return {}


def save_star_cache(cache):
    try:
        os.makedirs(os.path.dirname(STAR_CACHE_PATH), exist_ok=True)
        with open(STAR_CACHE_PATH, "w") as cache_file:
            json.dump(cache, cache_file)
    except OSError:
        pass


def fetch_github_stars(owner_repo):
    url = f"https://api.github.com/repos/{owner_repo}"
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "appstore-gtk-app"},
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            return json.load(response).get("stargazers_count")
    except urllib.error.HTTPError as error:
        if error.code in (403, 429):
            raise RateLimited from error
        return None
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None


def load_suggested(force=False):
    installed = get_installed_set()
    cache = load_star_cache()
    now = time.time()
    rate_limited = False
    for display, owner_repo, pkgname, is_aur in CURATED_APPS:
        entry = cache.get(owner_repo)
        stale = not entry or now - entry.get("fetched_at", 0) > STAR_CACHE_TTL
        if (force or stale) and not rate_limited:
            try:
                cache[owner_repo] = {"stars": fetch_github_stars(owner_repo), "fetched_at": now}
            except RateLimited:
                rate_limited = True
    save_star_cache(cache)
    packages = []
    for display, owner_repo, pkgname, is_aur in CURATED_APPS:
        entry = cache.get(owner_repo) or {}
        source = "aur" if is_aur else "repo"
        packages.append(Pkg(pkgname, "", source, "", pkgname in installed,
                            source, stars=entry.get("stars"), display=display))
    packages.sort(key=lambda package: (package.stars is None, -(package.stars or 0)))
    return packages
