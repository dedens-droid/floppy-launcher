import threading
import time
import subprocess
import json
import re
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog

import pystray
from PIL import Image, ImageDraw, ImageTk


# =========================
# SETTINGS
# =========================

APP_NAME = "FloppyLauncher"

APP_DATA_DIR = Path.home() / "AppData" / "Roaming" / APP_NAME

SPLASH_DIR = APP_DATA_DIR / "splashes"
GAMES_FILE = APP_DATA_DIR / "games.json"
GENERATED_DIR = APP_DATA_DIR / "generated_floppy_files"
SETTINGS_FILE = APP_DATA_DIR / "settings.json"

FLOPPY_FILE_NAME = "floppy_game.txt"

DEFAULT_SETTINGS = {
    "possible_floppy_drives": [
        "A:/",
        "B:/"
    ],
    "check_interval_seconds": 1,
    "splash_duration_ms": 6000,
    "launch_delay_seconds": 0.5,
    "unknown_disk_splash_duration_ms": 3000
}

DEFAULT_GAMES = {
    "steam_main": {
        "title": "Steam",
        "command": "steam://open/main"
    }
}


# =========================
# GLOBAL STATE
# =========================

already_launched = False
last_seen_game_id = None
running = True
tray_icon = None
suppress_launch_until_removed = False
blank_prompt_shown = False


# =========================
# BASIC HELPERS
# =========================

def create_tray_icon_image():
    image = Image.new("RGB", (64, 64), "black")
    draw = ImageDraw.Draw(image)

    draw.rectangle((8, 8, 56, 56), outline="white", width=3)
    draw.rectangle((16, 12, 44, 26), outline="white", width=2)
    draw.rectangle((20, 40, 44, 52), outline="white", width=2)

    return image


def parse_floppy_file(text):
    lines = {}

    for line in text.splitlines():
        line = line.strip()

        if not line:
            continue

        if line.startswith("#"):
            continue

        if "=" in line:
            key, value = line.split("=", 1)
            lines[key.strip()] = value.strip()

    return lines


def ensure_app_files():
    APP_DATA_DIR.mkdir(exist_ok=True)
    SPLASH_DIR.mkdir(exist_ok=True)
    GENERATED_DIR.mkdir(exist_ok=True)

    if not GAMES_FILE.exists():
        save_games(DEFAULT_GAMES)

    if not SETTINGS_FILE.exists():
        save_settings(DEFAULT_SETTINGS)


def load_games():
    ensure_app_files()

    try:
        with open(GAMES_FILE, "r", encoding="utf-8") as f:
            games = json.load(f)

        if "steam_main" not in games:
            games["steam_main"] = DEFAULT_GAMES["steam_main"]
            save_games(games)

        return games

    except Exception:
        save_games(DEFAULT_GAMES)
        return DEFAULT_GAMES.copy()


def save_games(games):
    APP_DATA_DIR.mkdir(exist_ok=True)

    with open(GAMES_FILE, "w", encoding="utf-8") as f:
        json.dump(games, f, indent=4, ensure_ascii=False)

def save_settings(settings):
    APP_DATA_DIR.mkdir(exist_ok=True)

    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=4, ensure_ascii=False)


def load_settings():
    ensure_app_files()

    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            settings = json.load(f)

        changed = False

        for key, value in DEFAULT_SETTINGS.items():
            if key not in settings:
                settings[key] = value
                changed = True

        if changed:
            save_settings(settings)

        return settings

    except Exception:
        save_settings(DEFAULT_SETTINGS)
        return DEFAULT_SETTINGS.copy()

def make_game_key(name):
    """
    Converts a game name into a safe internal key.
    Example:
        The Outer Worlds 2 -> TheOuterWorlds2
    """
    cleaned = re.sub(r"[^A-Za-z0-9]+", " ", name).strip()
    parts = cleaned.split()

    if not parts:
        return "unknown_game"

    return "".join(parts)

