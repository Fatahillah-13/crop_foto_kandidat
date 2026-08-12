"""
crop_portrait.py
================
Auto-crop foto portrait:
  - Batas BAWAH  : posisi saku dada (dideteksi otomatis dari wajah)
  - Batas ATAS   : atas kepala + padding (pixel) yang bisa diatur
  - Kiri/Kanan   : di-center berdasarkan posisi wajah

Dependensi:
    pip install pillow opencv-python

Penggunaan (file tunggal):
    python crop_portrait.py foto.jpg
    python crop_portrait.py foto.jpg --padding 100
    python crop_portrait.py foto.jpg --width 1200

Penggunaan (batch folder):
    python crop_portrait.py folder/kandidat/
    python crop_portrait.py folder/kandidat/ -o folder/output/
    python crop_portrait.py folder/kandidat/ --padding 100 --debug
"""

import cv2
import io
import numpy as np
from PIL import Image, ImageOps
import argparse
import sys
import os


# ─────────────────────────────────────────────
# Konstanta / default
# ─────────────────────────────────────────────
DEFAULT_TOP_PADDING   = 120    # piksel di atas kepala
DEFAULT_BOTTOM_EXTRA  = 1.2    # rasio tinggi wajah — jarak chin → batas bawah saku
DEFAULT_CROP_WIDTH    = None   # None = lebar crop = 2.2x lebar wajah (auto)
DEFAULT_MAX_FILE_MB   = 0.78   # batas ukuran file output (MB), None = tidak dibatasi
FACE_CASCADE_PATH     = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"


def save_compressed(
    img: Image.Image,
    path: str,
    max_file_mb: float = DEFAULT_MAX_FILE_MB,
    quality_start: int = 95,
):
    """
    Simpan gambar dengan kompresi adaptif agar ukuran file ≤ max_file_mb MB.
    Strategi:
      1. Turunkan quality JPEG dari quality_start → 50 (langkah -5)
      2. Jika masih besar, resize gambar secara proporsional lalu simpan quality=75
    Untuk format non-JPEG (PNG, BMP, dll): simpan langsung tanpa kompresi quality.
    """
    ext = os.path.splitext(path)[1].lower()
    supports_quality = ext in {".jpg", ".jpeg", ".webp"}

    if max_file_mb is None or not supports_quality:
        # Format tanpa parameter quality — simpan langsung
        save_kwargs = {"quality": quality_start} if supports_quality else {}
        img.save(path, **save_kwargs)
        size_kb = os.path.getsize(path) / 1024
        print(f"[INFO] Ukuran file: {size_kb:.1f} KB")
        return

    max_bytes = int(max_file_mb * 1024 * 1024)
    fmt = "JPEG"

    # ── Tahap 1: turunkan quality ────────────────────────────────────────
    for quality in range(quality_start, 45, -5):
        buf = io.BytesIO()
        img.save(buf, format=fmt, quality=quality)
        size = buf.tell()
        if size <= max_bytes:
            with open(path, "wb") as f:
                f.write(buf.getvalue())
            print(f"[INFO] Ukuran file: {size/1024:.1f} KB (quality={quality})")
            return

    # ── Tahap 2: resize proporsional ─────────────────────────────────────
    scale = (max_bytes / size) ** 0.5
    new_w = max(1, int(img.width * scale))
    new_h = max(1, int(img.height * scale))
    img_resized = img.resize((new_w, new_h), Image.LANCZOS)

    buf = io.BytesIO()
    img_resized.save(buf, format=fmt, quality=75)
    with open(path, "wb") as f:
        f.write(buf.getvalue())
    size = buf.tell()
    print(f"[INFO] Ukuran file: {size/1024:.1f} KB (resized {new_w}x{new_h}, quality=75)")


def load_image_correct_orientation(path: str):
    """Buka gambar dengan orientasi EXIF yang benar, kembalikan PIL Image."""
    pil = Image.open(path)
    pil = ImageOps.exif_transpose(pil)   # rotasi sesuai EXIF (portrait/landscape)
    return pil


