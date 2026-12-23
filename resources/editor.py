#!/usr/bin/python3
import copy, json, sys, pathlib, gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Gdk, Gio, GLib

ROOT = pathlib.Path(__file__).resolve().parent
schema = Gio.SettingsSchemaSource.new_from_directory(
    str(ROOT / "schemas"), Gio.SettingsSchemaSource.get_default(), False
)
settings = Gio.Settings.new_full(
    schema.lookup("org.gnome.shell.extensions.tilingshell", False), None, None
)
service = "org.gnome.Mutter.DisplayConfig"
path = "/org/gnome/Mutter/DisplayConfig"


def displays():
    _, physical, logical, _ = (
        Gio.bus_get_sync(Gio.BusType.SESSION, None)
        .call_sync(service, path, service, "GetCurrentState", None, None, 0, 3000, None)
        .unpack()
    )
    result = []
    for x, y, scale, rotation, primary, outputs, _ in logical:
        connector, vendor, model, serial = outputs[0]
        _, modes, props = next(p for p in physical if p[0] == outputs[0])
        w, h = next(m[1:3] for m in modes if m[-1].get("is-current"))
        if rotation % 2:
            w, h = h, w
        desc = props.get("display-name") or connector
        brand = desc.split()[0]
        name = (
            desc
            if model in ("", "unknown") or model in desc
            else model
            if model.lower().startswith(brand.lower())
            else brand + " " + model
        )
        result.append((name, w, h, connector))
    return [
        (
            name if sum(d[0] == name for d in result) == 1 else name + " · " + port,
            w,
            h,
            port,
        )
        for name, w, h, port in result
    ]


# Each slider joins the edges of the adjacent rectangles in its group.
def lines(tiles):
    for g in sorted({g for t in tiles for g in t["groups"]}):
        ids = [i for i, t in enumerate(tiles) if g in t["groups"]]
        for a, b, c, d in [
            ("x", "width", "y", "height"),
            ("y", "height", "x", "width"),
        ]:
            starts = {round(tiles[i][a], 6) for i in ids}
            ends = {round(tiles[i][a] + tiles[i][b], 6) for i in ids}
            common = starts & ends
            if len(common) != 1:
                continue
            p = common.pop()
            if not all(
                min(abs(tiles[i][a] - p), abs(tiles[i][a] + tiles[i][b] - p)) < 1e-5
                for i in ids
            ):
                continue
            yield (
                g,
                a,
                b,
                p,
                min(tiles[i][c] for i in ids),
                max(tiles[i][c] + tiles[i][d] for i in ids),
                ids,
            )
            break


def split(tiles, index, axis):
    old = tiles[index]
    size = "width" if axis == "x" else "height"
    if old[size] < 0.10:
        return False
    g = max([0] + [j for t in tiles for j in t["groups"]]) + 1
    first, second = copy.deepcopy(old), copy.deepcopy(old)
    first[size] = second[size] = old[size] / 2
    second[axis] += first[size]
    for group, a, b, p, _, _, ids in lines(tiles):
        if index in ids and a == axis:
            (second if abs(old[a] - p) < 1e-5 else first)["groups"].remove(group)
    for t in (first, second):
        t["groups"].append(g)
    tiles[index : index + 1] = [first, second]
    return True


def move(tiles, line, value):
    g, a, b, p, lo, hi, ids = line
    left = [tiles[i] for i in ids if tiles[i][a] < p - 1e-5]
    right = [tiles[i] for i in ids if tiles[i][a] >= p - 1e-5]
    value = max(
        max(t[a] + 0.05 for t in left),
        min(value, min(t[a] + t[b] - 0.05 for t in right)),
    )
    for t in left:
        t[b] = value - t[a]
    for t in right:
        t[b] = t[a] + t[b] - value
        t[a] = value


def button(text, fn):
    b = Gtk.Button(label=text)
    b.connect("clicked", lambda *_: fn())
    return b


def box(vertical=False, spacing=8):
    return Gtk.Box(
        orientation=Gtk.Orientation.VERTICAL
        if vertical
        else Gtk.Orientation.HORIZONTAL,
        spacing=spacing,
        halign=Gtk.Align.CENTER,
    )


