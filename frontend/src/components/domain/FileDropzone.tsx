import { useRef, useState, type DragEvent } from "react";
import { UploadCloud } from "lucide-react";
import { cn } from "../../utils/cn";
import { formatBytes } from "../../utils/format";
import { UPLOAD_ALLOWED_EXTENSIONS, UPLOAD_MAX_BYTES } from "../../utils/constants";

/** Client-side pre-check. The server repeats every check and also inspects the file's content. */
export function validateUpload(file: File): string | null {
  const dot = file.name.lastIndexOf(".");
  const ext = dot >= 0 ? file.name.slice(dot).toLowerCase() : "";
  if (!UPLOAD_ALLOWED_EXTENSIONS.includes(ext)) return `“${ext || "no extension"}” files aren't allowed.`;
  if (file.size > UPLOAD_MAX_BYTES) return `The file is ${formatBytes(file.size)}; the limit is ${formatBytes(UPLOAD_MAX_BYTES)}.`;
  if (file.size === 0) return "The file is empty.";
  return null;
}

export function FileDropzone({ file, onSelect, disabled }: { file: File | null; onSelect: (f: File | null) => void; disabled?: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (!disabled && e.dataTransfer.files[0]) onSelect(e.dataTransfer.files[0]);
  };

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
      className={cn(
        "flex flex-col items-center justify-center gap-2 rounded-card border-2 border-dashed px-4 py-8 text-center transition-colors",
        dragging ? "border-brand bg-brand-light dark:bg-blue-500/10" : "border-line bg-subtle",
      )}
    >
      <UploadCloud className="h-8 w-8 text-ink-muted" aria-hidden />
      {file ? (
        <p className="text-sm"><span className="font-medium">{file.name}</span> <span className="text-ink-muted">({formatBytes(file.size)})</span></p>
      ) : (
        <p className="text-sm text-ink-soft">Drag a file here, or</p>
      )}
      <button type="button" disabled={disabled} onClick={() => input.current?.click()}
        className="text-sm font-medium text-brand underline-offset-2 hover:underline disabled:text-ink-muted">
        {file ? "Choose a different file" : "browse your computer"}
      </button>
      <input
        ref={input}
        type="file"
        className="sr-only"
        accept={UPLOAD_ALLOWED_EXTENSIONS.join(",")}
        onChange={(e) => onSelect(e.target.files?.[0] ?? null)}
        tabIndex={-1}
      />
      <p className="text-xs text-ink-muted">
        {UPLOAD_ALLOWED_EXTENSIONS.join(", ")} · up to {formatBytes(UPLOAD_MAX_BYTES)}
      </p>
    </div>
  );
}
