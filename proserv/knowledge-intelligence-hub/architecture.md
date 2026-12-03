{
  "name": "Meridian Advisory — Knowledge Intelligence Hub Architecture",
  "columns": [
    {
      "nodes": [
        { "id": "src-know", "label": "Meridian KNOW", "icon": "inputData", "tier": "source", "desc": "KM Portal (PPT/XLS)" },
        { "id": "src-sharepoint", "label": "SharePoint", "icon": "inputData", "tier": "source", "desc": "Firm DMS" },
        { "id": "src-box", "label": "Box", "icon": "inputData", "tier": "source", "desc": "Team Workspaces" },
        { "id": "src-imanage", "label": "iManage / NetDocs", "icon": "inputData", "tier": "source", "desc": "Ethical-Wall DMS" },
        { "id": "src-docs", "label": "Documents (PDF)", "icon": "unstructuredData", "tier": "source", "desc": "UC Volume", "row": 4 }
      ]
    },
    {
      "group": { "label": "SDP Pipeline", "tier": "sdp" },
      "nodes": [
        { "id": "bronze", "label": "Bronze Layer", "icon": "deltaTable", "tier": "bronze", "desc": "Raw Assets" },
        { "id": "silver", "label": "Silver Layer", "icon": "deltaTable", "tier": "silver", "desc": "Classified + Sanitized" },
        { "id": "gold", "label": "Gold Layer", "icon": "deltaTable", "tier": "gold", "desc": "Cleared + Health" },
        { "id": "doctext", "label": "Document Text", "icon": "deltaTable", "tier": "bronze", "desc": "Parsed + Summarized", "row": 4 }
      ]
    },
    {
      "nodes": [
        { "id": "warehouse", "label": "SQL Warehouse", "icon": "sqlWarehouse", "tier": "compute", "desc": "Serverless" },
        { "id": "aifn", "label": "AI Functions", "icon": "sqlWarehouse", "tier": "ai", "desc": "parse · classify · extract", "row": 1.5 },
        { "id": "metricview", "label": "Metric View", "icon": "metricViews", "tier": "analytics", "desc": "Knowledge Health", "row": 2.5 },
        { "id": "model", "label": "Triage Classifier", "icon": "mlModel", "tier": "ai", "desc": "Real-time Serving", "row": 3.5 }
      ]
    },
    {
      "nodes": [
        { "id": "genie", "label": "Genie", "icon": "genie", "tier": "ai", "desc": "NL Analytics", "row": 1 },
        { "id": "vs", "label": "Vector Search", "icon": "vectorSearch", "tier": "ai", "desc": "Semantic Index", "row": 2 },
        { "id": "fm", "label": "Model Serving", "icon": "mlModel", "tier": "ai", "desc": "Assistant + Sanitize", "row": 3 }
      ]
    },
    {
      "nodes": [
        { "id": "lakebase", "label": "Lakebase", "icon": "lakebase", "tier": "compute", "desc": "App State + AI Tags", "row": 2.5 }
      ]
    },
    {
      "nodes": [
        { "id": "app", "label": "Knowledge Intelligence Hub", "icon": "databricksApps", "tier": "ai", "desc": "Lifecycle App + Assistant", "row": 1.5 }
      ]
    },
    {
      "bars": [
        { "id": "genie-one", "label": "Genie One", "tier": "interface", "vertical": true }
      ]
    },
    {
      "nodes": [
        { "id": "user", "label": "Users", "icon": "businessUser", "tier": "consumer", "desc": "Admins · Consultants · Owners", "row": 1.5 }
      ]
    }
  ],
  "edges": [
    { "from": "src-know", "to": "bronze", "label": "Synced files", "animated": true },
    { "from": "src-sharepoint", "to": "bronze", "animated": true },
    { "from": "src-box", "to": "bronze", "animated": true },
    { "from": "src-imanage", "to": "bronze", "animated": true },
    { "from": "src-docs", "to": "doctext", "label": "ai_parse_document", "animated": true },
    { "from": "bronze", "to": "silver", "animated": true },
    { "from": "silver", "to": "gold", "animated": true },
    { "from": "gold", "to": "warehouse" },
    { "from": "gold", "to": "metricview" },
    { "from": "gold", "to": "model" },
    { "from": "doctext", "to": "vs" },
    { "from": "doctext", "to": "genie" },
    { "from": "warehouse", "to": "aifn" },
    { "from": "aifn", "to": "model" },
    { "from": "metricview", "to": "genie" },
    { "from": "warehouse", "to": "genie" },
    { "from": "gold", "to": "lakebase" },
    { "from": "aifn", "to": "lakebase" },
    { "from": "genie", "to": "app" },
    { "from": "vs", "to": "app" },
    { "from": "fm", "to": "app" },
    { "from": "model", "to": "app" },
    { "from": "lakebase", "to": "app" },
    { "from": "app", "to": "genie-one" },
    { "from": "genie-one", "to": "user" },
    { "from": "app", "to": "user" }
  ],
  "bars": [
    { "label": "Lakeflow Jobs — Orchestration & Weekly Retraining", "tier": "orchestration", "startColumn": 1, "endColumn": 4 },
    { "label": "Unity Catalog — Governance, Entitlements & Lineage", "tier": "governance", "startColumn": 0, "endColumn": 7 }
  ]
}
