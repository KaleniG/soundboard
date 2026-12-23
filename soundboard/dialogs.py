import os

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

SHORTCUT_KEYS = ("stop_shortcut", "voice_next_shortcut", "voice_prev_shortcut", "noise_shortcut")

MODIFIER_KEYS = {
    Gdk.KEY_Shift_L, Gdk.KEY_Shift_R, Gdk.KEY_Control_L, Gdk.KEY_Control_R,
    Gdk.KEY_Alt_L, Gdk.KEY_Alt_R, Gdk.KEY_Meta_L, Gdk.KEY_Meta_R,
    Gdk.KEY_Super_L, Gdk.KEY_Super_R, Gdk.KEY_Hyper_L, Gdk.KEY_Hyper_R,
    Gdk.KEY_ISO_Level3_Shift, Gdk.KEY_ISO_Level5_Shift, Gdk.KEY_Caps_Lock,
    Gdk.KEY_Num_Lock,
}
REAL_MODIFIERS = (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK
                  | Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.META_MASK)


def short_path(path):
    home = GLib.get_home_dir()
    return "~" + path[len(home):] if path == home or path.startswith(home + os.sep) else path


def ask_name(parent, heading, confirm, initial, callback):
    dialog = Adw.AlertDialog(heading=heading)
    entry = Gtk.Entry(text=initial, activates_default=True)
    dialog.set_extra_child(entry)
    dialog.add_response("cancel", "Cancel")
    dialog.add_response("ok", confirm)
    dialog.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
    dialog.set_default_response("ok")
    dialog.set_close_response("cancel")

    def update(*_):
        dialog.set_response_enabled("ok", bool(entry.get_text().strip()))

    entry.connect("changed", update)
    update()
    dialog.connect("response", lambda _d, r: r == "ok" and callback(entry.get_text().strip()))
    dialog.present(parent)
    entry.grab_focus()


def volume_scale(value, upper, on_change, mark=False):
    scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, upper, 0.05)
    scale.set_value(value)
    scale.set_draw_value(False)
    scale.set_hexpand(True)
    scale.set_size_request(180, -1)
    scale.set_valign(Gtk.Align.CENTER)
    if mark:
        scale.add_mark(1.0, Gtk.PositionType.BOTTOM, None)
    scale.connect("value-changed", lambda s: on_change(round(s.get_value(), 2)))
    return scale


class ShortcutDialog(Adw.Dialog):
    """Captures one key combination, like GNOME Settings does."""

    def __init__(self, app, what, on_done):
        super().__init__(title="Set Shortcut", content_width=420)
        self.app = app
        self.on_done = on_done

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                      margin_top=12, margin_bottom=30, margin_start=30, margin_end=30)
        box.append(Gtk.Image(icon_name="preferences-desktop-keyboard-shortcuts-symbolic",
                             pixel_size=64, css_classes=["dim-label"], margin_bottom=6))
        box.append(Gtk.Label(label=f"Press a key combination for “{what}”",
                             wrap=True, justify=Gtk.Justification.CENTER, css_classes=["title-4"]))
        box.append(Gtk.Label(
            label="Press Esc to cancel or Backspace to remove the shortcut.",
            wrap=True, justify=Gtk.Justification.CENTER, css_classes=["dim-label"]))
        self.error = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER,
                               css_classes=["error"], visible=False)
        box.append(self.error)

        view = Adw.ToolbarView(content=box)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

        # our own shortcuts would be swallowed by GNOME while choosing a new one
        app.keybindings.suspend()
        self.connect("closed", lambda *_: app.keybindings.resume())

    def _on_key(self, controller, keyval, keycode, state):
        mods = state & Gtk.accelerator_get_default_mod_mask()
        event = controller.get_current_event()
        if event is not None:
            # use the key's unshifted symbol, so Shift+1 is stored as <Shift>1
            ok, base, *_ = self.get_display().translate_key(keycode, Gdk.ModifierType(0), event.get_layout())
            if ok:
                keyval = base
        keyval = Gdk.keyval_to_lower(keyval)

        if keyval in MODIFIER_KEYS:
            return True
        if not mods and keyval == Gdk.KEY_Escape:
            self.close()
            return True
        if not mods and keyval == Gdk.KEY_BackSpace:
            self._finish("")
            return True

        name = Gdk.keyval_name(keyval) or ""
        typed = Gdk.keyval_to_unicode(keyval) or keyval in (Gdk.KEY_Return, Gdk.KEY_Tab, Gdk.KEY_space)
        if typed and not name.startswith("KP_") and not mods & REAL_MODIFIERS:
            self.error.set_label("Add Ctrl, Alt or Super to this key. On its own it would "
                                 "stop working for typing in every app.")
            self.error.set_visible(True)
            return True

        self._finish(Gtk.accelerator_name(keyval, mods))
        return True

    def _finish(self, accel):
        self.close()
        self.on_done(accel)


