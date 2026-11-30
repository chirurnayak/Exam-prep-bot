import React from 'react';
import ReactMarkdown from 'react-markdown';
import rehypeKatex from 'rehype-katex';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import 'katex/dist/katex.min.css';

const MATH_FUNCTIONS = new Set(['cos', 'exp', 'ln', 'log', 'max', 'min', 'sin', 'tan']);

function isMathExpression(value) {
  const expression = value.trim();
  if (
    /\\[a-zA-Z]+/.test(expression)
    || /^[a-zA-Z]$/.test(expression)
    || /^[a-zA-Z]\s*\([^)]*\)$/.test(expression)
    || /^[-+]?\d+(?:\.\d+)?$/.test(expression)
  ) return true;

  const parts = expression.split(/[=+*/^_-]/);
  if (parts.length < 2 || parts.some((part) => !/[a-zA-Z0-9]/.test(part))) return false;

  const words = expression.match(/[a-zA-Z]+/g) || [];
  return words.every((word) => word.length <= 2 || MATH_FUNCTIONS.has(word.toLowerCase()));
}

function preserveCurrencyDelimiters() {
  return (tree) => {
    const visit = (node) => {
      if (!node.children) return;
      node.children = node.children.map((child) => {
        if (child.type === 'inlineMath' && !isMathExpression(child.value)) {
          return { type: 'text', value: `$${child.value}$`, position: child.position };
        }
        visit(child);
        return child;
      });
    };
    visit(tree);
  };
}

export default function MarkdownRenderer({ content, compact = false }) {
  if (!content) return null;

  const inlineText = ({ children }) => <span>{children} </span>;

  return (
    <div className={compact ? 'text-xs text-slate-400' : 'prose prose-slate max-w-none text-[14px] leading-relaxed break-words'}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath, preserveCurrencyDelimiters]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false }]]}
        components={{
          h1: compact ? inlineText : ({ node, ...props }) => (
            <h1 className="text-lg font-bold text-slate-900 mt-4 mb-2 border-b pb-1" {...props} />
          ),
          h2: compact ? inlineText : ({ node, ...props }) => (
            <h2 className="text-base font-bold text-slate-900 mt-3 mb-1.5" {...props} />
          ),
          h3: compact ? inlineText : ({ node, ...props }) => (
            <h3 className="text-sm font-semibold text-brand-800 mt-3 mb-1" {...props} />
          ),
          h4: compact ? inlineText : ({ node, ...props }) => (
            <h4 className="text-xs font-semibold text-slate-700 uppercase tracking-wider mt-2 mb-1" {...props} />
          ),
          p: compact ? inlineText : ({ node, ...props }) => (
            <p className="my-1.5 text-slate-800" {...props} />
          ),
          ul: compact ? inlineText : ({ node, ...props }) => (
            <ul className="list-disc list-outside pl-5 my-2 space-y-1 text-slate-800" {...props} />
          ),
          ol: compact ? inlineText : ({ node, ...props }) => (
            <ol className="list-decimal list-outside pl-5 my-2 space-y-1 text-slate-800" {...props} />
          ),
          li: compact ? inlineText : ({ node, ...props }) => (
            <li className="leading-snug" {...props} />
          ),
          blockquote: compact ? inlineText : ({ node, ...props }) => (
            <blockquote className="border-l-4 border-brand-400 pl-3 py-1 my-2 bg-brand-50/50 rounded-r text-slate-700 italic text-xs" {...props} />
          ),
          code: ({ node, inline, className, children, ...props }) => {
            if (compact) return <span>{children}</span>;
            if (inline) {
              return (
                <code className="bg-slate-100 text-brand-700 px-1.5 py-0.5 rounded text-xs font-mono font-medium" {...props}>
                  {children}
                </code>
              );
            }
            return (
              <pre className="bg-slate-900 text-slate-100 p-3 rounded-xl overflow-x-auto my-2 text-xs font-mono">
                <code {...props}>{children}</code>
              </pre>
            );
          },
          table: ({ node, ...props }) => (
            <div className="overflow-x-auto my-3">
              <table className="min-w-full divide-y divide-slate-200 border border-slate-200 text-xs text-left" {...props} />
            </div>
          ),
          th: ({ node, ...props }) => (
            <th className="bg-slate-100 px-3 py-2 font-semibold text-slate-700 border-b" {...props} />
          ),
          td: ({ node, ...props }) => (
            <td className="px-3 py-2 border-b border-slate-100" {...props} />
          ),
          hr: () => compact ? null : <hr className="my-3 border-slate-200" />,
          strong: compact
            ? ({ children }) => <strong>{children}</strong>
            : ({ node, ...props }) => <strong className="font-semibold text-slate-900" {...props} />
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
