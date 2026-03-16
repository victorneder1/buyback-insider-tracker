# Monitor CVM 358

Aplicacao web local para monitorar automaticamente documentos `Art. 11 da CVM 358` de um grupo de companhias abertas, com foco principal em `Posição Consolidada`.

## O que a aplicacao faz

- consulta o dataset oficial `IPE` da CVM;
- filtra apenas documentos `Valores Mobiliários negociados e detidos (art. 11 da Instr. CVM nº 358)`;
- cobre historico desde `2024-01-01`;
- baixa automaticamente o PDF de cada novo documento;
- tenta estruturar o conteudo do formulario;
- grava documentos, movimentacoes e status de parse em base local;
- exporta um Excel consolidado com 3 abas:
  - `documentos`
  - `movimentacoes`
  - `resumo_mensal`
- envia alertas apos a ingestao automatica via `Teams` e/ou `Email`.

## Empresas monitoradas

A configuracao inicial em `companies.json` acompanha:

- Bemobi
- Brisanet
- Desktop
- Intelbras
- LWSA
- Telefonica Brasil (Vivo)
- TIM
- Totvs
- Unifique

## Estrutura principal

- `app.py`: servidor Flask.
- `cvm_monitor/monitor.py`: polling, ingestao automatica e orquestracao.
- `cvm_monitor/document_store.py`: persistencia local em SQLite.
- `cvm_monitor/pdf_parser.py`: extracao estruturada dos PDFs.
- `cvm_monitor/exporter.py`: geracao do workbook Excel e snapshot JSON.
- `data/cvm_documents.db`: base local de documentos e movimentacoes.
- `data/pdfs/`: cache dos PDFs baixados.
- `data/exports/cvm_358_monitor.xlsx`: exportacao consolidada.

## Configuracao

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Variaveis opcionais

- `COMPANIES_FILE`
- `STATE_FILE`
- `DOCUMENTS_DB_FILE`
- `PARSED_DATA_FILE`
- `PDF_CACHE_DIR`
- `EXPORT_XLSX_PATH`
- `HISTORY_START_DATE`
- `POLL_INTERVAL_SECONDS`
- `RECENT_LIMIT`
- `TEAMS_WEBHOOK_URL`
- `SMTP_HOST`
- `SMTP_PORT`
- `SMTP_USER`
- `SMTP_PASSWORD`
- `SMTP_FROM`
- `SMTP_TO`

### settings.local.json

Tambem e possivel guardar configuracoes locais em `settings.local.json`.

Exemplo:

```json
{
  "teams_webhook_url": "https://...",
  "history_start_date": "2024-01-01",
  "smtp": {
    "host": "smtp.example.com",
    "port": 587,
    "user": "usuario",
    "password": "senha",
    "from": "alertas@example.com",
    "to": ["voce@example.com"]
  }
}
```

## Execucao

```powershell
python app.py
```

Abra `http://127.0.0.1:5000`.

## Operacao 24/7

Para funcionar continuamente, a aplicacao precisa rodar em um ambiente sempre ligado.

Opcoes comuns:

- sua propria maquina;
- uma VPS ou VM;
- um servico como Railway, Render ou Fly.io.

Railway e uma boa opcao, mas nao e obrigatorio. O requisito tecnico principal e manter persistencia para:

- `data/cvm_documents.db`
- `data/pdfs/`
- `data/exports/cvm_358_monitor.xlsx`
- `data/seen_documents.json`

## Testes

```powershell
python -m unittest discover -s tests
```

## Fonte oficial

- Dataset IPE da CVM: https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/IPE/DADOS/

Observacao: a CVM nao fornece push nativo para esse dataset. O monitor funciona por polling configuravel, com padrao de `60 segundos`.
