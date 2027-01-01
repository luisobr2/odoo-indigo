"""Private, short-lived catalog images. Publishing is a separate operation."""
import base64
import binascii
import hashlib
import io
import re

from PIL import Image

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .indigo_ai_image import AI_IMAGE_TYPES, AI_MAX_INPUT_BYTES

COLORS = ("black", "white", "bronze")
FINISHES = {
    "white": "warm satin white",
    "bronze": "dark architectural bronze, deep warm brown, not gold or copper",
}


def _finish(name):
    match = re.search(r"(?:^|[-_ ])(bronze[_ ]eco|black|bronze|white|custom)\.[^.]+$", name.lower())
    return match[1].replace(" ", "_") if match else None


def _allowed(values):
    if (not isinstance(values, list) or not values or
            any(v not in (*COLORS, "bronze_eco", "custom") for v in values) or
            len(set(values)) != len(values)):
        raise ValidationError(_("Choose distinct catalog colors."))
    return ",".join(values)


def _code(value):
    if not isinstance(value, str) or not re.fullmatch(r"ID[0-9]{1,8}-(SD|DD)", value):
        raise ValidationError(_("Use the exact design code with SD or DD."))
    return value


def _image(encoded, code):
    if not isinstance(encoded, (str, bytes)) or len(encoded) > 4*((AI_MAX_INPUT_BYTES+2)//3):
        raise ValidationError(_("Expected a photo of at most 14 MB."))
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > AI_MAX_INPUT_BYTES:
            raise ValueError()
        with Image.open(io.BytesIO(raw)) as im:
            mime = Image.MIME.get(im.format)
            if mime not in AI_IMAGE_TYPES or im.width * im.height > 20000000 or getattr(im, "n_frames", 1) != 1:
                raise ValueError()
            ratio = im.width / im.height
            if not (.30 <= ratio <= .66 if code.endswith("-SD") else .70 <= ratio <= 1.24):
                raise ValidationError(_("Check the SD/DD type and crop to one complete door."))
            im.verify()
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
    except (ValueError, binascii.Error, OSError, SyntaxError, Image.DecompressionBombError):
        raise ValidationError(_("Invalid JPG, PNG or WebP photo.")) from None
    return raw, mime, hashlib.sha256(raw).hexdigest()


def _hash(*parts):
    return hashlib.sha256("\0".join(map(str, parts)).encode()).hexdigest()


class CatalogDraft(models.TransientModel):
    _name = "indigo.catalog.draft"
    _description = "Private catalog photo"
    _transient_max_hours = 24
    _order = "id desc"

    code = fields.Char(required=True)
    color = fields.Char(required=True)
    fingerprint = fields.Char(required=True)
    state = fields.Selection([(s, s) for s in ("queued", "running", "ready", "failed")], required=True)
    photo = fields.Binary(attachment=False)
    mime = fields.Char()
    sha = fields.Char()
    source_id = fields.Many2one("indigo.catalog.draft", ondelete="set null")
    prompt = fields.Text()
    cost = fields.Char()
    _sql_constraints = [
        ("one_request", "unique(create_uid, fingerprint)", "Already requested. Check your drafts."),
    ]

    @api.model
    def _guard(self):
        self.env["indigo.design"]._indigo_ai_assert_user()

    @api.model
    def _owned(self, draft_id):
        self._guard()
        if type(draft_id) is not int or draft_id < 1:
            raise ValidationError(_("Invalid photo id."))
        draft = self.sudo().with_context(bin_size=False).search([
            ("id", "=", draft_id), ("create_uid", "=", self.env.uid),
        ], limit=1)
        if not draft:
            raise AccessError(_("Private photo missing or expired."))
        return draft

    def _summary(self):
        self.ensure_one()
        return dict(draft_id=self.id, code=self.code, color=self.color, state=self.state,
                    sha256=self.sha or None, mime=self.mime or None,
                    cost_usd=float(self.cost) if self.cost else None)

    @api.model
    def catalog_result(self, draft_id, include_image=False):
        draft = self._owned(draft_id)
        result = draft._summary()
        if include_image and draft.state == "ready":
            result["image"] = draft.photo.decode("ascii")
        return result

    @api.model
    def _design(self, code):
        design = self.env["indigo.design"].with_context(active_test=False).search([("code", "=", _code(code))])
        if design and (len(design) != 1 or not design.active or design.door_type != code[-2:]):
            raise ValidationError(_("Check design status and door type."))
        return design

    @api.model
    def _photos(self, design):
        return self.env["ir.attachment"].search([
            ("res_model", "=", "indigo.design"), ("res_id", "=", design.id),
            ("res_field", "=", False), ("mimetype", "in", list(AI_IMAGE_TYPES)),
        ]) if design else self.env["ir.attachment"]

    @api.model
    def _cover(self, design, photos):
        if not photos:
            return None
        if design.catalog_cover_id and design.catalog_cover_id in photos:
            return design.catalog_cover_id.id
        # Older products may have only the product image. Never guess from
        # color or attachment order when there is no unique byte match.
        for model, ids, field in (
            ("indigo.design", design.ids, "image"),
            ("product.template", self.env["product.template"].search([
                ("indigo_design_id", "=", design.id)]).ids, "image_1920"),
        ):
            refs = self.env["ir.attachment"].sudo().search([
                ("res_model", "=", model), ("res_id", "in", ids), ("res_field", "=", field)])
            if refs:
                checksums = set(refs.mapped("checksum"))
                matches = photos.filtered(lambda a: a.checksum in checksums)
                return matches.id if len(matches) == len(checksums) == 1 else None
        return None

    @api.model
    def catalog_cover(self, design_id, attachment_id=False):
        self._guard()
        if type(design_id) is not int or design_id < 1:
            raise ValidationError(_("Choose a design."))
        design = self.env["indigo.design"].search([("id", "=", design_id)], limit=1)
        if not design:
            raise AccessError(_("Design unavailable."))
        photos = self._photos(design)
        if attachment_id is False:
            return dict(cover_id=self._cover(design, photos))
        if type(attachment_id) is not int or attachment_id not in photos.ids:
            raise ValidationError(_("Choose a photo from this design."))
        photo = photos.browse(attachment_id)
        data = photo.with_context(bin_size=False).datas
        if not data:
            raise ValidationError(_("Empty cover."))
        design.write(dict(image=data, catalog_cover_id=photo.id))
        products = self.env["product.template"].search([("indigo_design_id", "=", design.id)])
        if products:
            products.write(dict(image_1920=data))
        return dict(cover_id=photo.id, covered_products=len(products))

    @api.model
    def catalog_configure(self, code, expected_revision, allowed_colors=None, cover_id=None):
        self._guard()
        design = self._design(code)
        if not design or (allowed_colors is None and cover_id is None):
            raise ValidationError(_("Choose a design and colors or cover."))
        design.check_access_rights("write")
        design.check_access_rule("write")
        self.env.cr.execute("SELECT id FROM indigo_design WHERE id=%s FOR UPDATE", (design.id,))
        status = self.catalog_status(code)
        if status["revision"] != expected_revision:
            raise ValidationError(_("Catalog changed. Review again."))
        colors = _allowed(allowed_colors) if allowed_colors is not None else design.allowed_colors
        selected = cover_id if cover_id is not None else status["cover_id"]
        if selected is not None:
            item = next((a for a in status["photos"] if a["attachment_id"] == selected), None)
            if not item or (colors and item["color"] and item["color"] not in colors.split(",")):
                raise ValidationError(_("Choose a cover in an enabled color."))
        if cover_id is not None:
            if type(cover_id) is not int or cover_id < 1:
                raise ValidationError(_("Invalid cover."))
            self.catalog_cover(design.id, cover_id)
        if allowed_colors is not None:
            design.write({"allowed_colors": colors})
        return self.catalog_status(code)

    @api.model
    def catalog_status(self, code):
        self._guard()
        design = self._design(code)
        drafts = self.sudo().search([("create_uid", "=", self.env.uid), ("code", "=", code)], limit=50)
        # Only one SD/DD family card may be published. The selected type can
        # point to a different (unpublished) sibling design.
        family = [code[:-2] + kind for kind in ("SD", "DD", "SDL")]
        products = self.env["product.template"].search([
            ("indigo_design_id.code", "in", family), ("is_indigo_design", "=", True),
            ("is_published", "=", True),
        ]) if design else []
        card = next((product for product in products if any(
            row["design_id"] == design.id and row["door_type"] == code[-2:]
            for row in product.indigo_family_types())), None)
        visible = bool(card)
        photos = self._photos(design).sorted("id")
        cover = self._cover(design, photos)
        info = [dict(attachment_id=a.id, name=a.name, mime=a.mimetype, color=_finish(a.name),
                     checksum=a.checksum, is_cover=a.id == cover) for a in photos]
        revision = hashlib.sha256(repr((design.id, design.allowed_colors, cover, visible, info)).encode()).hexdigest()
        return dict(code=code, design_id=design.id or None, published=visible,
                    product_path=(card.website_url + "?type=" + code[-2:]) if card else None,
                    allowed_colors=design.allowed_colors or None, cover_id=cover,
                    revision=revision, photos=info,
                    drafts=[d._summary() for d in drafts])

    @api.model
    def catalog_stage(self, code, color, image_base64=False, attachment_id=False):
        self._guard()
        design = self._design(code)
        if color not in COLORS or bool(image_base64) == bool(attachment_id):
            raise ValidationError(_("Select one source and one color."))
        if attachment_id:
            if type(attachment_id) is not int or attachment_id not in self._photos(design).ids:
                raise AccessError(_("Photo does not belong to the design."))
            image_base64 = design._indigo_ai_attachment(attachment_id).with_context(bin_size=False).datas
        raw, mime, sha = _image(image_base64, code)
        return self._store(dict(code=code, color=color, fingerprint=_hash("input", code, color, sha),
                                state="ready", photo=base64.b64encode(raw), mime=mime, sha=sha))

    @api.model
    def _store(self, values):
        mine = [("create_uid", "=", self.env.uid)]
        found = self.sudo().search(mine + [("fingerprint", "=", values["fingerprint"])], limit=1)
        if found:
            return found._summary()
        if self.sudo().search_count(mine, limit=300) >= 300:
            raise UserError(_("Too many temporary photos. Wait for older drafts to expire."))
        # sudo() keeps the caller uid. No generic create/write/unlink ACL is granted.
        draft = self.sudo().with_context({}).create(values)
        if draft.state == "queued":
            self.env.ref("indigo_decors.cron_catalog_draft").sudo()._trigger()
        return draft._summary()

    @api.model
    def catalog_generate(self, source_id, color, detail=""):
        source = self._owned(source_id)
        if source.state != "ready" or color not in FINISHES or source.color == color:
            raise ValidationError(_("Choose a ready source and a different finish."))
        if not isinstance(detail, str) or len(detail) > 1200:
            raise ValidationError(_("Describe the pattern in at most 1200 characters."))
        if not self.env["ir.config_parameter"]._indigo_openai_key():
            raise UserError(_("Configure the image provider in Indigo settings first."))
        prompt = ("Repaint only the painted metal frame and grille to %s. Preserve every bar, opening, "
                  "junction, orientation, glass and hardware. Keep the entire %s door against white. "
                  "Do not invert metal and glass. No text or logo. %s" %
                  (FINISHES[color], "single" if source.code.endswith("-SD") else "double", detail.strip()))
        return self._store(dict(code=source.code, color=color, source_id=source.id, prompt=prompt,
                                state="queued", fingerprint=_hash("edit", source.code, source.sha, color, prompt)))

    @api.model
    def _claim(self):
        self.flush_model(['state'])
        self.env.cr.execute("""SELECT id FROM indigo_catalog_draft WHERE state='queued'
                               ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED""")
        row = self.env.cr.fetchone()
        if row:
            self.browse(row[0]).write({"state": "running"})
            self.flush_model(["state"])  # The short-lived environment may be released before cursor exit.
            return row[0]

    def _generate(self):
        self.ensure_one()
        if self.state != "running":
            return
        try:
            with self.env.cr.savepoint():
                owner = self.with_user(self.create_uid)
                if not self.create_uid.active:
                    raise AccessError(_("Account disabled."))
                source = owner._owned(self.source_id.id)
                key = owner.env["ir.config_parameter"]._indigo_openai_key()
                if not key or not source.photo or source.state != "ready":
                    raise UserError(_("Missing source or configuration."))
                result = owner.env["indigo.design"]._indigo_edit_bytes(
                    base64.b64decode(source.photo), source.mime, self.prompt, key)
                raw, mime, sha = _image(result["image"], self.code)
                if sha == source.sha:
                    raise ValidationError(_("Provider returned unchanged input."))
                cost = result.get("cost_usd")
                self.write(dict(state="ready", photo=base64.b64encode(raw), mime=mime, sha=sha,
                                cost=str(cost) if cost is not None else False))
        except Exception:
            # Do not persist provider data or retry an ambiguous billable request.
            self.write({"state": "failed"})

    @api.model
    def _cron_generate(self):
        # Commit the claim BEFORE contacting the provider. A crash leaves a
        # running job for reconciliation instead of billing the same job twice.
        with self.env.registry.cursor() as cr:
            job_id = self.with_env(self.env(cr=cr))._claim()
        if job_id:
            with self.env.registry.cursor() as cr:
                jobs = self.with_env(self.env(cr=cr))
                jobs.browse(job_id)._generate()
                jobs.flush_model()
                if jobs.search_count([("state", "=", "queued")], limit=1):
                    jobs.env.ref("indigo_decors.cron_catalog_draft")._trigger()

    @api.model
    def catalog_save(self, draft_id, expected_design_id, expected_sha, create_product=False, allowed_colors=None):
        draft = self._owned(draft_id)
        if draft.state != "ready" or not draft.photo or draft.sha != expected_sha:
            raise ValidationError(_("Check the reviewed photo before saving."))
        design = self._design(draft.code)
        if (design.id or 0) != expected_design_id:
            raise ValidationError(_("The design changed. Check the catalog again."))
        if allowed_colors is not None and (design or create_product is not True):
            raise ValidationError(_("Use catalog configuration for an existing design."))
        if not design:
            if create_product is not True or draft.color != "black":
                raise ValidationError(_("Confirm creation with the original black photo first."))
            colors = _allowed(list(COLORS) if allowed_colors is None else allowed_colors)
            if "black" not in colors.split(","):
                raise ValidationError(_("Enable black for the original cover."))
            design = self.env["indigo.design"].create(dict(
                code=draft.code, name=draft.code, door_type=draft.code[-2:],
                image=draft.photo, allowed_colors=colors))
            self.env["product.template"].create(dict(
                name=draft.code, type="consu", list_price=0, sale_ok=True,
                is_indigo_design=True, indigo_design_id=design.id, indigo_door_type=design.door_type,
                image_1920=draft.photo, is_published=True))
        elif create_product:
            raise ValidationError(_("The design already exists."))
        design.check_access_rights("write")
        design.check_access_rule("write")
        # Serialise competing saves, including transactions with an older
        # repeatable-read snapshot. Odoo retries a serialization conflict.
        self.env.cr.execute("UPDATE indigo_design SET write_date=write_date WHERE id=%s", (design.id,))
        allowed = {v.strip().lower() for v in (design.allowed_colors or "").split(",") if v.strip()}
        if allowed and draft.color not in allowed:
            raise ValidationError(_("Finish not enabled for this design."))
        existing = self._photos(design).filtered(
            lambda a: _finish(a.name) == draft.color)
        if existing:
            if len(existing) != 1 or hashlib.sha256(base64.b64decode(existing.with_context(bin_size=False).datas or b"")).hexdigest() != draft.sha:
                raise ValidationError(_("A different photo exists. Nothing was replaced."))
            att = existing
        else:
            att = self.env["ir.attachment"].with_context(image_no_postprocess=True).create(dict(
                res_model="indigo.design", res_id=design.id, datas=draft.photo, mimetype=draft.mime,
                name="%s-%s%s.%s" % (draft.code, "" if draft.color == "black" else "ai-",
                                     draft.color, AI_IMAGE_TYPES[draft.mime])))
        if create_product:
            design.write(dict(catalog_cover_id=att.id))
        return dict(attachment_id=att.id, name=att.name, design_id=design.id, added=not bool(existing),
                    sha256=draft.sha, color=draft.color, code=draft.code)
