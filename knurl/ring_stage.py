"""Edits the action ring by its slices, drawn like the ring that opens on screen."""

import math

from gi.repository import Gtk, Pango

from .ring import fill_segment, segment
from .stage import Stage, accent, ink
from .theme import icon


class RingStage(Stage):
    def __init__(self, parts, describe, on_select, icon_for):
        super().__init__(parts, describe, on_select)
        self.icon_for, self.images = icon_for, {}
        self.area.set_content_width(420)
        self.area.set_content_height(420)
        for key, name in parts:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER)
            self.images[key] = Gtk.Image(pixel_size=20)
            box.append(self.images[key])
            self.labels[key] = Gtk.Label(wrap=True, lines=2, justify=Gtk.Justification.CENTER,
                                         ellipsize=Pango.EllipsizeMode.END, max_width_chars=12)
            box.append(self.labels[key])
            button = Gtk.Button(child=box, css_classes=["slice", "flat"])
            button.update_property([Gtk.AccessibleProperty.LABEL], [f"{name} slice"])
            self.add_part(key, button)
            self.add_overlay(button)
        self.connect("get-child-position", self._position)
        self.sync()

    def sync(self):
        super().sync()
        for key, _name in self.parts:
            self.labels[key].set_css_classes([])
            self.images[key].set_from_icon_name(icon(self.icon_for(key), "system-run-symbolic"))

    def _radii(self, w, h):
        outer = min(w, h) / 2 - 20
        return outer, outer * 0.34

    def _position(self, _overlay, child, rect):
        key = next((k for k, b in self.buttons.items() if b is child), None)
        if key is None:
            return False
        w, h = self.get_width(), self.get_height()
        outer, inner = self._radii(w, h)
        radius, angle = (outer + inner) / 2, int(key) * math.tau / len(self.parts) - math.pi / 2
        width = int(min(outer * 0.52, 132))
        rect.width, rect.height = width, 64
        rect.x = int(w / 2 + math.cos(angle) * radius - width / 2)
        rect.y = int(h / 2 + math.sin(angle) * radius - 32)
        return True

    def draw(self, ctx, w, h):
        outer, inner = self._radii(w, h)
        ctx.translate(w / 2, h / 2)
        for i, (key, _name) in enumerate(self.parts):
            segment(ctx, i, len(self.parts), outer, inner)
            if key == self.selected:
                fill_segment(ctx, *accent())
            else:
                fill_segment(ctx, *ink(self, 0.09 if key == self.hovered else 0.05))
        # The hub names the chosen slice.
        ctx.arc(0, 0, inner - 8, 0, math.tau)
        ctx.set_source_rgba(*ink(self, 0.04))
        ctx.fill()
        name = dict(self.parts).get(self.selected, "")
        ctx.select_font_face("Adwaita Sans")
        ctx.set_font_size(13)
        ctx.set_source_rgba(*ink(self, 0.7))
        width = ctx.text_extents(name).x_advance
        ctx.move_to(-width / 2, 5)
        ctx.show_text(name)
