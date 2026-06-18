
import React from "react";
import { LiquidMetal, LiquidMetalProps } from "./liquid-metal";
import { cn } from "../../lib/utils";

export function LiquidMetalBorder({
  children,
  metalConfig,
  borderWidth = 4,
  className,
}: {
  children: React.ReactNode;
  metalConfig?: Omit<LiquidMetalProps, "className" | "style">;
  borderWidth?: number;
  className?: string;
}) {
  return (
    <div
      className={cn("relative inline-block rounded-md", className)}
      style={{ padding: borderWidth *2.3}}
    >
      
      <LiquidMetal
         colorBack={metalConfig?.colorBack ?? "#0f0f0f"}
  colorTint={metalConfig?.colorTint ?? "#ff3b3b"}
  speed={metalConfig?.speed ?? 0.28}
  distortion={metalConfig?.distortion ?? 0.035}
  repetition={metalConfig?.repetition ?? 4}
  scale={metalConfig?.scale ?? 1}
  className="absolute inset-0 z-0 rounded-md"
      />

      
      <div className="relative z-10 rounded-md bg-[#0f0f0f]">
        {children}
      </div>
    </div>
  );
}