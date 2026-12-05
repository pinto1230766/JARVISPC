"""
Plugin Jarvis — Moteur de Factures, Devis et Propositions PDF 100 % local.
Inspiré du "Invoice Engine" :
- Calculs arithmétiques garantis en Python (Decimal, jamais confiés au LLM).
- Numérotation séquentielle persistante (INV-YYYY-001, QUO-YYYY-001, PRO-YYYY-001) dans ledger.jsonl.
- Rendu HTML A4 autonome (zéro CDN externe) converti en PDF via Chrome/Edge headless local.
"""

from __future__ import annotations

import datetime
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
INVOICES_DIR = PROJECT_ROOT / "documents" / "factures"
LEDGER_PATH = INVOICES_DIR / "ledger.jsonl"

ROUTING_KEYWORDS = [
    "facture",
    "factures",
    "devis",
    "proposition",
    "invoice",
    "quote",
    "pdf client",
    "facturer",
    "registre factures",
]

_PREFIX_MAP = {
    "facture": ("INV", "FACTURE"),
    "invoice": ("INV", "FACTURE"),
    "devis": ("QUO", "DEVIS"),
    "quote": ("QUO", "DEVIS"),
    "proposition": ("PRO", "PROPOSITION COMMERCIALE"),
    "proposal": ("PRO", "PROPOSITION COMMERCIALE"),
}


def _d2(val: Any) -> Decimal:
    try:
        return Decimal(str(val).replace(",", ".").strip()).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except Exception:
        return Decimal("0.00")


def _fmt_money(amount: Decimal, currency: str = "€") -> str:
    s = f"{amount:,.2f}".replace(",", " ").replace(".", ",")
    return f"{s} {currency}"


