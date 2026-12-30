import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, Pin, Trash2 } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/overlay";
import { api } from "@/lib/api";
import type { Filter } from "@/lib/types";
import { cn } from "@/lib/utils";

type Saved = { id: number; name: string; filters: Filter; pinned: boolean };

export function SavedFilters({ filter, onApply }: { filter: Filter; onApply: (filter: Filter) => void }) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const saved = useQuery({ queryKey: ["saved-filters"], queryFn: () => api.get<Saved[]>("/saved-filters") });
  const refresh = () => {
    client.invalidateQueries({ queryKey: ["saved-filters"] });
    client.invalidateQueries({ queryKey: ["dashboard"] });
  };
  const save = useMutation({
    mutationFn: () => api.post<Saved>("/saved-filters", { name, filters: filter }),
    onSuccess: (item) => { setName(""); toast.success(`Saved “${item.name}”`); refresh(); },
  });
  const togglePin = useMutation({
    mutationFn: (id: number) => api.patch<{ id: number; pinned: boolean }>(`/saved-filters/${id}/pin`),
    onSuccess: (res) => {
      toast.success(res.pinned ? "Pinned to Dashboard" : "Unpinned from Dashboard");
      refresh();
    },
  });
  const remove = useMutation({ mutationFn: (id: number) => api.delete(`/saved-filters/${id}`), onSuccess: refresh });
  const hasFilter = Object.keys(filter).length > 0;

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild><Button variant="outline" size="sm"><Bookmark />Saved cohorts</Button></PopoverTrigger>
      <PopoverContent align="end" className="w-80 p-0">
        <div className="max-h-64 overflow-y-auto p-1.5">
          {saved.data?.map((item) => (
            <div key={item.id} className="flex items-center gap-1 rounded-md hover:bg-muted">
              <button type="button" className="min-w-0 flex-1 truncate px-2 py-1.5 text-left" onClick={() => { onApply(item.filters); setOpen(false); }}>
                {item.name}
              </button>
              <Button
                variant="ghost" size="icon-sm" aria-label={item.pinned ? `Unpin ${item.name}` : `Pin ${item.name} to Dashboard`}
                title={item.pinned ? "Unpin from Dashboard" : "Pin to Dashboard"}
                onClick={() => togglePin.mutate(item.id)}
              >
                <Pin className={cn(item.pinned && "fill-primary text-primary")} />
              </Button>
              <Button variant="ghost" size="icon-sm" aria-label={`Delete ${item.name}`} onClick={() => remove.mutate(item.id)}><Trash2 /></Button>
            </div>
          ))}
          {saved.data?.length === 0 && <p className="px-2 py-3 text-muted-foreground">No saved cohorts yet. Set some filters, then save them here.</p>}
        </div>
        <form className="flex gap-2 border-t p-2.5" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate(); }}>
          <Input placeholder={hasFilter ? "Name this cohort" : "Set a filter first"} aria-label="Cohort name" maxLength={80} required disabled={!hasFilter} value={name} onChange={(e) => setName(e.target.value)} />
          <Button type="submit" disabled={!hasFilter || !name.trim()} busy={save.isPending}>Save</Button>
        </form>
      </PopoverContent>
    </Popover>
  );
}
