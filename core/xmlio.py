from xml.etree import ElementTree as ET
from defusedxml import ElementTree as SafeET  # blocks XXE / entity bombs

def dumps(root, rows):
    e = ET.Element(root)
    for r in rows:
        i = ET.SubElement(e, "item")
        for k, v in r.items(): ET.SubElement(i, str(k)).text = "" if v is None else str(v)
    return '<?xml version="1.0" encoding="UTF-8"?>' + ET.tostring(e, encoding="unicode")

def loads(b):
    try: e = SafeET.fromstring(b)
    except Exception: return []
    return [{c.tag: (c.text or "") for c in i} for i in e][:5000]
