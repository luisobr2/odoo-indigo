# -*- coding: utf-8 -*-
"""Mejorar una foto del catalogo con IA (OpenAI GPT Image 2.6, 8-dic-2026).

Dos pasos, los dos los llama el panel:

1. ``indigo_ai_enhance_image``: manda la foto y el prompt a OpenAI y
   devuelve el resultado en base64 para que se vea antes/despues. No guarda
   nada.
2. ``indigo_ai_save_image``: guarda el resultado como una foto NUEVA del
   diseno. La original no se toca nunca.

La clave de OpenAI vive en ``ir.config_parameter`` (Settings del panel) y la
llamada sale de Odoo, asi que la clave nunca pasa por el navegador.
"""
import base64
import logging
import re

import requests

from odoo import _, api, models
from odoo.exceptions import AccessError, UserError, ValidationError

_logger = logging.getLogger(__name__)

OPENAI_EDITS_URL = "https://api.openai.com/v1/images/edits"
AI_MODEL = "gpt-image-2.6-sunburst"
#: Calidad maxima pedida por el cliente. Si la API no la admite para este
#: modelo, se repite una vez con "high".
AI_QUALITY = "max"
AI_QUALITY_FALLBACK = "high"
#: Segundos (conectar, esperar la respuesta). Las ediciones complejas tardan
#: hasta ~2 min. Debe quedar por debajo de los 300 s que el fetch de Node del
#: panel espera las cabeceras: si no, el panel corta antes que Odoo.
AI_TIMEOUT = (15, 240)
AI_MAX_INPUT_BYTES = 14 * 1024 * 1024  # el data URL admite ~20 MB de texto
AI_MAX_PROMPT = 4000
#: Formatos que OpenAI acepta de entrada y que guardamos de salida.
AI_IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
_MAGIC = {
    "image/jpeg": lambda b: b[:3] == bytes([0xFF, 0xD8, 0xFF]),
    "image/png": lambda b: b[:8] == bytes([0x89]) + b"PNG" + bytes([0x0D, 0x0A, 0x1A, 0x0A]),
    "image/webp": lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP",
}
_COLOR_TAIL = re.compile(r"-(white|bronze[_ ]eco|bronze|black|custom)$", re.I)

#: Tarifas publicas por millon de tokens (USD) para estimar el coste.
AI_RATES = {
    "image_in": 8.0,
    "text_in": 5.0,
    "image_out": 30.0,
    "text_out": 10.0,
}


def _ai_cost(usage):
    """Coste estimado en USD a partir del ``usage`` de la respuesta."""
    if not isinstance(usage, dict):
        return None
    ind = usage.get("input_tokens_details") or {}
    outd = usage.get("output_tokens_details") or {}
    img_in = ind.get("image_tokens") or 0
    txt_in = ind.get("text_tokens")
    if txt_in is None:
        txt_in = max((usage.get("input_tokens") or 0) - img_in, 0)
    img_out = outd.get("image_tokens")
    if img_out is None:
        img_out = usage.get("output_tokens") or 0
    txt_out = outd.get("text_tokens") or 0
    total = (
        img_in * AI_RATES["image_in"]
        + txt_in * AI_RATES["text_in"]
        + img_out * AI_RATES["image_out"]
        + txt_out * AI_RATES["text_out"]
    ) / 1_000_000
    return round(total, 4)


