"""A copy of the screen and what the tests ask about it. Python of LibreOffice for Windows has no image libraries."""
import struct
import zlib


class Picture:
    def __init__(self, width, height, bgra):
        """`bgra`: four bytes a pixel, blue first, the top row first."""
        self.width, self.height, self.data = width, height, bgra

    def row(self, y, left=0, right=None):
        right = self.width if right is None else right
        start = (y * self.width + left) * 4
        return self.data[start:start + (right - left) * 4]

    def colour(self, x, y, radius=3):
        """Mean colour around the point, red first."""
        x, y = round(x), round(y)
        sums, n = [0, 0, 0], 0
        for yy in range(max(y - radius, 0), min(y + radius + 1, self.height)):
            row = self.row(yy, max(x - radius, 0), min(x + radius + 1, self.width))
            for i in range(0, len(row), 4):
                sums[0] += row[i + 2]
                sums[1] += row[i + 1]
                sums[2] += row[i]
                n += 1
        return tuple(round(s / max(n, 1)) for s in sums)

    def count(self, colour, limit=10, step=3):
        """About how many pixels have this colour."""
        r, g, b = colour
        found = 0
        for y in range(0, self.height, step):
            row = self.row(y)
            found += sum(abs(rr - r) <= limit and abs(gg - g) <= limit and abs(bb - b) <= limit
                         for bb, gg, rr in zip(row[0::4 * step], row[1::4 * step], row[2::4 * step]))
        return found * step * step

    def changed(self, other, box, limit=40, step=2, shift=(0, 0)):
        """Share of the pixels in `box` (left, top, width, height) that differ noticeably from `other`, whose picture
        is moved by `shift` pixels."""
        left, top, width, height = (round(v) for v in box)
        dx, dy = shift
        left, right = max(left, abs(dx)), min(left + width, self.width - abs(dx))
        top, bottom = max(top, abs(dy)), min(top + height, self.height - abs(dy))
        differ = total = 0
        for y in range(top, bottom, step):
            a, b = self.row(y, left, right), other.row(y - dy, left - dx, right - dx)
            total += len(a) // (4 * step)
            if a != b:
                differ += sum(abs(p - q) > limit for p, q in zip(a[0::4 * step], b[0::4 * step]))
                differ += sum(abs(p - q) > limit for p, q in zip(a[1::4 * step], b[1::4 * step]))
                differ += sum(abs(p - q) > limit for p, q in zip(a[2::4 * step], b[2::4 * step]))
        return differ / max(total * 3, 1)

    def save(self, path):
        """PNG without transparency."""
        rows = bytearray()
        for y in range(self.height):
            row = self.row(y)
            rgb = bytearray(self.width * 3)
            rgb[0::3], rgb[1::3], rgb[2::3] = row[2::4], row[1::4], row[0::4]
            rows += b'\0' + rgb

        def chunk(kind, data):
            return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
        with open(path, 'wb') as f:
            f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', self.width, self.height, 8, 2, 0, 0, 0))
                    + chunk(b'IDAT', zlib.compress(bytes(rows), 1)) + chunk(b'IEND', b''))