def detect_face(img_bgr: np.ndarray):
    """
    Deteksi wajah terbesar dalam gambar.
    Hanya menerima wajah yang berada di 65% bagian atas gambar
    untuk menghindari false positive (logo, saku, dll).
    Return (x, y, w, h) bounding-box atau None.
    """
    img_h, img_w = img_bgr.shape[:2]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    cascade = cv2.CascadeClassifier(FACE_CASCADE_PATH)

    # minSize proporsional terhadap gambar agar logo kecil tidak terdeteksi
    min_face_px = max(100, int(min(img_w, img_h) * 0.06))

    for scale in [1.1, 1.05, 1.15]:
        faces = cascade.detectMultiScale(
            gray,
            scaleFactor=scale,
            minNeighbors=5,
            minSize=(min_face_px, min_face_px),
        )
        if len(faces) > 0:
            # Saring: wajah hanya valid jika pusatnya ada di 65% atas gambar
            valid = [
                f for f in faces
                if (f[1] + f[3] // 2) < img_h * 0.65
            ]
            if valid:
                valid = sorted(valid, key=lambda f: f[2] * f[3], reverse=True)
                return valid[0]   # (x, y, w, h)

    return None


def compute_crop_box(
    face: tuple,
    img_w: int,
    img_h: int,
    top_padding: int = DEFAULT_TOP_PADDING,
    bottom_extra_ratio: float = DEFAULT_BOTTOM_EXTRA,
    crop_width: int | None = DEFAULT_CROP_WIDTH,
):
    """
    Hitung koordinat crop (left, top, right, bottom).

    Parameters
    ----------
    face              : (x, y, w, h) bounding-box wajah
    img_w / img_h     : dimensi gambar asli
    top_padding       : piksel ekstra di atas kepala
    bottom_extra_ratio: batas bawah = chin_y + ratio * face_h  (area saku dada)
    crop_width        : lebar crop final (None = auto dari lebar wajah)
    """
    fx, fy, fw, fh = face

    # ── Titik referensi ──────────────────────────────────────────────────
    face_cx   = fx + fw // 2          # pusat horizontal wajah
    chin_y    = fy + fh               # bawah wajah (dagu)
    head_top  = fy - int(fh * 0.50)  # perkiraan puncak kepala (incl. hijab/rambut)

    # ── Batas ATAS : puncak kepala + padding ─────────────────────────────
    crop_top = head_top - top_padding
    crop_top = max(0, crop_top)

    # ── Batas BAWAH : chin + ekstra (saku dada) ──────────────────────────
    crop_bottom = int(chin_y + fh * bottom_extra_ratio)
    crop_bottom = min(img_h, crop_bottom)

    # ── Lebar crop ───────────────────────────────────────────────────────
    if crop_width is None:
        crop_width = int(fw * 2.2)    # 2.2x lebar wajah secara default
    half_w = crop_width // 2

    crop_left  = face_cx - half_w
    crop_right = face_cx + half_w

    # Jaga supaya tidak keluar batas gambar
    if crop_left < 0:
        crop_right -= crop_left
        crop_left   = 0
    if crop_right > img_w:
        crop_left  -= (crop_right - img_w)
        crop_right  = img_w
    crop_left  = max(0, crop_left)
    crop_right = min(img_w, crop_right)

    return crop_left, crop_top, crop_right, crop_bottom


def crop_and_save(
    input_path: str,
    output_path: str = None,
    top_padding: int = DEFAULT_TOP_PADDING,
    bottom_extra_ratio: float = DEFAULT_BOTTOM_EXTRA,
    crop_width: int | None = DEFAULT_CROP_WIDTH,
    max_file_mb: float | None = DEFAULT_MAX_FILE_MB,
    debug: bool = False,
):
    """
    Fungsi utama: load → deteksi wajah → crop → kompres → simpan.
    Return path file output.
    """
    # ── Load ─────────────────────────────────────────────────────────────
    print(f"[INFO] Membuka: {input_path}")
    pil = load_image_correct_orientation(input_path)
    img_w, img_h = pil.size
    print(f"[INFO] Dimensi (setelah koreksi EXIF): {img_w} x {img_h}")

    img_bgr = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)

    # ── Deteksi wajah ────────────────────────────────────────────────────
    face = detect_face(img_bgr)
    if face is None:
        print("[ERROR] Wajah tidak terdeteksi. Coba foto lebih jelas / pencahayaan lebih baik.")
        raise SystemExit(1)

    fx, fy, fw, fh = face
    print(f"[INFO] Wajah terdeteksi: x={fx}, y={fy}, w={fw}, h={fh}")
    print(f"[INFO] Pusat wajah X: {fx + fw//2}  |  Top: {fy}  |  Chin: {fy+fh}")

    # ── Hitung area crop ─────────────────────────────────────────────────
    left, top, right, bottom = compute_crop_box(
        face, img_w, img_h,
        top_padding=top_padding,
        bottom_extra_ratio=bottom_extra_ratio,
        crop_width=crop_width,
    )
    print(f"[INFO] Area crop  → L={left}  T={top}  R={right}  B={bottom}")
    print(f"[INFO] Ukuran crop → {right - left} x {bottom - top} px")

    # ── Crop ─────────────────────────────────────────────────────────────
    cropped = pil.crop((left, top, right, bottom))

    # ── Simpan + Kompres ─────────────────────────────────────────────────
    if output_path is None:
        base, ext = os.path.splitext(input_path)
        output_path = f"{base}{ext}"

    save_compressed(cropped, output_path, max_file_mb=max_file_mb)
    print(f"[OK]   Hasil disimpan: {output_path}")

    # ── Debug : simpan gambar anotasi ────────────────────────────────────
    if debug:
        debug_path = output_path.replace(ext, f"_debug{ext}")
        ann = img_bgr.copy()
        # Kotak wajah (hijau)
        cv2.rectangle(ann, (fx, fy), (fx+fw, fy+fh), (0, 255, 0), 8)
        # Area crop (merah)
        cv2.rectangle(ann, (left, top), (right, bottom), (0, 0, 255), 8)
        # Garis pusat
        cv2.line(ann, (fx+fw//2, 0), (fx+fw//2, img_h), (255, 0, 0), 4)
        ann_pil = Image.fromarray(cv2.cvtColor(ann, cv2.COLOR_BGR2RGB))
        ann_pil.save(debug_path, quality=85)
        print(f"[DEBUG] Anotasi disimpan: {debug_path}")

    return output_path


# ─────────────────────────────────────────────
# Ekstensi gambar yang didukung
# ─────────────────────────────────────────────
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp"}


def batch_crop(
    input_dir: str,
    output_dir: str = None,
    top_padding: int = DEFAULT_TOP_PADDING,
    bottom_extra_ratio: float = DEFAULT_BOTTOM_EXTRA,
    crop_width: int | None = DEFAULT_CROP_WIDTH,
    max_file_mb: float | None = DEFAULT_MAX_FILE_MB,
    debug: bool = False,
):
    """
    Proses semua gambar dalam folder input_dir.
    Hasil disimpan di output_dir (default: subfolder 'cropped' di dalam input_dir).
    """
    input_dir = os.path.abspath(input_dir)
    if not os.path.isdir(input_dir):
        print(f"[ERROR] Folder tidak ditemukan: {input_dir}")
        sys.exit(1)

    if output_dir is None:
        output_dir = os.path.join(input_dir, "cropped")
    output_dir = os.path.abspath(output_dir)
    os.makedirs(output_dir, exist_ok=True)

    # Kumpulkan semua file gambar
    files = [
        f for f in os.listdir(input_dir)
        if os.path.splitext(f)[1].lower() in IMAGE_EXTENSIONS
    ]

    if not files:
        print(f"[WARNING] Tidak ada file gambar ditemukan di: {input_dir}")
        return

    files.sort()
    total = len(files)
    print(f"[INFO] Ditemukan {total} file gambar di: {input_dir}")
    print(f"[INFO] Output folder: {output_dir}")
    print("-" * 60)

    sukses, gagal = 0, 0
    for i, fname in enumerate(files, 1):
        input_path = os.path.join(input_dir, fname)
        base, ext = os.path.splitext(fname)
        output_path = os.path.join(output_dir, f"{base}{ext}")
        
        # input_path = os.path.join(input_dir, fname)
        # ext = os.path.splitext(fname)[1]
        # output_filename = f"DSC_{i+200:05d}{ext}"  # Dimulai dari DSC_00201
        # output_path = os.path.join(output_dir, output_filename)

        print(f"[{i}/{total}] {fname}")
        try:
            crop_and_save(
                input_path=input_path,
                output_path=output_path,
                top_padding=top_padding,
                bottom_extra_ratio=bottom_extra_ratio,
                crop_width=crop_width,
                max_file_mb=max_file_mb,
                debug=debug,
            )
            sukses += 1
        except SystemExit:
            print(f"  ↳ [SKIP] Wajah tidak terdeteksi, file dilewati.")
            gagal += 1
        except Exception as e:
            print(f"  ↳ [SKIP] Error: {e}")
            gagal += 1
        print()

    print("=" * 60)
    print(f"[SELESAI] Berhasil: {sukses}  |  Dilewati/Gagal: {gagal}  |  Total: {total}")
    print(f"[INFO]    Output tersimpan di: {output_dir}")


# ─────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description=(
            "Auto-crop foto portrait: kepala → saku dada, di-center. "
            "Mendukung file tunggal maupun batch folder."
        )
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="D:\\Coding\\crop_foto_kandidat\\kandidat",
        help="Path file gambar ATAU folder (default: folder kandidat)",
    )
    parser.add_argument(
        "-o", "--output",
        default=None,
        help=(
            "File tunggal: path output. "
            "Folder/batch: path folder output (default: <input>/cropped/)"
        ),
    )
    parser.add_argument(
        "-p", "--padding",
        type=int,
        default=DEFAULT_TOP_PADDING,
        metavar="PX",
        help=f"Piksel ekstra di atas kepala (default: {DEFAULT_TOP_PADDING})",
    )
    parser.add_argument(
        "-w", "--width",
        type=int,
        default=None,
        metavar="PX",
        help="Lebar crop paksa dalam piksel (default: auto 2.2x lebar wajah)",
    )
    parser.add_argument(
        "--bottom-ratio",
        type=float,
        default=DEFAULT_BOTTOM_EXTRA,
        metavar="R",
        help=(
            f"Rasio tinggi wajah untuk jarak chin → batas bawah saku "
            f"(default: {DEFAULT_BOTTOM_EXTRA})"
        ),
    )
    parser.add_argument(
        "--max-size",
        type=float,
        default=DEFAULT_MAX_FILE_MB,
        metavar="MB",
        help=f"Batas ukuran file output dalam MB (default: {DEFAULT_MAX_FILE_MB} MB / ~800 KB). 0 = tidak dibatasi.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Simpan gambar anotasi (kotak wajah + area crop)",
    )
    args = parser.parse_args()
    max_mb = args.max_size if args.max_size > 0 else None

    if os.path.isdir(args.input):
        # ── Mode batch folder ─────────────────────────────────────────────
        batch_crop(
            input_dir=args.input,
            output_dir=args.output,
            top_padding=args.padding,
            bottom_extra_ratio=args.bottom_ratio,
            crop_width=args.width,
            max_file_mb=max_mb,
            debug=args.debug,
        )
    else:
        # ── Mode file tunggal ─────────────────────────────────────────────
        crop_and_save(
            input_path=args.input,
            output_path=args.output,
            top_padding=args.padding,
            bottom_extra_ratio=args.bottom_ratio,
            crop_width=args.width,
            max_file_mb=max_mb,
            debug=args.debug,
        )


if __name__ == "__main__":
    main()
