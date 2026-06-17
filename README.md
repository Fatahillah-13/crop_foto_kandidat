# Tutorial: crop_portrait.py

Auto-crop foto portrait — dari kepala hingga saku dada, di-center otomatis berdasarkan posisi wajah.

---

## Persyaratan

### Install dependensi Python
```powershell
pip install pillow opencv-python
```

---

## Struktur Folder

```
crop_foto_kandidat/
├── crop_portrait.py
└── kandidat/          ← letakkan foto-foto di sini
    ├── foto1.jpg
    ├── foto2.jpg
    └── ...
```

---

## Penggunaan

### 1. Crop satu file

```powershell
python crop_portrait.py kandidat\foto.jpg
```

Output otomatis disimpan di folder yang sama dengan nama file input (menimpa file asli tidak terjadi — jika menggunakan batch, output disimpan ke subfolder `cropped\`).

Tentukan output sendiri:
```powershell
python crop_portrait.py kandidat\foto.jpg -o hasil\foto_crop.jpg
```

---

### 2. Crop seluruh foto dalam folder (batch)

```powershell
python crop_portrait.py kandidat\
```

Semua foto dalam folder `kandidat\` akan diproses. Hasil disimpan otomatis di:
```
kandidat\
└── cropped\
    ├── foto1.jpg
    ├── foto2.jpg
    └── ...
```

Tentukan folder output sendiri:
```powershell
python crop_portrait.py kandidat\ -o D:\hasil\
```

---

## Opsi / Parameter

| Parameter | Singkat | Default | Keterangan |
|---|---|---|---|
| `--padding PX` | `-p` | `120` | Ruang (piksel) di atas kepala |
| `--width PX` | `-w` | Auto (2.2× lebar wajah) | Paksa lebar crop tertentu |
| `--bottom-ratio R` | — | `1.2` | Seberapa jauh batas bawah dari dagu (satuan: × tinggi wajah) |
| `--output PATH` | `-o` | Auto | Path file/folder output |
| `--debug` | — | Off | Simpan gambar anotasi untuk inspeksi |

---

## Contoh Lengkap

```powershell
# Batch dengan padding lebih besar
python crop_portrait.py kandidat\ --padding 150

# Batch dengan lebar crop tetap 800px
python crop_portrait.py kandidat\ --width 800

# Batch + debug (lihat hasil deteksi wajah)
python crop_portrait.py kandidat\ --debug

# Satu file dengan semua opsi
python crop_portrait.py kandidat\DSC00008.JPG -o output\hasil.jpg --padding 100 --bottom-ratio 1.5
```

---

## Menyetel `--bottom-ratio`

Nilai ini mengontrol seberapa jauh batas bawah crop dari dagu:

| Nilai | Efek |
|---|---|
| `0.8` | Batas bawah = tepat di leher/dada atas |
| `1.2` | *(default)* Sampai sekitar saku dada |
| `1.8` | Lebih rendah, mencakup area bawah saku |
| `2.5` | Sangat panjang ke bawah |

Sesuaikan berdasarkan hasil crop yang diinginkan.

---

## Mode Debug

Tambahkan `--debug` untuk menyimpan gambar anotasi yang menampilkan:
- **Kotak hijau** — area wajah yang terdeteksi
- **Kotak merah** — area yang akan di-crop
- **Garis biru** — garis tengah wajah

```powershell
python crop_portrait.py kandidat\foto.jpg --debug
```

File debug disimpan di lokasi yang sama dengan output, dengan suffix `_debug`.

---

## Troubleshooting

| Masalah | Solusi |
|---|---|
| "Wajah tidak terdeteksi" | Pastikan wajah menghadap ke depan, pencahayaan cukup. Coba `--debug` untuk inspeksi. |
| Crop terlalu tinggi / rendah | Sesuaikan `--padding` (atas) dan `--bottom-ratio` (bawah) |
| Crop terlalu sempit / lebar | Gunakan `--width` untuk menentukan lebar piksel secara manual |
| Logo/objek terdeteksi sebagai wajah | Sudah ditangani otomatis — filter posisi wajah di 65% atas gambar |
