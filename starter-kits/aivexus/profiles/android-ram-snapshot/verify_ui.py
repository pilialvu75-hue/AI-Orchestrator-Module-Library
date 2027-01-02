"""Read the exact app-owned UI nodes in the emulator smoke, not private app data."""
import re
import sys
import xml.etree.ElementTree as ET

path, package, mode = sys.argv[1:]
labels = ("Check RAM", "Controlla RAM", "Vérifier la RAM", "Comprobar RAM")
ready_labels = ("Application ready", "Applicazione pronta", "Application prête", "Aplicación lista")
for node in ET.parse(path).iter("node"):
    if node.get("package") != package:
        continue
    label = node.get("text", "") or node.get("content-desc", "")
    if mode == "ready" and label in ready_labels:
        print("READY")
        break
    if mode == "button" and label in labels and node.get("enabled") == "true":
        x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds", "")))
        if x2 > x1 and y2 > y1:
            print((x1 + x2) // 2, (y1 + y2) // 2)
            break
    elif mode == "reading":
        reading = re.search(r"(?:Available RAM|RAM disponibile|RAM disponible): (\d+) / (\d+) MiB", label)
        if reading and 0 <= int(reading[1]) <= int(reading[2]) and int(reading[2]) > 0:
            print("RAM_SNAPSHOT_NATIVE_READING", reading[1], reading[2])
            break
else:
    raise SystemExit(1)