def write_floppy_game_file(game_key, title, splash_name=None):
    """
    Writes the chosen game's floppy_game.txt.

    During registration, launching is suppressed until the floppy is removed.
    """
    global suppress_launch_until_removed
    global already_launched
    global last_seen_game_id

    content = f"game={game_key}\ntitle={title}\n"

    if splash_name:
        content += f"splash={splash_name}\n"

    GENERATED_DIR.mkdir(exist_ok=True)

    backup_path = GENERATED_DIR / f"{game_key}_floppy_game.txt"
    backup_path.write_text(content, encoding="utf-8")

    floppy_root = find_floppy_root()

    if floppy_root is not None:
        floppy_file = floppy_root / FLOPPY_FILE_NAME
        floppy_file.write_text(content, encoding="utf-8")

        suppress_launch_until_removed = True
        already_launched = True
        last_seen_game_id = game_key

        set_tooltip(
            "Floppy Launcher: game registered; remove and reinsert disk to launch"
        )

        return (
            "Wrote to floppy and saved backup:\n"
            f"{backup_path}\n\n"
            f"Floppy path:\n{floppy_file}\n\n"
            "Remove and reinsert the floppy when you want to launch the game."
        )

    return f"No floppy detected. Saved backup only:\n{backup_path}"


def launch_command(command):
    """
    Launches Steam URLs, direct executable paths, files, or folders.

    Handles paths with accidental surrounding quotes.
    Also sets the working directory for .exe files, which older games often need.
    """
    command = command.strip()

    # Remove accidental surrounding quotes:
    # "C:\Games\Game.exe" -> C:\Games\Game.exe
    if len(command) >= 2 and command[0] == '"' and command[-1] == '"':
        command = command[1:-1]

    if command.startswith("steam://"):
        subprocess.Popen(["explorer", command])
        return

    command_path = Path(command)

    if command_path.exists():
        if command_path.is_file() and command_path.suffix.lower() == ".exe":
            subprocess.Popen(
                [str(command_path)],
                cwd=str(command_path.parent)
            )
            return

        subprocess.Popen(["explorer", str(command_path)])
        return

    # Fallback: let Windows try to interpret it.
    subprocess.Popen(command, shell=True)


def set_tooltip(text):
    global tray_icon

    if tray_icon is not None:
        tray_icon.title = text

def find_floppy_file():
    """
    Looks for floppy_game.txt on likely removable/floppy drive letters.
    Returns a Path if found, otherwise None.
    """
    settings = load_settings()

    for drive in settings["possible_floppy_drives"]:
        candidate = Path(drive) / FLOPPY_FILE_NAME

        try:
            if candidate.exists():
                return candidate
        except Exception:
            pass

    return None


def find_floppy_root():
    """
    Looks for an available floppy/removable drive root.
    Used when writing a new floppy_game.txt during registration.
    """
    settings = load_settings()

    for drive in settings["possible_floppy_drives"]:
        root = Path(drive)

        try:
            if root.exists():
                return root
        except Exception:
            pass

    return None

def find_floppy_root_with_no_game_file():
    """
    Looks for an inserted floppy/removable drive that does NOT contain floppy_game.txt.
    Used to detect blank/unregistered disks.
    """
    settings = load_settings()

    for drive in settings["possible_floppy_drives"]:
        root = Path(drive)

        try:
            if root.exists():
                candidate = root / FLOPPY_FILE_NAME

                if not candidate.exists():
                    return root

        except Exception:
            pass

    return None

def save_floppy_drive_setting(drive):
    """
    Saves the selected floppy drive to settings.json.
    Example drive: "A:/"
    """
    settings = load_settings()
    settings["possible_floppy_drives"] = [drive]
    save_settings(settings)

def choose_and_copy_splash(game_key):
    """
    Lets the user pick an image file.
    Copies it into the app's splash folder and returns the saved filename.
    """
    file_path = filedialog.askopenfilename(
        title="Choose splash image",
        filetypes=[
            ("Image files", "*.png;*.jpg;*.jpeg;*.bmp;*.gif"),
            ("All files", "*.*")
        ]
    )

    if not file_path:
        return None

    source = Path(file_path)

    if not source.exists():
        return None

    extension = source.suffix.lower()

    if extension not in [".png", ".jpg", ".jpeg", ".bmp", ".gif"]:
        messagebox.showwarning(
            "Floppy Launcher",
            "Unsupported image type. Please choose PNG, JPG, BMP, or GIF."
        )
        return None

    SPLASH_DIR.mkdir(exist_ok=True)

    splash_name = f"{game_key}{extension}"
    destination = SPLASH_DIR / splash_name

    try:
        destination.write_bytes(source.read_bytes())
        return splash_name

    except Exception as e:
        messagebox.showerror(
            "Floppy Launcher",
            f"Could not copy splash image:\n{e}"
        )
        return None
    
