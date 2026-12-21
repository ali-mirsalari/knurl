"""Shows a device with a label for each part that can be changed.

`DeviceStage` draws a built-in drawing of the model with labels
down both sides, joined to their spots by leader lines. `KeyboardStage` draws a
whole keyboard and makes its programmable keys clickable.
"""

import math

import cairo

import gi

gi.require_version("Rsvg", "2.0")
from gi.repository import Adw, Gtk, Pango, Rsvg  # noqa: E402

from .models import side_of  # noqa: E402
from . import keyboard as kb  # noqa: E402

TAG_H, TAG_GAP = 52, 10


def stack_tags(wanted, height, size=TAG_H, gap=TAG_GAP):
    """Place labels near their wanted centres, in order, without overlap."""
    if not wanted:
        return []
    step = min(size + gap, height / len(wanted))
    tops = []
    for center in wanted:
        tops.append(max(center - size / 2, tops[-1] + step if tops else 0))
    if tops[-1] + size > height:  # push back up from the bottom
        tops[-1] = height - size
        for i in range(len(tops) - 2, -1, -1):
            tops[i] = max(0, min(tops[i], tops[i + 1] - step))
    return tops


def accent():
    color = Adw.StyleManager.get_default().get_accent_color_rgba()
    return color.red, color.green, color.blue


def ink(widget, alpha):
    color = widget.get_color()
    return color.red, color.green, color.blue, alpha


class Picture:
    """An SVG drawing that can be painted at any size."""

    def __init__(self, source):
        """`source` is a file path, or the SVG text itself."""
        if source.lstrip().startswith("<svg"):
            self.svg = Rsvg.Handle.new_from_data(source.encode())
        else:
            self.svg = Rsvg.Handle.new_from_file(source)
        ok, width, height = self.svg.get_intrinsic_size_in_pixels()
        if not ok:  # no width and height: fall back to the viewBox
            _w, _h, has_box, box = self.svg.get_intrinsic_dimensions()
            width, height = (box.width, box.height) if has_box else (400, 400)
        self.size = (width, height)

    def paint(self, ctx, x, y, w, h):
        viewport = Rsvg.Rectangle()
        viewport.x, viewport.y, viewport.width, viewport.height = x, y, w, h
        self.svg.render_document(ctx, viewport)


class Stage(Gtk.Overlay):
    """Shared behaviour: one button per part, selection and hover."""

    def __init__(self, parts, describe, on_select):
        super().__init__(css_classes=["stage"], overflow=Gtk.Overflow.HIDDEN, hexpand=True, vexpand=True)
        self.parts, self.describe, self.on_select = parts, describe, on_select
        self.selected = self.hovered = None
        self.area = Gtk.DrawingArea(hexpand=True, vexpand=True)
        self.area.set_draw_func(lambda _a, ctx, w, h: self.draw(ctx, w, h))
        self.set_child(self.area)
        self.buttons, self.labels, self.extra = {}, {}, {}
        Adw.StyleManager.get_default().connect("notify::accent-color-rgba", lambda *_: self.area.queue_draw())

    def add_part(self, key, button):
        self.buttons.setdefault(key, button)
        self.extra.setdefault(key, []).append(button)
        button.connect("clicked", lambda _b: self.select(key))
        motion = Gtk.EventControllerMotion()
        motion.connect("enter", lambda *_a: self._hover(key))
        motion.connect("leave", lambda *_a: self._hover(None))
        button.add_controller(motion)

    def _hover(self, key):
        self.hovered = key
        self.area.queue_draw()

    def select(self, key, notify=True):
        self.selected = key
        for k, buttons in self.extra.items():
            for button in buttons:
                (button.add_css_class if k == key else button.remove_css_class)("selected")
        self.area.queue_draw()
        if notify:
            self.on_select(key)

    def sync(self):
        for key, name in self.parts:
            text, is_set = self.describe(key)
            if key in self.labels:
                self.labels[key].set_label(text)
                self.labels[key].set_css_classes(["value", "set" if is_set else "unset"])
            for button in self.extra[key]:
                button.set_tooltip_text(f"{name}: {text}")
                (button.add_css_class if is_set else button.remove_css_class)("custom")
        self.area.queue_draw()

    def draw(self, ctx, w, h):
        pass