def _find_headless_browser() -> str | None:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    for name in ("chrome", "google-chrome", "msedge", "chromium"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _read_ledger() -> list[dict[str, Any]]:
    if not LEDGER_PATH.is_file():
        return []
    entries: list[dict[str, Any]] = []
    for line in LEDGER_PATH.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                entries.append(obj)
        except Exception:
            continue
    return entries


def _next_doc_number(prefix: str, year: int) -> str:
    pat = re.compile(rf"^{re.escape(prefix)}-{year}-(\d+)$")
    max_seq = 0
    for entry in _read_ledger():
        num = str(entry.get("number") or "")
        m = pat.match(num)
        if m:
            max_seq = max(max_seq, int(m.group(1)))
    return f"{prefix}-{year}-{max_seq + 1:03d}"


def _compute_invoice_totals(
    items: list[dict[str, Any]],
    tax_rate: Any = 0,
    discount_percent: Any = 0,
) -> dict[str, Any]:
    """Recalcule intégralement lignes, sous-total HT, remise, TVA et total TTC en Decimal."""
    computed_items: list[dict[str, Any]] = []
    subtotal = Decimal("0.00")

    for raw in items:
        if not isinstance(raw, dict):
            continue
        desc = str(raw.get("description") or raw.get("label") or "Prestation").strip()
        qty = _d2(raw.get("quantity", 1))
        if qty <= Decimal("0.00"):
            qty = Decimal("1.00")
        unit_price = _d2(raw.get("unit_price", raw.get("price", 0)))
        line_total = (qty * unit_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        subtotal += line_total
        computed_items.append(
            {
                "description": desc,
                "quantity": float(qty),
                "unit_price": float(unit_price),
                "line_total": float(line_total),
                "_qty": qty,
                "_unit": unit_price,
                "_total": line_total,
            }
        )

    disc_pct = max(Decimal("0.00"), min(Decimal("100.00"), _d2(discount_percent)))
    discount_amount = (subtotal * disc_pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    net_ht = (subtotal - discount_amount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    tva_pct = max(Decimal("0.00"), min(Decimal("100.00"), _d2(tax_rate)))
    tax_amount = (net_ht * tva_pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total_ttc = (net_ht + tax_amount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "items": computed_items,
        "subtotal_ht": subtotal,
        "discount_percent": disc_pct,
        "discount_amount": discount_amount,
        "net_ht": net_ht,
        "tax_rate": tva_pct,
        "tax_amount": tax_amount,
        "total_ttc": total_ttc,
    }


def _render_invoice_html(
    *,
    doc_number: str,
    doc_title: str,
    issue_date: str,
    due_date: str,
    sender_name: str,
    sender_details: str,
    client_name: str,
    client_address: str,
    totals: dict[str, Any],
    currency: str,
    notes: str,
) -> str:
    rows_html = []
    for it in totals["items"]:
        qty_str = f"{it['_qty']:.2f}".rstrip("0").rstrip(".")
        rows_html.append(
            "<tr>"
            f"<td class='desc'>{html.escape(it['description'])}</td>"
            f"<td class='num'>{html.escape(qty_str)}</td>"
            f"<td class='num'>{html.escape(_fmt_money(it['_unit'], currency))}</td>"
            f"<td class='num strong'>{html.escape(_fmt_money(it['_total'], currency))}</td>"
            "</tr>"
        )

    discount_row = ""
    if totals["discount_amount"] > Decimal("0.00"):
        discount_row = (
            f"<tr><td>Remise ({totals['discount_percent']} %)</td>"
            f"<td class='num'>- {html.escape(_fmt_money(totals['discount_amount'], currency))}</td></tr>"
        )

    tva_label = f"TVA ({totals['tax_rate']} %)" if totals["tax_rate"] > Decimal("0.00") else "TVA non applicable (0 %)"
    notes_block = ""
    if notes.strip():
        notes_block = f"<div class='notes'><h3>Notes & conditions</h3><p>{html.escape(notes).replace(chr(10), '<br>')}</p></div>"

    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>{html.escape(doc_number)}</title>
<style>
  @page {{ size: A4; margin: 18mm; }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    color: #0f172a;
    margin: 0;
    padding: 0;
    font-size: 13px;
    line-height: 1.5;
  }}
  .header {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    border-bottom: 2px solid #0284c7;
    padding-bottom: 16px;
    margin-bottom: 24px;
  }}
  .brand h1 {{
    margin: 0 0 4px 0;
    font-size: 24px;
    letter-spacing: 0.04em;
    color: #0284c7;
  }}
  .brand .meta {{ color: #475569; font-size: 12px; }}
  .doc-box {{ text-align: right; }}
  .doc-box .num {{ font-size: 18px; font-weight: 700; color: #0f172a; }}
  .doc-box .dates {{ color: #475569; font-size: 12px; margin-top: 4px; }}
  .parties {{
    display: flex;
    justify-content: space-between;
    gap: 24px;
    margin-bottom: 28px;
  }}
  .party {{
    flex: 1;
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    padding: 12px 14px;
  }}
  .party h2 {{
    margin: 0 0 6px 0;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: #64748b;
  }}
  .party .name {{ font-weight: 700; font-size: 14px; margin-bottom: 2px; }}
  table.items {{
    width: 100%;
    border-collapse: collapse;
    margin-bottom: 22px;
  }}
  table.items th {{
    background: #0f172a;
    color: #f8fafc;
    text-align: left;
    padding: 10px 12px;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
  }}
  table.items th.num, table.items td.num {{ text-align: right; white-space: nowrap; }}
  table.items td {{
    padding: 10px 12px;
    border-bottom: 1px solid #e2e8f0;
  }}
  table.items td.strong {{ font-weight: 600; }}
  .totals-wrap {{
    display: flex;
    justify-content: flex-end;
    margin-bottom: 24px;
  }}
  table.totals {{
    width: 280px;
    border-collapse: collapse;
  }}
  table.totals td {{
    padding: 6px 8px;
    border-bottom: 1px solid #e2e8f0;
  }}
  table.totals tr.grand td {{
    border-top: 2px solid #0284c7;
    border-bottom: none;
    font-size: 15px;
    font-weight: 700;
    color: #0284c7;
    padding-top: 10px;
  }}
  .notes {{
    background: #f8fafc;
    border-left: 3px solid #0284c7;
    padding: 10px 14px;
    border-radius: 4px;
    margin-bottom: 20px;
  }}
  .notes h3 {{ margin: 0 0 4px 0; font-size: 12px; color: #334155; }}
  .notes p {{ margin: 0; color: #475569; font-size: 12px; }}
  .footer {{
    margin-top: 32px;
    text-align: center;
    font-size: 11px;
    color: #94a3b8;
    border-top: 1px solid #e2e8f0;
    padding-top: 10px;
  }}
</style>
</head>
<body>
  <div class="header">
    <div class="brand">
      <h1>{html.escape(doc_title)}</h1>
      <div class="meta">Généré localement par J.A.R.V.I.S</div>
    </div>
    <div class="doc-box">
      <div class="num">{html.escape(doc_number)}</div>
      <div class="dates">
        Date d'émission : {html.escape(issue_date)}<br>
        Échéance / validité : {html.escape(due_date)}
      </div>
    </div>
  </div>

  <div class="parties">
    <div class="party">
      <h2>Émetteur</h2>
      <div class="name">{html.escape(sender_name)}</div>
      <div>{html.escape(sender_details).replace(chr(10), '<br>')}</div>
    </div>
    <div class="party">
      <h2>Client</h2>
      <div class="name">{html.escape(client_name)}</div>
      <div>{html.escape(client_address).replace(chr(10), '<br>')}</div>
    </div>
  </div>

  <table class="items">
    <thead>
      <tr>
        <th>Description</th>
        <th class="num">Qté</th>
        <th class="num">Prix unitaire HT</th>
        <th class="num">Total HT</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows_html)}
    </tbody>
  </table>

  <div class="totals-wrap">
    <table class="totals">
      <tr><td>Sous-total HT</td><td class="num">{html.escape(_fmt_money(totals['subtotal_ht'], currency))}</td></tr>
      {discount_row}
      <tr><td>Net HT</td><td class="num">{html.escape(_fmt_money(totals['net_ht'], currency))}</td></tr>
      <tr><td>{html.escape(tva_label)}</td><td class="num">{html.escape(_fmt_money(totals['tax_amount'], currency))}</td></tr>
      <tr class="grand"><td>Total TTC</td><td class="num">{html.escape(_fmt_money(totals['total_ttc'], currency))}</td></tr>
    </table>
  </div>

  {notes_block}

  <div class="footer">
    Document {html.escape(doc_number)} — Calculs vérifiés en précision décimale exacte.
  </div>
</body>
</html>
"""


def _html_to_pdf(html_content: str, pdf_path: Path) -> tuple[bool, str]:
    browser = _find_headless_browser()
    if not browser:
        return False, "Aucun navigateur Chrome ou Edge trouvé pour la génération PDF."

    with tempfile.TemporaryDirectory(prefix="jarvis_inv_") as tmp_dir:
        html_file = Path(tmp_dir) / "doc.html"
        profile_dir = Path(tmp_dir) / "profile"
        html_file.write_text(html_content, encoding="utf-8")
        file_url = html_file.as_uri()
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--no-pdf-header-footer",
            f"--user-data-dir={str(profile_dir)}",
            f"--print-to-pdf={str(pdf_path)}",
            file_url,
        ]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            res = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=30,
                creationflags=creationflags,
            )
            if pdf_path.is_file() and pdf_path.stat().st_size > 500:
                return True, Path(browser).name
            err = res.stderr.decode("utf-8", errors="replace").strip()[:250]
            return False, f"Échec export PDF ({Path(browser).name}, rc={res.returncode}): {err}"
        except Exception as exc:
            return False, f"Exception export PDF : {exc}"


def _exec_create_invoice_pdf(args: dict[str, Any]) -> dict[str, Any]:
    raw_type = str(args.get("doc_type") or "facture").strip().lower()
    prefix, doc_title = _PREFIX_MAP.get(raw_type, ("INV", "FACTURE"))

    client_name = str(args.get("client_name") or "").strip()
    if not client_name:
        return {"ok": False, "error": "Le champ 'client_name' est requis."}

    items = args.get("items")
    if not isinstance(items, list) or not items:
        return {"ok": False, "error": "Le champ 'items' doit être une liste non vide de prestations."}

    sender_name = str(args.get("sender_name") or "Francis").strip()
    sender_details = str(args.get("sender_details") or "France").strip()
    client_address = str(args.get("client_address") or "").strip()
    currency = str(args.get("currency") or "€").strip() or "€"
    tax_rate = args.get("tax_rate", 0)
    discount_percent = args.get("discount_percent", 0)
    notes = str(args.get("notes") or "Paiement à réception par virement bancaire.").strip()
    due_days = max(0, min(365, int(args.get("due_days", 30))))

    now = datetime.date.today()
    due = now + datetime.timedelta(days=due_days)
    INVOICES_DIR.mkdir(parents=True, exist_ok=True)
    doc_number = _next_doc_number(prefix, now.year)

    totals = _compute_invoice_totals(items, tax_rate=tax_rate, discount_percent=discount_percent)
    if not totals["items"]:
        return {"ok": False, "error": "Aucune ligne de prestation valide."}

    html_doc = _render_invoice_html(
        doc_number=doc_number,
        doc_title=doc_title,
        issue_date=now.strftime("%d/%m/%Y"),
        due_date=due.strftime("%d/%m/%Y"),
        sender_name=sender_name,
        sender_details=sender_details,
        client_name=client_name,
        client_address=client_address,
        totals=totals,
        currency=currency,
        notes=notes,
    )

    safe_client = re.sub(r"[^a-zA-Z0-9_-]+", "_", client_name).strip("_")[:32] or "client"
    pdf_path = INVOICES_DIR / f"{doc_number}_{safe_client}.pdf"
    ok_pdf, engine_info = _html_to_pdf(html_doc, pdf_path)
    if not ok_pdf:
        return {"ok": False, "error": engine_info}

    clean_items = [
        {
            "description": it["description"],
            "quantity": it["quantity"],
            "unit_price": it["unit_price"],
            "line_total": it["line_total"],
        }
        for it in totals["items"]
    ]
    record = {
        "number": doc_number,
        "doc_type": raw_type,
        "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "issue_date": now.isoformat(),
        "due_date": due.isoformat(),
        "sender_name": sender_name,
        "client_name": client_name,
        "currency": currency,
        "items": clean_items,
        "subtotal_ht": float(totals["subtotal_ht"]),
        "discount_percent": float(totals["discount_percent"]),
        "discount_amount": float(totals["discount_amount"]),
        "net_ht": float(totals["net_ht"]),
        "tax_rate": float(totals["tax_rate"]),
        "tax_amount": float(totals["tax_amount"]),
        "total_ttc": float(totals["total_ttc"]),
        "pdf_path": str(pdf_path),
    }
    with LEDGER_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    return {
        "ok": True,
        "number": doc_number,
        "doc_type": doc_title,
        "client_name": client_name,
        "total_ht": _fmt_money(totals["net_ht"], currency),
        "tax_amount": _fmt_money(totals["tax_amount"], currency),
        "total_ttc": _fmt_money(totals["total_ttc"], currency),
        "pdf_path": str(pdf_path),
        "pdf_bytes": pdf_path.stat().st_size,
        "engine": engine_info,
    }


def _exec_list_invoices(args: dict[str, Any]) -> dict[str, Any]:
    limit = max(1, min(100, int(args.get("limit", 20))))
    doc_filter = str(args.get("doc_type") or "").strip().lower()
    entries = _read_ledger()
    if doc_filter:
        entries = [e for e in entries if str(e.get("doc_type") or "").lower() == doc_filter]
    recent = list(reversed(entries))[:limit]
    return {
        "ok": True,
        "count": len(recent),
        "total_in_ledger": len(entries),
        "ledger_path": str(LEDGER_PATH),
        "documents": [
            {
                "number": e.get("number"),
                "doc_type": e.get("doc_type"),
                "issue_date": e.get("issue_date"),
                "client_name": e.get("client_name"),
                "total_ttc": f"{e.get('total_ttc', 0):.2f} {e.get('currency', '€')}",
                "pdf_path": e.get("pdf_path"),
                "exists": bool(e.get("pdf_path") and Path(e["pdf_path"]).is_file()),
            }
            for e in recent
        ],
    }


TOOLS = [
    {
        "name": "create_invoice_pdf",
        "description": (
            "Génère une facture (INV), un devis (QUO) ou une proposition commerciale (PRO) au format PDF "
            "100 % localement avec recalcul mathématique garanti en Python et numérotation séquentielle."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "doc_type": {
                    "type": "string",
                    "enum": ["facture", "devis", "proposition"],
                    "description": "Type de document : facture (INV), devis (QUO) ou proposition (PRO).",
                },
                "client_name": {"type": "string", "description": "Nom du client ou de l'entreprise."},
                "client_address": {"type": "string", "description": "Adresse ou coordonnées du client (optionnel)."},
                "sender_name": {"type": "string", "description": "Nom de l'émetteur (défaut: Francis)."},
                "sender_details": {"type": "string", "description": "Coordonnées/SIRET de l'émetteur (optionnel)."},
                "items": {
                    "type": "array",
                    "description": "Liste des lignes de prestation.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "description": {"type": "string"},
                            "quantity": {"type": "number"},
                            "unit_price": {"type": "number"},
                        },
                        "required": ["description", "unit_price"],
                    },
                },
                "tax_rate": {"type": "number", "description": "Taux de TVA en pourcentage (ex: 20 ou 0)."},
                "discount_percent": {"type": "number", "description": "Remise globale en pourcentage (défaut: 0)."},
                "currency": {"type": "string", "description": "Devise (défaut: €)."},
                "due_days": {"type": "integer", "description": "Nombre de jours avant échéance (défaut: 30)."},
                "notes": {"type": "string", "description": "Conditions de règlement ou notes."},
            },
            "required": ["client_name", "items"],
        },
        "requires_write": True,
        "execute": _exec_create_invoice_pdf,
    },
    {
        "name": "list_invoices",
        "description": "Liste les factures, devis et propositions PDF déjà générés dans le registre local.",
        "parameters": {
            "type": "object",
            "properties": {
                "doc_type": {"type": "string", "description": "Filtrer par type (facture, devis, proposition)."},
                "limit": {"type": "integer", "description": "Nombre maximal de résultats (défaut: 20)."},
            },
        },
        "execute": _exec_list_invoices,
    },
]
