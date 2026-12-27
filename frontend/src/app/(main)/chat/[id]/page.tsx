"use client";

import InputArea from "@/components/Chat/InputArea";
import ResponseCard from "@/components/Chat/ResponseCard";
import WelcomeChatScreen from "@/components/Chat/ChatWelcomeScreen";
import { useEffect, useRef, useState, useCallback } from "react";
import { HistoryMessage, Source, useApiActions } from "@/hooks/useApiActions";
import { useParams } from "next/navigation";

interface Message {
  role: "user" | "ai" | "error";
  message: string;
  sources?: Source[];
}

export const runtime = "edge";

const UID_RE = /^[0-9a-f-]{36}$/;

export default function ChatPage() {
  const { handleChat } = useApiActions();
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const params = useParams();
  const file_uid = params.id as string;
  const isValidUid = !!file_uid && UID_RE.test(file_uid);

  useEffect(() => {
    if (messages.length > 0) {
      bottomRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages.length]);

  const handleSend = useCallback(
    async (msg: string) => {
      const trimmedMsg = msg.trim();
      if (!trimmedMsg || !isValidUid) return;

      // Earlier questions and answers, so follow-up questions make sense to the model.
      const history: HistoryMessage[] = messages
        .filter((m) => m.role !== "error")
        .map((m) => ({
          role: m.role === "user" ? "user" : "assistant",
          content: m.message,
        }));

      setMessages((prev) => [...prev, { role: "user", message: trimmedMsg }]);
      setIsLoading(true);

      const result = await handleChat(trimmedMsg, file_uid, history);
      setMessages((prev) => [
        ...prev,
        result.error
          ? { role: "error", message: `Error: ${result.error}` }
          : { role: "ai", message: result.answer ?? "", sources: result.sources },
      ]);
      setIsLoading(false);
    },
    [file_uid, handleChat, isValidUid, messages]
  );

  const handlePromptClick = useCallback((prompt: string) => {
    setMessage(prompt);
  }, []);

  if (!isValidUid) {
    return (
      <div className="flex flex-col h-[93vh] m-auto max-w-5xl py-3 px-2">
        <ResponseCard role="error" message="Invalid or missing document id." />
      </div>
    );
  }

  return (
    <div className="flex flex-col h-[93vh] m-auto max-w-5xl py-3">
      <div className="flex-1 flex flex-col overflow-y-auto space-y-2 px-2">
        {messages.length === 0 && !isLoading ? (
          <WelcomeChatScreen onPromptClick={handlePromptClick} />
        ) : (
          messages.map((m, i) => (
            <ResponseCard
              key={i}
              role={m.role}
              message={m.message}
              sources={m.sources}
            />
          ))
        )}
        <div ref={bottomRef} />
      </div>
      {isLoading && (
        <div className="flex justify-center items-center py-2">
          <div
            className="w-6 h-6 border-2 border-gray-300 border-t-blue-500 rounded-full animate-spin"
            role="status"
            aria-label="Loading"
          />
        </div>
      )}
      <div className="mt-2 px-2">
        <InputArea
          message={message}
          setMessage={setMessage}
          onSend={handleSend}
          disabled={isLoading}
        />
      </div>
    </div>
  );
}
