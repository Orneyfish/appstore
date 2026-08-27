"""Material You color loading and GTK CSS generation."""

import json
import os

from gi.repository import GLib


MATUGEN_COLORS_PATH = os.path.join(
    GLib.get_user_state_dir(), "quickshell", "user", "generated", "colors.json"
)
FALLBACK_MATERIAL_COLORS = {
    "surface": "#141218", "surface_container_low": "#1d1b20",
    "surface_container": "#211f26", "surface_container_high": "#2b2930",
    "surface_container_highest": "#36343b", "on_surface": "#e6e0e9",
    "on_surface_variant": "#cac4d0", "primary": "#d0bcff",
    "on_primary": "#381e72", "primary_container": "#4f378b",
    "on_primary_container": "#eaddff", "secondary_container": "#4a4458",
    "on_secondary_container": "#e8def8", "error": "#f2b8b5",
    "on_error": "#601410", "error_container": "#8c1d18",
    "on_error_container": "#f9dedc", "outline": "#938f99",
}


def load_material_colors():
    try:
        with open(MATUGEN_COLORS_PATH) as colors_file:
            colors = json.load(colors_file)
        if colors.get("surface") and colors.get("primary"):
            return colors
    except (OSError, ValueError):
        pass
    return FALLBACK_MATERIAL_COLORS


def build_material_css(colors):
    get = lambda key, fallback: colors.get(
        key, FALLBACK_MATERIAL_COLORS.get(fallback or key)
    )
    return f"""
@define-color window_bg_color {get('surface', None)};
@define-color window_fg_color {get('on_surface', None)};
@define-color view_bg_color {get('surface_container_low', None)};
@define-color view_fg_color {get('on_surface', None)};
@define-color headerbar_bg_color {get('surface_container', None)};
@define-color headerbar_fg_color {get('on_surface', None)};
@define-color headerbar_border_color {get('on_surface', None)};
@define-color card_bg_color {get('surface_container_high', None)};
@define-color card_fg_color {get('on_surface', None)};
@define-color dialog_bg_color {get('surface_container_high', None)};
@define-color dialog_fg_color {get('on_surface', None)};
@define-color popover_bg_color {get('surface_container_high', None)};
@define-color popover_fg_color {get('on_surface', None)};
@define-color accent_color {get('primary', None)};
@define-color accent_bg_color {get('primary', None)};
@define-color accent_fg_color {get('on_primary', None)};
@define-color destructive_color {get('error', None)};
@define-color destructive_bg_color {get('error', None)};
@define-color destructive_fg_color {get('on_error', None)};

window, .background {{
    background-color: {get('surface', None)};
}}

button.suggested-action {{
    border-radius: 999px;
    padding-left: 16px;
    padding-right: 16px;
    font-weight: 600;
    background-color: {get('primary', None)};
    background-image: none;
    color: {get('on_primary', None)};
}}
button.suggested-action:hover {{
    background-color: alpha({get('primary', None)}, 0.9);
}}

button.destructive-action {{
    border-radius: 999px;
    padding-left: 16px;
    padding-right: 16px;
    font-weight: 600;
    background-color: {get('error', None)};
    background-image: none;
    color: {get('on_error', None)};
}}
button.destructive-action:hover {{
    background-color: alpha({get('error', None)}, 0.9);
}}

list.boxed-list > row {{
    border-radius: 16px;
    margin-bottom: 6px;
    background-color: {get('surface_container_high', None)};
}}

list.boxed-list {{
    background: transparent;
}}

viewswitcherbutton, .view-switcher button {{
    border-radius: 999px;
}}

viewswitcherbutton:checked, .view-switcher button:checked {{
    background-color: {get('secondary_container', None)};
    color: {get('on_secondary_container', None)};
}}

entry {{
    border-radius: 999px;
}}
"""
