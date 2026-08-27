use crate::package_manager::Package;
use serde::Deserialize;
use std::{fs, path::PathBuf, time::{Duration, SystemTime, UNIX_EPOCH}};

const CACHE_TTL: u64 = 12 * 60 * 60;
const CURATED: &[(&str, &str, &str, bool)] = &[
    ("Visual Studio Code", "microsoft/vscode", "code", false),
    ("Neovim", "neovim/neovim", "neovim", false),
    ("Helix", "helix-editor/helix", "helix", false),
    ("Zed", "zed-industries/zed", "zed", false),
    ("Alacritty", "alacritty/alacritty", "alacritty", false),
    ("Lazygit", "jesseduffield/lazygit", "lazygit", false),
    ("Brave Browser", "brave/brave-browser", "brave-bin", true),
    ("Chromium", "chromium/chromium", "chromium", false),
    ("OBS Studio", "obsproject/obs-studio", "obs-studio", false),
    ("VLC", "videolan/vlc", "vlc", false),
    ("GIMP", "GNOME/gimp", "gimp", false),
    ("Blender", "blender/blender", "blender", false),
    ("Bitwarden", "bitwarden/clients", "bitwarden", false),
    ("Syncthing", "syncthing/syncthing", "syncthing", false),
    ("btop", "aristocratos/btop", "btop", false),
    ("Lutris", "lutris/lutris", "lutris", false),
    ("LibreOffice", "LibreOffice/core", "libreoffice-fresh", false),
    ("Signal Desktop", "signalapp/Signal-Desktop", "signal-desktop", false),
    ("Docker", "moby/moby", "docker", false),
    ("Ghostty", "ghostty-org/ghostty", "ghostty", false),
];

#[derive(Debug, Deserialize, Serialize)]
struct CacheEntry { stars: Option<u64>, fetched_at: u64 }

use serde::Serialize;

fn cache_path() -> PathBuf {
    std::env::var_os("XDG_CACHE_HOME").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(std::env::var_os("HOME").unwrap_or_default()).join(".cache")).join("appstore/gh_stars.json")
}

pub fn suggested() -> Vec<Package> {
    let installed = crate::package_manager::installed().into_iter().map(|p| p.name).collect::<std::collections::HashSet<_>>();
    let path = cache_path();
    let mut cache: std::collections::HashMap<String, CacheEntry> = fs::read_to_string(&path).ok().and_then(|text| serde_json::from_str(&text).ok()).unwrap_or_default();
    let now = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or(Duration::ZERO).as_secs();
    let client = reqwest::blocking::Client::new();
    let mut rate_limited = false;
    for (_, repo, _, _) in CURATED {
        let stale = cache.get(*repo).map(|entry| now.saturating_sub(entry.fetched_at) > CACHE_TTL).unwrap_or(true);
        if stale && !rate_limited {
            match client.get(format!("https://api.github.com/repos/{repo}")).header("User-Agent", "appstore-gtk-app").send() {
                Ok(response) if response.status().as_u16() == 403 || response.status().as_u16() == 429 => rate_limited = true,
                Ok(response) => { cache.insert((*repo).into(), CacheEntry { stars: response.json::<serde_json::Value>().ok().and_then(|data| data["stargazers_count"].as_u64()), fetched_at: now }); },
                Err(_) => {},
            };
        }
    }
    if let Some(parent) = path.parent() { let _ = fs::create_dir_all(parent); }
    if let Ok(json) = serde_json::to_string(&cache) { let _ = fs::write(path, json); }
    let mut packages = CURATED.iter().map(|(display, repo, name, is_aur)| {
        let source = if *is_aur { "aur" } else { "repo" };
        Package { name: (*name).into(), version: String::new(), repo: source.into(), description: String::new(), installed: installed.contains(*name), source: source.into(), stars: cache.get(*repo).and_then(|entry| entry.stars), display: Some((*display).into()) }
    }).collect::<Vec<_>>();
    packages.sort_by_key(|package| (package.stars.is_none(), std::cmp::Reverse(package.stars.unwrap_or(0))));
    packages
}