class DeviceStage(Stage):
    """A drawing with a label beside it for each part."""

    def __init__(self, parts, describe, on_select, picture, spots):
        super().__init__(parts, describe, on_select)
        self.picture, self.spots = picture, dict(spots)
        self.compact = False
        self.area.set_content_width(520)
        self.area.set_content_height(380)
        for key, name in parts:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            box.append(Gtk.Label(label=name, xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["part"]))
            self.labels[key] = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
            box.append(self.labels[key])
            button = Gtk.Button(child=box, css_classes=["tag"])
            self.add_part(key, button)
            self.add_overlay(button)
        self.connect("get-child-position", self._position)
        self.sync()

    def _side(self, key):
        if self.compact:
            return "left"
        spot = self.spots[key]
        return spot[2] if len(spot) > 2 else side_of(spot[0])

    def _layout(self, w, h):
        # Narrow: every label in one column on the left, the picture beside it.
        self.compact = w < 600
        tag_w = max(132, min(172, w * (0.36 if self.compact else 0.23)))
        pw, ph = self.picture.size
        columns = 1 if self.compact else 2
        room_w, room_h = max(60, w - columns * (tag_w + 16)), max(60, h - 16)
        scale = min(room_w / pw, room_h / ph)
        x = tag_w + 28 + (room_w - pw * scale) / 2 if self.compact else (w - pw * scale) / 2
        y = (h - ph * scale) / 2
        tags = {}
        for side in ("left", "right"):
            # Sorting by height, then nearest first, keeps leader lines from crossing.
            mine = sorted((k for k, _n in self.parts if self._side(k) == side),
                          key=lambda k: (self.spots[k][1], -self.spots[k][0] if side == "left" else self.spots[k][0]))
            tops = stack_tags([y + self.spots[k][1] * ph * scale - 16 for k in mine], h - 32)
            for key, top in zip(mine, tops):
                tags[key] = (16 if side == "left" else w - 16 - tag_w, top + 16)
        return (x, y, pw * scale, ph * scale), tag_w, tags

    def _position(self, _overlay, child, rect):
        key = next((k for k, b in self.buttons.items() if b is child), None)
        if key is None:
            return False
        _box, tag_w, tags = self._layout(self.get_width(), self.get_height())
        rect.x, rect.y, rect.width, rect.height = int(tags[key][0]), int(tags[key][1]), int(tag_w), TAG_H
        return True

    def draw(self, ctx, w, h):
        (px, py, pw, ph), tag_w, tags = self._layout(w, h)
        if Adw.StyleManager.get_default().get_dark():
            # A faint pool of light behind the device, so a dark mouse stands off a dark page.
            glow = cairo.RadialGradient(px + pw * 0.55, py + ph * 0.5, 0, px + pw * 0.55, py + ph * 0.5, ph * 0.62)
            glow.add_color_stop_rgba(0, 1, 1, 1, 0.07)
            glow.add_color_stop_rgba(1, 1, 1, 1, 0)
            ctx.set_source(glow)
            ctx.paint()
        self.picture.paint(ctx, px, py, pw, ph)
        for key, (x, y) in tags.items():
            sx, sy = px + self.spots[key][0] * pw, py + self.spots[key][1] * ph
            ly, active = y + TAG_H / 2, key in (self.selected, self.hovered)
            edge = x + tag_w if self._side(key) == "left" else x
            elbow = edge + (18 if self._side(key) == "left" else -18)
            ctx.set_source_rgba(*(accent() + (1,)) if active else ink(self, 0.22))
            ctx.set_line_width(1.25 if active else 1)
            ctx.move_to(edge, ly)
            ctx.line_to(elbow, ly)
            ctx.line_to(sx, sy)
            ctx.stroke()
            # The spot: a small light marker on the dark device, with a halo when chosen.
            if active:
                ctx.arc(sx, sy, 11, 0, math.tau)
                ctx.set_source_rgba(*accent(), 0.28)
                ctx.fill()
            ctx.arc(sx, sy, 5 if active else 3.5, 0, math.tau)
            ctx.set_source_rgba(*accent(), 1) if active else ctx.set_source_rgba(1, 1, 1, 0.92)
            ctx.fill_preserve()
            ctx.set_source_rgba(1, 1, 1, 1) if active else ctx.set_source_rgba(0, 0, 0, 0.45)
            ctx.set_line_width(2 if active else 1)
            ctx.stroke()


