use appstore::{github_api, package_manager, theme};
use gtk4 as gtk;
use gtk::prelude::*;
use libadwaita as adw;
use adw::prelude::*;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

fn confirm_action(button: &gtk::Button, package: package_manager::Package) {
    let Some(root) = button.root() else { return; };
    let Ok(window) = root.downcast::<adw::ApplicationWindow>() else { return; };
    let remove = package.installed;
    let heading = if remove { format!("Uninstall {}?", package.name) } else { format!("Install {}?", package.name) };
    let dependency_info = if remove { "The package will be removed with its unused dependencies.".to_string() } else { package_manager::dependency_check(&package) };
    let body = if dependency_info.is_empty() { "No dependency changes were reported.".to_string() } else { dependency_info };
    let dialog = adw::AlertDialog::builder().heading(heading).body(body).build();
    dialog.add_response("cancel", "Cancel");
    dialog.add_response("continue", if remove { "Uninstall" } else { "Install" });
    dialog.set_response_appearance("continue", if remove { adw::ResponseAppearance::Destructive } else { adw::ResponseAppearance::Suggested });
    dialog.connect_response(None, move |_, response| {
        if response == "continue" { let _ = package_manager::run_authenticated(&package, remove); }
    });
    dialog.present(Some(&window));
}

fn row(package: &package_manager::Package) -> adw::ActionRow {
    let title = package.display.as_deref().unwrap_or(&package.name);
    let subtitle = if package.description.is_empty() { &package.version } else { &package.description };
    let row = adw::ActionRow::builder().title(title).subtitle(subtitle).build();
    row.add_prefix(&gtk::Label::builder().label(if package.source == "aur" { "AUR" } else { &package.repo }).css_classes(["dim-label", "caption"]).build());
    if let Some(stars) = package_manager::format_stars(package.stars) { row.add_suffix(&gtk::Label::builder().label(stars).css_classes(["dim-label", "caption"]).build()); }
    let action = if package.installed { "Uninstall" } else { "Install" };
    let button = gtk::Button::builder().label(action).valign(gtk::Align::Center).build();
    button.add_css_class(if package.installed { "destructive-action" } else { "suggested-action" });
    let package_for_action = package.clone();
    button.connect_clicked(move |button| confirm_action(button, package_for_action.clone()));
    row.add_suffix(&button);
    row
}

fn package_list_page<F>(loader: F) -> gtk::Stack
where F: FnOnce() -> Vec<package_manager::Package> + Send + 'static {
    let stack = gtk::Stack::builder().vexpand(true).build();
    let spinner = gtk::Spinner::builder().spinning(true).build();
    stack.add_named(&spinner, Some("loading"));
    let list = gtk::ListBox::builder().selection_mode(gtk::SelectionMode::None).css_classes(["boxed-list"]).margin_top(12).margin_bottom(12).margin_start(12).margin_end(12).build();
    let scroll = gtk::ScrolledWindow::builder().vexpand(true).child(&list).build();
    stack.add_named(&scroll, Some("results"));
    let result = Arc::new(Mutex::new(None));
    let worker_result = Arc::clone(&result);
    thread::spawn(move || { *worker_result.lock().expect("loader result lock") = Some(loader()); });
    let list_for_poll = list.clone();
    let stack_for_poll = stack.clone();
    gtk::glib::timeout_add_local(Duration::from_millis(50), move || {
        let packages = result.lock().expect("loader result lock").take();
        let Some(packages) = packages else { return gtk::glib::ControlFlow::Continue; };
        for package in packages { list_for_poll.append(&row(&package)); }
        stack_for_poll.set_visible_child_name("results");
        gtk::glib::ControlFlow::Break
    });
    stack
}

fn search_page() -> gtk::Box {
    let box_view = gtk::Box::new(gtk::Orientation::Vertical, 0);
    let entry = gtk::SearchEntry::builder().placeholder_text("Search official repositories and the AUR").margin_top(12).margin_bottom(12).margin_start(12).margin_end(12).build();
    box_view.append(&entry);
    let stack = gtk::Stack::builder().vexpand(true).build();
    let status = adw::StatusPage::builder().icon_name("system-search-symbolic").title("Search for apps").description("Search pacman and the AUR for packages.").build();
    stack.add_named(&status, Some("status"));
    let spinner = gtk::Spinner::builder().spinning(true).build();
    stack.add_named(&spinner, Some("loading"));
    let list = gtk::ListBox::builder().selection_mode(gtk::SelectionMode::None).css_classes(["boxed-list"]).margin_top(12).margin_bottom(12).margin_start(12).margin_end(12).build();
    stack.add_named(&gtk::ScrolledWindow::builder().vexpand(true).child(&list).build(), Some("results"));
    stack.set_visible_child_name("status");
    box_view.append(&stack);
    entry.connect_search_changed(move |entry| {
        let term = entry.text().trim().to_string();
        if term.is_empty() { stack.set_visible_child_name("status"); return; }
        stack.set_visible_child_name("loading");
        let result = Arc::new(Mutex::new(None));
        let worker_result = Arc::clone(&result);
        let search_term = term.clone();
        thread::spawn(move || { *worker_result.lock().expect("search result lock") = Some(package_manager::search(&search_term)); });
        let list_for_poll = list.clone();
        let stack_for_poll = stack.clone();
        let entry_for_poll = entry.clone();
        gtk::glib::timeout_add_local(Duration::from_millis(50), move || {
            let Some(packages) = result.lock().expect("search result lock").take() else { return gtk::glib::ControlFlow::Continue; };
            if entry_for_poll.text().trim() != term { return gtk::glib::ControlFlow::Break; }
            while let Some(child) = list_for_poll.first_child() { list_for_poll.remove(&child); }
            for package in packages { list_for_poll.append(&row(&package)); }
            stack_for_poll.set_visible_child_name("results");
            gtk::glib::ControlFlow::Break
        });
    });
    box_view
}

