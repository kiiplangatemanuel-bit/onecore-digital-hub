import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { apiRequest, describeApiError } from "@/lib/api";
import { toast } from "sonner";

type NavigationItem = { label: string; path: string; sort_order: number; is_visible: boolean };
type NavigationResponse = { items: NavigationItem[]; version: number };

export function PublicNavigationPanel() {
  const qc = useQueryClient();
  const query = useQuery({
    queryKey: ["admin-public-site-navigation"],
    queryFn: () => apiRequest<NavigationResponse>("/admin/public-site/navigation"),
    retry: false,
  });
  const [items, setItems] = useState<NavigationItem[]>([]);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    if (query.data?.items) setItems(query.data.items);
  }, [query.data]);
  function update(index: number, patch: Partial<NavigationItem>) {
    setItems((current) => current.map((item, i) => i === index ? { ...item, ...patch } : item));
  }
  function move(index: number, direction: -1 | 1) {
    setItems((current) => {
      const next = [...current];
      const target = index + direction;
      if (target < 0 || target >= next.length) return current;
      [next[index], next[target]] = [next[target], next[index]];
      return next.map((item, i) => ({ ...item, sort_order: (i + 1) * 10 }));
    });
  }
  async function save() {
    setSaving(true);
    try {
      await apiRequest("/admin/public-site/navigation", {
        method: "PUT",
        body: { items, reason: "Updated public navigation ordering and visibility" },
      });
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["admin-public-site-navigation"] }),
        qc.invalidateQueries({ queryKey: ["public-site-navigation"] }),
      ]);
      toast.success("Public navigation published");
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setSaving(false);
    }
  }
  return (
    <section className="space-y-4 rounded-xl border bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-semibold">Public navigation</h3>
          <p className="text-sm text-muted-foreground">Control public links, their destinations, display order and visibility. Private workspace routes are rejected by the server.</p>
        </div>
        <Button type="button" size="sm" variant="outline" onClick={() => setItems((current) => [...current, {
          label: "New link", path: "/about", sort_order: (current.length + 1) * 10, is_visible: true,
        }])}>Add link</Button>
      </div>
      {query.isError ? <p role="alert" className="text-sm text-destructive">{describeApiError(query.error)}</p> : null}
      <div className="space-y-3">
        {items.map((item, index) => (
          <div key={index} className="grid gap-2 rounded-lg border p-3 sm:grid-cols-[1fr_1.2fr_90px_auto] sm:items-end">
            <label className="text-xs font-medium">Label
              <input value={item.label} onChange={(event) => update(index, { label: event.target.value })}
                maxLength={60} className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm" />
            </label>
            <label className="text-xs font-medium">Public path
              <input value={item.path} onChange={(event) => update(index, { path: event.target.value })}
                maxLength={240} placeholder="/products" className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm" />
            </label>
            <label className="text-xs font-medium">Order
              <input type="number" min="0" max="10000" value={item.sort_order}
                onChange={(event) => update(index, { sort_order: Number(event.target.value) })}
                className="mt-1 h-10 w-full rounded-md border bg-background px-3 text-sm" />
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <label className="flex min-h-10 items-center gap-2 text-xs"><input type="checkbox" checked={item.is_visible}
                onChange={(event) => update(index, { is_visible: event.target.checked })} /> Visible</label>
              <Button type="button" size="sm" variant="outline" disabled={index === 0} onClick={() => move(index, -1)}>↑</Button>
              <Button type="button" size="sm" variant="outline" disabled={index === items.length - 1} onClick={() => move(index, 1)}>↓</Button>
              <Button type="button" size="sm" variant="ghost" onClick={() => setItems((current) => current.filter((_, i) => i !== index))}>Remove</Button>
            </div>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-muted-foreground">Version {query.data?.version ?? 0} · changes appear on public navigation after save.</p>
        <Button type="button" onClick={() => void save()} disabled={saving || query.isPending}>{saving ? "Publishing…" : "Save and publish navigation"}</Button>
      </div>
    </section>
  );
}
