import os

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango

from . import APP_ID
from .dialogs import ShortcutDialog, SoundDialog, ask_name, short_path
from .voice import available_modes


def _drop_target(callback):
    target = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
    target.connect("drop", lambda _t, value, _x, _y: callback(list(value.get_files())) or True)
    return target


class SoundTile(Gtk.Overlay):
    def __init__(self, window, clip):
        super().__init__(css_classes=["sound-tile-box"])
        self.clip = clip

        self.button = Gtk.Button(css_classes=["card", "sound-tile"])
        tip = "Click to play, click again to stop"
        self.button.set_tooltip_text(tip)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER)
        box.append(Gtk.Label(label=clip.name, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                             lines=2, ellipsize=Pango.EllipsizeMode.END, max_width_chars=14,
                             justify=Gtk.Justification.CENTER, css_classes=["heading"]))
        if clip.shortcut:
            box.append(Adw.ShortcutLabel(accelerator=clip.shortcut, halign=Gtk.Align.CENTER,
                                         css_classes=["tile-shortcut"]))
        self.button.set_child(box)
        self.button.connect("clicked", lambda *_: window.toggle(clip.id))
        self.set_child(self.button)

        self.progress = Gtk.ProgressBar(valign=Gtk.Align.END, visible=False, can_target=False,
                                        css_classes=["tile-progress"])
        self.add_overlay(self.progress)

        menu = Gio.Menu()
        menu.append("Edit…", f"win.edit-sound::{clip.id}")
        menu.append("Set Shortcut…", f"win.shortcut-sound::{clip.id}")
        menu.append("Show in Files", f"win.show-sound::{clip.id}")
        danger = Gio.Menu()
        danger.append("Move to Trash", f"win.trash-sound::{clip.id}")
        menu.append_section(None, danger)
        self.menu_button = Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu,
                                          halign=Gtk.Align.END, valign=Gtk.Align.START,
                                          tooltip_text="More", css_classes=["flat", "circular", "tile-menu"])
        self.add_overlay(self.menu_button)

        right_click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        right_click.connect("pressed", lambda *_: self.menu_button.popup())
        self.button.add_controller(right_click)

        self.set_playing(window.player.is_playing(clip.id))

    def set_playing(self, playing):
        if playing:
            self.button.add_css_class("playing")
        else:
            self.button.remove_css_class("playing")
            self.progress.set_fraction(0)
        self.progress.set_visible(playing)


class FolderSection(Gtk.Box):
    def __init__(self, window, folder, title, clips):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12, css_classes=["folder-section"])
        self.folder = folder
        self.tiles = []

        if title:
            header = Gtk.Box(spacing=6)
            header.append(Gtk.Label(label=title, xalign=0, ellipsize=Pango.EllipsizeMode.END,
                                    css_classes=["title-4"]))
            header.append(Gtk.Label(label=str(len(clips)) if clips else "", css_classes=["dim-label"],
                                    hexpand=True, xalign=0))
            if folder:
                menu = Gio.Menu()
                menu.append("Rename Folder…", f"win.rename-folder::{folder}")
                menu.append("Open in Files", f"win.open-folder::{folder}")
                danger = Gio.Menu()
                danger.append("Move to Trash", f"win.trash-folder::{folder}")
                menu.append_section(None, danger)
                header.append(Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu,
                                             tooltip_text="Folder Menu", css_classes=["flat"]))
            self.append(header)

        if clips:
            self.flow = Gtk.FlowBox(homogeneous=True, selection_mode=Gtk.SelectionMode.NONE,
                                    min_children_per_line=2, max_children_per_line=12,
                                    column_spacing=12, row_spacing=12, valign=Gtk.Align.START,
                                    css_classes=["sound-grid"])
            for clip in clips:
                tile = SoundTile(window, clip)
                self.tiles.append(tile)
                self.flow.append(tile)
                tile.get_parent().set_focusable(False)
            self.append(self.flow)
        else:
            self.append(Gtk.Label(label="Drop sounds here", css_classes=["drop-hint", "dim-label"]))

        self.add_controller(_drop_target(lambda files: window.import_files(files, folder)))

    def filter(self, text):
        visible = 0
        for tile in self.tiles:
            match = not text or text in tile.clip.name.casefold()
            tile.get_parent().set_visible(match)
            visible += match
        self.set_visible(visible > 0 or not text)
        return visible


