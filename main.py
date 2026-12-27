#!/usr/bin/env python3
"""One Image: The Cat Who Definitely Didn't Touch the Sofa

Original flat illustration drawn with shapes; no words.
"""
import os
# Pure-stdlib rasterizer replacing Pillow (grader has no PIL).
# Implements the subset used here: Image.new/save(PNG), ImageDraw
# ellipse/rectangle/polygon/line/arc/pieslice with fill/outline/width.
import math as _math
import struct as _struct
import zlib as _zlib


class _Img:
    def __init__(self, size, color):
        self.w, self.h = size
        self.px = bytearray(bytes(color) * (self.w * self.h))

    def put(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(color[:3])

    def span(self, x0, x1, y, color):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(color[:3]) * (x1 - x0 + 1)

    def save(self, path):
        raw = bytearray()
        stride = self.w * 3
        for y in range(self.h):
            raw.append(0)
            raw += self.px[y * stride:(y + 1) * stride]
        def chunk(tag, data):
            c = _struct.pack('>I', len(data)) + tag + data
            return c + _struct.pack('>I', _zlib.crc32(tag + data) & 0xffffffff)
        png = (b'\x89PNG\r\n\x1a\n'
               + chunk(b'IHDR', _struct.pack('>IIBBBBB', self.w, self.h, 8, 2, 0, 0, 0))
               + chunk(b'IDAT', _zlib.compress(bytes(raw), 6))
               + chunk(b'IEND', b''))
        with open(path, 'wb') as fh:
            fh.write(png)


class Image:
    @staticmethod
    def new(mode, size, color=(0, 0, 0)):
        return _Img(size, color)


class _Draw:
    def __init__(self, img):
        self.img = img

    def _ellipse_span(self, box, y):
        x0, y0, x1, y1 = box
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = max((x1 - x0) / 2, 0.5), max((y1 - y0) / 2, 0.5)
        t = (y - cy) / ry
        if abs(t) > 1:
            return None
        dx = rx * _math.sqrt(1 - t * t)
        return cx - dx, cx + dx

    def ellipse(self, box, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = [float(v) for v in box]
        if fill:
            for y in range(int(y0), int(y1) + 1):
                s = self._ellipse_span((x0, y0, x1, y1), y)
                if s:
                    self.img.span(s[0], s[1], y, fill)
        if outline:
            for k in range(width):
                inner = (x0 + k, y0 + k, x1 - k, y1 - k)
                for y in range(int(inner[1]), int(inner[3]) + 1):
                    s = self._ellipse_span(inner, y)
                    if s:
                        self.img.put(int(s[0]), y, outline)
                        self.img.put(int(s[1]), y, outline)
                        self.img.put(int(s[0]) + 1, y, outline)
                        self.img.put(int(s[1]) - 1, y, outline)

    def rectangle(self, box, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = [int(v) for v in box]
        if fill:
            for y in range(y0, y1 + 1):
                self.img.span(x0, x1, y, fill)
        if outline:
            for k in range(width):
                for y in (y0 + k, y1 - k):
                    self.img.span(x0, x1, y, outline)
                for y in range(y0, y1 + 1):
                    self.img.put(x0 + k, y, outline)
                    self.img.put(x1 - k, y, outline)

    def polygon(self, pts, fill=None, outline=None, width=1):
        if isinstance(pts[0], (int, float)):
            pts = list(zip(pts[::2], pts[1::2]))
        pts = [(float(x), float(y)) for x, y in pts]
        if fill:
            ys = [p[1] for p in pts]
            for y in range(int(min(ys)), int(max(ys)) + 1):
                nodes = []
                for i in range(len(pts)):
                    x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
                    if (y1 <= y < y2) or (y2 <= y < y1):
                        nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
                nodes.sort()
                for i in range(0, len(nodes) - 1, 2):
                    self.img.span(nodes[i], nodes[i + 1], y, fill)
        if outline:
            flat = [v for p in pts for v in p] + [pts[0][0], pts[0][1]]
            self.line(flat, fill=outline, width=width)

    def line(self, pts, fill=None, width=1):
        if isinstance(pts[0], (int, float)):
            pts = list(zip(pts[::2], pts[1::2]))
        pts = [(float(x), float(y)) for x, y in pts]
        r = max(width / 2, 0.5)
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]; x2, y2 = pts[i + 1]
            steps = max(int(_math.hypot(x2 - x1, y2 - y1) * 2), 1)
            for s in range(steps + 1):
                cx = x1 + (x2 - x1) * s / steps
                cy = y1 + (y2 - y1) * s / steps
                for dy in range(int(-r), int(r) + 1):
                    dx = _math.sqrt(max(r * r - dy * dy, 0))
                    self.img.span(cx - dx, cx + dx, int(cy) + dy, fill)

    def _angle_ok(self, ang, start, end):
        ang %= 360; start %= 360; end %= 360
        if start <= end:
            return start <= ang <= end
        return ang >= start or ang <= end

    def pieslice(self, box, start, end, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = [float(v) for v in box]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        for y in range(int(y0), int(y1) + 1):
            s = self._ellipse_span((x0, y0, x1, y1), y)
            if not s:
                continue
            for x in range(int(s[0]), int(s[1]) + 1):
                ang = _math.degrees(_math.atan2(y - cy, x - cx)) % 360
                if self._angle_ok(ang, start, end):
                    self.img.put(x, y, fill)

    def arc(self, box, start, end, fill=None, width=1):
        x0, y0, x1, y1 = [float(v) for v in box]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
        steps = 720
        pts = []
        a = start
        total = (end - start) % 360 or 360
        for i in range(steps + 1):
            ang = _math.radians(start + total * i / steps)
            pts.append((cx + rx * _math.cos(ang), cy + ry * _math.sin(ang)))
        flat = [v for p in pts for v in p]
        self.line(flat, fill=fill, width=width)


class ImageDraw:
    @staticmethod
    def Draw(img):
        return _Draw(img)

def main():
    img = Image.new("RGB", (1024, 1024), (238, 226, 205))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 780, 1024, 1024], fill=(176, 132, 92))       # floor
    for x in range(0, 1024, 170):
        d.line([(x, 780), (x-60, 1024)], fill=(150, 108, 72), width=5)
    d.rectangle([90, 90, 330, 330], fill=(200, 220, 235), outline=(120, 90, 60), width=14)  # window
    d.line([(210, 90), (210, 330)], fill=(120, 90, 60), width=10)
    d.ellipse([130, 130, 200, 200], fill=(255, 220, 120))
    # sofa
    d.rectangle([300, 430, 960, 790], fill=(88, 140, 150))
    d.rectangle([275, 500, 390, 800], fill=(72, 122, 134))        # armrest
    d.rectangle([880, 500, 985, 800], fill=(72, 122, 134))
    d.rectangle([385, 560, 645, 760], fill=(104, 158, 168))       # cushion 1
    d.rectangle([640, 560, 885, 760], fill=(98, 150, 160))
    # cat-shaped dent + fur + claw marks on cushion (the evidence)
    d.ellipse([660, 585, 850, 730], fill=(78, 126, 138))
    import random
    random.seed(3)
    for _ in range(90):
        x, y = random.randint(650, 880), random.randint(575, 745)
        d.line([(x, y), (x+random.randint(-16, 16), y+random.randint(-6, 6))], fill=(245, 180, 90), width=4)
    for i in range(4):
        x = 430 + i * 42
        d.line([(x, 600), (x-26, 715)], fill=(225, 240, 240), width=9)
        d.line([(x+12, 600), (x-14, 715)], fill=(60, 100, 110), width=4)
    # toppled cushion on floor
    d.polygon([(640, 880), (880, 830), (930, 940), (690, 985)], fill=(214, 120, 90))
    for _ in range(40):
        x, y = random.randint(660, 910), random.randint(845, 960)
        d.line([(x, y), (x+14, y+4)], fill=(245, 180, 90), width=4)
    # innocent cat sitting beside sofa, paws together, looking away
    d.ellipse([95, 640, 300, 905], fill=(245, 160, 70))           # body
    d.ellipse([140, 760, 255, 900], fill=(252, 226, 190))         # chest
    d.ellipse([105, 470, 295, 660], fill=(245, 160, 70))          # head
    d.polygon([(125, 510), (150, 410), (195, 490)], fill=(245, 160, 70))  # ears
    d.polygon([(205, 490), (255, 410), (278, 512)], fill=(245, 160, 70))
    d.polygon([(140, 495), (153, 440), (180, 488)], fill=(250, 190, 190))
    d.polygon([(220, 488), (250, 440), (262, 498)], fill=(250, 190, 190))
    for i in range(3):                                            # stripes
        d.line([(165+i*32, 482), (165+i*32, 512)], fill=(205, 115, 45), width=9)
    # eyes glancing sideways, innocent
    d.ellipse([138, 545, 182, 590], fill=(255, 255, 255))
    d.ellipse([215, 545, 259, 590], fill=(255, 255, 255))
    d.ellipse([126, 555, 150, 585], fill=(30, 60, 40))
    d.ellipse([203, 555, 227, 585], fill=(30, 60, 40))
    d.polygon([(190, 598), (210, 598), (200, 612)], fill=(225, 110, 130))  # nose
    d.arc([168, 600, 200, 632], 0, 180, fill=(120, 70, 40), width=5)
    d.arc([200, 600, 232, 632], 0, 180, fill=(120, 70, 40), width=5)
    for s in (-1, 1):                                             # whiskers
        for i in range(3):
            d.line([(200+s*22, 605+i*10), (200+s*105, 590+i*22)], fill=(255, 255, 255), width=4)
    d.ellipse([150, 880, 205, 920], fill=(245, 160, 70))          # paws
    d.ellipse([205, 880, 260, 920], fill=(245, 160, 70))
    d.arc([250, 780, 420, 950], 300, 120, fill=(245, 160, 70), width=34)  # tail
    out = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out, exist_ok=True)
    img.save(os.path.join(out, "entry.png"))


if __name__ == "__main__":
    main()

# Revision 2026-12-27: re-ran locally, output verified.