# =========================
# SPLASH WINDOW
# =========================

def show_splash(title="Launching game", splash_name=None, duration_ms=5000):
    def splash_thread():
        root = tk.Tk()
        root.overrideredirect(True)
        root.attributes("-topmost", True)

        window_width = 640
        window_height = 360

        screen_width = root.winfo_screenwidth()
        screen_height = root.winfo_screenheight()

        x = int((screen_width / 2) - (window_width / 2))
        y = int((screen_height / 2) - (window_height / 2))

        root.geometry(f"{window_width}x{window_height}+{x}+{y}")

        frame = tk.Frame(root, bg="black")
        frame.pack(fill="both", expand=True)

        splash_path = None

        if splash_name:
            candidate = SPLASH_DIR / splash_name
            if candidate.exists():
                splash_path = candidate

        if splash_path:
            try:
                image = Image.open(splash_path)
                image.thumbnail((window_width, window_height))

                photo = ImageTk.PhotoImage(image)

                label = tk.Label(frame, image=photo, bg="black")
                label.image = photo
                label.pack(expand=True)

            except Exception:
                label = tk.Label(
                    frame,
                    text=title,
                    fg="white",
                    bg="black",
                    font=("Consolas", 24),
                )
                label.pack(expand=True)
        else:
            label = tk.Label(
                frame,
                text=title,
                fg="white",
                bg="black",
                font=("Consolas", 24),
            )
            label.pack(expand=True)

        root.after(duration_ms, root.destroy)
        root.mainloop()

    threading.Thread(target=splash_thread, daemon=True).start()


# =========================
# STEAM SCANNING
# =========================

def parse_steam_manifest(manifest_path):
    try:
        text = manifest_path.read_text(encoding="utf-8", errors="ignore")

        appid_match = re.search(r'"appid"\s+"([^"]+)"', text)
        name_match = re.search(r'"name"\s+"([^"]+)"', text)

        if not appid_match or not name_match:
            return None

        return {
            "appid": appid_match.group(1),
            "name": name_match.group(1),
        }

    except Exception:
        return None


def find_steam_libraries():
    possible_steam_roots = [
        Path(r"C:\Program Files (x86)\Steam"),
        Path(r"C:\Program Files\Steam"),
    ]

    libraries = []

    for steam_root in possible_steam_roots:
        steamapps = steam_root / "steamapps"

        if steamapps.exists():
            libraries.append(steam_root)

            library_file = steamapps / "libraryfolders.vdf"

            if library_file.exists():
                try:
                    text = library_file.read_text(encoding="utf-8", errors="ignore")
                    paths = re.findall(r'"path"\s+"([^"]+)"', text)

                    for raw_path in paths:
                        fixed_path = raw_path.replace("\\\\", "\\")
                        path = Path(fixed_path)

                        if path.exists() and path not in libraries:
                            libraries.append(path)

                except Exception:
                    pass

    return libraries


def scan_installed_steam_games():
    games = []

    for library in find_steam_libraries():
        steamapps = library / "steamapps"

        if not steamapps.exists():
            continue

        for manifest in steamapps.glob("appmanifest_*.acf"):
            data = parse_steam_manifest(manifest)

            if data:
                games.append(data)

    games.sort(key=lambda g: g["name"].lower())
    return games


