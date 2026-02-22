# Script to create NetBridge_Finance semantic model via Fabric Items API
# using model.bim (TMSL JSON) format with proper DirectLake definition
#
# IMPORTANT: sql_endpoint and sql_endpoint_database_id must match the values
# returned by the Fabric API connectionString endpoint.
# See docs/FABRIC_ENDPOINTS.md for validation commands.
# Run validation command #1 before deploying to confirm these are current.

import json, base64, sys, os

# Prefer environment variables (from .env) over hardcoded defaults.
# The defaults below are a snapshot; always verify with:
#   Invoke-RestMethod .../sqlEndpoints/{id}/connectionString
sql_endpoint = os.environ.get(
    "FABRIC_FINANCE_SQL_CONNECTION_STRING",
    "xm2ltvdiza2ezmb2narw7ns25u-d7btjqrs652ure5keww7y4hxam.datawarehouse.fabric.microsoft.com"
)
sql_endpoint_database_id = os.environ.get(
    "FABRIC_FINANCE_SQL_ENDPOINT_ID",
    "dea63b47-f9bb-49b8-8d8c-ffa32cc1aa76"
)

model_bim = {
    "compatibilityLevel": 1604,
    "model": {
        "culture": "en-US",
        "defaultPowerBIDataSourceVersion": "powerBI_V3",
        "sourceQueryCulture": "en-US",
        "dataAccessOptions": {
            "legacyRedirects": True,
            "returnErrorValuesAsNull": True
        },
        "expressions": [
            {
                "name": "DatabaseQuery",
                "description": "Connection to NetBridge_Finance lakehouse Delta tables",
                "kind": "m",
                "expression": [
                    "let",
                    f'    database = Sql.Database("{sql_endpoint}", "{sql_endpoint_database_id}")',
                    "in",
                    "    database"
                ]
            }
        ],
        "tables": [
            {
                "name": "Customers",
                "measures": [
                    {"name": "Active Customers", "expression": "CALCULATE(COUNTROWS(Customers), Customers[is_active] = TRUE())", "formatString": "#,##0", "displayFolder": "Operations", "description": "Count of active customer accounts"}
                ],
                "columns": [
                    {"name": "customer_id", "dataType": "string", "isKey": True, "isNullable": False, "sourceColumn": "customer_id"},
                    {"name": "customer_name", "dataType": "string", "sourceColumn": "customer_name"},
                    {"name": "region_id", "dataType": "string", "sourceColumn": "region_id"},
                    {"name": "region_name", "dataType": "string", "sourceColumn": "region_name"},
                    {"name": "industry", "dataType": "string", "sourceColumn": "industry"},
                    {"name": "tier", "dataType": "string", "sourceColumn": "tier"},
                    {"name": "contract_start_date", "dataType": "dateTime", "sourceColumn": "contract_start_date"},
                    {"name": "contract_end_date", "dataType": "dateTime", "sourceColumn": "contract_end_date"},
                    {"name": "account_manager", "dataType": "string", "sourceColumn": "account_manager"},
                    {"name": "is_active", "dataType": "boolean", "sourceColumn": "is_active"}
                ],
                "partitions": [{"name": "Customers", "mode": "directLake", "source": {"type": "entity", "entityName": "customers", "schemaName": "dbo", "expressionSource": "DatabaseQuery"}}]
            },
            {
                "name": "Circuits",
                "measures": [
                    {"name": "Monthly Recurring Revenue", "expression": "SUM(Circuits[monthly_recurring_revenue])", "formatString": "$#,##0.00", "displayFolder": "Revenue", "description": "Total monthly recurring revenue from active circuits"},
                    {"name": "Revenue at Risk", "expression": "CALCULATE(SUM(Circuits[monthly_recurring_revenue]), Circuits[status] <> \"Active\")", "formatString": "$#,##0.00", "displayFolder": "Revenue", "description": "MRR from circuits not in Active status"},
                    {"name": "Active Circuits", "expression": "CALCULATE(COUNTROWS(Circuits), Circuits[status] = \"Active\")", "formatString": "#,##0", "displayFolder": "Operations", "description": "Count of circuits in Active status"},
                    {"name": "Total Circuits", "expression": "COUNTROWS(Circuits)", "formatString": "#,##0", "displayFolder": "Operations", "description": "Total number of circuits"}
                ],
                "columns": [
                    {"name": "circuit_id", "dataType": "string", "isKey": True, "isNullable": False, "sourceColumn": "circuit_id"},
                    {"name": "customer_id", "dataType": "string", "sourceColumn": "customer_id"},
                    {"name": "customer_name", "dataType": "string", "sourceColumn": "customer_name"},
                    {"name": "region_id", "dataType": "string", "sourceColumn": "region_id"},
                    {"name": "region_name", "dataType": "string", "sourceColumn": "region_name"},
                    {"name": "circuit_type", "dataType": "string", "sourceColumn": "circuit_type"},
                    {"name": "bandwidth", "dataType": "string", "sourceColumn": "bandwidth"},
                    {"name": "sla_tier_id", "dataType": "string", "sourceColumn": "sla_tier_id"},
                    {"name": "sla_tier_name", "dataType": "string", "sourceColumn": "sla_tier_name"},
                    {"name": "monthly_recurring_revenue", "dataType": "decimal", "sourceColumn": "monthly_recurring_revenue"},
                    {"name": "install_date", "dataType": "dateTime", "sourceColumn": "install_date"},
                    {"name": "status", "dataType": "string", "sourceColumn": "status"},
                    {"name": "location_a", "dataType": "string", "sourceColumn": "location_a"},
                    {"name": "location_b", "dataType": "string", "sourceColumn": "location_b"}
                ],
                "partitions": [{"name": "Circuits", "mode": "directLake", "source": {"type": "entity", "entityName": "circuits", "schemaName": "dbo", "expressionSource": "DatabaseQuery"}}]
            },
            {
                "name": "Invoices",
                "measures": [
                    {"name": "Total Revenue", "expression": "SUM(Invoices[total_amount])", "formatString": "$#,##0.00", "displayFolder": "Revenue", "description": "Total invoiced revenue including tax"},
                    {"name": "Total Base Revenue", "expression": "SUM(Invoices[amount])", "formatString": "$#,##0.00", "displayFolder": "Revenue", "description": "Total invoiced revenue before tax"},
                    {"name": "Outstanding AR", "expression": "CALCULATE(SUM(Invoices[total_amount]), Invoices[status] = \"Sent\" || Invoices[status] = \"Overdue\")", "formatString": "$#,##0.00", "displayFolder": "Revenue", "description": "Total accounts receivable for unpaid invoices"},
                    {"name": "Avg Days to Pay", "expression": "AVERAGE(Invoices[days_to_pay])", "formatString": "#,##0.0", "displayFolder": "Revenue", "description": "Average days from invoice to payment"}
                ],
                "columns": [
                    {"name": "invoice_id", "dataType": "string", "isKey": True, "isNullable": False, "sourceColumn": "invoice_id"},
                    {"name": "circuit_id", "dataType": "string", "sourceColumn": "circuit_id"},
                    {"name": "customer_id", "dataType": "string", "sourceColumn": "customer_id"},
                    {"name": "customer_name", "dataType": "string", "sourceColumn": "customer_name"},
                    {"name": "invoice_date", "dataType": "dateTime", "sourceColumn": "invoice_date"},
                    {"name": "due_date", "dataType": "dateTime", "sourceColumn": "due_date"},
                    {"name": "amount", "dataType": "decimal", "sourceColumn": "amount"},
                    {"name": "tax_amount", "dataType": "decimal", "sourceColumn": "tax_amount"},
                    {"name": "total_amount", "dataType": "decimal", "sourceColumn": "total_amount"},
                    {"name": "status", "dataType": "string", "sourceColumn": "status"},
                    {"name": "payment_date", "dataType": "dateTime", "sourceColumn": "payment_date"},
                    {"name": "days_to_pay", "dataType": "int64", "sourceColumn": "days_to_pay"},
                    {"name": "billing_period", "dataType": "string", "sourceColumn": "billing_period"}
                ],
                "partitions": [{"name": "Invoices", "mode": "directLake", "source": {"type": "entity", "entityName": "invoices", "schemaName": "dbo", "expressionSource": "DatabaseQuery"}}]
            },
            {
                "name": "SLA_Tiers",
                "columns": [
                    {"name": "sla_tier_id", "dataType": "string", "isKey": True, "isNullable": False, "sourceColumn": "sla_tier_id"},
                    {"name": "tier_name", "dataType": "string", "sourceColumn": "tier_name"},
                    {"name": "uptime_pct", "dataType": "double", "sourceColumn": "uptime_pct"},
                    {"name": "credit_multiplier", "dataType": "double", "sourceColumn": "credit_multiplier"},
                    {"name": "mttr_target_hours", "dataType": "int64", "sourceColumn": "mttr_target_hours"},
                    {"name": "monthly_premium", "dataType": "decimal", "sourceColumn": "monthly_premium"}
                ],
                "partitions": [{"name": "SLA_Tiers", "mode": "directLake", "source": {"type": "entity", "entityName": "sla_tiers", "schemaName": "dbo", "expressionSource": "DatabaseQuery"}}]
            },
            {
                "name": "Credits",
                "measures": [
                    {"name": "Total Credits Issued", "expression": "SUM(Credits[credit_amount])", "formatString": "$#,##0.00", "displayFolder": "SLA & Credits", "description": "Total SLA credit amounts issued"},
                    {"name": "Credit Exposure Rate", "expression": "DIVIDE([Total Credits Issued], [Total Revenue], 0)", "formatString": "0.00%", "displayFolder": "SLA & Credits", "description": "Credits as a percentage of total revenue"},
                    {"name": "Pending Credits", "expression": "CALCULATE(SUM(Credits[credit_amount]), Credits[status] = \"Pending\")", "formatString": "$#,##0.00", "displayFolder": "SLA & Credits", "description": "Total credit amount still pending approval"}
                ],
                "columns": [
                    {"name": "credit_id", "dataType": "string", "isKey": True, "isNullable": False, "sourceColumn": "credit_id"},
                    {"name": "circuit_id", "dataType": "string", "sourceColumn": "circuit_id"},
                    {"name": "customer_id", "dataType": "string", "sourceColumn": "customer_id"},
                    {"name": "customer_name", "dataType": "string", "sourceColumn": "customer_name"},
                    {"name": "incident_id", "dataType": "string", "sourceColumn": "incident_id"},
                    {"name": "sla_tier_id", "dataType": "string", "sourceColumn": "sla_tier_id"},
                    {"name": "sla_tier_name", "dataType": "string", "sourceColumn": "sla_tier_name"},
                    {"name": "credit_amount", "dataType": "decimal", "sourceColumn": "credit_amount"},
                    {"name": "credit_date", "dataType": "dateTime", "sourceColumn": "credit_date"},
                    {"name": "reason", "dataType": "string", "sourceColumn": "reason"},
                    {"name": "status", "dataType": "string", "sourceColumn": "status"},
                    {"name": "approved_by", "dataType": "string", "sourceColumn": "approved_by"}
                ],
                "partitions": [{"name": "Credits", "mode": "directLake", "source": {"type": "entity", "entityName": "credits", "schemaName": "dbo", "expressionSource": "DatabaseQuery"}}]
            }
        ],
        "relationships": [
            {"name": "Circuits_Customers", "fromTable": "Circuits", "fromColumn": "customer_id", "toTable": "Customers", "toColumn": "customer_id", "relyOnReferentialIntegrity": True},
            {"name": "Invoices_Circuits", "fromTable": "Invoices", "fromColumn": "circuit_id", "toTable": "Circuits", "toColumn": "circuit_id", "relyOnReferentialIntegrity": True},
            {"name": "Credits_Circuits", "fromTable": "Credits", "fromColumn": "circuit_id", "toTable": "Circuits", "toColumn": "circuit_id", "relyOnReferentialIntegrity": True},
            {"name": "Circuits_SLA_Tiers", "fromTable": "Circuits", "fromColumn": "sla_tier_id", "toTable": "SLA_Tiers", "toColumn": "sla_tier_id", "relyOnReferentialIntegrity": True}
        ],
        "annotations": [
            {"name": "PBI_ProTooling", "value": "[\"MCP-PBIModeling\"]"}
        ]
    }
}

bim_json = json.dumps(model_bim, indent=2)
bim_b64 = base64.b64encode(bim_json.encode("utf-8")).decode("utf-8")

# definition.pbism is required by the Fabric semantic model create API.
# Version 1.0 = semantic model stored as TMSL in model.bim
# See: https://github.com/microsoft/json-schemas/tree/main/fabric/item/semanticModel/definitionProperties
pbism = {
    "version": "1.0"
}
pbism_b64 = base64.b64encode(json.dumps(pbism).encode("utf-8")).decode("utf-8")

payload = {
    "displayName": "NetBridge_Finance_SM",
    "type": "SemanticModel",
    "definition": {
        "parts": [
            {
                "path": "definition.pbism",
                "payload": pbism_b64,
                "payloadType": "InlineBase64"
            },
            {
                "path": "model.bim",
                "payload": bim_b64,
                "payloadType": "InlineBase64"
            }
        ]
    }
}

print(json.dumps(payload))
