import { ChevronLeft, ChevronRight } from "lucide-react";
import { count } from "@/lib/utils";
import { Button } from "./button";

export function Pager({ page, size, total, onPage }: {
  page: number; size: number; total: number; onPage: (page: number) => void;
}) {
  if (!total) return null;
  return (
    <div className="flex items-center gap-2 text-[13px]">
      <span className="text-muted-foreground">
        {count((page - 1) * size + 1)}–{count(Math.min(page * size, total))} of {count(total)}
      </span>
      <Button variant="outline" size="icon" aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)}><ChevronLeft /></Button>
      <Button variant="outline" size="icon" aria-label="Next page" disabled={page * size >= total} onClick={() => onPage(page + 1)}><ChevronRight /></Button>
    </div>
  );
}