def register_steam_game_window():
    steam_games = scan_installed_steam_games()

    if not steam_games:
        messagebox.showerror(
            "Floppy Launcher",
            "No installed Steam games found."
        )
        return

    root = tk.Tk()
    root.title("Register Steam Game")
    root.geometry("520x420")
    root.attributes("-topmost", True)

    label = tk.Label(
        root,
        text="Choose a Steam game to register to the floppy:",
        font=("Segoe UI", 11)
    )
    label.pack(pady=10)

    listbox = tk.Listbox(root, width=70, height=18)
    listbox.pack(padx=10, pady=5, fill="both", expand=True)

    for game in steam_games:
        listbox.insert(tk.END, f'{game["name"]}  [{game["appid"]}]')

    def on_register():
        selection = listbox.curselection()

        if not selection:
            messagebox.showwarning(
                "Floppy Launcher",
                "Please select a game first."
            )
            return

        chosen = steam_games[selection[0]]

        title = chosen["name"]
        appid = chosen["appid"]
        game_key = make_game_key(title)

        games = load_games()

        splash_name = None

        add_splash = messagebox.askyesno(
            "Floppy Launcher",
            (
                "Would you like to add a splash screen for this game?\n\n"
                "Recommended: PNG or JPG, landscape format, roughly 16:9.\n"
                "Example size: 640x360, 1280x720, or similar.\n\n"
                "You can skip this and add one later by registering the game again."
            )
        )

        if add_splash:
            splash_name = choose_and_copy_splash(game_key)

        games[game_key] = {
            "title": title,
            "command": f"steam://run/{appid}",
            "splash": splash_name
        }

        save_games(games)

        result = write_floppy_game_file(game_key, title, splash_name)

        messagebox.showinfo(
            "Floppy Launcher",
            f"Registered:\n{title}\n\nKey:\n{game_key}\n\n{result}"
        )

        root.destroy()

    button = tk.Button(
        root,
        text="Register selected game",
        command=on_register,
        height=2
    )
    button.pack(pady=10)

    root.mainloop()
    
def choose_floppy_drive_window():
    """
    Lets the user choose which drive letter the floppy drive uses.
    Saves the result to settings.json.
    """
    root = tk.Tk()
    root.title("Choose Floppy Drive")
    root.geometry("420x360")
    root.attributes("-topmost", True)

    label = tk.Label(
        root,
        text=(
            "Choose the drive letter used by your floppy drive.\n\n"
            "If unsure, insert a floppy disk and check File Explorer."
        ),
        font=("Segoe UI", 10),
        justify="center"
    )
    label.pack(pady=12)

    current_settings = load_settings()
    current_drives = current_settings.get("possible_floppy_drives", [])
    current_drive = current_drives[0] if current_drives else "A:/"

    current_label = tk.Label(
        root,
        text=f"Current setting: {current_drive}",
        font=("Segoe UI", 9),
        fg="gray"
    )
    current_label.pack(pady=(0, 8))

    listbox = tk.Listbox(root, width=20, height=10)
    listbox.pack(pady=5)

    drive_options = [f"{letter}:/" for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]

    for drive in drive_options:
        root_path = Path(drive)

        if root_path.exists():
            display = f"{drive}  detected"
        else:
            display = drive

        listbox.insert(tk.END, display)

        if drive == current_drive:
            listbox.selection_set(tk.END)

    manual_label = tk.Label(
        root,
        text="Or type drive manually, e.g. Z:/",
        font=("Segoe UI", 9)
    )
    manual_label.pack(pady=(10, 2))

    manual_entry = tk.Entry(root, width=12)
    manual_entry.insert(0, current_drive)
    manual_entry.pack(pady=2)

    def normalize_drive(raw):
        drive = raw.strip().upper().replace("\\", "/")

        if not drive:
            return None

        if len(drive) == 1 and drive.isalpha():
            drive = f"{drive}:/"

        if len(drive) == 2 and drive[1] == ":":
            drive = f"{drive}/"

        if not drive.endswith("/"):
            drive += "/"

        if len(drive) != 3 or drive[1:] != ":/":
            return None

        return drive

    def on_save_from_list():
        selection = listbox.curselection()

        if not selection:
            messagebox.showwarning(
                "Floppy Launcher",
                "Please select a drive first."
            )
            return

        selected_text = listbox.get(selection[0])
        selected_drive = selected_text.split()[0]

        save_floppy_drive_setting(selected_drive)

        messagebox.showinfo(
            "Floppy Launcher",
            f"Floppy drive set to:\n{selected_drive}\n\nRestart is not required."
        )

        root.destroy()

    def on_save_manual():
        selected_drive = normalize_drive(manual_entry.get())

        if selected_drive is None:
            messagebox.showwarning(
                "Floppy Launcher",
                "Please enter a drive like A:/, B:/, or Z:/"
            )
            return

        save_floppy_drive_setting(selected_drive)

        messagebox.showinfo(
            "Floppy Launcher",
            f"Floppy drive set to:\n{selected_drive}\n\nRestart is not required."
        )

        root.destroy()

    save_selected_button = tk.Button(
        root,
        text="Save selected drive",
        command=on_save_from_list,
        width=25
    )
    save_selected_button.pack(pady=(10, 4))

    save_manual_button = tk.Button(
        root,
        text="Save typed drive",
        command=on_save_manual,
        width=25
    )
    save_manual_button.pack(pady=4)

    root.mainloop()
    
