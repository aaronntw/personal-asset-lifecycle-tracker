"""Render the source hexagon/check brand mark to PNG using only the standard library."""
import struct
import zlib
from pathlib import Path


def distance(px, py, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    t = max(0, min(1, ((px-a[0])*dx+(py-a[1])*dy)/(dx*dx+dy*dy)))
    return ((px-a[0]-t*dx)**2+(py-a[1]-t*dy)**2)**.5


def render(size):
    points = [(131,306),(131,206),(256,133),(381,206),(381,306),(256,379),(131,306)]
    lines = list(zip(points, points[1:])) + [((191,255),(237,301)),((237,301),(326,205))]
    data=bytearray()
    for y in range(size):
        data.append(0)
        for x in range(size):
            near=min(distance((x+.5)*512/size,(y+.5)*512/size,a,b) for a,b in lines)
            data.extend((181,243,106) if near < 13.5 else (20,43,43))
    def chunk(kind, value):
        return struct.pack('!I',len(value))+kind+value+struct.pack('!I',zlib.crc32(kind+value)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',size,size,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(data))+chunk(b'IEND',b'')


if __name__ == '__main__':
    root=Path(__file__).resolve().parents[1]/'frontend'/'public'
    for size in (192,512):
        (root/f'icon-{size}.png').write_bytes(render(size))
