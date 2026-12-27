import api_url from "@/utils/api";
import { AxiosError } from "axios";

export interface Source {
  source: string;
  page: number | null;
}

export interface HistoryMessage {
  role: "user" | "assistant";
  content: string;
}

export interface IFile {
  id: number;
  uid: string;
  name: string;
  status: "Uploaded" | "Processing" | "Completed" | "Failed" | string;
}

interface ChatResponse {
  answer?: string;
  sources?: Source[];
  error?: string;
}

interface ApiError {
  message?: string;
  error?: string;
}

const errorMessage = (error: unknown, fallback: string): string => {
  const err = error as AxiosError<ApiError | string>;
  const data = err.response?.data;
  if (typeof data === "string" && data.trim()) return data;
  if (data && typeof data === "object") {
    if (data.error) return data.error;
    if (data.message) return data.message;
  }
  return err.message || fallback;
};

const handleGetFile = async (): Promise<{ data?: IFile[]; error?: string }> => {
  try {
    const response = await api_url.get<IFile[]>("/files");
    return { data: response.data };
  } catch (error) {
    return { error: errorMessage(error, "Something went wrong while fetching files.") };
  }
};

const handleDeleteFile = async (
  fileUId: string
): Promise<{ message?: string; error?: string }> => {
  try {
    const response = await api_url.delete(`/delete-file/${fileUId}`);
    return { message: response.data?.message };
  } catch (error) {
    return { error: errorMessage(error, "Something went wrong while deleting the file.") };
  }
};

const handleUploadFile = async (
  file: File
): Promise<{ message?: string; error?: string }> => {
  try {
    const formData = new FormData();
    formData.append("file", file);
    const response = await api_url.post("/upload", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return { message: response.data?.message };
  } catch (error) {
    return { error: errorMessage(error, "Something went wrong while uploading the file.") };
  }
};

const handleChat = async (
  question: string,
  file_uid: string,
  history: HistoryMessage[]
): Promise<{ answer?: string; sources?: Source[]; error?: string }> => {
  if (!question.trim()) return { error: 'Missing or empty "question" field' };
  if (!file_uid.trim()) return { error: 'Missing or empty "file_uid" field' };

  try {
    const response = await api_url.post<ChatResponse>("/chat", {
      question,
      file_uid,
      history,
    });
    const { answer, sources, error } = response.data;
    if (error) return { error };
    if (!answer) return { error: "No answer received from server" };
    return { answer, sources: sources ?? [] };
  } catch (error) {
    return { error: errorMessage(error, "Failed to process your question.") };
  }
};

const actions = { handleGetFile, handleDeleteFile, handleUploadFile, handleChat };

// The actions hold no state, so the same object is returned every render
// (safe to use in effect and callback dependency lists).
export const useApiActions = () => actions;
