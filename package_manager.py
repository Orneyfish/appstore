"""Pacman and paru operations used by the application."""

import re
import shutil
import subprocess
import threading


TERMINALS = [["kitty", "--hold", "-e"], ["alacritty", "--hold", "-e"]]
INSTALLED_RE = re.compile(r"\[installed[^\]]*\]", re.I)
HEADER_RE = re.compile(r"^(\S+)/(\S+)\s+(\S+)(.*)$")
UPDATE_RE = re.compile(r"^(\S+)\s+(\S+)\s*->\s*(\S+)")


class Pkg:
    def __init__(self, name, version, repo, description, installed, source,
                 stars=None, display=None):
        self.name = name
        self.version = version
        self.repo = repo
        self.description = description
        self.installed = installed
        self.source = source
        self.stars = stars
        self.display = display


def format_stars(count):
    if count is None:
        return None
    if count >= 1_000_000:
        return f"★ {count / 1_000_000:.1f}m"
    if count >= 1_000:
        return f"★ {count / 1_000:.1f}k"
    return f"★ {count}"


def find_terminal():
    for terminal in TERMINALS:
        if shutil.which(terminal[0]):
            return terminal
    return None


def run(command, timeout=60):
    try:
        process = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout
        )
        return process.stdout
    except Exception:
        return ""


def parse_ss_output(text, source):
    packages = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if line and not line[0].isspace():
            match = HEADER_RE.match(line)
            if match:
                repo, name, version, rest = match.groups()
                installed = bool(INSTALLED_RE.search(rest))
                description = ""
                if index + 1 < len(lines) and lines[index + 1][:1].isspace():
                    description = lines[index + 1].strip()
                    index += 1
                packages.append(Pkg(
                    name, version, repo, description, installed, source
                ))
        index += 1
    return packages


def search_packages(term):
    output = {}

    def search_repo():
        output["repo"] = parse_ss_output(run(["pacman", "-Ss", term]), "repo")

    def search_aur():
        output["aur"] = parse_ss_output(run(["paru", "-Ssa", term]), "aur")

    threads = [threading.Thread(target=search_repo), threading.Thread(target=search_aur)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return output.get("repo", []) + output.get("aur", [])


def list_installed():
    foreign = set(run(["pacman", "-Qmq"]).split())
    packages = []
    for line in run(["pacman", "-Qe"]).splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        name, version = parts
        source = "aur" if name in foreign else "repo"
        packages.append(Pkg(name, version, source, "", True, source))
    return packages


def list_updates():
    updates = []
    for line in run(["checkupdates"], timeout=30).splitlines():
        match = UPDATE_RE.match(line)
        if match:
            name, old, new = match.groups()
            updates.append((name, old, new, "repo"))
    for line in run(["paru", "-Qua"], timeout=30).splitlines():
        match = UPDATE_RE.match(line)
        if match:
            name, old, new = match.groups()
            updates.append((name, old, new, "aur"))
    return updates


def get_installed_set():
    return set(run(["pacman", "-Qq"]).split())
