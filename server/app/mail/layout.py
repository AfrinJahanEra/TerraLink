"""The branded email body: tables and inline styles only, so it looks the same in Gmail, Outlook and phone mail apps.
A port of app/src/store/automation/emailLayout.js, so an email from the server looks like the ones the app used to send.

`render_email(...)` returns the HTML and the plain-text version (what mail apps show when they cannot render HTML)."""

from html import escape as _escape

BRAND = "#1e4f53"
ACCENT = "#16a34a"
INK = "#0f172a"
MUTED = "#64748b"
RULE = "#e2e8f0"
DEFAULT_FOOTER = "You are receiving this because you are part of a TerraLink monitoring team."


def esc(value) -> str:
    return _escape("" if value is None else str(value), quote=True)


def _paragraphs(text: str | None) -> str:
    blocks = [block for block in (text or "").replace("\r\n", "\n").split("\n\n") if block.strip()]
    style = f"margin:0 0 14px;font-size:14px;line-height:22px;color:{INK}"
    return "".join(f'<p style="{style}">{esc(block).replace(chr(10), "<br>")}</p>' for block in blocks)


def _safe_url(url: str) -> str:
    """Only web links go in an email button; anything else (javascript:, data:) becomes an empty link."""
    return url if url.startswith(("https://", "http://")) else ""


def render_email(
    *,
    title: str,
    greeting: str = "",
    intro: str = "",
    eyebrow: str = "TerraLink",
    preheader: str = "",
    rows: list[tuple[str, object]] | None = None,
    note: str = "",
    note_title: str = "",
    button: dict | None = None,
    links: list[dict] | None = None,
    footer: str | None = None,
) -> tuple[str, str]:
    shown = [(label, value) for label, value in (rows or []) if value not in (None, "")]
    detail_rows = "".join(
        f"""
          <tr>
            <td style="padding:10px 16px;font-size:12px;color:{MUTED};width:132px;vertical-align:top;{"border-top:1px solid " + RULE + ";" if i else ""}">{esc(label)}</td>
            <td style="padding:10px 16px;font-size:13px;color:{INK};font-weight:600;vertical-align:top;{"border-top:1px solid " + RULE + ";" if i else ""}">{esc(value)}</td>
          </tr>"""
        for i, (label, value) in enumerate(shown)
    )
    button_html = ""
    if button:
        caption = (
            f'<p style="margin:10px 0 0;font-size:12px;color:{MUTED}">{esc(button["caption"])}</p>'
            if button.get("caption")
            else ""
        )
        button_html = f"""
      <tr><td style="padding:6px 32px 8px">
        <table role="presentation" cellpadding="0" cellspacing="0"><tr><td style="border-radius:8px;background:{button.get("color", ACCENT)}">
          <a href="{esc(_safe_url(button["url"]))}" style="display:inline-block;padding:13px 26px;font-size:14px;font-weight:700;color:#ffffff;text-decoration:none;border-radius:8px">{esc(button["label"])}</a>
        </td></tr></table>
        {caption}
      </td></tr>"""
    links_html = ""
    if links:
        anchors = "".join(
            f'<a href="{esc(_safe_url(link["url"]))}" style="color:{BRAND};font-weight:600;text-decoration:none;margin-right:18px">{esc(link["label"])} &rarr;</a>'
            for link in links
        )
        links_html = f'\n      <tr><td style="padding:12px 32px 4px;font-size:13px">{anchors}</td></tr>'
    note_html = ""
    if note:
        heading = (
            f'<div style="font-size:11px;font-weight:700;letter-spacing:1px;text-transform:uppercase;color:{BRAND};margin-bottom:4px">{esc(note_title)}</div>'
            if note_title
            else ""
        )
        note_html = f"""<tr><td style="padding:0 32px 18px">
          <div style="border-left:3px solid {BRAND};background:#effaf9;padding:12px 16px;border-radius:0 8px 8px 0">
            {heading}
            <div style="font-size:13px;line-height:20px;color:{INK}">{esc(note).replace(chr(10), "<br>")}</div>
          </div>
        </td></tr>"""
    details_html = (
        f"""<tr><td style="padding:4px 32px 18px">
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid {RULE};border-radius:10px;background:#f8fafc">{detail_rows}
          </table>
        </td></tr>"""
        if detail_rows
        else ""
    )
    greeting_html = f'<p style="margin:0 0 14px;font-size:14px;color:{INK}">{esc(greeting)}</p>' if greeting else ""

    html = f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title></head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:Arial,Helvetica,sans-serif">
  <span style="display:none;max-height:0;overflow:hidden;opacity:0">{esc(preheader)}</span>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f1f5f9;padding:28px 12px">
    <tr><td align="center">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#ffffff;border-radius:14px;overflow:hidden;border:1px solid {RULE}">
        <tr><td style="background:{BRAND};padding:22px 32px">
          <div style="font-size:19px;font-weight:700;color:#ffffff;letter-spacing:.2px">TerraLink</div>
          <div style="font-size:10px;letter-spacing:2px;color:#bfe4e2;margin-top:3px">WETLAND MONITORING WORKSPACE</div>
        </td></tr>
        <tr><td style="padding:28px 32px 6px">
          <div style="font-size:11px;font-weight:700;letter-spacing:1.4px;text-transform:uppercase;color:{ACCENT}">{esc(eyebrow)}</div>
          <h1 style="margin:8px 0 18px;font-size:21px;line-height:28px;color:{INK}">{esc(title)}</h1>
          {greeting_html}
          {_paragraphs(intro)}
        </td></tr>
        {details_html}
        {note_html}
        {button_html}
        {links_html}
        <tr><td style="padding:22px 32px 26px">
          <p style="margin:0;padding-top:16px;border-top:1px solid {RULE};font-size:11px;line-height:17px;color:{MUTED}">{esc(footer if footer is not None else DEFAULT_FOOTER)}</p>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body></html>"""

    parts = [
        title,
        greeting,
        intro,
        "\n".join(f"{label}: {value}" for label, value in shown),
        f"{note_title + ': ' if note_title else ''}{note}" if note else "",
        f"{button['label']}: {button['url']}" if button else "",
        *[f"{link['label']}: {link['url']}" for link in links or []],
    ]
    return html, "\n\n".join(part for part in parts if part)
