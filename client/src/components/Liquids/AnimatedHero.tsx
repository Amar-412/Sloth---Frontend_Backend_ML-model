
import { motion } from "framer-motion";
import { cn } from "../../lib/utils";

interface AnimatedHeroProps {
  /** Hero title text */
  title?: string;
  /** Optional subtext below the title */
  subtext?: string;
  /** Whether the app is in dark mode (from global theme) */
  isDark?: boolean;
  /** Fill parent container instead of viewport height */
  fillContainer?: boolean;
  /** Additional CSS classes */
  className?: string;
}

export function AnimatedHero({
  title = "AN AWESOME TITLE",
  subtext,
  isDark = false,
  fillContainer = false,
  className = "",
}: AnimatedHeroProps) {
  const heightClass = fillContainer ? "min-h-full h-full" : "min-h-screen";

  return (
      <section className={cn("relative w-full h-full", fillContainer && "min-h-0 flex-1", className)}>
          {/* Animated Background */}
          <div
              className={cn("relative w-full flex items-center justify-center transition-all duration-500", heightClass)}
              style={{
                  backgroundImage: `
                      repeating-linear-gradient(
                          100deg,
                          var(--stripe-color) 0%,
                          var(--stripe-color) 7%,
                          transparent 10%,
                          transparent 12%,
                          var(--stripe-color) 16%
                      ),
                      repeating-linear-gradient(
                          100deg,
                          hsl(var(--rainbow-blue)) 10%,
                          hsl(var(--rainbow-pink)) 15%,
                          hsl(var(--rainbow-blue)) 20%,
                          hsl(var(--rainbow-cyan)) 25%,
                          hsl(var(--rainbow-blue)) 30%
                      )
                  `,
                  backgroundSize: "300%, 200%",
                  backgroundPosition: "50% 50%, 50% 50%",
                  filter: isDark
                      ? "blur(10px) opacity(0.5) saturate(2)"
                      : "blur(10px) invert(1)",
                  maskImage:
                      "radial-gradient(ellipse at 100% 0%, black 40%, transparent 70%)",
                  WebkitMaskImage:
                      "radial-gradient(ellipse at 100% 0%, black 40%, transparent 70%)",
              }}
          >
              <div
                  className="absolute inset-0 animate-aurora-bg"
                  style={{
                      backgroundImage: `
                          repeating-linear-gradient(
                              100deg,
                              var(--stripe-color) 0%,
                              var(--stripe-color) 7%,
                              transparent 10%,
                              transparent 12%,
                              var(--stripe-color) 16%
                          ),
                          repeating-linear-gradient(
                              100deg,
                              hsl(var(--rainbow-blue)) 10%,
                              hsl(var(--rainbow-pink)) 15%,
                              hsl(var(--rainbow-blue)) 20%,
                              hsl(var(--rainbow-cyan)) 25%,
                              hsl(var(--rainbow-blue)) 30%
                          )
                      `,
                      backgroundSize: "200%, 100%",
                      backgroundAttachment: "fixed",
                      mixBlendMode: "difference",
                  }}
              />
          </div>

          {/* Content */}
          <div
              className="absolute inset-0 flex flex-col items-center justify-center gap-8 text-center px-4"
              style={{
                  mixBlendMode: "difference",
                  filter: "invert(1)",
              }}
          >
              <motion.h1
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.8, ease: "easeOut" }}
                  className="text-[clamp(1.5rem,1rem+3vw,4rem)] font-black relative leading-tight tracking-tight max-w-4xl"
                  data-text={title}
              >
                  <span className="relative z-0 analysis-title">{title}</span>
                  <span
                      className="absolute inset-0 flex items-center justify-center pointer-events-none z-10"
                      style={{
                          background: "white",
                          textShadow: "0 0 1px #ffffff",
                          backgroundClip: "text",
                          WebkitBackgroundClip: "text",
                          WebkitTextFillColor: "transparent",
                          backgroundColor: "white",
                          WebkitMask: "linear-gradient(#000 0 0) luminance",
                          mask: "linear-gradient(#000 0 0) luminance, alpha",
                          backdropFilter: "blur(19px) brightness(12.5)",
                          WebkitBackdropFilter: "blur(19px) brightness(12.5)",
                          WebkitTextStroke: "1px white",
                      }}
                  >
                      {title}
                  </span>
              </motion.h1>

              {subtext && (
                  <motion.p
                      initial={{ opacity: 0, y: 12 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.6, delay: 0.15, ease: "easeOut" }}
                      className="text-[clamp(0.95rem,0.85rem+1vw,1.25rem)] font-medium max-w-xl leading-relaxed opacity-90"
                  >
                      {subtext}
                  </motion.p>
              )}
          </div>
      </section>
  );
}

export default AnimatedHero;
