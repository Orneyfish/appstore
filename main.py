#!/usr/bin/env python3
"""AppStore - a GTK4/libadwaita front-end to search and install pacman + AUR packages."""

import os
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

import github_api
import package_manager
import theme

APP_ID = "com.orneyfish.AppStore"
APP_DIR = os.path.dirname(os.path.abspath(__file__))

class AppStoreWindow(Adw.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_default_size(760, 640)
        self.set_title("App Store")

        self.toast_overlay = Adw.ToastOverlay()
        self.set_content(self.toast_overlay)

        toolbar_view = Adw.ToolbarView()
        self.toast_overlay.set_child(toolbar_view)

        self.stack = Adw.ViewStack()

        switcher_title = Adw.ViewSwitcherTitle(stack=self.stack, title="App Store")
        header = Adw.HeaderBar()
        header.set_title_widget(switcher_title)
        toolbar_view.add_top_bar(header)

        switcher_bar = Adw.ViewSwitcherBar(stack=self.stack)
        switcher_title.bind_property(
            "title-visible", switcher_bar, "reveal",
            GObject.BindingFlags.SYNC_CREATE,
        )
        toolbar_view.add_bottom_bar(switcher_bar)

        toolbar_view.set_content(self.stack)

        self._search_timeout_id = None
        self._build_suggested_page()
        self._build_search_page()
        self._build_installed_page()
        self._build_updates_page()

    # ---------- helpers ----------

    def show_toast(self, msg):
        self.toast_overlay.add_toast(Adw.Toast(title=msg, timeout=4))

    def start_terminal_command(self, args, on_done=None):
        term = package_manager.find_terminal()
        if not term:
            self.show_toast("No terminal emulator found (need kitty or alacritty)")
            return
        argv = term + args
        try:
            proc = Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE)
        except GLib.Error as e:
            self.show_toast(f"Failed to launch: {e.message}")
            return

        def wait_cb(source, result):
            try:
                source.wait_finish(result)
            except GLib.Error:
                pass
            if on_done:
                GLib.idle_add(on_done)

        proc.wait_async(None, wait_cb)

    def install_pkg(self, pkg, on_done=None):
        self.show_toast(f"Opening terminal to install {pkg.name}…")
        self.start_terminal_command(["paru", "-S", pkg.name], on_done)

    def remove_pkg(self, pkg, on_done=None):
        self.show_toast(f"Opening terminal to remove {pkg.name}…")
        self.start_terminal_command(["paru", "-Rns", pkg.name], on_done)

    def show_detail(self, pkg):
        dialog = Adw.AlertDialog()
        dialog.set_heading(pkg.display or pkg.name)
        body = pkg.description + "\n\n" if pkg.description else ""
        body += f"Package: {pkg.name}"
        if pkg.version:
            body += f"\nVersion: {pkg.version}"
        body += f"\nSource: {pkg.repo}"
        star_text = package_manager.format_stars(pkg.stars)
        if star_text:
            body += f"\nGitHub: {star_text.replace('★ ', '')} stars"
        dialog.set_body(body)
        dialog.add_response("close", "Close")
        if pkg.installed:
            dialog.add_response("remove", "Remove")
            dialog.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        else:
            dialog.add_response("install", "Install")
            dialog.set_response_appearance("install", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_close_response("close")

        def on_response(_dialog, response):
            if response == "install":
                self.install_pkg(pkg, self._refresh_search)
            elif response == "remove":
                self.remove_pkg(pkg, self._refresh_all)

        dialog.connect("response", on_response)
        dialog.present(self)

    def make_row(self, pkg, on_action_done):
        row = Adw.ActionRow(activatable=True)
        row.set_title(GLib.markup_escape_text(pkg.display or pkg.name))
        if pkg.display:
            subtitle = pkg.name
        else:
            subtitle = pkg.description if pkg.description else pkg.version
        row.set_subtitle(GLib.markup_escape_text(subtitle))

        badge = Gtk.Label(label=("AUR" if pkg.source == "aur" else pkg.repo))
        badge.add_css_class("dim-label")
        badge.add_css_class("caption")
        row.add_prefix(badge)

        star_text = package_manager.format_stars(pkg.stars)
        if star_text:
            star_badge = Gtk.Label(label=star_text)
            star_badge.add_css_class("dim-label")
            star_badge.add_css_class("caption")
            row.add_suffix(star_badge)

        btn = Gtk.Button(valign=Gtk.Align.CENTER)
        if pkg.installed:
            btn.set_label("Remove")
            btn.add_css_class("destructive-action")
        else:
            btn.set_label("Install")
            btn.add_css_class("suggested-action")

        def on_click(_btn):
            if pkg.installed:
                self.remove_pkg(pkg, on_action_done)
            else:
                self.install_pkg(pkg, on_action_done)

        btn.connect("clicked", on_click)
        row.add_suffix(btn)
        row.connect("activated", lambda *_: self.show_detail(pkg))
        return row

    @staticmethod
    def clear_listbox(listbox):
        child = listbox.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            listbox.remove(child)
            child = nxt

    # ---------- Suggested page ----------

    def _build_suggested_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8,
                          margin_top=12, margin_bottom=12,
                          margin_start=12, margin_end=12)
        info = Gtk.Label(
            label="Popular open-source apps, ranked by GitHub stars",
            hexpand=True, halign=Gtk.Align.START,
        )
        info.add_css_class("dim-label")
        refresh_btn = Gtk.Button(icon_name="appstore-refresh-symbolic", valign=Gtk.Align.CENTER)
        refresh_btn.connect("clicked", lambda *_: self._load_suggested(force=True))
        header.append(info)
        header.append(refresh_btn)
        box.append(header)

        self.suggested_stack = Gtk.Stack(vexpand=True)
        box.append(self.suggested_stack)

        spinner_box = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, vexpand=True)
        spinner_box.append(Adw.Spinner())
        self.suggested_stack.add_named(spinner_box, "loading")

        scrolled = Gtk.ScrolledWindow(vexpand=True)
        clamp = Adw.Clamp()
        self.suggested_listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.suggested_listbox.add_css_class("boxed-list")
        self.suggested_listbox.set_margin_bottom(12)
        self.suggested_listbox.set_margin_start(12)
        self.suggested_listbox.set_margin_end(12)
        clamp.set_child(self.suggested_listbox)
        scrolled.set_child(clamp)
        self.suggested_stack.add_named(scrolled, "results")

        self.stack.add_titled_with_icon(box, "suggested", "Suggested",
                                         "appstore-star-symbolic")

        self._load_suggested()

    def _load_suggested(self, force=False):
        self.suggested_stack.set_visible_child_name("loading")

        def worker():
            pkgs = github_api.load_suggested(force=force)
            GLib.idle_add(self._on_suggested_loaded, pkgs)

        threading.Thread(target=worker, daemon=True).start()

    def _on_suggested_loaded(self, pkgs):
        self.clear_listbox(self.suggested_listbox)
        for pkg in pkgs:
            self.suggested_listbox.append(self.make_row(pkg, self._refresh_all))
        self.suggested_stack.set_visible_child_name("results")
        return False

    # ---------- Search page ----------

    def _build_search_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        entry_clamp = Adw.Clamp(margin_top=12, margin_bottom=12,
                                 margin_start=12, margin_end=12)
        self.search_entry = Gtk.SearchEntry(placeholder_text="Search official repos and the AUR…")
        self.search_entry.connect("search-changed", self._on_search_changed)
        entry_clamp.set_child(self.search_entry)
        box.append(entry_clamp)

        self.search_stack = Gtk.Stack(vexpand=True)
        box.append(self.search_stack)

        self.search_status = Adw.StatusPage(
            icon_name="system-search-symbolic",
            title="Search for apps",
            description="Results from official repositories and the AUR will appear here.",
        )
        self.search_stack.add_named(self.search_status, "status")

        spinner = Adw.Spinner()
        spinner_box = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                               vexpand=True)
        spinner_box.append(spinner)
        self.search_stack.add_named(spinner_box, "loading")

        scrolled = Gtk.ScrolledWindow(vexpand=True)
        clamp = Adw.Clamp()
        self.search_listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.search_listbox.add_css_class("boxed-list")
        self.search_listbox.set_margin_top(12)
        self.search_listbox.set_margin_bottom(12)
        self.search_listbox.set_margin_start(12)
        self.search_listbox.set_margin_end(12)
        clamp.set_child(self.search_listbox)
        scrolled.set_child(clamp)
        self.search_stack.add_named(scrolled, "results")

        self.search_stack.set_visible_child_name("status")

        self.stack.add_titled_with_icon(box, "search", "Search",
                                         "appstore-search-symbolic")

    def _on_search_changed(self, entry):
        if self._search_timeout_id:
            GLib.source_remove(self._search_timeout_id)
            self._search_timeout_id = None
        term = entry.get_text().strip()
        if not term:
            self.search_stack.set_visible_child_name("status")
            return
        self._search_timeout_id = GLib.timeout_add(350, self._do_search, term)

    def _do_search(self, term):
        self._search_timeout_id = None
        self.search_stack.set_visible_child_name("loading")

        def worker():
            results = package_manager.search_packages(term)
            GLib.idle_add(self._on_search_results, term, results)

        threading.Thread(target=worker, daemon=True).start()
        return False

    def _on_search_results(self, term, results):
        if self.search_entry.get_text().strip() != term:
            return False
        self.clear_listbox(self.search_listbox)
        if not results:
            self.search_status.set_title("No results found")
            self.search_status.set_description(f'Nothing matches "{term}"')
            self.search_stack.set_visible_child_name("status")
            return False
        for pkg in results:
            self.search_listbox.append(self.make_row(pkg, self._refresh_all))
        self.search_stack.set_visible_child_name("results")
        return False

    def _refresh_search(self):
        term = self.search_entry.get_text().strip()
        if term:
            self._do_search(term)

    # ---------- Installed page ----------

    def _build_installed_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8,
                          margin_top=12, margin_bottom=12,
                          margin_start=12, margin_end=12)
        self.installed_filter = Gtk.SearchEntry(placeholder_text="Filter installed apps…",
                                                  hexpand=True)
        self.installed_filter.connect("search-changed", lambda *_: self._render_installed())
        refresh_btn = Gtk.Button(icon_name="appstore-refresh-symbolic", valign=Gtk.Align.CENTER)
        refresh_btn.connect("clicked", lambda *_: self._load_installed())
        header.append(self.installed_filter)
        header.append(refresh_btn)
        box.append(header)

        self.installed_stack = Gtk.Stack(vexpand=True)
        box.append(self.installed_stack)

        spinner_box = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, vexpand=True)
        spinner_box.append(Adw.Spinner())
        self.installed_stack.add_named(spinner_box, "loading")

        scrolled = Gtk.ScrolledWindow(vexpand=True)
        clamp = Adw.Clamp()
        self.installed_listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.installed_listbox.add_css_class("boxed-list")
        self.installed_listbox.set_margin_bottom(12)
        self.installed_listbox.set_margin_start(12)
        self.installed_listbox.set_margin_end(12)
        clamp.set_child(self.installed_listbox)
        scrolled.set_child(clamp)
        self.installed_stack.add_named(scrolled, "results")

        self.stack.add_titled_with_icon(box, "installed", "Installed",
                                         "appstore-check-symbolic")

        self._installed_cache = []
        self._load_installed()

    def _load_installed(self):
        self.installed_stack.set_visible_child_name("loading")

        def worker():
            pkgs = package_manager.list_installed()
            GLib.idle_add(self._on_installed_loaded, pkgs)

        threading.Thread(target=worker, daemon=True).start()

    def _on_installed_loaded(self, pkgs):
        self._installed_cache = pkgs
        self._render_installed()
        return False

    def _render_installed(self):
        self.clear_listbox(self.installed_listbox)
        term = self.installed_filter.get_text().strip().lower()
        shown = [p for p in self._installed_cache if term in p.name.lower()] if term else self._installed_cache
        for pkg in shown:
            self.installed_listbox.append(self.make_row(pkg, self._refresh_all))
        self.installed_stack.set_visible_child_name("results")

    # ---------- Updates page ----------

    def _build_updates_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8,
                          margin_top=12, margin_bottom=12,
                          margin_start=12, margin_end=12)
        check_btn = Gtk.Button(label="Check for Updates", hexpand=True)
        check_btn.connect("clicked", lambda *_: self._check_updates())
        self.update_all_btn = Gtk.Button(label="Update All")
        self.update_all_btn.add_css_class("suggested-action")
        self.update_all_btn.set_sensitive(False)
        self.update_all_btn.connect("clicked", self._on_update_all)
        header.append(check_btn)
        header.append(self.update_all_btn)
        box.append(header)

        self.updates_stack = Gtk.Stack(vexpand=True)
        box.append(self.updates_stack)

        self.updates_status = Adw.StatusPage(
            icon_name="software-update-available-symbolic",
            title="Check for updates",
            description="Press “Check for Updates” to look for pending package updates.",
        )
        self.updates_stack.add_named(self.updates_status, "status")

        spinner_box = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, vexpand=True)
        spinner_box.append(Adw.Spinner())
        self.updates_stack.add_named(spinner_box, "loading")

        scrolled = Gtk.ScrolledWindow(vexpand=True)
        clamp = Adw.Clamp()
        self.updates_listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.updates_listbox.add_css_class("boxed-list")
        self.updates_listbox.set_margin_bottom(12)
        self.updates_listbox.set_margin_start(12)
        self.updates_listbox.set_margin_end(12)
        clamp.set_child(self.updates_listbox)
        scrolled.set_child(clamp)
        self.updates_stack.add_named(scrolled, "results")

        self.updates_stack.set_visible_child_name("status")

        self.stack.add_titled_with_icon(box, "updates", "Updates",
                                         "appstore-refresh-symbolic")

    def _check_updates(self):
        self.updates_stack.set_visible_child_name("loading")
        self.update_all_btn.set_sensitive(False)

        def worker():
            updates = package_manager.list_updates()
            GLib.idle_add(self._on_updates_loaded, updates)

        threading.Thread(target=worker, daemon=True).start()

    def _on_updates_loaded(self, updates):
        self.clear_listbox(self.updates_listbox)
        if not updates:
            self.updates_status.set_title("Up to date")
            self.updates_status.set_description("No pending updates were found.")
            self.updates_stack.set_visible_child_name("status")
            return False
        for name, old, new, source in updates:
            row = Adw.ActionRow(title=GLib.markup_escape_text(name))
            row.set_subtitle(f"{old} → {new}")
            badge = Gtk.Label(label=("AUR" if source == "aur" else "repo"))
            badge.add_css_class("dim-label")
            badge.add_css_class("caption")
            row.add_prefix(badge)
            self.updates_listbox.append(row)
        self.update_all_btn.set_sensitive(True)
        self.updates_stack.set_visible_child_name("results")
        return False

    def _on_update_all(self, _btn):
        self.show_toast("Opening terminal to update the system…")
        self.start_terminal_command(["paru", "-Syu"], self._after_update_all)

    def _after_update_all(self):
        self._check_updates()
        self._load_installed()

    # ---------- global refresh ----------

    def _refresh_all(self):
        self._refresh_search()
        self._load_installed()
        self._load_suggested()


class AppStoreApplication(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                          flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_startup(self):
        Adw.Application.do_startup(self)

        display = Gdk.Display.get_default()
        Gtk.IconTheme.get_for_display(display).add_search_path(
            os.path.join(APP_DIR, "icons"))

        provider = Gtk.CssProvider()
        provider.load_from_string(theme.build_material_css(theme.load_material_colors()))
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        win = self.props.active_window
        if not win:
            win = AppStoreWindow(application=self)
        win.present()


def main():
    app = AppStoreApplication()
    app.run()


if __name__ == "__main__":
    main()