def register_manual_game_window():
    """
    Opens a small window where the user can manually register any game/app.
    Useful for GOG, itch.io, emulators, direct .exe files, or manual Steam AppIDs.
    """
    root = tk.Tk()
    root.title("Register Game Manually")
    root.geometry("560x300")
    root.attributes("-topmost", True)

    title_label = tk.Label(
        root,
        text="Game title:",
        font=("Segoe UI", 10)
    )
    title_label.pack(pady=(15, 2))

    title_entry = tk.Entry(root, width=65)
    title_entry.pack(padx=10, pady=5)

    command_label = tk.Label(
        root,
        text="Launch command:",
        font=("Segoe UI", 10)
    )
    command_label.pack(pady=(10, 2))

    command_entry = tk.Entry(root, width=65)
    command_entry.pack(padx=10, pady=5)

    hint = tk.Label(
        root,
        text='Examples: steam://run/22320  OR  C:\\Games\\Game.exe',
        font=("Segoe UI", 9),
        fg="gray"
    )
    hint.pack(pady=(0, 10))

    def on_register():
        title = title_entry.get().strip()
        command = command_entry.get().strip()

        if not title:
            messagebox.showwarning(
                "Floppy Launcher",
                "Please enter a game title."
            )
            return

        if not command:
            messagebox.showwarning(
                "Floppy Launcher",
                "Please enter a launch command."
            )
            return

        game_key = make_game_key(title)

        splash_name = None

        add_splash = messagebox.askyesno(
            "Floppy Launcher",
            (
                "Would you like to add a splash screen for this game?\n\n"
                "Recommended: PNG or JPG, landscape format, roughly 16:9.\n"
                "Example size: 640x360, 1280x720, or similar.\n\n"
                "You can skip this and add one later by registering the game again."
            )
        )
    
        if add_splash:
            splash_name = choose_and_copy_splash(game_key)

        games = load_games()

        games[game_key] = {
            "title": title,
            "command": command,
            "splash": splash_name
        }

        save_games(games)

        result = write_floppy_game_file(game_key, title, splash_name)

        messagebox.showinfo(
            "Floppy Launcher",
            f"Registered:\n{title}\n\nKey:\n{game_key}\n\nCommand:\n{command}\n\n{result}"
        )

        root.destroy()

    button = tk.Button(
        root,
        text="Register game to floppy",
        command=on_register,
        height=2
    )
    button.pack(pady=15)

    root.mainloop()
    
