import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ImagePlus, RefreshCw, RotateCcw, UploadCloud } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiRequest, apiUpload, describeApiError, getApiBaseUrl } from "@/lib/api";
import { toast } from "sonner";

type HomepageImage = {
  version?: number;
  filename?: string;
  content_type?: string;
  sha256?: string;
  published_at?: string;
  url?: string | null;
  is_current?: boolean;
  reason?: string;
  published?: boolean;
};

export function HomepageMediaPanel({ canManage }: { canManage: boolean }) {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const current = useQuery({
    queryKey: ["superadmin-homepage-image"],
    queryFn: () => apiRequest<HomepageImage>("/admin/platform/public-homepage-image"),
    retry: false,
  });
  const history = useQuery({
    queryKey: ["superadmin-homepage-image-history"],
    queryFn: () => apiRequest<HomepageImage[]>("/admin/platform/public-homepage-image/history"),
    retry: false,
  });
  useEffect(() => {
    if (!file) {
      setPreview(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  const upload = useMutation({
    mutationFn: () => {
      if (!file) throw new Error("Choose an image first");
      return apiUpload<HomepageImage>("/admin/platform/public-homepage-image", file);
    },
    onSuccess: async () => {
      toast.success("Homepage image published");
      setFile(null);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["superadmin-homepage-image"] }),
        qc.invalidateQueries({ queryKey: ["superadmin-homepage-image-history"] }),
        qc.invalidateQueries({ queryKey: ["public-homepage-image-meta"] }),
      ]);
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const restore = useMutation({
    mutationFn: (version: number) =>
      apiRequest<HomepageImage>("/admin/platform/public-homepage-image/rollback/" + version, {
        method: "POST",
        body: {},
      }),
    onSuccess: async () => {
      toast.success("Previous homepage image restored");
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["superadmin-homepage-image"] }),
        qc.invalidateQueries({ queryKey: ["superadmin-homepage-image-history"] }),
        qc.invalidateQueries({ queryKey: ["public-homepage-image-meta"] }),
      ]);
    },
    onError: (error) => toast.error(describeApiError(error)),
  });
  const publicUrl =
    current.data?.url && getApiBaseUrl() ? getApiBaseUrl() + current.data.url : null;
  return (
    <section className="space-y-4 rounded-xl border bg-card p-5">
      <div className="flex items-start gap-3">
        <div className="rounded-lg bg-primary/10 p-2 text-primary">
          <ImagePlus className="size-5" />
        </div>
        <div>
          <h2 className="font-semibold">Public homepage hero image</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Upload and publish the image displayed in the public OneCore homepage hero. Customer
            websites are not affected and no frontend redeployment is required.
          </p>
        </div>
      </div>
      {current.isPending ? (
        <p className="text-sm text-muted-foreground">Loading published image…</p>
      ) : current.isError ? (
        <p role="alert" className="text-sm text-destructive">
          Could not load the current homepage image: {describeApiError(current.error)}
        </p>
      ) : (
        <div className="space-y-2">
          <p className="text-sm font-medium">
            Currently published{" "}
            {current.data?.version ? "· Version " + current.data.version : "· No image published"}
          </p>
          {publicUrl && (
            <img
              src={publicUrl}
              alt="Current public homepage hero"
              className="max-h-64 w-full rounded-lg border object-cover"
            />
          )}
          {current.data?.filename && (
            <p className="text-xs text-muted-foreground">
              {current.data.filename} · {current.data.content_type}
            </p>
          )}
        </div>
      )}
      {canManage ? (
        <div className="space-y-3 border-t pt-4">
          <label className="block text-sm font-medium">
            Choose replacement image
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp,image/gif"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              className="mt-2 block w-full text-sm file:mr-3 file:rounded-md file:border file:bg-muted file:px-3 file:py-2"
            />
          </label>
          <p className="text-xs text-muted-foreground">
            JPEG, PNG, WebP or GIF · maximum 12 MB. The upload is malware-scanned before
            publication.
          </p>
          {preview && (
            <img
              src={preview}
              alt="Preview of replacement homepage hero"
              className="max-h-64 w-full rounded-lg border object-contain bg-muted"
            />
          )}
          <Button
            type="button"
            disabled={!file || upload.isPending}
            onClick={() => upload.mutate()}
          >
            <UploadCloud className="mr-2 size-4" />
            {upload.isPending ? "Publishing…" : "Publish homepage image"}
          </Button>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">
          Read-only access. A Superadmin with global configuration management permission can publish
          images.
        </p>
      )}
      <div className="space-y-2 border-t pt-4">
        <div className="flex items-center justify-between">
          <h3 className="font-medium">Previous versions</h3>
          <Button
            size="sm"
            variant="outline"
            onClick={() => void history.refetch()}
            disabled={history.isFetching}
          >
            <RefreshCw className="mr-2 size-3" />
            Refresh
          </Button>
        </div>
        {history.isError ? (
          <p role="alert" className="text-sm text-destructive">
            {describeApiError(history.error)}
          </p>
        ) : (
          (history.data ?? []).map((item) => (
            <div
              key={item.version}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border p-3 text-sm"
            >
              <div>
                <p className="font-medium">
                  Version {item.version} {item.is_current ? "· Published" : ""}
                </p>
                <p className="text-xs text-muted-foreground">
                  {item.filename} ·{" "}
                  {item.published_at
                    ? new Date(item.published_at).toLocaleString()
                    : "Date unavailable"}
                </p>
              </div>
              {canManage && !item.is_current && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={restore.isPending}
                  onClick={() => restore.mutate(Number(item.version))}
                >
                  <RotateCcw className="mr-2 size-3" />
                  Restore
                </Button>
              )}
            </div>
          ))
        )}
        {!history.isPending && !history.isError && (history.data ?? []).length === 0 && (
          <p className="text-sm text-muted-foreground">No published image versions yet.</p>
        )}
      </div>
    </section>
  );
}
