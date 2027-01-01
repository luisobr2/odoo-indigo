import base64
import io
from unittest.mock import patch
from PIL import Image
from odoo.tests import TransactionCase, tagged
from odoo.exceptions import AccessError, UserError, ValidationError


def photo(color="black", size=(60, 60)):
    data = io.BytesIO()
    Image.new("RGB", size, color).save(data, format="PNG")
    return base64.b64encode(data.getvalue()).decode()


@tagged("indigo", "post_install", "-at_install")
class TestCatalogDraft(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        def user(role, login):
            groups = ["base.group_user", "indigo_decors.group_indigo_" + role]
            return cls.env["res.users"].with_context(no_reset_password=True).create({
                "name": login, "login": login + "@test.local",
                "groups_id": [(6, 0, [cls.env.ref(g).id for g in groups])]})
        cls.manager = user("manager", "draftmanager")
        cls.manager.write({"groups_id": [(4, cls.env.ref("sales_team.group_sale_manager").id),
                                         (4, cls.env.ref("website.group_website_designer").id)]})
        cls.office = user("office", "draftoffice")
        cls.cnc = user("cnc", "draftcnc")
        cls.D = cls.env["indigo.catalog.draft"].with_user(cls.manager)
        cls.Design = cls.env["indigo.design"]
        cls.code = "ID97003-DD"
        cls.env["ir.config_parameter"].sudo().set_param("indigo_decors.openai_api_key", "fake")

    def stage(self):
        return self.D.catalog_stage(self.code, "black", photo())

    def test_private(self):
        first = self.stage()
        self.assertEqual(self.stage(), first)
        self.assertFalse(self.D.catalog_status(self.code)["design_id"])
        self.assertNotIn("image", first)
        self.assertEqual(self.D.catalog_result(first["draft_id"], True)["image"], photo())
        with self.assertRaises(AccessError):
            self.D.with_user(self.office).catalog_result(first["draft_id"], True)
        with self.assertRaises(AccessError):
            self.D.with_user(self.cnc).catalog_stage(self.code, "black", photo())
        with self.assertRaises(AccessError):
            self.D.browse(first["draft_id"]).write({"state": "queued"})

    def test_validate(self):
        for bad in ("!", "PHN2Zz4=", photo(size=(40, 100))):
            with self.assertRaises(ValidationError):
                self.D.catalog_stage(self.code, "black", bad)
        with self.assertRaises(AccessError):
            self.D.catalog_stage(self.code, "black", attachment_id=99999)
        with self.assertRaises(ValidationError):
            self.D.catalog_stage("ID1-DD-B", "white", photo())

    def test_generate_new_and_save(self):
        first = self.stage()
        def queue():
            return self.D.catalog_generate(first["draft_id"], "white", "Keep all six rosettes")
        queued = queue()
        self.assertEqual(queued["state"], "queued")
        self.assertEqual(queue(), queued)
        job = self.env["indigo.catalog.draft"]._claim()
        self.assertEqual(job, queued["draft_id"])
        self.assertFalse(self.env["indigo.catalog.draft"]._claim())
        with patch.object(type(self.Design), "_indigo_ai_post", return_value=(200, {
            "data": [{"b64_json": photo("white")}], "output_format": "png"}, "")) as api:
            self.env["indigo.catalog.draft"].browse(job)._generate()
            self.env["indigo.catalog.draft"].browse(job)._generate()
            self.assertEqual(api.call_count, 1)
            self.assertIn("white", api.call_args.args[-1]["prompt"])
        result = self.D.catalog_result(job, True)
        self.assertEqual(result["image"], photo("white"))
        self.assertEqual(queue()["draft_id"], job)
        self.assertFalse(self.D.catalog_status(self.code)["design_id"])
        with self.assertRaises(ValidationError):
            self.D.catalog_save(job, 0, result["sha256"])
        original = self.D.catalog_save(first["draft_id"], 0, first["sha256"], True)
        did = original["design_id"]
        self.assertTrue(self.D.catalog_status(self.code)["published"])
        added = self.D.catalog_save(job, did, result["sha256"])
        self.assertEqual(added["name"], self.code+"-ai-white.png")
        self.assertFalse(self.D.catalog_save(job, did, result["sha256"])["added"])
        self.assertEqual(len(self.D.catalog_status(self.code)["photos"]), 2)
        self.assertEqual(self.D.catalog_stage(self.code, "black", attachment_id=original["attachment_id"]), first)
        other = self.D.catalog_stage(self.code, "white", photo("gray"))
        with self.assertRaises(ValidationError):
            self.D.catalog_save(other["draft_id"], did, other["sha256"])

    def test_family_configuration_and_cover(self):
        original = self.stage()
        first = self.D.catalog_save(original["draft_id"], 0, original["sha256"], True)
        did = first["design_id"]
        before = self.D.catalog_status(self.code)
        self.assertEqual(before["allowed_colors"], "black,white,bronze")
        self.assertEqual(before["cover_id"], first["attachment_id"])
        self.assertIn("type=DD", before["product_path"])
        white = self.D.catalog_stage(self.code, "white", photo("white"))
        add = self.D.catalog_save(white["draft_id"], did, white["sha256"])
        with self.assertRaises(ValidationError):
            self.D.catalog_configure(self.code, before["revision"], ["black"])
        status = self.D.catalog_status(self.code)
        self.assertEqual(status["cover_id"], before["cover_id"])
        for colors in ([], ["gray"], ["black", "black"], ["white"]):
            with self.assertRaises(ValidationError):
                self.D.catalog_configure(self.code, status["revision"], colors)
        other = self.code[:-2] + "SD"
        source = self.D.catalog_stage(other, "black", photo(size=(45, 100)))
        companion = self.D.catalog_save(source["draft_id"], 0, source["sha256"], True)
        status = self.D.catalog_status(self.code)
        self.assertTrue(status["published"])
        self.assertTrue(self.D.catalog_status(other)["published"])
        with self.assertRaises(ValidationError):
            self.D.catalog_cover(did, companion["attachment_id"])
        with self.assertRaises(AccessError):
            self.D.with_user(self.cnc).catalog_cover(did, first["attachment_id"])
        final = self.D.catalog_configure(self.code, status["revision"], ["white", "black"], add["attachment_id"])
        self.assertEqual(final["allowed_colors"], "white,black")
        self.assertEqual(final["cover_id"], add["attachment_id"])
        self.assertEqual(self.Design.browse(did).catalog_default_finish(), "white")
        self.assertEqual(len(final["photos"]), 2)
        self.assertEqual(self.D.catalog_status(other)["cover_id"], companion["attachment_id"])

    def test_failed_not_retried(self):
        first = self.stage()
        job = self.D.catalog_generate(first["draft_id"], "bronze")["draft_id"]
        model = self.env["indigo.catalog.draft"]
        self.assertEqual(model._claim(), job)
        with patch.object(type(self.Design), "_indigo_ai_post", side_effect=UserError("timeout")):
            model.browse(job)._generate()
        self.assertEqual(self.D.catalog_generate(first["draft_id"], "bronze")["state"], "failed")
        self.assertFalse(model._claim())

    def test_full_resolution(self):
        design = self.Design.create({"code": self.code, "door_type": "DD"})
        staged = self.D.catalog_stage(self.code, "white", photo("white", (1940, 1940)))
        saved = self.D.catalog_save(staged["draft_id"], design.id, staged["sha256"])
        self.assertEqual(self.D.catalog_stage(self.code, "white", attachment_id=saved["attachment_id"]), staged)

    def test_existing_design(self):
        did = self.Design.create({"code": self.code, "door_type": "DD", "allowed_colors": "black,white"})
        white = self.D.catalog_stage(self.code, "white", photo("white"))
        self.assertTrue(self.D.catalog_save(white["draft_id"], did.id, white["sha256"])["added"])
        office = self.D.with_user(self.office)
        black = office.catalog_stage(self.code, "black", photo())
        self.assertTrue(office.catalog_save(black["draft_id"], did.id, black["sha256"])["added"])
        bronze = self.D.catalog_stage(self.code, "bronze", photo("brown"))
        with self.assertRaises(ValidationError):
            self.D.catalog_save(bronze["draft_id"], did.id, bronze["sha256"])
