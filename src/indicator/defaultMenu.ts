import { GObject, St, Clutter, Gio, GLib } from '../gi/ext';
import SignalHandling from '../utils/signalHandling';
import Indicator from './indicator';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {
    enableScalingFactorSupport,
    getMonitors,
    getMonitorScalingFactor,
    getScalingFactorOf,
} from '../utils/ui';
import Settings from '../settings/settings';
import GlobalState from '../utils/globalState';
import CurrentMenu from './currentMenu';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import LayoutButton from './layoutButton';
import { logger } from '../utils/logger';
import { registerGObjectClass } from '../utils/gjs';
import { Monitor } from 'resource:///org/gnome/shell/ui/layout.js';
import Layout from '../components/layout/Layout';
import { _ } from '../translations';
import { widgetOrientation } from '../utils/gnomesupport';
import { createButton, createIconButton } from './utils';

const debug = logger('DefaultMenu');

class LayoutsRow extends St.BoxLayout {
    static {
        registerGObjectClass(this, {
            GTypeName: 'LayoutsRow',
            Signals: {
                'selected-layout': {
                    param_types: [GObject.TYPE_STRING],
                },
            },
        });
    }

    private _layoutsBox: St.BoxLayout;
    private _layoutsButtons: LayoutButton[];
    private _label: St.Label;
    private _dimensions: St.Label;
    private _monitor: Monitor;

    constructor(
        parent: Clutter.Actor,
        layouts: Layout[],
        selectedId: string,
        monitor: Monitor,
        previewScale: number
    ) {
        super({
            xAlign: Clutter.ActorAlign.CENTER,
            yAlign: Clutter.ActorAlign.CENTER,
            xExpand: true,
            yExpand: true,
            style: 'spacing: 8px',
            ...widgetOrientation(true),
        });
        this._layoutsBox = new St.BoxLayout({
            xAlign: Clutter.ActorAlign.CENTER,
            yAlign: Clutter.ActorAlign.CENTER,
            xExpand: true,
            yExpand: true,
            styleClass: 'layouts-box-layout',
        });
        this._monitor = monitor;
        this._label = new St.Label({
            text:
                monitor.width < monitor.height
                    ? _('Portrait display')
                    : _('Landscape display'),
            styleClass: 'monitor-layouts-title',
        });
        this.add_child(this._label);
        this._label.style = 'font-weight: bold;';
        this.add_child(this._layoutsBox);
        this._dimensions = new St.Label({
            text: `${monitor.width} × ${monitor.height}`,
            styleClass: 'monitor-layouts-title',
            style: 'color: rgba(255,255,255,0.75);',
        });
        this.add_child(this._dimensions);
        parent.add_child(this);
        const selectedIndex = layouts.findIndex(lay => lay.id === selectedId);
        const hasGaps = Settings.get_inner_gaps(1).top > 0;
        const layoutHeight = Math.max(
            1,
            Math.round(monitor.height * previewScale)
        );
        const layoutWidth = Math.max(
            1,
            Math.round(monitor.width * previewScale)
        );
        this._layoutsButtons = layouts.map((lay, ind) => {
            const btn = new LayoutButton(
                this._layoutsBox,
                lay,
                hasGaps ? 2 : 0,
                layoutHeight,
                layoutWidth
            );
            btn.connect(
                'clicked',
                () => !btn.checked && this.emit('selected-layout', lay.id)
            );
            if (ind === selectedIndex) btn.set_checked(true);
            return btn;
        });
    }

    public selectLayout(selectedId: string) {
        const selectedIndex = GlobalState.get().layouts.findIndex(
            lay => lay.id === selectedId
        );
        this._layoutsButtons.forEach((btn, ind) =>
            btn.set_checked(ind === selectedIndex)
        );
    }

    public updateMonitorName(
        displays: { x: number; y: number; name: string; dimensions: string }[]
    ) {
        const m = this._monitor;
        const display = displays.find(d => d.x === m.x && d.y === m.y);
        if (!display) return;
        this._label.set_text(display.name);
        if (display.dimensions) this._dimensions.set_text(display.dimensions);
    }
}

export default class DefaultMenu implements CurrentMenu {
    private readonly _signals: SignalHandling;
    private readonly _indicator: Indicator;

    private _layoutsRows: LayoutsRow[];
    private _container: St.BoxLayout;
    private _scalingFactor: number;
    private _children: St.Widget[];
    private _openPrefsFn: () => void;

