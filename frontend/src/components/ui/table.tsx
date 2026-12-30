import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

/** Plain table for lists that need no column logic. */
export const Table = ({ head, children }: { head: string[]; children: React.ReactNode }) => (
  <div className="overflow-x-auto">
    <table className="w-full text-left">
      <thead>
        <tr className="border-b bg-muted/60 text-[13px] text-muted-foreground">
          {head.map((label) => <th key={label} className="px-4 py-2 font-medium whitespace-nowrap">{label}</th>)}
        </tr>
      </thead>
      <tbody>{children}</tbody>
    </table>
  </div>
);
export const Tr = ({ className, ...props }: ComponentProps<"tr">) => <tr className={cn("border-b last:border-0", className)} {...props} />;
export const Td = ({ className, ...props }: ComponentProps<"td">) => <td className={cn("px-4 py-2.5 align-top", className)} {...props} />;
