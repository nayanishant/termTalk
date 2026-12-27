import React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeHighlight from "rehype-highlight";
import { Components } from "react-markdown";
import "highlight.js/styles/github.css";

import type { Source } from "@/hooks/useApiActions";

interface ResponseCardProps {
  role: "user" | "ai" | "error";
  message: string;
  sources?: Source[];
}

const formatSources = (sources: Source[]): string => {
  const byFile = new Map<string, number[]>();
  for (const { source, page } of sources) {
    const pages = byFile.get(source) ?? [];
    if (page !== null && page !== undefined && !pages.includes(page)) pages.push(page);
    byFile.set(source, pages);
  }
  return Array.from(byFile.entries())
    .map(([file, pages]) =>
      pages.length
        ? `${file}, ${pages.length > 1 ? "pages" : "page"} ${[...pages].sort((a, b) => a - b).join(", ")}`
        : file
    )
    .join("; ");
};

const ResponseCard = ({ role, message, sources }: ResponseCardProps) => {
  const isUser = role === "user";
  const isError = role === "error";

  const components: Components = {
    a: (props) => (
      <a {...props} className="text-blue-500 underline" target="_blank" rel="noopener noreferrer" />
    ),
    code: ({ inline, className, children, ...props }: React.HTMLAttributes<HTMLElement> & { inline?: boolean }) =>
      !inline ? (
        <pre className="bg-gray-900 text-gray-100 p-2 rounded-md overflow-x-auto text-sm">
          <code className={className} {...props}>
            {children}
          </code>
        </pre>
      ) : (
        <code className="bg-gray-200 text-red-600 px-1 py-0.5 rounded text-sm">
          {children}
        </code>
      ),
  };

  return (
    <div
      className={`flex items-start gap-3 px-4 py-3 rounded-2xl mb-3 
        max-w-[80%] sm:max-w-[70%] md:max-w-[60%] 
        break-words shadow-sm
        ${
          isUser
            ? "bg-white text-card-color ml-auto border border-gray-200"
            : isError
            ? "bg-red-100 text-red-800 mr-auto border border-red-300"
            : "bg-card-color text-card-text-color mr-auto"
        }`}
    >
      <div className="prose prose-sm sm:prose-base max-w-none leading-relaxed">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          rehypePlugins={[rehypeHighlight]}
          components={components}
        >
          {message}
        </ReactMarkdown>

        {!isUser && !isError && sources && sources.length > 0 && (
          <div className="text-xs text-gray-500 mt-1">
            📄 Sources: {formatSources(sources)}
          </div>
        )}
      </div>
    </div>
  );
};

export default ResponseCard;
