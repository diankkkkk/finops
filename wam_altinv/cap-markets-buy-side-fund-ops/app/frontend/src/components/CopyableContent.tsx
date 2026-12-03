import { useState } from 'react';
import { Copy, Check } from 'lucide-react';

interface CopyableContentProps {
  content: string;
  children: React.ReactNode;
}

export default function CopyableContent({ content, children }: CopyableContentProps) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      const ta = document.createElement('textarea');
      ta.value = content;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <div className="relative group/copy">
      {children}
      <button
        onClick={handleCopy}
        className="absolute bottom-1 right-1 p-1 rounded text-gray-300 hover:text-gray-600 opacity-0 group-hover/copy:opacity-100 transition-opacity"
        title={copied ? 'Copied!' : 'Copy to clipboard'}
      >
        {copied ? <Check size={12} className="text-green-500" /> : <Copy size={12} />}
      </button>
    </div>
  );
}
