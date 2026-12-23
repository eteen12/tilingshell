import os, sys

os.environ["GSETTINGS_BACKEND"] = "memory"
sys.path.insert(0, "dist")
import editor as e
from gi.repository import GLib, Gtk
import json

e.displays = lambda: [
    ("Portrait", 1080, 2560, "DP-1"),
    ("Landscape", 1920, 1080, "DP-2"),
]
s = e.settings
layouts = json.load(open("layouts.monitor.json"))
rows = [[layouts[0]["id"]] * 2, [layouts[1]["id"], layouts[0]["id"]]]
s.set_string("layouts-json", json.dumps(layouts))
s.set_value("selected-layouts", GLib.Variant("aas", rows))
app = Gtk.Application(application_id="local.ethan.TestLayouts")
app.register(None)
win = e.Editor(app)


def run():
    for i in range(60):
        GLib.MainContext.default().iteration(False)


run()
a, b = win.panels
assert a.area.get_width() > 0 and b.area.get_width() > 0
a.divide("x")
a.divide("y")
assert len(list(e.lines(a.tiles))) == 4
a.revert()
a.revert()
assert a.tiles == a.original
a.begin(None, a.area.get_width() * 0.65, a.area.get_height() * 0.3)
a.update(None, -12, 0)
a.end()
assert (
    a.tiles != a.original
    and abs(sum(t["width"] * t["height"] for t in a.tiles) - 1) < 1e-6
)
win.commit()
out = s.get_value("selected-layouts").unpack()
assert out[0][0] != rows[0][0] and out[0][1] == rows[0][1] and out[1] == rows[1]
assert json.loads(s.get_string("layouts-json"))[:3] == layouts
print("PASS", out)
