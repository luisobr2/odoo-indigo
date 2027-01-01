"""Public metadata shared by Odoo's layout and the standalone collection."""
import json

from markupsafe import Markup
from odoo import http, models
from odoo.addons.website.controllers.main import Website as WebsiteController
from odoo.http import request

_SITE = "https://indigodecors.com"
_PHOTO = "/indigo_collection/static/src/installed/10-dd-negra-curvas-fachada.jpg"
_PAGES = {
    "/": (
        "Decorative Entry Doors in Miami",
        "Explore custom metalwork and decorative glass for single and double entry doors. See real Florida installations and request a quote from our Miami team.",
    ),
    "/shop": (
        "Single & Double Entry Door Designs",
        "Browse decorative door designs by code, style and finish. Compare single and double doors, save your favorites and request a quote from Indigo Decors.",
    ),
    "/page/gallery": (
        "Florida Entry Door Installation Gallery",
        "See Indigo Decors projects in Florida homes. Explore installed single doors, double doors and sidelites to find inspiration for your own entrance.",
    ),
    "/page/about": (
        "Inside Our Miami Door Decoration Workshop",
        "Visit the Indigo Decors workshop in Miami. See how our team cuts, finishes and installs custom metalwork over decorative glass for entry doors.",
    ),
    "/page/dealer-program": (
        "Decorative Door Program for Florida Dealers",
        "Offer Indigo Decors designs in your showroom. Explore our dealer program, learn how ordering works and apply for a trade account with our Miami team.",
    ),
    "/contactus": (
        "Contact Indigo Decors in Miami",
        "Ask our Miami team about decorative glass, metalwork, door finishes or installation. Send your project details to get help choosing a design and a quote.",
    ),
}
_TYPES = {"SD": "Single Door", "DD": "Double Door", "sidelite": "Door with Sidelites"}


def _origin():
    # Both public hosts serve the same shop. Keep local previews on their host.
    if request.httprequest.host.split(":")[0].lower() in ("www.indigodecors.com", "indigodecors.com"):
        return _SITE
    return request.httprequest.url_root.rstrip("/")


def metadata(path, item=None):
    origin = _origin()
    photo = _PHOTO
    alt = "Black double entry doors with curved metalwork by Indigo Decors"
    if item:
        path = item["url"]
        kind = _TYPES.get(item["type"], "Entry Door")
        title = f"{item['code']} {kind} Design"
        desc = (f"Explore {item['code']}, a decorative {kind.lower()} design from Indigo Decors. "
                "View the glass and metalwork up close and request a quote from our Miami team.")
        color = request.httprequest.args.get("color")
        if color not in item["sources"]:
            color = item["color"]
        photo = item["sources"][color]
        alt = title if color == "original" else f"{title} in {color.replace('_', ' ')}"
    elif path in _PAGES:
        title, desc = _PAGES[path]
        if path == "/page/about":
            photo = "/indigo_theme/static/src/img/photo/workshop-cnc-cutting.jpg"
            alt = "Cutting a decorative metal panel in the Indigo Decors workshop"
    else:
        return None
    if "Indigo Decors" not in title:
        title += " | Indigo Decors"
    graph = {
        "og:type": "website", "og:site_name": "Indigo Decors", "og:url": origin + path,
        "og:title": title, "og:description": desc, "og:image": origin + photo, "og:image:alt": alt,
    }
    twitter = {
        "twitter:card": "summary_large_image", "twitter:title": title,
        "twitter:description": desc, "twitter:image": origin + photo, "twitter:image:alt": alt,
    }
    result = dict(title=title, description=desc, canonical=origin + path, photo=photo, alt=alt,
                  opengraph_meta=graph, twitter_meta=twitter)
    if path == "/":
        company = origin + "/#organization"
        schema = {"@context": "https://schema.org", "@graph": [
            {"@type": "Organization", "@id": company, "name": "Indigo Decors", "url": origin + "/",
             "logo": origin + "/indigo_theme/static/src/img/logo.png",
             "email": "sales@indigodecors.com", "telephone": "+17863022732"},
            {"@type": "WebSite", "name": "Indigo Decors", "url": origin + "/", "publisher": {"@id": company}},
        ]}
        result["schema"] = Markup(json.dumps(schema).replace("<", "\\u003c"))
    return result


class Website(models.Model):
    _inherit = "website"

    def _ic_page_metadata(self):
        return metadata(request.httprequest.path.rstrip("/") or "/")

    def _ic_embedded_form(self, content):
        """The outer page already has a heading. Keep the native form intact."""
        return (Markup.escape(content)
                .replace(Markup("<h1>"), Markup("<h2>"))
                .replace(Markup("<h1 "), Markup("<h2 "))
                .replace(Markup("</h1>"), Markup("</h2>")))


class PublicIndex(WebsiteController):
    @http.route()
    def sitemap_xml_index(self, **kwargs):
        if request.httprequest.host.lower() == "www.indigodecors.com":
            return request.redirect(_SITE + "/sitemap.xml", code=301, local=False)
        return super().sitemap_xml_index(**kwargs)

    @http.route()
    def robots(self, **kwargs):
        response = super().robots(**kwargs)
        if request.httprequest.host.lower() == "www.indigodecors.com":
            response.set_data(response.get_data().replace(
                b"https://www.indigodecors.com/sitemap.xml", b"https://indigodecors.com/sitemap.xml"))
        return response
