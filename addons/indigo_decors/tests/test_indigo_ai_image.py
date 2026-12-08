# -*- coding: utf-8 -*-
"""Mejorar fotos del catalogo con IA (8-dic-2026). OpenAI va simulado."""
import base64
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged

from odoo.addons.indigo_decors.models import indigo_ai_image as mod

# 1x1 PNG
PIXEL = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)
OUT_B64 = base64.b64encode(b"\xff\xd8\xff\xe0fake-jpeg").decode()
KEY = "sk-test" + "A" * 40
SVG_B64 = base64.b64encode(b"<svg onload='alert(1)'/>").decode()


@tagged("indigo", "post_install", "-at_install")
class TestIndigoAiImage(TransactionCase):
    def setUp(self):
        super().setUp()
        self.P = self.env["ir.config_parameter"]
        self.P.sudo().set_param("indigo_decors.openai_api_key", "")
        self.design = self.env["indigo.design"].create({"code": "ZZAI01", "name": "AI test"})
        self.att = self.env["ir.attachment"].create({
            "name": "ZZAI01-DD-black.png",
            "mimetype": "image/png",
            "res_model": "indigo.design",
            "res_id": self.design.id,
            "datas": base64.b64encode(PIXEL),
        })
        self.calls = []

    def _user(self, groups, login):
        return self.env["res.users"].with_context(no_reset_password=True).create({
            "name": login, "login": login + "@test.local",
            "groups_id": [(6, 0, [self.env.ref(g).id for g in groups])],
        })

    def _fake(self, responses):
        responses = list(responses)

        def post(_self, key, payload):
            self.calls.append((key, dict(payload)))
            return responses.pop(0)
        return patch.object(type(self.env["indigo.design"]), "_indigo_ai_post", post)

    def _ok(self, quality="max"):
        return (200, {
            "data": [{"b64_json": OUT_B64}], "output_format": "jpeg", "quality": quality,
            "size": "1024x1024",
            "usage": {"input_tokens": 1100, "output_tokens": 6000,
                      "input_tokens_details": {"image_tokens": 1000, "text_tokens": 100},
                      "output_tokens_details": {"image_tokens": 6000}},
        }, "")

    # -- clave ---------------------------------------------------------

    def test_key_is_never_returned_only_last4(self):
        self.assertEqual(self.P.indigo_get_openai(), {"configured": False, "last4": False})
        res = self.P.indigo_set_openai({"api_key": KEY})
        self.assertEqual(res, {"configured": True, "last4": "AAAA"})
        self.assertNotIn(KEY, str(res))
        with self.assertRaises(ValidationError):
            self.P.indigo_set_openai({"api_key": "not-a-key"})
        self.assertFalse(self.P.indigo_set_openai({"api_key": ""})["configured"])

    def test_only_office_or_management_touch_the_key(self):
        cnc = self._user(["base.group_user", "indigo_decors.group_indigo_cnc"], "ai_cnc")
        with self.assertRaises(AccessError):
            self.P.with_user(cnc).indigo_get_openai()
        with self.assertRaises(AccessError):
            self.P.with_user(cnc).indigo_set_openai({"api_key": KEY})

    # -- mejorar -------------------------------------------------------

    def test_without_key_it_says_where_to_put_it(self):
        with self.assertRaises(UserError):
            self.design.indigo_ai_enhance_image(self.att.id, "clean background")

    def test_enhance_sends_photo_and_prompt_and_saves_nothing(self):
        self.P.indigo_set_openai({"api_key": KEY})
        before = self.env["ir.attachment"].search_count([("res_model", "=", "indigo.design")])
        with self._fake([self._ok()]):
            res = self.design.indigo_ai_enhance_image(self.att.id, "clean background")
        key, payload = self.calls[0]
        self.assertEqual(key, KEY)
        self.assertEqual(payload["model"], "gpt-image-2.6-sunburst")
        self.assertEqual(payload["quality"], "max")
        self.assertEqual(payload["prompt"], "clean background")
        self.assertTrue(payload["images"][0]["image_url"].startswith("data:image/png;base64,"))
        self.assertEqual(res["image"], OUT_B64)
        self.assertEqual(res["mimetype"], "image/jpeg")
        # 1000*8 + 100*5 + 6000*30 = 188500 / 1e6
        self.assertAlmostEqual(res["cost_usd"], 0.1885)
        self.assertEqual(
            self.env["ir.attachment"].search_count([("res_model", "=", "indigo.design")]), before)

    def test_quality_falls_back_to_high_once(self):
        self.P.indigo_set_openai({"api_key": KEY})
        bad = (400, {"error": {"param": "quality", "message": "Invalid value 'max'"}}, "")
        with self._fake([bad, self._ok("high")]):
            res = self.design.indigo_ai_enhance_image(self.att.id, "x")
        self.assertEqual([c[1]["quality"] for c in self.calls], ["max", "high"])
        self.assertEqual(res["quality"], "high")

    def test_openai_errors_become_plain_messages(self):
        self.P.indigo_set_openai({"api_key": KEY})
        with self._fake([(401, {"error": {"message": "bad key"}}, "")]):
            with self.assertRaisesRegex(UserError, "rejected the key"):
                self.design.indigo_ai_enhance_image(self.att.id, "x")

    def test_photo_of_another_design_is_refused(self):
        self.P.indigo_set_openai({"api_key": KEY})
        other = self.env["indigo.design"].create({"code": "ZZAI02"})
        with self.assertRaises(UserError):
            other.indigo_ai_enhance_image(self.att.id, "x")

    def test_painters_cannot_enhance(self):
        self.P.indigo_set_openai({"api_key": KEY})
        cnc = self._user(["base.group_user", "indigo_decors.group_indigo_cnc"], "ai_cnc2")
        with self.assertRaises(AccessError):
            self.design.with_user(cnc).indigo_ai_enhance_image(self.att.id, "x")

    # -- guardar -------------------------------------------------------

    def test_save_adds_a_new_photo_and_keeps_the_original(self):
        res = self.design.indigo_ai_save_image(self.att.id, OUT_B64, "clean background")
        new = self.env["ir.attachment"].browse(res["id"])
        self.assertEqual(new.name, "ZZAI01-DD-ai-black.jpg")
        self.assertEqual((new.res_model, new.res_id), ("indigo.design", self.design.id))
        self.assertIn("clean background", new.description)
        self.assertTrue(self.att.exists())
        self.assertEqual(base64.b64decode(self.att.datas), PIXEL)

    def test_enhancing_an_ai_photo_again_does_not_stack_ai(self):
        first = self.design.indigo_ai_save_image(self.att.id, OUT_B64, "x")
        again = self.design.indigo_ai_save_image(first["id"], OUT_B64, "x")
        self.assertEqual(again["name"], "ZZAI01-DD-ai-black.jpg")

    def test_save_refuses_garbage(self):
        with self.assertRaises(ValidationError):
            self.design.indigo_ai_save_image(self.att.id, "not base64!!", "x")
        # Solo fotos de verdad: ni SVG ni bytes que no son lo que dicen ser.
        with self.assertRaises(ValidationError):
            self.design.indigo_ai_save_image(self.att.id, SVG_B64, "x", "image/svg+xml")
        with self.assertRaises(ValidationError):
            self.design.indigo_ai_save_image(self.att.id, SVG_B64, "x", "image/jpeg")

    def test_only_formats_openai_takes_are_sent(self):
        self.P.indigo_set_openai({"api_key": KEY})
        gif = self.env["ir.attachment"].create({
            "name": "ZZAI01-SD.gif", "mimetype": "image/gif", "res_model": "indigo.design",
            "res_id": self.design.id, "datas": base64.b64encode(b"GIF89a"),
        })
        with self.assertRaisesRegex(UserError, "JPG, PNG or WebP"):
            self.design.indigo_ai_enhance_image(gif.id, "x")