fn updates_page() -> gtk::Box {
    let box_view = gtk::Box::new(gtk::Orientation::Vertical, 0);
    let actions = gtk::Box::new(gtk::Orientation::Horizontal, 8);
    actions.set_margin_top(12);
    actions.set_margin_bottom(12);
    actions.set_margin_start(12);
    actions.set_margin_end(12);
    let check = gtk::Button::builder().label("Check for Updates").hexpand(true).build();
    let update_all = gtk::Button::builder().label("Update All").build();
    update_all.add_css_class("suggested-action");
    actions.append(&check);
    actions.append(&update_all);
    box_view.append(&actions);
    let stack = gtk::Stack::builder().vexpand(true).build();
    let status = adw::StatusPage::builder().icon_name("software-update-available-symbolic").title("Check for updates").description("No update check has been run yet.").build();
    stack.add_named(&status, Some("status"));
    let list = gtk::ListBox::builder().selection_mode(gtk::SelectionMode::None).css_classes(["boxed-list"]).margin_top(12).margin_bottom(12).margin_start(12).margin_end(12).build();
    stack.add_named(&gtk::ScrolledWindow::builder().vexpand(true).child(&list).build(), Some("results"));
    box_view.append(&stack);
    update_all.connect_clicked(|_| { let _ = package_manager::update_system(); });
    let check_for_callback = check.clone();
    check.clone().connect_clicked(move |_| {
        check_for_callback.set_sensitive(false);
        let result = Arc::new(Mutex::new(None));
        let worker_result = Arc::clone(&result);
        thread::spawn(move || { *worker_result.lock().expect("update result lock") = Some(package_manager::updates()); });
        let list_for_poll = list.clone();
        let stack_for_poll = stack.clone();
        let status_for_poll = status.clone();
        let check_for_poll = check.clone();
        gtk::glib::timeout_add_local(Duration::from_millis(50), move || {
            let Some(updates) = result.lock().expect("update result lock").take() else { return gtk::glib::ControlFlow::Continue; };
            while let Some(child) = list_for_poll.first_child() { list_for_poll.remove(&child); }
            if updates.is_empty() {
                status_for_poll.set_title("Up to date");
                status_for_poll.set_description(Some("Last checked just now. No pending updates were found."));
                stack_for_poll.set_visible_child_name("status");
            } else {
                for (name, old, new, source) in updates { let item = adw::ActionRow::builder().title(&name).subtitle(format!("{old} -> {new}")).build(); item.add_prefix(&gtk::Label::builder().label(source).css_classes(["dim-label", "caption"]).build()); list_for_poll.append(&item); }
                stack_for_poll.set_visible_child_name("results");
            }
            check_for_poll.set_sensitive(true);
            gtk::glib::ControlFlow::Break
        });
    });
    box_view
}

fn build_window(app: &adw::Application) {
    let stack = adw::ViewStack::new();
    let suggested = package_list_page(github_api::suggested);
    stack.add_titled_with_icon(&suggested, Some("suggested"), "Suggested", "appstore-star-symbolic");
    let installed = package_list_page(package_manager::installed);
    stack.add_titled_with_icon(&installed, Some("installed"), "Installed", "appstore-check-symbolic");
    let search = search_page();
    stack.add_titled_with_icon(&search, Some("search"), "Search", "appstore-search-symbolic");
    let updates = updates_page();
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
            if let Some(home) = std::env::var_os("HOME") { icon_theme.add_search_path(format!("{}/.local/share/appstore/icons", home.to_string_lossy())); }
            gtk::style_context_add_provider_for_display(&display, &provider, gtk::STYLE_PROVIDER_PRIORITY_APPLICATION);
        }
    });
    app.connect_activate(build_window);
    app.run();
}
