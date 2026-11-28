import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

export default function MarkdownRenderer({ content }) {
  if (!content) return null;

  return (
    <div className="prose prose-slate max-w-none text-[14px] leading-relaxed break-words">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ node, ...props }) => (
            <h1 className="text-lg font-bold text-slate-900 mt-4 mb-2 border-b pb-1" {...props} />
          ),
          h2: ({ node, ...props }) => (
            <h2 className="text-base font-bold text-slate-900 mt-3 mb-1.5" {...props} />
          ),
          h3: ({ node, ...props }) => (
            <h3 className="text-sm font-semibold text-brand-800 mt-3 mb-1" {...props} />
          ),
          h4: ({ node, ...props }) => (
            <h4 className="text-xs font-semibold text-slate-700 uppercase tracking-wider mt-2 mb-1" {...props} />
          ),
          p: ({ node, ...props }) => (
            <p className="my-1.5 text-slate-800" {...props} />
          ),
          ul: ({ node, ...props }) => (
            <ul className="list-disc list-outside pl-5 my-2 space-y-1 text-slate-800" {...props} />
          ),
          ol: ({ node, ...props }) => (
            <ol className="list-decimal list-outside pl-5 my-2 space-y-1 text-slate-800" {...props} />
          ),
          li: ({ node, ...props }) => (
            <li className="leading-snug" {...props} />
          ),
          blockquote: ({ node, ...props }) => (
            <blockquote className="border-l-4 border-brand-400 pl-3 py-1 my-2 bg-brand-50/50 rounded-r text-slate-700 italic text-xs" {...props} />
          ),
          code: ({ node, inline, className, children, ...props }) => {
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
          hr: () => <hr className="my-3 border-slate-200" />,
          strong: ({ node, ...props }) => <strong className="font-semibold text-slate-900" {...props} />
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
