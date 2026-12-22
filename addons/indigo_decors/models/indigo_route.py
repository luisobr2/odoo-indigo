"""Personal itineraries reference live visits. Saving never reschedules an order."""
import hashlib
import math

from psycopg2.errors import UniqueViolation

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


def _stamp(order_id, kind, day, address, zipcode):
    parts = [order_id, kind, day, address, zipcode]
    return hashlib.sha256(repr(parts).encode()).hexdigest()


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
            row["stamp"] = _stamp(row["id"], row["visit_type"], row["visit_date"],
                                  row["client_address"], row["client_zip"])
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
    def _review_stops(self, data):
        stops = data.get("stops")
        if (not isinstance(stops, list) or not stops or len(stops) > 500 or
                not all(isinstance(s, dict) and type(s.get("id")) is int and
                        isinstance(s.get("stamp"), str) for s in stops)):
            raise ValidationError(_("Invalid stops."))
        ids = [s["id"] for s in stops]
        if len(set(ids)) != len(ids):
            raise ValidationError(_("Duplicate stop."))
        # Use the caller's record rules even for archived orders.
        orders = self.env["indigo.order"].with_context(active_test=False).search([("id", "in", ids)])
        by_id = {o.id: o for o in orders}
        zips = {o.client_zip for o in orders if o.client_zip}
        centers = {g.zip: [g.latitude, g.longitude] for g in
                   self.env["indigo.zip.geo"].search([("zip", "in", list(zips))])}
        results = []
        for stop in stops:
            o = by_id.get(stop["id"])
            if not o:
                results.append(dict(id=stop["id"], reason="unavailable"))
                continue
            # Recover the original visit type/date for drafts created before
            # those fields were recorded. A stage alone cannot identify a trip.
            kind = stop.get("kind")
            if kind not in (None, "measure", "install"):
                raise ValidationError(_("Invalid visit type."))
            date = stop.get("date")
            address_known = False
            for candidate, planned in (("measure", o.measurement_date), ("install", o.installation_date)):
                for day in (planned or False, stop.get("day"),
                            data.get("start"), date, False):
                    original_day = fields.Date.to_date(day) if day else False
                    if _stamp(o.id, candidate, original_day, o.client_address, o.client_zip) == stop["stamp"]:
                        kind, date, address_known = candidate, str(original_day) if original_day else False, True
                        break
                if address_known:
                    break
            stage = o.stage_id.code
            finished = stage in ("installed", "invoiced", "closed")
            measured = stage in ("measured", "ready_digitalization", "cnc", "painting",
                                 "painting_indigo", "ready_install", "install_scheduled")
            current_date = str(o.visit_date) if o.visit_date else False
            if o.cancelled_at:
                reason = "cancelled"
            elif o.on_hold:
                reason = "on_hold"
            elif finished or (kind == "measure" and measured) or (not kind and stage == "measured"):
                reason = "completed"
            elif not o.active or not o.visit_type:
                reason = "unavailable"
            elif kind and kind != o.visit_type:
                reason = "type"
            elif not address_known and kind and date != current_date:
                reason = "address_date"
            elif not address_known:
                reason = "address" if kind or not stop.get("day") or stop.get("day") == current_date else "changed"
            elif date != current_date:
                reason = "date"
            else:
                reason = "pending"
            point = _point(stop.get("pin")) or _point(stop.get("location"))
            if point is None and address_known:
                point = centers.get(o.client_zip)
            results.append(dict(id=o.id, name=o.name, reason=reason, kind=kind, date=date,
                                point=point, day=date or stop.get("day") or data.get("start")))
        return results

    @api.model
    def _archive(self, data, rows):
        if not rows:
            return
        if not isinstance(data.get("name", ""), str) or not data.get("start") or not data.get("end"):
            raise ValidationError(_("Invalid route."))
        title = data.get("name", "").strip()[:80]
        start = str(fields.Date.to_date(data.get("start")))
        stops = []
        for s, row in zip(data["stops"], rows):
            if not row.get("name"):
                continue
            stops.append(dict(id=s["id"], stamp=s["stamp"], pin=_point(s.get("pin")),
                              location=row["point"], day=str(fields.Date.to_date(row["day"])),
                              kind=row["kind"], date=row["date"]))
        if not stops:
            return
        custom = _point(data.get("customOrigin"))
        fingerprint = hashlib.sha256(repr((title, start, custom, [
            (s["id"], s["stamp"], s["day"], s["pin"]) for s in stops
        ])).encode()).hexdigest()
        History = self.env["indigo.route.history"].sudo().with_context({})
        uid = self.env.uid
        if History.search_count([("owner_id", "=", uid), ("fingerprint", "=", fingerprint)]):
            return
        miles = data.get("miles")
        if type(miles) not in (int, float) or not 0 <= miles < 1000000:
            miles = None
        payload = dict(name=title, start=start, end=str(fields.Date.to_date(data.get("end"))),
                       stops=stops, customOrigin=custom, origin=_point(data.get("origin")),
                       miles=miles, **_preferences(data))
        # A refresh and a second tab may archive the same itinerary concurrently.
        try:
            with self.env.cr.savepoint():
                History.create(dict(owner_id=uid, fingerprint=fingerprint, payload=payload))
        except UniqueViolation as exc:
            # Another tab committed after this transaction's snapshot.
            if exc.diag.constraint_name != "indigo_route_history_snapshot":
                raise

    @api.model
    def planner_review(self, data):
        self._mine()
        rows = self._review_stops(data)
        if data.get("action") == "archive" or any(r["reason"] in ("completed", "cancelled") for r in rows):
            self._archive(data, rows)
        return rows

    @api.model
    def planner_history(self, data):
        self._mine()
        History = self.env["indigo.route.history"].sudo().with_context({})
        domain = [("owner_id", "=", self.env.uid)]
        if type(data.get("before")) is int:
            domain.append(("id", "<", data["before"]))
        entries = History.search(domain, order="id desc", limit=21)
        result = []
        for entry in entries[:20]:
            route = entry.payload
            rows = self._review_stops(route)
            visible = all(row.get("name") for row in rows)
            if visible:
                result.append(dict(route, key=entry.id, rows=rows))
        return dict(entries=result, before=entries[19].id if len(entries) > 20 else None)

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
            live = {v["id"]: v for v in visits}
            for stop in stops:
                row = live[stop["id"]]
                day = fields.Date.to_date(stop.get("day"))
                payload["stops"].append(dict(id=stop["id"], stamp=stop["stamp"],
                                             day=str(day) if day else None, kind=row["visit_type"],
                                             date=fields.Date.to_string(row["visit_date"]) or False,
                                             pin=_point(stop.get("pin"))))
            self._archive(data, self._review_stops(data))
        if current:
            current.write(dict(payload=payload, revision=current.revision + 1))
        else:
            current = self.sudo().with_context({}).create(dict(
                owner_id=self.env.uid, name=name, payload=payload))
        return dict(id=current.id, revision=current.revision)


class IndigoRouteHistory(models.Model):
    _name = "indigo.route.history"
    _description = "Personal visit itinerary history"
    _order = "id desc"

    owner_id = fields.Many2one("res.users", required=True, ondelete="cascade", index=True)
    fingerprint = fields.Char(required=True)
    payload = fields.Json(required=True)
    _sql_constraints = [("snapshot", "unique(owner_id, fingerprint)", "Already archived.")]
