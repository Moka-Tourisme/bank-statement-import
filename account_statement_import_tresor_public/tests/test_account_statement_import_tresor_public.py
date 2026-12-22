# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from base64 import b64encode
from datetime import date
from os import path

from odoo.tests import common


class TestAccountStatementImportTresorPublic(common.TransactionCase):
    def setUp(self):
        super().setUp()
        self.currency_eur = self.env.ref("base.EUR")
        self.currency_eur.active = True
        # Same trick as account_statement_import_sheet_file: the company
        # currency is not always the one we need
        self.env.cr.execute(
            "UPDATE res_company SET currency_id = %s WHERE id = %s",
            (self.env.ref("base.USD").id, self.env.company.id),
        )
        suspense = self.env["account.account"].create(
            {
                "code": "987654",
                "name": "Suspense Account",
                "account_type": "asset_current",
            }
        )
        self.journal = self.env["account.journal"].create(
            {
                "name": "Tresor public",
                "type": "bank",
                "code": "TPUB",
                "currency_id": self.currency_eur.id,
                "suspense_account_id": suspense.id,
            }
        )
        self.mapping = self.env.ref(
            "account_statement_import_tresor_public.tresor_public_statement_map"
        )

    def _import(self, filename="fixtures/releve_tresor_public.csv", raw=None):
        if raw is None:
            with open(path.join(path.dirname(__file__), filename), "rb") as file:
                raw = file.read()
        wizard = self.env["account.statement.import"].with_context(
            journal_id=self.journal.id
        )
        wizard = wizard.create(
            {
                "statement_filename": "liste_des_operations.csv",
                "statement_file": b64encode(raw),
                "sheet_mapping_id": self.mapping.id,
            }
        )
        wizard.with_context(
            account_statement_import_sheet_file_test=True
        ).import_file_button()
        return self.env["account.bank.statement"].search(
            [("journal_id", "=", self.journal.id)]
        )

    def test_import_current_export(self):
        """The "60 derniers jours" export has no quotes, no value date
        column, 4-digit years and amounts such as "1 206,36"."""
        statement = self._import()
        self.assertEqual(len(statement), 1)
        lines = statement.line_ids.sorted("id")
        self.assertEqual(len(lines), 6)
        for line, amount in zip(
            lines, [272.8, -1.51, 1206.36, -1.26, 10269.03, -45.9]
        ):
            self.assertAlmostEqual(line.amount, amount)
        self.assertEqual(lines[0].date, date(2026, 11, 4))
        self.assertEqual(lines[-1].date, date(2026, 11, 9))
        self.assertEqual(lines[2].payment_ref[:14], "REMISE CB NO 0")
        self.assertAlmostEqual(
            statement.balance_end_real - statement.balance_start,
            sum(lines.mapped("amount")),
        )

    def test_import_twice_skips_duplicates(self):
        self._import()
        # Second import of the same file: nothing new, so the wizard refuses.
        with self.assertRaises(Exception):
            self._import()