class Panel:
    def __init__(self, owner, i, display, scale, active):
        self.owner = owner
        self.i = i
        self.name, w, h, self.port = display
        self.w = w
        self.h = h
        self.history = []
        self.selected = 0
        self.drag = None
        self.active = active
        self.tiles = copy.deepcopy(owner.layouts[active])
        self.original = copy.deepcopy(self.tiles)
        col = self.col = box(True, 10)
        title = Gtk.Label(label=self.name)
        title.add_css_class("title-3")
        col.append(title)
        self.keys = list(owner.layouts)
        self.choice = Gtk.DropDown.new_from_strings(self.keys)
        self.choice.set_selected(self.keys.index(active))
        self.choice.set_size_request(240, -1)
        self.last_choice = self.choice.get_selected()
        self.handler = self.choice.connect("notify::selected", self.choose)
        col.append(self.choice)
        surface = box()
        surface.set_vexpand(True)
        surface.set_valign(Gtk.Align.CENTER)
        col.append(surface)
        area = self.area = Gtk.DrawingArea(
            content_width=round(w * scale), content_height=round(h * scale)
        )
        area.set_draw_func(self.draw)
        surface.append(area)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self.begin)
        drag.connect("drag-update", self.update)
        drag.connect("drag-end", self.end)
        area.add_controller(drag)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self.hover)
        area.add_controller(motion)
        dims = Gtk.Label(label=f"{w} × {h}")
        dims.add_css_class("dim-label")
        col.append(dims)
        tools = box()
        col.append(tools)
        tools.append(button("Split left/right", lambda: self.divide("x")))
        tools.append(button("Split top/bottom", lambda: self.divide("y")))
        tools = box()
        col.append(tools)
        tools.append(button("New layout", self.blank))
        self.undo = button("Undo", self.revert)
        tools.append(self.undo)
        self.undo.set_sensitive(False)

    def choose(self, *args):
        self.remember()
        self.last_choice = self.choice.get_selected()
        self.tiles = copy.deepcopy(
            self.owner.layouts[self.keys[self.choice.get_selected()]]
        )
        self.changed()

    def remember(self):
        self.history.append(
            (copy.deepcopy(self.tiles), self.last_choice, self.selected)
        )
        self.undo.set_sensitive(True)

    def changed(self):
        self.selected = min(self.selected, len(self.tiles) - 1)
        self.area.queue_draw()
        self.owner.changed()

    def blank(self):
        self.remember()
        self.last_choice = Gtk.INVALID_LIST_POSITION
        with self.choice.handler_block(self.handler):
            self.choice.set_selected(self.last_choice)
        self.tiles = [dict(x=0, y=0, width=1, height=1, groups=[])]
        self.changed()

    def revert(self):
        if not self.history:
            return
        self.tiles, k, self.selected = self.history.pop()
        self.last_choice = k
        with self.choice.handler_block(self.handler):
            self.choice.set_selected(k)
        self.undo.set_sensitive(bool(self.history))
        self.changed()

    def divide(self, axis):
        self.remember()
        if not split(self.tiles, self.selected, axis):
            self.revert()
            self.owner.status.set_text("That pane is too small to split again.")
            return
        self.changed()

    def draw(self, area, c, w, h):
        c.set_source_rgb(0.12, 0.13, 0.15)
        c.paint()
        for i, t in enumerate(self.tiles):
            x, y, tw, th = t["x"] * w, t["y"] * h, t["width"] * w, t["height"] * h
            sel = i == self.selected
            c.rectangle(x + 1.5, y + 1.5, tw - 3, th - 3)
            c.set_source_rgb(*((0.16, 0.34, 0.55) if sel else (0.24, 0.26, 0.29)))
            c.fill_preserve()
            c.set_source_rgb(*((0.52, 0.78, 1) if sel else (0.48, 0.51, 0.54)))
            c.set_line_width(1.5)
            c.stroke()
            label = str(i + 1)
            c.set_font_size(13)
            c.set_source_rgb(0.96, 0.96, 0.98)
            c.move_to(x + tw / 2 - c.text_extents(label).width / 2, y + th / 2 + 4)
            c.show_text(label)
        for _, a, _, p, lo, hi, _ in lines(self.tiles):
            mid = (lo + hi) / 2
            if a == "x":
                c.rectangle(p * w - 2, mid * h - 8, 4, 16)
            else:
                c.rectangle(mid * w - 8, p * h - 2, 16, 4)
            c.set_source_rgb(0.9, 0.92, 0.95)
            c.fill()

    def hit(self, x, y):
        w, h = self.area.get_width(), self.area.get_height()
        for line in lines(self.tiles):
            _, a, _, p, lo, hi, _ = line
            dist, pos = (abs(x - p * w), y / h) if a == "x" else (abs(y - p * h), x / w)
            if dist <= 6 and lo <= pos <= hi:
                return line

    def hover(self, controller, x, y):
        l = self.hit(x, y)
        self.area.set_cursor_from_name(
            ("col-resize" if l[1] == "x" else "row-resize") if l else "pointer"
        )

    def begin(self, gesture, x, y):
        self.drag = self.hit(x, y)
        if self.drag:
            self.remember()
            return
        for i, t in enumerate(self.tiles):
            if (
                t["x"] <= x / self.area.get_width() <= t["x"] + t["width"]
                and t["y"] <= y / self.area.get_height() <= t["y"] + t["height"]
            ):
                self.selected = i
                self.area.queue_draw()
                break

    def update(self, gesture, dx, dy):
        if self.drag:
            self.tiles = copy.deepcopy(self.history[-1][0])
            move(
                self.tiles,
                self.drag,
                self.drag[3]
                + (
                    dx / self.area.get_width()
                    if self.drag[1] == "x"
                    else dy / self.area.get_height()
                ),
            )
            self.changed()

    def end(self, *args):
        self.drag = None


