"""Indigo storefront and dealer workspace."""
import json
import re
import time
from pathlib import Path
from smtplib import SMTPException

from odoo import http, models, tools
from odoo.addons.base.models.ir_mail_server import MailDeliveryException
from odoo.exceptions import UserError
from odoo.http import request
from odoo.addons.indigo_decors.controllers.website_sale_custom import IndigoNoCart, _current_dealer
from .seo import metadata


_FINISHES = ("black", "white", "bronze", "bronze_eco")


def _collection(include_prices=True):
    # Use the website domain before reading related design metadata as sudo.
    website = request.website
    Template = request.env["product.template"]
    # The interactive collection filters leaves in the browser. Applying the
    # legacy grid's default SD here would permanently hide DD-only designs.
    domain = website.with_context(indigo_all_door_types=True).sale_product_domain()
    products = Template.search(domain + [
        ("is_published", "=", True), ("is_indigo_design", "=", True),
        ("indigo_design_id", "!=", False),
    ], order="website_sequence, id")
    published = {}
    for product in products.sudo():
        code = product.indigo_design_id.code
        if re.fullmatch(r"ID[0-9]+[A-Z]*-(?:SD|DD|SDL)", code or ""):
            published.setdefault(code.rsplit("-", 1)[0], product)
        else:
            published[code] = product
    if not published:
        return []

    # A single published family can offer both leaves. Only look up sibling
    # designs of published cards, within this website and company.
    families = {key for key, product in published.items() if key != product.indigo_design_id.code}
    codes = [f"{key}-{suffix}" for key in families for suffix in ("SD", "DD", "SDL")]
    siblings = Template.sudo().search([
        ("is_indigo_design", "=", True), ("sale_ok", "=", True),
        ("website_id", "in", [False, website.id]),
        ("company_id", "in", [False, website.company_id.id]),
        ("indigo_design_id.code", "in", codes),
    ])
    templates = products.sudo() | siblings
    designs = templates.mapped("indigo_design_id").filtered("active")
    prices = {t.indigo_design_id.id: t.indigo_dealer_price for t in templates} if include_prices and website._ic_dealer() else {}
    attachments = request.env["ir.attachment"].sudo().search([
        ("res_model", "=", "indigo.design"), ("res_field", "=", False),
        ("res_id", "in", designs.ids), ("mimetype", "in", ["image/jpeg", "image/png", "image/webp"]),
    ])
    photos = {}
    for photo in attachments:
        match = re.search(r"-(white|black|bronze|bronze_eco)\.[^.]+$", photo.name or "", re.I)
        if match:
            photos.setdefault(photo.res_id, {}).setdefault(match[1].lower(), photo)

    rows = []
    by_code = {d.code: d for d in designs}
    for key, product in published.items():
        members = [key + "-SD", key + "-DD", key + "-SDL"] if key in families else [key]
        for code in members:
            design = by_code.get(code)
            if not design or not re.fullmatch(r"[A-Z0-9_-]+", code):
                continue
            kind = design.door_type or product.indigo_door_type or "custom"
            enabled = {c.strip().lower() for c in (design.allowed_colors or "").split(",") if c.strip()}
            sources = {}
            for color in _FINISHES:
                photo = photos.get(design.id, {}).get(color)
                if photo and (not enabled or color in enabled):
                    sources[color] = (f"/indigo/door_image/{design.id}/{color}"
                                      f"?type={kind}&v={photo.checksum[:12]}")
            if not sources:
                # No promise of selectable finishes when only the cover exists.
                if design != product.indigo_design_id:
                    continue
                sources["original"] = f"/web/image/product.template/{product.id}/image_1920"
            cover = design.catalog_default_finish()
            rows.append(dict(code=code, family=key, type=kind, sources=sources,
                             color=cover if cover in sources else next(iter(sources)),
                             url=product.website_url))
            if design.id in prices:
                rows[-1]["price"] = prices[design.id]
    return rows


class Website(models.Model):
    _inherit = "website"

    def _ic_dealer(self):
        user = request.env.user
        return not user._is_public() and not user._is_internal() and bool(_current_dealer(user.partner_id))

    def _ic_recent_orders(self):
        partner = request.env.user.partner_id
        if self._ic_dealer():
            return request.env["indigo.order"].sudo().search(
                [("dealer_id", "=", partner.id)], order="create_date desc, id desc", limit=3
            )
        return []

    def _ic_has_installations(self, projects):
        """A checkout without the optional dealer files uses the existing theme archive."""
        root = Path(__file__).parent / 'static' / 'src' / 'installed'
        for _, url, *_ in projects:
            photo = Path(url)
            if 'installed' in photo.parts and not (root / photo.name).is_file():
                return False
            if not (root / 'retouched' / (photo.stem + '.webp')).is_file():
                return False
        return True

    def _indigo_home_selection(self):
        """Keep the home edit linked to the same public products as /shop."""
        items = [d for d in _collection() if d["type"] in ("SD", "DD")]
        preferred = ["ID36-SD", "ID01-DD", "ID85-SD", "ID86-DD"]
        by_code = {d["code"]: d for d in items}
        selection = []
        seen = set()
        for code in preferred + list(by_code):
            item = by_code.get(code)
            if item and item["family"] not in seen:
                seen.add(item["family"])
                # Only the four homepage tiles need smaller versions.
                item["sources"] = {
                    color: url + "&preview=home" if url.startswith("/indigo/door_image/") else url
                    for color, url in item["sources"].items()
                }
                selection.append(item)
                if len(selection) == 4:
                    break
        return selection


