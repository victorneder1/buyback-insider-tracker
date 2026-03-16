from __future__ import annotations

import json
import smtplib
from email.message import EmailMessage
from urllib.request import Request, urlopen

from .config import AppConfig


class TeamsNotifier:
    def __init__(self, config: AppConfig) -> None:
        self.webhook_url = config.teams_webhook_url

    @property
    def is_enabled(self) -> bool:
        return bool(self.webhook_url)

    def notify_documents(self, documents: list[dict[str, str]]) -> list[str]:
        if not self.is_enabled or not documents:
            return []

        delivered: list[str] = []
        for document in documents:
            payload = build_teams_payload(document)
            body = json.dumps(payload).encode("utf-8")
            request = Request(
                self.webhook_url,
                data=body,
                headers={"Content-Type": "application/json; charset=utf-8"},
                method="POST",
            )
            with urlopen(request, timeout=30) as response:
                if response.status < 200 or response.status >= 300:
                    raise RuntimeError(f"Teams respondeu com status {response.status}.")
            delivered.append(document["Protocolo_Entrega"])

        return delivered


class EmailNotifier:
    def __init__(self, config: AppConfig) -> None:
        self.smtp = config.smtp

    @property
    def is_enabled(self) -> bool:
        return self.smtp.is_enabled

    def notify_documents(self, documents: list[dict[str, str]]) -> list[str]:
        if not self.is_enabled or not documents:
            return []

        delivered: list[str] = []
        with smtplib.SMTP(self.smtp.host, self.smtp.port, timeout=30) as client:
            client.starttls()
            if self.smtp.user and self.smtp.password:
                client.login(self.smtp.user, self.smtp.password)
            for document in documents:
                message = build_email_message(self.smtp.from_email or "", self.smtp.to_emails, document)
                client.send_message(message)
                delivered.append(document["Protocolo_Entrega"])
        return delivered


class CompositeNotifier:
    def __init__(self, config: AppConfig) -> None:
        self.notifiers = [TeamsNotifier(config), EmailNotifier(config)]

    @property
    def is_enabled(self) -> bool:
        return any(notifier.is_enabled for notifier in self.notifiers)

    def notify_documents(self, documents: list[dict[str, str]]) -> list[str]:
        delivered_sets: list[set[str]] = []
        for notifier in self.notifiers:
            delivered_sets.append(set(notifier.notify_documents(documents)))
        if not delivered_sets:
            return []
        merged = set().union(*delivered_sets)
        return sorted(merged)


def build_teams_payload(document: dict[str, str]) -> dict[str, object]:
    company = document.get("company_alias") or document.get("Nome_Companhia") or "Companhia"
    category = document.get("Categoria") or "Documento CVM"
    subject = document.get("Assunto") or "Sem assunto informado."
    delivery_date = document.get("Data_Entrega") or "-"
    reference_date = document.get("Data_Referencia") or "-"
    version = document.get("Versao") or "-"
    protocol = document.get("Protocolo_Entrega") or "-"
    link = document.get("Link_Download") or ""
    document_kind = document.get("document_kind") or "-"
    parse_status = document.get("parse_status") or "-"

    return {
        "type": "message",
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "contentUrl": None,
                "content": {
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard",
                    "version": "1.4",
                    "body": [
                        {
                            "type": "TextBlock",
                            "text": f"Novo documento CVM 358: {company}",
                            "weight": "Bolder",
                            "size": "Large",
                            "wrap": True,
                        },
                        {
                            "type": "TextBlock",
                            "text": f"{category} | {document_kind}",
                            "spacing": "Small",
                            "wrap": True,
                        },
                        {
                            "type": "FactSet",
                            "facts": [
                                {"title": "Entrega", "value": delivery_date},
                                {"title": "Referencia", "value": reference_date},
                                {"title": "Versao", "value": version},
                                {"title": "Protocolo", "value": protocol},
                                {"title": "Parse", "value": parse_status},
                            ],
                        },
                        {
                            "type": "TextBlock",
                            "text": subject,
                            "wrap": True,
                        },
                    ],
                    "actions": (
                        [
                            {
                                "type": "Action.OpenUrl",
                                "title": "Abrir documento",
                                "url": link,
                            }
                        ]
                        if link
                        else []
                    ),
                },
            }
        ],
    }


def build_email_message(
    from_email: str,
    to_emails: list[str],
    document: dict[str, str],
) -> EmailMessage:
    company = document.get("company_alias") or document.get("Nome_Companhia") or "Companhia"
    protocol = document.get("Protocolo_Entrega") or "-"
    parse_status = document.get("parse_status") or "-"
    link = document.get("Link_Download") or ""
    message = EmailMessage()
    message["Subject"] = f"[CVM 358] {company} | {document.get('document_kind', '-')}"
    message["From"] = from_email
    message["To"] = ", ".join(to_emails)
    message.set_content(
        "\n".join(
            [
                f"Empresa: {company}",
                f"Tipo: {document.get('document_kind', '-')}",
                f"Data de referencia: {document.get('Data_Referencia', '-')}",
                f"Data de entrega: {document.get('Data_Entrega', '-')}",
                f"Protocolo: {protocol}",
                f"Status do parse: {parse_status}",
                f"Link: {link}",
            ]
        )
    )
    return message
