"""Aplica la marca "Tranquera" sobre el código de RustDesk antes de compilar.

Uso (desde la raíz del repositorio):  python .github/apply_brand.py
Solo biblioteca estándar. Falla si algún texto a reemplazar ya no está.
"""
import struct
import zlib
from pathlib import Path

NAME = "Tranquera"
BG = (20, 83, 45, 255)        # verde oscuro
FG = (255, 255, 255, 255)

# Dibujo en una grilla de 1024: dos postes y la hoja abierta, en perspectiva.
POSTS = [
    [(150, 220), (262, 220), (262, 850), (150, 850)],
    [(780, 330), (874, 330), (874, 790), (780, 790)],
]
LEAF = [
    [(262, 290), (650, 420), (650, 492), (262, 380)],   # travesaño alto
    [(262, 480), (650, 556), (650, 626), (262, 568)],   # travesaño medio
    [(262, 670), (650, 694), (650, 762), (262, 758)],   # travesaño bajo
    [(262, 670), (262, 758), (650, 492), (650, 420)],   # diagonal
    [(600, 404), (680, 430), (680, 780), (600, 776)],   # cabezal
]
SHAPES = POSTS + LEAF
CORNER = 200


def render(size, ss=3):
    """Devuelve filas RGBA del ícono, con suavizado por sobremuestreo."""
    n = size * ss
    k = n / 1024
    grid = []
    for y in range(n):
        yu = (y + 0.5) / k
        row = bytearray(n)                       # 0 transparente, 1 fondo, 2 dibujo
        dy = max(CORNER - yu, yu - (1024 - CORNER), 0)
        inset = CORNER - (CORNER ** 2 - dy ** 2) ** 0.5 if dy else 0
        a, b = round(inset * k), round((1024 - inset) * k)
        row[a:b] = b"\x01" * (b - a)
        for poly in SHAPES:
            xs = []
            for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
                if (y1 <= yu < y2) or (y2 <= yu < y1):
                    xs.append(x1 + (yu - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for left, right in zip(xs[::2], xs[1::2]):
                a, b = round(left * k), round(right * k)
                row[a:b] = b"\x02" * (b - a)
        grid.append(bytes(row))
    out = []
    total = ss * ss
    for y in range(size):
        line = bytearray()
        rows = grid[y * ss:(y + 1) * ss]
        for x in range(size):
            bg = fg = 0
            for r in rows:
                cell = r[x * ss:(x + 1) * ss]
                bg += cell.count(1)
                fg += cell.count(2)
            covered = bg + fg
            if not covered:
                line += b"\0\0\0\0"
                continue
            rgb = [(BG[i] * bg + FG[i] * fg) // covered for i in range(3)]
            line += bytes(rgb + [255 * covered // total])
        out.append(bytes(line))
    return out


def png(size):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    raw = b"".join(b"\0" + row for row in render(size))
    head = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def dib(size):
    """Entrada BMP de 32 bits para un .ico (filas de abajo hacia arriba, BGRA)."""
    pixels = bytearray()
    for row in reversed(render(size)):
        for i in range(0, len(row), 4):
            r, g, b, a = row[i:i + 4]
            pixels += bytes((b, g, r, a))
    mask = bytes(((size + 31) // 32) * 4 * size)
    return struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, len(pixels), 0, 0, 0, 0) + bytes(pixels) + mask


def ico(sizes):
    images = [png(s) if s >= 256 else dib(s) for s in sizes]
    offset = 6 + 16 * len(sizes)
    entries = b""
    for s, data in zip(sizes, images):
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    return struct.pack("<HHH", 0, 1, len(sizes)) + entries + b"".join(images)


def svg():
    paths = "".join(
        '<path fill="#fff" d="M' + " L".join(f"{x} {y}" for x, y in p) + 'Z"/>' for p in SHAPES
    )
    bg = "#%02x%02x%02x" % BG[:3]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">'
            f'<rect width="1024" height="1024" rx="{CORNER}" fill="{bg}"/>{paths}</svg>')


def replace(path, old, new):
    file = Path(path)
    data = file.read_bytes()
    count = data.count(old.encode())
    if count != 1:
        raise SystemExit(f"{path}: se esperaba 1 vez {old!r} y aparece {count}")
    file.write_bytes(data.replace(old.encode(), new.encode()))
    print(f"ok  {path}: {new}")


def write(path, data):
    file = Path(path)
    file.write_bytes(data)
    print(f"ok  {path} ({len(data)} bytes)")


def main():
    replace("libs/hbb_common/src/config.rs",
            'APP_NAME: RwLock<String> = RwLock::new("RustDesk".to_owned());',
            f'APP_NAME: RwLock<String> = RwLock::new("{NAME}".to_owned());')
    rc = "flutter/windows/runner/Runner.rc"
    replace(rc, '"FileDescription", "RustDesk Remote Desktop"', f'"FileDescription", "{NAME}"')
    replace(rc, '"ProductName", "RustDesk"', f'"ProductName", "{NAME}"')
    # El aviso de copyright original se conserva (licencia AGPL-3.0).
    for toml in ("Cargo.toml", "libs/portable/Cargo.toml"):
        replace(toml, 'ProductName = "RustDesk"', f'ProductName = "{NAME}"')
        replace(toml, 'FileDescription = "RustDesk Remote Desktop"', f'FileDescription = "{NAME}"')

    app_ico = ico([16, 24, 32, 48, 64, 128, 256])
    write("res/icon.ico", app_ico)
    write("flutter/windows/runner/resources/app_icon.ico", app_ico)
    write("res/tray-icon.ico", ico([32]))
    write("res/icon.png", png(1024))
    for name, size in (("32x32", 32), ("64x64", 64), ("128x128", 128), ("128x128@2x", 256)):
        write(f"res/{name}.png", png(size))
    write("flutter/assets/icon.png", png(256))
    write("flutter/assets/icon.svg", svg().encode())


if __name__ == "__main__":
    main()
