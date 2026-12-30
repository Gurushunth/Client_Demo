import { useQuery } from "@tanstack/react-query";
import { PageHeader, Skeleton } from "@/components/ui/display";
import { api } from "@/lib/api";
import type { SearchResult } from "@/lib/types";
import { count } from "@/lib/utils";

export function PeoplePage() {
  const result = useQuery({
    queryKey: ["people"],
    queryFn: () => api.post<SearchResult>("/persons/search", { page_size: 1 }),
  });
  return (
    <PageHeader
      title="People"
      description={result.data ? `${count(result.data.total)} people are in your scope.` : <Skeleton className="h-5 w-48" />}
    />
  );
}
