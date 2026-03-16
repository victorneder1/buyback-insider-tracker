import tempfile
import unittest
from datetime import date
from pathlib import Path

from cvm_monitor.analytics import build_analytics_tables
from cvm_monitor.config import AppConfig, CompanyFilter, SmtpConfig
from cvm_monitor.cvm_client import parse_live_document_rows
from cvm_monitor.exporter import build_monthly_summary
from cvm_monitor.monitor import build_company_index, filter_documents, sort_key
from cvm_monitor.notifier import EmailNotifier, build_email_message, build_teams_payload
from cvm_monitor.pdf_parser import parse_section


def build_config() -> AppConfig:
    temp_dir = Path(tempfile.gettempdir()) / "cvm-monitor-tests"
    return AppConfig(
        companies=[CompanyFilter(name="Totvs", cvm_code="19992")],
        poll_interval_seconds=60,
        recent_limit=100,
        history_start_date=date(2024, 1, 1),
        state_file=temp_dir / "seen_documents.json",
        documents_db_file=temp_dir / "documents.db",
        parsed_data_file=temp_dir / "parsed_documents.json",
        pdf_cache_dir=temp_dir / "pdfs",
        export_xlsx_path=temp_dir / "export.xlsx",
        teams_webhook_url=None,
        smtp=SmtpConfig(
            host=None,
            port=587,
            user=None,
            password=None,
            from_email=None,
            to_emails=[],
        ),
    )


