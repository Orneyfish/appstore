use appstore::{github_api, package_manager, theme};
use gtk4 as gtk;
use gtk::prelude::*;
use libadwaita as adw;
use adw::prelude::*;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

fn row(package: &package_manager::Package) -> adw::ActionRow {
    let title = package.display.as_deref().unwrap_or(&package.name);
    let row = adw::ActionRow::builder().title(title).subtitle(if package.description.is_empty() { &package.version } else { &package.description }).build();
    row.add_prefix(&gtk::Label::builder().label(if package.source == "aur" { "AUR" } else { &package.repo }).css_classes(["dim-label", "caption"]).build());
    if let Some(stars) = package_manager::format_stars(package.stars) { row.add_suffix(&gtk::Label::builder().label(stars).css_classes(["dim-label", "caption"]).build()); }
    let action = if package.installed { "Uninstall" } else { "Install" };
    let package_name = package.name.clone();
    let installed = package.installed;
    let button = gtk::Button::builder().label(action).valign(gtk::Align::Center).build();
    button.add_css_class(if installed { "destructive-action" } else { "suggested-action" });
    button.connect_clicked(move |_| {
        let operation = if installed { "-Rns" } else { "-S" };
        let _ = package_manager::run_in_terminal(&["paru", operation, &package_name]);
    });
    row.add_suffix(&button);
    row
}

fn list_page<F>(title: &str, loader: F) -> gtk::Stack
where F: FnOnce() -> Vec<package_manager::Package> + Send + 'static {
    let stack = gtk::Stack::builder().vexpand(true).build();
    let spinner = gtk::Spinner::builder().spinning(true).build();
    stack.add_named(&spinner, Some("loading"));
    let list = gtk::ListBox::builder().selection_mode(gtk::SelectionMode::None).css_classes(["boxed-list"]).margin_top(12).margin_bottom(12).margin_start(12).margin_end(12).build();
    let scroll = gtk::ScrolledWindow::builder().vexpand(true).child(&list).build();
    stack.add_named(&scroll, Some("results"));
    let result = Arc::new(Mutex::new(None));
    let result_for_worker = Arc::clone(&result);
    thread::spawn(move || {
        *result_for_worker.lock().expect("loader result lock") = Some(loader());
    });
    let list_for_poll = list.clone();
    let stack_for_poll = stack.clone();
    gtk::glib::timeout_add_local(Duration::from_millis(50), move || {
        let packages = result.lock().expect("loader result lock").take();
        let Some(packages) = packages else { return gtk::glib::ControlFlow::Continue; };
        for package in packages { list_for_poll.append(&row(&package)); }
        stack_for_poll.set_visible_child_name("results");
        gtk::glib::ControlFlow::Break
    });
    let _ = title;
    stack
}

fn build_window(app: &adw::Application) {
    let stack = adw::ViewStack::new();
    let suggested = list_page("Suggested", github_api::suggested);
    stack.add_titled_with_icon(&suggested, Some("suggested"), "Suggested", "appstore-star-symbolic");
    let installed = list_page("Installed", package_manager::installed);
    stack.add_titled_with_icon(&installed, Some("installed"), "Installed", "appstore-check-symbolic");
    let search = adw::StatusPage::builder().icon_name("system-search-symbolic").title("Search for apps").description("Use pacman and the AUR to find packages.").build();
    stack.add_titled_with_icon(&search, Some("search"), "Search", "appstore-search-symbolic");
    let updates = adw::StatusPage::builder().icon_name("software-update-available-symbolic").title("Check for updates").description("Update checks are available from the terminal.").build();
    stack.add_titled_with_icon(&updates, Some("updates"), "Updates", "appstore-refresh-symbolic");
    let switcher = adw::ViewSwitcherTitle::builder().stack(&stack).title("App Store").build();
    let header = adw::HeaderBar::builder().title_widget(&switcher).build();
    let toolbar = adw::ToolbarView::new();
    toolbar.add_top_bar(&header);
    toolbar.set_content(Some(&stack));
    let window = adw::ApplicationWindow::builder().application(app).title("App Store").default_width(760).default_height(640).content(&toolbar).build();
    window.present();
}

fn main() {
    let _ = adw::init();
    let app = adw::Application::builder().application_id("com.orneyfish.AppStore").build();
    app.connect_startup(|_| {
        let provider = gtk::CssProvider::new();
        provider.load_from_data(theme::css());
        if let Some(display) = gtk::gdk::Display::default() {
            let icon_theme = gtk::IconTheme::for_display(&display);
            icon_theme.add_search_path(format!("{}/icons", env!("CARGO_MANIFEST_DIR")));
            if let Some(home) = std::env::var_os("HOME") {
                icon_theme.add_search_path(format!("{}/.local/share/appstore/icons", home.to_string_lossy()));
            }
            gtk::style_context_add_provider_for_display(&display, &provider, gtk::STYLE_PROVIDER_PRIORITY_APPLICATION);
        }
    });
    app.connect_activate(build_window);
    app.run();
}
