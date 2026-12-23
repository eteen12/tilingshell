# Tiling Shell for mixed monitors

I use a portrait ultrawide next to a landscape monitor. I wanted three stacked windows on one screen and a large work area beside two smaller windows on the other. Picking between identical landscape thumbnails made it hard to tell how a layout would actually look.

I forked [Domenico Ferraro’s Tiling Shell 18.0](https://github.com/domferr/tilingshell/tree/18.0) so I could edit both screens together and keep Ubuntu-style edge snapping while dragging through custom zones.

![The editor showing three stacked panes on a portrait LG and one large pane beside two smaller panes on a landscape Acer](doc/fork/monitors.png)

## What I changed

**One editor for both monitors.** Open **Edit Layouts** from the panel. Each connected display has its own preset selector, model name, and resolution. The previews use a shared scale, so you can see how much space each pane will get. The panel picker also follows display rotation and resolution changes.

**Independent edits.** Pick a workspace, select a pane, then split it left/right or top/bottom. Drag a divider to resize the panes on either side. Each monitor has its own Undo button. Saving an edit to a shared preset keeps the original available to the other monitor and workspaces.

**Edge snapping during a custom drag.** I wanted to drop a window into a custom zone most of the time and still be able to throw it into a corner. In the default edge mode, the outer eight pixels of the work area take priority. Move back inside before releasing to return to your custom layout.

| Drop location | Result |
| --- | --- |
| Inside the screen | Highlighted custom zone |
| Left or right edge | Corresponding half |
| Bottom center | Bottom half |
| Corner | Corresponding quarter |
| Top center | Maximize |

On a fresh installation, dragging shows zones without a modifier. Hold **Ctrl** to hide the custom grid. Inner and outer gaps default to zero. These are preferences you can change.

## Editing two layouts at once

Here I split the middle pane on the LG, divided the large pane on the Acer, and moved the Acer’s vertical divider. The preview shows both changes before I save.

![The same monitors after splitting the center pane on the LG and resizing the columns on the Acer](doc/fork/splits.png)

The screenshots show the real GTK editor running with example display data. [Three sample presets](layouts.monitor.json) are available to import from Tiling Shell preferences.

## Build and install

Tested on Ubuntu 24.04 with GNOME Shell 46 and Wayland. The editor needs Python 3, PyGObject, GTK 4, and Cairo. Use a recent Node.js and npm for the extension build.

**Already using Tiling Shell?** This fork uses the upstream extension ID and settings. Installing it replaces the user-installed copy. Export your layouts and back up any local changes first. Existing preferences take precedence over the defaults above. An upstream update can overwrite this fork.

```sh
sudo apt install git libglib2.0-dev libxml2-utils python3-gi python3-gi-cairo gir1.2-gtk-4.0
git clone https://github.com/eteen12/tilingshell.git
cd tilingshell
npm install
npm run build
npm run install:extension
```

Log out and back in on Wayland, then enable **Tiling Shell — Monitor Layouts** in Extensions. Disable competing drag handlers such as Ubuntu Tiling Assistant. If you already had Tiling Shell, set the tiling activation key to **(None)**, enable screen edges, and choose **Default** edge mode to get the behavior above.

To try the editor after building without reloading GNOME Shell, run `/usr/bin/python3 dist/editor.py`. It opens workspace 1 and uses your real Tiling Shell settings. Choose **Cancel** to leave them unchanged.

## Checks

Run these after building. The editor test uses in-memory settings and two simulated displays. It needs Xvfb and xauth.

```sh
node tests/edges.cjs
GDK_BACKEND=x11 xvfb-run -a /usr/bin/python3 tests/test_editor.py
```

## Credits

Tiling Shell’s tiling engine, layout format, and original editor are upstream work. This is my personal fork. See the [original README](UPSTREAM.md), [upstream project](https://github.com/domferr/tilingshell), and [GPL license](LICENSE).
