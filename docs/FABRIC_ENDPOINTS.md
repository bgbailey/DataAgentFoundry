# Fabric Endpoint Reference & Validation Guide

> **Purpose**: Canonical source-of-truth for all Microsoft Fabric endpoint IDs,
> connection strings, and validation commands used by this project.
> Always verify these values before deploying or debugging semantic models.

---

## Workspace

| Property       | Value                                          |
| -------------- | ---------------------------------------------- |
| Workspace Name | `DataAgentFoundry-Demo`                        |
| Workspace ID   | `c234c31f-f732-4875-93aa-25adfc70f703`         |
| Tenant ID      | `d4b934bb-c868-4c34-b03a-68236fb65aed`         |

## SQL Endpoints

### NetBridge_Finance (Lakehouse SQL Endpoint)

| Property              | Value                                                                                     |
| --------------------- | ----------------------------------------------------------------------------------------- |
| SQL Endpoint Item ID  | `dea63b47-f9bb-49b8-8d8c-ffa32cc1aa76`                                                    |
| SQL Connection String | `xm2ltvdiza2ezmb2narw7ns25u-d7btjqrs652ure5keww7y4hxam.datawarehouse.fabric.microsoft.com` |
| Display Name          | `NetBridge_Finance`                                                                       |

### NetBridge_NetworkOps (Lakehouse SQL Endpoint)

| Property              | Value                                          |
| --------------------- | ---------------------------------------------- |
| SQL Endpoint Item ID  | `6ff3f2b8-8212-48fa-b2a4-eb0bce90fc4c`         |
| SQL Connection String | *(retrieve via validation command below)*       |
| Display Name          | `NetBridge_NetworkOps`                          |

## Semantic Model

| Property       | Value                                          |
| -------------- | ---------------------------------------------- |
| Display Name   | `NetBridge_Finance_SM`                         |
| Storage Mode   | `Direct Lake`                                  |
| Auth Pattern   | SSO (Microsoft Entra ID) — default             |

The semantic model's M expression connects via `Sql.Database(server, databaseId)`
where:
- **server** = the SQL Connection String above
- **databaseId** = the SQL Endpoint Item ID above

### Connection Path Format

The bound connection `path` visible in item connections uses the format:

```
<sqlConnectionString>;<sqlEndpointItemId>
```

Example (Finance):
```
xm2ltvdiza2ezmb2narw7ns25u-d7btjqrs652ure5keww7y4hxam.datawarehouse.fabric.microsoft.com;dea63b47-f9bb-49b8-8d8c-ffa32cc1aa76
```

---

## Validation Commands

### 1. Get the authoritative SQL connection string from Fabric API

```powershell
$ws   = $env:FABRIC_WORKSPACE_ID
$id   = $env:FABRIC_FINANCE_SQL_ENDPOINT_ID       # or FABRIC_NETWORKOPS_SQL_ENDPOINT_ID
$t    = (az account get-access-token --resource "https://api.fabric.microsoft.com" --query accessToken -o tsv)
$h    = @{ Authorization = "Bearer $t" }

Invoke-RestMethod `
  -Uri "https://api.fabric.microsoft.com/v1/workspaces/$ws/sqlEndpoints/$id/connectionString" `
  -Headers $h -Method Get | ConvertTo-Json
```

**Expected output** — the `connectionString` value must match
`FABRIC_FINANCE_SQL_CONNECTION_STRING` (or NetworkOps equivalent) in `.env`.

### 2. List all SQL endpoints in the workspace

```powershell
Invoke-RestMethod `
  -Uri "https://api.fabric.microsoft.com/v1/workspaces/$ws/sqlEndpoints" `
  -Headers $h -Method Get | ConvertTo-Json -Depth 5
```

### 3. Check the semantic model's bound connection path

```powershell
$smId = (Invoke-RestMethod `
  -Uri "https://api.fabric.microsoft.com/v1/workspaces/$ws/semanticModels" `
  -Headers $h -Method Get).value |
  Where-Object { $_.displayName -eq 'NetBridge_Finance_SM' } |
  Select-Object -ExpandProperty id

Invoke-RestMethod `
  -Uri "https://api.fabric.microsoft.com/v1/workspaces/$ws/items/$smId/connections" `
  -Headers $h -Method Get | ConvertTo-Json -Depth 10
```

**Verify** the `connectionDetails.path` matches the connection-path format above.

### 4. Verify semantic model definition has all tables

```powershell
$op = Invoke-RestMethod `
  -Uri "https://api.fabric.microsoft.com/v1/workspaces/$ws/semanticModels/$smId/getDefinition" `
  -Headers $h -Method Post
# If 202, poll the Location header; if 200, inspect directly:
$op.definition.parts | Select-Object path
```

**Expected table parts**: `Customers`, `Circuits`, `Invoices`, `SLA_Tiers`, `Credits`

---

## Common Pitfalls

| Symptom | Root Cause | Fix |
| ------- | ---------- | --- |
| "Semantic model has no tables" | Definition not deployed or wrong `model.bim` payload | Redeploy via `scripts/create_semantic_model.py` |
| Credential / login handshake error (TCP closed) | `sql_endpoint` hostname in script doesn't match real connection string | Run validation command #1, update `.env` + script |
| Connection path mismatch | Old hostname baked into model M expression | Update `FABRIC_FINANCE_SQL_CONNECTION_STRING` in `.env`, re-run deploy |
| DirectQuery fallback in Direct Lake model | Table exceeds SKU guardrails or uses unsupported features | Check capacity SKU limits; simplify model |

---

## How the Deploy Script Uses These Values

`scripts/create_semantic_model.py` reads two values to build the M expression:

```python
# These MUST match the Fabric API connectionString output
sql_endpoint             = os.environ.get("FABRIC_FINANCE_SQL_CONNECTION_STRING", "<default>")
sql_endpoint_database_id = os.environ.get("FABRIC_FINANCE_SQL_ENDPOINT_ID",       "<default>")
```

If `.env` is loaded (e.g. via `python-dotenv`), the script automatically picks up
the correct values. **Never hardcode** these — the connection string is workspace-
specific and changes if the workspace or lakehouse is recreated.

---

*Last verified: 2026-02-21*
