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
    let stale_repos: Vec<&str> = CURATED.iter()
        .map(|(_, repo, _, _)| *repo)
        .filter(|repo| cache.get(*repo).map(|entry| now.saturating_sub(entry.fetched_at) > CACHE_TTL).unwrap_or(true))
        .collect();
    // Fetch stale repos concurrently instead of one request at a time; a slow/unresponsive
    // GitHub API otherwise blocked the whole "Suggested" tab for many seconds on launch.
    // Share a single client: each blocking::Client spins up its own Tokio runtime, so
    // building one per thread was burning multiple seconds of CPU on every launch.
    let client = reqwest::blocking::Client::builder()
        .timeout(Duration::from_secs(4))
        .build()
        .unwrap_or_else(|_| reqwest::blocking::Client::new());
    let rate_limited = std::sync::atomic::AtomicBool::new(false);
    let fetched: Vec<(&str, Option<u64>)> = std::thread::scope(|scope| {
        stale_repos.iter().map(|repo| {
            let rate_limited = &rate_limited;
            let client = &client;
            scope.spawn(move || {
                if rate_limited.load(std::sync::atomic::Ordering::Relaxed) { return (*repo, None); }
                match client.get(format!("https://api.github.com/repos/{repo}")).header("User-Agent", "appstore-gtk-app").send() {
                    Ok(response) if response.status().as_u16() == 403 || response.status().as_u16() == 429 => {
                        rate_limited.store(true, std::sync::atomic::Ordering::Relaxed);
                        (*repo, None)
                    }
                    Ok(response) => (*repo, response.json::<serde_json::Value>().ok().and_then(|data| data["stargazers_count"].as_u64())),
                    Err(_) => (*repo, None),
                }
            })
        }).collect::<Vec<_>>().into_iter().filter_map(|handle| handle.join().ok()).collect()
    });
    for (repo, stars) in fetched {
        if stars.is_some() || !rate_limited.load(std::sync::atomic::Ordering::Relaxed) {
            cache.insert(repo.into(), CacheEntry { stars, fetched_at: now });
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
