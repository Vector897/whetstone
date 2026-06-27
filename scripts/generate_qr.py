#!/usr/bin/env python3
"""Generate a QR code PNG linking to the public Whetstone URL."""
from __future__ import annotations
import argparse
from pathlib import Path

try:
    import qrcode
except ImportError:
    raise SystemExit("Install qrcode: pip install qrcode[pil]")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("url", help="Public URL to encode")
    parser.add_argument(
        "-o",
        "--output",
        default="frontend/whetstone-qr.png",
        help="Output PNG path",
    )
    args = parser.parse_args()
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=12,
        border=2,
    )
    qr.add_data(args.url.strip())
    qr.make(fit=True)
    img = qr.make_image(fill_color="#070c18", back_color="#ffffff")
    img.save(out)
    print(f"Saved QR code → {out.resolve()}")


if __name__ == "__main__":
    main()
