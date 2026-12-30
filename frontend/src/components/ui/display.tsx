import { cva, type VariantProps } from "class-variance-authority";
import { CircleAlert, type LucideIcon } from "lucide-react";
import type { ComponentProps, ReactNode } from "react";
import { cn } from "@/lib/utils";
import { Button } from "./button";

const badge = cva("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap [&_svg]:size-3", {
  variants: {
    tone: {
      neutral: "bg-muted text-muted-foreground",
      good: "bg-accent text-accent-foreground",
      warning: "bg-warning-soft text-warning",
      bad: "bg-destructive-soft text-destructive",
      info: "bg-info-soft text-info",
    },
  },
  defaultVariants: { tone: "neutral" },
});
export type Tone = NonNullable<VariantProps<typeof badge>["tone"]>;

export const Badge = ({ tone, className, ...props }: ComponentProps<"span"> & { tone?: Tone }) => (
  <span className={cn(badge({ tone }), className)} {...props} />
);

export const Card = ({ className, ...props }: ComponentProps<"section">) => (
  <section className={cn("rounded-xl border bg-card", className)} {...props} />
);

export const Skeleton = ({ className }: { className?: string }) => (
  <div className={cn("animate-pulse rounded bg-muted", className)} />
);

export function PageHeader({ title, description, children }: {
  title: ReactNode; description?: ReactNode; children?: ReactNode;
}) {
  return (
    <header className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-[22px] leading-tight font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 max-w-[70ch] text-muted-foreground">{description}</p>}
      </div>
      {children && <div className="flex flex-wrap gap-2">{children}</div>}
    </header>
  );
}

export function EmptyState({ icon: Icon, title, children, action }: {
  icon: LucideIcon; title: string; children?: ReactNode; action?: ReactNode;
}) {
  return (
    <div className="grid justify-items-center gap-1.5 px-6 py-14 text-center">
      <Icon className="mb-2 size-7 text-muted-foreground" aria-hidden />
      <p className="font-semibold">{title}</p>
      {children && <p className="max-w-[52ch] text-muted-foreground">{children}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

export const ErrorState = ({ error, retry }: { error: Error; retry?: () => void }) => (
  <EmptyState
    icon={CircleAlert} title="This could not be loaded"
    action={retry && <Button variant="outline" onClick={retry}>Try again</Button>}
  >
    {error.message}
  </EmptyState>
);

export const Notice = ({ tone = "warning", icon: Icon = CircleAlert, className, children }: {
  tone?: "warning" | "bad" | "info" | "good"; icon?: LucideIcon; className?: string; children: ReactNode;
}) => (
  <div
    role={tone === "bad" ? "alert" : "status"}
    className={cn("flex gap-2.5 rounded-lg px-3.5 py-2.5", {
      "bg-warning-soft text-warning": tone === "warning",
      "bg-destructive-soft text-destructive": tone === "bad",
      "bg-info-soft text-info": tone === "info",
      "bg-accent text-accent-foreground": tone === "good",
    }, className)}
  >
    <Icon className="mt-0.5 size-4 shrink-0" aria-hidden />
    <div className="min-w-0">{children}</div>
  </div>
);