class MonitorTests(unittest.TestCase):
    def test_filter_documents_matches_only_art11_and_classifies_kind(self) -> None:
        companies = [CompanyFilter(name="Totvs", cvm_code="19992")]
        documents = [
            {
                "Codigo_CVM": "19992",
                "Categoria": "Valores Mobiliários negociados e detidos (art. 11 da Instr. CVM nº 358)",
                "Tipo": "Posição Consolidada",
                "Protocolo_Entrega": "ABC",
                "Data_Referencia": "2025-12-01",
                "Data_Entrega": "2026-01-09",
                "Versao": "1",
            },
            {
                "Codigo_CVM": "19992",
                "Categoria": "Comunicado ao Mercado",
                "Tipo": "Aquisição/Alienação de Participação Acionária (art. 12 da Instr. CVM nº 358)",
                "Protocolo_Entrega": "DEF",
                "Data_Referencia": "2026-01-01",
                "Data_Entrega": "2026-02-09",
                "Versao": "1",
            },
        ]

        filtered = filter_documents(documents, companies, "2024-01-01")

        self.assertEqual(1, len(filtered))
        self.assertEqual("Totvs", filtered[0]["company_alias"])
        self.assertEqual("consolidada", filtered[0]["document_kind"])

    def test_build_company_index_supports_cnpj_and_cvm_code(self) -> None:
        companies = [CompanyFilter(name="Vale", cvm_code="4170", cnpj="33.592.510/0001-54")]

        index = build_company_index(companies)

        self.assertEqual("Vale", index[("cvm_code", "4170")].name)
        self.assertEqual("Vale", index[("cnpj", "33.592.510/0001-54")].name)

    def test_filter_documents_accepts_live_enet_category_and_dedupes_by_download_link(self) -> None:
        companies = [CompanyFilter(name="Totvs", cvm_code="19992")]
        documents = [
            {
                "Codigo_CVM": "19992",
                "Categoria": "Valores Mobiliários Negociados e Detidos",
                "Tipo": "Posição Consolidada",
                "Protocolo_Entrega": "019992IPE010220260123456789-00",
                "Link_Download": "https://example.com/doc.pdf",
                "Data_Referencia": "2026-02-01",
                "Data_Entrega": "2026-03-10",
                "Versao": "1",
            },
            {
                "Codigo_CVM": "19992",
                "Categoria": "Valores Mobiliários Negociados e Detidos",
                "Tipo": "Posição Consolidada",
                "Protocolo_Entrega": "ENET:19992:1488096:1012802:1",
                "Link_Download": "https://example.com/doc.pdf",
                "Data_Referencia": "2026-02-01",
                "Data_Entrega": "2026-03-10",
                "Versao": "1",
            },
        ]

        filtered = filter_documents(documents, companies, "2024-01-01")

        self.assertEqual(1, len(filtered))
        self.assertEqual("019992IPE010220260123456789-00", filtered[0]["Protocolo_Entrega"])

    def test_sort_key_prefers_latest_delivery_and_consolidated_priority(self) -> None:
        consolidated = {
            "Data_Entrega": "2026-01-03",
            "Data_Referencia": "2025-12-31",
            "Versao": "1",
            "document_kind": "consolidada",
        }
        individual = {
            "Data_Entrega": "2026-01-03",
            "Data_Referencia": "2025-12-31",
            "Versao": "1",
            "document_kind": "individual",
        }

        self.assertGreater(sort_key(consolidated), sort_key(individual))

    def test_teams_payload_uses_parse_status_and_kind(self) -> None:
        payload = build_teams_payload(
            {
                "company_alias": "Totvs",
                "Categoria": "Valores Mobiliários negociados e detidos (art. 11 da Instr. CVM nº 358)",
                "Tipo": "Posição Consolidada",
                "Data_Entrega": "2026-03-11",
                "Data_Referencia": "2026-03-11",
                "Versao": "1",
                "Protocolo_Entrega": "ABC123",
                "Link_Download": "https://example.com/doc",
                "document_kind": "consolidada",
                "parse_status": "success",
            }
        )

        attachment = payload["attachments"][0]
        self.assertEqual("application/vnd.microsoft.card.adaptive", attachment["contentType"])
        self.assertIn("consolidada", attachment["content"]["body"][1]["text"])

    def test_email_notifier_is_disabled_without_smtp(self) -> None:
        notifier = EmailNotifier(build_config())
        self.assertFalse(notifier.is_enabled)

    def test_build_email_message_contains_processing_status(self) -> None:
        message = build_email_message(
            "from@example.com",
            ["to@example.com"],
            {
                "company_alias": "Totvs",
                "document_kind": "consolidada",
                "Data_Referencia": "2026-03-01",
                "Data_Entrega": "2026-03-11",
                "Protocolo_Entrega": "ABC123",
                "parse_status": "success",
                "Link_Download": "https://example.com/doc",
            },
        )

        self.assertIn("Status do parse: success", message.get_content())

    def test_parse_section_marks_buyback_for_treasury(self) -> None:
        section = """
        FORMULÁRIO INDIVIDUAL
        Denominação da Companhia: TOTVS S.A.
        Nome: TOTVS S.A. CPF/CNPJ: 53.113.791/0001-22
        Qualificação: Companhia - Tesouraria
        Saldo Inicial Valor Mobiliário Derivativo Características dos Títulos Quantidade Ações ON 100
        Movimentações no Mês Valor Mobiliário/Derivativo Características dos Títulos Intermediário Operação Dia Quantidade Preço Volume (R$)
        Ações ON Itaú Corretora COMPRA 15 3.440 10,00000 34.400,00
        Saldo Final Valor Mobiliário Derivativo Características dos Títulos Quantidade Ações ON 3.540
        """
        document = {
            "Protocolo_Entrega": "ABC123",
            "company_alias": "Totvs",
            "document_kind": "individual",
        }

        movements = parse_section(section, document)

        self.assertEqual(1, movements[0]["is_buyback"])
        self.assertEqual("individual", movements[0]["document_kind"])

    def test_build_monthly_summary_separates_document_kinds(self) -> None:
        documents = [
            {
                "company_alias": "Totvs",
                "document_kind": "consolidada",
                "Data_Referencia": "2026-03-01",
                "Data_Entrega": "2026-04-08",
                "Protocolo_Entrega": "A",
            },
            {
                "company_alias": "Totvs",
                "document_kind": "individual",
                "Data_Referencia": "2026-03-01",
                "Data_Entrega": "2026-04-08",
                "Protocolo_Entrega": "B",
            },
        ]
        movements = [
            {
                "company_alias": "Totvs",
                "document_kind": "consolidada",
                "reference_date": "2026-03-01",
                "delivery_date": "2026-04-08",
                "quantity": 10.0,
                "financial_volume": 100.0,
                "is_buyback": 0,
            },
            {
                "company_alias": "Totvs",
                "document_kind": "individual",
                "reference_date": "2026-03-01",
                "delivery_date": "2026-04-08",
                "quantity": 5.0,
                "financial_volume": 50.0,
                "is_buyback": 1,
            },
        ]

        rows = build_monthly_summary(documents, movements)

        self.assertEqual(2, len(rows))
        self.assertEqual(2026, rows[0][1])
        self.assertEqual(4, rows[0][2])
        self.assertEqual(2026, rows[0][3])
        self.assertEqual(3, rows[0][4])
        self.assertNotEqual(rows[0][5], rows[1][5])

    def test_build_analytics_tables_groups_buybacks_and_insiders(self) -> None:
        analytics = build_analytics_tables(
            [
                {
                    "company_alias": "Totvs",
                    "document_kind": "individual",
                    "is_buyback": 1,
                    "no_operations": 0,
                    "operation_type": "movimentacao",
                    "quantity": 100.0,
                    "price_avg": 10.0,
                    "financial_volume": 1000.0,
                    "delivery_date": "2026-02-09",
                    "reference_date": "2026-01-01",
                },
                {
                    "company_alias": "Totvs",
                    "document_kind": "consolidada",
                    "holder_group": "Conselho Administração",
                    "holder_role": "Conselho Administração",
                    "no_operations": 0,
                    "operation_type": "compra",
                    "quantity": 50.0,
                    "price_avg": 20.0,
                    "financial_volume": 1000.0,
                    "delivery_date": "2026-02-09",
                    "reference_date": "2026-01-01",
                },
                {
                    "company_alias": "Totvs",
                    "document_kind": "consolidada",
                    "holder_group": "Diretoria",
                    "holder_role": "Diretoria",
                    "no_operations": 0,
                    "operation_type": "venda",
                    "quantity": 25.0,
                    "price_avg": 30.0,
                    "financial_volume": 750.0,
                    "delivery_date": "2026-02-09",
                    "reference_date": "2026-01-01",
                },
            ]
        )

        self.assertEqual(1, len(analytics["buybacks_executed"]))
        self.assertEqual("Totvs", analytics["buybacks_executed"][0]["company_alias"])
        self.assertEqual(100.0, analytics["buybacks_executed"][0]["shares_reacquired"])
        self.assertEqual("Conselho Administração", analytics["insiders_buying"][0]["organ"])
        self.assertEqual("Diretoria", analytics["insiders_selling"][0]["organ"])


    def test_parse_live_document_rows_extracts_recent_enet_document(self) -> None:
        rows = (
            "01999-2$&TOTVS S.A.$&Valores Mobiliários Negociados e Detidos$&Posição Consolidada$&"
            "<spanOrder></spanOrder> - $&<spanOrder>20260201</spanOrder> 02/2026$&"
            "<spanOrder>20260310</spanOrder> 10/03/2026 18:00$&Ativo$&1$&AP$&"
            "<i class='fi-download' title='Download' onclick=OpenDownloadDocumentos('1012802','1','1488096','IPE')> </i>$"
        )

        parsed = parse_live_document_rows(rows, "19992")

        self.assertEqual(1, len(parsed))
        self.assertEqual("19992", parsed[0]["Codigo_CVM"])
        self.assertEqual("2026-02-01", parsed[0]["Data_Referencia"])
        self.assertEqual("2026-03-10", parsed[0]["Data_Entrega"])
        self.assertEqual(
            "https://www.rad.cvm.gov.br/ENET/frmDownloadDocumento.aspx?Tela=ext&descTipo=IPE&CodigoInstituicao=1&numProtocolo=1488096&numSequencia=1012802&numVersao=1",
            parsed[0]["Link_Download"],
        )
        self.assertEqual("ENET:19992:1488096:1012802:1", parsed[0]["Protocolo_Entrega"])


if __name__ == "__main__":
    unittest.main()