# --- keyboard

class KeyboardStage(Stage):
    """The whole keyboard on top; below it, every programmable key with its action."""

    def __init__(self, parts, describe, on_select, controls, layout="full"):
        super().__init__(parts, describe, on_select)
        self.area.set_content_width(560)
        self.area.set_content_height(420)
        self.slots = kb.slots_for(controls, layout)
        self.by_slot = {slot: key for key, slot in self.slots.items()}
        self.keys = kb.keys(layout)
        self.width_u = kb.WIDTHS[layout]
        self.custom = set()
        for key, name in parts:
            button = Gtk.Button(css_classes=["cap"])
            button.update_property([Gtk.AccessibleProperty.LABEL], [name])
            self.add_part(key, button)
            self.add_overlay(button)
        self.legend = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=2,
                                  max_children_per_line=4, row_spacing=8, column_spacing=8, valign=Gtk.Align.START)
        order = sorted(parts, key=lambda p: (self.slots[p[0]][0] != "f", self.slots[p[0]][1]))
        for key, name in order:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            box.append(Gtk.Label(label=name, xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["part"]))
            self.labels[key] = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
            box.append(self.labels[key])
            button = Gtk.Button(child=box, css_classes=["tag"])
            self.add_part(key, button)
            self.legend.append(Gtk.FlowBoxChild(child=button, focusable=False))
        self.add_overlay(self.legend)
        self.connect("get-child-position", self._position)
        self.sync()

    def sync(self):
        self.custom = {key for key, _n in self.parts if self.describe(key)[1]}
        super().sync()

    def _layout(self, w, _h):
        # A compact keyboard is drawn at most a little larger than a full-size one, not stretched to fill.
        unit = min((w - 64) / (self.width_u + 0.8), (w - 64) / (kb.WIDTH_U + 0.8) * 1.25)
        return unit, (w - self.width_u * unit) / 2, 28 + 0.55 * unit

    def _position(self, _overlay, child, rect):
        unit, ox, oy = self._layout(self.get_width(), self.get_height())
        if child is self.legend:
            rect.x, rect.y, rect.width = 24, int(oy + (kb.HEIGHT_U + 0.3) * unit + 20), self.get_width() - 48
            rect.height = child.measure(Gtk.Orientation.VERTICAL, rect.width)[1]
            return True
        key = next((k for k, b in self.buttons.items() if b is child), None)
        found = next((k for k in self.keys if k[5] == self.slots.get(key)), None) if key else None
        if not found:
            return False
        x, y, kw, kh = found[:4]
        rect.x, rect.y = int(ox + x * unit + 2), int(oy + y * unit + 2)
        rect.width, rect.height = int(kw * unit - 4), int(kh * unit - 4)
        return True

    def draw(self, ctx, w, h):
        unit, ox, oy = self._layout(w, h)
        # Body: a graphite slab on the desk, with a raised strip along the back.
        bx, by, bw, bh = ox - 0.4 * unit, oy - 0.55 * unit, (self.width_u + 0.8) * unit, (kb.HEIGHT_U + 0.75) * unit
        r = 0.45 * unit
        if Adw.StyleManager.get_default().get_dark():
            glow = cairo.RadialGradient(w / 2, by + bh / 2, 0, w / 2, by + bh / 2, bw * 0.6)
            glow.add_color_stop_rgba(0, 1, 1, 1, 0.06)
            glow.add_color_stop_rgba(1, 1, 1, 1, 0)
            ctx.set_source(glow)
            ctx.paint()
        for i in range(12):  # a soft shadow, built up from widening outlines
            spread = i * 0.05 * unit
            ctx.set_source_rgba(0, 0, 0, 0.022)
            rounded(ctx, bx - spread, by + 0.3 * unit - spread * 0.4, bw + 2 * spread, bh + 1.4 * spread, r + spread)
            ctx.fill()
        strip = cairo.LinearGradient(0, by - 0.3 * unit, 0, by + 0.5 * unit)
        strip.add_color_stop_rgb(0, 0.27, 0.28, 0.30)
        strip.add_color_stop_rgb(1, 0.12, 0.125, 0.135)
        ctx.set_source(strip)
        rounded(ctx, bx + 0.55 * unit, by - 0.3 * unit, bw - 1.1 * unit, 0.9 * unit, 0.32 * unit)
        ctx.fill()
        slab = cairo.LinearGradient(0, by, 0, by + bh)
        slab.add_color_stop_rgb(0, 0.33, 0.34, 0.365)
        slab.add_color_stop_rgb(1, 0.25, 0.255, 0.275)
        ctx.set_source(slab)
        rounded(ctx, bx, by, bw, bh, r)
        ctx.fill()
        # Bevel: a lit top edge, a darker lower lip.
        ctx.set_line_width(1.2)
        ctx.set_source_rgba(1, 1, 1, 0.14)
        rounded(ctx, bx + 0.6, by + 0.6, bw - 1.2, bh - 1.2, r)
        ctx.stroke()
        lip = cairo.LinearGradient(0, by + bh - 0.22 * unit, 0, by + bh)
        lip.add_color_stop_rgba(0, 0, 0, 0, 0)
        lip.add_color_stop_rgba(1, 0, 0, 0, 0.35)
        ctx.set_source(lip)
        rounded(ctx, bx, by, bw, bh, r)
        ctx.fill()
        ctx.select_font_face("sans-serif")
        for x, y, kw, kh, legend, slot in self.keys:
            gap = 0.06 * unit
            kx, ky, cw, ch = ox + x * unit + gap, oy + y * unit + gap, kw * unit - 2 * gap, kh * unit - 2 * gap
            kr = 0.16 * unit
            # Skirt and front wall: the cap stands on the slab, so its lower side shows.
            ctx.set_source_rgba(0, 0, 0, 0.35)
            rounded(ctx, kx, ky + 0.05 * unit, cw, ch, kr)
            ctx.fill()
            wall = cairo.LinearGradient(0, ky, 0, ky + ch)
            wall.add_color_stop_rgb(0, 0.10, 0.104, 0.112)
            wall.add_color_stop_rgb(1, 0.075, 0.078, 0.085)
            ctx.set_source(wall)
            rounded(ctx, kx, ky, cw, ch, kr)
            ctx.fill()
            # Top face, inset from the skirt, more at the front.
            fx, fy, fw, fh = kx + 0.05 * unit, ky + 0.03 * unit, cw - 0.1 * unit, ch - 0.11 * unit
            face = cairo.LinearGradient(0, fy, 0, fy + fh)
            face.add_color_stop_rgb(0, 0.19, 0.195, 0.21)
            face.add_color_stop_rgb(1, 0.145, 0.15, 0.16)
            ctx.set_source(face)
            rounded(ctx, fx, fy, fw, fh, kr * 0.85)
            ctx.fill()
            # The round dish: shaded at the back, catching light at the front.
            ctx.save()
            rounded(ctx, fx, fy, fw, fh, kr * 0.85)
            ctx.clip()
            # Drawn as a circle, then stretched to the key's shape.
            ctx.save()
            ctx.translate(fx + fw / 2, fy + fh / 2)
            ctx.scale(fw / fh, 1)
            dr = fh * 0.48
            dish = cairo.RadialGradient(0, -dr * 0.25, 0, 0, 0, dr * 1.15)
            dish.add_color_stop_rgba(0, 0, 0, 0, 0.0)
            dish.add_color_stop_rgba(0.75, 0, 0, 0, 0.10)
            dish.add_color_stop_rgba(1, 1, 1, 1, 0.0)
            ctx.set_source(dish)
            ctx.paint()
            ctx.restore()
            rim = cairo.LinearGradient(0, fy, 0, fy + fh)
            rim.add_color_stop_rgba(0, 1, 1, 1, 0.07)
            rim.add_color_stop_rgba(0.25, 1, 1, 1, 0)
            rim.add_color_stop_rgba(0.8, 1, 1, 1, 0)
            rim.add_color_stop_rgba(1, 1, 1, 1, 0.05)
            ctx.set_source(rim)
            ctx.paint()
            ctx.restore()
            ky, ch = fy, fh  # legends and icons sit on the top face
            kx, cw = fx, fw
            key = self.by_slot.get(slot)
            active = key is not None and key in (self.selected, self.hovered)
            if key is not None:
                color = accent() if active or key in self.custom else (0.9, 0.91, 0.93)
                ctx.set_source_rgb(*color)
                kb.draw_icon(ctx, kb.ICONS.get(key, "dot"), kx + cw / 2, ky + ch * 0.46, min(cw * 0.72, ch * 0.66))
                if slot[0] == "f" and slot[1] <= 12:
                    self._f_label(ctx, slot[1], kx, ky, cw, ch, unit)
            elif slot and slot[0] == "switch":
                ctx.set_source_rgb(0.9, 0.91, 0.93)
                size = min(cw, ch)
                self._legend(ctx, legend, kx - 0.2 * size, ky, cw, ch, unit, center=True)
                kb.draw_icon(ctx, "computer", kx + cw / 2 + 0.02 * size, ky + ch / 2, size * 0.8)
            elif legend.startswith("@"):  # arrow keys are drawn, not typed
                ctx.set_source_rgba(0.9, 0.91, 0.93, 0.85)
                kb.draw_icon(ctx, legend[1:], kx + cw / 2, ky + ch / 2, min(cw, ch))
            elif legend:
                ctx.set_source_rgba(0.9, 0.91, 0.93, 0.85)
                self._legend(ctx, legend, kx, ky, cw, ch, unit, center=len(legend) == 1)
            if active:
                ctx.set_source_rgb(*accent())
                ctx.set_line_width(2.5 if key == self.selected else 1.5)
                rounded(ctx, kx - 1.5, ky - 1.5, cw + 3, ch + 3, 0.18 * unit)
                ctx.stroke()

    @staticmethod
    def _f_label(ctx, number, kx, ky, cw, ch, unit):
        """The small F-number printed in a function key's lower right corner."""
        size = unit * 0.15
        if size < 5:
            return
        ctx.save()
        ctx.set_source_rgba(0.9, 0.91, 0.93, 0.5)
        ctx.set_font_size(size)
        text = f"F{number}"
        width = ctx.text_extents(text).x_advance
        ctx.move_to(kx + cw - width - 0.07 * unit, ky + ch - 0.06 * unit)
        ctx.show_text(text)
        ctx.restore()

    @staticmethod
    def _legend(ctx, text, kx, ky, cw, ch, unit, center):
        """Single characters centred; words at the cap's lower left, as printed on the keyboard."""
        size = max(7.0, unit * (0.36 if center else 0.24))
        ctx.set_font_size(size)
        width = ctx.text_extents(text).x_advance
        room = cw - 0.2 * unit
        if width > room:  # shrink long words to fit their key
            size *= room / width
            ctx.set_font_size(size)
            width = ctx.text_extents(text).x_advance
        if center:
            ctx.move_to(kx + (cw - width) / 2, ky + ch / 2 + size * 0.36)
        else:
            ctx.move_to(kx + 0.12 * unit, ky + ch - 0.16 * unit)
        ctx.show_text(text)


