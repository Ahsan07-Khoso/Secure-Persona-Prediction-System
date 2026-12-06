import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { FileDown, FolderInput } from "lucide-react";
import { Button } from "../ui/Button";
import { predictionApi } from "../../api/predictionApi";
import { toApiError } from "../../api/errors";
import { useToast } from "../../context/ToastContext";

/**
 * NevonProjects flow: recommendations are generated as a text file, which can be downloaded or
 * saved as an encrypted protected file and then sent to colleagues from My Files.
 */
export function RecommendationFileActions({ predictionId, canSave = true }: { predictionId: number; canSave?: boolean }) {
  const toast = useToast();
  const navigate = useNavigate();
  const [busy, setBusy] = useState<"download" | "save" | null>(null);

  const download = async () => {
    setBusy("download");
    try {
      await predictionApi.downloadRecommendations(predictionId);
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setBusy(null);
    }
  };

  const save = async () => {
    setBusy("save");
    try {
      const file = await predictionApi.saveRecommendations(predictionId);
      toast.success(`Saved as ${file.original_filename}. Share it from My Files.`);
      navigate("/files");
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="flex flex-wrap gap-2">
      <Button size="sm" variant="secondary" icon={<FileDown className="h-4 w-4" aria-hidden />} loading={busy === "download"}
        onClick={download}>Download recommendations (.txt)</Button>
      {canSave && (
        <Button size="sm" variant="secondary" icon={<FolderInput className="h-4 w-4" aria-hidden />} loading={busy === "save"}
          onClick={save}>Save to my files to share</Button>
      )}
    </div>
  );
}
