use regex::Regex;
use std::process::Command;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Package {
    pub name: String,
    pub version: String,
    pub repo: String,
    pub description: String,
    pub installed: bool,
    pub source: String,
    pub stars: Option<u64>,
    pub display: Option<String>,
}

impl Package {
    pub fn new(name: &str, version: &str, repo: &str, description: &str, installed: bool, source: &str) -> Self {
        Self { name: name.into(), version: version.into(), repo: repo.into(), description: description.into(), installed, source: source.into(), stars: None, display: None }
    }
}

pub fn format_stars(count: Option<u64>) -> Option<String> {
    count.map(|count| {
        if count >= 1_000_000 { format!("★ {:.1}m", count as f64 / 1_000_000.0) }
        else if count >= 1_000 { format!("★ {:.1}k", count as f64 / 1_000.0) }
        else { format!("★ {count}") }
    })
}

pub fn parse_search_output(text: &str, source: &str) -> Vec<Package> {
    let header = Regex::new(r"^(\S+)/(\S+)\s+(\S+)(.*)$").unwrap();
    let installed = Regex::new(r"(?i)\[installed[^\]]*\]").unwrap();
    let lines: Vec<&str> = text.lines().collect();
    let mut packages = Vec::new();
    let mut index = 0;
    while index < lines.len() {
        if let Some(captures) = header.captures(lines[index]) {
            let description = if index + 1 < lines.len() && lines[index + 1].chars().next().is_some_and(char::is_whitespace) {
                index += 1;
                lines[index].trim()
            } else { "" };
            packages.push(Package::new(
                &captures[2], &captures[3], &captures[1], description,
                installed.is_match(&captures[4]), source,
            ));
        }
        index += 1;
    }
    packages
}

fn run(command: &str, args: &[&str]) -> String {
    Command::new(command).args(args).output().map(|output| String::from_utf8_lossy(&output.stdout).into_owned()).unwrap_or_default()
}

pub fn dependency_check(package: &Package) -> String {
    let output = Command::new("pacman")
        .args(["-Sp", "--print-format", "%n %v", &package.name])
        .output();
    match output {
        Ok(output) if output.status.success() => String::from_utf8_lossy(&output.stdout).trim().to_string(),
        Ok(output) => String::from_utf8_lossy(&output.stderr).trim().to_string(),
        Err(error) => format!("Dependency check failed: {error}"),
    }
}

pub fn run_authenticated(package: &Package, remove: bool) -> std::io::Result<()> {
    let operation = if remove { "-Rns" } else { "-S" };
    let command = if package.source == "aur" { "paru" } else { "pacman" };
    Command::new("pkexec")
        .args([command, operation, &package.name])
        .spawn()
        .map(|_| ())
}

    pub fn update_system() -> std::io::Result<()> {
        Command::new("pkexec")
        .args(["pacman", "-Syu"])
        .spawn()
        .map(|_| ())
    }

pub fn search(term: &str) -> Vec<Package> {
    let mut packages = parse_search_output(&run("pacman", &["-Ss", term]), "repo");
    packages.extend(parse_search_output(&run("paru", &["-Ssa", term]), "aur"));
    packages
}

pub fn installed() -> Vec<Package> {
    let foreign_output = run("pacman", &["-Qmq"]);
    let foreign: std::collections::HashSet<_> = foreign_output.lines().map(str::trim).collect();
    run("pacman", &["-Qe"]).lines().filter_map(|line| {
        let mut parts = line.split_whitespace();
        let name = parts.next()?;
        let version = parts.next()?;
        let source = if foreign.contains(name) { "aur" } else { "repo" };
        Some(Package::new(name, version, source, "", true, source))
    }).collect()
}

pub fn updates() -> Vec<(String, String, String, String)> {
    let update = Regex::new(r"^(\S+)\s+(\S+)\s*->\s*(\S+)").unwrap();
    fn parse_updates(output: &str, source: &str, update: &Regex) -> Vec<(String, String, String, String)> {
        output.lines().filter_map(|line| {
        let captures = update.captures(line)?;
        Some((captures[1].into(), captures[2].into(), captures[3].into(), source.into()))
        }).collect()
    }
    let mut updates = parse_updates(&run("checkupdates", &[]), "repo", &update);
    updates.extend(parse_updates(&run("paru", &["-Qua"]), "aur", &update));
    updates
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_search_output() {
        let packages = parse_search_output("extra/kitty 1.0 [installed]\n    Terminal\ncommunity/demo 2.0\n    Demo app", "repo");
        assert_eq!(packages.len(), 2);
        assert!(packages[0].installed);
        assert_eq!(packages[0].description, "Terminal");
        assert!(!packages[1].installed);
    }

    #[test]
    fn formats_stars() {
        assert_eq!(format_stars(None), None);
        assert_eq!(format_stars(Some(42)).as_deref(), Some("★ 42"));
        assert_eq!(format_stars(Some(1_200)).as_deref(), Some("★ 1.2k"));
        assert_eq!(format_stars(Some(1_500_000)).as_deref(), Some("★ 1.5m"));
    }
}
