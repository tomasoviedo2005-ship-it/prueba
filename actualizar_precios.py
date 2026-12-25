#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Actualizador automático de precios para Night Scent Import (index.html)
Fuente: https://gianitechimport.com/data/catalog-data.js (escala mayorista x5)
"""

import argparse
import base64
import datetime as dt
import getpass
import hashlib
import hmac
import json
import math
import os
import re
import struct
import subprocess
import sys
import urllib.request

DEFAULT_URL = "https://gianitechimport.com/data/catalog-data.js"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PRIVADO_PATH = os.path.join(BASE_DIR, "index.html")
MAPPING_PATH = os.path.join(BASE_DIR, "equivalencias.json")
REPORT_PATH = os.path.join(BASE_DIR, "reporte_precios.txt")


def venta_rec(pesos: int, markup: int) -> int:
    return math.ceil((pesos + markup) / 1000) * 1000


def fmt_ars(n) -> str:
    if n is None:
        return "—"
    return "$" + f"{int(round(n)):,}".replace(",", ".")


def decrypt_prices(enc_b64: str, password: str, iterations: int) -> dict:
    raw = base64.b64decode(enc_b64)
    salt = raw[:16]
    iv = raw[16:28]
    tag = raw[28:60]
    ct = raw[60:]
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, 64)
    ek, mk = dk[:32], dk[32:64]
    calc_tag = hmac.new(mk, iv + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(calc_tag, tag):
        raise ValueError("Contraseña incorrecta (no coincide la firma HMAC).")
    pt = bytearray(len(ct))
    blocks = (len(ct) + 31) // 32
    for j in range(blocks):
        ks = hmac.new(ek, iv + struct.pack(">I", j), hashlib.sha256).digest()
        start = j * 32
        end = min(start + 32, len(ct))
        for k in range(end - start):
            pt[start + k] = ct[start + k] ^ ks[k]
    return json.loads(bytes(pt).decode("utf-8"))


def encrypt_prices(prices_obj: dict, password: str, iterations: int) -> str:
    pt = json.dumps(prices_obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    salt = os.urandom(16)
    iv = os.urandom(12)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, 64)
    ek, mk = dk[:32], dk[32:64]
    ct = bytearray(len(pt))
    blocks = (len(pt) + 31) // 32
    for j in range(blocks):
        ks = hmac.new(ek, iv + struct.pack(">I", j), hashlib.sha256).digest()
        start = j * 32
        end = min(start + 32, len(pt))
        for k in range(end - start):
            ct[start + k] = pt[start + k] ^ ks[k]
    ct_bytes = bytes(ct)
    tag = hmac.new(mk, iv + ct_bytes, hashlib.sha256).digest()
    return base64.b64encode(salt + iv + tag + ct_bytes).decode("ascii")


def fetch_catalog(source: str) -> list:
    if os.path.isfile(source):
        with open(source, "r", encoding="utf-8") as f:
            text = f.read()
    else:
        req = urllib.request.Request(
            source,
            headers={"User-Agent": "NightScentPriceUpdater/1.0 (+github-pages)"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = resp.read().decode("utf-8")
    m = re.search(r"window\.GIANT_PRODUCTS\s*=\s*(\[.*\])\s*;?", text, re.S)
    if not m:
        raise RuntimeError("No se encontró window.GIANT_PRODUCTS en los datos del proveedor.")
    return json.loads(m.group(1))


def load_privado(path: str):
    with open(path, "r", encoding="utf-8") as f:
        html_text = f.read()
    m_enc = re.search(r'var ENC="([^"]+)"', html_text)
    m_iter = re.search(r"ITER=(\d+)", html_text)
    m_mk = re.search(r"MARKUP=(\d+)", html_text)
    if not m_enc or not m_iter:
        raise RuntimeError("No se encontró el bloque cifrado ENC/ITER en privado.html.")
    return html_text, m_enc.group(1), int(m_iter.group(1)), int(m_mk.group(1)) if m_mk else 10000


def main():
    parser = argparse.ArgumentParser(description="Actualiza precios de index.html desde Gianitech Import.")
    parser.add_argument("--source", default=DEFAULT_URL, help="URL o archivo local de catalog-data.js")
    parser.add_argument("--privado", default=PRIVADO_PATH, help="Ruta a index.html")
    parser.add_argument("--mapping", default=MAPPING_PATH, help="Ruta a equivalencias.json")
    parser.add_argument("--escala", default=None, help="Escala mayorista (default: la de equivalencias.json, '5')")
    parser.add_argument("--dry-run", action="store_true", help="Simular sin guardar cambios en index.html")
    parser.add_argument("--no-password", action="store_true", help="Solo usable con --dry-run: consultar precios sin descifrar index.html")
    parser.add_argument("--yes", action="store_true", help="Guardar sin pedir confirmación interactiva")
    parser.add_argument("--push", action="store_true", help="Hacer git commit y git push si hubo cambios")
    args = parser.parse_args()

    if args.no_password and not args.dry_run:
        print("Error: --no-password solo puede usarse junto con --dry-run.", file=sys.stderr)
        return 2

    with open(args.mapping, "r", encoding="utf-8") as f:
        mapping_data = json.load(f)
    escala = str(args.escala or mapping_data.get("escala", "5"))
    productos_map = mapping_data["productos"]

    html_text, enc_b64, iterations, markup = load_privado(args.privado)
    print(f"Cargado {args.privado} (ITER={iterations}, MARKUP={fmt_ars(markup)}, escala=x{escala}).")

    print(f"Descargando catálogo del proveedor: {args.source} ...")
    supplier_list = fetch_catalog(args.source)
    supplier_by_id = {p["id"]: p for p in supplier_list if "id" in p}
    print(f"Proveedor: {len(supplier_list)} productos obtenidos.")

    password = None
    old_prices = {}
    if not args.no_password:
        password = os.environ.get("NIGHT_SCENT_PASSWORD", "").strip()
        if not password:
            password = getpass.getpass("Ingresá tu contraseña admin: ").strip()
        if not password:
            print("Error: contraseña vacía.", file=sys.stderr)
            return 2
        print("Descifrando precios actuales...")
        old_prices = decrypt_prices(enc_b64, password, iterations)
        print(f"Precios actuales descifrados: {len(old_prices)} productos.")

    new_prices = json.loads(json.dumps(old_prices))
    cambios = []
    sin_precio = []
    sin_cambio = 0

    for ns_name, info in productos_map.items():
        pid = info["id"]
        sup = supplier_by_id.get(pid)
        if not sup:
            sin_precio.append((ns_name, f"ID no encontrado en proveedor: {pid}"))
            continue
        wholesale = sup.get("wholesale") or {}
        nuevo_pesos = wholesale.get(escala)
        if nuevo_pesos is None:
            sin_precio.append((ns_name, f"Sin precio x{escala} en proveedor ({sup.get('name')})"))
            continue
        nuevo_pesos = int(round(nuevo_pesos))

        prev = old_prices.get(ns_name)
        viejo_pesos = prev.get("pesos") if isinstance(prev, dict) else None
        if viejo_pesos == nuevo_pesos:
            sin_cambio += 1
        else:
            cambios.append((ns_name, viejo_pesos, nuevo_pesos, sup.get("name", pid)))
            entry = dict(prev) if isinstance(prev, dict) else {}
            entry["pesos"] = nuevo_pesos
            new_prices[ns_name] = entry

    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"Reporte Night Scent Import — {now_str}",
        f"Fuente: {args.source} (mayorista x{escala})",
        f"Regla de venta: compra + {fmt_ars(markup)} redondeado arriba al próximo mil",
        f"Sin cambios: {sin_cambio} | Cambios: {len(cambios)} | Sin precio/ID: {len(sin_precio)}",
        "",
    ]

    if cambios:
        lines.append("=== CAMBIOS DE PRECIO ===")
        for ns_name, old_p, new_p, sup_name in sorted(cambios, key=lambda x: x[0].lower()):
            diff_str = ""
            if old_p is not None:
                diff = new_p - old_p
                sign = "+" if diff > 0 else ""
                diff_str = f" ({sign}{fmt_ars(diff)})"
            venta = venta_rec(new_p, markup)
            lines.append(
                f"  {ns_name}: {fmt_ars(old_p)} -> {fmt_ars(new_p)}{diff_str} | venta rec: {fmt_ars(venta)}"
            )
    else:
        lines.append("No hubo cambios de precio.")

    if sin_precio:
        lines.append("")
        lines.append("=== AVISOS (sin actualizar) ===")
        for ns_name, reason in sin_precio:
            lines.append(f"  - {ns_name}: {reason}")

    report_text = "\n".join(lines)
    print("\n" + report_text + "\n")

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write(report_text + "\n")

    if args.dry_run:
        print("Modo --dry-run: no se modificó index.html.")
        return 0

    venta = {
        n: venta_rec(v["pesos"], markup)
        for n, v in new_prices.items()
        if n in productos_map and v.get("pesos") is not None
    }
    venta_js = "var VENTA=" + json.dumps(venta, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + ";"
    m_venta = re.search(r"var VENTA=\{.*?\};", html_text)
    if not m_venta:
        raise RuntimeError("No se encontró var VENTA en index.html.")

    if not cambios and m_venta.group(0) == venta_js:
        print("Todos los precios ya están al día. No hace falta modificar index.html.")
        return 0

    if not args.yes:
        ans = input(f"¿Guardar {len(cambios)} cambio(s) en {args.privado}? [s/N]: ").strip().lower()
        if ans not in ("s", "si", "sí", "y", "yes"):
            print("Cancelado. No se modificó index.html.")
            return 0

    print("Cifrando precios actualizados...")
    new_enc = encrypt_prices(new_prices, password, iterations)
    # Double-check round trip before writing
    check = decrypt_prices(new_enc, password, iterations)
    if check != new_prices:
        raise RuntimeError("Error interno de verificación al re-cifrar.")

    updated_html = re.sub(
        r'var ENC="[^"]+"',
        f'var ENC="{new_enc}"',
        html_text,
        count=1,
    )
    if updated_html == html_text:
        raise RuntimeError("No se pudo reemplazar var ENC en index.html.")
    updated_html = updated_html.replace(m_venta.group(0), venta_js, 1)

    with open(args.privado, "w", encoding="utf-8") as f:
        f.write(updated_html)
    print(f"¡Listo! Se actualizó {args.privado} con {len(cambios)} cambio(s).")
    print(f"Reporte guardado en {REPORT_PATH}")

    if args.push:
        print("Subiendo cambios a GitHub...")
        subprocess.run(["git", "add", os.path.basename(args.privado)], cwd=BASE_DIR, check=True)
        msg = f"Actualizar precios desde Gianitech x{escala} ({dt.datetime.now().strftime('%Y-%m-%d')})"
        subprocess.run(["git", "commit", "-m", msg], cwd=BASE_DIR, check=True)
        subprocess.run(["git", "push"], cwd=BASE_DIR, check=True)
        print("¡Subido a GitHub!")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