def rounded(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    for cx, cy, start in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                          (x + r, y + h - r, 90), (x + r, y + r, 180)):
        ctx.arc(cx, cy, r, math.radians(start), math.radians(start + 90))
    ctx.close_path()


class Thumb(Gtk.DrawingArea):
    """A small picture of a device for the sidebar."""

    def __init__(self, kind, picture=None, size=40):
        super().__init__(content_width=size, content_height=size, valign=Gtk.Align.CENTER)
        self.kind, self.picture = kind, picture
        self.set_draw_func(self._draw)

    def _draw(self, _area, ctx, w, h):
        if self.picture:
            pw, ph = self.picture.size
            scale = min(w / pw, h / ph)
            self.picture.paint(ctx, (w - pw * scale) / 2, (h - ph * scale) / 2, pw * scale, ph * scale)
            return
        if self.kind == "keyboard":
            bw, bh = w, h * 0.42
            x, y = 0, (h - bh) / 2
            ctx.set_source_rgb(0.33, 0.34, 0.37)
            rounded(ctx, x, y, bw, bh, 3)
            ctx.fill()
            ctx.set_source_rgb(0.15, 0.155, 0.17)
            cols, rows = 11, 4
            kw, kh = (bw - 4) / cols, (bh - 4) / rows
            for r in range(rows):
                for c in range(cols):
                    rounded(ctx, x + 2 + c * kw + 0.4, y + 2 + r * kh + 0.4, kw - 0.8, kh - 0.8, 0.6)
                    ctx.fill()
            return
        ctx.set_source_rgb(0.27, 0.28, 0.31)  # a plain mouse
        rounded(ctx, w * 0.27, h * 0.06, w * 0.46, h * 0.88, w * 0.23)
        ctx.fill()