class Collection(IndigoNoCart):
    @http.route("/indigo/quote", type="http", auth="public", website=True,
                methods=["POST"], csrf=True, sitemap=False)
    def request_quote(self, **post):
        """Send the public enquiry to sales, without creating an order."""
        def reply(status):
            return request.make_json_response({"sent": status == 200}, status=status,
                                              headers=[("Cache-Control", "no-store")])

        limits = {"name": 120, "email": 254, "phone": 40, "city": 120,
                  "selection": 6000, "notes": 3000}
        fields = {}
        for key, limit in limits.items():
            value = post.get(key, "")
            if not isinstance(value, str) or len(value) > limit or "\x00" in value:
                return reply(400)
            fields[key] = value.strip()
        address = fields["email"]
        if (not fields["name"] or not fields["selection"] or post.get("website_url")
                or not re.fullmatch(r"[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+", address)
                or not tools.email_normalize(address)):
            return reply(400)
        now = time.time()
        if now - request.session.get("indigo_quote_time", 0) < 30:
            return reply(429)
        if not request.env["ir.http"]._verify_request_recaptcha_token("website_form"):
            return reply(403)

        labels = [("name", "Name"), ("email", "Email"), ("phone", "Phone"),
                  ("city", "Installation city"), ("selection", "Designs and finishes"),
                  ("notes", "Project notes")]
        body = "\n\n".join(f"{title}: {fields[key]}" for key, title in labels if fields[key])
        try:
            with request.env.cr.savepoint():
                mail = request.env["mail.mail"].sudo().create({
                    "subject": "Quote request - Indigo Decors",
                    "email_from": request.website.company_id.sudo().partner_id.email_formatted,
                    "email_to": "sales@indigodecors.com",
                    "reply_to": tools.email_normalize(address),
                    "body_html": tools.plaintext2html(body),
                    "auto_delete": False,
                })
                mail.send(raise_exception=True)
                if mail.state != "sent":
                    raise UserError("Email not sent")
        except (MailDeliveryException, SMTPException, OSError, UserError):
            return reply(503)
        request.session["indigo_quote_time"] = now
        return reply(200)

    @http.route("/indigo/collection/search", type="http", auth="public", website=True,
                methods=["GET"], sitemap=False)
    def design_search(self):
        # Keep the finder index free of account-specific pricing.
        return request.make_json_response(_collection(include_prices=False),
                                          headers=[("Cache-Control", "private, no-store")])

    @http.route()
    def product(self, product, category='', search='', **kwargs):
        response = super().product(product, category=category, search=search, **kwargs)
        if (request.website.is_public_user() and product.is_indigo_design
                and getattr(response, "template", None) == "website_sale.product"):
            rows = _collection()
            family = [item for item in rows if item["url"] == product.website_url]
            if family:
                kind = request.httprequest.args.get("type")
                selected = next((item for item in family if item["type"] == kind), None)
                if not selected:
                    selected = next((item for item in family
                                     if item["code"] == product.sudo().indigo_design_id.code), family[0])
                response = request.render("indigo_collection.collection", {
                    "data": json.dumps(rows), "rows": rows, "search": "",
                    "detail": selected["code"], "seo": metadata(product.website_url, selected),
                })
                response.headers["Cache-Control"] = "private, no-store"
                return response
        return response

    @http.route()
    def shop(self, page=0, category=None, search="", min_price=0.0, max_price=0.0, ppg=False, **post):
        # Keep advanced Odoo filters, category links and editor previews native.
        if ((request.website.is_public_user() or request.website._ic_dealer()) and not category and not page
                and not min_price and not max_price and not request.httprequest.args.getlist("attrib")):
            rows = _collection()
            if rows:
                response = request.render("indigo_collection.collection", {
                    "data": json.dumps(rows), "rows": rows, "search": search, "detail": "",
                    "seo": metadata("/shop"),
                })
                response.headers["Cache-Control"] = "private, no-store"
                return response
        return super().shop(page=page, category=category, search=search,
                            min_price=min_price, max_price=max_price, ppg=ppg, **post)