def write_existing_game_window():
    """
    Lets the user choose a game already stored in games.json
    and writes its floppy_game.txt to the inserted floppy.
    """
    games = load_games()

    game_items = [
        (key, value)
        for key, value in games.items()
        if key != "steam_main"
    ]

    if not game_items:
        messagebox.showerror(
            "Floppy Launcher",
            "No registered games found."
        )
        return

    game_items.sort(key=lambda item: item[1].get("title", item[0]).lower())

    root = tk.Tk()
    root.title("Write Existing Game to Floppy")
    root.geometry("560x420")
    root.attributes("-topmost", True)

    label = tk.Label(
        root,
        text="Choose a registered game to write to the floppy:",
        font=("Segoe UI", 11)
    )
    label.pack(pady=10)

    listbox = tk.Listbox(root, width=75, height=18)
    listbox.pack(padx=10, pady=5, fill="both", expand=True)

    for game_key, game_entry in game_items:
        title = game_entry.get("title", game_key)
        listbox.insert(tk.END, f"{title}  [{game_key}]")

    def on_write():
        selection = listbox.curselection()

        if not selection:
            messagebox.showwarning(
                "Floppy Launcher",
                "Please select a game first."
            )
            return

        game_key, game_entry = game_items[selection[0]]
        title = game_entry.get("title", game_key)

        splash_name = game_entry.get("splash")

        if not splash_name:
            add_splash = messagebox.askyesno(
                "Floppy Launcher",
                (
                    "This game does not have a splash screen yet.\n\n"
                    "Would you like to add one now?\n\n"
                    "A splash screen is an image shown briefly before the game launches.\n\n"
                    "Recommended: PNG or JPG, landscape format, roughly 16:9.\n"
                    "Example size: 640x360, 1280x720, or similar."
                )
            )

            if add_splash:
                splash_name = choose_and_copy_splash(game_key)

                if splash_name:
                    games[game_key]["splash"] = splash_name
                    save_games(games)

        else:
            replace_splash = messagebox.askyesno(
                "Floppy Launcher",
                (
                    f"This game already has a splash screen:\n{splash_name}\n\n"
                    "Would you like to replace it?"
                )
            )

            if replace_splash:
                new_splash_name = choose_and_copy_splash(game_key)

                if new_splash_name:
                    splash_name = new_splash_name
                    games[game_key]["splash"] = splash_name
                    save_games(games)

        result = write_floppy_game_file(game_key, title, splash_name)

        messagebox.showinfo(
            "Floppy Launcher",
            f"Wrote existing game to floppy:\n{title}\n\nKey:\n{game_key}\n\n{result}"
        )

        root.destroy()

    button = tk.Button(
        root,
        text="Write selected game to floppy",
        command=on_write,
        height=2
    )
    button.pack(pady=10)

    root.mainloop()
    
def blank_floppy_detected_window(floppy_root):
    """
    Opens when a floppy/removable drive is present but floppy_game.txt is missing.
    Offers useful next actions.
    """
    root = tk.Tk()
    root.title("Blank Floppy Detected")
    root.geometry("420x260")
    root.attributes("-topmost", True)

    label = tk.Label(
        root,
        text=(
            "Blank or unregistered floppy detected.\n\n"
            f"Drive: {floppy_root}\n\n"
            "What would you like to do?"
        ),
        font=("Segoe UI", 10),
        justify="center"
    )
    label.pack(pady=15)

    def do_register_steam():
        root.destroy()
        register_steam_game_window()

    def do_register_manual():
        root.destroy()
        register_manual_game_window()

    def do_write_existing():
        root.destroy()
        write_existing_game_window()

    def do_ignore():
        root.destroy()

    steam_button = tk.Button(
        root,
        text="Register Steam game to this floppy",
        command=do_register_steam,
        width=35
    )
    steam_button.pack(pady=4)

    manual_button = tk.Button(
        root,
        text="Register manually",
        command=do_register_manual,
        width=35
    )
    manual_button.pack(pady=4)

    existing_button = tk.Button(
        root,
        text="Write existing registered game",
        command=do_write_existing,
        width=35
    )
    existing_button.pack(pady=4)

    ignore_button = tk.Button(
        root,
        text="Ignore until removed",
        command=do_ignore,
        width=35
    )
    ignore_button.pack(pady=10)

    root.mainloop()

def show_blank_floppy_prompt(floppy_root):
    threading.Thread(
        target=blank_floppy_detected_window,
        args=(floppy_root,),
        daemon=True
    ).start()
    
# =========================
# FLOPPY WATCHER
# =========================

