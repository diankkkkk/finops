import re

with open('QuantPanel.tsx', 'r') as f:
    content = f.read()

replacement = """          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Global Feature Importance (SHAP)</h3>
            <div className="flex items-center gap-1 rounded border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 text-[10px] text-blue-300">
              <Database className="h-3 w-3" />
              <span>Logged to MLflow Registry</span>
            </div>
          </div>"""

content = re.sub(
    r'<div className="mb-2 flex items-center gap-2">\s*<h3 className="text-sm font-semibold text-white">Global Feature Importance \(SHAP\)</h3>\s*</div>',
    replacement,
    content,
    flags=re.DOTALL
)

with open('QuantPanel.tsx', 'w') as f:
    f.write(content)