class VoiceTile(Gtk.Overlay):
    def __init__(self, section, mode, shortcut):
        super().__init__(css_classes=["sound-tile-box"])
        self.mode = mode
        self.button = Gtk.Button(css_classes=["card", "sound-tile", "voice-tile"],
                                 tooltip_text=mode.description)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
        box.append(Gtk.Label(label=mode.emoji, css_classes=["voice-emoji"]))
        box.append(Gtk.Label(label=mode.name, ellipsize=Pango.EllipsizeMode.END, max_width_chars=12,
                             css_classes=["heading"]))
        if shortcut:
            box.append(Adw.ShortcutLabel(accelerator=shortcut, halign=Gtk.Align.CENTER,
                                         css_classes=["tile-shortcut"]))
        self.button.set_child(box)
        self.button.connect("clicked", lambda *_: section.app.voice.set_mode(mode.id))
        self.set_child(self.button)

        menu = Gio.Menu()
        menu.append("Set Shortcut…", f"win.shortcut-voice::{mode.id}")
        self.menu_button = Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu,
                                          halign=Gtk.Align.END, valign=Gtk.Align.START,
                                          tooltip_text="More", css_classes=["flat", "circular", "tile-menu"])
        self.add_overlay(self.menu_button)
        right_click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        right_click.connect("pressed", lambda *_: self.menu_button.popup())
        self.button.add_controller(right_click)

    def set_active(self, active):
        (self.button.add_css_class if active else self.button.remove_css_class)("playing")


