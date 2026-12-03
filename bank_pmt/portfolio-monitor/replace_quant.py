import re

with open('App/client/src/components/panels/QuantPanel.tsx', 'r') as f:
    content = f.read()

replacement = """        {/* Notebook Executive Summary */}
        <div className="glass-card p-5 lg:col-span-2 flex flex-col justify-between">
          <div>
            <div className="mb-4 flex flex-col gap-2">
              <div className="flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-accent-400" />
                <h3 className="text-sm font-semibold text-white">Systematic Fixed Income — Quant Overview</h3>
              </div>
              <blockquote className="border-l-2 border-accent-400/50 pl-3 text-xs italic text-slate-300/80 bg-accent-400/5 py-2 pr-2 rounded-r-md">
                "Data quality and computational infrastructure are the limiting factors for systematic fixed income strategies. Systematic strategies allow investors to benefit from transparent, flexible, and consistent investment approaches... They can be deployed in the most liquid segments of the market and grow with effectively no capacity constraints."<br/>
                <span className="text-slate-500 mt-1 block not-italic">— Jorge Aseff, "Introducing Systematic Fixed Income" (March 2026)</span>
              </blockquote>
            </div>"""

content = re.sub(
    r'\{\/\* Notebook Executive Summary \*\/}.*?<div className="mb-4 flex items-center gap-2">.*?<h3 className="text-sm font-semibold text-white">Systematic Fixed Income — Quant Overview<\/h3>.*?<\/div>',
    replacement,
    content,
    flags=re.DOTALL
)

content = content.replace(
    '<p className="text-slate-400">EBITDA: ${d.z.toFixed(0)}M</p>',
    '<p className="text-slate-400">EAD Proxy: ${d.z.toFixed(0)}M</p>'
)

with open('App/client/src/components/panels/QuantPanel.tsx', 'w') as f:
    f.write(content)