def floppy_watcher():
    global already_launched
    global last_seen_game_id
    global running
    global suppress_launch_until_removed
    global blank_prompt_shown

    set_tooltip("Floppy Launcher: waiting for disk")

    while running:
        floppy_file = find_floppy_file()
        blank_floppy_root = find_floppy_root_with_no_game_file()
        settings = load_settings()

        if floppy_file is not None:
            try:
                text = floppy_file.read_text(encoding="utf-8", errors="ignore")
                data = parse_floppy_file(text)

                game_id = data.get("game", "").strip()
                title = data.get("title", game_id).strip() or "Launching game"
                splash_name = data.get("splash", "").strip()

                if game_id != last_seen_game_id:
                    last_seen_game_id = game_id
                    set_tooltip(f"Floppy Launcher: detected {game_id}")

                games = load_games()

                if suppress_launch_until_removed:
                    set_tooltip(
                        "Floppy Launcher: registered disk waiting for removal"
                    )
                    time.sleep(settings["check_interval_seconds"])
                    continue

                if game_id in games and not already_launched:
                    game_entry = games[game_id]
                    command = game_entry["command"]

                    show_splash(
                        title=f"Launching {title}",
                        splash_name=splash_name,
                        duration_ms=settings["splash_duration_ms"]
                    )

                    time.sleep(settings["launch_delay_seconds"])

                    launch_command(command)

                    already_launched = True
                    blank_prompt_shown = False
                    set_tooltip(f"Floppy Launcher: launched {title}")

                elif game_id and game_id not in games and not already_launched:
                    show_splash(
                        title=f"Unknown disk: {game_id}",
                        duration_ms=settings["unknown_disk_splash_duration_ms"]
                    )
                    already_launched = True
                    blank_prompt_shown = False
                    set_tooltip(f"Floppy Launcher: unknown disk {game_id}")

            except Exception as e:
                set_tooltip(f"Floppy Launcher error: {e}")

        elif blank_floppy_root is not None:
            # Important:
            # If we were suppressing launch after writing a disk,
            # reaching this branch means the written floppy file is no longer present.
            # Treat that as "the disk was removed" and clear suppression.
            if suppress_launch_until_removed:
                already_launched = False
                last_seen_game_id = None
                suppress_launch_until_removed = False
                blank_prompt_shown = False
                set_tooltip("Floppy Launcher: waiting for disk")
                time.sleep(settings["check_interval_seconds"])
                continue

            if not blank_prompt_shown:
                blank_prompt_shown = True
                already_launched = True
                set_tooltip("Floppy Launcher: blank disk detected")
                show_blank_floppy_prompt(blank_floppy_root)

        else:
            if already_launched or last_seen_game_id is not None or blank_prompt_shown:
                set_tooltip("Floppy Launcher: waiting for disk")

            already_launched = False
            last_seen_game_id = None
            suppress_launch_until_removed = False
            blank_prompt_shown = False

        time.sleep(settings["check_interval_seconds"])
# =========================
# TRAY MENU
# =========================

def on_quit(icon, item):
    global running
    running = False
    icon.stop()


def on_test_splash(icon, item):
    show_splash(title="Floppy Launcher test", duration_ms=3000)


def on_register_steam_game(icon, item):
    threading.Thread(target=register_steam_game_window, daemon=True).start()
    
def on_write_existing_game(icon, item):
    threading.Thread(target=write_existing_game_window, daemon=True).start()

def on_register_manual_game(icon, item):
    threading.Thread(target=register_manual_game_window, daemon=True).start()

def on_open_data_folder(icon, item):
    ensure_app_files()
    subprocess.Popen(["explorer", str(APP_DATA_DIR)])

def on_choose_floppy_drive(icon, item):
    threading.Thread(target=choose_floppy_drive_window, daemon=True).start()


def start_tray_app():
    global tray_icon

    ensure_app_files()

    image = create_tray_icon_image()

    menu = pystray.Menu(
        pystray.MenuItem("Register Steam game to floppy", on_register_steam_game),
        pystray.MenuItem("Register game manually", on_register_manual_game),
        pystray.MenuItem("Write existing game to floppy", on_write_existing_game),
        pystray.MenuItem("Choose floppy drive", on_choose_floppy_drive),
        pystray.MenuItem("Open data folder", on_open_data_folder),
        pystray.MenuItem("Test splash", on_test_splash),
        pystray.MenuItem("Quit", on_quit),
    )

    tray_icon = pystray.Icon(
        "Floppy Launcher",
        image,
        "Floppy Launcher: starting",
        menu,
    )

    watcher_thread = threading.Thread(target=floppy_watcher, daemon=True)
    watcher_thread.start()

    tray_icon.run()


if __name__ == "__main__":
    start_tray_app()
