import sys
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageDraw, ImageTk


# =========================
# SETTINGS
# =========================

# 70 mm x 52 mm at 300 DPI
LABEL_WIDTH = 827
LABEL_HEIGHT = 614

DPI = 300
CORNER_RADIUS = 24

PREVIEW_WIDTH = 320
PREVIEW_HEIGHT = 238


# =========================
# PATH HELPERS
# =========================

def get_app_folder():
    """
    Returns the folder where the script or packaged .exe is located.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent

    return Path(__file__).parent


APP_FOLDER = get_app_folder()
OUTPUT_DIR = APP_FOLDER / "labels"


# =========================
# IMAGE HELPERS
# =========================

def safe_filename(name):
    """
    Converts a filename into something simple and safe.
    """
    cleaned = "".join(
        character if character.isalnum() or character in (" ", "-", "_") else "_"
        for character in name
    )

    cleaned = cleaned.strip().replace(" ", "_")

    if not cleaned:
        return "floppy_label"

    return cleaned


def make_rounded_mask(width, height, radius):
    """
    Creates a rounded rectangle alpha mask.
    """
    mask = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(mask)

    draw.rounded_rectangle(
        (0, 0, width, height),
        radius=radius,
        fill=255
    )

    return mask


def crop_to_target_ratio(source, target_width, target_height):
    """
    Center-crops an image to match a target aspect ratio.
    """
    source_ratio = source.width / source.height
    target_ratio = target_width / target_height

    if source_ratio > target_ratio:
        # Source is too wide: crop left and right.
        new_width = int(source.height * target_ratio)
        left = (source.width - new_width) // 2
        top = 0
        right = left + new_width
        bottom = source.height
    else:
        # Source is too tall: crop top and bottom.
        new_height = int(source.width / target_ratio)
        left = 0
        top = (source.height - new_height) // 2
        right = source.width
        bottom = top + new_height

    return source.crop((left, top, right, bottom))


def make_label(source_path, output_path, mode):
    """
    Creates a 70 x 52 mm printable floppy-style label at 300 DPI.

    mode:
        "fill" = crop image to fill the whole label
        "fit"  = fit entire image inside the label with white background
    """
    source = Image.open(source_path).convert("RGB")

    if mode == "fill":
        cropped = crop_to_target_ratio(source, LABEL_WIDTH, LABEL_HEIGHT)
        label_image = cropped.resize((LABEL_WIDTH, LABEL_HEIGHT), Image.LANCZOS)

    else:
        label_image = Image.new("RGB", (LABEL_WIDTH, LABEL_HEIGHT), "white")

        fitted = source.copy()
        fitted.thumbnail((LABEL_WIDTH, LABEL_HEIGHT), Image.LANCZOS)

        x = (LABEL_WIDTH - fitted.width) // 2
        y = (LABEL_HEIGHT - fitted.height) // 2

        label_image.paste(fitted, (x, y))

    mask = make_rounded_mask(LABEL_WIDTH, LABEL_HEIGHT, CORNER_RADIUS)

    final = Image.new("RGBA", (LABEL_WIDTH, LABEL_HEIGHT), (255, 255, 255, 0))
    final.paste(label_image.convert("RGBA"), (0, 0), mask)

    output_path.parent.mkdir(exist_ok=True)

    # PNG output
    final.save(output_path, dpi=(DPI, DPI))

    # PDF output, same physical size
    pdf_path = output_path.with_suffix(".pdf")
    final.convert("RGB").save(pdf_path, "PDF", resolution=DPI)

    return pdf_path


def make_preview(source_path, mode):
    """
    Creates a preview image for the Tkinter window.
    """
    source = Image.open(source_path).convert("RGB")

    if mode == "fill":
        cropped = crop_to_target_ratio(source, PREVIEW_WIDTH, PREVIEW_HEIGHT)
        preview = cropped.resize((PREVIEW_WIDTH, PREVIEW_HEIGHT), Image.LANCZOS)

    else:
        preview = Image.new("RGB", (PREVIEW_WIDTH, PREVIEW_HEIGHT), "white")

        fitted = source.copy()
        fitted.thumbnail((PREVIEW_WIDTH, PREVIEW_HEIGHT), Image.LANCZOS)

        x = (PREVIEW_WIDTH - fitted.width) // 2
        y = (PREVIEW_HEIGHT - fitted.height) // 2

        preview.paste(fitted, (x, y))

    preview_radius = int(CORNER_RADIUS * PREVIEW_WIDTH / LABEL_WIDTH)
    mask = make_rounded_mask(PREVIEW_WIDTH, PREVIEW_HEIGHT, preview_radius)

    final = Image.new("RGBA", (PREVIEW_WIDTH, PREVIEW_HEIGHT), (255, 255, 255, 0))
    final.paste(preview.convert("RGBA"), (0, 0), mask)

    return final


# =========================
# APP
# =========================

class FloppyLabelMaker:
    def __init__(self, root):
        self.root = root
        self.root.title("Floppy Label Maker")
        self.root.geometry("520x680")
        self.root.minsize(520, 620)
        self.root.resizable(True, True)

        self.source_path = None
        self.preview_photo = None

        self.mode_var = tk.StringVar(value="fill")

        self.build_ui()

    def build_ui(self):
        title_label = tk.Label(
            self.root,
            text="Floppy Label Maker",
            font=("Segoe UI", 18, "bold")
        )
        title_label.pack(pady=(18, 4))

        description = tk.Label(
            self.root,
            text=(
                "Choose an image and export a 70 × 52 mm floppy-style label.\n"
                "Output is saved next to this app, inside the labels folder."
            ),
            font=("Segoe UI", 9),
            justify="center"
        )
        description.pack(pady=(0, 12))

        choose_button = tk.Button(
            self.root,
            text="Choose Image",
            command=self.choose_image,
            width=28,
            height=2
        )
        choose_button.pack(pady=6)

        self.file_label = tk.Label(
            self.root,
            text="No image selected",
            font=("Segoe UI", 9),
            fg="gray",
            wraplength=460
        )
        self.file_label.pack(pady=(0, 10))

        mode_frame = tk.LabelFrame(
            self.root,
            text="Crop Mode",
            font=("Segoe UI", 9)
        )
        mode_frame.pack(pady=8)

        fill_radio = tk.Radiobutton(
            mode_frame,
            text="Fill label / crop edges",
            variable=self.mode_var,
            value="fill",
            command=self.update_preview
        )
        fill_radio.pack(anchor="w", padx=12, pady=(6, 2))

        fit_radio = tk.Radiobutton(
            mode_frame,
            text="Fit whole image / keep entire image",
            variable=self.mode_var,
            value="fit",
            command=self.update_preview
        )
        fit_radio.pack(anchor="w", padx=12, pady=(2, 8))

        self.preview_label = tk.Label(
            self.root,
            text="Preview will appear here",
            width=42,
            height=12,
            bg="white",
            relief="sunken"
        )
        self.preview_label.pack(pady=12)

        name_frame = tk.Frame(self.root)
        name_frame.pack(pady=(4, 8))

        name_label = tk.Label(
            name_frame,
            text="Output name:",
            font=("Segoe UI", 9)
        )
        name_label.pack(side="left", padx=(0, 6))

        self.name_entry = tk.Entry(name_frame, width=32)
        self.name_entry.insert(0, "floppy_label")
        self.name_entry.pack(side="left")

        export_button = tk.Button(
            self.root,
            text="Export Printable Label",
            command=self.export_label,
            width=28,
            height=2
        )
        export_button.pack(pady=8)

        output_label = tk.Label(
            self.root,
            text=f"Output folder:\n{OUTPUT_DIR}",
            font=("Segoe UI", 8),
            fg="gray",
            justify="center",
            wraplength=480
        )
        output_label.pack(pady=(8, 0))

    def choose_image(self):
        file_path = filedialog.askopenfilename(
            title="Choose image for floppy label",
            filetypes=[
                ("Image files", "*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.webp"),
                ("All files", "*.*")
            ]
        )

        if not file_path:
            return

        self.source_path = Path(file_path)

        self.file_label.config(text=str(self.source_path))

        suggested_name = safe_filename(self.source_path.stem)
        self.name_entry.delete(0, tk.END)
        self.name_entry.insert(0, suggested_name)

        self.update_preview()

    def update_preview(self):
        if self.source_path is None:
            return

        try:
            preview = make_preview(self.source_path, self.mode_var.get())
            self.preview_photo = ImageTk.PhotoImage(preview)

            self.preview_label.config(
                image=self.preview_photo,
                text="",
                width=PREVIEW_WIDTH,
                height=PREVIEW_HEIGHT
            )

        except Exception as e:
            messagebox.showerror(
                "Floppy Label Maker",
                f"Could not create preview:\n{e}"
            )

    def export_label(self):
        if self.source_path is None:
            messagebox.showwarning(
                "Floppy Label Maker",
                "Please choose an image first."
            )
            return

        raw_name = self.name_entry.get().strip()
        filename = safe_filename(raw_name)

        output_path = OUTPUT_DIR / f"{filename}_label.png"

        try:
            pdf_path = make_label(
                source_path=self.source_path,
                output_path=output_path,
                mode=self.mode_var.get()
            )

            messagebox.showinfo(
                "Floppy Label Maker",
                (
                    "Label exported:\n"
                    f"{output_path}\n\n"
                    "PDF exported:\n"
                    f"{pdf_path}"
                )
            )

        except Exception as e:
            messagebox.showerror(
                "Floppy Label Maker",
                f"Could not export label:\n{e}"
            )


def main():
    root = tk.Tk()
    app = FloppyLabelMaker(root)
    root.mainloop()


if __name__ == "__main__":
    main()
