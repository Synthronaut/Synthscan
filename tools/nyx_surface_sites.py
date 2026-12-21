"""Convert the StarBreaker Nyx I object-container hierarchy to body-fixed km."""
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from daylight import rotate


def multiply(q, r):
    w,x,y,z = q
    a,b,c,d = r
    return (w*a-x*b-y*c-z*d, w*b+x*a+y*d-z*c, w*c-x*d+y*a+z*b, w*d+x*c-y*b+z*a)


def sites(node, origin=(0,0,0), orientation=(1,0,0,0)):
    for child in node:
        if child.tag != 'Child':
            yield from sites(child, origin, orientation)
            continue
        delta = rotate(orientation, child.get('pos','0,0,0').split(','))
        point = tuple(a+b for a,b in zip(origin,delta))
        local = tuple(map(float,child.get('rot','1,0,0,0').split(',')))
        name = re.search(r'\(([^()<>"]+)\)$', child.get('entityName',''))
        if name and child.get('class') == 'MissionLocationTemplate' and 990000 <= math.hypot(*point) <= 1020000:
            yield name[1], [round(n/1000,5) for n in point]
        yield from sites(child, point, multiply(orientation,local))


if __name__ == '__main__':
    with zipfile.ZipFile(sys.argv[1]) as archive:
        rows = list(sites(ET.fromstring(archive.read('nyx1.xml'))))
    from collections import Counter
    counts = Counter(name for name,_ in rows)
    unique = {n:p for n,p in sorted(rows) if counts[n]==1}
    if not unique:
        raise ValueError('No named surface destinations')
    (ROOT/'ui/src/data/nyx1.json').write_text(json.dumps(unique,indent=2),encoding='utf8')
    print(len(unique), 'unique Nyx I sites')