def build_save(layouts, rows, ws, panels):
    layouts = copy.deepcopy(layouts)
    rows = copy.deepcopy(rows)
    for p in panels:
        if p.tiles == p.original:
            continue
        key = next((k for k, v in layouts.items() if v == p.tiles), None)
        if key is None:
            base = f"{p.name} · Workspace {ws + 1}"
            key = base
            count = 1
            while key in layouts and (
                key != p.active or sum(r.count(key) for r in rows) > 1
            ):
                count += 1
                key = f"{base} ({count})"
            layouts[key] = p.tiles
        rows[ws][p.i] = key
    return layouts, rows


class Editor:
    def __init__(self, app):
        self.win = Gtk.ApplicationWindow(application=app, title="Edit monitor layouts")
        self.win.set_default_size(820, 780)
        body = box(True, 14)
        body.set_halign(Gtk.Align.FILL)
        self.win.set_child(body)
        for side in ("top", "bottom", "start", "end"):
            getattr(body, "set_margin_" + side)(18)
        rows = settings.get_value("selected-layouts").unpack()
        self.ws = Gtk.DropDown.new_from_strings(
            [f"Workspace {i + 1}" for i in range(len(rows))]
        )
        self.ws.set_selected(
            max(0, min(int(sys.argv[1]) if len(sys.argv) > 1 else 0, len(rows) - 1))
        )
        body.append(self.ws)
        body.append(
            Gtk.Label(
                label="Select a pane to split it, or drag a divider to resize it."
            )
        )
        self.grid = box(False, 24)
        self.grid.set_vexpand(True)
        scroll = Gtk.ScrolledWindow(
            vexpand=True, hexpand=True, min_content_width=620, min_content_height=360
        )
        scroll.set_child(self.grid)
        body.append(scroll)
        self.status = Gtk.Label()
        body.append(self.status)
        footer = box()
        body.append(footer)
        footer.append(button("Cancel", self.win.close))
        footer.append(button("Reset changes", self.load))
        self.save = button("Save layouts", self.commit)
        self.save.add_css_class("suggested-action")
        footer.append(self.save)
        self.ws.connect("notify::selected", lambda *_: self.load())
        self.load()
        self.win.present()
        self.sub = Gio.bus_get_sync(Gio.BusType.SESSION, None).signal_subscribe(
            service, service, "MonitorsChanged", path, None, 0, self.hotplug
        )

    def hotplug(self, *args):
        if self.save.get_sensitive():
            self.status.set_text(
                "Displays changed. Reset changes to reload the connected monitors."
            )
            self.save.set_sensitive(False)
        else:
            self.load()

    def load(self):
        self.devices = displays()
        self.index = self.ws.get_selected()
        self.layouts = {
            l["id"]: l["tiles"] for l in json.loads(settings.get_string("layouts-json"))
        }
        self.rows = settings.get_value("selected-layouts").unpack()
        while self.grid.get_first_child():
            self.grid.remove(self.grid.get_first_child())
        self.panels = []
        if self.index >= len(self.rows) or len(self.rows[self.index]) != len(
            self.devices
        ):
            self.status.set_text("Display configuration changed. Reopen the editor.")
            self.save.set_sensitive(False)
            return
        scale = min(min(340 / w, 330 / h) for _, w, h, _ in self.devices)
        for i, d in enumerate(self.devices):
            if i:
                self.grid.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
            panel = Panel(self, i, d, scale, self.rows[self.index][i])
            self.panels.append(panel)
            self.grid.append(panel.col)
        self.changed()
        print("Editor ready", self.devices, flush=True)

    def changed(self):
        dirty = [p.name for p in self.panels if p.tiles != p.original]
        self.ws.set_sensitive(not dirty)
        self.save.set_sensitive(bool(dirty))
        self.status.set_text(
            "Changes for " + ", ".join(dirty)
            if dirty
            else "Changes apply only to the selected workspace."
        )

    def commit(self):
        rows = settings.get_value("selected-layouts").unpack()
        layouts = {
            l["id"]: l["tiles"] for l in json.loads(settings.get_string("layouts-json"))
        }
        if self.devices != displays() or rows != self.rows or layouts != self.layouts:
            self.status.set_text(
                "Layouts or displays changed. Reset changes to reload them."
            )
            return
        updated, selected = build_save(layouts, rows, self.index, self.panels)
        settings.delay()
        if settings.set_string(
            "layouts-json",
            json.dumps([dict(id=k, tiles=v) for k, v in updated.items()]),
        ) and settings.set_value("selected-layouts", GLib.Variant("aas", selected)):
            settings.apply()
            Gio.Settings.sync()
            self.win.close()
        else:
            settings.revert()
            self.status.set_text("Could not save layouts.")


if __name__ == "__main__":
    app = Gtk.Application(application_id="local.ethan.MonitorLayouts")

    def open_editor(app):
        if app.get_active_window():
            app.get_active_window().present()
        else:
            app.editor = Editor(app)

    app.connect("activate", open_editor)
    app.run([sys.argv[0]])
