"""Personal itineraries reference live visits. Saving never reschedules an order."""
import hashlib
import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


def _preferences(data):
    if not isinstance(data, dict) or data.get("kind") not in ("all", "measure", "install"):
        raise ValidationError(_("Invalid visit filter."))
    installer = data.get("installer", 0)
    if type(installer) is not int or installer < 0:
        raise ValidationError(_("Invalid installer."))
    return dict(kind=data["kind"], installer=installer,
                pending=data.get("pending") is True, span=data.get("span") is True,
                avoidTolls=data.get("avoidTolls") is True)


def _point(value):
    if value is None:
        return None
    if not (isinstance(value, list) and len(value) == 2 and
            all(type(n) in (float, int) and math.isfinite(n) for n in value)
            and abs(value[0]) <= 85 and abs(value[1]) <= 180):
        raise ValidationError(_("Invalid map location."))
    return value


class IndigoRoute(models.Model):
    _name = "indigo.route"
    _description = "Personal visit route"
    _order = "write_date desc, id desc"

    owner_id = fields.Many2one("res.users", required=True, ondelete="cascade", index=True)
    # The empty name is reserved for this user's default filters.
    name = fields.Char(index=True)
    payload = fields.Json(required=True)
    revision = fields.Integer(default=1, required=True)
    _sql_constraints = [("own_name", "unique(owner_id, name)", "Route name already used.")]

    @api.model
    def _mine(self):
        user = self.env.user
        if not (user._is_admin() or user.has_group("indigo_decors.group_indigo_office")
                or user.has_group("indigo_decors.group_indigo_manager")):
            raise AccessError(_("Only the office or management can plan visits."))
        # No generic write ACL. Always bind ownership to the authenticated account.
        return self.sudo().with_context({}).search([("owner_id", "=", user.id)])

    @api.model
    def _visits(self, ids=None):
        domain = [("visit_type", "in", ["measure", "install"]), ("cancelled_at", "=", False),
                  ("on_hold", "=", False), ("active", "=", True)]
        if ids is not None:
            domain.append(("id", "in", ids))
        rows = self.env["indigo.order"].search_read(domain, [
            "name", "client_name", "client_address", "client_zip", "client_phone",
            "visit_type", "visit_date", "install_corridor", "install_distance_mi",
            "installer_ids"], order="visit_date, id")
        for row in rows:
            # Pins and itinerary positions must not migrate to a different visit.
            parts = [row[k] for k in ("id", "visit_type", "visit_date", "client_address", "client_zip")]
            row["stamp"] = hashlib.sha256(repr(parts).encode()).hexdigest()
        return rows

    @api.model
    def planner_read(self):
        mine = self._mine()
        rows = self._visits()
        zips = {r["client_zip"] for r in rows if r["client_zip"]}
        locations = {g.zip: [g.latitude, g.longitude] for g in
                     self.env["indigo.zip.geo"].search([("zip", "in", list(zips))])}
        for row in rows:
            row["point"] = locations.get(row["client_zip"])
        params = self.env["ir.config_parameter"].sudo()
        try:
            origin = _point([float(params.get_param("indigo_decors.origin_" + key))
                             for key in ("lat", "lon")])
        except (TypeError, ValueError, ValidationError):
            origin = None
        defaults = mine.filtered(lambda item: not item.name)
        return dict(owner=self.env.uid, records=rows, origin=origin if origin and any(origin) else None,
                    preferences=defaults[:1].payload or None,
                    routes=[dict(r.payload, id=r.id, name=r.name, revision=r.revision)
                            for r in mine if r.name])

    @api.model
    def planner_assign(self, data):
        self._mine()
        order_id = data.get("id")
        installer = data.get("installer")
        if type(order_id) is not int or type(installer) is not int or installer < 0:
            raise ValidationError(_("Invalid assignment."))
        self.env.cr.execute("SELECT id FROM indigo_order WHERE id=%s FOR UPDATE", (order_id,))
        rows = self._visits([order_id])
        if (not rows or rows[0]["visit_type"] != "install" or not rows[0]["visit_date"]
                or rows[0]["stamp"] != data.get("stamp")
                or rows[0]["installer_ids"] != data.get("previous")):
            raise ValidationError(_("The installation changed. Refresh first."))
        order = self.env["indigo.order"].browse(order_id)
        stage = self.env["indigo.stage"].search([("code", "=", "install_scheduled")], limit=1)
        values = {"installer_ids": [(6, 0, [installer] if installer else [])]}
        if stage:
            values["stage_id"] = stage.id
        order.write(values)
        return True

    @api.model
    def planner_save(self, data):
        mine = self._mine()
        if not isinstance(data, dict):
            raise ValidationError(_("Invalid route."))
        payload = _preferences(data)
        name = data.get("name", "")
        if not isinstance(name, str) or len(name) > 80 or name != name.strip():
            raise ValidationError(_("Invalid route name."))
        action = data.get("action", "save")
        route_id = data.get("id")
        if action not in ("save", "delete", "rename", "duplicate", "preferences"):
            raise ValidationError(_("Unknown route action."))
        if action == "preferences":
            if name or route_id:
                raise ValidationError(_("Invalid preferences."))
            current = mine.filtered(lambda item: not item.name)
        else:
            if not name or (route_id is not None and type(route_id) is not int):
                raise ValidationError(_("Choose a route name."))
            current = mine.filtered(lambda item: item.name and item.id == route_id)
            if (route_id and not current) or data.get("revision", 0) != (current.revision or 0):
                raise ValidationError(_("Route changed. Reload it or save a separate copy."))
            if action in ("delete", "rename") and not current:
                raise ValidationError(_("Choose an existing route."))
            if action == "delete":
                current.unlink()
                return dict(deleted=True)
            if action == "duplicate":
                current = self.browse()
            if any(r.name == name and r.id != current.id for r in mine):
                raise ValidationError(_("Choose an unused route name."))
            if action == "rename":
                current.write(dict(name=name, revision=current.revision + 1))
                return dict(id=current.id, revision=current.revision)
            if current and name != current.name:
                raise ValidationError(_("Use Rename to change the route name."))
            start, end = (fields.Date.to_date(data.get(k)) for k in ("start", "end"))
            if not start or not end or end < start:
                raise ValidationError(_("Invalid visit dates."))
            stops = data.get("stops")
            if not isinstance(stops, list) or not stops or not all(
                    isinstance(s, dict) and type(s.get("id")) is int for s in stops):
                raise ValidationError(_("Select visits first."))
            by_id = {s["id"]: s for s in stops}
            # Serialize the snapshot check with scheduling/address updates in Odoo.
            self.env.cr.execute("SELECT id FROM indigo_order WHERE id IN %s ORDER BY id FOR SHARE",
                                (tuple(by_id),))
            visits = self._visits(list(by_id))
            if len(visits) != len(stops) or any(
                    by_id[r["id"]].get("stamp") != r["stamp"] for r in visits):
                raise ValidationError(_("A visit changed. Refresh before saving."))
            custom = _point(data.get("customOrigin"))
            payload.update(start=str(start), end=str(end), customOrigin=custom, stops=[])
            for stop in stops:
                day = fields.Date.to_date(stop.get("day"))
                payload["stops"].append(dict(id=stop["id"], stamp=stop["stamp"],
                                             day=str(day) if day else None,
                                             pin=_point(stop.get("pin"))))
        if current:
            current.write(dict(payload=payload, revision=current.revision + 1))
        else:
            current = self.sudo().with_context({}).create(dict(
                owner_id=self.env.uid, name=name, payload=payload))
        return dict(id=current.id, revision=current.revision)