class VoiceSection(Gtk.Box):
    """Your microphone: on/off, noise reduction, test, and the voice modes (one at a time)."""

    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.app = app
        self.settings, self.voice = app.settings, app.voice
        self.tiles = {}

        header = Gtk.Box(spacing=8, css_classes=["voice-bar"])
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
        titles.append(Gtk.Label(label="Voice", xalign=0, css_classes=["title-4"]))
        self.status = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label", "caption"])
        titles.append(self.status)
        header.append(titles)

        self.noise = Gtk.ToggleButton(valign=Gtk.Align.CENTER,
                                      tooltip_text="Remove background noise (keyboard, fans, …). "
                                                   "Works together with any voice mode.")
        noise_box = Gtk.Box(spacing=6)
        noise_box.append(Gtk.Image(icon_name="microphone-sensitivity-high-symbolic"))
        noise_box.append(Gtk.Label(label="Noise Reduction"))
        self.noise.set_child(noise_box)
        self.noise.connect("toggled", lambda b: self.settings.set("noise_reduction", b.get_active()))
        header.append(self.noise)

        self.test = Gtk.ToggleButton(label="Test", valign=Gtk.Align.CENTER,
                                     tooltip_text="Hear your voice with the effects (use headphones)")
        self.test.connect("toggled", lambda b: self.voice.set_testing(b.get_active()))
        header.append(self.test)

        self.enabled = Gtk.Switch(valign=Gtk.Align.CENTER,
                                  tooltip_text="Send your microphone into the Soundboard Microphone")
        self.enabled.connect("notify::active", lambda w, _p: self.settings.set("voice_enabled", w.get_active()))
        header.append(self.enabled)
        self.append(header)

        self.flow = Gtk.FlowBox(homogeneous=True, selection_mode=Gtk.SelectionMode.NONE,
                                min_children_per_line=3, max_children_per_line=12,
                                column_spacing=10, row_spacing=10, valign=Gtk.Align.START,
                                css_classes=["sound-grid"])
        self.append(self.flow)
        self.rebuild()

        self._handlers = [
            (self.settings, self.settings.connect("changed", self._on_setting)),
            (self.voice, self.voice.connect("state-changed", lambda *_: self.refresh())),
            (self.voice.graph, self.voice.graph.connect("changed", lambda *_: self.refresh())),
        ]
        self.connect("destroy", self._on_destroy)

    def rebuild(self):
        while child := self.flow.get_first_child():
            self.flow.remove(child)
        shortcuts = self.settings.get("voice_shortcuts")
        self.tiles = {}
        for mode in available_modes():
            tile = VoiceTile(self, mode, shortcuts.get(mode.id))
            self.tiles[mode.id] = tile
            self.flow.append(tile)
            tile.get_parent().set_focusable(False)
        self.refresh()

    def refresh(self):
        s, voice, graph = self.settings, self.voice, self.voice.graph
        enabled = s.get("voice_enabled")
        self.enabled.set_active(enabled)
        self.noise.set_active(s.get("noise_reduction"))
        self.noise.set_visible(voice.noise_available)
        self.test.set_active(voice.testing)
        self.test.set_sensitive(enabled)
        for mode_id, tile in self.tiles.items():
            tile.set_active(mode_id == voice.mode.id)

        if not enabled:
            text = "Off: your microphone isn’t sent, only the sounds"
        elif not graph.ok:
            text = "Can’t talk to PipeWire (is pactl installed?)"
        elif not graph.inputs:
            text = "No microphone found"
        elif not graph.mic_present:
            text = "The Soundboard Microphone is missing: enable the NixOS module and restart PipeWire"
        elif voice.running and graph.listeners:
            n = graph.listeners
            text = f"● Live: {n} app{'s' if n != 1 else ''} hearing you"
            if voice.testing:
                text += ", and you"
        elif voice.running:
            text = "Testing: you hear yourself"
        else:
            text = "Ready: starts when Vesktop uses the Soundboard Microphone"
        self.status.set_label(text)

    def _on_setting(self, _settings, key):
        if key == "voice_shortcuts":
            self.rebuild()
        elif key in ("voice_mode", "voice_enabled", "noise_reduction"):
            self.refresh()

    def _on_destroy(self, *_):
        for obj, handler in self._handlers:
            obj.disconnect(handler)
        self._handlers = []


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Soundboard", default_width=880, default_height=640,
                         icon_name=APP_ID)
        self.app = app
        self.library, self.player, self.settings = app.library, app.player, app.settings
        self.tiles = {}
        self.sections = []
        self._tick_source = 0

        # ---- header -------------------------------------------------------
        header = Adw.HeaderBar()
        self.title_widget = Adw.WindowTitle(title="Soundboard")
        header.set_title_widget(self.title_widget)
        header.pack_start(Gtk.Button(icon_name="list-add-symbolic", tooltip_text="Add Sounds",
                                     action_name="win.add-sounds"))
        header.pack_start(Gtk.Button(icon_name="folder-new-symbolic", tooltip_text="New Folder",
                                     action_name="win.new-folder"))

        menu = Gio.Menu()
        top = Gio.Menu()
        top.append("Open Sound Folder", "win.open-library")
        menu.append_section(None, top)
        bottom = Gio.Menu()
        bottom.append("Preferences", "app.preferences")
        bottom.append("About Soundboard", "app.about")
        bottom.append("Quit", "app.quit")
        menu.append_section(None, bottom)
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu, primary=True,
                                       tooltip_text="Main Menu"))
        self.search_button = Gtk.ToggleButton(icon_name="system-search-symbolic", tooltip_text="Search")
        header.pack_end(self.search_button)
        self.hear_button = Gtk.ToggleButton(icon_name="audio-headphones-symbolic",
                                            tooltip_text="Hear Sounds Yourself",
                                            active=self.settings.get("hear_sounds"))
        self.hear_button.connect("toggled", lambda b: self.settings.set("hear_sounds", b.get_active()))
        header.pack_end(self.hear_button)
        self.stop_button = Gtk.Button(icon_name="media-playback-stop-symbolic",
                                      tooltip_text="Stop All Sounds", sensitive=False)
        self.stop_button.connect("clicked", lambda *_: self.player.stop_all())
        header.pack_end(self.stop_button)

        # ---- search -------------------------------------------------------
        self.search_entry = Gtk.SearchEntry(placeholder_text="Search sounds", hexpand=True)
        self.search_entry.connect("search-changed", lambda *_: self._apply_filter())
        self.search_bar = Gtk.SearchBar(child=Adw.Clamp(maximum_size=420, child=self.search_entry))
        self.search_bar.connect_entry(self.search_entry)
        self.search_bar.set_key_capture_widget(self)
        self.search_button.bind_property("active", self.search_bar, "search-mode-enabled",
                                         GObject.BindingFlags.BIDIRECTIONAL)

        # ---- content ------------------------------------------------------
        # the voice panel on top, then the sounds (or the empty / no-results page)
        self.voice_section = VoiceSection(app)
        self.sections_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=30)

        add_button = Gtk.Button(label="Add Sounds…", halign=Gtk.Align.CENTER,
                                action_name="win.add-sounds", css_classes=["pill", "suggested-action"])
        self.empty_page = Adw.StatusPage(
            icon_name=APP_ID + "-symbolic", title="No Sounds", child=add_button, css_classes=["compact"],
            description="Drop audio files here to add them.\n"
                        "In Vesktop, pick “Soundboard Microphone” as your input device.")
        self.no_results = Adw.StatusPage(icon_name="edit-find-symbolic", title="No Results Found",
                                         description="Try a different search", css_classes=["compact"])

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vhomogeneous=False)
        self.stack.add_named(self.sections_box, "sounds")
        self.stack.add_named(self.empty_page, "empty")
        self.stack.add_named(self.no_results, "no-results")

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=30,
                          margin_top=18, margin_bottom=30, margin_start=18, margin_end=18)
        content.append(self.voice_section)
        content.append(Gtk.Separator())
        content.append(self.stack)
        scrolled = Gtk.ScrolledWindow(child=Adw.Clamp(maximum_size=1100, child=content),
                                      hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        scrolled.add_controller(_drop_target(lambda files: self.import_files(files, "")))

        self.toasts = Adw.ToastOverlay(child=scrolled)
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(header)
        view.add_top_bar(self.search_bar)
        self.set_content(view)

        # ---- actions ------------------------------------------------------
        for name, callback in (("add-sounds", self._add_sounds), ("new-folder", self._new_folder),
                               ("open-library", lambda *_: self._open(self.library.root))):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
        for name, callback in (
            ("edit-sound", lambda cid: SoundDialog(self, cid).present(self)),
            ("shortcut-sound", self._shortcut_sound),
            ("shortcut-voice", self._shortcut_voice),
            ("show-sound", self._show_sound),
            ("trash-sound", self.trash_sound),
            ("rename-folder", self._rename_folder),
            ("open-folder", lambda f: self._open(os.path.join(self.library.root, f))),
            ("trash-folder", self._trash_folder),
        ):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new("s"))
            action.connect("activate", lambda _a, param, cb=callback: cb(param.get_string()))
            self.add_action(action)

        self._handlers = [
            (self.library, self.library.connect("changed", lambda *_: self.rebuild())),
            (self.player, self.player.connect("started", self._on_started)),
            (self.player, self.player.connect("stopped", self._on_stopped)),
            (self.player, self.player.connect("error", self._on_error)),
            (app.voice, app.voice.connect("error", self._on_voice_error)),
            (self.settings, self.settings.connect("changed", self._on_setting)),
        ]
        self.connect("destroy", self._on_destroy)
        self.set_hide_on_close(self.settings.get("background"))
        self.rebuild()

    # ---- building -------------------------------------------------------
    def rebuild(self):
        self.title_widget.set_subtitle(short_path(self.library.root))
        while child := self.sections_box.get_first_child():
            self.sections_box.remove(child)
        self.tiles, self.sections = {}, []

        folders = self.library.folders
        root_clips = self.library.clips_in("")
        if root_clips:
            self._add_section("", "Sounds" if folders else None, root_clips)
        for folder in folders:
            self._add_section(folder, folder, self.library.clips_in(folder))
        self._apply_filter()
        self._update_playing()

    def _add_section(self, folder, title, clips):
        section = FolderSection(self, folder, title, clips)
        for tile in section.tiles:
            self.tiles[tile.clip.id] = tile
        self.sections.append(section)
        self.sections_box.append(section)

    def _apply_filter(self):
        if not self.sections:
            self.stack.set_visible_child_name("empty")
            return
        text = self.search_entry.get_text().strip().casefold()
        found = sum(section.filter(text) for section in self.sections)
        self.stack.set_visible_child_name("no-results" if text and not found else "sounds")

    # ---- playing --------------------------------------------------------
    def toggle(self, clip_id):
        if self.player.is_playing(clip_id):
            self.player.stop(clip_id)
        else:
            self.play(clip_id)

    def play(self, clip_id):
        clip = self.library.get(clip_id)
        if clip:
            self.player.play(clip)

    def _on_started(self, _player, clip_id):
        if tile := self.tiles.get(clip_id):
            tile.set_playing(True)
        self._update_playing()

    def _on_stopped(self, _player, clip_id):
        if tile := self.tiles.get(clip_id):
            tile.set_playing(False)
        self._update_playing()

    def _on_error(self, _player, clip_id, message):
        clip = self.library.get(clip_id)
        name = f"“{clip.name}”" if clip else "the sound"
        if "entity" in message.lower() or "connect" in message.lower():
            self.toast(f"Couldn’t play {name}: the Soundboard Microphone is missing")
        else:
            self.toast(f"Couldn’t play {name}: {message}")

    def _update_playing(self):
        self.stop_button.set_sensitive(self.player.playing)
        if self.player.playing and not self._tick_source:
            self._tick_source = GLib.timeout_add(100, self._tick)

    def _tick(self):
        for clip_id, tile in self.tiles.items():
            if self.player.is_playing(clip_id):
                tile.progress.set_fraction(self.player.progress(clip_id))
        if self.player.playing:
            return GLib.SOURCE_CONTINUE
        self._tick_source = 0
        return GLib.SOURCE_REMOVE

    # ---- files ----------------------------------------------------------
    def import_files(self, files, folder):
        try:
            added, skipped = self.library.import_files(files, folder)
        except OSError as e:
            self.toast(f"Couldn’t add the files: {e.strerror}")
            return
        where = f" to “{folder}”" if folder else ""
        parts = []
        if added:
            parts.append(f"Added {added} sound{'s' if added != 1 else ''}{where}")
        if skipped:
            parts.append(f"skipped {skipped} file{'s' if skipped != 1 else ''} that {'are' if skipped != 1 else 'is'} not audio")
        if parts:
            text = ", ".join(parts)
            self.toast(text[0].upper() + text[1:])

    def _add_sounds(self, *_):
        audio = Gtk.FileFilter(name="Audio Files")
        audio.add_mime_type("audio/*")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(audio)
        dialog = Gtk.FileDialog(title="Add Sounds", filters=filters, default_filter=audio)

        def done(d, result):
            try:
                files = d.open_multiple_finish(result)
            except GLib.Error:
                return
            self.import_files([files.get_item(i) for i in range(files.get_n_items())], "")

        dialog.open_multiple(self, None, done)

    def _new_folder(self, *_):
        def create(name):
            try:
                self.library.create_folder(name)
            except OSError as e:
                self.toast(f"Couldn’t create the folder: {e.strerror}")

        ask_name(self, "New Folder", "Create", "", create)

    def _rename_folder(self, folder):
        def rename(name):
            try:
                self.library.rename_folder(folder, name)
            except OSError as e:
                self.toast(f"Couldn’t rename the folder: {e.strerror}")

        ask_name(self, "Rename Folder", "Rename", folder, rename)

    def _trash_folder(self, folder):
        count = len(self.library.clips_in(folder))
        dialog = Adw.AlertDialog(
            heading=f"Move “{folder}” to Trash?",
            body=f"The folder and its {count} sound{'s' if count != 1 else ''} will be moved to the trash."
            if count else "The empty folder will be moved to the trash.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("trash", "Move to Trash")
        dialog.set_response_appearance("trash", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")

        def respond(_d, response):
            if response != "trash":
                return
            try:
                self.library.trash_folder(folder)
            except GLib.Error as e:
                self.toast(f"Couldn’t move the folder to the trash: {e.message}")

        dialog.connect("response", respond)
        dialog.present(self)

    def trash_sound(self, clip_id):
        clip = self.library.get(clip_id)
        if not clip:
            return
        self.player.stop(clip_id)
        try:
            self.library.trash(clip_id)
            self.toast(f"“{clip.name}” moved to the trash")
        except GLib.Error as e:
            self.toast(f"Couldn’t move “{clip.name}” to the trash: {e.message}")

    def _shortcut_sound(self, clip_id):
        clip = self.library.get(clip_id)
        if not clip:
            return

        def done(accel):
            if previous := self.app.set_sound_shortcut(clip_id, accel):
                self.toast(f"Shortcut moved from “{previous}”")

        ShortcutDialog(self.app, clip.name, done).present(self)

    def _shortcut_voice(self, mode_id):
        tile = self.voice_section.tiles.get(mode_id)
        if not tile:
            return

        def done(accel):
            if previous := self.app.set_voice_shortcut(mode_id, accel):
                self.toast(f"Shortcut moved from “{previous}”")

        ShortcutDialog(self.app, f"{tile.mode.name} Voice", done).present(self)

    def _on_voice_error(self, _voice, message):
        self.toast(f"Microphone problem: {message}")

    def _show_sound(self, clip_id):
        clip = self.library.get(clip_id)
        if clip:
            Gtk.FileLauncher(file=Gio.File.new_for_path(clip.path)).open_containing_folder(self, None, None, None)

    def _open(self, path):
        Gtk.FileLauncher(file=Gio.File.new_for_path(path)).launch(self, None, None, None)

    # ---- misc -----------------------------------------------------------
    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=4))

    def _on_setting(self, _settings, key):
        if key == "hear_sounds":
            self.hear_button.set_active(self.settings.get(key))
        elif key == "background":
            self.set_hide_on_close(self.settings.get(key))

    def _on_destroy(self, *_):
        for obj, handler in self._handlers:
            obj.disconnect(handler)
        self._handlers = []
        if self._tick_source:
            GLib.source_remove(self._tick_source)
            self._tick_source = 0