class IndigoDesignAiImage(models.Model):
    _inherit = "indigo.design"

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _indigo_ai_assert_user(self):
        u = self.env.user
        if not (
            u._is_admin()
            or u.has_group("indigo_decors.group_indigo_manager")
            or u.has_group("indigo_decors.group_indigo_office")
        ):
            raise AccessError(_("Only the office or management can enhance catalog photos."))

    def _indigo_ai_attachment(self, attachment_id):
        self.ensure_one()
        att = self.env["ir.attachment"].sudo().search(
            [
                ("id", "=", int(attachment_id or 0)),
                ("res_model", "=", "indigo.design"),
                ("res_id", "=", self.id),
            ],
            limit=1,
        )
        if not att:
            raise UserError(_("That photo does not belong to this design."))
        if (att.mimetype or "") not in AI_IMAGE_TYPES:
            raise UserError(_("Only JPG, PNG or WebP photos can be enhanced."))
        return att

    @api.model
    def _indigo_ai_post(self, key, payload):
        """Una llamada a OpenAI. Devuelve (status, json o None, texto)."""
        resp = requests.post(
            OPENAI_EDITS_URL,
            headers={"Authorization": "Bearer %s" % key},
            json=payload,
            timeout=AI_TIMEOUT,
        )
        try:
            data = resp.json()
        except ValueError:
            data = None
        return resp.status_code, data, resp.text[:500]

    # ------------------------------------------------------------------
    # API para el panel
    # ------------------------------------------------------------------

    def indigo_ai_enhance_image(self, attachment_id, prompt):
        """Mejora la foto ``attachment_id`` de este diseno con ``prompt``.

        Devuelve {image (base64), mimetype, quality, usage, cost_usd}. No
        guarda nada: el panel enseña el antes/despues y decide.
        """
        self.ensure_one()
        self._indigo_ai_assert_user()
        prompt = (prompt or "").strip()
        if not prompt:
            raise ValidationError(_("Write what the AI should do with the photo."))
        if len(prompt) > AI_MAX_PROMPT:
            raise ValidationError(_("The instructions are too long (%s characters at most).") % AI_MAX_PROMPT)
        key = self.env["ir.config_parameter"]._indigo_openai_key()
        if not key:
            raise UserError(_("Add the OpenAI key in Settings → General before enhancing photos."))
        att = self._indigo_ai_attachment(attachment_id)
        raw = base64.b64decode(att.with_context(bin_size=False).datas or b"")
        return self._indigo_edit_bytes(raw, att.mimetype, prompt, key)

    @api.model
    def _indigo_edit_bytes(self, raw, mimetype, prompt, key):
        """Shared by the existing editor and the private catalog queue."""
        if not raw:
            raise UserError(_("That photo is empty."))
        if len(raw) > AI_MAX_INPUT_BYTES:
            raise UserError(_("The photo is too big for the AI (14 MB at most)."))

        data_url = "data:%s;base64,%s" % (mimetype, base64.b64encode(raw).decode())
        payload = {
            "model": AI_MODEL,
            "images": [{"image_url": data_url}],
            "prompt": prompt,
            "quality": AI_QUALITY,
            "size": "auto",
            "output_format": "jpeg",
            "output_compression": 95,
            "n": 1,
        }
        try:
            status, data, text = self._indigo_ai_post(key, payload)
            err = ((data or {}).get("error") or {}) if isinstance(data, dict) else {}
            # Solo se reintenta si OpenAI rechaza la calidad (responde al
            # instante), asi el total no pasa de un AI_TIMEOUT.
            if status == 400 and "quality" in (
                "%s %s" % (err.get("param") or "", err.get("message") or "")
            ).lower():
                payload["quality"] = AI_QUALITY_FALLBACK
                status, data, text = self._indigo_ai_post(key, payload)
        except requests.Timeout:
            raise UserError(_("The AI took too long to answer. Try again in a moment."))
        except requests.RequestException as e:
            _logger.warning("OpenAI image edit failed: %s", e)
            raise UserError(_("Could not reach OpenAI. Check the connection and try again."))

        if status != 200 or not isinstance(data, dict):
            err = ((data or {}).get("error") or {}) if isinstance(data, dict) else {}
            msg = err.get("message") or text or ""
            _logger.warning("OpenAI image edit HTTP %s: %s", status, msg)
            if status == 401:
                raise UserError(_("OpenAI rejected the key. Check it in Settings → General."))
            if status == 429:
                raise UserError(_("OpenAI says the account is out of credit or busy. Try again later."))
            if status == 400 and "safety" in msg.lower():
                raise UserError(_("OpenAI refused that request. Change the instructions and try again."))
            raise UserError(_("OpenAI could not enhance the photo (%(code)s): %(msg)s") % {
                "code": status, "msg": msg[:300],
            })

        items = data.get("data") or []
        b64 = items and items[0].get("b64_json")
        if not b64:
            raise UserError(_("OpenAI answered without an image. Try again."))
        fmt = data.get("output_format") or "jpeg"
        usage = data.get("usage") or {}
        return {
            "image": b64,
            "mimetype": "image/%s" % fmt,
            "quality": data.get("quality") or payload["quality"],
            "size": data.get("size") or False,
            "usage": usage,
            "cost_usd": _ai_cost(usage),
        }

    def indigo_ai_save_image(self, attachment_id, image_b64, prompt=None, mimetype="image/jpeg"):
        """Guarda el resultado como foto NUEVA del diseno (la original queda).

        El nombre conserva el del original (tipo de puerta y color) con
        "-ai" antes del color, para que la eleccion de foto por tipo/color la siga
        encontrando. El prompt queda en la descripcion del adjunto.
        Devuelve {id, name}.
        """
        self.ensure_one()
        self._indigo_ai_assert_user()
        src = self._indigo_ai_attachment(attachment_id)
        if mimetype not in AI_IMAGE_TYPES:
            raise ValidationError(_("Only JPG, PNG or WebP photos can be saved here."))
        try:
            raw = base64.b64decode(image_b64 or "", validate=True)
        except (ValueError, TypeError):
            raise ValidationError(_("The enhanced photo is damaged. Generate it again."))
        if not raw or not _MAGIC[mimetype](raw):
            raise ValidationError(_("The enhanced photo is damaged. Generate it again."))
        ext = AI_IMAGE_TYPES[mimetype]
        base = re.sub(r"\.[^.]+$", "", src.name or self.code or "photo")
        # El color va al final (ID15-DD-ai-black.jpg): asi el panel lo
        # detecta y al cambiarle el color no quedan dos colores en el nombre.
        m = _COLOR_TAIL.search(base)
        color = m.group(0) if m else ""
        if color:
            base = base[: m.start()]
        if not re.search(r"(^|-)ai$", base, re.I):
            base += "-ai"
        name = "%s%s.%s" % (base, color, ext)
        note = (prompt or "").strip()[:AI_MAX_PROMPT]
        att = self.env["ir.attachment"].create({
            "name": name,
            "mimetype": mimetype,
            "res_model": "indigo.design",
            "res_id": self.id,
            "datas": base64.b64encode(raw),
            "description": (
                "Enhanced with AI (%s) from %s by %s.\n%s"
                % (AI_MODEL, src.name, self.env.user.name, note)
            ).strip(),
        })
        return {"id": att.id, "name": att.name}
