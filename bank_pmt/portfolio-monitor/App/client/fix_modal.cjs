const fs = require('fs');
const file = './src/components/panels/CovenantsPanel.tsx';
let content = fs.readFileSync(file, 'utf8');

content = content.replace(
  '<div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/60 backdrop-blur-sm animate-fade-in p-4 sm:p-6">',
  '<div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/60 backdrop-blur-sm animate-fade-in p-4 sm:p-6" onClick={onClose}>'
);

content = content.replace(
  '<div className="glass-card w-full max-w-7xl max-h-[90vh] overflow-hidden flex flex-col relative shadow-2xl border border-white/20">',
  '<div className="glass-card w-full max-w-7xl max-h-[90vh] overflow-hidden flex flex-col relative shadow-2xl border border-white/20" onClick={(e) => e.stopPropagation()}>'
);

fs.writeFileSync(file, content);
