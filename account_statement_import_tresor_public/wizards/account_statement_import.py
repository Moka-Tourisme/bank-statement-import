# Copyright 2004-2020 Odoo S.A.
# Licence LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import base64
import csv
import hashlib
import io
import logging
import re
import unicodedata
from datetime import datetime

from odoo import _, models
from odoo.exceptions import UserError

logger = logging.getLogger(__name__)


class AccountStatementImport(models.TransientModel):
    _inherit = "account.statement.import"

    def _import_file(self):
        self.ensure_one()
        result = {
            "statement_ids": [],
            "notifications": [],
        }
        logger.info(
            "Start to import bank statement file %s", self.statement_filename
        )

        file_data = base64.b64decode(self.statement_file)

        if self.sheet_mapping_id.is_tresor_public:
            file_data = self._convert_tresor_public(file_data)

        self.import_single_file(file_data, result)
        logger.debug("result=%s", result)
        if not result["statement_ids"]:
            raise UserError(
                _(
                    "You have already imported this file, or this file "
                    "only contains already imported transactions."
                )
            )
        self.env["ir.attachment"].create(self._prepare_create_attachment(result))
        return result

    @staticmethod
    def _tresor_public_key(value):
        """Lower-case, accent-free label used to find columns by name."""
        value = unicodedata.normalize("NFKD", value or "")
        value = "".join(c for c in value if not unicodedata.combining(c))
        return value.replace(":", "").strip().lower()

    @staticmethod
    def _tresor_public_date(value):
        """Return the date as dd/mm/yy, which is what the mapping expects.

        The current export writes four-digit years (04/11/2026), older ones
        two-digit years.
        """
        for fmt in ("%d/%m/%Y", "%d/%m/%y"):
            try:
                return datetime.strptime(value, fmt).strftime("%d/%m/%y")
            except ValueError:
                continue
        return None

    def _convert_tresor_public(self, file_data):
        """Convert a Tresor Public CSV file to the standard sheet format.

        The export starts with a few lines about the account, then a header
        line (Date, Libellé, Débit, Crédit, optionally Valeur) and the
        transactions. Everything is located by label, not by position, so
        that the old (quoted, with a value date) and the current "60 derniers
        jours" layouts are both read.

        Returns the converted file content as bytes.
        """
        try:
            decoded = file_data.decode("utf-8-sig")
        except UnicodeDecodeError:
            decoded = file_data.decode("cp1252")
        reader = csv.reader(
            decoded.splitlines(True),
            delimiter=";",
            quoting=csv.QUOTE_NONE,
            doublequote=False,
        )
        rows = [
            [cell.replace('"', "").strip() for cell in row] for row in reader
        ]

        key = self._tresor_public_key
        header_idx = next(
            (
                idx
                for idx, row in enumerate(rows)
                if key(row[0] if row else "") == "date"
                and "libelle" in [key(cell) for cell in row]
            ),
            None,
        )
        if header_idx is None:
            raise UserError(
                _(
                    "This file does not look like a Tresor Public export: "
                    "the line with the columns Date, Libellé, Débit and "
                    "Crédit was not found."
                )
            )
        columns = {key(cell): idx for idx, cell in enumerate(rows[header_idx])}

        # Account number and name: a label line followed by a value line
        account = {"numero de compte": "", "intitule du compte": ""}
        for idx, row in enumerate(rows[:header_idx]):
            labels = [key(cell) for cell in row]
            if "numero de compte" in labels and idx + 1 < header_idx:
                values = rows[idx + 1]
                for pos, label in enumerate(labels):
                    if label in account and pos < len(values):
                        account[label] = values[pos]
                break

        def _cell(row, name):
            pos = columns.get(name)
            return row[pos] if pos is not None and pos < len(row) else ""

        def _amount(value):
            value = re.sub(r"\s", "", value)
            return value or "0,0"

        data_transactions = []
        for row in rows[header_idx + 1 :]:
            tx_date = self._tresor_public_date(_cell(row, "date"))
            if not tx_date:
                continue
            line = [
                account["numero de compte"],
                account["intitule du compte"],
                "EUR",
                tx_date,
                _cell(row, "libelle"),
                _amount(_cell(row, "debit")),
                _amount(_cell(row, "credit")),
            ]
            # Hash only the transaction-specific fields, so that spaces in
            # the account name do not change the id between exports
            line.append(
                hashlib.md5(
                    str([x.strip() for x in line] + [_cell(row, "valeur")]).encode(
                        "utf-8"
                    )
                ).hexdigest()
            )
            data_transactions.append(line)

        output = io.StringIO(newline="")
        writer = csv.writer(
            output, delimiter=";", quotechar='"', quoting=csv.QUOTE_MINIMAL
        )
        writer.writerow(
            [
                "Numéro de compte",
                "Intitulé du compte",
                "Devise",
                "Date",
                "Libellé",
                "Débit",
                "Crédit",
                "Id",
            ]
        )
        writer.writerows(data_transactions)
        # Remove all quotes
        return output.getvalue().replace('"', "").encode("utf-8")

    def _convert_file(self, data_file):
        """Kept for backward compatibility. Use _convert_tresor_public."""
        return self._convert_tresor_public(
            open(data_file, 'rb').read()
        )