class ShortcutRow(Adw.ActionRow):
    """A row showing a shortcut with Set / Remove buttons."""

    def __init__(self, app, title, subtitle, what, get, set_):
        super().__init__(title=title, subtitle=subtitle)
        self.app, self.what, self._get, self._set = app, what, get, set_
        self.label = Adw.ShortcutLabel(disabled_text="None", valign=Gtk.Align.CENTER)
        set_button = Gtk.Button(label="Set…", valign=Gtk.Align.CENTER)
        set_button.connect("clicked", self._choose)
        self.clear = Gtk.Button(icon_name="edit-clear-symbolic", valign=Gtk.Align.CENTER,
                                tooltip_text="Remove Shortcut", css_classes=["flat"])
        self.clear.connect("clicked", lambda *_: self._apply(""))
        self.add_suffix(self.label)
        self.add_suffix(set_button)
        self.add_suffix(self.clear)
        self.refresh()

    def refresh(self):
        accel = self._get()
        self.label.set_accelerator(accel or "")
        self.clear.set_sensitive(bool(accel))

    def _choose(self, *_):
        ShortcutDialog(self.app, self.what, self._apply).present(self.get_root())

    def _apply(self, accel):
        self._set(accel)
        self.refresh()


class SoundDialog(Adw.Dialog):
    def __init__(self, window, clip_id):
        clip = window.library.get(clip_id)
        super().__init__(title="Edit Sound", content_width=480, content_height=440)
        self.window, self.clip_id = window, clip_id
        library = window.library

        group = Adw.PreferencesGroup()
        self.name_row = Adw.EntryRow(title="Name", text=clip.name, show_apply_button=True)
        self.name_row.connect("apply", lambda r: library.rename(clip_id, r.get_text()))
        group.add(self.name_row)

        def set_shortcut(accel):
            if previous := window.app.set_sound_shortcut(clip_id, accel):
                window.toast(f"Shortcut moved from “{previous}”")

        self.shortcut_row = ShortcutRow(
            window.app, "Shortcut", "Plays the sound from anywhere, even in games",
            clip.name, lambda: (library.get(clip_id) or clip).shortcut, set_shortcut)
        group.add(self.shortcut_row)

        volume_row = Adw.ActionRow(title="Volume")
        volume_row.add_suffix(volume_scale(clip.volume, 2.0, lambda v: library.set_volume(clip_id, v), mark=True))
        group.add(volume_row)

        actions = Adw.PreferencesGroup()
        play = Adw.ButtonRow(title="Play", start_icon_name="media-playback-start-symbolic")
        play.connect("activated", lambda *_: window.play(clip_id))
        actions.add(play)
        danger = Adw.PreferencesGroup()
        trash = Adw.ButtonRow(title="Move to Trash", start_icon_name="user-trash-symbolic")
        trash.add_css_class("destructive-action")  # add, not replace: keeps the row's own style
        trash.connect("activated", self._trash)
        danger.add(trash)

        page = Adw.PreferencesPage()
        page.add(group)
        page.add(actions)
        page.add(danger)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)
        self.connect("closed", self._on_closed)

    def _on_closed(self, *_):
        # a typed name counts even without pressing the apply button
        text = self.name_row.get_text().strip()
        clip = self.window.library.get(self.clip_id)
        if clip and text and text != clip.name:
            self.window.library.rename(self.clip_id, text)

    def _trash(self, *_):
        self.close()
        self.window.trash_sound(self.clip_id)


