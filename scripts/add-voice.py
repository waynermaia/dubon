#!/usr/bin/env python3
"""Load an RVC voice model into the voice converter so it shows up in Dubon's menu.

    scripts/add-voice.py my-voice.pth --index my-voice.index --name "My voice"

The model is copied into the first free slot of the converter (or --slot N). The converter
must be installed (scripts/setup-converter.sh); it is started if it is not running.

A .pth file is a Python pickle and can run code when loaded. Only add models you trust.
"""
import argparse
import json
import os
import sys
import urllib.request
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))
import dubon_engine as engine  # noqa: E402

CHUNK = 1 << 20


def post(url, path, fields, files=None):
    b = uuid.uuid4().hex
    body = b""
    for k, v in fields.items():
        body += ('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, k, v)).encode()
    for k, (filename, data) in (files or {}).items():
        body += ('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\n'
                 'Content-Type: application/octet-stream\r\n\r\n' % (b, k, filename)).encode() + data + b"\r\n"
    body += ("--%s--\r\n" % b).encode()
    req = urllib.request.Request(url + path, data=body, headers={"Content-Type": "multipart/form-data; boundary=" + b})
    return engine.opener.open(req, timeout=600).read().decode()


def upload(url, path):
    name = os.path.basename(path)
    size = os.path.getsize(path)
    n = max(1, (size + CHUNK - 1) // CHUNK)
    with open(path, "rb") as f:
        for i in range(n):
            post(url, "/upload_file", {"filename": "%s_%d" % (name, i)}, {"file": ("blob", f.read(CHUNK))})
            print("\r  uploading %s: %d%%" % (name, (i + 1) * 100 // n), end="", flush=True)
    print()
    post(url, "/concat_uploaded_file", {"filename": name, "filenameChunkNum": str(n)})
    return name


def main():
    ap = argparse.ArgumentParser(description="Load an RVC voice model into the converter Dubon uses.")
    ap.add_argument("model", help="RVC model file (.pth or .onnx)")
    ap.add_argument("--index", help="matching .index file (optional, improves similarity)")
    ap.add_argument("--name", help="name shown in Dubon's menu (default: the file name)")
    ap.add_argument("--slot", type=int, help="converter slot to use (default: first free one)")
    args = ap.parse_args()
    for p in (args.model, args.index):
        if p and not os.path.isfile(p):
            sys.exit("file not found: " + p)

    cfg = engine.config()
    url = engine.ensure_converter(cfg)
    slots = (engine.converter_info(url, timeout=10) or {}).get("modelSlots", [])
    slot = args.slot
    if slot is None:
        slot = next((s["slotIndex"] for s in slots if not s.get("modelFile")), None)
        if slot is None:
            sys.exit("no free slot in the converter; pass --slot N to replace one")

    files = [{"name": upload(url, args.model), "kind": "rvcModel", "dir": ""}]
    if args.index:
        files.append({"name": upload(url, args.index), "kind": "rvcIndex", "dir": ""})
    params = {"voiceChangerType": "RVC", "slot": slot, "isSampleMode": False, "sampleId": "", "files": files, "params": {}}
    post(url, "/load_model", {"slot": str(slot), "isHalf": "false", "params": json.dumps(params)})

    name = args.name or os.path.splitext(os.path.basename(args.model))[0]
    saved = engine.load_json(engine.CONFIG_FILE)
    saved.setdefault("voice_names", {})[str(slot)] = name
    engine.save_json(engine.CONFIG_FILE, saved)
    print('added "%s" in slot %d. It appears in Dubon\'s menu within a few seconds.' % (name, slot))


if __name__ == "__main__":
    main()
