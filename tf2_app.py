from __future__ import annotations

import json
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime
from pathlib import Path

import keyring

import tf2_core_v1 as core

APP_TITLE = "TF2 Craft Tracker"
SERVICE_NAME = "TF2CraftTracker"
BASE_DIR = Path(__file__).resolve().parent
CATALOG_PATH = BASE_DIR / "tf2_craft_catalog.json"
OUTPUT_DIR = BASE_DIR / "output"
CONFIG_PATH = BASE_DIR / "tf2_user_config.json"
CACHE_PATH = OUTPUT_DIR / "tf2_last_successful_sync.json"


def read_config():
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            return {"steam_id64": str(data.get("steam_id64", ""))}
        except (OSError, ValueError, TypeError):
            pass
    return {"steam_id64": ""}


def save_config(steam_id64: str):
    CONFIG_PATH.write_text(
        json.dumps({"steam_id64": steam_id64}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def get_api_key():
    return keyring.get_password(SERVICE_NAME, "steam_api_key") or ""


def set_api_key(value: str):
    keyring.set_password(SERVICE_NAME, "steam_api_key", value)


def valid_steam_id(value: str) -> bool:
    if len(value) != 17 or not value.isascii() or not value.isdecimal():
        return False
    account_id = int(value) - 76561197960265728
    return 0 < account_id <= 0xFFFFFFFF


class CredentialsDialog(tk.Toplevel):
    def __init__(self, master, steam_id64="", api_key=""):
        super().__init__(master)
        self.title("Steam Credentials")
        self.resizable(False, False)
        self.result = None
        self.transient(master)
        self.grab_set()

        frame = ttk.Frame(self, padding=18)
        frame.grid(sticky="nsew")
        frame.columnconfigure(0, weight=1)

        ttk.Label(frame, text="Steam Web API Key").grid(row=0, column=0, sticky="w")
        self.api_var = tk.StringVar(value=api_key)
        self.api_entry = ttk.Entry(frame, textvariable=self.api_var, width=52, show="•")
        self.api_entry.grid(row=1, column=0, sticky="ew", pady=(4, 12))

        ttk.Label(frame, text="SteamID64 (17 digits)").grid(row=2, column=0, sticky="w")
        self.id_var = tk.StringVar(value=steam_id64)
        self.id_entry = ttk.Entry(frame, textvariable=self.id_var, width=52)
        self.id_entry.grid(row=3, column=0, sticky="ew", pady=(4, 8))

        # Explicit clipboard bindings and a context menu make paste reliable
        # even on compact keyboards without an Insert key.
        self._clipboard_menu = tk.Menu(self, tearoff=0)
        self._clipboard_menu.add_command(label="Cut", command=lambda: self._clipboard_action("cut"))
        self._clipboard_menu.add_command(label="Copy", command=lambda: self._clipboard_action("copy"))
        self._clipboard_menu.add_command(label="Paste", command=lambda: self._clipboard_action("paste"))
        self._clipboard_menu.add_separator()
        self._clipboard_menu.add_command(label="Select All", command=self._select_all)

        for entry in (self.api_entry, self.id_entry):
            entry.bind("<Control-v>", self._paste)
            entry.bind("<Control-V>", self._paste)
            entry.bind("<Shift-Insert>", self._paste)
            entry.bind("<<Paste>>", self._paste)
            entry.bind("<Control-c>", self._copy)
            entry.bind("<Control-C>", self._copy)
            entry.bind("<<Copy>>", self._copy)
            entry.bind("<Control-x>", self._cut)
            entry.bind("<Control-X>", self._cut)
            entry.bind("<<Cut>>", self._cut)
            entry.bind("<Control-a>", self._select_all_event)
            entry.bind("<Control-A>", self._select_all_event)
            entry.bind("<Button-3>", self._show_clipboard_menu)
            entry.bind("<Button-2>", self._show_clipboard_menu)
        ttk.Label(
            frame,
            text="The API key is stored in Windows Credential Manager. SteamID64 is stored locally in the application settings.",
            wraplength=390,
        ).grid(row=4, column=0, sticky="w", pady=(0, 14))

        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, sticky="e")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(buttons, text="Save", command=self.save).pack(side="right")

        self.bind("<Return>", lambda _event: self.save())
        self.bind("<Escape>", lambda _event: self.destroy())
        self.api_entry.focus_set()
        self.update_idletasks()
        self.geometry(f"+{master.winfo_rootx()+60}+{master.winfo_rooty()+60}")

    def _paste(self, _event=None):
        try:
            text = self.clipboard_get()
        except tk.TclError:
            self.bell()
            return "break"
        widget = self.focus_get()
        if isinstance(widget, ttk.Entry):
            try:
                start = widget.index(tk.SEL_FIRST)
                end = widget.index(tk.SEL_LAST)
                widget.delete(start, end)
            except tk.TclError:
                pass
            widget.insert(tk.INSERT, text)
        return "break"

    def _copy(self, _event=None):
        widget = self.focus_get()
        if isinstance(widget, ttk.Entry):
            try:
                selected = widget.selection_get()
                self.clipboard_clear()
                self.clipboard_append(selected)
            except tk.TclError:
                pass
        return "break"

    def _cut(self, _event=None):
        self._copy()
        widget = self.focus_get()
        if isinstance(widget, ttk.Entry):
            try:
                widget.delete(tk.SEL_FIRST, tk.SEL_LAST)
            except tk.TclError:
                pass
        return "break"

    def _clipboard_action(self, action):
        if action == "paste":
            self._paste()
        elif action == "copy":
            self._copy()
        elif action == "cut":
            self._cut()

    def _select_all(self):
        widget = self.focus_get()
        if isinstance(widget, ttk.Entry):
            widget.selection_range(0, tk.END)
            widget.icursor(tk.END)

    def _select_all_event(self, _event=None):
        self._select_all()
        return "break"

    def _show_clipboard_menu(self, event):
        try:
            event.widget.focus_set()
            self._clipboard_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._clipboard_menu.grab_release()
        return "break"

    def save(self):
        api_key = self.api_var.get().strip()
        steam_id64 = self.id_var.get().strip()
        if not api_key:
            messagebox.showerror("Missing information", "Enter your Steam Web API key.", parent=self)
            return
        if not valid_steam_id(steam_id64):
            messagebox.showerror(
                "Invalid SteamID64",
                "SteamID64 must contain exactly 17 digits and belong to an individual account.",
                parent=self,
            )
            return
        self.result = (api_key, steam_id64)
        self.destroy()


class TrackerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("700x560")
        self.minsize(620, 520)
        self.config_data = read_config()
        self.busy = False
        self.last_payload = None

        self._style()
        self._build_ui()
        self._load_cache()

        if not CATALOG_PATH.is_file():
            messagebox.showerror(
                "Catalog not found",
                f"Place tf2_craft_catalog.json next to the application:\n{CATALOG_PATH}",
            )
            self.after(100, self.destroy)
            return

        # Reflect already-saved credentials immediately; opening the dialog
        # must not be required just to refresh the connection label.
        saved_api_key = get_api_key()
        saved_steam_id64 = self.config_data.get("steam_id64", "")
        if saved_api_key and valid_steam_id(saved_steam_id64):
            self.connection_label.configure(text=f"SteamID64: {saved_steam_id64}")
        else:
            self.after(250, self.open_credentials)

    def _style(self):
        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure("Title.TLabel", font=("Segoe UI", 17, "bold"))
        style.configure("Metric.TLabel", font=("Segoe UI", 20, "bold"))
        style.configure("Muted.TLabel", foreground="#666666")

    def _build_ui(self):
        outer = ttk.Frame(self, padding=18)
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer)
        header.pack(fill="x", pady=(0, 14))
        ttk.Label(header, text=APP_TITLE, style="Title.TLabel").pack(side="left")
        self.connection_label = ttk.Label(header, text="Credentials not configured", style="Muted.TLabel")
        self.connection_label.pack(side="right")

        metrics = ttk.Frame(outer)
        metrics.pack(fill="x")
        self.metric_vars = {
            "total_catalog_names": tk.StringVar(value="—"),
            "owned_unique_names": tk.StringVar(value="—"),
            "duplicate_instances": tk.StringVar(value="—"),
            "collection_progress_percent": tk.StringVar(value="—"),
            "inventory_hat_instances": tk.StringVar(value="—"),
            "crafted_by_me_instances": tk.StringVar(value="—"),
        }
        cards = [
            ("Catalog items", "total_catalog_names"),
            ("Unique items owned", "owned_unique_names"),
            ("Duplicate instances", "duplicate_instances"),
            ("Collection progress", "collection_progress_percent"),
            ("Hat instances in inventory", "inventory_hat_instances"),
            ("Crafted by me", "crafted_by_me_instances"),
        ]
        for index, (label, key) in enumerate(cards):
            card = ttk.LabelFrame(metrics, text=label, padding=12)
            card.grid(row=index // 2, column=index % 2, sticky="nsew", padx=5, pady=5)
            ttk.Label(card, textvariable=self.metric_vars[key], style="Metric.TLabel").pack(anchor="w")
        metrics.columnconfigure(0, weight=1)
        metrics.columnconfigure(1, weight=1)

        self.progress = ttk.Progressbar(outer, mode="determinate", maximum=100)
        self.progress.pack(fill="x", padx=5, pady=(10, 3))
        self.status_var = tk.StringVar(value="Ready. Enter your credentials to get started.")
        ttk.Label(outer, textvariable=self.status_var, wraplength=650).pack(anchor="w", pady=(5, 12))

        buttons = ttk.Frame(outer)
        buttons.pack(fill="x", pady=(4, 8))
        self.refresh_button = ttk.Button(buttons, text="Refresh", command=self.refresh)
        self.refresh_button.pack(side="left")
        self.export_button = ttk.Button(buttons, text="Export to CSV", command=self.export_csv)
        self.export_button.pack(side="left", padx=8)
        ttk.Button(buttons, text="Credentials", command=self.open_credentials).pack(side="left")

        ttk.Separator(outer).pack(fill="x", pady=12)
        self.last_update_var = tk.StringVar(value="Last successful sync: never")
        ttk.Label(outer, textvariable=self.last_update_var, style="Muted.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text="Data includes only hats from your craft catalog. Updates are manual.",
            style="Muted.TLabel",
            wraplength=650,
        ).pack(anchor="w", pady=(8, 0))

    def _set_summary(self, summary):
        for key, variable in self.metric_vars.items():
            value = summary.get(key, "—")
            if key == "collection_progress_percent" and value != "—":
                value = f"{value}%"
            variable.set(str(value))
        try:
            self.progress["value"] = float(summary.get("collection_progress_percent", 0))
        except (TypeError, ValueError):
            self.progress["value"] = 0

    def _load_cache(self):
        if not CACHE_PATH.is_file():
            return
        try:
            payload = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            self.last_payload = payload
            self._set_summary(payload.get("summary", {}))
            updated = payload.get("updated_at", "unknown")
            self.last_update_var.set(f"Last successful sync: {updated}")
            self.status_var.set("Showing the local result from the last successful sync.")
        except (OSError, ValueError):
            self.status_var.set("Could not read the local cache.")

    def open_credentials(self):
        dialog = CredentialsDialog(
            self,
            self.config_data.get("steam_id64", ""),
            get_api_key(),
        )
        self.wait_window(dialog)
        if dialog.result:
            api_key, steam_id64 = dialog.result
            try:
                set_api_key(api_key)
                save_config(steam_id64)
                self.config_data["steam_id64"] = steam_id64
                self.connection_label.configure(text=f"SteamID64: {steam_id64}")
                self.status_var.set("Credentials saved locally.")
            except Exception as exc:
                messagebox.showerror(
                    "Save error",
                    "Could not save the API key to Windows Credential Manager.\n\n"
                    f"{exc}\n\nMake sure the keyring package is installed.",
                    parent=self,
                )

    def refresh(self):
        if self.busy:
            return
        api_key = get_api_key()
        steam_id64 = self.config_data.get("steam_id64", "")
        if not api_key or not valid_steam_id(steam_id64):
            messagebox.showinfo("Credentials required", "Click “Credentials” and enter your API key and SteamID64 first.")
            self.open_credentials()
            return
        self.busy = True
        self.refresh_button.configure(state="disabled")
        self.status_var.set("Syncing with Steam… Do not close the application.")
        threading.Thread(target=self._refresh_worker, args=(api_key, steam_id64), daemon=True).start()

    def _refresh_worker(self, api_key, steam_id64):
        try:
            catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
            account_id = int(steam_id64) - 76561197960265728
            client = core.SteamClient(api_key)
            schema = client.get_schema()
            inventory = client.get_player_items(steam_id64)
            rows, summary = core.process_inventory(schema, inventory, catalog, account_id)
            if not rows:
                raise RuntimeError(
                    "No catalog hats were found in the inventory. The previous successful result has been preserved."
                )
            paths = core.write_outputs(OUTPUT_DIR, rows, summary, steam_id64)
            payload = json.loads((OUTPUT_DIR / "tf2_last_successful_sync.json").read_text(encoding="utf-8"))
            self.after(0, lambda: self._refresh_success(payload, paths[0]))
        except Exception as exc:
            self.after(0, lambda message=str(exc): self._refresh_error(message))

    def _refresh_success(self, payload, csv_path):
        self.busy = False
        self.refresh_button.configure(state="normal")
        self.last_payload = payload
        self._set_summary(payload.get("summary", {}))
        self.last_update_var.set(f"Last successful sync: {payload.get('updated_at', '—')}")
        self.status_var.set(f"Inventory updated successfully. CSV saved to:\n{csv_path}")
        self.connection_label.configure(text=f"SteamID64: {payload.get('steamid64', '')}")

    def _refresh_error(self, message):
        self.busy = False
        self.refresh_button.configure(state="normal")
        stale = "  Showing data from the last successful sync; it may be outdated." if self.last_payload else ""
        self.status_var.set("Update failed: " + message + stale)
        messagebox.showerror("Could not update data", message + stale, parent=self)

    def export_csv(self):
        default_path = OUTPUT_DIR / "tf2_inventory_items.csv"
        if not default_path.is_file():
            messagebox.showinfo("No data", "Run a successful update first.")
            return
        target = filedialog.asksaveasfilename(
            parent=self,
            title="Export inventory to CSV",
            initialfile="tf2_inventory_items.csv",
            defaultextension=".csv",
            filetypes=[("CSV UTF-8", "*.csv"), ("All files", "*.*")],
        )
        if not target:
            return
        try:
            Path(target).write_bytes(default_path.read_bytes())
            self.status_var.set(f"CSV saved to:\n{target}")
        except OSError as exc:
            messagebox.showerror("Export error", str(exc), parent=self)


if __name__ == "__main__":
    app = TrackerApp()
    app.mainloop()