class PreferencesDialog(Adw.PreferencesDialog):
    def __init__(self, app, parent):
        super().__init__(title="Preferences")
        self.app = app
        s = app.settings
        page = Adw.PreferencesPage()

        # ---- sound folder -------------------------------------------------
        folder = Adw.PreferencesGroup(
            title="Sound Folder",
            description="Sounds you add are copied here. Every folder inside it becomes a group.")
        self.folder_row = Adw.ActionRow(title=short_path(s.library_path), title_lines=1, use_markup=False)
        self.folder_row.add_prefix(Gtk.Image(icon_name="folder-symbolic"))
        open_button = Gtk.Button(icon_name="folder-open-symbolic", tooltip_text="Open in Files",
                                 valign=Gtk.Align.CENTER, css_classes=["flat"])
        open_button.connect("clicked", lambda *_: Gtk.FileLauncher(
            file=Gio.File.new_for_path(s.library_path)).launch(self.get_root(), None, None, None))
        choose = Gtk.Button(label="Change…", valign=Gtk.Align.CENTER)
        choose.connect("clicked", self._choose_folder)
        self.folder_row.add_suffix(open_button)
        self.folder_row.add_suffix(choose)
        folder.add(self.folder_row)
        page.add(folder)

        # ---- playback -----------------------------------------------------
        playback = Adw.PreferencesGroup(title="Playback")
        hear = Adw.SwitchRow(title="Hear Sounds Yourself",
                             subtitle="Also play sounds on your speakers or headphones",
                             active=s.get("hear_sounds"))
        hear.connect("notify::active", lambda r, _p: s.set("hear_sounds", r.get_active()))
        playback.add(hear)

        mine = Adw.ActionRow(title="Your Volume")
        mine.add_suffix(volume_scale(s.get("monitor_volume"), 1.5, lambda v: s.set("monitor_volume", v)))
        hear.bind_property("active", mine, "sensitive", 2)  # SYNC_CREATE
        playback.add(mine)

        mic = Adw.ActionRow(title="Microphone Volume", subtitle="How loud others hear the sounds")
        mic.add_suffix(volume_scale(s.get("mic_volume"), 1.5, lambda v: s.set("mic_volume", v)))
        playback.add(mic)

        overlap = Adw.SwitchRow(title="Play Sounds Together",
                                subtitle="When off, starting a sound stops the others",
                                active=s.get("overlap"))
        overlap.connect("notify::active", lambda r, _p: s.set("overlap", r.get_active()))
        playback.add(overlap)
        page.add(playback)

        # ---- shortcuts ----------------------------------------------------
        # ---- voice --------------------------------------------------------
        voice = Adw.PreferencesGroup(
            title="Voice",
            description="Your microphone goes through Soundboard so voice modes can change it. "
                        "It is only opened while an app records the Soundboard Microphone, or while "
                        "you test your voice.")
        self.input_row = Adw.ComboRow(title="Microphone")
        self.input_row.connect("notify::selected", self._on_input_selected)
        voice.add(self.input_row)
        self._fill_inputs()

        voice_volume = Adw.ActionRow(title="Voice Volume", subtitle="How loud others hear you")
        voice_volume.add_suffix(volume_scale(s.get("voice_volume"), 2.0,
                                             lambda v: s.set("voice_volume", v), mark=True))
        voice.add(voice_volume)

        if app.voice.noise_available:
            strength = Adw.SpinRow.new_with_range(0, 95, 5)
            strength.set_title("Noise Reduction Strength")
            strength.set_subtitle("Higher also mutes quiet speech. 50 suits most rooms")
            strength.set_value(s.get("noise_threshold"))
            strength.connect("notify::value", lambda r, _p: s.set("noise_threshold", int(r.get_value())))
            voice.add(strength)

        osd = Adw.SwitchRow(title="Show Voice Mode Popup",
                            subtitle="A small popup when the voice mode or noise reduction changes",
                            active=s.get("voice_osd"))
        osd.connect("notify::active", lambda r, _p: s.set("voice_osd", r.get_active()))
        voice.add(osd)
        page.add(voice)

        shortcuts = Adw.PreferencesGroup(
            title="Shortcuts",
            description="Set a sound’s or voice mode’s shortcut from its menu. Shortcuts work everywhere while "
                        "Soundboard is open or in the background, and are listed in "
                        "Settings ▸ Keyboard ▸ Custom Shortcuts.")
        if not app.keybindings.available:
            shortcuts.set_description("GNOME’s keyboard settings were not found, so shortcuts are unavailable.")

        self.shortcut_rows = []
        for key, title, subtitle in (
            ("stop_shortcut", "Stop All Sounds", None),
            ("voice_next_shortcut", "Next Voice Mode", "For example Super+Alt+Right"),
            ("voice_prev_shortcut", "Previous Voice Mode", "For example Super+Alt+Left"),
            ("noise_shortcut", "Toggle Noise Reduction", None),
        ):
            row = ShortcutRow(app, title, subtitle, title, lambda k=key: s.get(k),
                              lambda accel, k=key: self._set_shortcut(k, accel))
            self.shortcut_rows.append(row)
            shortcuts.add(row)
        page.add(shortcuts)

        # ---- background ---------------------------------------------------
        background = Adw.PreferencesGroup(title="Background")
        run = Adw.SwitchRow(title="Run in Background",
                            subtitle="Keep Soundboard running after closing the window",
                            active=s.get("background"))
        run.connect("notify::active", lambda r, _p: s.set("background", r.get_active()))
        background.add(run)
        login = Adw.SwitchRow(title="Start at Login", subtitle="Start hidden, ready for shortcuts",
                              active=s.get("autostart"))
        login.connect("notify::active", lambda r, _p: s.set("autostart", r.get_active()))
        background.add(login)
        tray_modes = ("always", "active")
        tray = Adw.ComboRow(title="Top Bar Icon",
                            model=Gtk.StringList.new(["While Running", "Only While in Use"]),
                            subtitle="In use: a sound is playing or your voice is live",
                            selected=tray_modes.index(s.get("tray")) if s.get("tray") in tray_modes else 0)
        tray.connect("notify::selected", lambda r, _p: s.set("tray", tray_modes[r.get_selected()]))
        background.add(tray)
        page.add(background)

        # ---- voice chat ---------------------------------------------------
        page.add(Adw.PreferencesGroup(
            title="Voice Chat",
            description="In Vesktop, open Settings ▸ Voice &amp; Video and choose "
                        "<b>Soundboard Microphone</b> as the input device. It carries your voice, "
                        "with the voice mode applied, mixed with the sounds.\n\n"
                        "There, set Noise Suppression to <b>None</b> and turn off "
                        "<b>Echo Cancellation</b> and <b>Automatic Gain Control</b>, or Vesktop "
                        "filters out the sounds and the effects. Use Soundboard’s Noise Reduction "
                        "instead."))

        self.add(page)
        self._handlers = [(s, s.connect("changed", self._on_setting)),
                          (app.voice.graph, app.voice.graph.connect("changed", lambda *_: self._fill_inputs()))]
        self.connect("closed", lambda *_: [obj.disconnect(h) for obj, h in self._handlers])

    def _set_shortcut(self, key, accel):
        if previous := self.app.set_setting_shortcut(key, accel):
            self.add_toast(Adw.Toast(title=GLib.markup_escape_text(f"Shortcut moved from “{previous}”")))

    def _fill_inputs(self):
        graph = self.app.voice.graph
        self._inputs = [""] + [name for name, _ in graph.inputs]
        default = dict(graph.inputs).get(graph.default_input)
        labels = [f"Default ({default})" if default else "Default"] + [d for _, d in graph.inputs]
        wanted = self.app.settings.get("voice_input")
        if wanted and wanted not in self._inputs:  # unplugged: keep showing it
            self._inputs.append(wanted)
            labels.append(f"{wanted} (not connected)")
        self._filling = True
        self.input_row.set_model(Gtk.StringList.new(labels))
        self.input_row.set_selected(self._inputs.index(wanted))
        self._filling = False

    def _on_input_selected(self, row, _pspec):
        if getattr(self, "_filling", False):
            return
        index = row.get_selected()
        if 0 <= index < len(self._inputs):
            self.app.settings.set("voice_input", self._inputs[index])

    def _on_setting(self, _s, key):
        if key == "library":
            self.folder_row.set_title(short_path(self.app.settings.library_path))
        elif key in SHORTCUT_KEYS:
            for row in self.shortcut_rows:
                row.refresh()

    def _choose_folder(self, *_):
        dialog = Gtk.FileDialog(title="Choose Sound Folder",
                                initial_folder=Gio.File.new_for_path(self.app.settings.library_path))

        def done(d, result):
            try:
                folder = d.select_folder_finish(result)
            except GLib.Error:
                return
            if folder and folder.get_path():
                self.app.settings.set("library", folder.get_path())

        dialog.select_folder(self.get_root(), None, done)