    constructor(
        indicator: Indicator,
        enableScalingFactor: boolean,
        openPrefsFn: () => void
    ) {
        this._indicator = indicator;
        this._signals = new SignalHandling();
        this._openPrefsFn = openPrefsFn;
        this._children = [];
        const layoutsPopupMenu = new PopupMenu.PopupBaseMenuItem({
            style_class: 'indicator-menu-item',
        });
        this._children.push(layoutsPopupMenu);
        this._container = new St.BoxLayout({
            xAlign: Clutter.ActorAlign.CENTER,
            yAlign: Clutter.ActorAlign.CENTER,
            xExpand: true,
            yExpand: true,
            styleClass: 'default-menu-container',
            ...widgetOrientation(true),
        });
        layoutsPopupMenu.add_child(this._container);
        (this._indicator.menu as PopupMenu.PopupMenu).addMenuItem(
            layoutsPopupMenu
        );

        if (enableScalingFactor) {
            const monitor = Main.layoutManager.findMonitorForActor(
                this._container
            );
            const scalingFactor = getMonitorScalingFactor(
                monitor?.index ?? Main.layoutManager.primaryIndex
            );
            enableScalingFactorSupport(this._container, scalingFactor);
        }
        this._scalingFactor = getScalingFactorOf(this._container)[1];

        this._layoutsRows = [];
        this._drawLayouts();
        // update the layouts shown by the indicator when they are modified
        this._signals.connect(
            Settings,
            Settings.KEY_SETTING_LAYOUTS_JSON,
            () => {
                this._drawLayouts();
            }
        );
        this._signals.connect(Settings, Settings.KEY_INNER_GAPS, () => {
            this._drawLayouts();
        });

        // if the selected layout was changed externaly, update the selected button
        this._signals.connect(
            Settings,
            Settings.KEY_SETTING_SELECTED_LAYOUTS,
            () => {
                this._updateScaling();
                if (this._layoutsRows.length !== getMonitors().length)
                    this._drawLayouts();

                const selected_layouts = Settings.get_selected_layouts();
                const wsIndex =
                    global.workspaceManager.get_active_workspace_index();
                getMonitors().forEach((m, index) => {
                    const selectedId =
                        wsIndex < selected_layouts.length
                            ? selected_layouts[wsIndex][index]
                            : GlobalState.get().layouts[0].id;
                    this._layoutsRows[index].selectLayout(selectedId);
                });
            }
        );

        this._signals.connect(
            global.workspaceManager,
            'active-workspace-changed',
            () => {
                const selected_layouts = Settings.get_selected_layouts();
                const wsIndex =
                    global.workspaceManager.get_active_workspace_index();
                getMonitors().forEach((m, index) => {
                    const selectedId =
                        wsIndex < selected_layouts.length
                            ? selected_layouts[wsIndex][index]
                            : GlobalState.get().layouts[0].id;
                    this._layoutsRows[index].selectLayout(selectedId);
                });
            }
        );

        this._signals.connect(Main.layoutManager, 'monitors-changed', () => {
            if (enableScalingFactor) {
                const monitor = Main.layoutManager.findMonitorForActor(
                    this._container
                );
                enableScalingFactorSupport(
                    this._container,
                    getMonitorScalingFactor(
                        monitor?.index ?? Main.layoutManager.primaryIndex
                    )
                );
                this._scalingFactor = getScalingFactorOf(this._container)[1];
            }
            // Rotation and resolution changes can leave the monitor count unchanged.
            this._drawLayouts();
        });
        const buttonsPopupMenu = this._buildEditingButtonsRow();
        (this._indicator.menu as PopupMenu.PopupMenu).addMenuItem(
            buttonsPopupMenu
        );
        this._children.push(buttonsPopupMenu);
    }

