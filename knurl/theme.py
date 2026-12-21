"""Styles. Knurl uses the desktop's own palette and accent colour, and adds
only what its device view needs."""

from gi.repository import Gdk, Gtk

CSS = """
/* One system for the whole window.
   Spacing: 4, 8, 12, 16, 24 (page gutter 24).
   Corners: 8 small (rows, callouts), 12 controls (tabs, filters, toggles, search, pad), 18 panels.
   Control height: 34. Type: 24 page title, 17 panel title, 14 body, 12 captions. */
window.knurl { font-family: "Adwaita Sans", "Inter", sans-serif; font-size: 14px; }
window.knurl .numeric, window.knurl .chip, window.knurl .side-note { font-feature-settings: "tnum"; }

/* sidebar */
.side-section { font-size: 12px; font-weight: 600; opacity: 0.5; margin: 16px 12px 4px 12px; }
.navigation-sidebar row { border-radius: 8px; }
.side-name { font-weight: 600; }
.side-note { font-size: 12px; opacity: 0.6; }
.side-note.low { color: var(--error-color); opacity: 1; }

/* page header */
.hero { padding: 0 24px 0 24px; }
.hero > box:first-child { margin-bottom: 14px; }
.hero-note { opacity: 0.6; }
.guide-number { font-weight: 700; color: @accent_color; }
.guide-example { padding: 12px 16px; }
.help-button { font-weight: 800; font-size: 15px; }
.settings-columns > flowboxchild { padding: 0; }

/* tabs: plain text, the open one underlined in the accent colour, on a hairline that spans the page */
.tabs-line { border-bottom: 1px solid alpha(currentColor, 0.1); }
.rule { min-height: 0; margin-top: 2px; }
.tabs button { background: none; box-shadow: none; border: none; border-radius: 0; min-height: 38px;
               padding: 0 2px; border-bottom: 2px solid transparent; font-weight: 500; }
.tabs button label { opacity: 0.6; transition: opacity 120ms ease; }
.tabs button:hover label { opacity: 0.9; }
.tabs button:checked { border-bottom-color: var(--accent-color); font-weight: 600; }
.tabs button:checked label { opacity: 1; }

/* device column beside settings */
.facts { background-color: var(--card-bg-color); border-radius: 18px; padding: 16px 18px;
         box-shadow: 0 0 0 1px alpha(currentColor, 0.06), 0 6px 20px alpha(black, 0.04); }
.fact-name { font-size: 12px; opacity: 0.6; }
.fact-value { font-weight: 600; }

/* Easy-Switch cards */
.host-card { background-color: var(--card-bg-color); border-radius: 18px; padding: 16px;
             box-shadow: 0 0 0 1px alpha(currentColor, 0.07); min-height: 128px; }
.host-card.current { box-shadow: 0 0 0 2px var(--accent-color); }
.host-card.empty { background-color: alpha(currentColor, 0.03); box-shadow: 0 0 0 1px alpha(currentColor, 0.07); }
.host-card.empty image, .host-card.empty .host-name { opacity: 0.45; }
.slot-number { font-size: 12px; font-weight: 700; min-width: 24px; min-height: 24px; border-radius: 999px;
               background-color: alpha(currentColor, 0.08); }
.host-card.current .slot-number { background-color: var(--accent-bg-color); color: var(--accent-fg-color); }
.host-name { font-size: 15px; font-weight: 600; }
.host-note { font-size: 12px; opacity: 0.6; }
.host-note.here { color: var(--accent-color); opacity: 1; font-weight: 600; }

/* action ring editor */
.slice { background: none; box-shadow: none; padding: 4px; border-radius: 12px; }
.slice label { font-size: 12px; font-weight: 500; }
.slice.selected { color: var(--accent-fg-color); }
.slice.selected label { font-weight: 600; }
.hero-title { font-size: 24px; font-weight: 700; letter-spacing: -0.3px; }
.chip { font-size: 12px; font-weight: 500; min-height: 22px; padding: 0 10px; border-radius: 999px;
        background-color: alpha(currentColor, 0.06); }
.chip.low { color: var(--error-color); background-color: alpha(var(--error-color), 0.1); }
.dot-on { color: var(--success-color); font-size: 9px; }

/* segmented controls share one look: tabs, the application filter and the inspector toggle */
toggle-group, .segments {
    min-height: 34px; border-radius: 12px; }
.segments { background-color: alpha(currentColor, 0.07); padding: 3px; }
.segments button { min-height: 28px; border-radius: 9px; padding: 0 12px; background: none; box-shadow: none;
                   font-weight: 500; }
.segments button:hover { background-color: alpha(currentColor, 0.06); }
.segments button:checked { background-color: var(--view-bg-color); font-weight: 600;
                           box-shadow: 0 1px 2px alpha(black, 0.12), 0 0 0 1px alpha(black, 0.03); }
.scope > label { font-size: 12px; font-weight: 600; opacity: 0.55; }

/* device view */
.stage { background: none; }
.stage button.tag { background: none; border: none; border-radius: 8px; padding: 6px 10px; box-shadow: none;
                    font-weight: normal; transition: background-color 120ms ease; }
.stage button.tag:hover { background-color: alpha(currentColor, 0.05); }
.stage button.tag.selected { background-color: alpha(var(--accent-bg-color), 0.1); }
.stage button.tag.selected .part { color: var(--accent-color); opacity: 1; }
.stage .part { font-size: 12px; font-weight: 500; opacity: 0.55; }
.stage .value { font-size: 14px; }
.stage .value.set { font-weight: 600; }
.stage .value.unset { opacity: 0.7; }
.stage button.cap { background: none; color: #eceef2; border-radius: 6px; padding: 0; min-width: 0; min-height: 0;
                    box-shadow: none; }
.stage button.cap:hover { background-color: alpha(white, 0.1); }
.stage button:focus-visible { outline: 2px solid var(--accent-color); outline-offset: 2px; }
.keyboard-stage { background-color: alpha(currentColor, 0.03); border-radius: 18px; }

/* inspector */
.inspector { background-color: var(--card-bg-color); border-radius: 18px;
             box-shadow: 0 0 0 1px alpha(currentColor, 0.06), 0 6px 20px alpha(black, 0.05); }
.inspector .heading-row { padding: 20px 16px 8px 16px; }
.panel-title { font-size: 17px; font-weight: 700; }
.inspector entry, .inspector searchentry { min-height: 34px; border-radius: 12px; }
.inspector list { background: none; }
.inspector list row { border-radius: 8px; padding: 0 8px; min-height: 36px; }
.inspector list row.current { background-color: alpha(var(--accent-bg-color), 0.14); font-weight: 600; }
.group-title { font-weight: 600; font-size: 12px; opacity: 0.55; }
.pad button { border-radius: 12px; padding: 6px; min-height: 52px; font-weight: 500; font-size: 12px; }
.pad button.selected { background-color: var(--accent-bg-color); color: var(--accent-fg-color); }
.workbench, .workbench > * { background: none; box-shadow: none; border: none; }
.workbench > dimming { background-color: alpha(black, 0.3); }
.device-name { font-weight: 700; font-size: 17px; }

/* settings pages: cards follow the panel corner */
.settings list.boxed-list { border-radius: 18px; }
.settings list.boxed-list > row:first-child { border-top-left-radius: 18px; border-top-right-radius: 18px; }
.settings list.boxed-list > row:last-child { border-bottom-left-radius: 18px; border-bottom-right-radius: 18px; }

.status { border-top: 1px solid alpha(currentColor, 0.08); padding: 12px 16px; }
.low { color: var(--error-color); }
"""


def install():
    provider = Gtk.CssProvider()
    provider.load_from_string(CSS)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, 800)


def icon(*names):
    """The first icon the user's theme has; icon themes differ between desktops."""
    theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
    return next((n for n in names if theme.has_icon(n)), names[-1])
