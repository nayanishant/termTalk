"use client";

import { useRef, useState } from "react";
import { UploadCloud } from "lucide-react";
import { Button } from "../ui/button";
import { useApiActions } from "@/hooks/useApiActions";
import { toast } from "sonner";

const MAX_BYTES = 16 * 1024 * 1024;

const FileUploadCard = ({
  onUploadSuccess,
}: {
  onUploadSuccess?: () => void;
}) => {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [loading, setLoading] = useState(false);
  const { handleUploadFile } = useApiActions();

  const upload = async (file: File) => {
    if (file.size > MAX_BYTES) {
      toast.error("File is too large (max 16 MB)");
      return;
    }
    setLoading(true);
    try {
      const result = await handleUploadFile(file);
      if (result.error) {
        toast.error(result.error);
        return;
      }
      toast.success(result.message ?? "File uploaded");
      onUploadSuccess?.();
    } finally {
      setLoading(false);
    }
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      await upload(file);
      e.target.value = "";
    }
  };

  return (
    <div className="rounded-3xl border-card-color border-dashed border-[2px] h-96 w-full max-w-[16rem] sm:max-w-[18rem] md:max-w-[20rem] lg:max-w-[24rem] aspect-square flex flex-col items-center justify-center text-center">
      <div className="flex flex-col gap-3 items-center">
        <UploadCloud className="h-40 w-40" />
        <p className="text-base text-card-color font-medium">
          Click button below to upload
        </p>
        <input
          type="file"
          accept="application/pdf"
          ref={fileInputRef}
          style={{ display: "none" }}
          onChange={handleFileChange}
        />
        <Button
          disabled={loading}
          className={`bg-card-color text-card-text-color px-3 py-4 shadow-[10px_10px_30px_rgba(0,_0,_0,_0.25)] text-center w-60 rounded-lg cursor-pointer transform transition-transform duration-300 ease-in-out hover:-translate-y-0.5 ${
            loading ? "opacity-50 cursor-not-allowed" : ""
          }`}
          onClick={() => fileInputRef.current?.click()}
        >
          {loading ? "Uploading..." : "Browse File"}
        </Button>
        <p className="text-xs text-card-color font-medium">
          Supported Format: PDF (max 16 MB)
        </p>
      </div>
    </div>
  );
};

export default FileUploadCard;