    // compute monitors details and update labels asynchronously (if we have successful results...)
    private _computeMonitorsDetails() {
        const rows = this._layoutsRows;
        const service = 'org.gnome.Mutter.DisplayConfig';
        Gio.DBus.session.call(
            service,
            '/org/gnome/Mutter/DisplayConfig',
            service,
            'GetCurrentState',
            null,
            null,
            Gio.DBusCallFlags.NONE,
            3000,
            null,
            (bus, result) => {
                try {
                    const [, physical, logical] = bus
                        .call_finish(result)
                        .deepUnpack() as [
                        number,
                        [
                            string[],
                            [
                                string,
                                number,
                                number,
                                number,
                                number,
                                number,
                                Record<string, GLib.Variant>,
                            ][],
                            Record<string, GLib.Variant>,
                        ][],
                        [number, number, number, number, boolean, string[][]][],
                    ];
                    if (this._layoutsRows !== rows) return;
                    const displays = logical.map(
                        ([x, y, , transform, , outputs]) => {
                            const [connector, , model] = outputs[0];
                            const [, modes, props] = physical.find(
                                ([spec]) => spec[0] === connector
                            )!;
                            const mode = modes.find(m =>
                                m[6]['is-current']?.deepUnpack()
                            );
                            const description =
                                (props[
                                    'display-name'
                                ]?.deepUnpack() as string) || connector;
                            const brand = description.split(' ')[0];
                            const name =
                                model &&
                                model !== 'unknown' &&
                                !description.includes(model)
                                    ? model
                                          .toLowerCase()
                                          .startsWith(brand.toLowerCase())
                                        ? model
                                        : `${brand} ${model}`
                                    : description;
                            const [w, h] = mode
                                ? transform % 2
                                    ? [mode[2], mode[1]]
                                    : [mode[1], mode[2]]
                                : [null, null];
                            return {
                                x,
                                y,
                                name,
                                dimensions: w ? `${w} × ${h}` : '',
                                connector,
                            };
                        }
                    );
                    const names = displays.map(d => d.name);
                    for (const d of displays) {
                        if (names.filter(name => name === d.name).length > 1)
                            d.name += ` · ${d.connector}`;
                    }
                    rows.forEach(row => row.updateMonitorName(displays));
                } catch (error) {
                    debug(String(error));
                }
            }
        );
    }

    private _updateScaling() {
        const newScalingFactor = getScalingFactorOf(this._container)[1];
        if (this._scalingFactor === newScalingFactor) return;

        this._scalingFactor = newScalingFactor;
        this._drawLayouts();
    }

    private _buildEditingButtonsRow() {
        const buttonsBoxLayout = new St.BoxLayout({
            xAlign: Clutter.ActorAlign.CENTER,
            yAlign: Clutter.ActorAlign.CENTER,
            xExpand: true,
            yExpand: true,
            styleClass: 'buttons-box-layout',
        });

        const editLayoutsBtn = createButton(
            'edit-symbolic',
            `${_('Edit Layouts')}...`,
            this._indicator.path
        );
        editLayoutsBtn.connect('clicked', () =>
            this._indicator.openLayoutEditor()
        );
        buttonsBoxLayout.add_child(editLayoutsBtn);
        const newLayoutBtn = createButton(
            'add-symbolic',
            `${_('New Layout')}...`,
            this._indicator.path
        );
        newLayoutBtn.connect('clicked', () =>
            this._indicator.newLayoutOnClick(true)
        );
        buttonsBoxLayout.add_child(newLayoutBtn);

        const prefsBtn = createIconButton(
            'prefs-symbolic',
            this._indicator.path
        );
        prefsBtn.connect('clicked', () => {
            this._openPrefsFn();
            this._indicator.menu.toggle();
        });
        buttonsBoxLayout.add_child(prefsBtn);

        const buttonsPopupMenu = new PopupMenu.PopupBaseMenuItem({
            style_class: 'indicator-menu-item',
        });
        buttonsPopupMenu.add_child(buttonsBoxLayout);

        return buttonsPopupMenu;
    }

    private _drawLayouts() {
        const layouts = GlobalState.get().layouts;
        this._container.destroy_all_children();
        this._layoutsRows = [];

        const selected_layouts = Settings.get_selected_layouts();
        const ws_index = global.workspaceManager.get_active_workspace_index();
        const monitors = getMonitors();
        const previewScale = Math.min(
            ...monitors.map(m => Math.min(96 / m.width, 128 / m.height))
        );
        this._layoutsRows = monitors.map(monitor => {
            const ws_selected_layouts =
                ws_index < selected_layouts.length
                    ? selected_layouts[ws_index]
                    : [];
            const selectedId =
                monitor.index < ws_selected_layouts.length
                    ? ws_selected_layouts[monitor.index]
                    : GlobalState.get().layouts[0].id;
            const row = new LayoutsRow(
                this._container,
                layouts,
                selectedId,
                monitor,
                previewScale
            );
            row.connect(
                'selected-layout',
                (r: LayoutsRow, layoutId: string) => {
                    this._indicator.selectLayoutOnClick(
                        monitor.index,
                        layoutId
                    );
                }
            );
            return row;
        });
        this._computeMonitorsDetails();
    }

    public destroy() {
        this._signals.disconnect();
        this._layoutsRows.forEach(lr => lr.destroy());
        this._layoutsRows = [];
        this._children.forEach(c => c.destroy());
        this._children = [];
    }
}
