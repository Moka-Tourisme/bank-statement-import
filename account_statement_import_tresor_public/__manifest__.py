# Copyright 2019 ForgeFlow, S.L.
# Copyright 2020 CorporateHub (https://corporatehub.eu)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "Bank Statement Tresor Public Import",
    "summary": "Import tresor public files as Bank Statements in Odoo",
    "author": "MokaTourisme",
    "version": "18.0.1.0.0",
    "category": "Accounting",
    "website": "https://github.com/OCA/bank-statement-import",
    "license": "AGPL-3",
    "installable": True,
    "depends": [
        "account_statement_import_sheet_file",
    ],
    "data": [
        "data/map_data.xml",
        "views/account_statement_import_sheet_mapping.xml",
    ],
}
