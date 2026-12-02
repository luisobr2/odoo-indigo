# -*- coding: utf-8 -*-
"""Pintor puesto despues de pintura (Majela, 2-dic-2026).

Una puerta que se pinta en Indigo mientras la orden sigue en CNC salta a
instalacion al agendarla, sin pasar por la etapa de pintura: nadie pidio el
pintor y no se genero su pago. Para ponerlo, Majela la devolvia a pintura.

Lo que se comprueba:

  * poner el pintor a una orden ya pintada genera su pago, sin moverla;
  * cambiarlo mientras el pago esta en borrador lo pasa al nuevo pintor;
  * si ya esta aprobado o pagado, no se deja cambiar;
  * quitarlo con el pago en borrador quita el pago;
  * guardar el mismo pintor otra vez no genera nada.
"""
from odoo.exceptions import UserError
from odoo.tests import tagged

from .test_indigo_paint_stages import _PaintCase


@tagged("indigo", "post_install", "-at_install")
class TestIndigoLatePainter(_PaintCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.scheduled = cls.env.ref("indigo_decors.stage_install_scheduled")

    def _skipped_paint(self, stage=None):
        """Una orden que paso de CNC a instalacion sin entrar en pintura."""
        order = self._order()
        order.stage_id = (stage or self.ready).id
        self.assertFalse(order.painter_id)
        self.assertFalse(self._painter_payout(order))
        return order

    def test_painter_set_after_painting_generates_the_pay(self):
        order = self._skipped_paint()
        order.painter_id = self.elio.id
        lines = self._painter_payout(order)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines.payout_id.contractor_id, self.elio)
        self.assertEqual(lines.rate, 4.0)
        self.assertAlmostEqual(lines.quantity, 20.0)
        self.assertEqual(order.stage_id, self.ready, "la orden no se mueve")
        self.assertTrue(order.message_ids.filtered(lambda m: "after painting" in (m.body or "")))

    def test_any_painter_is_allowed_after_painting(self):
        """Fuera de las etapas de pintura no se mira el taller: Michel
        tambien se puede poner a una puerta ya pintada."""
        order = self._skipped_paint(self.scheduled)
        order.painter_id = self.michel.id
        self.assertEqual(self._painter_payout(order).rate, 8.0)

    def test_changing_the_painter_moves_the_draft_pay(self):
        order = self._skipped_paint()
        order.painter_id = self.elio.id
        old_payout = self._painter_payout(order).payout_id
        order.painter_id = self.mandy.id
        lines = self._painter_payout(order)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines.payout_id.contractor_id, self.mandy)
        self.assertFalse(old_payout.exists(), "la liquidacion vacia de Elio se borra")

    def test_changing_the_painter_after_paying_is_refused(self):
        order = self._skipped_paint()
        order.painter_id = self.elio.id
        self._painter_payout(order).payout_id.action_mark_paid()
        with self.assertRaises(UserError):
            order.painter_id = self.mandy.id
        self.assertEqual(order.painter_id, self.elio)

    def test_clearing_the_painter_removes_the_draft_pay(self):
        order = self._skipped_paint()
        order.painter_id = self.elio.id
        order.painter_id = False
        self.assertFalse(self._painter_payout(order))

    def test_saving_the_same_painter_again_creates_nothing(self):
        """Una orden vieja con pintor y sin pago (de antes de los pagos) no
        se paga por volver a guardar la tarjeta de asignacion."""
        order = self._order()
        order.painter_id = self.elio.id  # en CNC: todavia no se paga
        order.stage_id = self.ready.id
        self.assertFalse(self._painter_payout(order))
        order.write({"painter_id": self.elio.id})
        self.assertFalse(self._painter_payout(order))

    def test_painter_chosen_when_scheduling_the_install(self):
        """El dialogo de agendar manda etapa y pintor en la misma escritura."""
        order = self._order()
        order.write({"stage_id": self.scheduled.id, "painter_id": self.mandy.id})
        lines = self._painter_payout(order)
        self.assertEqual(lines.payout_id.contractor_id, self.mandy)

    def test_without_sqf_nothing_is_paid_until_it_is_loaded(self):
        order = self._skipped_paint()
        order.line_ids.sqf = 0.0
        order.painter_id = self.elio.id
        self.assertFalse(self._painter_payout(order))
        order.line_ids.sqf = 15.0
        self.assertAlmostEqual(self._painter_payout(order).quantity, 15.0)

    def test_painter_in_a_paint_stage_is_paid_on_the_way_out_only(self):
        order = self._order(self.indigo_stage)
        order.painter_id = self.elio.id
        self.assertFalse(self._painter_payout(order))
        order.stage_id = self.ready.id
        self.assertEqual(len(self._painter_payout(order)), 1)

    def test_cancelled_order_pays_nobody(self):
        order = self._skipped_paint()
        order.cancelled_at = "2026-12-01 10:00:00"
        order.painter_id = self.elio.id
        self.assertFalse(self._painter_payout(order))
