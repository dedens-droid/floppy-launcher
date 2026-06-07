!!!This is a hobby novelty project. Use at your own risk.!!!

Floppy Launcher is a small Windows tray app that launches games when a disk-like drive is inserted.

It watches a selected drive letter for a small text file named floppy_game.txt.
When the file is detected, the app reads the game key, shows an optional splash screen, and launches the registered game though Steam or directly.

It was designed for real floppy disks, USB drives, SD-card and other physical launchers.

The disk does not store the game itself. It only stores a tiny launcher file.
Games must be installed and registered on each computer.


HOW TO:

1. Run FloppyLauncher.exe
2. Right-click the tray icon
3. Choose floppy drive
4. Insert a floppy / SD card / USB 
5. Register a Steam game or non-Steam game manually
6. Remove and reinsert the disk to launch

To make labels:
1. Run FloppyLabelMaker.exe
2. Choose an image
3. Choose Fill or Fit
4. Export label
5. Print the PNG or PDF

## Files created by the apps

### Floppy Launcher

When first launched, Floppy Launcher creates its working files in the user's Windows AppData folder:

C:\Users\<YourUserName>\AppData\Roaming\FloppyLauncher\

Inside that folder, it may create:

FloppyLauncher/
│
├── games.json
├── settings.json
│
├── splashes/
│   └── copied splash images
│
└── generated_floppy_files/
    └── backup copies of floppy_game.txt files

These files store the local game registrations, selected floppy drive, splash images, and backup launcher files.

The game registration data is local to each computer. If you use the app on another computer, games must be registered there as well.

Floppy Label Maker

Floppy Label Maker creates a labels folder beside the app itself:

Apps/
│
├── FloppyLabelMaker.exe
│
└── labels/
    ├── Example_label.png
    └── Example_label.pdf

Exported label images and PDFs are saved there.

TROUBLESHOOTING:

The app does not detect my disk
→ Choose the correct drive letter from the tray menu.

The disk launches the wrong game
→ Re-register or rewrite the disk.

The game does not launch
→ The game must be installed on this computer.
→ For manual games, check the path.

The label prints too large or too small
→ Print at 100% actual size.
→ Some apps resize images; try printing the PDF through a different program.
→ If needed, use manual print scaling.


## Building from source

The full Python source code is included in the `source/` folder.

The apps were made with Python and packaged with PyInstaller.

Required Python packages:

- pillow
- pystray
- pyinstaller

Users who prefer not to run prebuilt executables can inspect, run, modify, or rebuild the apps from source.

## Vibe-coded disclaimer

This project was completely vibe-coded with AI assistance.

The author does not claim meaningful ownership over the code, structure, or implementation of the apps. They are provided as a hobby novelty project, and you may use, copy, modify, break, improve, repackage, rename, or redistribute them in any way you wish.

No warranty is provided. The apps were tested only in a limited home setup and may behave differently on other systems, drives, printers, or Windows installations.

Use at your own risk, especially because Floppy Launcher can launch local commands that the user registers.