class Battery(Gtk.DrawingArea):
    """A battery outline filled to its level."""

    def __init__(self):
        super().__init__(content_width=20, content_height=11, valign=Gtk.Align.CENTER)
        self.level, self.charging, self.low = 0, False, False
        self.set_draw_func(self._draw)

    def set(self, percent, charging, low):
        self.level, self.charging, self.low = percent, charging, low
        self.queue_draw()

    def _draw(self, _area, ctx, w, h):
        color = (0.88, 0.2, 0.2) if self.low else (0.2, 0.7, 0.4) if self.charging else ink(self, 0.75)[:3]
        ctx.set_line_width(1.2)
        ctx.set_source_rgba(*ink(self, 0.45))
        rounded(ctx, 0.6, 0.6, w - 3.6, h - 1.2, 2.6)
        ctx.stroke()
        ctx.rectangle(w - 2.4, h / 2 - 2, 2, 4)
        ctx.fill()
        ctx.set_source_rgb(*color)
        rounded(ctx, 2.4, 2.4, max(1.6, (w - 7.2) * self.level / 100), h - 4.8, 1.2)
        ctx.fill()


class PartList(Stage):
    """For devices without a picture: their parts as a tidy grid of labels."""

    def __init__(self, parts, describe, on_select):
        super().__init__(parts, describe, on_select)
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=2,
                           max_children_per_line=4, row_spacing=10, column_spacing=10, valign=Gtk.Align.START,
                           margin_start=20, margin_end=20, margin_top=20, margin_bottom=20)
        for key, name in parts:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            box.append(Gtk.Label(label=name, xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["part"]))
            self.labels[key] = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
            box.append(self.labels[key])
            button = Gtk.Button(child=box, css_classes=["tag"])
            self.add_part(key, button)
            flow.append(Gtk.FlowBoxChild(child=button, focusable=False))
        self.add_overlay(flow)
        self.set_measure_overlay(flow, True)
        self.sync()
